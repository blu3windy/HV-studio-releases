"""Xóa chữ bản nhanh cho máy không có bộ xịn: dò chữ bằng RapidOCR (CPU), lấp bằng cv2.inpaint. Chỗ lấp hơi mờ.

Chỉ đọc file nguồn. In tiến độ "DO i/n", "XOA i/n"; không thấy chữ chèn thì in "KHONGCHU" và không tạo file.
"""
import argparse
import json
import math
import os
import subprocess
import sys

import cv2
import numpy as np

STEP = 3             # dò mỗi 3 khung
MAX_ANGLE = 4.0      # chữ chèn nằm ngang; chữ trên đồ vật thường nghiêng
MIN_RATIO = 1.8      # dòng chữ thì dài; mảnh gần vuông thường là logo, hoa văn trên sản phẩm
WINDOW, HITS = 3, 2  # phải thấy ở ít nhất 2 lần dò lân cận mới là chữ chèn
MIN_BOXES = 5


def box_of(points):
    p = np.asarray(points, np.float32).reshape(-1, 2)
    (x0, y0), (x1, y1) = p.min(0), p.max(0)
    angle = math.degrees(math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])) % 180
    return [float(x0), float(y0), float(x1), float(y1), angle - 180 if angle > 90 else angle]


def overlay_only(samples, width, height):
    """samples: {số khung: [hộp]} -> chỉ giữ chữ nằm ngang còn thấy ở các lần dò lân cận."""
    keys, flat = sorted(samples), {k: [b for b in v if abs(b[4]) <= MAX_ANGLE and b[2] - b[0] >= MIN_RATIO * (b[3] - b[1])]
                                   for k, v in samples.items()}
    kept = {}
    for i, key in enumerate(keys):
        good = []
        for b in flat[key]:
            tall, cx, cy = b[3] - b[1], (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            hits = 0
            for other in keys[max(0, i - WINDOW):i] + keys[i + 1:i + WINDOW + 1]:
                hits += any(abs(c[3] - c[1] - tall) <= .3 * max(c[3] - c[1], tall)
                            and abs((c[1] + c[3]) / 2 - cy) <= .15 * height and abs((c[0] + c[2]) / 2 - cx) <= .4 * width for c in flat[other])
            if hits >= HITS:
                good.append(b[:4])
        kept[key] = good
    return kept


def mask_for(index, kept, width, height):
    mask = np.zeros((height, width), np.uint8)
    for key in range(index - STEP - 1, index + STEP + 2):
        for x0, y0, x1, y1 in kept.get(key, ()):
            tall = y1 - y0
            mask[max(0, int(y0 - .25 * tall)):min(height, int(y1 + .25 * tall) + 1),
                 max(0, int(x0 - .5 * tall)):min(width, int(x1 + 1.4 * tall) + 1)] = 255   # biểu tượng hay nằm cuối dòng
    return mask


def fill(frame, mask):
    """Chỉ lấp nét chữ (điểm khác hẳn nền xung quanh) trong từng vùng, nền giữa các chữ giữ nguyên nên đỡ nhòe.
    Vùng không tách được nét thì lấp cả khối. Chạy quanh từng vùng, cả khung hình thì rất chậm."""
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    out = frame.copy()
    for x, y, w, h, _ in stats[1:count]:
        size = max(9, int(h * .7)) | 1
        edge = max(12, size // 2)
        x0, y0, x1, y1 = max(0, x - edge), max(0, y - edge), min(frame.shape[1], x + w + edge), min(frame.shape[0], y + h + edge)
        crop, area = out[y0:y1, x0:x1], mask[y0:y1, x0:x1]
        differs = cv2.absdiff(crop, cv2.medianBlur(crop, size)).max(axis=2)
        letters = cv2.dilate(np.where(differs > 28, 255, 0).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2) & area
        if np.count_nonzero(letters) < .04 * np.count_nonzero(area):
            letters = area
        out[y0:y1, x0:x1] = cv2.inpaint(crop, letters, 4, cv2.INPAINT_TELEA)
    return out


def detect(source):
    from rapidocr_onnxruntime import RapidOCR
    reader = RapidOCR()
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise SystemExit("Khong mo duoc video.")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    samples, index = {}, 0
    while cap.grab():
        if index % STEP == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            found, _ = reader(frame, use_det=True, use_cls=False, use_rec=False)
            samples[index] = [box_of(p) for p in (found or [])]
        index += 1
        if index % 15 == 0:
            print(f"DO {index}/{max(total, index)}", flush=True)
    info = dict(n=index, fps=cap.get(cv2.CAP_PROP_FPS) or 30, width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    cap.release()
    return samples, info


def remove(source, out, ffmpeg, codec):
    samples, info = detect(source)
    width, height = info["width"], info["height"]
    kept = overlay_only(samples, width, height)
    if sum(map(len, kept.values())) < MIN_BOXES:
        print("KHONGCHU", flush=True)
        return
    even = ["-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2"]
    encoder = subprocess.Popen([ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}",
                                "-r", f"{info['fps']}", "-i", "-", "-i", source, "-map", "0:v:0", "-map", "1:a?", *even, *codec,
                                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    cap = cv2.VideoCapture(source)
    for index in range(info["n"]):
        ok, frame = cap.read()
        if not ok:
            break
        mask = mask_for(index, kept, width, height)
        encoder.stdin.write((fill(frame, mask) if mask.any() else frame).tobytes())
        if index % 15 == 0:
            print(f"XOA {index}/{info['n']}", flush=True)
    cap.release()
    encoder.stdin.close()
    if encoder.wait() != 0:
        raise SystemExit("ffmpeg loi khi ghi video.")
    print("XONG", flush=True)


IMAGES = (".jpg", ".jpeg", ".png", ".webp")


def remove_image(source, out):
    """Ảnh: dò một lần, không có khung lân cận để đối chiếu nên chỉ lọc chữ nằm ngang, dài."""
    from rapidocr_onnxruntime import RapidOCR
    picture = cv2.imdecode(np.fromfile(source, np.uint8), cv2.IMREAD_COLOR)
    if picture is None:
        raise SystemExit("Khong doc duoc anh.")
    found, _ = RapidOCR()(picture, use_det=True, use_cls=False, use_rec=False)
    boxes = [b[:4] for b in (box_of(p) for p in (found or [])) if abs(b[4]) <= MAX_ANGLE and b[2] - b[0] >= MIN_RATIO * (b[3] - b[1])]
    print("DO 1/1", flush=True)
    if not boxes:
        print("KHONGCHU", flush=True)
        return
    height, width = picture.shape[:2]
    mask = mask_for(0, {0: boxes}, width, height)
    ok, data = cv2.imencode(os.path.splitext(out)[1] or ".png", fill(picture, mask))
    if not ok:
        raise SystemExit("Khong ghi duoc anh.")
    data.tofile(out)
    print("XOA 1/1", flush=True)
    print("XONG", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--codec", default='["-c:v","libx264","-crf","18"]')
    a = parser.parse_args()
    if os.path.abspath(a.src) == os.path.abspath(a.out):
        sys.exit("Dau ra trung file nguon.")
    if a.src.lower().endswith(IMAGES):
        remove_image(a.src, a.out)
    else:
        remove(a.src, a.out, a.ffmpeg, json.loads(a.codec))
