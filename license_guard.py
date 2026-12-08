# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
# Unauthorized copying, modification, rebranding, redistribution, or license bypass is strictly prohibited.
"""Kiểm tra quyền sử dụng HV Studio (công tắc khóa từ xa / thu hồi key / chặn máy).

Mặc định trên Cloudflare Worker là MỞ (lockdown = false): người dùng bình thường không bị làm phiền
và có thời gian ân hạn offline (mặc định 7 ngày). Khi chủ sở hữu bật `lockdown on` hoặc thu hồi
key/thiết bị, mọi máy ngoài sẽ bị khóa ở lần kiểm tra tiếp theo; chỉ đúng 2 máy Owner (định danh
bằng hardware hash SHA-256) được miễn khóa tuyệt đối.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import updater

# Chỉ 2 máy Owner duy nhất của chủ sở hữu blu3windy (Windows PC chính + MacBook Pro test).
# Lưu dưới dạng SHA-256 salted hash — không ghi raw hardware UUID.
OWNER_HW_HASHES = frozenset({
    "ded8c7cebd5a410278e998380bebd28a",  # Owner #1: Windows PC
    "301a28419f53c4664f2c1cba733cf77e",  # Owner #2: MacBook Pro test
})

DEFAULT_CHECK_INTERVAL = 2 * 3600  # 2 giờ kiểm tra nền 1 lần
DEFAULT_INITIAL_OFFLINE_GRACE = 24 * 3600  # 24 giờ nếu lần đầu mở máy chưa có mạng
_LOCK = threading.Lock()
_HW_CACHE: str | None = None
_STATE_CACHE: dict | None = None
_STARTED = False


def _raw_hardware_id() -> str:
    """Đọc mã định danh phần cứng hệ điều hành (không cần quyền admin)."""
    override = os.environ.get("HV_HW_ID_OVERRIDE", "").strip()
    if override:
        return override
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                val, _ = winreg.QueryValueEx(key, "MachineGuid")
                if val:
                    return str(val).strip()
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            out = subprocess.check_output(
                ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=4,
            )
            for line in out.splitlines():
                if "IOPlatformUUID" in line and "=" in line:
                    val = line.split("=", 1)[1].strip().strip('"').strip()
                    if val:
                        return val
        except Exception:
            pass
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            txt = Path(p).read_text(encoding="utf-8", errors="ignore").strip()
            if txt:
                return txt
        except OSError:
            pass
    return ""


def hw_hash() -> str:
    global _HW_CACHE
    if _HW_CACHE is not None and not os.environ.get("HV_HW_ID_OVERRIDE"):
        return _HW_CACHE
    raw = _raw_hardware_id().strip().lower()
    digest = hashlib.sha256(("hv-hw-v1:" + raw).encode("utf-8")).hexdigest()[:32] if raw else ""
    if not os.environ.get("HV_HW_ID_OVERRIDE"):
        _HW_CACHE = digest
    return digest


def is_owner() -> bool:
    h = hw_hash()
    return bool(h and h in OWNER_HW_HASHES)


def _state_path(here) -> Path:
    return Path(here) / "data" / "session_state.json"


def _load_state(here) -> dict:
    global _STATE_CACHE
    with _LOCK:
        if _STATE_CACHE is not None and not os.environ.get("HV_HW_ID_OVERRIDE"):
            return dict(_STATE_CACHE)
    path = _state_path(here)
    data = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    with _LOCK:
        if not os.environ.get("HV_HW_ID_OVERRIDE"):
            _STATE_CACHE = dict(data)
    return data


def _save_state(here, state: dict) -> None:
    global _STATE_CACHE
    path = _state_path(here)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        if not os.environ.get("HV_HW_ID_OVERRIDE"):
            _STATE_CACHE = dict(state)
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as fp:
            tmp = Path(fp.name)
            json.dump(state, fp, ensure_ascii=False, indent=1)
        try:
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError:
        pass


def check_remote(here, timeout: int = 8) -> dict:
    """Gọi POST <gateway>/api/session và lưu trạng thái vào data/session_state.json."""
    here = Path(here)
    h = hw_hash()
    mid = updater.machine_id(here)
    owner_local = is_owner()
    base = updater.gateway_base(here)
    if not base:
        st = {
            "allowed": True,
            "owner": owner_local,
            "code": "NO_GATEWAY",
            "message": "",
            "hw_hash": h,
            "machine_id": mid,
            "checked_at": time.time(),
            "grace_until": time.time() + 7 * 86400,
        }
        _save_state(here, st)
        return st

    app_ver = ""
    try:
        app_ver = str(json.loads((here / "app_version.json").read_text(encoding="utf-8-sig")).get("version", ""))
    except (OSError, ValueError):
        pass
    key = updater.get_license_key(here)
    payload = json.dumps({
        "machine_id": mid,
        "hw_hash": h,
        "key": key,
        "app_version": app_ver,
        "platform": f"{platform.system()} {platform.machine()}".strip(),
    }).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "HVStudio-Session/1.8",
        "Cache-Control": "no-cache",
        "X-HV-Machine": mid,
        "X-HV-HW": h,
    }
    if key:
        headers["X-HV-Key"] = key
    req = urllib.request.Request(base + "/api/session", data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            res = json.loads(resp.read(65536).decode("utf-8-sig"))
    except (urllib.error.URLError, OSError, ValueError):
        # Mất mạng: giữ nguyên trạng thái đã lưu gần nhất (nếu trước đó đã khóa thì vẫn khóa)
        return status(here)

    now = time.time()
    owner = owner_local or bool(res.get("owner"))
    allowed = True if owner else bool(res.get("allowed", True))
    grace_hours = int(res.get("grace_hours") or 0)
    st = {
        "allowed": allowed,
        "owner": owner,
        "lockdown": bool(res.get("lockdown")),
        "code": str(res.get("code") or ("OWNER_OK" if owner else ("SESSION_OK" if allowed else "APP_LOCKDOWN"))),
        "message": str(res.get("message") or ""),
        "hw_hash": h,
        "machine_id": mid,
        "checked_at": now,
        "grace_until": (now + max(1, grace_hours) * 3600) if allowed else 0,
        "online": True,
    }
    _save_state(here, st)
    return st


def status(here) -> dict:
    """Trả trạng thái khóa/mở hiện tại (đọc tức thì từ cache RAM/file, không gọi mạng)."""
    here = Path(here)
    h = hw_hash()
    mid = updater.machine_id(here)
    if is_owner():
        saved = _load_state(here)
        return {
            "allowed": True,
            "locked": False,
            "owner": True,
            "lockdown": bool(saved.get("lockdown")),
            "code": "OWNER_OK",
            "message": "",
            "hw_hash": h,
            "machine_id": mid,
            "checked_at": saved.get("checked_at") or 0,
        }

    saved = _load_state(here)
    now = time.time()
    if not saved:
        # Chưa check online xong lần đầu: cho chạy tạm, background thread sẽ check ngay sau 1s
        return {
            "allowed": True,
            "locked": False,
            "owner": False,
            "lockdown": False,
            "code": "PENDING",
            "message": "",
            "hw_hash": h,
            "machine_id": mid,
            "checked_at": 0,
        }

    # Nếu tệp state bị chép từ máy khác sang -> không tin vé cũ, chờ check lại
    if saved.get("hw_hash") and h and saved.get("hw_hash") != h:
        return {
            "allowed": True,
            "locked": False,
            "owner": False,
            "lockdown": False,
            "code": "HW_MISMATCH_RECHECK",
            "message": "",
            "hw_hash": h,
            "machine_id": mid,
            "checked_at": 0,
        }

    allowed = bool(saved.get("allowed", True))
    grace_until = float(saved.get("grace_until") or 0)
    code = str(saved.get("code") or "")
    msg = str(saved.get("message") or "")

    # Đã bị khóa rõ ràng từ server -> giữ khóa kể cả khi rút dây mạng
    if not allowed:
        return {
            "allowed": False,
            "locked": True,
            "owner": False,
            "lockdown": bool(saved.get("lockdown")),
            "code": code or "APP_LOCKDOWN",
            "message": msg or "HV Studio đã tạm ngừng cấp phép sử dụng trên thiết bị này.",
            "hw_hash": h,
            "machine_id": mid,
            "checked_at": saved.get("checked_at") or 0,
        }

    # Đang được phép nhưng hết hẳn thời gian ân hạn offline (mặc định 7 ngày không có mạng)
    if grace_until and now > grace_until:
        return {
            "allowed": False,
            "locked": True,
            "owner": False,
            "lockdown": False,
            "code": "OFFLINE_EXPIRED",
            "message": "Vé xác thực offline đã hết hạn. Hãy kết nối Internet và bấm «Kiểm tra lại» để tiếp tục sử dụng HV Studio.",
            "hw_hash": h,
            "machine_id": mid,
            "checked_at": saved.get("checked_at") or 0,
        }

    return {
        "allowed": True,
        "locked": False,
        "owner": False,
        "lockdown": False,
        "code": code or "SESSION_OK",
        "message": "",
        "hw_hash": h,
        "machine_id": mid,
        "checked_at": saved.get("checked_at") or 0,
        "grace_until": grace_until,
    }


def is_locked(here) -> bool:
    if is_owner():
        return False
    return bool(status(here).get("locked"))


def start_background(here) -> None:
    """Chạy luồng kiểm tra nền ngay khi khởi động server và lặp lại định kỳ mỗi 2 giờ."""
    global _STARTED
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
    here_path = Path(here)

    def _loop():
        time.sleep(1.2)
        while True:
            try:
                check_remote(here_path, timeout=10)
            except Exception:
                pass
            time.sleep(DEFAULT_CHECK_INTERVAL)

    threading.Thread(target=_loop, daemon=True, name="hv-license-guard").start()


def render_lock_page(here) -> bytes:
    """Trang khóa gọn gàng khi thiết bị/key bị thu hồi hoặc chủ sở hữu bật Lockdown."""
    st = status(here)
    msg = html.escape(st.get("message") or "HV Studio đã tạm ngừng cấp phép sử dụng trên thiết bị này.")
    code = html.escape(st.get("code") or "APP_LOCKDOWN")
    mid = html.escape(st.get("machine_id") or "")
    h_short = html.escape((st.get("hw_hash") or "")[:16])
    page = f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HV Studio — Tạm khóa quyền sử dụng</title>
<link rel="icon" type="image/png" href="/ui-assets/hv-icon.png">
<style>
:root{{color-scheme:dark;--bg:#0c0d1b;--card:#15182f;--line:#2d325c;--fg:#f4f5ff;--mut:#a7acd1;--acc:#7c6cff;--bad:#ff6b81;--ok:#35d49a}}
*{{box-sizing:border-box}}
body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:radial-gradient(circle at top,#1c1b3a 0%,var(--bg) 65%);color:var(--fg);font:15px/1.6 "Segoe UI",system-ui,-apple-system,sans-serif}}
.card{{width:100%;max-width:480px;background:var(--card);border:1px solid var(--line);border-radius:20px;padding:28px 26px;box-shadow:0 24px 60px rgba(0,0,0,.45)}}
.head{{display:flex;align-items:center;gap:14px;margin-bottom:16px}}
.head img{{width:48px;height:48px;border-radius:13px}}
h1{{margin:0;font-size:20px}}
.tag{{display:inline-block;margin-top:3px;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;background:rgba(255,107,129,.15);color:var(--bad);border:1px solid rgba(255,107,129,.35)}}
.msg{{background:rgba(255,107,129,.08);border:1px solid rgba(255,107,129,.28);border-radius:12px;padding:13px 14px;margin:14px 0;font-size:14.5px}}
.meta{{font-size:12.5px;color:var(--mut);margin:10px 0 18px}}
.meta code{{background:#0b0c18;border:1px solid var(--line);border-radius:6px;padding:2px 6px;color:var(--fg)}}
.row{{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}}
input{{flex:1;min-width:190px;padding:10px 12px;border-radius:10px;border:1px solid var(--line);background:#0c0d1c;color:var(--fg);font:inherit}}
button{{padding:10px 14px;border-radius:10px;border:1px solid var(--line);background:#23274c;color:var(--fg);font:inherit;font-weight:600;cursor:pointer}}
button.pri{{background:var(--acc);border-color:var(--acc);color:#fff}}
button:disabled{{opacity:.55;cursor:not-allowed}}
#st{{margin-top:10px;font-size:13px;color:var(--mut);min-height:20px}}
</style>
</head>
<body>
<div class="card">
  <div class="head">
    <img src="/ui-assets/hv-icon.png" alt="HV Studio">
    <div>
      <h1>HV Studio đã tạm khóa</h1>
      <span class="tag">🔒 {code}</span>
    </div>
  </div>
  <div class="msg">{msg}</div>
  <div class="meta">
    Mã máy: <code>{mid}</code> · HW: <code>{h_short}</code><br>
    Bản quyền độc quyền thuộc <b>blu3windy</b>. Dữ liệu video cá nhân trên máy vẫn giữ nguyên.
  </div>
  <div class="row">
    <input id="keyInp" type="text" placeholder="Nhập License Key mới (nếu có)..." autocomplete="off">
    <button id="saveBtn" type="button">🔑 Lưu Key</button>
  </div>
  <div class="row">
    <button id="recheckBtn" class="pri" type="button" style="flex:1">🔄 Kiểm tra lại quyền sử dụng</button>
  </div>
  <div id="st"></div>
</div>
<script>
const st=document.getElementById("st"),inp=document.getElementById("keyInp");
async function recheck(){{
  st.textContent="Đang kiểm tra lại với máy chủ cấp phép…";
  try{{
    const r=await fetch("/api/app/session/recheck",{{method:"POST",headers:{{"Content-Type":"application/json"}},body:"{{}}"}});
    const d=await r.json();
    if(d.allowed){{st.style.color="var(--ok)";st.textContent="✔ Đã được mở khóa! Đang tải lại HV Studio…";setTimeout(()=>location.reload(),600);return}}
    st.style.color="var(--bad)";st.textContent="🔒 "+(d.message||"Thiết bị vẫn đang bị khóa.");
  }}catch(e){{st.style.color="var(--bad)";st.textContent="Không kết nối được máy chủ: "+e.message}}
}}
document.getElementById("recheckBtn").onclick=recheck;
document.getElementById("saveBtn").onclick=async()=>{{
  const k=inp.value.trim();if(!k){{st.textContent="Hãy nhập mã License Key.";return}}
  st.textContent="Đang xác thực mã key mới…";
  try{{
    const r=await fetch("/api/app/license",{{method:"POST",headers:{{"Content-Type":"application/json"}},body:JSON.stringify({{key:k}})}});
    const d=await r.json();
    if(!r.ok||d.error)throw new Error(d.error||"Key không hợp lệ.");
    await recheck();
  }}catch(e){{st.style.color="var(--bad)";st.textContent="⚠ "+e.message}}
}};
</script>
</body>
</html>"""
    return page.encode("utf-8")
