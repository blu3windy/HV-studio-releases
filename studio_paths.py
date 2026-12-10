"""Workspace locations, products and per-machine settings.

Everything is resolved relative to this folder, so the whole workspace (code + SOURCES + data) can live on an external
SSD and be plugged into a Windows PC or a Mac.  studio_paths.json is optional and must only hold workspace-level choices
(relative paths).  Machine-level choices (encoder, python venv) are detected at start-up and never stored on the SSD.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
config_path = HERE / "studio_paths.json"
try:
    config = json.loads(config_path.read_text(encoding="utf-8-sig")) if config_path.exists() else {}
except (OSError, ValueError):
    config = {}
if not isinstance(config, dict):
    config = {}
MACHINE_CONFIG = HERE / "data" / "machine_settings.json"
try:
    machine = json.loads(MACHINE_CONFIG.read_text(encoding="utf-8-sig")) if MACHINE_CONFIG.exists() else {}
except (OSError, ValueError):
    machine = {}
if not isinstance(machine, dict):
    machine = {}


def _norm(value):
    return str(value).replace("\\", "/")


def local_path(value, base):
    path = Path(_norm(value)).expanduser()
    return (base / path).resolve()


def _find_workspace_root():
    """Folder that holds SOURCES, searching upwards from this file (works wherever the SSD is mounted)."""
    for folder in (HERE, *HERE.parents):
        if (folder / "SOURCES").is_dir():
            return folder
    return HERE / "media"


def _configured_root():
    value = config.get("root")
    if value:
        candidate = local_path(value, HERE)
        if candidate.is_dir():
            return candidate
    return _find_workspace_root()   # config missing, or it names a drive/path that does not exist on this machine


ROOT = _configured_root()


# ---- legacy absolute paths (written by older versions on the original PC) -> this machine
_ANCHOR = re.compile(r"^(?:[A-Za-z]:)?/(?:.*?/)?CreativeVideoFactory/(.*)$", re.I)
_LEGACY_EXTRA = re.compile(r"^[A-Za-z]:/Abera Work/(SOURCES/.*)$", re.I)
MEDIA_SCOPES = ("@workspace/", "@product/", "@studio/data/")


def remap(value):
    """Return a path that exists on this machine for a path that was saved on another one."""
    if not isinstance(value, str) or not value:
        return value
    if value.startswith(MEDIA_SCOPES):
        try:
            return abs_of(value)
        except ValueError:
            return value  # allow the project to open while its source is disconnected or unconfigured
    target = os.path.normcase(os.path.abspath(value))
    for alias in machine.get("source_aliases", []):
        old = os.path.normcase(os.path.abspath(alias["old_source"]))
        spec = (machine.get("products") or {}).get(alias["product"])
        if spec and (target == old or target.startswith(old + os.sep)):
            return str(local_path(spec["sources"], ROOT) / os.path.relpath(value, alias["old_source"]))
    try:
        if os.path.exists(value):
            return value
    except (OSError, ValueError):
        return value
    text = _norm(value)
    match = _ANCHOR.match(text) or _LEGACY_EXTRA.match(text)
    if match:
        return str((ROOT / match.group(1)).resolve())
    return value


def remap_tree(obj):
    """Recursively remap legacy absolute paths inside a project / JSON structure (in place)."""
    if isinstance(obj, dict):
        for key, val in obj.items():
            if isinstance(val, str):
                if (key in ("path", "avatar", "avatar_path") and val.startswith(MEDIA_SCOPES)) or os.path.isabs(val) or re.match(r"^[A-Za-z]:[/\\]", val) or "CreativeVideoFactory" in val or "Abera Work" in val:
                    obj[key] = remap(val)
            else:
                remap_tree(val)
    elif isinstance(obj, list):
        for index, val in enumerate(obj):
            if isinstance(val, str):
                if os.path.isabs(val) or re.match(r"^[A-Za-z]:[/\\]", val) or "CreativeVideoFactory" in val or "Abera Work" in val:
                    obj[index] = remap(val)
            else:
                remap_tree(val)
    return obj


_ref = config.get("reference", "reference")
REFERENCE = Path(remap(str(local_path(_ref, ROOT))))
SOUND = ROOT / "SOUND_COLLECTION"
AI_MEDIA = ROOT / "AI_GEN"
EXTRA_PRODUCT = None   # old setting: product shots now live inside SOURCES (copied once), so nothing outside the workspace
EXTRA_MEDIA = tuple(Path(remap(str(local_path(path, ROOT)))) for path in config.get("extra_media", []))

# ---- products: each one has its own SOURCES folder, so a project can never pick another product's footage
# Nothing about any brand lives in the code: products come from this machine's settings, else from the workspace folder
# itself (WORKSPACE.json / SOURCES* folders), else a blank placeholder until the user runs "Thiết lập thư mục".
_PID = re.compile(r"[a-z0-9_-]{1,64}")


def fold(text):
    """Lower-case words without Vietnamese marks: 'Kem dưỡng Môi/KOC_1' -> 'kem duong moi koc 1'."""
    value = unicodedata.normalize("NFD", str(text).replace("đ", "d").replace("Đ", "D"))
    value = "".join(c for c in value if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def slug(text):
    """Product / folder id from a name: 'Kem dưỡng Môi' -> 'kem_duong_moi'."""
    return fold(text).replace(" ", "_")[:40].strip("_")


def workspace_products(folder, known=None):
    """{pid: {"label", "sources"}} that a workspace folder declares about itself, {} when it declares nothing.
    known = products configured so far: a folder with the same name keeps its id and label, so old projects still open."""
    folder = Path(folder)
    found = {}
    try:
        saved = json.loads((folder / "WORKSPACE.json").read_text(encoding="utf-8-sig")).get("products") or {}
        for pid, spec in saved.items():
            sources = _norm(spec.get("sources") or "")
            if _PID.fullmatch(pid) and sources and (folder / sources).is_dir():
                found[pid] = {"label": str(spec.get("label") or pid)[:80], "sources": sources}
    except (OSError, ValueError, AttributeError):
        pass
    if found:
        return found
    try:
        with os.scandir(folder) as entries:
            names = sorted(e.name for e in entries if re.fullmatch(r"SOURCES(_[^.]+)?", e.name, re.I) and e.is_dir())
    except OSError:
        return {}
    by_folder = {_norm(s.get("sources", "")).lower(): (pid, s.get("label", pid)) for pid, s in (known or {}).items()}
    for name in names:
        suffix = name[8:]
        pid, label = by_folder.get(name.lower()) or (slug(suffix) or "main", suffix.replace("_", " ").title() or "Sản phẩm")
        while pid in found:
            pid += "_2"
        found[pid] = {"label": label, "sources": name}
    return found


_declared = machine.get("products") or config.get("products") or workspace_products(ROOT)
SETUP_NEEDED = not _declared
_default_products = {"sp1": {"label": "Sản phẩm của tôi", "sources": "SOURCES"}}
PRODUCTS = {}
for _pid, _spec in (_declared or _default_products).items():
    PRODUCTS[_pid] = {"label": _spec.get("label", _pid), "sources": local_path(_spec.get("sources", "SOURCES"), ROOT)}
_default_pid = machine.get("default_product", config.get("default_product"))
DEFAULT_PRODUCT = _default_pid if _default_pid in PRODUCTS else next(iter(PRODUCTS))
FINAL_OUTPUT = local_path(machine.get("final_output") or config.get("final_output") or str(HERE / "out"), ROOT)


def _resolve_final_ads():
    """Chọn thư mục FINAL_ADS thông minh cho mọi kiểu path trên máy user:
    1. Có khai báo rõ final_ads -> dùng đúng đường dẫn đó.
    2. User đã chọn thư mục xuất riêng (final_output khác app/out) -> đặt FINAL_ADS ngay bên trong final_output.
    3. Máy có cấu trúc workspace chuẩn (có SOURCES hoặc OUTPUTS ở ROOT) -> <ROOT>/OUTPUTS/FINAL_ADS.
    4. Máy cài mới tinh chưa chọn final_output -> <app>/out/FINAL_ADS (tránh chui vào app/media/ ẩn).
    """
    explicit = machine.get("final_ads") or config.get("final_ads")
    if explicit:
        return local_path(explicit, ROOT)
    custom_out = machine.get("final_output") or config.get("final_output")
    if custom_out:
        out_p = local_path(custom_out, ROOT)
        if out_p.resolve() != (HERE / "out").resolve():
            return out_p if out_p.name.upper() == "FINAL_ADS" else (out_p / "FINAL_ADS")
    if (ROOT / "SOURCES").is_dir() or (ROOT / "OUTPUTS").is_dir():
        return (ROOT / "OUTPUTS" / "FINAL_ADS").resolve()
    return (HERE / "out" / "FINAL_ADS").resolve()


FINAL_ADS = _resolve_final_ads()
FINAL_ORGANIC = FINAL_ADS.parent / "FINAL_ORGANIC"
FINAL_FOLDERS = FINAL_ADS.parent / "FINAL_FOLDERS"


def final_ads_dir(product=None, project_name=None, create=False):
    """Canonical folder for approved/final render videos: <ROOT>/OUTPUTS/FINAL_ADS/<product>/<project>/."""
    base = FINAL_ADS
    if product:
        safe_prod = re.sub(r"[^A-Za-z0-9_\-]", "_", str(product).strip()) or DEFAULT_PRODUCT
        base = base / safe_prod
    if project_name:
        safe_proj = re.sub(r"[^A-Za-z0-9_\-]", "_", str(project_name).strip()) or "video"
        base = base / safe_proj
    if create:
        base.mkdir(parents=True, exist_ok=True)
    return base


def final_output_dir(product=None, project_name=None, folder="", create=False):
    """Route final renders cleanly by project folder:
    - folder == '' (default / Paid Ads) -> FINAL_ADS/<product>/<project>/
    - folder == 'Organic'               -> FINAL_ORGANIC/<product>/<project>/
    - other custom folder               -> FINAL_FOLDERS/<folder_slug>/<product>/<project>/
    """
    clean_folder = str(folder or "").strip()
    if not clean_folder:
        return final_ads_dir(product=product, project_name=project_name, create=create)
    if clean_folder.casefold() == "organic":
        base = FINAL_ORGANIC
    else:
        fslug = slug(clean_folder) or "folder"
        base = FINAL_FOLDERS / fslug
    if product:
        safe_prod = re.sub(r"[^A-Za-z0-9_\-]", "_", str(product).strip()) or DEFAULT_PRODUCT
        base = base / safe_prod
    if project_name:
        safe_proj = re.sub(r"[^A-Za-z0-9_\-]", "_", str(project_name).strip()) or "video"
        base = base / safe_proj
    if create:
        base.mkdir(parents=True, exist_ok=True)
    return base


def cleanup_old_finals(folder, keep_file=None, legacy_out_dir=None, project_prefix=None):
    """Remove older final MP4s / soi-chu sheets so only the newest FINAL video remains per project."""
    removed = []
    keep_name = Path(keep_file).name.lower() if keep_file else ""
    keep_is_nobgm = keep_name.endswith("_nobgm.mp4")
    folder_p = Path(folder)
    if folder_p.is_dir():
        for f in folder_p.iterdir():
            if not f.is_file():
                continue
            low = f.name.lower()
            if low == keep_name or low == "manifest.json":
                continue
            if keep_is_nobgm and not low.endswith("_nobgm.mp4"):
                continue
            if not keep_is_nobgm and low.endswith("_nobgm.mp4"):
                continue
            if low.endswith(".mp4") or low.endswith("_soi-chu.jpg"):
                try:
                    f.unlink()
                    removed.append(str(f))
                except OSError:
                    pass
    if legacy_out_dir and project_prefix:
        out_p = Path(legacy_out_dir)
        pat = re.compile(re.escape(re.sub(r"[^A-Za-z0-9_\-]", "_", project_prefix)) + r"_\d{6}(?:_HVR[0-9A-F]{6})?_final(?:\.mp4|_soi-chu\.jpg)$", re.I)
        if out_p.is_dir():
            for f in out_p.iterdir():
                if f.is_file() and f.name.lower() != keep_name and pat.fullmatch(f.name):
                    try:
                        f.unlink()
                        removed.append(str(f))
                    except OSError:
                        pass
    return removed


def rel_of(path):
    """Workspace-relative path with '/' separators (what library.json stores); '' when outside the workspace."""
    path = remap(str(path))
    try:
        rel = Path(os.path.relpath(remap(str(path)), ROOT))
    except ValueError:
        rel = None
    if rel is not None and rel.parts[:1] != ("..",):
        return rel.as_posix()
    owner = product_of(str(path))
    if owner:
        return "@product/" + owner + "/" + Path(os.path.relpath(path, PRODUCTS[owner]["sources"])).as_posix()
    return ""


def portable_media_path(value):
    """Store media under the current Studio or workspace without a drive letter."""
    if not (os.path.isabs(value) or re.match(r"^[A-Za-z]:[/\\]", value)):
        return value
    mapped = remap(value)
    if not os.path.isabs(mapped):
        return value
    resolved = Path(mapped).resolve()
    media_dir = (HERE / "data").resolve()
    if resolved.is_relative_to(media_dir):
        return "@studio/data/" + resolved.relative_to(media_dir).as_posix()
    owner = product_of(str(resolved))
    if owner:
        return "@product/" + owner + "/" + resolved.relative_to(PRODUCTS[owner]["sources"].resolve()).as_posix()
    relative = rel_of(str(resolved))
    if not relative or relative.startswith("@product/"):
        return relative or value
    return "@workspace/" + relative


def abs_of(rel):
    """Native absolute path on THIS machine for a workspace-relative path (legacy '\\' separators accepted)."""
    value = _norm(rel)
    if value.startswith(("@workspace/", "@studio/data/")):
        scope = "@workspace/" if value.startswith("@workspace/") else "@studio/data/"
        tail = value[len(scope):]
        base = (ROOT if scope == "@workspace/" else HERE / "data").resolve()
        result = (base / tail).resolve()
        if not result.is_relative_to(base):
            raise ValueError("Đường dẫn source không hợp lệ")
        return str(result)
    if value.startswith("@product/"):
        pid, _, tail = value[len("@product/"):].partition("/")
        if pid not in PRODUCTS or not tail:
            raise ValueError("Chưa thiết lập thư mục nguồn cho sản phẩm: " + pid)
        base = PRODUCTS[pid]["sources"].resolve()
        result = (base / tail).resolve()
        if not result.is_relative_to(base):
            raise ValueError("Đường dẫn source không hợp lệ")
        return str(result)
    return os.path.normpath(os.path.join(os.fspath(ROOT), _norm(rel)))


def product_folder(pid, category):
    """Where a product keeps footage of one category (layout shared by every product: categories.FOLDERS)."""
    import categories
    return PRODUCTS[pid]["sources"] / categories.FOLDERS[category]


def product_of(path):
    """Product id whose SOURCES folder holds this file, or None for shared material (sound, graphics, ...)."""
    path = remap(path)
    if not isinstance(path, str) or not path:
        return None
    try:
        target = os.path.normcase(os.path.abspath(path))
    except (OSError, ValueError):
        return None
    for pid, spec in PRODUCTS.items():
        base = os.path.normcase(str(spec["sources"]))
        if target == base or target.startswith(base + os.sep):
            return pid
    return None


def item_product(path):
    """Product of a library file. Only graphics under SOUND_COLLECTION and Studio data/ (packages, voices, 3D) are shared
    by every product; footage outside product SOURCES folders (staged footage, channel assets, AI clones) was made for the first product."""
    owner = product_of(path)
    if owner:
        return owner
    try:
        resolved = Path(remap(str(path))).resolve()
        if resolved.is_relative_to((HERE / "data").resolve()):
            return "shared"
    except (OSError, ValueError):
        pass
    rel = rel_of(path).lower()
    return "shared" if rel.startswith("sound_collection/") else DEFAULT_PRODUCT


def product_sources(pid):
    return PRODUCTS[pid]["sources"]


# folders of a workspace that never hold product footage waiting to be sorted
RESERVED_FOLDERS = ("sound_collection", "ai_gen", "outputs", "spy", "projects", "staged_footage", "distribution")


def ref_video(reference_root, cid):
    """The reference video of a template. Older workspaces named these files after the first brand; both names open."""
    videos = Path(reference_root) / "videos"
    old = videos / f"belani_ad_{cid}.mp4"
    return old if old.is_file() else videos / f"ref_{cid}.mp4"


def products_public():
    return [{"id": pid, "label": spec["label"]} for pid, spec in PRODUCTS.items()]


def check_products(project):
    """Raise ValueError when a project that belongs to one product references another product's footage."""
    pid = project.get("product") or DEFAULT_PRODUCT
    if pid not in PRODUCTS:
        raise ValueError(f"Sản phẩm không hợp lệ: {pid}")
    foreign = set()

    def walk(obj, field=None):
        if isinstance(obj, dict):
            for key, val in obj.items():
                walk(val, key)
        elif isinstance(obj, list):
            for val in obj:
                walk(val, field)
        elif field in ('path', 'rel') and isinstance(obj, str) and obj:
            fixed = abs_of(obj) if not os.path.isabs(obj) and not re.match(r'^[A-Za-z]:[/\\]', obj) else remap(obj)
            if os.path.isabs(fixed):
                owner = product_of(fixed)
                if not owner and os.path.normcase(fixed).startswith(os.path.normcase(str(ROOT)) + os.sep):
                    owner = item_product(fixed)
                if owner is None:
                    return
                if owner not in (pid, "shared"):
                    foreign.add(owner)

    # Candidate results and analysis/flow documents are not timeline sources.
    # Validate media that the renderer actually uses, including every active layer.
    for slot in project.get('slots', []):
        walk({'path':slot.get('path'), 'rel':slot.get('rel')})
        walk(slot.get('clip'))
        for layer in slot.get('layers', []):
            walk(layer.get('clip'))
        walk((slot.get('talkerView') or {}).get('clip'))
    walk(project.get('talker'))
    walk(project.get('music'))
    walk(project.get('soundClips'))
    if foreign:
        names = ", ".join(PRODUCTS[o]["label"] for o in sorted(foreign))
        raise ValueError(f"Dự án thuộc {PRODUCTS[pid]['label']} nhưng đang dùng tư liệu của {names}. Hãy thay clip đó hoặc tạo dự án đúng sản phẩm.")


# ---- encoder: chosen per machine, never stored in the workspace
def _detect_encoder():
    chosen = config.get("encoder", "auto")
    if chosen in {"libx264", "libopenh264", "h264_nvenc", "h264_videotoolbox"}:
        return chosen
    try:
        listing = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return "libx264"
    if sys.platform == "darwin" and "h264_videotoolbox" in listing:
        return "h264_videotoolbox"
    if "h264_nvenc" in listing and shutil.which("nvidia-smi"):
        try:
            # a card is not enough: an old driver rejects a newer FFmpeg, so encode a few frames for real
            probe = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=640x360:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"]
            if subprocess.run(probe, capture_output=True, timeout=30).returncode == 0:
                return "h264_nvenc"
        except Exception:
            pass
    if "libx264" in listing:
        return "libx264"
    if "libopenh264" in listing and not sys.platform == "darwin":
        return "libopenh264"
    return "h264_videotoolbox" if "h264_videotoolbox" in listing else "libx264"


ENCODER = _detect_encoder()


def open_path(path, select=False):
    """Open a file/folder in the OS file manager (Windows / macOS / Linux)."""
    path = str(path)
    if sys.platform.startswith("win"):
        if select:
            subprocess.Popen(["explorer.exe", "/select,", path])
        else:
            os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path] if select else ["open", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path) if select else path])
