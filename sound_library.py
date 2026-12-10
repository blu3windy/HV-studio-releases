"""SFX catalog and editable audio clips for the FFmpeg mixer."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import uuid

import numpy as np

import graphics_kit
import sfx_studio
import smooth
from studio_paths import HERE, ROOT, SOUND

UPLOADS = HERE / "data" / "sounds"
EXTENSIONS = {".wav", ".mp3", ".ogg", ".m4a", ".flac", ".aac"}


LEGACY_ROOT = "E:\\CreativeVideoFactory"   # where this workspace was first built; keeps old sound IDs valid on every machine


def legacy_key(path):
    """Machine-independent identity of a sound file (identical to what the original Windows PC produced)."""
    try:
        rel = path.resolve().relative_to(ROOT.resolve())
    except ValueError:
        return str(path.resolve())
    return LEGACY_ROOT + "\\" + str(rel).replace("/", "\\")


def catalog():
    metadata_path = HERE / "data" / "sound_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
    result = []
    # 1) Studio Pro bundled 48kHz stereo SFX pack (always first, shipped with app on Windows & macOS)
    pro_dir = sfx_studio.ensure_pack()
    if pro_dir.is_dir():
        for path in sorted(pro_dir.glob("*.wav")):
            stem = path.stem
            title, group, rec = sfx_studio.PRO_SFX_META.get(stem, (stem, "other", False))
            key = hashlib.sha256(("STUDIO_PRO_SFX\\" + path.name).encode()).hexdigest()[:24]
            result.append({
                "id": key, "name": stem, "category": "Studio_Pro", "kind": "sfx",
                "path": str(path), "url": "/sound/" + key,
                "title": title, "group": group, "pack": "studio-pro", "recommended": rec,
            })
    # 2) Workspace SOUND_COLLECTION + user uploads
    for folder in (SOUND / "SFX", UPLOADS):
        if not folder.exists():
            continue
        for path in sorted(folder.rglob("*")):
            if path.name.startswith("._") or path.name == ".DS_Store":
                continue   # macOS AppleDouble files created on exFAT drives
            if path.suffix.lower() in EXTENSIONS and path.is_file():
                identity = legacy_key(path)
                key = hashlib.sha256(identity.encode()).hexdigest()[:24]
                result.append({"id": key, "name": path.stem, "category": path.parent.name,
                               "kind": "original-source" if path.name.startswith("original_audio_") else "sfx",
                               "path": str(path), "url": "/sound/" + key,
                               **{field: info for field, info in (metadata.get(identity) or metadata.get(str(path.resolve())) or {}).items()
                                  if field in {"title", "group", "pack", "sourceUrl", "sourceKind", "sourceStart", "sourceEnd", "creditUrl", "duration", "recommended"}}})
    return result


def by_stem(stem):
    """Find a sound item by stem (prefers Studio Pro pack)."""
    want = str(stem or "").strip().lower()
    for item in catalog():
        if item["name"].lower() == want:
            return item
    return None


def auto_sfx_clips(project):
    """Build cleanly-timed Studio Pro SFX clips synced to Camera Zooms, Graphic Cards, and Transitions.

    Preserves all user-placed SFX and original audio clips; replaces previous `autoSync` clips cleanly.
    """
    existing = [c for c in (project.get("soundClips") or []) if not c.get("autoSync")]
    items = {it["name"]: it for it in catalog() if it.get("pack") == "studio-pro"}
    durs = {}

    def _dur(stem):
        if stem not in durs:
            it = items.get(stem)
            if not it:
                durs[stem] = 0.0
            else:
                try:
                    durs[stem] = float(inspect(it["path"])["duration"])
                except Exception:
                    durs[stem] = 0.35
        return durs[stem]

    added = []
    used_times = []

    def _add(stem, start_s, vol=0.34, label=""):
        it = items.get(stem)
        if not it:
            return
        st = max(0.0, round(float(start_s), 3))
        # Avoid piling identical sounds within 90ms of each other
        if any(abs(st - prev_t) < 0.09 and prev_s == stem for prev_t, prev_s in used_times):
            return
        used_times.append((st, stem))
        d = _dur(stem) or 0.32
        added.append({
            "id": "autosfx_" + uuid.uuid4().hex[:10],
            "soundId": it["id"],
            "name": label or it.get("title") or stem,
            "kind": "sfx",
            "start": st,
            "duration": round(d, 3),
            "offset": 0.0,
            "speed": 1.0,
            "volume": round(vol, 3),
            "fadeIn": 0.004,
            "fadeOut": 0.018,
            "muted": False,
            "autoSync": True,
        })

    slots = project.get("slots") or []
    for i, slot in enumerate(slots):
        sa, sb = float(slot.get("a") or 0), float(slot.get("b") or 0)
        sdur = max(0.2, sb - sa)
        # 1) Camera Zoom punches
        cam = slot.get("camera")
        if isinstance(cam, dict) and (cam.get("preset") or cam.get("moves")):
            moves = smooth.resolve_camera_moves(cam, sdur)
            for m0, m1 in zip(moves, moves[1:]):
                ds = m1["scale"] - m0["scale"]
                dt = m1["t"] - m0["t"]
                if dt > 0.02 and abs(ds) >= 0.08:
                    if ds > 0:
                        _add("pro_whoosh_zoom_in", sa + m0["t"] - 0.05, vol=0.30, label="Zoom Vào")
                    else:
                        _add("pro_whoosh_zoom_out", sa + m0["t"] - 0.04, vol=0.26, label="Zoom Ra")
        # 2) Motion Graphic Cards
        for card in slot.get("graphics") or []:
            if card.get("sfx") in (False, "none", "off"):
                continue
            ct0 = max(0.0, float(card.get("t0") or 0))
            stem = graphics_kit.suggested_sfx_name(card)
            _add(stem, sa + ct0, vol=0.36, label=graphics_kit.CARD_KINDS.get(card.get("kind"), "Graphic"))
            if str(card.get("kind") or "") == "checklist":
                stagger = max(0.08, float(card.get("stagger") or 0.24))
                delay = float(card.get("toggleDelay") or 0.22)
                for ti in range(min(4, len(card.get("items") or []))):
                    _add("pro_toggle_on", sa + ct0 + delay + ti * stagger, vol=0.28, label=f"Toggle {ti + 1}")
            elif str(card.get("kind") or "") == "imessage":
                _add("pro_imessage_pop", sa + ct0 + float(card.get("replyDelay") or 0.42), vol=0.34, label="Tin nhắn trả lời")
            elif str(card.get("kind") or "") == "search_bar":
                for ki in range(1, 5):
                    _add("pro_key_type_soft", sa + ct0 + 0.12 + ki * 0.18, vol=0.22, label=f"Gõ phím {ki}")
        # 3) Transitions
        tr = (slot.get("transition") or {}).get("kind")
        if tr and i < len(slots) - 1:
            if tr in ("flashblur", "lightleak"):
                _add("pro_flash_swell", sb - 0.14, vol=0.30, label="Chuyển cảnh Flash")
            elif tr in ("whipleft", "whipright", "whipup", "whipdown", "zoomwhip", "zoomin_blur", "zoomout_blur"):
                _add("pro_whoosh_silk_fast", sb - 0.14, vol=0.32, label="Chuyển cảnh Whip")
            elif tr in ("carousel3d", "smoothdissolve"):
                _add("pro_whoosh_swish_soft", sb - 0.10, vol=0.24, label="Chuyển cảnh mượt")

    return existing + added


def inspect(path):
    probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                    "format=duration", "-of", "json", str(path)])
    duration = float(json.loads(probe)["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid audio duration")
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-t", "120",
                                   "-ac", "1", "-ar", "1000", "-f", "f32le", "-"])
    samples = np.frombuffer(raw, dtype="<f4")
    peaks = [float(np.max(np.abs(chunk))) if len(chunk) else 0
             for chunk in np.array_split(samples, 96)]
    maximum = max(peaks, default=0) or 1
    return {"duration": duration, "peaks": [round(x / maximum, 3) for x in peaks]}


def import_sound(raw, filename):
    if len(raw) > 30 * 1024 * 1024:
        raise ValueError("Tối đa 30 MB mỗi file âm thanh")
    suffix = Path(filename).suffix.lower()
    if suffix not in EXTENSIONS:
        raise ValueError("Chọn WAV, MP3, OGG, M4A, FLAC hoặc AAC")
    UPLOADS.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(raw).hexdigest()[:20]
    path = UPLOADS / (key + suffix)
    if not path.exists():
        path.write_bytes(raw)
        try:
            inspect(path)
        except Exception:
            path.unlink(missing_ok=True)
            raise
    return next(item for item in catalog() if item["path"] == str(path))


def audio_filter(clip, duration):
    speed = max(.25, min(4, float(clip.get("speed", 1))))
    parts = []
    remaining = speed
    while remaining > 2:
        parts.append("atempo=2")
        remaining /= 2
    while remaining < .5:
        parts.append("atempo=0.5")
        remaining *= 2
    parts += [f"atempo={remaining:.6f}", "aresample=48000",
              f"volume={max(0, min(2, float(clip.get('volume', .5)))):.6f}"]
    fade_in = min(duration, max(0, float(clip.get("fadeIn", .005))))
    fade_out = min(duration - fade_in, max(0, float(clip.get("fadeOut", .02))))
    if fade_in:
        parts.append(f"afade=t=in:d={fade_in:.6f}")
    if fade_out:
        parts.append(f"afade=t=out:st={duration-fade_out:.6f}:d={fade_out:.6f}")
    return ",".join(parts)


def clips_in_range(clips, start, end):
    result = []
    for clip in clips:
        a = max(start, clip["start"])
        b = min(end, clip["start"] + clip["duration"])
        if b <= a:
            continue
        item = dict(clip)
        offset = a - clip["start"]
        item["offset"] = clip.get("offset", 0) + offset * clip.get("speed", 1)
        item["start"] = a - start
        item["duration"] = b - a
        # Preserve fade positions when rendering only part of a clip.
        item["fadeIn"] = max(0, clip.get("fadeIn", .005) - offset)
        item["fadeOut"] = max(0, clip.get("fadeOut", .02) - (clip["start"] + clip["duration"] - b))
        result.append(item)
    return result


def preview(clip):
    item = next((x for x in catalog() if x["id"] == clip.get("soundId")), None)
    if not item:
        raise ValueError("Không tìm thấy âm thanh")
    duration = min(120, max(.02, float(clip.get("duration", 1))))
    offset = max(0, float(clip.get("offset", 0)))
    speed = max(.25, min(4, float(clip.get("speed", 1))))
    cache = HERE / "data" / "sound_previews"
    cache.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256((json.dumps(clip, sort_keys=True) + str(os.path.getmtime(item["path"]))).encode()).hexdigest()
    output = cache / (key + ".wav")
    if not output.exists():
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", dir=cache, delete=False) as temp:
            pending = temp.name
        try:
            effect = audio_filter({**clip, "volume": 0 if clip.get("muted") else clip.get("volume", .5)}, duration)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(offset), "-t", str(duration * speed),
                            "-i", item["path"], "-af", effect, "-t", str(duration),
                            "-ar", "48000", "-ac", "2", pending], check=True, timeout=45)
            os.replace(pending, output)
        finally:
            Path(pending).unlink(missing_ok=True)
    return "/sound-preview/" + output.name
