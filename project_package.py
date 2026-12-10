"""Portable self-contained HV Studio project file (.hvproj) — Photoshop .psd-style package.

A .hvproj file is a standard ZIP archive containing:
- manifest.json      : metadata, layer stats, handoff note, asset catalog
- project.json       : full project JSON preserving 100% of layers, keyframes, text, graphics, audio
- media/<hash>_<fn>  : deduplicated video/image/talker/music/avatar files
- sounds/<id>_<fn>   : SFX / original audio clips referenced by soundClips[]
- thumbs/<id>.jpg    : timeline & layer thumbnails for instant visual preview
- comp/<cid>.mp4     : optional reference/competitor video
- README.txt         : short Vietnamese note if inspected manually

Importing a .hvproj unpacks assets into app/data/packages/<slug>/media/ and maps them via
@studio/data/packages/<slug>/media/... so the project survives Windows <-> macOS moves,
works with zero missing media on machines without the original SOURCES drive, and never
pollutes the user's product SOURCES folders.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

import project_manager
import project_storage
import sound_library
import studio_paths

FORMAT_ID = "hvproj"
FORMAT_VERSION = 1
EXTENSION = ".hvproj"

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
PROJ_DIR = DATA / "projects"
THUMBS_DIR = DATA / "thumbs"
PACKAGES_DIR = DATA / "packages"
PACKAGES_OUT = DATA / "packages_out"
MEDIA_INDEX_FILE = PACKAGES_DIR / "media_index.json"

MAX_UNCOMPRESSED_BYTES = 3 * 1024 * 1024 * 1024  # 3 GiB safety cap
MAX_ARCHIVE_MEMBERS = 4000
STORE_EXTS = {
    ".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi",
    ".jpg", ".jpeg", ".png", ".webp", ".gif",
    ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".zip",
}

_INDEX_LOCK = threading.Lock()


def _safe_slug(raw: str, fallback: str = "du_an") -> str:
    s = re.sub(r"[^\w\-]", "_", str(raw or "").strip())
    s = re.sub(r"_+", "_", s).strip("._-")
    return (s or fallback)[:80]


def _safe_filename(name: str, fallback: str = "asset.bin") -> str:
    base = os.path.basename(str(name or "").replace("\\", "/"))
    stem, ext = os.path.splitext(base)
    stem = re.sub(r"[^A-Za-z0-9._\-]", "_", stem).strip("._-")[:56] or "file"
    ext = re.sub(r"[^A-Za-z0-9.]", "", ext.lower())[:12]
    return (stem + ext) or fallback


def _app_version() -> str:
    try:
        info = json.loads((HERE / "app_version.json").read_text(encoding="utf-8"))
        return str(info.get("version") or "")
    except Exception:
        return ""


def _sha12_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def _resolve_local_file(raw: str) -> Path | None:
    """Resolve any project path (@product, @workspace, @studio/data, relative, legacy) to an existing file."""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s or s.startswith(("http://", "https://", "data:", "blob:")):
        return None
    candidates = []
    if s.startswith(("@workspace/", "@studio/data/", "@product/")):
        try:
            candidates.append(studio_paths.abs_of(s))
        except Exception:
            pass
    mapped = studio_paths.remap(s)
    if mapped:
        candidates.append(mapped)
    if not os.path.isabs(s) and not re.match(r"^[A-Za-z]:[/\\]", s):
        try:
            candidates.append(studio_paths.abs_of(s))
        except Exception:
            pass
        candidates.append(str(HERE / s))
    candidates.append(s)
    for cand in candidates:
        try:
            p = Path(cand)
            if p.is_file():
                return p.resolve()
        except OSError:
            continue
    return None


# ---------------------------------------------------------------------------
# Package media ID index (allows /media/<id> and /talker-preview/<id> to work
# on machines whose library.json does not contain the sender's clips)
# ---------------------------------------------------------------------------

def _read_media_index() -> dict:
    try:
        if MEDIA_INDEX_FILE.is_file():
            data = json.loads(MEDIA_INDEX_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _write_media_index(data: dict) -> None:
    PACKAGES_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MEDIA_INDEX_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, MEDIA_INDEX_FILE)


def register_media_ids(mapping: dict[str, str]) -> None:
    if not mapping:
        return
    with _INDEX_LOCK:
        idx = _read_media_index()
        idx.update(mapping)
        _write_media_index(idx)


def lookup_media_id(clip_id: str) -> str:
    """Return absolute native file path for a packaged clip ID, or '' if not found."""
    cid = str(clip_id or "").strip()
    if not cid:
        return ""
    with _INDEX_LOCK:
        idx = _read_media_index()
        ref = idx.get(cid, "")
    if not ref:
        return ""
    resolved = _resolve_local_file(ref)
    return str(resolved) if resolved else ""


def _ensure_thumb_for_file(clip_id: str, media_path: Path) -> bool:
    """Create a 320px JPEG thumbnail in THUMBS_DIR if missing."""
    if not clip_id or not media_path.is_file():
        return False
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    dst = THUMBS_DIR / f"{clip_id}.jpg"
    if dst.is_file() and dst.stat().st_size > 500:
        return True
    ext = media_path.suffix.lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        try:
            from PIL import Image
            with Image.open(media_path) as im:
                im = im.convert("RGB")
                im.thumbnail((320, 320))
                im.save(dst, "JPEG", quality=82)
            return dst.is_file()
        except Exception:
            return False
    if ext in (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"):
        try:
            import cv2
            cap = cv2.VideoCapture(str(media_path))
            ok, frame = cap.read()
            if ok and frame is not None:
                h, w = frame.shape[:2]
                if w > 320:
                    scale = 320.0 / w
                    frame = cv2.resize(frame, (320, max(1, int(h * scale))))
                cv2.imwrite(str(dst), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            cap.release()
            return dst.is_file()
        except Exception:
            return False
    return False


# ---------------------------------------------------------------------------
# Project statistics & summary
# ---------------------------------------------------------------------------

def summarize_project(proj: dict) -> dict:
    slots = proj.get("slots") or []
    dur = max((float(s.get("b") or 0) for s in slots), default=0.0)
    layers_n = sum(len(s.get("layers") or []) for s in slots)
    texts_n = sum(len(s.get("texts") or []) for s in slots)
    graphics_n = sum(len(s.get("graphics") or []) for s in slots)
    loupe_n = sum(1 for s in slots if (s.get("loupe") or {}).get("enabled"))
    cam_n = sum(1 for s in slots if (s.get("camera") or s.get("cam") or {}).get("preset") not in (None, "", "none"))
    trans_n = sum(1 for s in slots[:-1] if (s.get("transition") or {}).get("kind"))
    voice_lines = sum(1 for l in (proj.get("lines") or []) if (l.get("text") or "").strip())
    has_talker = bool((proj.get("talker") or {}).get("path")) or any(bool((s.get("talkerView") or {}).get("clip", {}).get("path")) for s in slots)
    has_music = bool((proj.get("music") or {}).get("path")) and not bool(proj.get("musicMuted"))
    sfx_n = len([c for c in (proj.get("soundClips") or []) if not c.get("muted")])
    return {
        "scenes": len(slots),
        "duration": round(dur, 2),
        "layers": layers_n,
        "texts": texts_n,
        "graphics": graphics_n,
        "loupes": loupe_n,
        "cameras": cam_n,
        "transitions": trans_n,
        "voice_lines": voice_lines,
        "has_talker": has_talker,
        "has_music": has_music,
        "sfx_count": sfx_n,
    }


# ---------------------------------------------------------------------------
# Export (.hvproj)
# ---------------------------------------------------------------------------

def export_package(
    project_name: str,
    *,
    out_path: str | Path | None = None,
    project_override: dict | None = None,
    include_comp: bool = False,
    note: str = "",
) -> dict:
    """Pack a HV Studio project + every referenced media asset into a single .hvproj file."""
    raw_name = _safe_slug(project_name or (project_override or {}).get("name") or "")
    if not raw_name:
        raise ValueError("Chưa chọn dự án để xuất file nguồn (.hvproj).")

    if project_override is not None:
        proj = copy.deepcopy(project_override)
        proj.setdefault("name", raw_name)
    else:
        proj_file = PROJ_DIR / f"{raw_name}.json"
        if not proj_file.is_file():
            raise FileNotFoundError(f"Không tìm thấy dự án: {raw_name}")
        proj = json.loads(proj_file.read_text(encoding="utf-8"))

    # Resolve all existing portable refs on this PC so we can read their bytes
    proj = studio_paths.remap_tree(proj)
    proj.setdefault("name", raw_name)
    proj.setdefault("product", studio_paths.DEFAULT_PRODUCT)

    # Deduplication tables: real_abs_str -> pkg_token ("@pkg/media/...")
    file_to_pkg: dict[str, str] = {}
    pkg_to_file: dict[str, Path] = {}
    media_entries: list[dict] = []
    thumb_ids: set[str] = set()
    missing: list[str] = []

    def bundle_file(raw_path: str, role: str, clip_obj: dict | None = None) -> str:
        resolved = _resolve_local_file(raw_path)
        if not resolved:
            if raw_path:
                missing.append(f"{role}: {os.path.basename(str(raw_path))}")
            return raw_path
        key = os.path.normcase(str(resolved))
        if key not in file_to_pkg:
            h12 = _sha12_file(resolved)
            arc_name = f"{h12}_{_safe_filename(resolved.name)}"
            pkg_ref = f"@pkg/media/{arc_name}"
            file_to_pkg[key] = pkg_ref
            pkg_to_file[f"media/{arc_name}"] = resolved
            media_entries.append({
                "pkg": pkg_ref,
                "arc": f"media/{arc_name}",
                "role": role,
                "name": resolved.name,
                "bytes": resolved.stat().st_size,
                "id": (clip_obj or {}).get("id") or "",
            })
        pkg_ref = file_to_pkg[key]
        if clip_obj is not None:
            if not clip_obj.get("id"):
                clip_obj["id"] = "pkg_" + hashlib.sha256(pkg_ref.encode()).hexdigest()[:12]
            thumb_ids.add(str(clip_obj["id"]))
        return pkg_ref

    # 1) Walk all visual layers in every slot
    for s_idx, slot in enumerate(proj.get("slots") or []):
        clip = slot.get("clip")
        if isinstance(clip, dict) and clip.get("path"):
            clip["path"] = bundle_file(clip["path"], f"slot_{s_idx + 1}", clip)
        if slot.get("path"):
            slot["path"] = bundle_file(slot["path"], f"slot_{s_idx + 1}")
        for l_idx, layer in enumerate(slot.get("layers") or []):
            lc = layer.get("clip")
            if isinstance(lc, dict) and lc.get("path"):
                lc["path"] = bundle_file(lc["path"], f"slot_{s_idx + 1}_layer_{l_idx + 1}", lc)
        tv = slot.get("talkerView")
        if isinstance(tv, dict):
            tc = tv.get("clip")
            if isinstance(tc, dict) and tc.get("path"):
                tc["path"] = bundle_file(tc["path"], f"slot_{s_idx + 1}_talker", tc)
        for g_idx, card in enumerate(slot.get("graphics") or []):
            if not isinstance(card, dict):
                continue
            for ak in ("avatar", "avatar_path"):
                av = card.get(ak)
                if isinstance(av, str) and av.strip():
                    card[ak] = bundle_file(av, f"slot_{s_idx + 1}_graphic_{g_idx + 1}_avatar")

    # 2) Global talker layer
    talker = proj.get("talker")
    if isinstance(talker, dict) and talker.get("path"):
        talker["path"] = bundle_file(talker["path"], "talker", talker)

    # 3) Background music
    music = proj.get("music")
    if isinstance(music, dict) and music.get("path"):
        music["path"] = bundle_file(music["path"], "music")

    # 4) Original audio reference (if local file)
    orig = proj.get("originalAudio")
    if isinstance(orig, dict):
        for ok in ("path", "source"):
            if isinstance(orig.get(ok), str) and orig.get(ok):
                if _resolve_local_file(orig[ok]):
                    orig[ok] = bundle_file(orig[ok], "original_audio")

    # 5) Sound clips (SFX / audio layers) resolved via sound_library.catalog()
    sound_catalog = {it["id"]: it for it in sound_library.catalog()}
    sound_entries: list[dict] = []
    bundled_sounds: dict[str, Path] = {}
    for sc in proj.get("soundClips") or []:
        sid = str(sc.get("soundId") or "").strip()
        if not sid:
            continue
        item = sound_catalog.get(sid)
        if not item:
            missing.append(f"sound: {sc.get('name') or sid}")
            continue
        sp = Path(item["path"])
        if not sp.is_file():
            missing.append(f"sound: {sp.name}")
            continue
        if sid not in bundled_sounds:
            arc_s = f"sounds/{sid}_{_safe_filename(sp.name)}"
            bundled_sounds[sid] = sp
            sound_entries.append({
                "soundId": sid,
                "arc": arc_s,
                "name": item.get("name") or sp.stem,
                "title": item.get("title") or item.get("name") or sp.stem,
                "pack": item.get("pack") or "",
                "kind": item.get("kind") or "sfx",
                "bytes": sp.stat().st_size,
            })

    # 6) Collect thumbnails for all referenced clips
    thumb_entries: list[dict] = []
    bundled_thumbs: dict[str, Path] = {}
    for tid in sorted(thumb_ids):
        tp = THUMBS_DIR / f"{tid}.jpg"
        if tp.is_file():
            arc_t = f"thumbs/{tid}.jpg"
            bundled_thumbs[arc_t] = tp
            thumb_entries.append({"id": tid, "arc": arc_t})

    # 7) Optional competitor reference video
    comp_id = str(proj.get("comp") or "").strip()
    comp_path: Path | None = None
    comp_arc = ""
    if include_comp and comp_id:
        tpl = DATA / "templates" / f"{comp_id}.mp4"
        ref = studio_paths.ref_video(studio_paths.SPY, comp_id)
        cand = tpl if tpl.is_file() else (ref if ref.is_file() else None)
        if cand and cand.is_file():
            comp_path = cand.resolve()
            comp_arc = f"comp/{_safe_slug(comp_id)}.mp4"

    # Strip transient package metadata from previous imports before saving clean project.json
    proj.pop("_hvproj", None)

    stats = summarize_project(proj)
    media_bytes = sum(m["bytes"] for m in media_entries) + sum(s["bytes"] for s in sound_entries)
    if comp_path:
        media_bytes += comp_path.stat().st_size
    stats["media_files"] = len(media_entries)
    stats["sound_files"] = len(sound_entries)
    stats["media_bytes"] = media_bytes

    manifest = {
        "format": FORMAT_ID,
        "version": FORMAT_VERSION,
        "app": "HV Studio",
        "app_version": _app_version(),
        "name": raw_name,
        "product": str(proj.get("product") or studio_paths.DEFAULT_PRODUCT),
        "folder": project_manager.normalize_folder(proj.get("folder")),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "note": str(note or "").strip()[:1000],
        "stats": stats,
        "media": media_entries,
        "sounds": sound_entries,
        "thumbs": thumb_entries,
        "comp": {"id": comp_id, "included": bool(comp_path), "arc": comp_arc},
        "missing": missing,
    }

    PACKAGES_OUT.mkdir(parents=True, exist_ok=True)
    if out_path is not None:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
    else:
        target = PACKAGES_OUT / f"{raw_name}{EXTENSION}"

    readme = (
        f"HV Studio — File nguon du an (.hvproj)\n"
        f"Du an: {raw_name}\n"
        f"So canh: {stats['scenes']} | Thoi luong: {stats['duration']}s | Layer: {stats['layers']} | Chu: {stats['texts']} | Graphic: {stats['graphics']}\n"
        f"\nCach mo:\n"
        f"- Bam dup (double-click) file .hvproj nay tren may da cai HV Studio, HOAC\n"
        f"- Keo tha file nay thang vao cua so HV Studio (Trang chu hoac Trinh dung /pro).\n"
        f"Moi layer (clip, tach nen, chu, the graphic, giong doc, nhac nen, SFX) duoc giu nguyen 100% de chinh sua!\n"
    )
    if manifest["note"]:
        readme += f"\nGhi chu tu nguoi gui:\n{manifest['note']}\n"

    tmp_fd, tmp_name = tempfile.mkstemp(dir=target.parent, suffix=".hvproj.tmp")
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp_path, "w", allowZip64=True) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2), compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("project.json", json.dumps(proj, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("README.txt", readme, compress_type=zipfile.ZIP_DEFLATED)

            for arc, src in pkg_to_file.items():
                ctype = zipfile.ZIP_STORED if src.suffix.lower() in STORE_EXTS else zipfile.ZIP_DEFLATED
                zf.write(src, arc, compress_type=ctype)

            for s_entry in sound_entries:
                src = bundled_sounds[s_entry["soundId"]]
                ctype = zipfile.ZIP_STORED if src.suffix.lower() in STORE_EXTS else zipfile.ZIP_DEFLATED
                zf.write(src, s_entry["arc"], compress_type=ctype)

            for arc, src in bundled_thumbs.items():
                zf.write(src, arc, compress_type=zipfile.ZIP_STORED)

            if comp_path and comp_arc:
                zf.write(comp_path, comp_arc, compress_type=zipfile.ZIP_STORED)

        os.replace(tmp_path, target)
    finally:
        tmp_path.unlink(missing_ok=True)

    return {
        "ok": True,
        "name": raw_name,
        "filename": target.name,
        "path": str(target.resolve()),
        "url": "/package-out/" + quote(target.name),
        "size": target.stat().st_size,
        "manifest": manifest,
        "stats": stats,
        "missing": missing,
    }


# ---------------------------------------------------------------------------
# Validation & Inspect
# ---------------------------------------------------------------------------

def _validate_zip(zf: zipfile.ZipFile) -> dict:
    infos = zf.infolist()
    if len(infos) > MAX_ARCHIVE_MEMBERS:
        raise ValueError("File .hvproj chứa quá nhiều tệp bất thường.")
    total_size = 0
    names = set()
    for info in infos:
        n = info.filename.replace("\\", "/")
        if n.startswith("/") or ".." in Path(n).parts or re.match(r"^[A-Za-z]:", n):
            raise ValueError(f"Đường dẫn bên trong gói không hợp lệ: {n}")
        total_size += max(0, int(info.file_size))
        if total_size > MAX_UNCOMPRESSED_BYTES:
            raise ValueError("Dung lượng giải nén gói .hvproj vượt quá giới hạn 3 GB.")
        names.add(n)
    if "manifest.json" not in names or "project.json" not in names:
        raise ValueError("Đây không phải file nguồn HV Studio (.hvproj) hợp lệ (thiếu manifest.json hoặc project.json).")
    manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
    if manifest.get("format") != FORMAT_ID:
        raise ValueError("Định dạng file không phải .hvproj của HV Studio.")
    return manifest


def inspect_package(pkg_path: str | Path) -> dict:
    p = Path(pkg_path)
    if not p.is_file():
        raise FileNotFoundError(f"Không tìm thấy file: {p}")
    with zipfile.ZipFile(p, "r") as zf:
        manifest = _validate_zip(zf)
    return {"ok": True, "size": p.stat().st_size, "manifest": manifest}


# ---------------------------------------------------------------------------
# Import (.hvproj)
# ---------------------------------------------------------------------------

def _unique_project_name(desired: str, overwrite: bool = False) -> str:
    base = _safe_slug(desired, "hvproj_import")
    if overwrite or not (PROJ_DIR / f"{base}.json").exists():
        return base
    for n in range(2, 500):
        cand = f"{base}_{n}"
        if not (PROJ_DIR / f"{cand}.json").exists():
            return cand
    return f"{base}_{int(time.time())}"


def _rewrite_pkg_refs(obj, prefix_map: dict[str, str]):
    if isinstance(obj, list):
        return [_rewrite_pkg_refs(x, prefix_map) for x in obj]
    if isinstance(obj, dict):
        return {k: _rewrite_pkg_refs(v, prefix_map) for k, v in obj.items()}
    if isinstance(obj, str) and obj.startswith("@pkg/"):
        return prefix_map.get(obj, obj)
    return obj


def import_package(
    pkg_path: str | Path,
    *,
    target_name: str = "",
    product_override: str = "",
    folder_override: str | None = None,
    overwrite: bool = False,
) -> dict:
    """Unpack a .hvproj file into HV Studio, preserving 100% of layers and bundled media."""
    p = Path(pkg_path)
    if not p.is_file():
        raise FileNotFoundError(f"Không tìm thấy file gói: {p}")

    with zipfile.ZipFile(p, "r") as zf:
        manifest = _validate_zip(zf)
        proj = json.loads(zf.read("project.json").decode("utf-8"))
        if not isinstance(proj, dict) or not isinstance(proj.get("slots"), list):
            raise ValueError("File project.json bên trong gói bị lỗi cấu trúc.")

        wanted_name = target_name or manifest.get("name") or proj.get("name") or p.stem
        final_name = _unique_project_name(wanted_name, overwrite=overwrite)

        # Product resolution: prefer explicit override -> package product if configured -> DEFAULT_PRODUCT
        pkg_prod = str(proj.get("product") or manifest.get("product") or "")
        if product_override and product_override in studio_paths.PRODUCTS:
            pid = product_override
        elif pkg_prod in studio_paths.PRODUCTS:
            pid = pkg_prod
        else:
            pid = studio_paths.DEFAULT_PRODUCT

        pkg_root = PACKAGES_DIR / final_name
        media_dir = pkg_root / "media"
        media_dir.mkdir(parents=True, exist_ok=True)

        # 1) Unpack all bundled media/* files
        pkg_ref_map: dict[str, str] = {}
        unpacked_files: dict[str, Path] = {}
        for info in zf.infolist():
            norm = info.filename.replace("\\", "/")
            if info.is_dir():
                continue
            if norm.startswith("media/"):
                rel_name = _safe_filename(norm[len("media/"):])
                dest = media_dir / rel_name
                with zf.open(info, "r") as src, dest.open("wb") as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)
                scoped = f"@studio/data/packages/{final_name}/media/{rel_name}"
                pkg_ref_map[f"@pkg/{norm}"] = scoped
                unpacked_files[scoped] = dest

        # 2) Rewrite every @pkg/media/... reference inside project.json -> @studio/data/packages/...
        proj = _rewrite_pkg_refs(proj, pkg_ref_map)
        proj["name"] = final_name
        proj["product"] = pid
        if folder_override is not None:
            proj["folder"] = project_manager.normalize_folder(folder_override)
        else:
            proj["folder"] = project_manager.normalize_folder(proj.get("folder") or manifest.get("folder"))
            if proj["folder"]:
                try:
                    project_manager.create_folder(DATA, pid, proj["folder"])
                except Exception:
                    pass

        # 3) Unpack bundled thumbnails into a lookup map by original clip ID (copied to fresh pkg_ IDs below)
        THUMBS_DIR.mkdir(parents=True, exist_ok=True)
        bundled_thumb_by_old_id: dict[str, str] = {}
        for info in zf.infolist():
            norm = info.filename.replace("\\", "/")
            if not info.is_dir() and norm.startswith("thumbs/") and norm.endswith(".jpg"):
                bundled_thumb_by_old_id[Path(norm).stem] = norm

        # 4) Assign collision-free pkg_<hash12> IDs for all unpacked media so /media/<id> & /thumb/<id>.jpg
        #    NEVER collide with another machine's library.json IDs!
        id_map: dict[str, str] = {}

        def _register_clip(clip_obj):
            if not isinstance(clip_obj, dict):
                return
            cp = clip_obj.get("path")
            if not isinstance(cp, str) or not cp.startswith("@studio/data/packages/"):
                return
            old_id = str(clip_obj.get("id") or "").strip()
            new_id = "pkg_" + hashlib.sha256(cp.encode("utf-8")).hexdigest()[:12]
            clip_obj["id"] = new_id
            id_map[new_id] = cp
            dst_thumb = THUMBS_DIR / f"{new_id}.jpg"
            if old_id and old_id in bundled_thumb_by_old_id and not dst_thumb.is_file():
                try:
                    with zf.open(bundled_thumb_by_old_id[old_id], "r") as src, dst_thumb.open("wb") as out_f:
                        shutil.copyfileobj(src, out_f)
                except Exception:
                    pass
            local_p = unpacked_files.get(cp)
            if local_p and local_p.is_file():
                _ensure_thumb_for_file(new_id, local_p)

        for slot in proj.get("slots") or []:
            _register_clip(slot.get("clip"))
            for layer in slot.get("layers") or []:
                _register_clip(layer.get("clip"))
            tv = slot.get("talkerView")
            if isinstance(tv, dict):
                _register_clip(tv.get("clip"))
        _register_clip(proj.get("talker"))
        register_media_ids(id_map)

        # 5) Reconcile soundClips[] with local sound_library
        local_catalog = sound_library.catalog()
        local_by_id = {it["id"]: it for it in local_catalog}
        local_pro_by_stem = {it["name"].lower(): it for it in local_catalog if it.get("pack") == "studio-pro"}
        sound_id_remap: dict[str, str] = {}
        pkg_sounds_dir = sound_library.UPLOADS / "packages" / final_name

        for s_entry in manifest.get("sounds") or []:
            old_sid = str(s_entry.get("soundId") or "").strip()
            arc_s = str(s_entry.get("arc") or "").replace("\\", "/")
            if not old_sid:
                continue
            if old_sid in local_by_id:
                sound_id_remap[old_sid] = old_sid
                continue
            stem = str(s_entry.get("name") or "").lower()
            if s_entry.get("pack") == "studio-pro" and stem in local_pro_by_stem:
                sound_id_remap[old_sid] = local_pro_by_stem[stem]["id"]
                continue
            # Unpack sound into local sound_library UPLOADS so /sound/<id> and build_audio both find it natively
            if arc_s and arc_s in zf.namelist():
                pkg_sounds_dir.mkdir(parents=True, exist_ok=True)
                dst_s = pkg_sounds_dir / _safe_filename(Path(arc_s).name)
                with zf.open(arc_s, "r") as src, dst_s.open("wb") as out_f:
                    shutil.copyfileobj(src, out_f)
                identity = sound_library.legacy_key(dst_s)
                new_sid = hashlib.sha256(identity.encode()).hexdigest()[:24]
                sound_id_remap[old_sid] = new_sid

        if sound_id_remap:
            for sc in proj.get("soundClips") or []:
                old_sid = str(sc.get("soundId") or "").strip()
                if old_sid in sound_id_remap:
                    sc["soundId"] = sound_id_remap[old_sid]

        # 6) Optional competitor reference video
        comp_info = manifest.get("comp") or {}
        if comp_info.get("included") and comp_info.get("id") and comp_info.get("arc") in zf.namelist():
            cid = _safe_slug(comp_info["id"])
            tpl_dir = DATA / "templates"
            tpl_dir.mkdir(parents=True, exist_ok=True)
            dst_comp = tpl_dir / f"{cid}.mp4"
            if not dst_comp.is_file():
                with zf.open(comp_info["arc"], "r") as src, dst_comp.open("wb") as out_f:
                    shutil.copyfileobj(src, out_f, length=1024 * 1024)

    # Record light import receipt for UI banner (handoff note!)
    proj["_hvproj"] = {
        "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "source_name": manifest.get("name") or "",
        "note": manifest.get("note") or "",
        "app_version": manifest.get("app_version") or "",
    }
    proj["_projectGeneration"] = os.urandom(16).hex()

    # Validate product rules (packaged media in @studio/data/packages is shared -> always allowed!)
    studio_paths.check_products(studio_paths.remap_tree(copy.deepcopy(proj)))

    PROJ_DIR.mkdir(parents=True, exist_ok=True)
    target_json = PROJ_DIR / f"{final_name}.json"
    with project_manager.LOCK:
        project_storage.write(target_json, proj)

    return {
        "ok": True,
        "name": final_name,
        "product": pid,
        "folder": proj.get("folder") or "",
        "url": "/pro?project=" + quote(final_name),
        "note": manifest.get("note") or "",
        "stats": summarize_project(proj),
        "manifest": manifest,
    }


def output_package_file(filename: str) -> Path:
    safe = os.path.basename(str(filename or ""))
    if not safe or not safe.lower().endswith(EXTENSION) or "/" in safe or "\\" in safe:
        raise ValueError("Tên file .hvproj không hợp lệ.")
    target = (PACKAGES_OUT / safe).resolve()
    if not target.is_relative_to(PACKAGES_OUT.resolve()) or not target.is_file():
        raise FileNotFoundError("Không tìm thấy file .hvproj.")
    return target


# ---------------------------------------------------------------------------
# OS File Association (.hvproj double-click -> open straight into HV Studio!)
# ---------------------------------------------------------------------------

def _windows_pythonw(here: Path = HERE) -> Path:
    root = here.resolve().parent
    bundled = root / "runtime" / "python" / "pythonw.exe"
    if bundled.is_file():
        return bundled
    exe = Path(sys.executable).resolve()
    pw = exe.with_name("pythonw.exe")
    return pw if pw.is_file() else exe


def register_file_assoc(here: Path = HERE) -> dict:
    """Register .hvproj extension in HKCU (Windows, zero admin needed) so double-click opens HV Studio."""
    here_p = Path(here).resolve()
    if os.name != "nt":
        return {"ok": True, "supported": False, "platform": sys.platform, "message": "Trên macOS kéo thả file .hvproj trực tiếp vào cửa sổ HV Studio."}

    import winreg

    pythonw = _windows_pythonw(here_p)
    opener = here_p / "open_hvproj.py"
    ico = here_p / "assets" / "hv-icon.ico"
    cmd = f'"{pythonw}" "{opener}" "%1"'

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.hvproj") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "HVStudio.Project")
        winreg.SetValueEx(k, "Content Type", 0, winreg.REG_SZ, "application/x-hv-studio-project")
        winreg.SetValueEx(k, "PerceivedType", 0, winreg.REG_SZ, "document")

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\HVStudio.Project") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "HV Studio Project (File nguồn đủ layer)")

    if ico.is_file():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\HVStudio.Project\DefaultIcon") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f"{ico},0")

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\HVStudio.Project\shell\open") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "Mở bằng HV Studio")
        if ico.is_file():
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, f"{ico},0")

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\HVStudio.Project\shell\open\command") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cmd)

    # Notify Windows Explorer to refresh file icons & associations immediately
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass

    return {"ok": True, "supported": True, "platform": "windows", "command": cmd, "icon": str(ico)}


def file_assoc_status() -> dict:
    if os.name != "nt":
        return {"supported": False, "registered": False, "platform": sys.platform}
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\HVStudio.Project\shell\open\command") as k:
            cmd = str(winreg.QueryValueEx(k, "")[0] or "")
        return {"supported": True, "registered": "open_hvproj.py" in cmd, "command": cmd, "platform": "windows"}
    except OSError:
        return {"supported": True, "registered": False, "command": "", "platform": "windows"}


def register_file_assoc_async(here: Path = HERE) -> None:
    def _run():
        try:
            register_file_assoc(here)
        except Exception:
            pass
    threading.Thread(target=_run, daemon=True).start()
