# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
# Unauthorized copying, modification, rebranding, redistribution, or license bypass is strictly prohibited.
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
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path, PurePosixPath

PROTECTED = ("data", "out", "build", "dist", "media", ".git", ".venv")
KEEP_FILES = ("studio_paths.json", "BUILD_ID", ".build_id")
LIMIT = 80 * 1024 * 1024


class LicenseRequired(ValueError):
    """Cần mã License Key nội bộ (hoặc key bị từ chối) khi kiểm tra/tải bản cập nhật."""

    def __init__(self, message, code="KEY_REQUIRED"):
        super().__init__(message)
        self.code = code


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def _write_machine(here, updates):
    path = Path(here) / "data" / "machine_settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = _read(path)
    for k, v in updates.items():
        if v is None:
            saved.pop(k, None)
        else:
            saved[k] = v
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
        json.dump(saved, stream, ensure_ascii=False)
    try:
        for attempt in range(6):
            try:
                pending.replace(path)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.05 * (attempt + 1))
    finally:
        pending.unlink(missing_ok=True)


def feed_url(here):
    here = Path(here)
    return str(os.environ.get("CLONE_STUDIO_FEED") or _read(here / "data" / "machine_settings.json").get("update_feed")
               or _read(here / "app_version.json").get("feed") or "").strip()


def is_gateway(url, here=None):
    """True nếu địa chỉ cập nhật đi qua cổng Cloudflare License Worker của HV Studio."""
    if not url:
        return False
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if not host or host == "github.com" or host.endswith(".github.com") or host.endswith(".githubusercontent.com"):
        return False
    if host.endswith(".workers.dev") or os.environ.get("HV_LICENSE_GATEWAY") == "1":
        return True
    if here is not None and _read(Path(here) / "app_version.json").get("license_gateway"):
        return True
    return False


def gateway_base(here):
    url = feed_url(here)
    if not is_gateway(url, here):
        return ""
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def machine_id(here):
    here = Path(here)
    saved = _read(here / "data" / "machine_settings.json")
    mid = str(saved.get("machine_id") or "").strip()
    if not mid:
        mid = "hv-" + uuid.uuid4().hex[:16]
        try:
            _write_machine(here, {"machine_id": mid})
        except OSError:
            pass
    return mid


def normalize_key(raw):
    return re.sub(r"\s+", "", str(raw or "")).upper()


def get_license_key(here):
    here = Path(here)
    env_key = normalize_key(os.environ.get("HV_LICENSE_KEY") or "")
    if env_key:
        return env_key
    return normalize_key(_read(here / "data" / "machine_settings.json").get("license_key") or "")


def save_license_key(here, key):
    clean = normalize_key(key)
    _write_machine(here, {"license_key": clean or None})
    return clean


def mask_license_key(key):
    clean = normalize_key(key)
    if not clean:
        return ""
    if len(clean) <= 8:
        return clean[:2] + "****" + clean[-2:]
    return clean[:6] + "****" + clean[-4:]


def license_status(here):
    here = Path(here)
    key = get_license_key(here)
    base = gateway_base(here)
    return {
        "required": bool(base),
        "gateway": base,
        "has_key": bool(key),
        "masked_key": mask_license_key(key),
        "machine_id": machine_id(here),
    }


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


def _hw_hash():
    try:
        import license_guard
        return license_guard.hw_hash()
    except Exception:
        return ""


def _is_owner():
    try:
        import license_guard
        return license_guard.is_owner()
    except Exception:
        return False


def _fetch(url, limit, here=None, method="GET", body=None, extra_headers=None, timeout=30):
    if not _allowed(url):
        raise ValueError("Địa chỉ cập nhật phải là https.")
    headers = {"User-Agent": "HVStudio-Updater/1.8", "Cache-Control": "no-cache"}
    if here is not None and is_gateway(url, here):
        key = get_license_key(here)
        if key:
            headers["X-HV-Key"] = key
        headers["X-HV-Machine"] = machine_id(here)
        hw = _hw_hash()
        if hw:
            headers["X-HV-HW"] = hw
    payload = None
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
    request = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if not _allowed(response.geturl()):
                raise ValueError("Địa chỉ cập nhật chuyển sang đường không an toàn.")
            data = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        raw = b""
        try:
            raw = error.read(16384)
        except OSError:
            pass
        info = {}
        try:
            info = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError:
            pass
        code = str(info.get("code") or "")
        msg = str(info.get("error") or f"HTTP {error.code}")
        if error.code in (401, 403) and (code.startswith("KEY_") or code in ("CLAIM_CLOSED", "APP_LOCKDOWN", "MACHINE_BLOCKED")):
            raise LicenseRequired(msg, code or "KEY_REQUIRED")
        raise ValueError("Không tải được bản cập nhật: " + msg[:200])
    except OSError as error:
        raise ValueError("Không tải được bản cập nhật. Kiểm tra mạng rồi thử lại. (" + str(getattr(error, "reason", error))[:120] + ")")
    if len(data) > limit:
        raise ValueError("Gói cập nhật lớn bất thường, đã dừng.")
    return data


def claim_license_key(here):
    """Tự nhận key miễn phí từ máy chủ trong thời gian chuyển tiếp (khi auto_claim = true)."""
    here = Path(here)
    base = gateway_base(here)
    if not base:
        return ""
    current = str(_read(here / "app_version.json").get("version", "0"))
    try:
        raw = _fetch(
            base + "/api/claim",
            64 * 1024,
            here=here,
            method="POST",
            body={"machine_id": machine_id(here), "app_version": current},
            timeout=15,
        )
        res = json.loads(raw.decode("utf-8-sig"))
        key = normalize_key(res.get("key") or "")
        if res.get("ok") and key:
            save_license_key(here, key)
            return key
    except (LicenseRequired, ValueError, OSError):
        return ""
    return ""


def ensure_license_key(here, auto_claim=True):
    key = get_license_key(here)
    if key:
        return key
    if auto_claim and gateway_base(here):
        return claim_license_key(here)
    return ""


def verify_license_key(here, raw_key):
    here = Path(here)
    key = normalize_key(raw_key)
    if not key:
        raise LicenseRequired("Hãy nhập mã License Key.", "KEY_REQUIRED")
    base = gateway_base(here)
    if not base:
        save_license_key(here, key)
        return {"ok": True, "valid": True, "masked_key": mask_license_key(key), "note": "Đã lưu key."}
    raw = _fetch(
        base + "/api/verify",
        64 * 1024,
        here=here,
        method="POST",
        body={"key": key, "machine_id": machine_id(here)},
        extra_headers={"X-HV-Key": key},
        timeout=20,
    )
    res = json.loads(raw.decode("utf-8-sig"))
    if not res.get("valid"):
        raise LicenseRequired(str(res.get("error") or "Mã License Key không hợp lệ."), str(res.get("code") or "KEY_INVALID"))
    saved = save_license_key(here, res.get("key") or key)
    return {
        "ok": True,
        "valid": True,
        "masked_key": mask_license_key(saved),
        "type": res.get("type", ""),
        "note": res.get("note", ""),
        "expires_at": res.get("expires_at"),
    }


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
    if is_gateway(url, here) and not _is_owner():
        key = ensure_license_key(here, auto_claim=True)
        if not key:
            raise LicenseRequired("Cần nhập mã License Key nội bộ công ty một lần để nhận bản cập nhật mới.", "KEY_REQUIRED")
    try:
        manifest = json.loads(_fetch(url, 1024 * 1024, here=here).decode("utf-8-sig"))
        latest, package, digest = str(manifest["version"]), str(manifest["package"]), str(manifest["sha256"]).lower()
    except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Thông tin bản cập nhật bị hỏng.")
    current = str(_read(here / "app_version.json").get("version", "0"))
    available = _number(latest) > _number(current)
    local = here / "requirements.txt"
    mine = _libraries(local.read_text(encoding="utf-8-sig").splitlines()) if local.exists() else []
    needs_installer = available and "requirements" in manifest and _libraries(manifest["requirements"]) != mine
    result = {"source": "feed", "feed": url, "version": current, "latest_version": latest, "available": available,
              "behind": int(available), "ahead": 0, "dirty": False, "needs_installer": needs_installer,
              "can_update": available and not needs_installer, "package": urllib.parse.urljoin(url, package),
              "sha256": digest, "latest_commit": digest, "notes": str(manifest.get("notes", ""))[:500]}
    if manifest.get("bundle"):
        result["bundle"] = urllib.parse.urljoin(url, str(manifest["bundle"]))
    if manifest.get("commit"):
        result["commit"] = str(manifest["commit"])
    return result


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
    data = _fetch(info["package"], LIMIT, here=here, timeout=120)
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
