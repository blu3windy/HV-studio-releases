"""Tự động cập nhật icon HV Studio cho các máy đã cài (Windows Desktop/Start Menu & macOS .app) qua OTA."""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import threading
from pathlib import Path

STAMP_NAME = ".icon_sync.json"
SHORTCUT_NAMES = ("HV Studio.lnk", "Clone Studio.lnk")


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_stamp(data_dir: Path) -> dict:
    try:
        return json.loads((data_dir / STAMP_NAME).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_stamp(data_dir: Path, payload: dict) -> None:
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / STAMP_NAME).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _sync_windows(ico_path: Path) -> int:
    """Cập nhật IconLocation cho lối tắt HV Studio ngoài Desktop & Start Menu rồi báo Explorer làm mới."""
    if not ico_path.is_file():
        return 0
    ico_str = str(ico_path.resolve()).replace("'", "''")
    ps = f"""
$ErrorActionPreference = 'SilentlyContinue'
$ico = '{ico_str},0'
$ws = New-Object -ComObject WScript.Shell
$dirs = @(
    [Environment]::GetFolderPath('Desktop'),
    [Environment]::GetFolderPath('Programs'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'HV Studio'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'Clone Studio')
) | Where-Object {{ $_ -and (Test-Path $_) }} | Select-Object -Unique
$names = @('HV Studio.lnk', 'Clone Studio.lnk')
$updated = 0
foreach ($d in $dirs) {{
    foreach ($n in $names) {{
        $lnk = Join-Path $d $n
        if (Test-Path $lnk) {{
            try {{
                $sc = $ws.CreateShortcut($lnk)
                $tgt = [string]$sc.TargetPath
                if ($tgt -match 'CloneStudio\\.exe$|HVStudio\\.exe$|HV Studio|clone-studio') {{
                    if ($sc.IconLocation -ne $ico) {{
                        $sc.IconLocation = $ico
                        $sc.Save()
                        $updated++
                    }}
                }}
            }} catch {{}}
        }}
    }}
}}
if ($updated -gt 0) {{
    Add-Type -Namespace HVIcon -Name Native -MemberDefinition '[System.Runtime.InteropServices.DllImport("shell32.dll")] public static extern void SHChangeNotify(int wEventId, uint uFlags, System.IntPtr dwItem1, System.IntPtr dwItem2);'
    [HVIcon.Native]::SHChangeNotify(0x08000000, 0, [System.IntPtr]::Zero, [System.IntPtr]::Zero)
}}
Write-Output $updated
"""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
        capture_output=True, text=True, timeout=20, creationflags=flags,
    )
    try:
        return int((res.stdout or "").strip().splitlines()[-1])
    except Exception:
        return 0


def _find_macos_bundles(here: Path) -> list[Path]:
    candidates: list[Path] = []
    for parent in [here, *here.parents]:
        if parent.suffix == ".app" and parent.is_dir():
            candidates.append(parent)
            break
    for fixed in (
        Path("/Applications/HV Studio.app"),
        Path("/Applications/Clone Studio.app"),
        Path.home() / "Applications" / "HV Studio.app",
    ):
        if fixed.is_dir() and fixed not in candidates:
            candidates.append(fixed)
    return [b for b in candidates if "/AppTranslocation/" not in str(b)]


def _sync_macos(here: Path, icns_path: Path) -> int:
    if not icns_path.is_file():
        return 0
    updated = 0
    for bundle in _find_macos_bundles(here):
        res_dir = bundle / "Contents" / "Resources"
        if not res_dir.is_dir() or not os.access(res_dir, os.W_OK):
            continue
        icon_name = "AppIcon.icns"
        plist_path = bundle / "Contents" / "Info.plist"
        try:
            if plist_path.is_file():
                with plist_path.open("rb") as f:
                    info = plistlib.load(f)
                raw_name = str(info.get("CFBundleIconFile") or "").strip()
                if raw_name:
                    icon_name = raw_name if raw_name.endswith(".icns") else raw_name + ".icns"
        except Exception:
            pass
        target = res_dir / icon_name
        try:
            if not target.is_file() or _file_sha256(target) != _file_sha256(icns_path):
                shutil.copy2(icns_path, target)
                os.utime(bundle, None)
                updated += 1
        except Exception:
            continue
    return updated


def sync(here: str | Path, data_dir: str | Path, force: bool = False) -> dict:
    """Đồng bộ icon app trên Windows / macOS nếu có bản icon mới."""
    here_p = Path(here).resolve()
    data_p = Path(data_dir).resolve()
    assets = here_p / "assets"

    if sys.platform == "win32":
        icon_file = assets / "hv-icon.ico"
    elif sys.platform == "darwin":
        icon_file = assets / "hv-icon.icns"
    else:
        return {"ok": True, "skipped": "unsupported_platform"}

    if not icon_file.is_file():
        return {"ok": False, "skipped": "missing_icon"}

    sha = _file_sha256(icon_file)
    stamp = _read_stamp(data_p)
    if not force and stamp.get("sha256") == sha and stamp.get("icon_path") == str(icon_file):
        return {"ok": True, "skipped": "up_to_date", "sha256": sha[:12]}

    updated = _sync_windows(icon_file) if sys.platform == "win32" else _sync_macos(here_p, icon_file)
    _write_stamp(data_p, {"sha256": sha, "icon_path": str(icon_file), "updated": updated})
    if updated:
        print(f"Đã tự động cập nhật icon HV Studio ({updated} lối tắt/app).", flush=True)
    return {"ok": True, "updated": updated, "sha256": sha[:12]}


def sync_async(here: str | Path, data_dir: str | Path) -> None:
    """Chạy đồng bộ icon nền lúc khởi động server (không làm chậm startup)."""
    def _worker():
        try:
            sync(here, data_dir)
        except Exception as exc:
            print(f"Chưa đồng bộ được icon: {exc}", flush=True)

    threading.Thread(target=_worker, daemon=True, name="hv-icon-sync").start()
