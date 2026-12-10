"""Keyframed layers ("EFFECT mode"): evaluate keyframes + draw every frame with sub-pixel precision,
drop shadows, and velocity-driven motion blur to an RGBA PNG sequence that ffmpeg overlays.
Easing/interpolation mirror evalLayer() in index.html so the in-browser preview and the render agree."""
import math
import os

import cv2
import numpy as np

import motion_fx
import shapes
import smooth

FXP = ("x", "y", "w", "ar", "radius", "cz", "cx", "cy", "opacity", "bw", "bo")


def _back(t):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


EASE = {
    "linear": lambda t: t,
    "out": lambda t: 1 - (1 - t) ** 3,
    "in": lambda t: t ** 3,
    "inout": lambda t: 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2,
    "expo": lambda t: smooth.ease(t, "expo"),
    "inout_expo": lambda t: smooth.ease(t, "inout_expo"),
    "back": _back,
}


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


def _subpixel_crop_resize(src_frame, wpx, hpx, cz, cx_pct, cy_pct):
    """Extract and resize crop window with float64 sub-pixel warpAffine (eliminates slow-zoom pixel jitter)."""
    sh, sw = src_frame.shape[:2]
    a = wpx / max(1.0, float(hpx))
    cw0, ch0 = (sh * a, float(sh)) if sw / max(1.0, float(sh)) > a else (float(sw), sw / max(1e-6, a))
    cz = max(1.0, float(cz))
    cw, ch = max(2.0, cw0 / cz), max(2.0, ch0 / cz)
    x0 = (sw - cw) * min(100.0, max(0.0, float(cx_pct))) / 100.0
    y0 = (sh - ch) * min(100.0, max(0.0, float(cy_pct))) / 100.0
    sx = wpx / cw
    sy = hpx / ch
    mat = np.array([[sx, 0.0, -x0 * sx], [0.0, sy, -y0 * sy]], dtype=np.float64)
    flag = cv2.INTER_AREA if (sx < 0.85 or sy < 0.85) else cv2.INTER_CUBIC
    return cv2.warpAffine(src_frame, mat, (wpx, hpx), flags=flag, borderMode=cv2.BORDER_REPLICATE)


def render_frames(L, outdir, W, H, fps, t0, t1, sw=None, sh=None):
    """Write f_00000.png … for slot-relative time t0..t1 with sub-pixel placement, shadows & motion blur."""
    lc = L.get("clip") or {}
    src = _Src(lc["path"], float(lc.get("in", 0)))
    base = base_state(L, src.w, src.h)
    px = W / 1080.0
    n = max(1, math.ceil((t1 - t0) * fps - 1e-6))
    os.makedirs(outdir, exist_ok=True)
    mcache = {}
    ring_col = shapes._rgb(L.get("bc", "#ffffff"))[::-1]   # BGR
    sh_col = shapes._rgb(L.get("sc", "#000000"))[::-1]
    sb = max(0.0, float(L.get("sb", 0)) * px)
    sdx = float(L.get("sdx", 0)) * px
    sdy = float(L.get("sdy", 0)) * px
    sop = max(0.0, min(1.0, float(L.get("sop", 0))))
    use_blur = bool(L.get("motionBlur", True))

    states = [eval_layer(L, t0 + i / fps, base) for i in range(n)]
    for i, st in enumerate(states):
        t = t0 + i / fps
        fw = max(2.0, st["w"] / 100.0 * W)
        fh = max(2.0, fw * st["ar"])
        wpx = max(2, int(math.ceil(fw)))
        hpx = max(2, int(math.ceil(fh)))
        radius = round(min(50, max(0, st["radius"])), 1)
        shape = L.get("shape") or ("rounded" if radius > 0 else "rect")
        mask_shape = shape if shape in shapes.SQUARE or shape == "oval" else ("rounded" if radius > 0 else "rect")
        key = (wpx, hpx, mask_shape, radius)
        if key not in mcache:
            if len(mcache) > 48:
                mcache.clear()
            mcache[key] = shapes.shape_mask(mask_shape, wpx, hpx, radius)
        mask = mcache[key].astype(np.float32) / 255.0

        raw_frame = src.frame(t - t0)
        frame = _subpixel_crop_resize(raw_frame, wpx, hpx, st["cz"], st["cx"], st["cy"]).astype(np.float32)
        rgb = frame[..., :3]
        op = min(1.0, max(0.0, st["opacity"]))
        ca = mask * op
        if frame.shape[2] == 4:
            ca *= frame[..., 3] / 255.0

        r = int(round(st["bw"] * px)) if st["bo"] > 0.01 else 0
        spad = int(math.ceil(sb * 2.2 + max(abs(sdx), abs(sdy)))) if sop > 0.01 else 0
        pad = max(r, spad, 0)
        ph, pw = hpx + 2 * pad, wpx + 2 * pad
        patch = np.zeros((ph, pw, 4), np.float32)

        # Optional drop shadow under the layer
        if sop > 0.01:
            sh_m = np.zeros((ph, pw), np.float32)
            sh_m[pad:pad + hpx, pad:pad + wpx] = mask
            if abs(sdx) > 0.1 or abs(sdy) > 0.1:
                m_shift = np.array([[1.0, 0.0, sdx], [0.0, 1.0, sdy]], dtype=np.float64)
                sh_m = cv2.warpAffine(sh_m, m_shift, (pw, ph), flags=cv2.INTER_LINEAR, borderValue=0)
            if sb > 0.5:
                sh_m = cv2.GaussianBlur(sh_m, (0, 0), sb)
            sa = np.clip(sh_m * sop * op, 0.0, 1.0)
            patch[..., :3] = np.array(sh_col, np.float32)[None, None, :]
            patch[..., 3] = sa

        # Optional border ring over shadow
        if r > 0:
            m8 = np.zeros((ph, pw), np.uint8)
            m8[pad:pad + hpx, pad:pad + wpx] = (mask * 255).astype(np.uint8)
            dil = cv2.dilate(m8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(np.float32) / 255.0
            ring = np.clip(dil - m8.astype(np.float32) / 255.0, 0.0, 1.0) * st["bo"] * op
            oa = ring + patch[..., 3] * (1.0 - ring)
            patch[..., :3] = (np.array(ring_col, np.float32)[None, None, :] * ring[..., None] +
                              patch[..., :3] * (patch[..., 3] * (1.0 - ring))[..., None]) / np.maximum(oa, 1e-6)[..., None]
            patch[..., 3] = oa

        # Content over shadow + ring
        inner = patch[pad:pad + hpx, pad:pad + wpx]
        ia = inner[..., 3]
        oa = ca + ia * (1.0 - ca)
        inner[..., :3] = (rgb * ca[..., None] + inner[..., :3] * (ia * (1.0 - ca))[..., None]) / np.maximum(oa, 1e-6)[..., None]
        inner[..., 3] = oa

        patch_u8 = np.dstack([np.clip(patch[..., :3], 0, 255), np.clip(patch[..., 3] * 255.0, 0, 255)]).astype(np.uint8)

        # Sub-pixel placement + velocity-driven directional motion blur!
        cx_dst = st["x"] / 100.0 * W
        cy_dst = st["y"] / 100.0 * H
        vx = vy = 0.0
        if use_blur and n > 1:
            if i < n - 1:
                vx = (states[i + 1]["x"] - st["x"]) / 100.0 * W
                vy = (states[i + 1]["y"] - st["y"]) / 100.0 * H
            else:
                vx = (st["x"] - states[i - 1]["x"]) / 100.0 * W
                vy = (st["y"] - states[i - 1]["y"]) / 100.0 * H
        sub_scale = fw / max(1.0, float(wpx))
        canvas = motion_fx.warp_rgba_subpixel(patch_u8, W, H, cx_dst, cy_dst, scale=sub_scale, alpha=1.0, vx=vx, vy=vy)
        cv2.imwrite(os.path.join(outdir, f"f_{i:05d}.png"), canvas, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    src.close()
    return n
