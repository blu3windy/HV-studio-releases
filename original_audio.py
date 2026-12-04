"""Extract a reusable audio file and migrate the former exclusive-audio setting."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import uuid

import sound_library
import studio_paths

LOCK = threading.RLock()


def extract(comp, reference_root):
    if not re.fullmatch(r"[\w-]+", str(comp)):
        raise ValueError("Video gốc không hợp lệ")
    source = studio_paths.ref_video(reference_root, comp)
    if not source.is_file():
        raise ValueError("Không tìm thấy video gốc")
    signature = f"{source.resolve()}|{source.stat().st_size}|{source.stat().st_mtime_ns}"
    digest = hashlib.sha256(signature.encode()).hexdigest()[:24]
    output = sound_library.UPLOADS / ("original_audio_" + digest + ".m4a")
    with LOCK:
        output.parent.mkdir(parents=True, exist_ok=True)
        if not output.exists():
            with tempfile.NamedTemporaryFile(suffix=".m4a", dir=output.parent, delete=False) as stream:
                pending = Path(stream.name)
            try:
                codec = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0",
                    "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(source)]).decode().strip()
                if not codec:
                    raise ValueError("Video gốc không có âm thanh")
                encoding = ["-c:a", "copy"] if codec in {"aac", "alac"} else ["-c:a", "aac", "-b:a", "192k"]
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0",
                                "-vn"] + encoding + ["-movflags", "+faststart", str(pending)], check=True)
                os.replace(pending, output)
            finally:
                pending.unlink(missing_ok=True)
    item = next(item for item in sound_library.catalog() if Path(item["path"]) == output)
    info = sound_library.inspect(output)
    return {**item, **info, "filename": output.name}


def make_clip(project, reference_root):
    asset = extract(project["comp"], reference_root)
    start = float(project.get("_originalAudioOffset", 0))
    total = max(float(slot["b"]) for slot in project["slots"])
    duration = min(asset["duration"] - start, total)
    if duration <= 0:
        raise ValueError("Đoạn cảnh nằm ngoài thời lượng audio gốc")
    clip_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "studio-original:" + project["name"] + ":" + project["comp"]))
    return {"id": clip_id, "soundId": asset["id"], "name": "Audio video gốc · voice / nhạc / SFX",
            "kind": "original", "originComp": project["comp"], "start": 0, "duration": duration,
            "sourceDuration": asset["duration"], "offset": start, "speed": 1, "volume": 1,
            "fadeIn": 0, "fadeOut": 0, "muted": False, "peaks": asset["peaks"]}


def migrate(project, reference_root):
    if project.get("originalAudio"):
        clips = project.setdefault("soundClips", [])
        clip = next((c for c in clips if c.get("id") == project.get("originalAudioClipId")), None)
        if clip is None:
            clip = make_clip(project, reference_root)
            clips.append(clip)
        for other in clips:
            other["muted"] = other is not clip
        for slot in project.get("slots", []):
            if (slot.get("clip") or {}).get("audio"):
                slot["clip"]["audio"] = False
            for layer in slot.get("layers", []):
                if layer.get("audio"):
                    layer["audio"] = False
        project.update(originalAudio=False, originalAudioClipId=clip["id"], voiceEnabled=False, musicMuted=True)
    project["audioLayersVersion"] = 1
    return project


def passthrough(project, total):
    active = [clip for clip in project.get("soundClips", []) if not clip.get("muted")]
    if len(active) != 1:
        return None
    clip = active[0]
    if (clip.get("kind") != "original" or clip.get("start") != 0 or clip.get("offset", 0) != 0
        or clip.get("speed", 1) != 1 or clip.get("volume", 1) != 1
        or clip.get("fadeIn", 0) or clip.get("fadeOut", 0) or clip.get("_head", 0)
        or abs(clip.get("duration", 0) - total) > .1):
        return None
    return next((item["path"] for item in sound_library.catalog() if item["id"] == clip["soundId"]), None)