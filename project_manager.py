"""Project recency, recoverable deletion, render history and local file shortcuts."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import uuid

LOCK = threading.RLock()


class ProjectError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def name_key(name):
    return re.sub(r"[^\w\-]", "_", str(name))


def revision(raw):
    return hashlib.sha256(raw).hexdigest()


def normalize_folder(value):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(value or "")).strip()
    s = re.sub(r"\s+", " ", s)[:40].strip()
    if s.casefold() in ("", "all", "tat ca", "tất cả", "chung", "default"):
        return ""
    return s


def _folders_file(data_root):
    return Path(data_root) / "project_folders.json"


def _read_folder_store(data_root):
    fp = _folders_file(data_root)
    if not fp.is_file():
        return {}
    try:
        data = json.loads(fp.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_folder_store(data_root, store):
    from app_manager import atomic
    atomic(_folders_file(data_root), store)


def folders_for(product, project_root, data_root):
    from studio_paths import DEFAULT_PRODUCT
    pid = str(product or DEFAULT_PRODUCT)
    found = {}
    for name in _read_folder_store(data_root).get(pid, []):
        clean = normalize_folder(name)
        if clean:
            found.setdefault(clean.casefold(), clean)
    for path in Path(project_root).glob("*.json"):
        if path.name.startswith("._"):
            continue
        try:
            proj = json.loads(path.read_bytes())
        except (OSError, ValueError, UnicodeError):
            continue
        if isinstance(proj, dict) and (proj.get("product") or DEFAULT_PRODUCT) == pid:
            clean = normalize_folder(proj.get("folder"))
            if clean:
                found.setdefault(clean.casefold(), clean)
    return sorted(found.values(), key=lambda x: (0 if x.casefold() == "organic" else 1, x.casefold()))


def create_folder(body, project_root, data_root):
    from studio_paths import DEFAULT_PRODUCT
    pid = str(body.get("product") or DEFAULT_PRODUCT)
    folder = normalize_folder(body.get("folder") or body.get("name"))
    if not folder:
        raise ProjectError("Nhập tên thư mục hợp lệ (ví dụ: Organic, TikTok, Test).")
    with LOCK:
        store = _read_folder_store(data_root)
        cur = [normalize_folder(x) for x in store.get(pid, []) if normalize_folder(x)]
        if not any(x.casefold() == folder.casefold() for x in cur):
            cur.append(folder)
            store[pid] = cur
            _write_folder_store(data_root, store)
    return {"ok": True, "product": pid, "folder": folder, "folders": folders_for(pid, project_root, data_root)}


def delete_folder(body, project_root, data_root):
    from studio_paths import DEFAULT_PRODUCT
    from app_manager import atomic
    pid = str(body.get("product") or DEFAULT_PRODUCT)
    folder = normalize_folder(body.get("folder") or body.get("name"))
    if not folder:
        raise ProjectError("Không thể xóa thư mục mặc định.")
    moved = 0
    with LOCK:
        store = _read_folder_store(data_root)
        cur = [x for x in store.get(pid, []) if normalize_folder(x).casefold() != folder.casefold()]
        store[pid] = cur
        _write_folder_store(data_root, store)
        for path in Path(project_root).glob("*.json"):
            if path.name.startswith("._"):
                continue
            try:
                proj = json.loads(path.read_bytes())
            except (OSError, ValueError, UnicodeError):
                continue
            if isinstance(proj, dict) and (proj.get("product") or DEFAULT_PRODUCT) == pid and normalize_folder(proj.get("folder")).casefold() == folder.casefold():
                proj["folder"] = ""
                atomic(path, proj)
                moved += 1
    return {"ok": True, "product": pid, "folder": folder, "moved": moved, "folders": folders_for(pid, project_root, data_root)}


def set_folder(body, project_root, data_root):
    from studio_paths import DEFAULT_PRODUCT
    from app_manager import atomic
    name = name_key(body.get("name") or "")
    if not name:
        raise ProjectError("Thiếu tên dự án.")
    folder = normalize_folder(body.get("folder"))
    with LOCK:
        target = Path(project_root) / (name + ".json")
        if not target.is_file():
            raise ProjectError("Không tìm thấy dự án.", 404)
        proj = json.loads(target.read_bytes())
        if not isinstance(proj, dict):
            raise ProjectError("File dự án không hợp lệ.")
        pid = str(proj.get("product") or DEFAULT_PRODUCT)
        proj["folder"] = folder
        atomic(target, proj)
        if folder:
            store = _read_folder_store(data_root)
            cur = [normalize_folder(x) for x in store.get(pid, []) if normalize_folder(x)]
            if not any(x.casefold() == folder.casefold() for x in cur):
                cur.append(folder)
                store[pid] = cur
                _write_folder_store(data_root, store)
    return {"ok": True, "name": name, "product": pid, "folder": folder, "folders": folders_for(pid, project_root, data_root)}


def output_roots(output_root):
    from studio_paths import FINAL_ADS, FINAL_FOLDERS, FINAL_ORGANIC, FINAL_OUTPUT
    return list(dict.fromkeys([
        Path(output_root).resolve(),
        FINAL_OUTPUT.resolve(),
        FINAL_ADS.resolve(),
        FINAL_ORGANIC.resolve(),
        FINAL_FOLDERS.resolve(),
    ]))


def _iter_mp4s(root):
    root = Path(root)
    if not root.is_dir():
        return
    yield from root.glob("*.mp4")
    # Canonical depth-2: FINAL_ADS/<product>/<project>/*.mp4 and FINAL_ORGANIC/<product>/<project>/*.mp4
    if root.name.upper() in ("FINAL_ADS", "FINAL_ORGANIC"):
        yield from root.glob("*/*/*.mp4")
    elif root.name.upper() == "FINAL_FOLDERS":
        yield from root.glob("*/*/*/*.mp4")


def output_file(filename, output_root):
    if Path(filename).name != filename:
        raise ProjectError("Tên file không hợp lệ.")
    roots = output_roots(output_root)
    candidates = []
    for root in roots:
        direct = root / filename
        if direct.is_file():
            candidates.append(direct)
        elif root.name.upper() in ("FINAL_ADS", "FINAL_ORGANIC") and root.is_dir():
            candidates.extend(p for p in root.glob(f"*/*/{filename}") if p.is_file())
        elif root.name.upper() == "FINAL_FOLDERS" and root.is_dir():
            candidates.extend(p for p in root.glob(f"*/*/*/{filename}") if p.is_file())
    return str(max(candidates, key=lambda p: p.stat().st_mtime)) if candidates else str(roots[0] / filename)


def render_files(name, output_root):
    prefix = re.sub(r"[^A-Za-z0-9_\-]", "_", name or "")
    pattern = re.compile(re.escape(prefix) + r"(?:_\d{6})?(?:_HVR[0-9A-F]{6})?_(preview|final)(?:_nobgm)?\.mp4$", re.I)
    files = []
    for path in (p for root in output_roots(output_root) for p in _iter_mp4s(root)):
        match = pattern.fullmatch(path.name)
        in_final_dir = (
            name is not None
            and path.parent.name.lower() == prefix.lower()
            and any(anc.name.upper() in ("FINAL_ADS", "FINAL_ORGANIC", "FINAL_FOLDERS") for anc in path.parents[:4])
        )
        if match or in_final_dir or name is None:
            stat = path.stat()
            kind = match[1].lower() if match else ("final" if (in_final_dir or "_final" in path.stem.lower()) else "preview")
            files.append({"name": path.name, "url": "/out/" + path.name,
                          "kind": kind, "modified": stat.st_mtime, "size": stat.st_size})
    newest = {}
    for item in files:
        if item["name"] not in newest or item["modified"] > newest[item["name"]]["modified"]:
            newest[item["name"]] = item
    return sorted(newest.values(), key=lambda item: (-item["modified"], item["name"]))


def projects(project_root, output_root):
    result = []
    from studio_paths import DEFAULT_PRODUCT
    for path in Path(project_root).glob("*.json"):
        if path.name.startswith("._"):   # macOS AppleDouble files on exFAT drives
            continue
        try:
            raw = path.read_bytes()
            stat = path.stat()
        except FileNotFoundError:
            continue
        try:
            project = json.loads(raw)
            valid = isinstance(project, dict) and isinstance(project.get("slots"), list)
        except (ValueError, UnicodeError):
            project, valid = {}, False
        files = render_files(path.stem, output_root)
        slots = project.get("slots", []) if valid else []
        result.append({"name": path.stem, "modified": stat.st_mtime, "revision": revision(raw),
                       "product": (project.get("product") if valid else None) or DEFAULT_PRODUCT,
                       "folder": normalize_folder(project.get("folder")) if valid else "",
                       "comp": (project.get("comp") if valid else "") or "",
                       "valid": valid, "scenes": len(slots),
                       "duration": max((slot.get("b", 0) for slot in slots), default=0),
                       "renderCount": len(files), "latestRender": files[0] if files else None})
    return sorted(result, key=lambda item: (-item["modified"], item["name"].casefold()))


def trash_root(data_root):
    folder = Path(data_root) / "project_trash"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def trash_items(data_root):
    result = []
    for path in trash_root(data_root).glob("*.json"):
        match = re.fullmatch(r"(.+)__([a-f0-9]{32})\.json", path.name)
        if match:
            result.append({"token": path.name, "name": match[1], "deleted": path.stat().st_mtime})
    return sorted(result, key=lambda item: -item["deleted"])


def check_save(body, project_root, data_root):
    """Reject an old editor's autosave after deletion or name reuse."""
    name = name_key(body["name"])
    destination = Path(project_root) / (name + ".json")
    generation = body.get("_projectGeneration")
    if destination.exists():
        current = json.loads(destination.read_bytes())
        if current.get("_projectGeneration") and current["_projectGeneration"] != generation:
            raise ProjectError("Dự án đã được tạo lại. Mở lại dự án trước khi lưu.", 409)
        return
    deleted = list(trash_root(data_root).glob(name + "__*.json"))
    if deleted:
        previous_generations = set()
        for path in deleted:
            try:
                previous = json.loads(path.read_bytes())
                previous_generations.add(previous.get("_projectGeneration") if isinstance(previous, dict) else None)
            except (ValueError, UnicodeError):
                previous_generations.add(None)
        if not generation or generation in previous_generations:
            raise ProjectError("Dự án đã được xóa. Khôi phục từ thùng rác để sửa tiếp.", 409)


def delete_project(body, project_root, data_root):
    with LOCK:
        name = name_key(body["name"])
        source = Path(project_root) / (name + ".json")
        if not source.is_file():
            raise ProjectError("Dự án đã được xóa hoặc không còn tồn tại.", 404)
        raw = source.read_bytes()
        if body.get("revision") != revision(raw):
            raise ProjectError("Dự án vừa thay đổi. Tải lại danh sách trước khi xóa.", 409)
        token = name + "__" + uuid.uuid4().hex + ".json"
        destination = trash_root(data_root) / token
        os.replace(source, destination)
        os.utime(destination, None)
        return {"ok": True, "token": token, "name": name}


def restore_project(body, project_root, data_root):
    with LOCK:
        token = str(body.get("token", ""))
        match = re.fullmatch(r"([\w\-]+)__[a-f0-9]{32}\.json", token)
        if not match:
            raise ProjectError("Mục khôi phục không hợp lệ.")
        source = trash_root(data_root) / token
        destination = Path(project_root) / (match[1] + ".json")
        if not source.is_file():
            raise ProjectError("Mục này đã được khôi phục.", 404)
        if destination.exists():
            raise ProjectError("Đã có dự án cùng tên. Đổi tên dự án hiện tại trước khi khôi phục.", 409)
        os.replace(source, destination)
        os.utime(destination, None)
        return {"ok": True, "name": match[1]}


def open_location(body, project_root, output_root):
    kind = body.get("kind")
    if kind in {"render", "render-folder"}:
        filename = str(body.get("file", ""))
        path = Path(output_file(filename, output_root)).resolve()
        if not any(path.is_relative_to(r) for r in output_roots(output_root)) or path.suffix.lower() not in {".mp4", ".jpg", ".wav", ".mp3", ".m4a"}:
            raise ProjectError("File xuất không hợp lệ.")
        if not path.is_file():
            raise ProjectError("File xuất đã bị di chuyển hoặc xóa.", 404)
        from studio_paths import open_path
        open_path(path, select=(kind == "render-folder"))
    elif kind == "project-folder":
        from studio_paths import open_path
        open_path(Path(project_root).resolve())
    elif kind == "output-folder":
        from studio_paths import FINAL_OUTPUT, final_output_dir, open_path
        folder = normalize_folder(body.get("folder"))
        prod = body.get("product") or None
        target = final_output_dir(product=prod, folder=folder, create=True) if folder else FINAL_OUTPUT.resolve()
        open_path(target)
    else:
        raise ProjectError("Lối mở không hợp lệ.")
    return {"ok": True}


def clone_project(body, project_root, data_root):
    with LOCK:
        src_name = name_key(body.get("source") or body.get("name") or "")
        dst_name = name_key(body.get("target") or body.get("newName") or "")
        if not src_name or not dst_name:
            raise ProjectError("Nhập tên dự án mới hợp lệ.")
        source = Path(project_root) / (src_name + ".json")
        if not source.is_file():
            raise ProjectError("Không tìm thấy dự án gốc để nhân bản.", 404)
        destination = Path(project_root) / (dst_name + ".json")
        if destination.exists():
            raise ProjectError(f"Đã có dự án tên “{dst_name}”. Chọn tên khác.", 409)
        data = json.loads(source.read_bytes())
        if not isinstance(data, dict) or not isinstance(data.get("slots"), list):
            raise ProjectError("File dự án gốc bị lỗi, không nhân bản được.")
        data["name"] = dst_name
        if "folder" in body:
            data["folder"] = normalize_folder(body.get("folder"))
        data["_projectGeneration"] = uuid.uuid4().hex
        from app_manager import atomic
        atomic(destination, data)
        os.utime(destination, None)
        return {"ok": True, "name": dst_name, "folder": normalize_folder(data.get("folder"))}


def handle_post(path, body, project_root, output_root, data_root):
    if path.endswith("/delete"):
        return delete_project(body, project_root, data_root)
    if path.endswith("/restore"):
        return restore_project(body, project_root, data_root)
    if path.endswith("/clone"):
        return clone_project(body, project_root, data_root)
    if path.endswith("/folder/create"):
        return create_folder(body, project_root, data_root)
    if path.endswith("/folder/delete"):
        return delete_folder(body, project_root, data_root)
    if path.endswith("/folder"):
        return set_folder(body, project_root, data_root)
    if path.endswith("/open"):
        return open_location(body, project_root, output_root)
    raise ProjectError("Không tìm thấy thao tác.", 404)
