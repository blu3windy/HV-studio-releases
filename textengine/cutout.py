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


# ---- Vùng giữ nguyên (protect zone) ----------------------------------------------------------------------------------
# Mô hình u2net_human_seg chỉ học "người": vật cầm trên tay (tuýp kem, hộp) hay bị coi là nền và thủng một mảng. Các vùng dưới đây
# được cộng thêm vào kênh trong suốt SAU khi mô hình chạy, nên không bao giờ bị xoá:
#   sản phẩm tự nhận (mặc định bật): mảng xanh dương-lục của tuýp, nằm lọt trong người, kèm khe giữa phần trắng và phần xanh
#   {"rect": [x0, y0, x1, y1], "t0": s, "t1": s}  khung chữ nhật theo tỉ lệ 0..1 của khung hình, theo khoảng giây (không ghi = cả clip)
#   {"color": [r, g, b], "tol": 28, "near": 30}   "chọn vùng cùng màu" như cây đũa thần của Photoshop: giữ mọi điểm có màu gần màu
#                                                  đã chọn (độ lệch Lab ≤ tol) nằm trong vòng `near` điểm ảnh (khung 540 rộng) quanh người

def _ellipse(size):
    size = max(3, int(size) | 1)
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


def _lab(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32) * np.array([100 / 255, 1, 1], np.float32) - np.array([0, 128, 128], np.float32)


def _surrounded(mask, person, scale, min_area, max_area, ring=25, share=.35):
    h, w = mask.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    kernel = _ellipse(ring * scale)
    kept = np.zeros_like(mask)
    for k in range(1, count):
        area = stats[k, cv2.CC_STAT_AREA]
        if not min_area * h * w <= area <= max_area * h * w:
            continue
        piece = (labels == k).astype(np.uint8)
        around = (cv2.dilate(piece, kernel) > 0) & (piece == 0)
        if around.any() and person[around].mean() >= share:
            kept |= piece
    return kept


def keep_zones(rgb, soft, rules=(), t=0.0, auto_product=True):
    h, w = soft.shape
    work = 540 / w if w > 540 else 1.0
    small = cv2.resize(rgb, (max(2, int(w * work)), max(2, int(h * work))), interpolation=cv2.INTER_AREA) if work < 1 else rgb
    sm = cv2.resize(soft, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_AREA) if work < 1 else soft
    sh, sw = sm.shape
    scale = sw / 540.0
    person = sm > .5
    keep = np.zeros((sh, sw), np.uint8)
    if auto_product:
        hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
        cyan = ((hsv[..., 0] >= 80) & (hsv[..., 0] <= 112) & (hsv[..., 1] >= 55) & (hsv[..., 2] >= 110)).astype(np.uint8)
        cyan = cv2.morphologyEx(cyan, cv2.MORPH_CLOSE, _ellipse(7 * scale))
        keep |= _surrounded(cyan, person, scale, .00015, .012)
    for rule in rules:
        t0, t1 = rule.get("t0"), rule.get("t1")
        if (t0 is not None and t < float(t0)) or (t1 is not None and t > float(t1)):
            continue
        if "rect" in rule:
            x0, y0, x1, y1 = (float(v) for v in rule["rect"])
            keep[int(y0 * sh):int(np.ceil(y1 * sh)), int(x0 * sw):int(np.ceil(x1 * sw))] = 1
        elif "color" in rule:
            target = _lab(np.array([[rule["color"][:3]]], np.uint8))[0, 0]
            diff = np.sqrt(((_lab(small) - target) ** 2).sum(axis=2))
            near = cv2.dilate(person.astype(np.uint8), _ellipse(2 * float(rule.get("near", 30)) * scale)) > 0
            keep |= ((diff <= float(rule.get("tol", 28))) & near).astype(np.uint8)
    if auto_product and keep.any():
        zone = cv2.dilate(keep, _ellipse(40 * scale)) > 0
        gap = cv2.morphologyEx((person | (keep > 0)).astype(np.uint8), cv2.MORPH_CLOSE, _ellipse(21 * scale)) > 0
        keep |= (gap & zone).astype(np.uint8)
    if not keep.any():
        return None
    keep = cv2.dilate(keep, _ellipse(3 * scale))
    out = cv2.GaussianBlur(keep.astype(np.float32), (0, 0), max(.8, 1.2 * scale))
    return cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR) if work < 1 else out


def clean_leaves(rgb, alpha):
    """Bỏ lá cây còn sót quanh người (nền phòng khám có chậu cây): xoá điểm ảnh xanh lá, mảng rời nhỏ và nét mảnh như gân lá.
    Chạy trên viền người TRƯỚC khi cộng vùng giữ nguyên, nên tuýp kem và vật cầm tay không bị xoá theo."""
    h, w = alpha.shape
    k = w / 1080.0
    red, green, blue = (rgb[..., i].astype(np.int16) for i in range(3))
    leaf = ((green > red + 14) & (green > blue + 6) & (alpha > 0)).astype(np.uint8)
    out = alpha.copy()
    out[cv2.dilate(leaf, _ellipse(9 * k)) > 0] = 0
    solid = (out > 40 / 255).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    if count > 2:
        areas = stats[1:, cv2.CC_STAT_AREA]
        keep = np.zeros(count, bool)
        keep[1:] = areas >= .08 * areas.max()
        out[~keep[labels] & (solid > 0)] = 0
    core = cv2.morphologyEx((out > 40 / 255).astype(np.uint8), cv2.MORPH_OPEN, _ellipse(29 * k))
    out[(cv2.dilate(core, _ellipse(7 * k)) == 0) & (out > 0)] = 0
    return out


def with_keep(soft, rgb, rules=(), t=0.0, auto_product=True, leaf=False):
    """Kênh trong suốt cuối cùng = viền người đã gọn (tuỳ chọn bỏ lá cây), cộng các vùng giữ nguyên."""
    alpha = finish(soft)
    if leaf:
        alpha = clean_leaves(rgb, alpha)
    zone = keep_zones(rgb, soft, rules, t, auto_product)
    return alpha if zone is None else np.maximum(alpha, zone)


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


def video(source, out, ffmpeg, rules=(), auto_product=True, leaf=False):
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
    emitted = [0]   # số khung đã ghi: giây của khung = emitted / fps

    def emit(frames, start_mask, end_mask):
        for k, frame in enumerate(frames):
            mix = (k + 1) / (len(frames) + 1) if start_mask is not None else 1
            soft = end_mask if start_mask is None else start_mask * (1 - mix) + end_mask * mix
            alpha = with_keep(soft, frame, rules, (emitted[0]) / fps, auto_product, leaf)
            emitted[0] += 1
            writer.stdin.write(np.dstack([frame, (alpha * 255).astype(np.uint8)]).tobytes())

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


def image(source, out, rules=(), auto_product=True, leaf=False):
    picture = cv2.imdecode(np.fromfile(source, np.uint8), cv2.IMREAD_COLOR)
    if picture is None:
        raise SystemExit("Khong doc duoc anh.")
    h, w = picture.shape[:2]
    scale = min(1.0, MAX_IMAGE / max(w, h))
    if scale < 1:
        picture = cv2.resize(picture, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)
    alpha = (with_keep(Segmenter().mask(rgb), rgb, rules, 0.0, auto_product, leaf) * 255).astype(np.uint8)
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
    parser.add_argument("--keep", default="", help="file JSON: danh sách vùng giữ nguyên (rect / color), xem phần Vùng giữ nguyên")
    parser.add_argument("--no-auto-product", action="store_true", help="tắt tự giữ tuýp kem")
    parser.add_argument("--leaf", action="store_true", help="bỏ lá cây còn sót quanh người")
    a = parser.parse_args()
    rules = json.loads(Path(a.keep).read_text(encoding="utf-8")) if a.keep else []
    if os.path.abspath(a.src) == os.path.abspath(a.out):
        sys.exit("Dau ra trung file nguon.")
    auto = not a.no_auto_product
    (image(a.src, a.out, rules, auto, a.leaf) if a.out.lower().endswith(".png") else video(a.src, a.out, a.ffmpeg, rules, auto, a.leaf))
