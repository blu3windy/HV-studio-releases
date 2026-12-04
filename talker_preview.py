"""Cache a browser preview with color and transparency in one video frame."""
import hashlib
import os
from pathlib import Path
import subprocess
import threading


_lock = threading.Lock()


def packed_video(source, decoder, encoder, cache):
    """Use H.264 for preview and keep the original transparent source for rendering."""
    original = Path(source).resolve()
    stat = original.stat()
    key = hashlib.sha256(os.fsencode(original) + f":{stat.st_mtime_ns}:{stat.st_size}".encode()).hexdigest()
    cache = Path(cache)
    output = cache / f"{key}.mp4"
    with _lock:
        if output.is_file():
            return output
        cache.mkdir(parents=True, exist_ok=True)
        pending = output.with_suffix(".part.mp4")
        # The right half is the grayscale matte. Both halves share the same timestamp and audio.
        graph = ("[0:v]format=yuva420p,scale='min(540,iw)':'min(540,ih)':force_original_aspect_ratio=decrease:"
                 "force_divisible_by=2,format=yuva420p,setsar=1,split[color][alpha];[color]format=yuv420p[rgb];"
                 "[alpha]alphaextract,format=yuv420p[mask];[rgb][mask]hstack[packed]")
        try:
            result = subprocess.run(
                ["ffmpeg", "-v", "error", "-y", *decoder, "-i", str(original),
                 "-filter_complex_threads", "1", "-filter_complex", graph, "-map", "[packed]", "-map", "0:a:0?",
                 *encoder, "-c:a", "aac", "-movflags", "+faststart", str(pending)],
                capture_output=True, text=True, timeout=180,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            if result.returncode:
                raise RuntimeError(result.stderr.strip()[-800:] or "Không tạo được preview trong suốt.")
            pending.replace(output)
        finally:
            pending.unlink(missing_ok=True)
    return output
