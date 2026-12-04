"""Register a local MP4 as a single editable scene in Clone Studio."""
import argparse
import hashlib
import json
import math
import os
import shutil
import tempfile
from pathlib import Path

import cv2

from studio_paths import HERE, REFERENCE, ref_video


def add_reference(source, *, data_root=None, reference_root=None):
    if not source.is_file() or source.suffix.lower() != ".mp4":
        raise ValueError("Select an existing .mp4 file.")
    with source.open("rb") as stream:
        video_id = hashlib.file_digest(stream, "sha256").hexdigest()[:16]

    data = Path(data_root) if data_root is not None else HERE / "data"
    data.mkdir(parents=True, exist_ok=True)
    index = data / "competitors.json"
    entries = json.loads(index.read_text(encoding="utf-8")) if index.exists() else {}
    reference_base = Path(reference_root) if reference_root is not None else REFERENCE
    if video_id in entries and ref_video(reference_base, video_id).is_file():
        return video_id

    video = cv2.VideoCapture(str(source))
    try:
        fps = video.get(cv2.CAP_PROP_FPS)
        duration = video.get(cv2.CAP_PROP_FRAME_COUNT) / fps if fps > 0 else 0
        ok, frame = video.read()
    finally:
        video.release()
    if not ok or not math.isfinite(duration) or duration < 0.2:
        raise ValueError("Could not read the MP4. Use a video at least 0.2 seconds long.")

    video_dir = reference_base / "videos"
    video_dir.mkdir(parents=True, exist_ok=True)
    destination = ref_video(reference_base, video_id)
    if source.resolve() != destination.resolve():
        shutil.copyfile(source, destination)
    thumbnails = data / "ctumbs"
    thumbnails.mkdir(parents=True, exist_ok=True)
    thumbnail = cv2.resize(frame, (120, 213))
    if not cv2.imwrite(str(thumbnails / f"{video_id}_0.jpg"), thumbnail):
        raise OSError("Could not save the reference thumbnail.")

    duration = round(duration, 3)
    entries[video_id] = {
        "id": video_id,
        "rank": len(entries) + 1,
        "dur": duration,
        "slots": [{"i": 0, "a": 0, "b": duration, "text": "", "type": ""}],
        "lines": [],
        "lang": None,
    }
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=data, delete=False) as stream:
        pending = Path(stream.name)
        json.dump(entries, stream, ensure_ascii=False, indent=2)
    try:
        os.replace(pending, index)
    finally:
        pending.unlink(missing_ok=True)
    return video_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    args = parser.parse_args()
    try:
        print("Reference ID:", add_reference(args.video))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
