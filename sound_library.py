"""SFX catalog and editable audio clips for the FFmpeg mixer."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess

import numpy as np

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
