"""Per-second Meta retention analysis, immutable render manifests, src Ranking & AI UCB selector.

Implements SPEC_PER_SECOND_RETENTION_SRC_RANKING.md:
- `data/render_manifests/<render_id>.json`: frozen scene timeline captured on every final render
- `data/ad_video_links.json`: Ad <-> Meta Video <-> Render Manifest mapping
- `data/ad_retention_cache.json`: cached per-ad per-second retention & scene drop analysis
- `data/src_rankings.json`: Bayesian-shrunk 0-100 score + S/A/B/C/D/NEW grade per library clip_id
- `rank_candidates()` + `pick_weighted()`: Explore-Exploit (UCB + Fatigue) selector for AI clip choice
"""
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import threading
import time

from app_manager import atomic, read

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
THUMBS_DIR = DATA_DIR / "thumbs"
LIBRARY_FILE = DATA_DIR / "library.json"
MANIFEST_DIR = DATA_DIR / "render_manifests"
LINKS_FILE = DATA_DIR / "ad_video_links.json"
RETENTION_CACHE_FILE = DATA_DIR / "ad_retention_cache.json"
IMPORTED_RETENTION_FILE = DATA_DIR / "ad_retention_imported.json"
RANKINGS_FILE = DATA_DIR / "src_rankings.json"
PROJECTS_DIR = DATA_DIR / "projects"

_LOCK = threading.RLock()
_LIB_CACHE = {"mtime": -1.0, "by_id": {}, "by_rel": {}, "by_name": {}}
_VID_EXT = (".mp4", ".mov", ".mkv", ".m4v", ".webm")
_IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")

PRIOR_SCORE = 55.0
PRIOR_WEIGHT = 600.0
MIN_AD_IMPRESSIONS = 300
MIN_SCENE_ENTRIES = 80.0
MAX_ENTRY_WEIGHT = 5000.0


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def zone_of(a: float, slot_type: str = "") -> str:
    st = (slot_type or "").strip().lower()
    if st == "hook" or float(a or 0) < 3.0:
        return "hook"
    if st == "cta":
        return "late"
    t = float(a or 0)
    if t < 10.0:
        return "early"
    if t < 25.0:
        return "mid"
    return "late"


def _file_sha1(path: Path) -> str:
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""


def _norm_rel_key(raw_path: str) -> str:
    """Normalize any path (D:\\..., E:\\..., @product/<product_id>/..., rel) into a drive-independent lookup key."""
    s = str(raw_path or "").strip()
    if not s:
        return ""
    try:
        import studio_paths
        remapped = studio_paths.remap(s)
        if remapped:
            s = remapped
    except Exception:
        pass
    p = s.replace("\\", "/").strip()
    low = p.lower()
    for anchor in ("/sources/", "/ai_gen/", "/staged_footage/", "/sound_collection/", "/outputs/"):
        pos = low.find(anchor)
        if pos >= 0:
            return low[pos + 1:]
    if low.startswith(("sources/", "ai_gen/", "staged_footage/", "sound_collection/", "outputs/")):
        return low
    if len(low) >= 3 and low[1] == ":" and low[2] == "/":
        low = low[3:]
    return low.lstrip("/")


def _lib_index() -> dict:
    """Cached index of data/library.json by id, normalized relative path, and unique filename."""
    try:
        mt = LIBRARY_FILE.stat().st_mtime if LIBRARY_FILE.is_file() else 0.0
    except OSError:
        mt = 0.0
    with _LOCK:
        if _LIB_CACHE["mtime"] == mt and _LIB_CACHE["by_id"]:
            return _LIB_CACHE
    raw = read(LIBRARY_FILE, {})
    items = raw.get("items") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    by_id, by_rel, by_name = {}, {}, {}
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        cid = str(it.get("id") or "").strip()
        if not cid:
            continue
        by_id[cid] = it
        for field in ("rel", "path"):
            k = _norm_rel_key(it.get(field) or "")
            if k:
                by_rel[k] = cid
        nm = Path(str(it.get("path") or it.get("rel") or it.get("name") or "")).name.lower()
        if nm:
            by_name.setdefault(nm, []).append(cid)
    with _LOCK:
        _LIB_CACHE.update(mtime=mt, by_id=by_id, by_rel=by_rel, by_name=by_name)
        return _LIB_CACHE


def canonical_clip_id(clip_id: str, clip_path: str = "") -> str:
    """Resolve random/stale project clip_id to the real data/library.json clip_id when available."""
    idx = _lib_index()
    cid = str(clip_id or "").strip()
    if cid and cid in idx["by_id"]:
        return cid
    if clip_path:
        rk = _norm_rel_key(clip_path)
        if rk and rk in idx["by_rel"]:
            return idx["by_rel"][rk]
        nm = Path(str(clip_path).replace("\\", "/")).name.lower()
        cands = idx["by_name"].get(nm) or []
        if len(cands) == 1:
            return cands[0]
    if cid:
        return cid
    if clip_path:
        return "sc" + hashlib.md5(_norm_rel_key(clip_path).encode("utf-8")).hexdigest()[:14]
    return ""


def _resolve_media_file(raw_path: str) -> str:
    s = str(raw_path or "").strip()
    if not s:
        return ""
    try:
        import studio_paths
        s = studio_paths.remap(s) or s
    except Exception:
        pass
    if os.path.isfile(s):
        return s
    return ""


def _write_thumb_from_media(media_path: str, thumb_path: Path, seek_sec: float = 0.5) -> bool:
    """Extract a crisp 220px JPEG thumbnail from an image or video file (Unicode-safe on Windows)."""
    if not media_path or not os.path.isfile(media_path):
        return False
    low = media_path.lower()
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = thumb_path.with_suffix(".tmp.jpg")
    try:
        import cv2
        import numpy as np
        if low.endswith(_IMG_EXT):
            im = cv2.imdecode(np.fromfile(media_path, dtype=np.uint8), cv2.IMREAD_COLOR)
            if im is None:
                return False
            hh, ww = im.shape[:2]
            if ww <= 0 or hh <= 0:
                return False
            tw = 220
            th = max(1, int(round(tw * hh / ww)))
            resized = cv2.resize(im, (tw, th), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            if ok:
                tmp_path.write_bytes(buf.tobytes())
                tmp_path.replace(thumb_path)
                return True
            return False
        if low.endswith(_VID_EXT):
            cap = cv2.VideoCapture(media_path)
            fr = None
            try:
                fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
                total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
                dur = (total / fps) if (fps > 0 and total > 0) else 0.0
                target_s = min(max(float(seek_sec or 0.0), 0.35), max(dur - 0.15, 0.0)) if dur > 0 else max(float(seek_sec or 0.0), 0.0)
                if total > 2:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(target_s * fps), max(int(total) - 2, 0)))
                else:
                    cap.set(cv2.CAP_PROP_POS_MSEC, target_s * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frame = cap.read()
                if ok and frame is not None:
                    fr = frame
            finally:
                cap.release()
            if fr is not None:
                hh, ww = fr.shape[:2]
                if ww > 0 and hh > 0:
                    tw = 220
                    th = max(1, int(round(tw * hh / ww)))
                    resized = cv2.resize(fr, (tw, th), interpolation=cv2.INTER_AREA)
                    ok, buf = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
                    if ok:
                        tmp_path.write_bytes(buf.tobytes())
                        tmp_path.replace(thumb_path)
                        return True
    except Exception:
        pass
    finally:
        tmp_path.unlink(missing_ok=True)
    if low.endswith(_VID_EXT):
        try:
            ss = f"{max(0.0, float(seek_sec or 0.35)):.2f}"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-ss", ss, "-i", media_path,
                 "-frames:v", "1", "-vf", "scale=220:-2", "-q:v", "4", str(tmp_path)],
                capture_output=True, timeout=12, check=False,
            )
            if tmp_path.is_file() and tmp_path.stat().st_size > 400:
                tmp_path.replace(thumb_path)
                return True
        except Exception:
            pass
        finally:
            tmp_path.unlink(missing_ok=True)
    return False


def ensure_thumb(thumb_id: str, clip_path: str = "", seek_sec: float = 0.5,
                 fallback_video: str = "", fallback_sec: float = 0.0) -> bool:
    """Guarantee data/thumbs/<thumb_id>.jpg exists (from cache, source media, or rendered final video)."""
    tid = re.sub(r"[^A-Za-z0-9._-]", "", str(thumb_id or "").strip())
    if not tid:
        return False
    tpath = THUMBS_DIR / f"{tid}.jpg"
    try:
        if tpath.is_file() and tpath.stat().st_size > 400:
            return True
    except OSError:
        pass
    media = _resolve_media_file(clip_path)
    if not media:
        idx = _lib_index()
        it = idx["by_id"].get(tid)
        if it:
            media = _resolve_media_file(it.get("path") or it.get("rel") or "")
    if media and _write_thumb_from_media(media, tpath, seek_sec=seek_sec):
        return True
    fb = _resolve_media_file(fallback_video)
    if fb and _write_thumb_from_media(fb, tpath, seek_sec=max(0.1, float(fallback_sec or 0.0))):
        return True
    return False


def resolve_and_ensure_thumb(thumb_id: str, path_hint: str = "", seek: float = 0.5, out_hint: str = "") -> Path | None:
    """Used by server.py GET /thumb/<id>.jpg when cached jpg is missing."""
    tid = re.sub(r"[^A-Za-z0-9._-]", "", str(thumb_id or "").strip())
    if not tid:
        return None
    tpath = THUMBS_DIR / f"{tid}.jpg"
    if tpath.is_file() and tpath.stat().st_size > 400:
        return tpath
    if path_hint:
        cid = canonical_clip_id(tid, path_hint)
        if cid and cid != tid:
            alt = THUMBS_DIR / f"{cid}.jpg"
            if alt.is_file() and alt.stat().st_size > 400:
                return alt
        if ensure_thumb(tid, clip_path=path_hint, seek_sec=seek, fallback_video=out_hint, fallback_sec=seek):
            return tpath
    if ensure_thumb(tid, seek_sec=seek, fallback_video=out_hint, fallback_sec=seek):
        return tpath
    for folder in (MANIFEST_DIR, PROJECTS_DIR):
        if not folder.is_dir():
            continue
        for jf in sorted(folder.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:40]:
            d = read(jf, {})
            if not isinstance(d, dict):
                continue
            out_p = str(d.get("output_path") or "")
            for s in (d.get("scenes") or d.get("slots") or []):
                clip = s.get("clip") if isinstance(s.get("clip"), dict) else s
                sc_id = str(clip.get("id") or s.get("clip_id") or "")
                if sc_id == tid:
                    cp = str(clip.get("path") or s.get("clip_path") or "")
                    c_in = float(clip.get("in") or s.get("clip_in") or 0.0)
                    mid = (float(s.get("a") or 0) + float(s.get("b") or 0)) / 2.0
                    if ensure_thumb(tid, clip_path=cp, seek_sec=c_in + 0.4, fallback_video=out_p, fallback_sec=mid):
                        return tpath
    return tpath if tpath.is_file() else None


def enrich_scenes(scenes: list, output_path: str = "", ensure_thumbs: bool = True) -> list:
    """Normalize every scene's clip_id to canonical library ID and guarantee thumbnails exist."""
    out = []
    for i, raw in enumerate(scenes or []):
        if not isinstance(raw, dict):
            continue
        s = dict(raw)
        cp = str(s.get("clip_path") or "")
        orig_id = str(s.get("clip_id") or "")
        canon = canonical_clip_id(orig_id, cp)
        a = float(s.get("a") or 0)
        b = float(s.get("b") or a)
        mid = (a + b) / 2.0
        if not canon and output_path:
            canon = "sc" + hashlib.md5(f"{output_path}:{i}:{a:.2f}:{b:.2f}".encode("utf-8")).hexdigest()[:14]
        s["clip_id"] = canon
        if not s.get("clip_name") and cp:
            s["clip_name"] = Path(cp.replace("\\", "/")).name
        if ensure_thumbs and canon:
            c_in = float(s.get("clip_in") or 0.0)
            s["thumb_ok"] = ensure_thumb(
                canon,
                clip_path=cp,
                seek_sec=c_in + 0.4,
                fallback_video=output_path,
                fallback_sec=mid,
            )
        out.append(s)
    return out


def _load_project_tracks(project_name: str) -> dict:
    """Read spoken lines[] and per-slot texts[] from data/projects/<name>.json for retention cliff attribution."""
    pn = str(project_name or "").strip()
    if not pn:
        return {"lines": [], "slot_texts": {}}
    safe = re.sub(r"[^\w\-]", "_", pn)
    fp = PROJECTS_DIR / f"{safe}.json"
    if not fp.is_file():
        return {"lines": [], "slot_texts": {}}
    proj = read(fp, {})
    if not isinstance(proj, dict):
        return {"lines": [], "slot_texts": {}}
    lines = []
    for ln in (proj.get("lines") or []):
        if not isinstance(ln, dict):
            continue
        txt = str(ln.get("text") or "").strip()
        if txt:
            lines.append({
                "a": float(ln.get("a") or 0.0),
                "b": float(ln.get("b") or ln.get("a") or 0.0),
                "text": txt,
            })
    slot_texts = {}
    for i, sl in enumerate(proj.get("slots") or []):
        if not isinstance(sl, dict):
            continue
        parts = []
        for t in (sl.get("texts") or []):
            if isinstance(t, dict) and str(t.get("text") or "").strip():
                parts.append(str(t.get("text")).strip().replace("\n", " "))
        for g in (sl.get("graphics") or []):
            if isinstance(g, dict):
                gt = str(g.get("title") or g.get("body") or g.get("text") or "").strip()
                if gt:
                    parts.append("[" + gt[:40] + "]")
        if parts:
            slot_texts[i] = " · ".join(parts)[:180]
    return {"lines": lines, "slot_texts": slot_texts}


def _spoken_in_window(lines: list, a: float, b: float, pad: float = 0.6) -> str:
    hits = [ln["text"] for ln in (lines or []) if ln["a"] <= b + pad and ln["b"] >= a - pad]
    return " ".join(hits).strip()[:180]


def _scenes_from_project(proj: dict, output_path: str = "") -> list:
    scenes = []
    proj_lines = [
        {"a": float(ln.get("a") or 0), "b": float(ln.get("b") or ln.get("a") or 0), "text": str(ln.get("text") or "").strip()}
        for ln in (proj.get("lines") or []) if isinstance(ln, dict) and str(ln.get("text") or "").strip()
    ]
    for idx, s in enumerate(proj.get("slots") or []):
        a = round(float(s.get("a") or 0), 3)
        b = round(float(s.get("b") or a), 3)
        clip = s.get("clip") or {}
        layers = s.get("layers") or []
        layer_ids = [
            canonical_clip_id(str(l.get("clip", {}).get("id") or ""), str(l.get("clip", {}).get("path") or ""))
            for l in layers if isinstance(l, dict) and (l.get("clip", {}).get("id") or l.get("clip", {}).get("path"))
        ]
        cp = str(clip.get("path") or "")
        cid = canonical_clip_id(str(clip.get("id") or ""), cp)
        onscreen_parts = [str(t.get("text") or "").strip().replace("\n", " ") for t in (s.get("texts") or []) if isinstance(t, dict) and str(t.get("text") or "").strip()]
        scenes.append({
            "idx": idx,
            "a": a,
            "b": b,
            "zone": zone_of(a, s.get("type", "")),
            "slot_type": str(s.get("type") or ""),
            "clip_id": cid,
            "clip_path": cp,
            "clip_name": str(clip.get("name") or (Path(cp.replace("\\", "/")).name if cp else "")),
            "clip_in": float(clip.get("in") or 0),
            "clip_speed": float(clip.get("speed") or 1.0),
            "layer_clip_ids": [x for x in layer_ids if x],
            "spoken_text": _spoken_in_window(proj_lines, a, b, pad=0.25),
            "onscreen_text": " · ".join(onscreen_parts)[:180],
        })
    return enrich_scenes(scenes, output_path=output_path, ensure_thumbs=False)


# ---------- 1. Render Manifests & Canonical FINAL_ADS Directory ----------
def final_ads_root() -> Path:
    try:
        import studio_paths
        return Path(studio_paths.FINAL_ADS)
    except Exception:
        return HERE.parent.parent / "OUTPUTS" / "FINAL_ADS"


def _extract_hvr(text: str) -> str:
    m = re.search(r"\b(HVR[0-9A-F]{6})\b", str(text or "").upper())
    return m.group(1) if m else ""


def _probe_video_duration(video_path: Path) -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video_path)],
            text=True, stderr=subprocess.DEVNULL, timeout=15,
        ).strip()
        return float(out) if out else 0.0
    except Exception:
        return 0.0


def _detect_video_scenes(video_path: Path, min_len: float = 1.0, threshold: float = 0.42) -> list:
    """Auto-detect scene cuts for legacy/external MP4s dropped into FINAL_ADS without a Studio project."""
    dur = _probe_video_duration(video_path)
    cuts = [0.0]
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(video_path))
        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if dur <= 0 and fps > 0 and total > 0:
                dur = total / fps
            step = max(1, int(round(fps / 4.0)))  # sample 4 fps (fast: ~1.5s for 45s video)
            prev_hist = None
            idx = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if idx % step == 0:
                    t = idx / fps
                    small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
                    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
                    hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
                    cv2.normalize(hist, hist)
                    if prev_hist is not None and (t - cuts[-1]) >= min_len:
                        diff = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
                        if diff >= threshold:
                            cuts.append(round(t, 2))
                    prev_hist = hist
                idx += 1
        finally:
            cap.release()
    except Exception:
        pass
    if dur <= 0:
        dur = max(cuts[-1] + 2.0, 5.0)
    if len(cuts) == 1:
        # Continuous shot: split every ~4s so retention analysis still works cleanly
        step_s = 3.0 if dur <= 18 else 4.0
        t = step_s
        while t < dur - 1.5:
            cuts.append(round(t, 2))
            t += step_s
    if dur - cuts[-1] < 0.6 and len(cuts) > 1:
        cuts[-1] = round(dur, 2)
    else:
        cuts.append(round(dur, 2))

    scenes = []
    for i in range(len(cuts) - 1):
        a, b = round(cuts[i], 2), round(cuts[i + 1], 2)
        if b - a < 0.35:
            continue
        cid = "fa" + hashlib.md5(f"{video_path.name}:{i}:{a:.2f}:{b:.2f}".encode("utf-8")).hexdigest()[:14]
        scenes.append({
            "idx": len(scenes),
            "a": a,
            "b": b,
            "zone": zone_of(a, "hook" if i == 0 else ("cta" if i == len(cuts) - 2 else "")),
            "slot_type": "hook" if i == 0 else ("cta" if i == len(cuts) - 2 else "scene"),
            "clip_id": cid,
            "clip_path": "",
            "clip_name": f"{video_path.stem} · cảnh #{len(scenes)+1} ({a:.1f}-{b:.1f}s)",
            "clip_in": a,
            "clip_speed": 1.0,
            "layer_clip_ids": [],
        })
    return scenes


def build_manifest_from_video(mp4_path: Path, product: str, folder_name: str,
                              scenes: list = None, project_name: str = "") -> dict:
    """Create and persist manifest.json next to a video inside FINAL_ADS/<product>/<folder>/."""
    mp4_path = Path(mp4_path)
    prod = re.sub(r"[^A-Za-z0-9_\-]", "_", str(product or "main"))
    fold = re.sub(r"[^A-Za-z0-9_\-]", "_", str(folder_name or mp4_path.stem))
    render_id = f"final:{prod}/{fold}"
    code = (_extract_hvr(mp4_path.name) or ("HVR" + hashlib.sha1(render_id.encode()).hexdigest()[:6].upper())).upper()
    dur = _probe_video_duration(mp4_path)
    sc = list(scenes) if scenes else _detect_video_scenes(mp4_path)
    if dur <= 0 and sc:
        dur = max((float(s.get("b") or 0) for s in sc), default=0.0)
    sc = enrich_scenes(sc, output_path=str(mp4_path), ensure_thumbs=True)
    manifest = {
        "render_id": render_id,
        "hvr_code": code,
        "project_name": str(project_name or fold),
        "product": prod,
        "output_file": mp4_path.name,
        "output_path": str(mp4_path),
        "output_sha1": _file_sha1(mp4_path) if mp4_path.is_file() else "",
        "duration": round(dur, 3),
        "rendered_at": _iso_now(),
        "approved": True,
        "superseded": False,
        "source_kind": "final_ads",
        "scenes": sc,
    }
    atomic(mp4_path.parent / "manifest.json", manifest)
    return manifest


def scan_final_ads(auto_detect: bool = True) -> dict:
    """Scan OUTPUTS/FINAL_ADS/<product>/<project>/; auto-generate manifest.json for pasted MP4s without one."""
    root = final_ads_root()
    items = []
    created = []
    if not root.is_dir():
        return {"root": str(root), "items": items, "created": created}
    for prod_dir in sorted(root.iterdir()):
        if not prod_dir.is_dir() or prod_dir.name.startswith("."):
            continue
        prod = prod_dir.name
        for proj_dir in sorted(prod_dir.iterdir()):
            if not proj_dir.is_dir() or proj_dir.name.startswith("."):
                continue
            mp4s = sorted([f for f in proj_dir.iterdir() if f.is_file() and f.suffix.lower() == ".mp4" and not f.name.startswith("._")],
                          key=lambda x: x.stat().st_mtime, reverse=True)
            mf_path = proj_dir / "manifest.json"
            m = read(mf_path, {}) if mf_path.is_file() else {}
            if not isinstance(m, dict) or not m.get("scenes"):
                if mp4s and auto_detect:
                    # Check if a matching HV Studio project exists with the same folder name
                    pfile = PROJECTS_DIR / f"{proj_dir.name}.json"
                    proj = read(pfile, {}) if pfile.is_file() else {}
                    sc = _scenes_from_project(proj, output_path=str(mp4s[0])) if (isinstance(proj, dict) and proj.get("slots")) else None
                    m = build_manifest_from_video(mp4s[0], prod, proj_dir.name, scenes=sc, project_name=proj_dir.name)
                    created.append(m["render_id"])
                else:
                    continue
            else:
                # Keep manifest synced if user replaced the MP4 file in this folder
                changed = False
                expected_rid = f"final:{prod}/{proj_dir.name}"
                if m.get("render_id") != expected_rid:
                    m["render_id"] = expected_rid
                    changed = True
                if mp4s and str(m.get("output_path") or "") != str(mp4s[0]):
                    m["output_file"] = mp4s[0].name
                    m["output_path"] = str(mp4s[0])
                    changed = True
                if changed:
                    atomic(mf_path, m)
            items.append(m)
    return {"root": str(root), "items": items, "created": created}


def save_render_manifest(proj: dict, output_path: str, duration: float = None, hvr_code: str = "") -> dict:
    """Freeze project timeline at render completion.
    If output_path is inside FINAL_ADS/<product>/<project>/, writes manifest.json right beside the FINAL MP4
    with canonical render_id `final:<product>/<project>` and supersedes older drafts.
    """
    out = Path(output_path)
    pname = re.sub(r"[^\w\-]", "_", str(proj.get("name") or out.stem))
    prod = re.sub(r"[^\w\-]", "_", str(proj.get("product") or "main"))
    in_final_ads = False
    try:
        rel_fa = out.resolve().relative_to(final_ads_root().resolve())
        if len(rel_fa.parts) >= 3:
            prod = rel_fa.parts[0]
            fold = rel_fa.parts[1]
            in_final_ads = True
        else:
            fold = pname
    except ValueError:
        fold = pname

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    render_id = f"final:{prod}/{fold}" if in_final_ads else f"{pname}__{stamp}"
    code = (hvr_code or _extract_hvr(out.name) or ("HVR" + hashlib.sha1(render_id.encode()).hexdigest()[:6].upper())).upper()
    scenes = _scenes_from_project(proj, output_path=str(out))
    scenes = enrich_scenes(scenes, output_path=str(out), ensure_thumbs=True)
    dur = float(duration) if duration is not None else max((s["b"] for s in scenes), default=0.0)
    manifest = {
        "render_id": render_id,
        "hvr_code": code,
        "project_name": str(proj.get("name") or pname),
        "product": prod,
        "output_file": out.name,
        "output_path": str(out),
        "output_sha1": _file_sha1(out) if out.is_file() else "",
        "duration": round(dur, 3),
        "rendered_at": _iso_now(),
        "approved": bool(in_final_ads),
        "superseded": False,
        "source_kind": "final_ads" if in_final_ads else "manifest",
        "scenes": scenes,
    }
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        if in_final_ads:
            out.parent.mkdir(parents=True, exist_ok=True)
            atomic(out.parent / "manifest.json", manifest)
        # Mark older drafts of the same project in data/render_manifests/ as superseded
        for p in MANIFEST_DIR.glob("*.json"):
            old = read(p, {})
            if isinstance(old, dict) and old.get("project_name") == manifest["project_name"] and (in_final_ads or not old.get("approved")):
                old["superseded"] = True
                atomic(p, old)
        if not in_final_ads:
            atomic(MANIFEST_DIR / f"{render_id}.json", manifest)
    return manifest


def approve_render_manifest(render_id: str = "", output_file: str = "", project_name: str = "") -> dict:
    """Mark one final render as 'Đã edit xong / Chốt bản cuối' and supersede all older renders of that project."""
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        target_path, target_data = None, None
        files = sorted(MANIFEST_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
        for p in files:
            m = read(p, {})
            if not isinstance(m, dict):
                continue
            if render_id and m.get("render_id") == render_id:
                target_path, target_data = p, m
                break
            if output_file and m.get("output_file") == output_file:
                target_path, target_data = p, m
                break
            if not render_id and not output_file and project_name and m.get("project_name") == project_name:
                target_path, target_data = p, m
                break
        if not target_data:
            # Fallback: freeze current project if no manifest existed yet
            if project_name and (PROJECTS_DIR / f"{project_name}.json").is_file():
                proj = read(PROJECTS_DIR / f"{project_name}.json", {})
                target_data = save_render_manifest(proj, output_file or f"{project_name}_final.mp4")
                target_path = MANIFEST_DIR / f"{target_data['render_id']}.json"
            else:
                raise ValueError("Không tìm thấy bản render final để chốt.")

        pname = target_data.get("project_name", "")
        for p in MANIFEST_DIR.glob("*.json"):
            m = read(p, {})
            if not isinstance(m, dict) or m.get("project_name") != pname:
                continue
            if p == target_path:
                m["approved"] = True
                m["superseded"] = False
                m["approved_at"] = _iso_now()
            else:
                m["approved"] = False
                m["superseded"] = True
            atomic(p, m)
        target_data["approved"] = True
        target_data["superseded"] = False
        target_data["approved_at"] = _iso_now()
        return target_data


def get_manifest(render_id: str, ensure_thumbs: bool = False) -> dict:
    if not render_id:
        return {}
    if render_id.startswith("final:"):
        sub = render_id.split(":", 1)[1].strip("/")
        parts = [re.sub(r"[^A-Za-z0-9_\-]", "_", x) for x in sub.split("/") if x]
        if len(parts) == 2:
            mf = final_ads_root() / parts[0] / parts[1] / "manifest.json"
            if mf.is_file():
                m = read(mf, {})
                if isinstance(m, dict) and m.get("scenes"):
                    m["scenes"] = enrich_scenes(m.get("scenes") or [], output_path=str(m.get("output_path") or ""), ensure_thumbs=ensure_thumbs)
                return m
        return {}
    if render_id.startswith("project:"):
        pname = render_id.split(":", 1)[1]
        pfile = PROJECTS_DIR / f"{pname}.json"
        if pfile.is_file():
            proj = read(pfile, {})
            if isinstance(proj, dict) and proj.get("slots"):
                out_p = ""
                out_dir = HERE / "out"
                if out_dir.is_dir():
                    cands = sorted(out_dir.glob(f"{pname}*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
                    if cands:
                        out_p = str(cands[0])
                scenes = _scenes_from_project(proj, output_path=out_p)
                if ensure_thumbs:
                    scenes = enrich_scenes(scenes, output_path=out_p, ensure_thumbs=True)
                return {
                    "render_id": render_id,
                    "project_name": pname,
                    "product": str(proj.get("product") or ""),
                    "output_file": Path(out_p).name if out_p else (pname + ".mp4"),
                    "output_path": out_p,
                    "duration": round(max((s["b"] for s in scenes), default=0.0), 3),
                    "rendered_at": "",
                    "scenes": scenes,
                }
        return {}
    safe = re.sub(r"[^\w\-]", "_", str(render_id))
    f = MANIFEST_DIR / f"{safe}.json"
    if not f.is_file():
        return {}
    m = read(f, {})
    if isinstance(m, dict) and m.get("scenes"):
        m["scenes"] = enrich_scenes(m.get("scenes") or [], output_path=str(m.get("output_path") or ""), ensure_thumbs=ensure_thumbs)
    return m


def list_manifests(include_projects: bool = True, only_active: bool = True) -> list:
    items = []
    seen_projects = set()
    # 1. Primary source: canonical OUTPUTS/FINAL_ADS/<product>/<project>/manifest.json
    fa_scan = scan_final_ads(auto_detect=False)
    fa_mans = sorted(fa_scan["items"], key=lambda m: m.get("rendered_at") or "", reverse=True)
    for m in fa_mans:
        pname = m.get("project_name", "")
        if pname:
            seen_projects.add(pname)
        code = m.get("hvr_code") or _extract_hvr(m.get("output_file", ""))
        items.append({
            "render_id": m["render_id"],
            "hvr_code": code,
            "project_name": pname,
            "product": m.get("product", ""),
            "output_file": "★ FINAL · " + (m.get("output_file", "") or pname),
            "raw_output_file": m.get("output_file", ""),
            "output_path": m.get("output_path", ""),
            "duration": m.get("duration", 0),
            "scenes_count": len(m.get("scenes") or []),
            "rendered_at": m.get("rendered_at", ""),
            "approved": True,
            "kind": "final_ads",
        })
    # 2. Legacy data/render_manifests (only for projects not yet in FINAL_ADS)
    if MANIFEST_DIR.is_dir():
        raw_mans = []
        for p in sorted(MANIFEST_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            m = read(p, {})
            if isinstance(m, dict) and m.get("render_id"):
                raw_mans.append(m)
        raw_mans.sort(key=lambda m: (0 if m.get("approved") else 1, m.get("rendered_at") or ""), reverse=False)
        for m in raw_mans:
            if only_active and m.get("superseded"):
                continue
            pname = m.get("project_name", "")
            if only_active and pname and pname in seen_projects:
                continue
            if pname:
                seen_projects.add(pname)
            code = m.get("hvr_code") or _extract_hvr(m.get("output_file", ""))
            tag = "✔ Chốt cuối · " if m.get("approved") else ""
            items.append({
                "render_id": m["render_id"],
                "hvr_code": code,
                "project_name": pname,
                "product": m.get("product", ""),
                "output_file": tag + (m.get("output_file", "") or pname),
                "raw_output_file": m.get("output_file", ""),
                "duration": m.get("duration", 0),
                "scenes_count": len(m.get("scenes") or []),
                "rendered_at": m.get("rendered_at", ""),
                "approved": bool(m.get("approved")),
                "kind": "manifest",
            })
    if include_projects and PROJECTS_DIR.is_dir():
        for p in sorted(PROJECTS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.name.startswith("._") or p.stem in seen_projects:
                continue
            proj = read(p, {})
            if not isinstance(proj, dict) or not proj.get("slots"):
                continue
            dur = round(max((float(s.get("b") or 0) for s in proj["slots"]), default=0.0), 2)
            items.append({
                "render_id": "project:" + p.stem,
                "hvr_code": "",
                "project_name": p.stem,
                "product": str(proj.get("product") or ""),
                "output_file": f"[Project] {p.stem} ({dur}s)",
                "raw_output_file": p.stem,
                "duration": dur,
                "scenes_count": len(proj["slots"]),
                "rendered_at": "",
                "approved": False,
                "kind": "project",
            })
    return items


# ---------- 2. Ad <-> Video <-> Render Links ----------
def load_links() -> dict:
    data = read(LINKS_FILE, {})
    return data if isinstance(data, dict) else {}


def link_ad(ad_id: str, render_id: str = "", video_id: str = "", page_id: str = "",
            campaign_id: str = "", ad_name: str = "", project_name: str = "") -> dict:
    aid = str(ad_id or "").strip()
    if not aid:
        raise ValueError("Thiếu ad_id để liên kết.")
    rid = str(render_id or "").strip()
    if not rid and project_name:
        rid = "project:" + str(project_name).strip()
    with _LOCK:
        links = load_links()
        cur = links.get(aid) or {}
        entry = {
            "ad_id": aid,
            "campaign_id": str(campaign_id or cur.get("campaign_id") or ""),
            "ad_name": str(ad_name or cur.get("ad_name") or ""),
            "page_id": str(page_id or cur.get("page_id") or ""),
            "video_id": str(video_id or cur.get("video_id") or ""),
            "render_id": rid or cur.get("render_id", ""),
            "linked_at": _iso_now(),
        }
        links[aid] = entry
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic(LINKS_FILE, links)
        return entry


def unlink_ad(ad_id: str) -> bool:
    aid = str(ad_id or "").strip()
    with _LOCK:
        links = load_links()
        if aid in links:
            del links[aid]
            atomic(LINKS_FILE, links)
            return True
        return False


def links_lite() -> list:
    """Compact list of linked Ads for the Meta Business Suite Bookmarklet picker."""
    out = []
    for aid, lk in load_links().items():
        if not isinstance(lk, dict):
            continue
        rid = lk.get("render_id", "")
        m = get_manifest(rid) if rid else {}
        out.append({
            "ad_id": str(lk.get("ad_id") or aid),
            "ad_name": str(lk.get("ad_name") or aid),
            "video_id": str(lk.get("video_id") or ""),
            "render_id": rid,
            "project_name": str(m.get("project_name") or ""),
            "duration": float(m.get("duration") or 0),
        })
    return out


# ---------- 3. Monotone Cubic (PCHIP) Interpolation ----------
def interpolate_pchip(xs: list, ys: list, duration: float) -> list:
    """Fritsch-Carlson monotone piecewise cubic Hermite interpolation -> [{t, pct}].
    Deduplicates points closer than 0.5s and enforces non-increasing monotonicity.
    """
    raw = sorted((float(x), max(0.0, min(100.0, float(y)))) for x, y in zip(xs, ys))
    if not raw:
        return []
    pts = []
    for x, y in raw:
        if pts and abs(x - pts[-1][0]) < 0.5:
            continue
        if pts:
            y = min(y, pts[-1][1])
        pts.append((x, y))
    if not pts:
        return []
    px = [p[0] for p in pts]
    py = [p[1] for p in pts]
    n = len(px)
    dur = max(float(duration or px[-1]), 1.0)
    steps = max(1, int(round(dur)))
    if n == 1:
        return [{"t": float(t), "pct": round(py[0], 2)} for t in range(steps + 1)]

    h = [px[i + 1] - px[i] for i in range(n - 1)]
    delta = [(py[i + 1] - py[i]) / h[i] if h[i] > 0 else 0.0 for i in range(n - 1)]

    m = [0.0] * n
    if n == 2:
        m[0] = m[1] = delta[0]
    else:
        for i in range(1, n - 1):
            if delta[i - 1] * delta[i] <= 0:
                m[i] = 0.0
            else:
                w1 = 2 * h[i] + h[i - 1]
                w2 = h[i] + 2 * h[i - 1]
                m[i] = (w1 + w2) / (w1 / delta[i - 1] + w2 / delta[i])
        # Endpoint slopes
        d0 = ((2 * h[0] + h[1]) * delta[0] - h[0] * delta[1]) / (h[0] + h[1])
        if d0 * delta[0] <= 0:
            d0 = 0.0
        elif delta[0] * delta[1] < 0 and abs(d0) > abs(3 * delta[0]):
            d0 = 3 * delta[0]
        m[0] = d0
        dn = ((2 * h[-1] + h[-2]) * delta[-1] - h[-1] * delta[-2]) / (h[-1] + h[-2])
        if dn * delta[-1] <= 0:
            dn = 0.0
        elif delta[-1] * delta[-2] < 0 and abs(dn) > abs(3 * delta[-1]):
            dn = 3 * delta[-1]
        m[-1] = dn

    def eval_at(t: float) -> float:
        if t <= px[0]:
            return py[0]
        if t >= px[-1]:
            return py[-1]
        lo, hi = 0, n - 2
        while lo < hi:
            mid = (lo + hi) // 2
            if px[mid + 1] < t:
                lo = mid + 1
            else:
                hi = mid
        i = lo
        hi_len = h[i]
        s = (t - px[i]) / hi_len if hi_len > 0 else 0.0
        s2 = s * s
        s3 = s2 * s
        val = (
            (2 * s3 - 3 * s2 + 1) * py[i]
            + (s3 - 2 * s2 + s) * hi_len * m[i]
            + (-2 * s3 + 3 * s2) * py[i + 1]
            + (s3 - s2) * hi_len * m[i + 1]
        )
        return max(0.0, min(100.0, val))

    return [{"t": float(t), "pct": round(eval_at(float(t)), 2)} for t in range(steps + 1)]


def _interp_curve(points: list, t: float) -> float:
    if not points:
        return 0.0
    if t <= points[0]["t"]:
        return float(points[0]["pct"])
    if t >= points[-1]["t"]:
        return float(points[-1]["pct"])
    for i in range(len(points) - 1):
        p0, p1 = points[i], points[i + 1]
        if p0["t"] <= t <= p1["t"]:
            span = p1["t"] - p0["t"]
            if span <= 1e-9:
                return float(p0["pct"])
            frac = (t - p0["t"]) / span
            return float(p0["pct"]) + frac * (float(p1["pct"]) - float(p0["pct"]))
    return float(points[-1]["pct"])


# ---------- 4. Per-Scene Drop & Zone Scoring ----------
def _lerp_clamp(val: float, x0: float, y0: float, x1: float, y1: float) -> float:
    if abs(x1 - x0) < 1e-9:
        return y0
    f = (val - x0) / (x1 - x0)
    f = max(0.0, min(1.0, f))
    return y0 + f * (y1 - y0)


def score_scene(zone: str, drop_per_sec: float, hook_3s_pct: float = None) -> float:
    """Normalize scene score 0..100 according to SPEC §3.2 zone thresholds."""
    if zone == "hook" and hook_3s_pct is not None:
        h = float(hook_3s_pct)
        if h >= 40.0:
            return min(100.0, 85.0 + (h - 40.0) * 0.6)
        if h >= 28.0:
            return _lerp_clamp(h, 28.0, 55.0, 40.0, 85.0)
        if h >= 18.0:
            return _lerp_clamp(h, 18.0, 35.0, 28.0, 55.0)
        return max(0.0, _lerp_clamp(h, 0.0, 0.0, 18.0, 35.0))

    # (good_dps -> 85, mid_dps -> 55, bad_dps -> 35)
    bands = {
        "hook": (5.0, 9.0, 15.0),
        "early": (4.0, 7.0, 12.0),
        "mid": (2.5, 5.0, 9.0),
        "late": (2.0, 4.0, 7.5),
    }
    good, mid, bad = bands.get(zone, (3.0, 6.0, 10.0))
    d = max(0.0, float(drop_per_sec))
    if d <= good:
        return min(100.0, 85.0 + (good - d) / max(good, 0.5) * 15.0)
    if d <= mid:
        return _lerp_clamp(d, good, 85.0, mid, 55.0)
    if d <= bad:
        return _lerp_clamp(d, mid, 55.0, bad, 35.0)
    return max(0.0, 35.0 - (d - bad) * 4.5)


def score_ctr(ctr_pct: float) -> float:
    c = max(0.0, float(ctr_pct or 0))
    if c <= 0.5:
        return _lerp_clamp(c, 0.0, 0.0, 0.5, 20.0)
    if c <= 1.5:
        return _lerp_clamp(c, 0.5, 20.0, 1.5, 60.0)
    if c <= 3.0:
        return _lerp_clamp(c, 1.5, 60.0, 3.0, 100.0)
    return 100.0


def verdict_of(score: float, peak_drop_sec: int = 0) -> tuple:
    if score >= 75.0:
        return "WIN", "Giữ chân tốt, nên giữ / nhân bản"
    if score >= 50.0:
        return "OK", "Ổn định"
    if score >= 35.0:
        return "WARN", f"Hơi tụt nhịp quanh giây {peak_drop_sec}s, cân nhắc rút ngắn hoặc đổi góc"
    return "DROP", f"Điểm rớt nặng ở giây {peak_drop_sec}s — nên thay src"


def grade_of(score: float, total_scene_entries: float) -> str:
    if total_scene_entries < MIN_SCENE_ENTRIES:
        return "NEW"
    if score >= 82.0:
        return "S"
    if score >= 68.0:
        return "A"
    if score >= 52.0:
        return "B"
    if score >= 38.0:
        return "C"
    return "D"


def _attach_scene_scripts(scenes: list, project_name: str = "") -> list:
    """Attach spoken_text and onscreen_text from project.json onto each scene if missing."""
    tracks = _load_project_tracks(project_name)
    lines = tracks.get("lines") or []
    slot_texts = tracks.get("slot_texts") or {}
    out = []
    for s in (scenes or []):
        ns = dict(s)
        idx = int(ns.get("idx", len(out)))
        a = float(ns.get("a") or 0.0)
        b = float(ns.get("b") or a)
        if not ns.get("spoken_text") and lines:
            ns["spoken_text"] = _spoken_in_window(lines, a, b, pad=0.25)
        if not ns.get("onscreen_text") and idx in slot_texts:
            ns["onscreen_text"] = slot_texts[idx]
        out.append(ns)
    return out


def diagnose_retention(curve: list, scenes: list, duration: float, project_name: str = "", impressions: int = 0) -> dict:
    """yt-retention style 3-problem diagnosis adapted for short-form Meta Ads:
    1. HOOK LEAK (0-3s): opening visual + first line problem
    2. CLIFFS (single steepest 1s drops after 2s): exact second + src + spoken line + on-screen text
    3. SLIDE (steady middle bleed %/s): pacing problem (cut length, do not rewrite)
    Plus single #1 primary_fix recommendation.
    """
    pts = sorted([{"t": float(p["t"]), "pct": float(p["pct"])} for p in (curve or [])], key=lambda x: x["t"])
    dur = max(float(duration or (pts[-1]["t"] if pts else 0)), 1.0)
    if len(pts) < 2:
        return {
            "hook_leak": {"hook_3s_pct": 0.0, "lost_pct": 0.0, "verdict": "wait", "label": "Chờ dữ liệu", "note": "Chưa có đường giữ chân từ Meta."},
            "cliffs": [],
            "slide": {"pct_per_sec": 0.0, "verdict": "wait", "label": "Chờ dữ liệu", "note": "Cần thêm hiển thị để đo độ trượt nhịp."},
            "primary_fix": {"kind": "wait", "title": "Chờ Meta phân phối", "detail": "Video chưa có đủ lượt xem để bắt điểm rớt.", "scene_idx": None, "at_sec": None},
        }

    tracks = _load_project_tracks(project_name)
    lines = tracks.get("lines") or []

    # 1) HOOK LEAK (0 -> 3s)
    r0 = _interp_curve(pts, 0.0) or 100.0
    r3 = _interp_curve(pts, min(3.0, dur))
    hook_lost = round(max(0.0, r0 - r3), 1)
    hook_3s = round(r3, 1)
    if hook_3s >= 32.0:
        h_verd, h_lbl, h_note = "healthy", "Hook 3s khỏe", f"Giữ lại {hook_3s}% qua giây 3 — giữ nguyên mở đầu, tập trung tối ưu thân video / CTA."
    elif hook_3s >= 22.0:
        h_verd, h_lbl, h_note = "leaking", "Hook 3s hơi yếu", f"Mất {hook_lost}% trong 3s đầu (còn {hook_3s}%) — ưu tiên thử đổi hình/câu mở đầu trước."
    else:
        h_verd, h_lbl, h_note = "severe", "Rớt nặng 3s đầu", f"Mất tới {hook_lost}% ngay 3s đầu (còn {hook_3s}%) — PHẢI thay Hook cảnh #1 trước mọi thứ khác."

    # 2) CLIFFS — steepest 1-second drops AFTER the 3s Hook window (t=3s .. dur-1s)
    sec_drops = []
    max_sec = max(3, int(math.floor(dur)) - 1)
    for sec in range(3, max_sec + 1):
        rb = _interp_curve(pts, float(sec))
        ra = _interp_curve(pts, float(sec + 1))
        lost = max(0.0, rb - ra)
        rel = (lost / max(rb, 1.0)) * 100.0
        if lost >= 1.5 or rel >= 10.0:
            sec_drops.append((lost, rel, sec, rb, ra))
    sec_drops.sort(key=lambda x: (-x[0], -x[1]))

    cliffs = []
    picked_secs = []
    for lost, rel, sec, rb, ra in sec_drops:
        if any(abs(sec - prev) <= 1 for prev in picked_secs):
            continue
        picked_secs.append(sec)
        sc = next((s for s in (scenes or []) if float(s.get("a") or 0) <= sec + 0.4 <= float(s.get("b") or 0) + 0.05), None)
        spoken = _spoken_in_window(lines, float(sec) - 0.5, float(sec) + 1.0, pad=0.4) if lines else (sc.get("spoken_text", "") if sc else "")
        onscreen = (sc.get("onscreen_text") or "") if sc else ""
        cliffs.append({
            "at_sec": sec,
            "to_sec": sec + 1,
            "lost_pct": round(lost, 1),
            "rel_drop_pct": round(rel, 1),
            "r_before": round(rb, 1),
            "r_after": round(ra, 1),
            "scene_idx": int(sc["idx"]) if sc is not None else None,
            "scene_num": int(sc["idx"]) + 1 if sc is not None else None,
            "clip_id": str(sc.get("clip_id") or "") if sc else "",
            "clip_name": str(sc.get("clip_name") or "") if sc else "",
            "zone": str(sc.get("zone") or zone_of(sec)) if sc else zone_of(sec),
            "spoken": spoken,
            "onscreen": onscreen,
        })
        if len(cliffs) >= 4:
            break

    # 3) SLIDE — steady relative bleed across middle body (t = 3s .. dur - 1.5s)
    mid_lo = min(3.0, dur * 0.2)
    mid_hi = max(mid_lo + 1.0, dur - 1.5)
    mid_rates = []
    t_cur = int(math.ceil(mid_lo))
    t_end = int(math.floor(mid_hi))
    for sec in range(t_cur, max(t_cur + 1, t_end)):
        rb = _interp_curve(pts, float(sec))
        ra = _interp_curve(pts, float(sec + 1))
        if rb >= 2.0:
            mid_rates.append(max(0.0, ((rb - ra) / rb) * 100.0))
    slide_rate = round(sum(mid_rates) / len(mid_rates), 2) if mid_rates else 0.0
    if slide_rate <= 2.8:
        s_verd, s_lbl, s_note = "flat", "Nhịp thân video êm", f"Trượt trung bình -{slide_rate}%/s — nhịp cắt ổn định, khán giả xem đều."
    elif slide_rate <= 5.0:
        s_verd, s_lbl, s_note = "moderate", "Hơi trượt nhịp thân", f"Trượt -{slide_rate}%/s ở phần giữa — thử cắt gọn các cảnh > 3s."
    else:
        s_verd, s_lbl, s_note = "steep", "Trượt dốc do nhịp chậm", f"Trượt -{slide_rate}%/s đều ở phần giữa — bệnh pacing: CẮT NGẮN cảnh thân, không cần viết lại kịch bản."

    # 4) Single #1 Primary Fix
    if 0 < int(impressions or 0) < 100:
        primary = {
            "kind": "wait",
            "title": f"Mẫu còn nhỏ ({impressions} hiển thị) — theo dõi thêm",
            "detail": "Chờ đạt ≥ 100–300 hiển thị rồi mới kết luận thay src hay cắt cảnh.",
            "scene_idx": cliffs[0]["scene_idx"] if cliffs else None,
            "at_sec": cliffs[0]["at_sec"] if cliffs else None,
        }
    elif h_verd == "severe":
        sc0 = (scenes or [None])[0]
        bits = []
        if sc0 and sc0.get("clip_name"):
            bits.append(f"src: {sc0['clip_name']}")
        if sc0 and sc0.get("spoken_text"):
            bits.append(f"đang nói: “{sc0['spoken_text'][:90]}”")
        elif sc0 and sc0.get("onscreen_text"):
            bits.append(f"chữ: “{sc0['onscreen_text'][:90]}”")
        primary = {
            "kind": "hook",
            "title": f"Sửa Hook 3s đầu trước tiên (chỉ giữ được {hook_3s}%)",
            "detail": "Thay khung hình/câu mở đầu Cảnh #1" + (f" ({' · '.join(bits)})" if bits else "") + " trước khi đụng vào thân video.",
            "scene_idx": 0 if scenes else None,
            "at_sec": 1,
        }
    elif cliffs:
        top = cliffs[0]
        who = f"Cảnh #{top['scene_num']} ({top['clip_name']})" if top.get("scene_num") else f"giây {top['at_sec']}s"
        ctx = []
        if top.get("spoken"):
            ctx.append(f"đang nói: “{top['spoken'][:95]}”")
        if top.get("onscreen"):
            ctx.append(f"chữ: “{top['onscreen'][:75]}”")
        primary = {
            "kind": "cliff",
            "title": f"Vực rớt nặng nhất tại giây {top['at_sec']}s (-{top['lost_pct']}% · -{top['rel_drop_pct']}% người đang xem)",
            "detail": f"Rớt mạnh tại {who}" + (f" — {' · '.join(ctx)}" if ctx else "") + ". Cắt gọn hoặc đổi src ngay tại mốc này!",
            "scene_idx": top.get("scene_idx"),
            "at_sec": top.get("at_sec"),
        }
    elif s_verd == "steep":
        primary = {
            "kind": "slide",
            "title": f"Rút gọn nhịp thân video (đang trượt -{slide_rate}%/s)",
            "detail": "Không có 1 giây rớt đột ngột mà tụt đều — cắt bớt thời lượng mỗi cảnh thân video xuống 1.8–2.5s.",
            "scene_idx": None,
            "at_sec": None,
        }
    else:
        primary = {
            "kind": "offer",
            "title": "Đường giữ chân khỏe — kiểm tra Offer / CTA / Trang đích",
            "detail": f"Hook 3s ({hook_3s}%) và nhịp thân (-{slide_rate}%/s) đều ổn. Nếu chưa ra đơn/CTR thấp, tập trung sửa CTA cuối & trang sản phẩm.",
            "scene_idx": None,
            "at_sec": None,
        }

    return {
        "hook_leak": {"hook_3s_pct": hook_3s, "lost_pct": hook_lost, "verdict": h_verd, "label": h_lbl, "note": h_note},
        "cliffs": cliffs,
        "slide": {"pct_per_sec": slide_rate, "verdict": s_verd, "label": s_lbl, "note": s_note},
        "primary_fix": primary,
    }


def analyze_ad_retention(curve: list, duration: float, manifest: dict,
                         curve_source: str = "meta_video_insights_1s",
                         ad_meta: dict = None) -> dict:
    """Compute per-scene drop metrics + 3-part diagnosis (Hook Leak / Cliffs / Slide) from curve + manifest."""
    meta = ad_meta or {}
    pts = sorted([{"t": round(float(p["t"]), 2), "pct": round(max(0.0, min(100.0, float(p["pct"]))), 2)} for p in (curve or [])], key=lambda x: x["t"])
    dur = float(duration or (manifest.get("duration") if manifest else 0) or (pts[-1]["t"] if pts else 0))
    impressions = int(meta.get("impressions") or 0)
    ctr = float(meta.get("ctr") or 0.0)
    hook_3s_global = round(_interp_curve(pts, min(3.0, dur)), 1) if pts else 0.0
    pname = str((manifest or {}).get("project_name") or "")

    scenes_raw = _attach_scene_scripts(
        enrich_scenes(
            (manifest or {}).get("scenes") or [],
            output_path=str((manifest or {}).get("output_path") or ""),
            ensure_thumbs=True,
        ),
        project_name=pname,
    )
    scenes_out = []
    for s in scenes_raw:
        a = float(s.get("a") or 0)
        b = float(s.get("b") or a)
        length = max(b - a, 0.5)
        zone = s.get("zone") or zone_of(a, s.get("slot_type", ""))
        r_start = round(_interp_curve(pts, a), 2) if pts else 0.0
        r_end = round(_interp_curve(pts, b), 2) if pts else 0.0
        scene_drop_pct = round(max(0.0, ((r_start - r_end) / max(r_start, 0.5)) * 100.0), 2) if pts else 0.0
        drop_per_sec = round(scene_drop_pct / length, 2)

        t_lo = max(0, int(math.floor(a)))
        t_hi = max(t_lo, int(math.ceil(b)) - 1)
        peak_sec, peak_val = t_lo, 0.0
        if pts:
            for sec in range(t_lo, t_hi + 1):
                d_val = _interp_curve(pts, float(sec)) - _interp_curve(pts, float(sec + 1))
                if d_val > peak_val:
                    peak_val = d_val
                    peak_sec = sec

        h3 = round(_interp_curve(pts, min(3.0, b)), 1) if (zone == "hook" and pts) else None
        if pts:
            sc_score = round(score_scene(zone, drop_per_sec, h3), 1)
            verdict, verdict_note = verdict_of(sc_score, peak_sec)
        else:
            sc_score = None
            verdict, verdict_note = "WAIT", "Chờ Meta phân phối dữ liệu (chưa đủ lượt xem)"
        entries = round(impressions * (r_start / 100.0), 1) if (impressions > 0 and pts) else 0.0

        scenes_out.append({
            "idx": int(s.get("idx", len(scenes_out))),
            "a": round(a, 2),
            "b": round(b, 2),
            "duration": round(length, 2),
            "zone": zone,
            "slot_type": s.get("slot_type", ""),
            "clip_id": s.get("clip_id", ""),
            "clip_path": s.get("clip_path", ""),
            "clip_name": s.get("clip_name", ""),
            "clip_in": float(s.get("clip_in") or 0.0),
            "thumb_ok": bool(s.get("thumb_ok")),
            "spoken_text": str(s.get("spoken_text") or ""),
            "onscreen_text": str(s.get("onscreen_text") or ""),
            "r_start": r_start,
            "r_end": r_end,
            "scene_drop_pct": scene_drop_pct,
            "drop_per_sec": drop_per_sec,
            "peak_drop_sec": peak_sec,
            "peak_drop_val": round(peak_val, 2),
            "hook_3s_pct": h3,
            "scene_score": sc_score,
            "scene_entries": entries,
            "verdict": verdict,
            "verdict_note": verdict_note,
        })

    diagnosis = diagnose_retention(pts, scenes_out, dur, project_name=pname, impressions=impressions)
    return {
        "ad_id": str(meta.get("ad_id") or ""),
        "ad_name": str(meta.get("ad_name") or ""),
        "campaign_id": str(meta.get("campaign_id") or ""),
        "render_id": str((manifest or {}).get("render_id") or ""),
        "project_name": pname,
        "output_file": str((manifest or {}).get("output_file") or ""),
        "output_path": str((manifest or {}).get("output_path") or ""),
        "creative_thumb": str(meta.get("creative_thumb") or ""),
        "duration": round(dur, 2),
        "curve_source": curve_source,
        "has_curve": bool(pts),
        "impressions": impressions,
        "ctr": round(ctr, 2),
        "hook_3s_pct": hook_3s_global,
        "curve": pts,
        "scenes": scenes_out,
        "diagnosis": diagnosis,
        "analyzed_at": _iso_now(),
    }


def enrich_cached_analysis(cached: dict, manifest: dict = None) -> dict:
    """Refresh canonical clip_ids, thumbnails, script/text overlays, and 3-part diagnosis even on cache hits."""
    if not isinstance(cached, dict):
        return cached
    out = dict(cached)
    out_p = str((manifest or {}).get("output_path") or out.get("output_path") or "")
    out_f = str((manifest or {}).get("output_file") or out.get("output_file") or "")
    pname = str((manifest or {}).get("project_name") or out.get("project_name") or "")
    if out_p:
        out["output_path"] = out_p
    if out_f:
        out["output_file"] = out_f
    if pname:
        out["project_name"] = pname
    out["has_curve"] = bool(out.get("curve"))
    if out.get("scenes"):
        out["scenes"] = _attach_scene_scripts(
            enrich_scenes(out["scenes"], output_path=out_p, ensure_thumbs=True),
            project_name=pname,
        )
    out["diagnosis"] = diagnose_retention(
        out.get("curve") or [],
        out.get("scenes") or [],
        float(out.get("duration") or 0),
        project_name=pname,
        impressions=int(out.get("impressions") or 0),
    )
    return out


# ---------- 5. Aggregated Src Rankings (Bayesian Shrinkage) ----------
def load_retention_cache() -> dict:
    data = read(RETENTION_CACHE_FILE, {})
    return data if isinstance(data, dict) else {}


def save_ad_analysis(ad_id: str, analysis: dict):
    with _LOCK:
        cache = load_retention_cache()
        cache[str(ad_id)] = analysis
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic(RETENTION_CACHE_FILE, cache)


def load_imported_retention() -> dict:
    data = read(IMPORTED_RETENTION_FILE, {})
    return data if isinstance(data, dict) else {}


def get_imported_retention(ad_id: str) -> dict:
    return load_imported_retention().get(str(ad_id or "").strip()) or {}


def _normalize_imported_points(raw_points, duration: float = 0.0) -> list:
    if isinstance(raw_points, str):
        s = raw_points.strip()
        if s.startswith("[") or s.startswith("{"):
            parsed = json.loads(s)
            if isinstance(parsed, dict):
                raw_points = parsed.get("points") or parsed.get("curve") or []
            else:
                raw_points = parsed
        else:
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", s)]
            raw_points = nums
    if not isinstance(raw_points, list) or len(raw_points) < 2:
        raise ValueError("Cần ít nhất 2 điểm dữ liệu retention (mảng số % hoặc [{t, pct}]).")

    pts = []
    if isinstance(raw_points[0], dict):
        for i, item in enumerate(raw_points):
            t = float(item.get("t", item.get("sec", item.get("x", i))))
            p = float(item.get("pct", item.get("y", item.get("value", 0))))
            if p <= 1.0 and max(float(z.get("pct", z.get("y", z.get("value", 0)))) for z in raw_points if isinstance(z, dict)) <= 1.0:
                p *= 100.0
            pts.append({"t": round(max(0.0, t), 2), "pct": round(max(0.0, min(100.0, p)), 2)})
    else:
        vals = [float(v) for v in raw_points]
        scale = 100.0 if max(vals) <= 1.0 else 1.0
        n = len(vals)
        dur = float(duration) if duration and duration > 0 else float(n - 1)
        for i, v in enumerate(vals):
            t = (i / float(n - 1)) * dur if n > 1 else 0.0
            pts.append({"t": round(t, 2), "pct": round(max(0.0, min(100.0, v * scale)), 2)})
    pts.sort(key=lambda x: x["t"])
    return pts


def import_ad_retention(ad_id: str = "", video_id: str = "", points=None, duration: float = 0.0,
                        source: str = "meta_business_suite_1s", lib_by_id: dict = None) -> dict:
    """Persist a 1s retention curve imported from Meta Business Suite & recompute scene/src rankings."""
    aid = str(ad_id or "").strip()
    vid = str(video_id or "").strip()
    links = load_links()
    if not aid and vid:
        for k, lk in links.items():
            if isinstance(lk, dict) and str(lk.get("video_id") or "") == vid:
                aid = str(lk.get("ad_id") or k)
                break
    if not aid:
        raise ValueError("Thiếu ad_id (hoặc video_id chưa được gắn trong ad_video_links.json).")

    link = links.get(aid) or {}
    manifest = get_manifest(link.get("render_id", "")) if link.get("render_id") else {}
    dur = float(duration or manifest.get("duration") or 0)
    pts = _normalize_imported_points(points, dur)
    if dur <= 0 and pts:
        dur = float(pts[-1]["t"])

    rec = {
        "ad_id": aid,
        "video_id": vid or str(link.get("video_id") or ""),
        "source": str(source or "meta_business_suite_1s"),
        "duration": round(dur, 2),
        "points": pts,
        "imported_at": _iso_now(),
    }
    with _LOCK:
        imp_all = load_imported_retention()
        imp_all[aid] = rec
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic(IMPORTED_RETENTION_FILE, imp_all)

    prev = load_retention_cache().get(aid) or {}
    analysis = analyze_ad_retention(
        pts, dur, manifest, curve_source=rec["source"],
        ad_meta={
            "ad_id": aid,
            "ad_name": prev.get("ad_name") or link.get("ad_name") or aid,
            "campaign_id": prev.get("campaign_id") or link.get("campaign_id") or "",
            "impressions": int(prev.get("impressions") or 0),
            "ctr": float(prev.get("ctr") or 0.0),
        },
    )
    save_ad_analysis(aid, analysis)
    rankings = recompute_rankings(lib_by_id=lib_by_id)
    return {"ok": True, "imported_points": len(pts), "ranked_clips": len(rankings.get("items") or {}), **analysis}


def load_rankings() -> dict:
    data = read(RANKINGS_FILE, {"updated_at": "", "items": {}})
    if not isinstance(data, dict):
        data = {"updated_at": "", "items": {}}
    if not isinstance(data.get("items"), dict):
        data["items"] = {}
    return data


def recompute_rankings(ad_analyses: dict = None, lib_by_id: dict = None) -> dict:
    """Aggregate per-ad scene analyses into data/src_rankings.json using Bayesian shrinkage."""
    with _LOCK:
        analyses = ad_analyses if ad_analyses is not None else load_retention_cache()
        prev_items = load_rankings().get("items", {})
        buckets = {}  # clip_id -> list of observations

        for ad_id, an in (analyses or {}).items():
            if not isinstance(an, dict):
                continue
            imp = int(an.get("impressions") or 0)
            ctr_s = score_ctr(an.get("ctr") or 0.0)
            for sc in (an.get("scenes") or []):
                cid = canonical_clip_id(str(sc.get("clip_id") or "").strip(), str(sc.get("clip_path") or ""))
                if not cid or sc.get("scene_score") is None:
                    continue
                entries = float(sc.get("scene_entries") or 0.0)
                if imp < MIN_AD_IMPRESSIONS and entries < MIN_SCENE_ENTRIES:
                    continue
                buckets.setdefault(cid, []).append({
                    "ad_id": str(an.get("ad_id") or ad_id),
                    "ad_name": str(an.get("ad_name") or ""),
                    "project_name": str(an.get("project_name") or ""),
                    "a": sc.get("a", 0),
                    "b": sc.get("b", 0),
                    "zone": sc.get("zone", "mid"),
                    "r_start": sc.get("r_start", 0),
                    "r_end": sc.get("r_end", 0),
                    "drop_pct": sc.get("scene_drop_pct", 0),
                    "drop_per_sec": sc.get("drop_per_sec", 0),
                    "peak_drop_sec": sc.get("peak_drop_sec", 0),
                    "hook_3s_pct": sc.get("hook_3s_pct"),
                    "scene_score": float(sc.get("scene_score") or PRIOR_SCORE),
                    "composite_score": 0.75 * float(sc.get("scene_score") or PRIOR_SCORE) + 0.25 * ctr_s,
                    "ctr": float(an.get("ctr") or 0.0),
                    "impressions": imp,
                    "scene_entries": entries,
                    "curve_source": an.get("curve_source", "interpolated_7pt"),
                    "verdict": sc.get("verdict", "OK"),
                    "clip_path": sc.get("clip_path", ""),
                })

        # Keep manually flagged (blacklist/note) items even if they have 0 ad history yet
        all_ids = set(buckets.keys()) | {cid for cid, it in prev_items.items() if it.get("blacklist") or it.get("note")}
        items_out = {}

        for cid in sorted(all_ids):
            obs = buckets.get(cid, [])
            prev = prev_items.get(cid) or {}
            total_w = 0.0
            weighted_sum = 0.0
            total_imp = 0
            total_entries = 0.0
            drop_w_sum = 0.0
            dps_w_sum = 0.0
            ctr_w_sum = 0.0
            hook_vals = []
            zone_acc = {}

            for o in obs:
                w = min(max(o["scene_entries"], 1.0), MAX_ENTRY_WEIGHT)
                total_w += w
                weighted_sum += o["composite_score"] * w
                total_imp += o["impressions"]
                total_entries += o["scene_entries"]
                drop_w_sum += o["drop_pct"] * w
                dps_w_sum += o["drop_per_sec"] * w
                ctr_w_sum += o["ctr"] * w
                if o["hook_3s_pct"] is not None:
                    hook_vals.append((o["hook_3s_pct"], w))
                z = o["zone"]
                za = zone_acc.setdefault(z, {"w": 0.0, "sum": 0.0, "dps": 0.0, "n": 0})
                za["w"] += w
                za["sum"] += o["composite_score"] * w
                za["dps"] += o["drop_per_sec"] * w
                za["n"] += 1

            if total_w > 0:
                final_score = round((weighted_sum + PRIOR_SCORE * PRIOR_WEIGHT) / (total_w + PRIOR_WEIGHT), 1)
                avg_drop = round(drop_w_sum / total_w, 1)
                avg_dps = round(dps_w_sum / total_w, 2)
                ctr_avg = round(ctr_w_sum / total_w, 2)
            else:
                final_score = PRIOR_SCORE
                avg_drop = 0.0
                avg_dps = 0.0
                ctr_avg = 0.0

            hook_avg = round(sum(v * w for v, w in hook_vals) / sum(w for _, w in hook_vals), 1) if hook_vals else None
            zone_scores = {}
            best_zone, best_zs = None, -1.0
            for z in ("hook", "early", "mid", "late"):
                if z in zone_acc and zone_acc[z]["w"] > 0:
                    za = zone_acc[z]
                    zs = round((za["sum"] + PRIOR_SCORE * (PRIOR_WEIGHT * 0.5)) / (za["w"] + PRIOR_WEIGHT * 0.5), 1)
                    zone_scores[z] = {"score": zs, "n": za["n"], "drop_per_sec": round(za["dps"] / za["w"], 2)}
                    if zs > best_zs:
                        best_zs, best_zone = zs, z
                else:
                    zone_scores[z] = None

            rel = ""
            if lib_by_id and cid in lib_by_id:
                rel = lib_by_id[cid].get("rel", "")
            elif prev.get("rel"):
                rel = prev["rel"]
            elif obs:
                rel = obs[-1].get("clip_path", "")

            items_out[cid] = {
                "clip_id": cid,
                "rel": rel,
                "score": final_score,
                "grade": grade_of(final_score, total_entries),
                "used_count": len({o["ad_id"] for o in obs}),
                "total_impressions": total_imp,
                "total_scene_entries": round(total_entries, 1),
                "avg_drop_pct": avg_drop,
                "avg_drop_per_sec": avg_dps,
                "hook_3s_avg": hook_avg,
                "ctr_avg": ctr_avg,
                "best_zone": best_zone,
                "zone_scores": zone_scores,
                "blacklist": bool(prev.get("blacklist", False)),
                "note": str(prev.get("note") or ""),
                "history": [
                    {k: o[k] for k in ("ad_id", "ad_name", "project_name", "a", "b", "zone", "r_start", "r_end",
                                       "drop_pct", "drop_per_sec", "peak_drop_sec", "curve_source", "impressions", "verdict")}
                    for o in obs[-20:]
                ],
            }

        payload = {"updated_at": _iso_now(), "items": items_out}
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic(RANKINGS_FILE, payload)
        return payload


def set_clip_flag(clip_id: str, blacklist=None, note=None) -> dict:
    cid = str(clip_id or "").strip()
    if not cid:
        raise ValueError("Thiếu clip_id.")
    with _LOCK:
        data = load_rankings()
        items = data.setdefault("items", {})
        cur = items.get(cid) or {
            "clip_id": cid, "rel": "", "score": PRIOR_SCORE, "grade": "NEW",
            "used_count": 0, "total_impressions": 0, "total_scene_entries": 0,
            "avg_drop_pct": 0.0, "avg_drop_per_sec": 0.0, "hook_3s_avg": None,
            "ctr_avg": 0.0, "best_zone": None,
            "zone_scores": {"hook": None, "early": None, "mid": None, "late": None},
            "blacklist": False, "note": "", "history": [],
        }
        if blacklist is not None:
            cur["blacklist"] = bool(blacklist)
        if note is not None:
            cur["note"] = str(note).strip()[:500]
        items[cid] = cur
        data["updated_at"] = _iso_now()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic(RANKINGS_FILE, data)
        return cur


def get_perf_map() -> dict:
    """Compact clip_id -> perf dict for fast injection into /api/library and agent_api."""
    items = load_rankings().get("items", {})
    out = {}
    for cid, it in items.items():
        out[cid] = {
            "score": it.get("score", PRIOR_SCORE),
            "grade": it.get("grade", "NEW"),
            "used_count": it.get("used_count", 0),
            "total_impressions": it.get("total_impressions", 0),
            "total_scene_entries": it.get("total_scene_entries", 0),
            "avg_drop_pct": it.get("avg_drop_pct", 0.0),
            "avg_drop_per_sec": it.get("avg_drop_per_sec", 0.0),
            "hook_3s_avg": it.get("hook_3s_avg"),
            "ctr_avg": it.get("ctr_avg", 0.0),
            "best_zone": it.get("best_zone"),
            "zone_scores": it.get("zone_scores") or {},
            "blacklist": bool(it.get("blacklist", False)),
            "note": it.get("note", ""),
        }
    return out


# ---------- 6. AI Clip Selector (Explore-Exploit UCB + Fatigue) ----------
def rank_candidates(candidates: list, zone: str = "mid", recent_clip_ids=None, rankings_map: dict = None) -> list:
    """Rank candidate library items [{id, ...}] for AI selection (SPEC §5.2).

    - Excludes blacklisted items
    - Heavily penalizes proven grade-D clips (total_scene_entries >= 1500)
    - Uses 0.7*zone_score + 0.3*global_score when zone data exists
    - Adds UCB exploration bonus: 18.0 / sqrt(used_count + 1)
    - Subtracts fatigue penalty (-12) for clips used in recent videos
    """
    rmap = rankings_map if rankings_map is not None else get_perf_map()
    recent = set(str(x) for x in (recent_clip_ids or []))
    scored = []
    for item in (candidates or []):
        cid = str(item.get("id") or item.get("clip_id") or "")
        perf = item.get("perf") or rmap.get(cid) or {}
        if perf.get("blacklist"):
            continue
        g_score = float(perf.get("score") if perf.get("score") is not None else PRIOR_SCORE)
        z_entry = (perf.get("zone_scores") or {}).get(zone)
        base = (0.7 * float(z_entry["score"]) + 0.3 * g_score) if (isinstance(z_entry, dict) and z_entry.get("score") is not None) else g_score
        used = int(perf.get("used_count") or 0)
        explore = 18.0 / math.sqrt(used + 1.0)
        fatigue = 12.0 if cid in recent else 0.0
        eff = base + explore - fatigue
        if perf.get("grade") == "D" and float(perf.get("total_scene_entries") or 0) >= 1500:
            eff *= 0.15
        scored.append({**item, "effective_score": round(eff, 2), "perf": perf})
    scored.sort(key=lambda x: -x["effective_score"])
    return scored


def pick_weighted(candidates: list, zone: str = "mid", recent_clip_ids=None,
                  temperature: float = 10.0, rankings_map: dict = None, rng=None):
    """Low-temperature Softmax weighted choice from rank_candidates()."""
    ranked = rank_candidates(candidates, zone=zone, recent_clip_ids=recent_clip_ids, rankings_map=rankings_map)
    if not ranked:
        return None
    temp = max(1.0, float(temperature))
    top_s = ranked[0]["effective_score"]
    weights = [math.exp((c["effective_score"] - top_s) / temp) for c in ranked]
    total = sum(weights)
    r = (rng or random).uniform(0.0, total)
    acc = 0.0
    for c, w in zip(ranked, weights):
        acc += w
        if r <= acc:
            return c
    return ranked[0]
