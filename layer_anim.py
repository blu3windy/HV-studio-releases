"""Keyframed layers ("EFFECT mode"): evaluate keyframes + draw every frame to an RGBA PNG sequence that ffmpeg overlays.
Easing/interpolation mirror evalLayer() in index.html so the in-browser preview and the render agree."""
import math
import os

import cv2
import numpy as np

import shapes

FXP = ("x", "y", "w", "ar", "radius", "cz", "cx", "cy", "opacity", "bw", "bo")


def _back(t):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


EASE = {"linear": lambda t: t, "out": lambda t: 1 - (1 - t) ** 3, "in": lambda t: t ** 3,
        "inout": lambda t: 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2, "back": _back}


def base_state(L, sw, sh):
    shape = L.get("shape") or "rect"
    sq = shape in shapes.SQUARE
    radius = 50.0 if shape in ("circle", "oval") else (float(L.get("radius", 18)) if shape == "rounded" else 0.0)
    return {"x": float(L.get("x", 50)), "y": float(L.get("y", 50)), "w": float(L.get("w", 45)),
            "ar": float(L.get("ar") or (1.0 if sq else sh / max(1, sw))), "radius": radius, "cz": float(L.get("cz") or 1),
            "cx": float(L.get("cx", 50)), "cy": float(L.get("cy", 50)), "opacity": float(L.get("opacity", 1)),
            "bw": float(L.get("bw", 12 if L.get("border") else 0)), "bo": float(L.get("bo", 1))}


def eval_layer(L, t, base):
    ks = sorted(L.get("keys") or [], key=lambda k: k["t"])
    if not ks:
        return dict(base)
    pick = lambda k: {p: float(k[p]) for p in FXP if k.get(p) is not None}
    if t <= ks[0]["t"]:
        return {**base, **pick(ks[0])}
    if t >= ks[-1]["t"]:
        return {**base, **pick(ks[-1])}
    for i in range(len(ks) - 1):
        a, b = ks[i], ks[i + 1]
        if a["t"] <= t < b["t"]:
            u = (t - a["t"]) / max(1e-6, b["t"] - a["t"])
            e = EASE.get(b.get("ease") or "out", EASE["out"])(u)
            A, B = {**base, **pick(a)}, {**base, **pick(b)}
            return {p: A[p] + (B[p] - A[p]) * e for p in FXP}
    return dict(base)


def _alpha_video(path):
    """Tên bộ giải mã giữ kênh trong suốt cho WebM có alpha (mục Tách nền), "" nếu không phải."""
    if not path.lower().endswith(".webm"):
        return ""
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name:stream_tags=alpha_mode",
                          "-of", "default=nw=1", path], capture_output=True, text=True).stdout.lower()
    return ("libvpx-vp9" if "vp9" in out else "libvpx") if "alpha_mode=1" in out else ""


class _Src:
    """Sequential frame reader for a video (looping), or a single still image."""

    def __init__(self, path, in_t):
        self.img = None
        self.cap = None
        self.pipe = None
        if path.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            self.img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
            if self.img is None:
                raise RuntimeError(f"Không đọc được ảnh layer: {path}")
            if self.img.dtype == np.uint16:
                self.img = (self.img >> 8).astype(np.uint8)
            if self.img.ndim == 2:
                self.img = cv2.cvtColor(self.img, cv2.COLOR_GRAY2BGR)
            self.h, self.w = self.img.shape[:2]
        elif _alpha_video(path):   # WebM trong suốt (mục Tách nền): cv2 bỏ kênh trong suốt, đọc qua ffmpeg
            import subprocess
            info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                                   "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
            self.w, self.h = int(info[0]), int(info[1])
            num, _, den = info[2].partition("/")
            self.fps = float(num) / float(den or 1) or 30
            self.in_t, self.cur, self.last = in_t, -1, None
            self.pipe = subprocess.Popen(["ffmpeg", "-v", "error", "-c:v", _alpha_video(path), "-ss", f"{in_t:.3f}", "-i", path,
                                          "-f", "rawvideo", "-pix_fmt", "bgra", "-"], stdout=subprocess.PIPE)
        else:
            self.cap = cv2.VideoCapture(path)
            self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
            self.n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
            self.w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self.in_t = in_t
            self.cur = -1
            self.last = None

    def frame(self, t):
        if self.img is not None:
            return self.img
        if self.pipe:   # đọc lần lượt (render_frames đi tới, không lùi); hết video thì giữ khung cuối
            target, size = int(t * self.fps), self.w * self.h * 4
            while self.cur < target:
                raw = self.pipe.stdout.read(size)
                if len(raw) < size:
                    break
                self.last = np.frombuffer(raw, np.uint8).reshape(self.h, self.w, 4)
                self.cur += 1
            return self.last if self.last is not None else np.zeros((self.h, self.w, 4), np.uint8)
        target = int((self.in_t + t) * self.fps) % self.n
        if target < self.cur or self.cur < 0:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, target)
            self.cur = target - 1
        while self.cur < target:
            ok, fr = self.cap.read()
            self.cur += 1
            if ok:
                self.last = fr
            elif self.last is None:
                return np.zeros((self.h, self.w, 3), np.uint8)
        return self.last

    def close(self):
        if self.cap:
            self.cap.release()
        if self.pipe:
            self.pipe.kill()
            self.pipe.wait()


def render_frames(L, outdir, W, H, fps, t0, t1, sw=None, sh=None):
    """Write f_00000.png … for slot-relative time t0..t1; returns number of frames."""
    lc = L.get("clip") or {}
    src = _Src(lc["path"], float(lc.get("in", 0)))
    base = base_state(L, src.w, src.h)
    px = W / 1080.0
    n = max(1, math.ceil((t1 - t0) * fps - 1e-6))
    os.makedirs(outdir, exist_ok=True)
    mcache = {}
    ring_col = shapes._rgb(L.get("bc", "#ffffff"))[::-1]   # BGR
    for i in range(n):
        t = t0 + i / fps
        st = eval_layer(L, t, base)
        wpx = max(2, int(round(st["w"] / 100 * W)))
        hpx = max(2, int(round(wpx * st["ar"])))
        radius = round(min(50, max(0, st["radius"])), 1)
        mask_shape = "rounded" if radius > 0 else "rect"
        key = (wpx, hpx, mask_shape, radius)
        if key not in mcache:
            if len(mcache) > 40:
                mcache.clear()
            mcache[key] = shapes.shape_mask(mask_shape, wpx, hpx, radius)
        mask = mcache[key].astype(np.float32) / 255
        # crop window: biggest box of this aspect inside the source, divided by zoom, placed by focus point
        a = wpx / hpx
        cw0, ch0 = (src.h * a, src.h) if src.w / src.h > a else (src.w, src.w / a)
        cz = max(1.0, st["cz"])
        cw, ch = max(2, int(cw0 / cz)), max(2, int(ch0 / cz))
        x0 = int((src.w - cw) * min(100, max(0, st["cx"])) / 100)
        y0 = int((src.h - ch) * min(100, max(0, st["cy"])) / 100)
        crop = src.frame(t - t0)[y0:y0 + ch, x0:x0 + cw]
        frame = cv2.resize(crop, (wpx, hpx), interpolation=cv2.INTER_AREA if cw > wpx else cv2.INTER_LINEAR).astype(np.float32)
        rgb = frame[..., :3]
        op = min(1, max(0, st["opacity"]))
        ca = mask * op
        if frame.shape[2] == 4:
            ca *= frame[..., 3] / 255
        r = int(round(st["bw"] * px)) if st["bo"] > 0.01 else 0
        pad = max(r, 0)
        ph, pw = hpx + 2 * pad, wpx + 2 * pad
        patch = np.zeros((ph, pw, 4), np.float32)
        if pad:
            m8 = np.zeros((ph, pw), np.uint8)
            m8[pad:pad + hpx, pad:pad + wpx] = (mask * 255).astype(np.uint8)
            dil = cv2.dilate(m8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(np.float32) / 255
            ring = np.clip(dil - m8.astype(np.float32) / 255, 0, 1) * st["bo"] * op
            patch[..., :3] = np.array(ring_col, np.float32)[None, None, :]
            patch[..., 3] = ring
        # content over ring
        inner = patch[pad:pad + hpx, pad:pad + wpx]
        ia = inner[..., 3]
        oa = ca + ia * (1 - ca)
        inner[..., :3] = (rgb * ca[..., None] + inner[..., :3] * (ia * (1 - ca))[..., None]) / np.maximum(oa, 1e-6)[..., None]
        inner[..., 3] = oa
        canvas = np.zeros((H, W, 4), np.uint8)
        left = int(round(st["x"] / 100 * W - pw / 2))
        top = int(round(st["y"] / 100 * H - ph / 2))
        sx0, sy0 = max(0, -left), max(0, -top)
        dx0, dy0 = max(0, left), max(0, top)
        cw_, ch_ = min(pw - sx0, W - dx0), min(ph - sy0, H - dy0)
        if cw_ > 0 and ch_ > 0:
            pc = patch[sy0:sy0 + ch_, sx0:sx0 + cw_]
            canvas[dy0:dy0 + ch_, dx0:dx0 + cw_] = np.dstack([np.clip(pc[..., :3], 0, 255), np.clip(pc[..., 3] * 255, 0, 255)]).astype(np.uint8)
        cv2.imwrite(os.path.join(outdir, f"f_{i:05d}.png"), canvas, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    src.close()
    return n
