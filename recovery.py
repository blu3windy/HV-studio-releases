"""Recovery runner copied out of the files replaced by an app update."""
import contextlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import urllib.request
import webbrowser

import updater
import user_repo


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False)
    try:
        for attempt in range(6):
            try:
                pending.replace(path)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(.05 * (attempt + 1))
    finally:
        pending.unlink(missing_ok=True)


def _copy_runtime_on_older_mac(home, python):
    """A legacy Mac launcher points at the .app bundle, possibly on a translocated mount."""
    source = python.parents[2]
    target = home / "recovery-runtime"
    if not (target / "python/bin/python3").is_file():
        with tempfile.TemporaryDirectory(prefix="recovery-runtime-", dir=home) as temp:
            staged = Path(temp) / "runtime"
            shutil.copytree(source, staged, symlinks=True)
            model = os.environ.get("CLONE_STUDIO_BG_MODEL")
            if model and Path(model).is_file():
                (staged / "models").mkdir(exist_ok=True)
                shutil.copy2(model, staged / "models/u2net_human_seg.onnx")
            try:
                staged.rename(target)
            except OSError:
                if not (target / "python/bin/python3").is_file():
                    raise
    return target / "python/bin/python3"


def _desktop():
    if os.name == "nt":
        import winreg
        try:
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as folder:
                return Path(os.path.expandvars(winreg.QueryValueEx(folder, "Desktop")[0]))
        except OSError:
            pass
    return Path.home() / "Desktop"


def supported(here):
    if not os.environ.get("CLONE_STUDIO_HOME"):
        return False
    override = os.environ.get("CLONE_STUDIO_RECOVERY")
    if override in ("0", "1"):
        return override == "1"
    if os.name == "nt":
        return (Path(here).parent / "CloneStudio.exe").is_file()
    return sys.platform == "darwin" and (
        ".app/" in sys.executable
        or Path(sys.executable).resolve().is_relative_to(Path(os.environ["CLONE_STUDIO_HOME"]).resolve() / "runtime")
    )


def _write_desktop_shortcut(python, safe):
    try:
        desktop = _desktop()
        if not desktop.is_dir():
            return
        if os.name == "nt":
            shortcut = desktop / "HV Studio - Recovery.cmd"
            command = f'"{python}" "{safe / "recovery.py"}"'.replace("%", "%%")
            shortcut.write_bytes(("@echo off\r\nsetlocal DisableDelayedExpansion\r\nchcp 65001 >nul\r\n" + command +
                                  "\r\nif errorlevel 1 pause\r\n").encode("utf-8"))
        else:
            shortcut = desktop / "HV Studio - Recovery.command"
            shortcut.write_text("#!/bin/sh\nexec " + shlex.join([str(python), str(safe / "recovery.py")]) + "\n", encoding="utf-8")
            shortcut.chmod(0o755)
    except OSError:
        pass


def configure(here, port, create_shortcut=True):
    home = os.environ.get("CLONE_STUDIO_HOME")
    if not home:
        return None
    here, home = Path(here).resolve(), Path(home).resolve()
    python = Path(sys.executable)
    if sys.platform == "darwin" and any(p.endswith(".app") for p in python.parts):
        python = _copy_runtime_on_older_mac(home, python)
    if os.name == "nt" and python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    safe = home / "recovery"
    safe.mkdir(parents=True, exist_ok=True)
    for name in ("recovery.py", "updater.py", "user_repo.py"):
        src = here / name
        target = safe / name
        if src.is_file() and (not target.is_file() or target.read_bytes() != src.read_bytes()):
            scratch = target.with_suffix(".new")
            shutil.copy2(src, scratch)
            scratch.replace(target)
    write_json(safe / "config.json", {"app": str(here), "python": str(python), "home": str(home), "port": int(port)})
    if create_shortcut and os.environ.get("CLONE_STUDIO_RECOVERY_NO_SHORTCUT") != "1":
        # Tạo lối tắt Desktop trên luồng nền riêng để macOS TCC không bao giờ treo luồng cập nhật OTA
        if os.name == "nt":
            _write_desktop_shortcut(python, safe)
        else:
            threading.Thread(target=_write_desktop_shortcut, args=(python, safe), daemon=True).start()
    return safe, python


def _popen_options():
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}


def hand_over(safe, python, token):
    with (safe / "recovery.log").open("a", encoding="utf-8") as log:
        subprocess.Popen([str(python), str(safe / "recovery.py"), "--from-studio", token],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, **_popen_options())


@contextlib.contextmanager
def _exclusive(path):
    with path.open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Runtime:
    def __init__(self, config):
        self.app = Path(config["app"])
        self.python = Path(config["python"])
        self.home = Path(config["home"])
        self.base = f"http://127.0.0.1:{config['port']}"
        self.port = config["port"]
        self.child = None
        self.service = ""
        self.plist = self.home / "agent.plist"
        if sys.platform == "darwin" and self.plist.is_file():
            import plistlib
            job = plistlib.loads(self.plist.read_bytes())
            label = job.get("Label", "")
            if label.startswith("com.clonestudio.agent.") and Path(job["WorkingDirectory"]).resolve() == self.app.resolve():
                self.domain = "gui/" + str(os.getuid())
                self.service = self.domain + "/" + label

    def _fetch(self, path):
        request = urllib.request.Request(self.base + path)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=4) as response:
            return response.read()

    def own(self):
        try:
            return Path(json.loads(self._fetch("/api/agent"))["dir"]).resolve() == self.app.resolve()
        except (OSError, KeyError, ValueError):
            return False

    def healthy(self, version):
        if not self.own():
            return False
        try:
            ver = json.loads(self._fetch("/api/app/version"))
            active_ver = ver.get("running_version") or ver.get("version")
            return (active_ver == version
                    and bool(self._fetch("/pro")) and bool(self._fetch("/kho-sang-tao")))
        except (OSError, KeyError, ValueError):
            return False

    def _service_pid(self):
        """Return currently running main PID of the macOS LaunchAgent service, or None."""
        res = subprocess.run(["/bin/launchctl", "print", self.service], capture_output=True, text=True)
        if res.returncode != 0:
            return None
        m = re.search(r"\bpid\s*=\s*(\d+)", res.stdout or "")
        return int(m.group(1)) if m else None

    def wait_for_port(self):
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), .2).close()
            except OSError:
                return
            time.sleep(.2)
        raise RuntimeError("Cổng Studio vẫn có tiến trình đang chạy.")

    def launch(self):
        if self.service:
            probe = subprocess.run(["/bin/launchctl", "print", self.service], capture_output=True, text=True)
            loaded = probe.returncode == 0
            if loaded:
                # If launchd KeepAlive respawned the stale pre-update server while files were extracting,
                # cleanly terminate ONLY that old server PID (never bootout recovery.py itself!) before kickstart.
                m = re.search(r"\bpid\s*=\s*(\d+)", probe.stdout or "")
                old_pid = int(m.group(1)) if m else None
                if old_pid and old_pid != os.getpid():
                    try:
                        os.kill(old_pid, signal.SIGTERM)
                    except OSError:
                        pass
                    for _ in range(40):
                        try:
                            os.kill(old_pid, 0)
                        except OSError:
                            break
                        time.sleep(.15)
            command = (["kickstart", self.service] if loaded else ["bootstrap", self.domain, str(self.plist)])
            result = subprocess.run(["/bin/launchctl", *command], capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError("Không mở lại được dịch vụ Studio: " + result.stderr.strip())
            return
        bin_folder = self.python.parents[2] / "bin" if sys.platform == "darwin" else self.python.parents[1] / "ffmpeg"
        env = {**os.environ, "CLONE_STUDIO_PORT": str(self.port), "CLONE_STUDIO_HOME": str(self.home),
               "PATH": str(bin_folder) + os.pathsep + os.environ.get("PATH", ""), "PYTHONNOUSERSITE": "1"}
        for key in ("CLONE_STUDIO_LAUNCHD", "PYTHONPATH", "PYTHONHOME"):
            env.pop(key, None)
        model = self.python.parents[2] / "models/u2net_human_seg.onnx"
        if sys.platform == "darwin" and model.is_file():
            env["CLONE_STUDIO_BG_MODEL"] = str(model)
        log = self.home / "agent.log" if sys.platform == "darwin" else self.app / "data/agent.log"
        with log.open("ab") as output:
            self.child = subprocess.Popen([str(self.python), "-u", "server.py"], cwd=self.app, env=env,
                                          stdin=subprocess.DEVNULL, stdout=output, stderr=output, **_popen_options())

    def stop_candidate(self):
        if self.service:
            subprocess.run(["/bin/launchctl", "bootout", self.service], capture_output=True, timeout=15)
        elif self.child is not None and self.child.poll() is None:
            self.child.terminate()
            self.child.wait(timeout=10)
        self.wait_for_port()

    def boot(self, version):
        self.launch()
        for _ in range(90):
            if self.healthy(version):
                return
            if self.child is not None and self.child.poll() is not None:
                break
            time.sleep(.5)
        raise RuntimeError(f"Studio {version} không khởi động được.")


def release_key(info):
    return info.get("latest_commit") or info.get("latest_version")


def blocked(here, info):
    home = os.environ.get("CLONE_STUDIO_HOME")
    release = release_key(info)
    return bool(home and release and updater._read(Path(home) / "recovery/rejected.json").get("release") == release)


def recover(safe, runtime):
    app = runtime.app
    checkpoint = safe / "checkpoint.json"
    status = app / "data/app_update.json"

    def progress(phase, message, **extra):
        write_json(status, {"phase": phase, "message": message, "updated": time.time(), **extra})
        print(message, flush=True)

    def rollback(pending, reject=True):
        runtime.stop_candidate()
        if pending["source"] == "repo":
            user_repo.git(app, "reset", "--keep", pending["previous_commit"])
        else:
            updater.restore_snapshot(app, safe / pending["backup"])
        if reject:
            write_json(safe / "rejected.json", {"release": pending["release"]})
        progress("restoring", "Bản mới không chạy được. Đang mở lại bản trước đó…")
        runtime.boot(pending["version"])
        checkpoint.unlink(missing_ok=True)
        if "backup" in pending:
            shutil.rmtree(safe / pending["backup"], ignore_errors=True)
        progress("error", "Đã mở lại bản đang dùng. Có thể dùng Cập nhật khi bản vá tiếp theo được phát hành.")

    pending = updater._read(checkpoint)
    if pending:
        rollback(pending)
        return
    old = updater._read(app / "app_version.json").get("version", "0")
    source = "repo" if user_repo.is_user_repo(app) else "feed"
    info = None
    try:
        info = user_repo.check(app) if source == "repo" else updater.check(app)
        if info["available"] and not blocked(app, info):
            if info.get("needs_installer"):
                raise ValueError("Bản mới đổi runtime. Phiên bản hiện tại vẫn có thể mở lại.")
            pending = {"source": source, "version": old, "release": release_key(info)}
            if source == "repo":
                user_repo.save_mine(app)
                pending["previous_commit"] = user_repo.git(app, "rev-parse", "HEAD")
            else:
                pending["backup"] = "snapshot-" + uuid.uuid4().hex
            write_json(checkpoint, pending)
            if source == "repo":
                user_repo.install(app, info, progress, str(runtime.python), install_dependencies=False)
            else:
                updater.install(app, info, progress, snapshot=safe / pending["backup"])
        else:
            info = None
    except Exception as error:
        if pending:
            rollback(pending, reject=False)
        else:
            runtime.boot(old)
        progress("error", str(error), prompt=getattr(error, "prompt", ""))
        return

    target = info["latest_version"] if info else old
    try:
        progress("verifying", f"Đang mở Studio {target} để kiểm tra…")
        runtime.boot(target)
    except Exception:
        if pending:
            rollback(pending)
        else:
            runtime.stop_candidate()
            raise
    else:
        checkpoint.unlink(missing_ok=True)
        if pending and "backup" in pending:
            shutil.rmtree(safe / pending["backup"], ignore_errors=True)
        progress("done", f"Studio {target} đã mở.")


def main():
    safe = Path(__file__).resolve().parent
    config = json.loads((safe / "config.json").read_text(encoding="utf-8"))
    os.environ["CLONE_STUDIO_HOME"] = config["home"]
    runtime = Runtime(config)
    automatic = len(sys.argv) == 3 and sys.argv[1] == "--from-studio"
    with _exclusive(safe / "recovery.lock"):
        if automatic:
            request = safe / "update-request"
            if not request.is_file() or request.read_text(encoding="ascii") != sys.argv[2]:
                raise RuntimeError("Yêu cầu cập nhật đã hết hiệu lực.")
            request.unlink()
            runtime.wait_for_port()
        elif runtime.own():
            if not os.environ.get("CLONE_STUDIO_NO_OPEN"):
                webbrowser.open(runtime.base)
            return
        else:
            runtime.wait_for_port()
        recover(safe, runtime)
        if not automatic and not os.environ.get("CLONE_STUDIO_NO_OPEN"):
            webbrowser.open(runtime.base)


if __name__ == "__main__":
    if os.name == "nt":
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        main()
    except Exception as error:
        print(f"Khôi phục Studio: {error}", file=sys.stderr)
        sys.exit(1)
