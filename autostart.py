"""Tự mở HV Studio khi bật máy, để link localhost luôn chạy và luôn ở cổng cố định (8780).

Người dùng chỉ bấm một nút "Bật" trong app; không cần quyền quản trị:
- Windows: một dòng trong khóa Run của chính người dùng (HKCU). Lúc đăng nhập, pythonw chạy `autostart.py --run`,
  file này mở CloneStudio.exe ở chế độ không mở trình duyệt.
- Mac: một LaunchAgent trong ~/Library/LaunchAgents, cùng nhãn và cùng cấu hình với dịch vụ Studio đang chạy.
Chỉ bản cài mới có (có CloneStudio.exe hoặc dịch vụ Mac). Bản chạy từ mã nguồn không có nút này.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = os.environ.get("CLONE_STUDIO_AUTOSTART_VALUE") or "HVStudio"   # chỉ test đổi tên để khỏi đụng mục thật


def _windows_parts(here):
    root = Path(here).resolve().parent
    exe, pythonw = root / "CloneStudio.exe", root / "runtime" / "python" / "pythonw.exe"
    return (exe, pythonw) if exe.is_file() and pythonw.is_file() else None


def _mac_home():
    home = os.environ.get("CLONE_STUDIO_HOME")
    return Path(home) if home and Path(sys.executable).parents[2:] else None


def kind(here=HERE):
    if os.name == "nt":
        return "windows" if _windows_parts(here) else ""
    if sys.platform == "darwin" and _mac_home():
        return "mac"
    return ""


def windows_command(here=HERE):
    exe, pythonw = _windows_parts(here)
    return f'"{pythonw}" "{Path(here).resolve() / "autostart.py"}" --run'


def _mac_plist(home=None):
    import macos_service
    folder = Path(home or Path.home()) / "Library" / "LaunchAgents"
    return folder / (macos_service.label_for(_mac_home()) + ".plist")


def _mac_payload(port):
    import macos_service
    return macos_service.configuration(_mac_home(), sys.executable, port)


def _asked_file(here):
    return Path(here) / "data" / "autostart.json"


def asked(here=HERE):
    try:
        return bool(json.loads(_asked_file(here).read_text(encoding="utf-8")).get("asked"))
    except (OSError, ValueError):
        return False


def mark_asked(here=HERE):
    target = _asked_file(here)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"asked": True}), encoding="utf-8")


def enabled(here=HERE, home=None):
    which = kind(here)
    if which == "windows":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                return bool(winreg.QueryValueEx(key, VALUE)[0])
        except OSError:
            return False
    if which == "mac":
        return _mac_plist(home).is_file()
    return False


def state(here=HERE, home=None):
    which = kind(here)
    return {"available": bool(which), "kind": which, "enabled": enabled(here, home) if which else False, "asked": asked(here)}


def set_enabled(on, here=HERE, port=8780, home=None):
    which = kind(here)
    if not which:
        raise ValueError("Bản chạy từ mã nguồn không có mục tự mở khi bật máy.")
    if which == "windows":
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if on:
                winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, windows_command(here))
            else:
                try:
                    winreg.DeleteValue(key, VALUE)
                except OSError:
                    pass
    else:
        import plistlib
        target = _mac_plist(home)
        if on:
            target.parent.mkdir(parents=True, exist_ok=True)
            pending = target.with_suffix(".tmp")
            pending.write_bytes(plistlib.dumps(_mac_payload(port)))
            pending.replace(target)
        else:
            target.unlink(missing_ok=True)
    mark_asked(here)
    return state(here, home)


def refresh(here=HERE, port=8780, home=None):
    """Máy đã bật mà thư mục cài đổi chỗ (cài lại, chuyển ổ): ghi lại cho đúng đường dẫn mới."""
    which = kind(here)
    if not which or not enabled(here, home):
        return False
    if which == "windows":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if winreg.QueryValueEx(key, VALUE)[0] == windows_command(here):
                return False
    set_enabled(True, here, port, home)
    return True


def run_at_login(here=HERE):
    """Windows, lúc đăng nhập: mở Studio chạy nền (không bật trình duyệt, không hiện cửa sổ)."""
    parts = _windows_parts(here)
    if not parts:
        return 1
    exe = parts[0]
    subprocess.Popen([str(exe)], cwd=str(exe.parent), env=dict(os.environ, CLONE_STUDIO_NO_OPEN="1"),
                     creationflags=0x08000000 | 0x00000008, close_fds=True)   # CREATE_NO_WINDOW | DETACHED_PROCESS
    return 0


if __name__ == "__main__":
    sys.exit(run_at_login() if "--run" in sys.argv else 0)
