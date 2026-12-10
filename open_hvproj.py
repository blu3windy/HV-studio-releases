"""Windows / CLI double-click opener for .hvproj (HV Studio portable project) files.

Invoked automatically by Windows Explorer when double-clicking any *.hvproj file:
1. Ensures HV Studio local server (127.0.0.1:8780) is running (launches it silently if stopped).
2. POSTs the local file path to /api/project/package/open-local to import & unpack all layers.
3. Opens the imported project directly on the /pro timeline in the user's browser.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("CLONE_STUDIO_PORT") or "8780")
BASE = f"http://127.0.0.1:{PORT}"


def _alert(title: str, msg: str, error: bool = False) -> None:
    if os.name == "nt":
        try:
            import ctypes
            flags = 0x10 if error else 0x40
            ctypes.windll.user32.MessageBoxW(0, str(msg), str(title), flags)
            return
        except Exception:
            pass
    print(f"[{title}] {msg}", file=sys.stderr if error else sys.stdout)


def _server_alive(timeout: float = 1.2) -> bool:
    try:
        with urllib.request.urlopen(f"{BASE}/api/app/version", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _start_server() -> None:
    root = HERE.parent
    exe = root / "CloneStudio.exe"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    if os.name == "nt" and exe.is_file():
        subprocess.Popen([str(exe), "--no-browser"], cwd=str(root), creationflags=flags)
        return
    # Dev / source install fallback
    py = Path(sys.executable)
    pw = py.with_name("pythonw.exe")
    runner = str(pw if (os.name == "nt" and pw.is_file()) else py)
    subprocess.Popen([runner, str(HERE / "server.py")], cwd=str(HERE), creationflags=flags)


def _ensure_server(wait_seconds: float = 18.0) -> bool:
    if _server_alive():
        return True
    try:
        _start_server()
    except Exception:
        return False
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        if _server_alive(timeout=1.0):
            return True
        time.sleep(0.45)
    return False


def open_file(raw_path: str) -> int:
    p = Path(raw_path).expanduser().resolve()
    if not p.is_file():
        _alert("HV Studio", f"Không tìm thấy file dự án:\n{p}", error=True)
        return 1
    if not _ensure_server():
        _alert("HV Studio", "Không khởi động được HV Studio (cổng 8780). Hãy mở HV Studio trước rồi bấm đúp lại file .hvproj.", error=True)
        return 1

    payload = json.dumps({"path": str(p)}).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}/api/project/package/open-local",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode("utf-8")).get("error") or str(e)
        except Exception:
            err = str(e)
        _alert("HV Studio — Không mở được file .hvproj", err, error=True)
        return 1
    except Exception as e:
        _alert("HV Studio — Lỗi kết nối", f"Không nhập được file .hvproj:\n{e}", error=True)
        return 1

    if not data.get("ok") or not data.get("url"):
        _alert("HV Studio", data.get("error") or "Không mở được file dự án.", error=True)
        return 1

    webbrowser.open(BASE + data["url"])
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        _alert("HV Studio", "Kéo thả hoặc bấm đúp vào một file .hvproj để mở bằng HV Studio.")
        return 0
    return open_file(args[0])


if __name__ == "__main__":
    sys.exit(main())
