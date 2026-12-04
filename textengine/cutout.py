"""Tách người khỏi nền (video hoặc ảnh) bằng mô hình u2net_human_seg (onnxruntime, chạy CPU, không cần card đồ họa).

Video ra WebM VP9 có kênh trong suốt (Chrome phát được, Studio chồng làm layer), giữ tiếng gốc. Ảnh ra PNG trong suốt.
Chỉ đọc file nguồn. In tiến độ "TACH i/n"; xong in "XONG".
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

MODEL_NAME = "u2net_human_seg.onnx"
SIDE = 320                 # cỡ ảnh mô hình nhận
MAX_LONG = 1920            # video ra tối đa 1080x1920: người chỉ chiếm một góc khung, 4K là thừa
MAX_IMAGE = 2400
MEAN, STD = np.array([.485, .456, .406], np.float32), np.array([.229, .224, .225], np.float32)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def model_path():
    here = Path(__file__).resolve().parent.parent
    for value in (os.environ.get("CLONE_STUDIO_BG_MODEL"), here / "models" / MODEL_NAME,
                  here.parent / "runtime" / "models" / MODEL_NAME,             # bản cài Windows: <cài>/runtime/models
                  Path.home() / ".cache" / "hyperframes" / "background-removal" / "models" / MODEL_NAME,
                  Path.home() / ".u2net" / MODEL_NAME):
        if value and Path(value).is_file():
            return Path(value)
    return None


class Segmenter:
    def __init__(self):
        import onnxruntime
        found = model_path()
        if not found:
            raise SystemExit("Thieu mo hinh tach nen " + MODEL_NAME)
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        self.session = onnxruntime.InferenceSession(str(found), options, providers=["CPUExecutionProvider"])
        self.name = self.session.get_inputs()[0].name

    def mask(self, rgb):
        """rgb uint8 HxWx3 -> độ đậm 0..1 cùng cỡ."""
        small = cv2.resize(rgb, (SIDE, SIDE), interpolation=cv2.INTER_AREA).astype(np.float32)
        small = (small / max(1.0, float(small.max())) - MEAN) / STD
        pred = self.session.run(None, {self.name: small.transpose(2, 0, 1)[None]})[0][0, 0]
        low, high = float(pred.min()), float(pred.max())
        pred = (pred - low) / (high - low) if high - low > 1e-6 else np.zeros_like(pred)
        return cv2.resize(pred, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)


def finish(soft):
    """Viền gọn: bỏ vệt mờ quanh người, giữ mép mềm vài điểm ảnh."""
    alpha = np.clip((soft - .12) / .76, 0, 1)
    return cv2.GaussianBlur(alpha, (3, 3), 0)


def probe(source):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate,nb_frames:stream_side_data=rotation:format=duration", "-of", "json", source],
                         capture_output=True, text=True, creationflags=NO_WINDOW)
    data = json.loads(out.stdout or "{}")
    stream = (data.get("streams") or [{}])[0]
    width, height = int(stream.get("width") or 0), int(stream.get("height") or 0)
    if not width or not height:
        raise SystemExit("Khong doc duoc video.")
    rotation = next((int(d.get("rotation", 0)) for d in stream.get("side_data_list") or [] if "rotation" in d), 0)
    if abs(rotation) % 180 == 90:
        width, height = height, width
    num, _, den = (stream.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(num or 0) else 30.0
    fps = fps if 1 <= fps <= 120 else 30.0
    duration = float((data.get("format") or {}).get("duration") or 0)
    return width, height, fps, duration


def even_size(width, height, limit):
    scale = min(1.0, limit / max(width, height))
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


def video(source, out, ffmpeg):
    width, height, fps, duration = probe(source)
    w, h = even_size(width, height, MAX_LONG)
    total = max(1, int(round(duration * fps)))
    step = 2 if fps >= 20 else 1   # dò mỗi 2 khung rồi nội suy: nhanh gấp đôi, người ít nhảy viền hơn
    reader = subprocess.Popen([ffmpeg, "-v", "error", "-i", source, "-vf", f"scale={w}:{h}:flags=bicubic", "-f", "rawvideo",
                               "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, creationflags=NO_WINDOW)
    writer = subprocess.Popen([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", f"{fps:.6f}",
                               "-i", "-", "-i", source, "-map", "0:v:0", "-map", "1:a?", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
                               "-crf", "22", "-b:v", "0", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1", "-auto-alt-ref", "0",
                               "-c:a", "libopus", "-b:a", "128k", "-shortest", out], stdin=subprocess.PIPE, creationflags=NO_WINDOW)
    seg = Segmenter()
    size = w * h * 3
    pending, last_mask, index = [], None, 0

    def emit(frames, start_mask, end_mask):
        for k, frame in enumerate(frames):
            mix = (k + 1) / (len(frames) + 1) if start_mask is not None else 1
            soft = end_mask if start_mask is None else start_mask * (1 - mix) + end_mask * mix
            writer.stdin.write(np.dstack([frame, (finish(soft) * 255).astype(np.uint8)]).tobytes())

    while True:
        raw = reader.stdout.read(size)
        if len(raw) < size:
            break
        frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        if index % step == 0:
            current = seg.mask(frame)
            if last_mask is not None and np.abs(current - last_mask).mean() > .03:   # đổi cảnh / người nhảy: không nội suy
                emit(pending, None, current)
            else:
                emit(pending, last_mask, current)
            emit([frame], None, current)
            pending, last_mask = [], current
        else:
            pending.append(frame)
        index += 1
        if index % 10 == 0:
            print(f"TACH {index}/{max(total, index)}", flush=True)
    emit(pending, None, last_mask if last_mask is not None else np.zeros((h, w), np.float32))
    reader.stdout.close()
    reader.wait()
    writer.stdin.close()
    if writer.wait() != 0 or not index:
        raise SystemExit("ffmpeg loi khi ghi video tach nen.")
    print("XONG", flush=True)


def image(source, out):
    picture = cv2.imdecode(np.fromfile(source, np.uint8), cv2.IMREAD_COLOR)
    if picture is None:
        raise SystemExit("Khong doc duoc anh.")
    h, w = picture.shape[:2]
    scale = min(1.0, MAX_IMAGE / max(w, h))
    if scale < 1:
        picture = cv2.resize(picture, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)
    alpha = (finish(Segmenter().mask(rgb)) * 255).astype(np.uint8)
    print("TACH 1/1", flush=True)
    ok, data = cv2.imencode(".png", np.dstack([picture, alpha]))
    if not ok:
        raise SystemExit("Khong ghi duoc anh.")
    data.tofile(out)
    print("XONG", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    a = parser.parse_args()
    if os.path.abspath(a.src) == os.path.abspath(a.out):
        sys.exit("Dau ra trung file nguon.")
    (image(a.src, a.out) if a.out.lower().endswith(".png") else video(a.src, a.out, a.ffmpeg))
