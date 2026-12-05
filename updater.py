"""Cập nhật như app thường: đọc latest.json ở một địa chỉ web, tải gói mã nguồn mới, kiểm SHA-256, chép đè rồi mở lại.

Dành cho bản cài (không cần Git, không đăng nhập). Bản clone mã nguồn vẫn cập nhật bằng Git (app_manager).
Địa chỉ nhận bản mới: biến CLONE_STUDIO_FEED > data/machine_settings.json "update_feed" > app_version.json "feed".
Gói chỉ thay mã nguồn; data/, out/, build/, studio_paths.json không bao giờ bị đụng. Thư viện đổi thì phải dùng bộ cài mới.
Cách phát một bản: packaging/make_update.py.
"""
import hashlib
import io
import ipaddress
import json
import os
import shutil
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

PROTECTED = ("data", "out", "build", "dist", "media", ".git", ".venv")
KEEP_FILES = ("studio_paths.json", "BUILD_ID", ".build_id")
LIMIT = 80 * 1024 * 1024


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def feed_url(here):
    here = Path(here)
    return str(os.environ.get("CLONE_STUDIO_FEED") or _read(here / "data" / "machine_settings.json").get("update_feed")
               or _read(here / "app_version.json").get("feed") or "").strip()


def _allowed(url):
    """https ở đâu cũng được; http chỉ trong máy này hoặc trong mạng riêng Tailscale (để thử)."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https":
        return True
    if parts.scheme != "http":
        return False
    if parts.hostname == "localhost":
        return True
    try:
        address = ipaddress.ip_address(parts.hostname or "")
    except ValueError:
        return False
    return address.is_loopback or address in ipaddress.ip_network("100.64.0.0/10")


def _fetch(url, limit):
    if not _allowed(url):
        raise ValueError("Địa chỉ cập nhật phải là https.")
    request = urllib.request.Request(url, headers={"User-Agent": "CloneStudio-Updater", "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if not _allowed(response.geturl()):
                raise ValueError("Địa chỉ cập nhật chuyển sang đường không an toàn.")
            data = response.read(limit + 1)
    except OSError as error:
        raise ValueError("Không tải được bản cập nhật. Kiểm tra mạng rồi thử lại. (" + str(getattr(error, "reason", error))[:120] + ")")
    if len(data) > limit:
        raise ValueError("Gói cập nhật lớn bất thường, đã dừng.")
    return data


def _number(version):
    try:
        return tuple(int(part) for part in str(version).split("."))
    except ValueError:
        raise ValueError("Số phiên bản không hợp lệ: " + str(version)[:20])


def _libraries(lines):
    return sorted(line.strip() for line in lines if line.strip() and not line.strip().startswith("#"))


def check(here):
    here = Path(here)
    url = feed_url(here)
    if not url:
        raise ValueError("Bản cài này chưa được gắn nơi nhận bản cập nhật.")
    try:
        manifest = json.loads(_fetch(url, 1024 * 1024).decode("utf-8-sig"))
        latest, package, digest = str(manifest["version"]), str(manifest["package"]), str(manifest["sha256"]).lower()
    except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Thông tin bản cập nhật bị hỏng.")
    current = str(_read(here / "app_version.json").get("version", "0"))
    available = _number(latest) > _number(current)
    local = here / "requirements.txt"
    mine = _libraries(local.read_text(encoding="utf-8-sig").splitlines()) if local.exists() else []
    needs_installer = available and "requirements" in manifest and _libraries(manifest["requirements"]) != mine
    return {"source": "feed", "feed": url, "version": current, "latest_version": latest, "available": available,
            "behind": int(available), "ahead": 0, "dirty": False, "needs_installer": needs_installer,
            "can_update": available and not needs_installer, "package": urllib.parse.urljoin(url, package),
            "sha256": digest, "latest_commit": digest, "notes": str(manifest.get("notes", ""))[:500]}


def _members(bundle):
    for info in bundle.infolist():
        if info.is_dir():
            continue
        name = PurePosixPath(info.filename)
        if "\\" in info.filename or ":" in info.filename or name.is_absolute() or ".." in name.parts:
            raise ValueError("Gói cập nhật có đường dẫn lạ, đã dừng.")
        if name.parts[0].lower() in PROTECTED or name.as_posix() in KEEP_FILES:
            raise ValueError("Gói cập nhật định ghi vào dữ liệu người dùng, đã dừng.")
        yield info, name.as_posix()


def restore_snapshot(here, snapshot):
    snapshot = Path(snapshot)
    plan = _read(snapshot / "_recovery-plan.json").get("files", {})
    for name, existed in plan.items():
        target = Path(here) / name
        if existed:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(snapshot / name, target)
        else:
            target.unlink(missing_ok=True)


def install(here, info, progress, snapshot=None):
    """Tải, kiểm, rồi chép đè. Lỗi giữa chừng thì trả lại đúng các file cũ."""
    here = Path(here)
    progress("downloading", "Đang tải bản " + info["latest_version"] + "…")
    data = _fetch(info["package"], LIMIT)
    if hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise ValueError("Gói tải về không khớp mã kiểm tra. Thử lại sau.")
    with tempfile.TemporaryDirectory(prefix="clone-update-") as folder:
        stage = Path(folder)
        names = []
        with zipfile.ZipFile(io.BytesIO(data)) as bundle:
            for member, name in _members(bundle):
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(bundle.read(member))
                if name.endswith(".py"):
                    compile(target.read_bytes(), name, "exec")   # chỉ kiểm cú pháp, không chạy
                names.append(name)
        if "server.py" not in names or str(_read(stage / "app_version.json").get("version")) != info["latest_version"]:
            raise ValueError("Gói cập nhật không đúng bản đã công bố.")
        progress("installing", "Đang cài bản " + info["latest_version"] + "…")
        backup = Path(snapshot) if snapshot is not None else here / "build" / "update-backup"
        shutil.rmtree(backup, ignore_errors=True)
        if snapshot is not None:
            file_plan = {name: (here / name).is_file() for name in names}
            backup.mkdir(parents=True, exist_ok=True)
            for name, existed in file_plan.items():
                if existed:
                    (backup / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(here / name, backup / name)
            (backup / "_recovery-plan.json").write_text(json.dumps({"files": file_plan}), encoding="utf-8")
        changed = []
        try:
            for name in sorted(names, key=lambda n: n == "app_version.json"):   # số phiên bản đổi sau cùng
                target = here / name
                existed = target.is_file()
                if existed and snapshot is None:
                    (backup / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, backup / name)
                target.parent.mkdir(parents=True, exist_ok=True)
                pending = target.with_name(target.name + ".new")
                shutil.copyfile(stage / name, pending)
                os.replace(pending, target)
                changed.append((name, existed))
        except OSError:
            for name, existed in reversed(changed):
                if existed:
                    shutil.copy2(backup / name, here / name)
                else:
                    (here / name).unlink(missing_ok=True)
            raise ValueError("Không ghi được bản mới; app vẫn ở bản cũ.")
    return len(names)
