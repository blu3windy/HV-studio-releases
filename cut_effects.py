"""Cinema-grade frame-based transitions at scene boundaries (CapCut / Premiere motion curves + motion blur).

Key upgrades over legacy FFmpeg xfade:
- Zero freeze-frame: supports live overlapping moving frames from both outgoing and incoming scenes.
- Ease-In-Out-Expo / Cubic motion curves (never flat linear PowerPoint wipes).
- True directional & multi-sample radial motion blur (no 2-frame double-ghosting).
"""

import math
from pathlib import Path

import cv2
import numpy as np

import motion_fx
import smooth


def _read_frames(path, start, count):
    cap = cv2.VideoCapture(path)
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(start)))
        frames = []
        last = None
        for _ in range(max(1, int(count))):
            ok, frame = cap.read()
            if ok:
                last = frame
                frames.append(frame)
            elif last is not None:
                frames.append(last)
            else:
                raise RuntimeError("Không đọc được khung hình tại điểm chuyển cảnh.")
        return frames
    finally:
        cap.release()


def _project_card(canvas, frame, corners):
    h, w = frame.shape[:2]
    source = np.float32([(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)])
    transform = cv2.getPerspectiveTransform(source, np.float32(corners))
    cv2.warpPerspective(frame, transform, (w, h), dst=canvas, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_TRANSPARENT)


def _reflect(frame, fade):
    return np.multiply(frame[::-1], fade, dtype=np.float32).astype(np.uint8)


def carousel(left, right, u):
    h, w = left.shape[:2]
    eu = smooth.ease(u, "inout")
    arch = math.sin(math.pi * eu)
    scale = 1 - .34 * arch
    yaw = .16 * arch
    cards = []
    for frame, center, width_factor, direction in (
        (left, .50 - .78 * eu + .14 * arch, 1 - .48 * eu, 1),
        (right, 1.28 - .78 * eu - .14 * arch, .52 + .48 * eu, -1),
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
    if eu < .5:
        cards.reverse()
    output = np.zeros_like(left)
    fade = np.linspace(.38, 0, h, dtype=np.float32)[:, None, None]
    for frame, _, reflection in cards:
        _project_card(output, _reflect(frame, fade), reflection)
    for frame, card, _ in cards:
        _project_card(output, frame, card)
    return output


def _zoom(frame, scale):
    h, w = frame.shape[:2]
    cx, cy = (w - 1) * 0.5, (h - 1) * 0.5
    mat = np.array([[scale, 0.0, cx * (1.0 - scale)], [0.0, scale, cy * (1.0 - scale)]], dtype=np.float64)
    return cv2.warpAffine(frame, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)


def _whip_pan(left, right, u, axis="x", direction=-1):
    """Cinema Whip Pan: Ease-In-Out-Expo acceleration + directional shutter motion blur + subtle punch."""
    h, w = left.shape[:2]
    eu = smooth.ease(u, "inout_expo")
    # Speed curve peaks hard right at the cut (u=0.5)
    vel = math.sin(math.pi * u) ** 1.6
    # Tile A and B seamlessly side-by-side (or stacked) and slide with sub-pixel warpAffine
    if axis == "x":
        shift = eu * w * direction   # direction=-1 -> whip left (A exits left, B enters from right)
        mat_a = np.array([[1.0, 0.0, shift], [0.0, 1.0, 0.0]], dtype=np.float64)
        mat_b = np.array([[1.0, 0.0, shift - direction * w], [0.0, 1.0, 0.0]], dtype=np.float64)
        vx, vy = direction * vel * (w * 0.085), 0.0
    else:
        shift = eu * h * direction
        mat_a = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, shift]], dtype=np.float64)
        mat_b = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, shift - direction * h]], dtype=np.float64)
        vx, vy = 0.0, direction * vel * (h * 0.065)

    # Combine without seam using exact boundary split
    out = np.empty_like(left)
    if axis == "x":
        split = int(round(w + shift)) if direction < 0 else int(round(shift))
        split = max(0, min(w, split))
        wa = cv2.warpAffine(left, mat_a, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        wb = cv2.warpAffine(right, mat_b, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        if direction < 0:
            out[:, :split] = wa[:, :split]
            out[:, split:] = wb[:, split:]
        else:
            out[:, :split] = wb[:, :split]
            out[:, split:] = wa[:, split:]
    else:
        split = int(round(h + shift)) if direction < 0 else int(round(shift))
        split = max(0, min(h, split))
        wa = cv2.warpAffine(left, mat_a, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        wb = cv2.warpAffine(right, mat_b, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        if direction < 0:
            out[:split, :] = wa[:split, :]
            out[split:, :] = wb[split:, :]
        else:
            out[:split, :] = wb[:split, :]
            out[split:, :] = wa[split:, :]

    # Directional motion blur peaks smoothly right across the seam (hides cut seamlessly!)
    if vel > 0.04:
        out = motion_fx.directional_blur(out, vx, vy, strength=0.72)
    return out


def whip_left(left, right, u):
    return _whip_pan(left, right, u, axis="x", direction=-1)


def whip_right(left, right, u):
    return _whip_pan(left, right, u, axis="x", direction=1)


def whip_up(left, right, u):
    return _whip_pan(left, right, u, axis="y", direction=-1)


def whip_down(left, right, u):
    return _whip_pan(left, right, u, axis="y", direction=1)


def zoom_whip(left, right, u):
    """Smooth Zoom-In Blur: Expo zoom into the cut + true 7-sample radial zoom blur (zero ghosting)."""
    peak = math.sin(math.pi * u) ** 1.8
    # Outgoing accelerates rapidly inward; incoming glides in from zoomed-out slightly or matching momentum
    if u < 0.5:
        p = smooth.ease(u * 2.0, "in")
        sc_a = 1.0 + 0.95 * p
        a = _zoom(left, sc_a)
        if u > 0.36:
            mix = (u - 0.36) / 0.28
            sc_b = 0.78 + 0.22 * smooth.ease(min(1.0, (u - 0.36) / 0.64), "expo")
            b = _zoom(right, sc_b)
            frame = cv2.addWeighted(a, 1.0 - mix, b, mix, 0.0)
        else:
            frame = a
    else:
        p = smooth.ease((u - 0.5) * 2.0, "expo")
        sc_b = 0.72 + 0.28 * p
        b = _zoom(right, sc_b)
        if u < 0.64:
            mix = (0.64 - u) / 0.28
            a = _zoom(left, 1.95)
            frame = cv2.addWeighted(b, 1.0 - mix, a, mix, 0.0)
        else:
            frame = b
    return motion_fx.radial_zoom_blur(frame, 0.26 * peak, samples=7)


def zoom_out_blur(left, right, u):
    """Smooth Zoom-Out Blur: pulls outward rapidly with radial blur into incoming scene settling from 1.55x."""
    peak = math.sin(math.pi * u) ** 1.8
    if u < 0.5:
        p = smooth.ease(u * 2.0, "in")
        a = _zoom(left, 1.0 - 0.32 * p)
        if u > 0.36:
            mix = (u - 0.36) / 0.28
            b = _zoom(right, 1.52 - 0.52 * smooth.ease(min(1.0, (u - 0.36) / 0.64), "expo"))
            frame = cv2.addWeighted(a, 1.0 - mix, b, mix, 0.0)
        else:
            frame = a
    else:
        p = smooth.ease((u - 0.5) * 2.0, "expo")
        b = _zoom(right, 1.55 - 0.55 * p)
        if u < 0.64:
            mix = (0.64 - u) / 0.28
            a = _zoom(left, 0.68)
            frame = cv2.addWeighted(b, 1.0 - mix, a, mix, 0.0)
        else:
            frame = b
    return motion_fx.radial_zoom_blur(frame, 0.24 * peak, samples=7)


def _soften(frame, strength):
    if strength < .02:
        return frame
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), .8 + 4.5 * strength)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def smooth_dissolve(left, right, u):
    """Filmic S-curve cross-dissolve with ultra-subtle micro-bloom (never flat linear)."""
    eu = smooth.ease(u, "inout")
    peak = math.sin(math.pi * eu) ** 2
    frame = cv2.addWeighted(left, 1.0 - eu, right, eu, 0.0)
    if peak > 0.05:
        bloom = _soften(frame, peak * 0.45)
        frame = cv2.addWeighted(frame, 1.0 - 0.14 * peak, bloom, 0.14 * peak, 2.0 * peak)
    return frame


def flash_blur(left, right, u):
    eu = smooth.ease(u, "inout")
    peak = math.sin(math.pi * u) ** 1.8
    frame = cv2.addWeighted(left, 1.0 - eu, right, eu, 0.0)
    zoomed = _zoom(frame, 1.0 + .14 * peak)
    soft = cv2.addWeighted(frame, 1.0 - 0.78 * peak, _soften(zoomed, peak), 0.78 * peak, 0.0)
    return cv2.addWeighted(soft, 1.0 - .32 * peak, np.full_like(frame, (230, 246, 255)), .32 * peak, 10.0 * peak)


def light_leak(left, right, u):
    eu = smooth.ease(u, "inout")
    peak = math.sin(math.pi * u) ** 1.8
    frame = cv2.addWeighted(left, 1.0 - eu, right, eu, 0.0)
    frame = cv2.addWeighted(frame, 1.0 - .42 * peak, _soften(frame, peak), .42 * peak, 0.0)
    tint = cv2.resize(np.uint8([[(245, 224, 150)], [(225, 165, 255)]]),
                      (frame.shape[1], frame.shape[0]), interpolation=cv2.INTER_LINEAR)
    return cv2.addWeighted(frame, 1.0 - .32 * peak, tint, .32 * peak, 6.0 * peak)


EFFECTS = {
    "whipleft": whip_left,
    "whipright": whip_right,
    "whipup": whip_up,
    "whipdown": whip_down,
    "zoomwhip": zoom_whip,
    "zoomin_blur": zoom_whip,
    "zoomout_blur": zoom_out_blur,
    "smoothdissolve": smooth_dissolve,
    "flashblur": flash_blur,
    "lightleak": light_leak,
    "carousel3d": carousel,
}


def write_frames(kind, left, right, left_count, before, after, folder, left_extra=0, right_extra=0):
    """Write live-motion transition frames.

    When segments are rendered with real overlapping frames (`left_extra` frames past the cut on `left`,
    and `right_extra` frames ahead of the cut on `right`), BOTH scenes keep moving naturally throughout
    the entire transition window — completely eliminating freeze-frame stutter!
    """
    size = before + after
    old_start = max(0, left_count - before)
    old_need = min(before + left_extra, size)
    old = _read_frames(left, old_start, max(1, old_need))

    # For `right`: real frames start at index 0; if right_extra >= before, incoming motion starts smoothly at frame 0!
    new_start = max(0, right_extra - before)
    new_need = min(after + right_extra, size)
    new = _read_frames(right, new_start, max(1, new_need))

    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    effect = EFFECTS[kind]
    for i in range(size):
        a = old[min(i, len(old) - 1)]
        if right_extra >= before:
            b = new[min(i, len(new) - 1)]
        else:
            b = new[max(0, min(len(new) - 1, i - (before - right_extra)))]
        u = i / max(1, size - 1)
        frame = a if i == 0 else b if i == size - 1 else effect(a, b, u)
        if not cv2.imwrite(str(folder / f"{i:03d}.png"), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1]):
            raise RuntimeError("Không lưu được khung hình chuyển cảnh.")
    return str(folder / "%03d.png")
