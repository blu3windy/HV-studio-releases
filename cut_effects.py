"""Frame-based transitions used at scene boundaries."""

import math
from pathlib import Path

import cv2
import numpy as np


def _read_frames(path, start, count):
    cap = cv2.VideoCapture(path)
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        frames = []
        for _ in range(count):
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError("Không đọc được khung hình tại điểm chuyển cảnh.")
            frames.append(frame)
        return frames
    finally:
        cap.release()


def _project_card(canvas, frame, corners):
    h, w = frame.shape[:2]
    source = np.float32([(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)])
    transform = cv2.getPerspectiveTransform(source, np.float32(corners))
    cv2.warpPerspective(frame, transform, (w, h), dst=canvas, borderMode=cv2.BORDER_TRANSPARENT)


def _reflect(frame, fade):
    return np.multiply(frame[::-1], fade, dtype=np.float32).astype(np.uint8)


def carousel(left, right, u):
    h, w = left.shape[:2]
    arch = math.sin(math.pi * u)
    scale = 1 - .36 * arch
    yaw = .15 * arch
    cards = []
    for frame, center, width_factor, direction in (
        (left, .50 - .78 * u + .14 * arch, 1 - .48 * u, 1),
        (right, 1.28 - .78 * u - .14 * arch, .52 + .48 * u, -1),
    ):
        width = w * scale * width_factor
        height = h * scale * (1 - .09 * arch)
        mid_y = h * (.50 - .07 * arch)
        x0, x1 = center * w - width / 2, center * w + width / 2
        skew = height * yaw * direction / 2
        y0, y1 = mid_y - height / 2, mid_y + height / 2
        card = [(x0, y0 - skew), (x1, y0 + skew), (x0, y1 + skew), (x1, y1 - skew)]
        reflection = [card[2], card[3], (x0, y1 + skew + height * .46), (x1, y1 - skew + height * .46)]
        cards.append((frame, card, reflection))
    if u < .5:
        cards.reverse()
    output = np.zeros_like(left)
    fade = np.linspace(.40, 0, h, dtype=np.float32)[:, None, None]
    for frame, _, reflection in cards:
        _project_card(output, _reflect(frame, fade), reflection)
    for frame, card, _ in cards:
        _project_card(output, frame, card)
    return output


def _zoom(frame, scale):
    h, w = frame.shape[:2]
    transform = cv2.getRotationMatrix2D((w / 2, h / 2), 0, scale)
    return cv2.warpAffine(frame, transform, (w, h), borderMode=cv2.BORDER_REFLECT_101)


def zoom_whip(left, right, u):
    # Enlarge rapidly toward the cut, then settle back into the incoming shot.
    peak = math.sin(math.pi * u) ** 2
    frame = left if u < .5 else right
    near = _zoom(frame, 1 + peak * 1.05)
    trail = _zoom(frame, 1 + peak * .66)
    return cv2.addWeighted(near, .72, trail, .28, 0)


def _soften(frame, strength):
    if strength < .02:
        return frame
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), .7 + 4 * strength)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def flash_blur(left, right, u):
    peak = math.sin(math.pi * u) ** 2
    frame = cv2.addWeighted(left, 1 - u, right, u, 0)
    soft = cv2.addWeighted(frame, 1 - peak, _soften(_zoom(frame, 1 + .16 * peak), peak), peak, 0)
    return cv2.addWeighted(soft, 1 - .28 * peak, np.full_like(frame, (222, 244, 255)), .28 * peak, 8 * peak)


def light_leak(left, right, u):
    peak = math.sin(math.pi * u) ** 2
    frame = cv2.addWeighted(left, 1 - u, right, u, 0)
    frame = cv2.addWeighted(frame, 1 - .45 * peak, _soften(frame, peak), .45 * peak, 0)
    tint = cv2.resize(np.uint8([[(247, 248, 136)], [(234, 169, 255)]]),
                      (frame.shape[1], frame.shape[0]), interpolation=cv2.INTER_LINEAR)
    return cv2.addWeighted(frame, 1 - .34 * peak, tint, .34 * peak, 5 * peak)


EFFECTS = {"carousel3d": carousel, "zoomwhip": zoom_whip, "flashblur": flash_blur, "lightleak": light_leak}


def write_frames(kind, left, right, left_count, before, after, folder):
    """Write only the affected frames, with each scene extended at its cut edge."""
    old = _read_frames(left, left_count - max(1, before), max(1, before))
    new = _read_frames(right, 0, max(1, after))
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    size = before + after
    effect = EFFECTS[kind]
    for i in range(size):
        a, b = old[min(i, len(old) - 1)], new[max(0, i - before)]
        frame = a if i == 0 else b if i == size - 1 else effect(a, b, i / (size - 1))
        if not cv2.imwrite(str(folder / f"{i:03d}.png"), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1]):
            raise RuntimeError("Không lưu được khung hình chuyển cảnh.")
    return str(folder / "%03d.png")
