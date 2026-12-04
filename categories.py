"""Single source of truth for the footage taxonomy.

Every product keeps its footage in the SAME sub-folders (see CATEGORIES[*]["folder"]), under its own SOURCES root
(studio_paths.PRODUCTS).  The indexer, the importer, the auto-fill and the UI all read this module; to add a category or a
slot type change it here only.  The browser gets it from /studio-schema.js (generated from this file).
"""
import json
import os

# id: library category | label: UI | folder: where imports go and what the scanner maps | also: extra folders with the same meaning
CATEGORIES = [
    {"id": "lazer", "label": "Lazer", "folder": "13_lazer"},
    {"id": "beforeafter", "label": "Trước / sau và cận cảnh", "folder": "09_before_after"},
    {"id": "product", "label": "Sản phẩm", "folder": "01_product"},
    {"id": "3d", "label": "3D", "folder": "09_before_after/3D Render"},
    {"id": "factory", "label": "Nhà máy", "folder": "08_factory"},
    {"id": "doctor", "label": "Bác sĩ", "folder": "03_doctor", "also": ["04_doctor_finished"]},
    {"id": "koc", "label": "Người trải nghiệm", "folder": "02_koc"},
    {"id": "review", "label": "Đánh giá sản phẩm", "folder": "05_review", "also": ["06_review_finished"]},
    {"id": "feedback", "label": "Phản hồi / ảnh chụp", "folder": "07_shop_feedback"},
    {"id": "raw", "label": "Video gốc chưa biên tập", "folder": "12_raw"},
    {"id": "ai", "label": "✨ AI tạo", "folder": "10_ai"},
    {"id": "cutout", "label": "👤 Người tách nền", "folder": "14_tach_nen"},
    {"id": "other", "label": "Khác", "folder": "11_other"},
]
PACK_DIR = "_clone-studio-ai"   # thư mục tạm trao việc cho AI (source_setup); không bao giờ là tư liệu
OTHER = "other"
RAW = "raw"   # unsorted camera/phone originals: auto-fill falls back to it when a category has no footage

# slot type -> label | autofill: categories the auto-fill may draw from | filter: categories the library panel shows
SLOT_TYPES = {
    "": {"label": "(chưa rõ)", "autofill": ["koc", "beforeafter", "product"], "filter": []},
    "macro": {"label": "Cận cảnh mở đầu", "autofill": ["beforeafter"], "filter": ["beforeafter"]},
    "product": {"label": "Ảnh sản phẩm", "autofill": ["product"], "filter": ["product"]},
    "ingredient": {"label": "Minh họa thành phần", "autofill": ["product"], "filter": ["product"]},
    "beforeafter": {"label": "Trước/sau", "autofill": ["beforeafter"], "filter": ["beforeafter"]},
    "3d": {"label": "Mô phỏng 3D", "autofill": ["3d", "beforeafter"], "filter": ["3d"]},
    "factory": {"label": "Nhà máy", "autofill": ["factory"], "filter": ["factory"]},
    "cert": {"label": "Giấy chứng nhận", "autofill": ["feedback", "other"], "filter": ["feedback", "other"]},
    "collage": {"label": "Ghép khách/bản đồ", "autofill": ["koc", "review", "feedback"], "filter": ["koc", "review", "feedback"]},
    "doctor": {"label": "Bác sĩ / Kêu gọi hành động", "autofill": ["doctor"], "filter": ["doctor"]},
    "koc": {"label": "Người trải nghiệm", "autofill": ["koc"], "filter": ["koc"]},
}

IDS = [c["id"] for c in CATEGORIES]
FOLDERS = {c["id"]: c["folder"] for c in CATEGORIES}            # category -> import folder (relative to a product's SOURCES)

# folder (lower-case, posix, relative to a product's SOURCES) -> category; longest prefix wins
_FOLDER_TO_CATEGORY = {}
for _c in CATEGORIES:
    for _f in [_c["folder"], *_c.get("also", [])]:
        _FOLDER_TO_CATEGORY[_f.lower()] = _c["id"]
_PREFIXES = sorted(_FOLDER_TO_CATEGORY, key=len, reverse=True)


def category_of_relative(rel_to_sources):
    """Category for a path given relative to a product's SOURCES folder (posix separators)."""
    low = rel_to_sources.replace("\\", "/").lower().strip("/")
    for prefix in _PREFIXES:
        if low == prefix or low.startswith(prefix + "/"):
            return _FOLDER_TO_CATEGORY[prefix]
    return OTHER


# ---- a product folder that was NOT laid out like ours: "Thiết lập thư mục" writes which folder / file is which category
# into the product folder itself (so it travels with the drive); the files stay where they are.
MAP_FILE = "clone-studio-nhom.json"
SKIP = "skip"   # "not footage": never indexed
_MAPS = {}


def load_map(sources_dir):
    """{"folders": {rel: category}, "files": {rel: category}} with lower-case posix keys; empty when there is no map."""
    path = os.path.join(os.fspath(sources_dir), MAP_FILE)
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return {}
    cached = _MAPS.get(path)
    if not cached or cached[0] != stamp:
        try:
            with open(path, encoding="utf-8-sig") as stream:
                raw = json.load(stream)
            cached = (stamp, {part: {str(k).replace("\\", "/").strip("/").lower(): v for k, v in (raw.get(part) or {}).items()
                                     if v == SKIP or v in FOLDERS} for part in ("folders", "files")})
        except (OSError, ValueError, AttributeError):
            cached = (stamp, {})
        _MAPS[path] = cached
    return cached[1]


def category_for(sources_dir, rel_to_sources):
    """Category of a file in one product folder: the folder's own map first, then the standard sub-folder names."""
    mapping = load_map(sources_dir)
    if not mapping:
        return category_of_relative(rel_to_sources)
    low = rel_to_sources.replace("\\", "/").strip("/").lower()
    if low in mapping["files"]:
        return mapping["files"][low]
    parent = low.rpartition("/")[0]
    while parent:   # new files dropped into a mapped folder follow it
        if parent in mapping["folders"]:
            return mapping["folders"][parent]
        parent = parent.rpartition("/")[0]
    found = category_of_relative(rel_to_sources)
    if found == OTHER and "/" not in low:
        return mapping["folders"].get("", OTHER)
    return found


def autofill_categories(slot_type):
    return SLOT_TYPES.get(slot_type, SLOT_TYPES["koc"])["autofill"]


def schema():
    return {
        "CATS": {c["id"]: c["label"] for c in CATEGORIES},
        "TYPES": {k: v["label"] for k, v in SLOT_TYPES.items()},
        "TYPE_CATS": {k: ",".join(v["filter"]) for k, v in SLOT_TYPES.items()},
    }


def schema_js():
    """Browser globals CATS / TYPES / TYPE_CATS (same shapes the UI always used)."""
    data = schema()
    return "".join(f"const {name}={json.dumps(value, ensure_ascii=False)};\n" for name, value in data.items())


if __name__ == "__main__":
    print(schema_js())
