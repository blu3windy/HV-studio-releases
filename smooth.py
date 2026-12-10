"""Nhịp khung hình, Camera Zoom động (Punch-In / Hold / Zoom-Out), Easing chuẩn phim và Motion Blur.

Hai nguyên nhân làm video "giật" hoặc "cứng":
1. Ép clip 24 hình/giây lên 30 → cứ 5 khung lặp 1.  => chọn nhịp video theo nguồn, ghép khung 1:1.
2. Zoom bằng `scale eval=frame` hoặc tuyến tính (linear) → giật pixel và bắt đầu/kết thúc khựng cứng.
   => zoom bằng phép biến đổi sub-pixel (float64 warpAffine) + đường cong Ease-Out-Expo / Cubic
      + ngắm đúng tâm mặt (cx, cy) + shutter motion blur nhẹ khi phóng/thu nhanh.
"""
import math
import os
import subprocess

import cv2
import numpy as np

FPS_CHOICES = (30, 25, 24)   # đứng trước = được ưu tiên khi hoà điểm
_IMAGES = (".jpg", ".jpeg", ".png", ".webp")
_FPS = {}

CAMERA_PRESETS = {
    "punch_hold": "Zoom vào giữ rồi nhả",
    "punch_in": "Zoom vào nhanh-êm",
    "punch_out": "Zoom ra mở rộng",
    "breathe": "Nhịp thở 2 nhịp",
    "smooth_in": "Zoom vào chậm êm",
    "smooth_out": "Zoom ra chậm êm",
}


def ease(u, kind="expo"):
    """Đường cong gia tốc mượt chuẩn dựng phim (u ∈ [0, 1])."""
    u = max(0.0, min(1.0, float(u)))
    if kind == "linear":
        return u
    if kind == "in":
        return u * u * u
    if kind == "out" or kind == "cubic_out":
        return 1.0 - (1.0 - u) ** 3
    if kind == "inout" or kind == "cubic":
        return 4.0 * u * u * u if u < 0.5 else 1.0 - ((-2.0 * u + 2.0) ** 3) / 2.0
    if kind == "inout_expo":
        if u <= 0.0:
            return 0.0
        if u >= 1.0:
            return 1.0
        return (2.0 ** (20.0 * u - 10.0)) / 2.0 if u < 0.5 else (2.0 - 2.0 ** (-20.0 * u + 10.0)) / 2.0
    if kind == "back":
        c1 = 1.25   # overshoot nhẹ tự nhiên (không lố)
        c3 = c1 + 1.0
        return 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)
    # mặc định "expo": Ease-Out-Expo (phóng nhanh lúc đầu, phanh cực êm lúc cuối)
    return 1.0 if u >= 1.0 else (1.0 - 2.0 ** (-10.0 * u)) / (1.0 - 2.0 ** (-10.0))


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
    """Biên độ zoom nhẹ theo độ dài cảnh (legacy fx): khoảng 2.2%/giây, tối đa 8%."""
    return min(.08, max(.035, .022 * dur))


def zoom_warp(plane, scale, cx_pct=50.0, cy_pct=50.0, dx=0.0, dy=0.0):
    """Sub-pixel focal-point zoom (và rung tay dx/dy nếu có), bảo đảm không bao giờ lộ viền đen."""
    h, w = plane.shape[:2]
    scale = max(1.0, float(scale))
    fx = max(0.0, min(1.0, float(cx_pct) / 100.0)) * (w - 1)
    fy = max(0.0, min(1.0, float(cy_pct) / 100.0)) * (h - 1)
    tx = fx * (1.0 - scale) + float(dx)
    ty = fy * (1.0 - scale) + float(dy)
    min_tx, min_ty = -(scale - 1.0) * (w - 1), -(scale - 1.0) * (h - 1)
    tx = max(min_tx, min(0.0, tx))
    ty = max(min_ty, min(0.0, ty))
    matrix = np.array([[scale, 0.0, tx], [0.0, scale, ty]], dtype=np.float64)
    return cv2.warpAffine(plane, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def resolve_camera_moves(camera, dur, legacy_zoom=None):
    """Chuyển cấu hình slot['camera'] (hoặc fx zoomin/zoomout cũ) thành danh sách mốc keyframe đã chuẩn hóa."""
    dur = max(0.15, float(dur))
    cam = camera if isinstance(camera, dict) else {}
    raw_moves = cam.get("moves")
    if isinstance(raw_moves, list) and len(raw_moves) >= 2:
        moves = []
        for m in raw_moves:
            if not isinstance(m, dict):
                continue
            moves.append({
                "t": max(0.0, min(dur, float(m.get("t", 0.0)))),
                "scale": max(1.0, min(2.0, float(m.get("scale", 1.0)))),
                "cx": max(0.0, min(100.0, float(m.get("cx", cam.get("cx", 50.0))))),
                "cy": max(0.0, min(100.0, float(m.get("cy", cam.get("cy", 40.0))))),
                "ease": str(m.get("ease") or cam.get("ease") or "expo"),
            })
        moves.sort(key=lambda x: x["t"])
        if len(moves) >= 2:
            return moves

    preset = str(cam.get("preset") or "").strip().lower()
    if preset in CAMERA_PRESETS:
        scale = max(1.04, min(1.85, float(cam.get("scale", 1.22 if preset.startswith("punch") else 1.14))))
        cx = max(0.0, min(100.0, float(cam.get("cx", 50.0))))
        cy = max(0.0, min(100.0, float(cam.get("cy", 38.0))))
        ease_in = str(cam.get("ease") or "expo")
        if preset == "punch_hold":
            in_at = float(cam["inAt"]) if cam.get("inAt") not in (None, "") else min(0.45, dur * 0.14)
            in_dur = float(cam["inDur"]) if cam.get("inDur") not in (None, "") else min(0.36, dur * 0.22)
            out_dur = float(cam["outDur"]) if cam.get("outDur") not in (None, "") else min(0.42, dur * 0.24)
            default_out = max(in_at + in_dur + 0.15, dur - max(out_dur + 0.12, dur * 0.18))
            out_at = float(cam["outAt"]) if cam.get("outAt") not in (None, "") else default_out
            in_at = max(0.0, min(dur - 0.25, in_at))
            in_end = min(dur - 0.12, in_at + max(0.10, in_dur))
            out_at = max(in_end + 0.05, min(dur - 0.10, out_at))
            out_end = min(dur, out_at + max(0.10, out_dur))
            return [
                {"t": 0.0, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": in_at, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": in_end, "scale": scale, "cx": cx, "cy": cy, "ease": ease_in},
                {"t": out_at, "scale": scale, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": out_end, "scale": 1.0, "cx": cx, "cy": cy, "ease": "inout"},
                {"t": dur, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
            ]
        if preset == "punch_in":
            in_at = float(cam["inAt"]) if cam.get("inAt") not in (None, "") else min(0.35, dur * 0.12)
            in_dur = float(cam["inDur"]) if cam.get("inDur") not in (None, "") else min(0.38, dur * 0.25)
            in_end = min(dur, in_at + max(0.10, in_dur))
            return [
                {"t": 0.0, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": in_at, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": in_end, "scale": scale, "cx": cx, "cy": cy, "ease": ease_in},
                {"t": dur, "scale": scale, "cx": cx, "cy": cy, "ease": "linear"},
            ]
        if preset == "punch_out":
            out_at = float(cam["outAt"]) if cam.get("outAt") not in (None, "") else min(0.25, dur * 0.10)
            out_dur = float(cam["outDur"]) if cam.get("outDur") not in (None, "") else min(0.45, dur * 0.30)
            out_end = min(dur, out_at + max(0.12, out_dur))
            return [
                {"t": 0.0, "scale": scale, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": out_at, "scale": scale, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": out_end, "scale": 1.0, "cx": cx, "cy": cy, "ease": ease_in},
                {"t": dur, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
            ]
        if preset == "breathe":
            mid = 1.0 + (scale - 1.0) * 0.72
            return [
                {"t": 0.0, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": dur * 0.22, "scale": mid, "cx": cx, "cy": cy, "ease": "expo"},
                {"t": dur * 0.48, "scale": 1.03, "cx": cx, "cy": cy, "ease": "inout"},
                {"t": dur * 0.72, "scale": scale, "cx": cx, "cy": cy, "ease": "expo"},
                {"t": dur, "scale": 1.0, "cx": cx, "cy": cy, "ease": "inout"},
            ]
        if preset == "smooth_in":
            return [
                {"t": 0.0, "scale": 1.0, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": dur, "scale": scale, "cx": cx, "cy": cy, "ease": "inout"},
            ]
        if preset == "smooth_out":
            return [
                {"t": 0.0, "scale": scale, "cx": cx, "cy": cy, "ease": "linear"},
                {"t": dur, "scale": 1.0, "cx": cx, "cy": cy, "ease": "inout"},
            ]

    if legacy_zoom in ("zoomin", "zoomout"):
        amount = zoom_amount(dur)
        if legacy_zoom == "zoomin":
            return [
                {"t": 0.0, "scale": 1.0, "cx": 50.0, "cy": 45.0, "ease": "linear"},
                {"t": dur, "scale": 1.0 + amount, "cx": 50.0, "cy": 45.0, "ease": "inout"},
            ]
        return [
            {"t": 0.0, "scale": 1.0 + amount, "cx": 50.0, "cy": 45.0, "ease": "linear"},
            {"t": dur, "scale": 1.0, "cx": 50.0, "cy": 45.0, "ease": "inout"},
        ]
    return []


def eval_camera(moves, t):
    """Nội suy (scale, cx, cy) tại thời điểm t theo đường cong easing của từng nhịp."""
    if not moves:
        return 1.0, 50.0, 50.0
    if t <= moves[0]["t"]:
        m = moves[0]
        return m["scale"], m["cx"], m["cy"]
    if t >= moves[-1]["t"]:
        m = moves[-1]
        return m["scale"], m["cx"], m["cy"]
    for i in range(len(moves) - 1):
        a, b = moves[i], moves[i + 1]
        if a["t"] <= t <= b["t"]:
            span = b["t"] - a["t"]
            if span <= 1e-6:
                return b["scale"], b["cx"], b["cy"]
            u = ease((t - a["t"]) / span, b.get("ease") or "expo")
            return (
                a["scale"] + (b["scale"] - a["scale"]) * u,
                a["cx"] + (b["cx"] - a["cx"]) * u,
                a["cy"] + (b["cy"] - a["cy"]) * u,
            )
    m = moves[-1]
    return m["scale"], m["cx"], m["cy"]


def organic_shake(t, dur, w, h, strength=1.0):
    """Rung camera tự nhiên kiểu cầm tay / va chạm (đa tần số + tắt dần, hết kiểu xoay vòng robot)."""
    amp = min(w, h) * 0.012 * max(0.2, min(2.5, float(strength)))
    # Đỉnh nhẹ ở đầu cảnh (cú impact) rồi dịu xuống thành rung tay tự nhiên
    env = 0.55 + 0.75 * math.exp(-t * 4.5)
    dx = amp * env * (0.55 * math.sin(t * 23.7) + 0.30 * math.sin(t * 41.3 + 1.1) + 0.15 * math.cos(t * 11.2))
    dy = amp * env * (0.50 * math.cos(t * 19.9 + 0.6) + 0.32 * math.sin(t * 37.1 + 2.3) + 0.18 * math.sin(t * 9.7))
    return dx, dy


def needs_camera(slot):
    """Kiểm tra cảnh có cần chạy bộ máy Camera (camera preset/moves, legacy zoom, hoặc shake mượt)."""
    fx = set(slot.get("fx") or [])
    cam = slot.get("camera")
    if isinstance(cam, dict):
        if cam.get("preset") in CAMERA_PRESETS:
            return True
        if isinstance(cam.get("moves"), list) and len(cam["moves"]) >= 2:
            return True
    return bool(fx & {"zoomin", "zoomout", "shake"})


def camera_clip(inputs, chain, width, height, fps, total, count, out, camera=None, legacy_zoom=None, shake=False, motion_blur=True):
    """Giải mã cảnh rồi áp dụng Camera Zoom động (nhiều nhịp, ngắm mặt, easing mượt, motion blur) + Shake tự nhiên."""
    dur = max(0.15, total / max(1, fps))
    moves = resolve_camera_moves(camera, dur, legacy_zoom=legacy_zoom)
    cam = camera if isinstance(camera, dict) else {}
    use_blur = bool(cam.get("motionBlur", motion_blur))
    decode = ["ffmpeg", "-v", "error"] + inputs + [
        "-an", "-vf", ",".join(chain + ["format=bgr24"]), "-r", str(fps), "-frames:v", str(count),
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    encode = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}",
              "-r", str(fps), "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", out]
    reader = subprocess.Popen(decode, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    writer = subprocess.Popen(encode, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = width * height * 3
    dt = 1.0 / max(1, fps)
    last = None
    try:
        for k in range(count):
            data = reader.stdout.read(size)
            if len(data) == size:
                last = np.frombuffer(data, np.uint8).reshape(height, width, 3)
            if last is None:
                raise RuntimeError("Không giải mã được cảnh để chạy camera.")
            t = k * dt
            scale, cx, cy = eval_camera(moves, t) if moves else (1.0, 50.0, 50.0)
            dx = dy = 0.0
            if shake:
                dx, dy = organic_shake(t, dur, width, height)
                scale = max(scale, 1.06)   # dư biên nhẹ cho rung tay không hở viền

            # Motion blur shutter 180° khi camera đang zoom nhanh (giữ sắc nét tuyệt đối khi đứng yên)
            vel = 0.0
            if use_blur and moves:
                s_prev, _, _ = eval_camera(moves, max(0.0, t - dt * 0.5))
                s_next, _, _ = eval_camera(moves, min(dur, t + dt * 0.5))
                vel = abs(s_next - s_prev)
            if use_blur and vel > 0.010:
                s1, cx1, cy1 = eval_camera(moves, max(0.0, t - dt * 0.28))
                s2, cx2, cy2 = eval_camera(moves, min(dur, t + dt * 0.28))
                if shake:
                    s1, s2 = max(s1, 1.06), max(s2, 1.06)
                f0 = zoom_warp(last, scale, cx, cy, dx, dy)
                f1 = zoom_warp(last, s1, cx1, cy1, dx, dy)
                f2 = zoom_warp(last, s2, cx2, cy2, dx, dy)
                blended = cv2.addWeighted(f0, 0.52, cv2.addWeighted(f1, 0.5, f2, 0.5, 0.0), 0.48, 0.0)
                writer.stdin.write(blended.tobytes())
            else:
                out_frame = zoom_warp(last, scale, cx, cy, dx, dy) if (scale > 1.0002 or shake) else last
                writer.stdin.write(out_frame.tobytes())
    finally:
        reader.stdout.close()
        reader.kill()
        reader.wait()
        writer.stdin.close()
        code = writer.wait()
    if code != 0:
        raise RuntimeError("Không ghi được cảnh camera.")
    return out


def zoom_clip(inputs, chain, width, height, fps, total, count, zoom_in, out):
    """Hàm tương thích ngược cho legacy zoomin/zoomout."""
    return camera_clip(inputs, chain, width, height, fps, total, count, out,
                       legacy_zoom="zoomin" if zoom_in else "zoomout", motion_blur=False)
