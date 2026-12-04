"""Nhịp khung hình và zoom mượt (dùng trong server.render_segment).

Hai nguyên nhân làm video "giật":
1. Ép clip 24 hình/giây lên 30 → cứ 5 khung lặp 1.  => chọn nhịp video theo nguồn, ghép khung 1:1.
2. Zoom bằng `scale eval=frame` của ffmpeg → mỗi khung làm tròn về pixel nguyên nên bước zoom nhảy cục.
   => zoom bằng phép biến đổi số thực (sub-pixel) của OpenCV, biên độ nhẹ.
"""
import os
import subprocess

import cv2
import numpy as np

FPS_CHOICES = (30, 25, 24)   # đứng trước = được ưu tiên khi hoà điểm
_IMAGES = (".jpg", ".jpeg", ".png", ".webp")
_FPS = {}


def source_fps(path):
    key = (path, os.path.getmtime(path))
    if key not in _FPS:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=avg_frame_rate,r_frame_rate", "-of", "default=nw=1", path],
                           capture_output=True, text=True)
        rates = {}
        for line in r.stdout.splitlines():
            name, _, value = line.partition("=")
            top, _, bottom = value.partition("/")
            try:
                rates[name] = float(top) / float(bottom or 1)
            except (ValueError, ZeroDivisionError):
                pass
        _FPS[key] = rates.get("avg_frame_rate") or rates.get("r_frame_rate") or 0.0
    return _FPS[key]


def retime_ratio(src, fps, locked=False):
    """Hệ số setpts để mỗi khung nguồn rơi đúng 1 khung video. 1.0 = giữ tốc độ thật."""
    if locked or src <= 0:       # locked: clip đang lấy tiếng gốc hoặc đã chỉnh tốc độ
        return 1.0
    if abs(src / fps - 1) <= .045:               # 23.976/24/25, 29.97/30: lệch tối đa 4%
        return src / fps
    if 29.5 < src < 30.5 and fps in (24, 25):    # 30 → 24/25: chậm nhẹ, không bỏ khung
        return src / fps
    return 1.0


def _judder(src, fps, locked):
    ratio = src / fps
    if abs(ratio - 1) < .002 or (round(ratio) >= 2 and abs(ratio - round(ratio)) < .02):
        return 0.0               # trùng nhịp, hoặc 60→30 / 50→25 bỏ khung đều
    retimed = retime_ratio(src, fps, locked)
    if retimed != 1.0:
        return .02 if abs(retimed - 1) <= .045 else .3
    return 1.0                   # phải lặp/bỏ khung lệch nhịp


def timeline_fps(project):
    """Nhịp cho cả video: nhịp nào ít phải lặp khung nhất, tính theo thời lượng từng clip."""
    if project.get("fps") in FPS_CHOICES:
        return int(project["fps"])
    clips = []
    for slot in project.get("slots") or []:
        clip = slot.get("clip") or {}
        path = clip.get("path")
        if not path or not os.path.exists(path) or path.lower().endswith(_IMAGES):
            continue
        if abs(float(clip.get("speed", 1) or 1) - 1) > .01:
            continue
        src = source_fps(path)
        if src > 0:
            clips.append((src, max(.2, float(slot["b"]) - float(slot["a"])), bool(clip.get("audio"))))
    if not clips:
        return 30
    return min(FPS_CHOICES, key=lambda f: sum(w * _judder(src, f, locked) for src, w, locked in clips))


def zoom_amount(dur):
    """Biên độ zoom nhẹ theo độ dài cảnh: khoảng 2%/giây, tối đa 8%."""
    return min(.08, max(.035, .022 * dur))


def zoom_warp(plane, scale):
    h, w = plane.shape[:2]
    cx, cy = (w - 1) / 2, (h - 1) / 2
    matrix = np.array([[scale, 0, cx * (1 - scale)], [0, scale, cy * (1 - scale)]], dtype=np.float64)
    return cv2.warpAffine(plane, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def zoom_clip(inputs, chain, width, height, fps, total, count, zoom_in, out):
    """Giải mã cảnh (đã cắt khung hình + nhịp), zoom từng khung bằng số thực, ghi file trung gian không mất nét.
    total = số khung của cả cảnh (để tính tiến độ zoom), count = số khung thật sự cần ghi."""
    decode = ["ffmpeg", "-v", "error"] + inputs + [
        "-an", "-vf", ",".join(chain + ["format=yuv444p"]), "-r", str(fps), "-frames:v", str(count),
        "-f", "rawvideo", "-pix_fmt", "yuv444p", "-"]
    encode = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv444p", "-s", f"{width}x{height}",
              "-r", str(fps), "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", out]
    reader = subprocess.Popen(decode, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    writer = subprocess.Popen(encode, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = width * height * 3
    amount = zoom_amount(total / fps)
    last = None
    try:
        for k in range(count):
            data = reader.stdout.read(size)
            if len(data) == size:
                last = np.frombuffer(data, np.uint8).reshape(3, height, width)
            if last is None:
                raise RuntimeError("Không giải mã được cảnh để zoom.")
            progress = k / max(1, total - 1)
            scale = 1 + amount * (progress if zoom_in else 1 - progress)
            for plane in last:
                writer.stdin.write(zoom_warp(plane, scale).tobytes())
    finally:
        reader.stdout.close()
        reader.kill()
        reader.wait()
        writer.stdin.close()
        code = writer.wait()
    if code != 0:
        raise RuntimeError("Không ghi được cảnh zoom.")
    return out
