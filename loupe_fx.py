"""Optical Loupe / Magnifier Spotlight Effect for HV Studio (`slot["loupe"]`).

Dims and softly blurs the outer frame while zooming a crisp circular magnifying glass
onto real target details (lips, skin texture, product close-up) with sub-pixel float64 warpAffine,
matte black/custom bezel, glass specular highlight, optional handle, and Ease-Out-Expo entry/exit.
"""
import math
import subprocess

import cv2
import numpy as np

import smooth


def _hex_bgr(code, default=(20, 22, 26)):
    try:
        s = str(code or "").strip().lstrip("#")
        if len(s) == 3:
            s = "".join(c * 2 for c in s)
        return (int(s[4:6], 16), int(s[2:4], 16), int(s[0:2], 16))
    except Exception:
        return default


def normalize_loupe(raw):
    """Validate and normalize a slot['loupe'] dict; returns None if disabled."""
    if not isinstance(raw, dict) or raw.get("enabled") is False:
        return None
    if not any(k in raw for k in ("x", "y", "zoom", "radius", "enabled")):
        return None
    x = max(8.0, min(92.0, float(raw.get("x", 50.0))))
    y = max(8.0, min(92.0, float(raw.get("y", 52.0))))
    return {
        "x": x,
        "y": y,
        "lx": max(10.0, min(90.0, float(raw.get("lx", x)))),
        "ly": max(10.0, min(90.0, float(raw.get("ly", y)))),
        "radius": max(10.0, min(44.0, float(raw.get("radius", 24.0)))),
        "zoom": max(1.3, min(4.0, float(raw.get("zoom", 2.2)))),
        "dim": max(0.0, min(0.80, float(raw.get("dim", 0.48)))),
        "blur": max(0.0, min(24.0, float(raw.get("blur", 8.0)))),
        "ringColor": str(raw.get("ringColor") or "#111318")[:9],
        "ringWidth": max(2.0, min(28.0, float(raw.get("ringWidth", 11.0)))),
        "handle": bool(raw.get("handle", True)),
        "t0": max(0.0, float(raw.get("t0", 0.20))),
        "t1": None if raw.get("t1") in (None, "") else float(raw["t1"]),
        "animDur": max(0.10, min(1.2, float(raw.get("animDur", 0.34)))),
    }


def _build_lens_assets(w, h, r_px, ring_w, ring_bgr, handle=True):
    """Precompute anti-aliased lens alpha mask, bezel ring, glass specular highlight & handle on local square patch."""
    S = 2
    r_s = int(round(r_px * S))
    rw_s = max(2, int(round(ring_w * S)))
    sh_pad = int(round((ring_w * 2.5 + 22) * S))
    handle_ext = int(round(r_px * 0.78 * S)) if handle else 0
    size_s = r_s * 2 + sh_pad * 2 + handle_ext
    cx = r_s + sh_pad
    cy = r_s + sh_pad

    # 1) Crisp circular interior mask
    mask_s = np.zeros((size_s, size_s), dtype=np.uint8)
    cv2.circle(mask_s, (cx, cy), r_s, 255, -1, cv2.LINE_AA)

    # 2) Outer ring + subtle metallic inner highlight + optional matte handle (BGRA)
    chrome_s = np.zeros((size_s, size_s, 4), dtype=np.uint8)

    # Soft drop shadow under bezel + handle
    sh_s = np.zeros((size_s, size_s), dtype=np.uint8)
    cv2.circle(sh_s, (cx, cy + int(6 * S)), r_s + rw_s, 255, -1, cv2.LINE_AA)
    if handle:
        ang = math.radians(45)
        hx0 = int(round(cx + (r_s + rw_s * 0.6) * math.cos(ang)))
        hy0 = int(round(cy + (r_s + rw_s * 0.6) * math.sin(ang)))
        hx1 = int(round(cx + (r_s + rw_s + handle_ext * 0.82) * math.cos(ang)))
        hy1 = int(round(cy + (r_s + rw_s + handle_ext * 0.82) * math.sin(ang)))
        cv2.line(sh_s, (hx0, hy0 + int(6 * S)), (hx1, hy1 + int(6 * S)), 255, max(6, int(rw_s * 1.55)), cv2.LINE_AA)
    sh_s = cv2.GaussianBlur(sh_s, (0, 0), max(3.0, 12.0 * S))
    # Punch out the glass interior so drop shadow ONLY falls outside the lens (100% clear glass inside!)
    sh_s = sh_s.astype(np.float32) * (1.0 - mask_s.astype(np.float32) / 255.0)
    chrome_s[..., 3] = np.clip(sh_s * 0.58, 0, 255).astype(np.uint8)

    # Handle (drawn behind outer bezel)
    if handle:
        ang = math.radians(45)
        hx0 = int(round(cx + (r_s + rw_s * 0.5) * math.cos(ang)))
        hy0 = int(round(cy + (r_s + rw_s * 0.5) * math.sin(ang)))
        hx1 = int(round(cx + (r_s + rw_s + handle_ext * 0.82) * math.cos(ang)))
        hy1 = int(round(cy + (r_s + rw_s + handle_ext * 0.82) * math.sin(ang)))
        # Metallic collar + matte handle body
        h_layer = np.zeros((size_s, size_s, 4), dtype=np.uint8)
        cv2.line(h_layer, (hx0, hy0), (hx1, hy1), (*ring_bgr, 255), max(6, int(rw_s * 1.55)), cv2.LINE_AA)
        # Subtle specular highlight stripe along upper edge of handle (keep opaque alpha=255!)
        off = max(2, int(rw_s * 0.3))
        hi_bgr = tuple(min(255, int(c * 0.72 + 72)) for c in ring_bgr)
        cv2.line(h_layer, (hx0 + off, hy0 - off), (hx1 + off, hy1 - off), (*hi_bgr, 255), max(2, int(rw_s * 0.25)), cv2.LINE_AA)
        ha = h_layer[..., 3:4].astype(np.float32) / 255.0
        ca = chrome_s[..., 3:4].astype(np.float32) / 255.0
        oa = ha + ca * (1.0 - ha)
        chrome_s[..., :3] = np.clip((h_layer[..., :3] * ha + chrome_s[..., :3] * ca * (1.0 - ha)) / np.maximum(oa, 1e-5), 0, 255).astype(np.uint8)
        chrome_s[..., 3:4] = np.clip(oa * 255.0, 0, 255).astype(np.uint8)

    # Outer bezel ring
    ring_l = np.zeros((size_s, size_s, 4), dtype=np.uint8)
    cv2.circle(ring_l, (cx, cy), r_s + rw_s // 2, (*ring_bgr, 255), rw_s, cv2.LINE_AA)
    # Crisp thin outer metallic hairline + inner optical glass bevel
    cv2.circle(ring_l, (cx, cy), r_s + rw_s - max(1, S), (255, 255, 255, 90), max(1, S), cv2.LINE_AA)
    cv2.circle(ring_l, (cx, cy), r_s + max(1, S // 2), (255, 255, 255, 130), max(1, S), cv2.LINE_AA)
    # Optical glass specular crescent on upper-left quadrant
    cv2.ellipse(ring_l, (cx, cy), (int(r_s * 0.88), int(r_s * 0.88)), 0, 200, 252, (255, 255, 255, 78), max(2, int(rw_s * 0.45)), cv2.LINE_AA)

    ra = ring_l[..., 3:4].astype(np.float32) / 255.0
    ca = chrome_s[..., 3:4].astype(np.float32) / 255.0
    oa = ra + ca * (1.0 - ra)
    chrome_s[..., :3] = np.clip((ring_l[..., :3] * ra + chrome_s[..., :3] * ca * (1.0 - ra)) / np.maximum(oa, 1e-5), 0, 255).astype(np.uint8)
    chrome_s[..., 3:4] = np.clip(oa * 255.0, 0, 255).astype(np.uint8)

    # Downsample 2x for razor-sharp anti-aliasing
    size = size_s // S
    mask = cv2.resize(mask_s, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    chrome = cv2.resize(chrome_s, (size, size), interpolation=cv2.INTER_AREA)
    return mask, chrome, cx // S, cy // S


def apply_loupe_frame(bgr, cfg, progress, assets_cache=None):
    """Apply optical magnifier + background dim/blur onto a single BGR frame at progress u ∈ [0, 1]."""
    u = max(0.0, min(1.0, float(progress)))
    if u <= 0.002:
        return bgr
    h, w = bgr.shape[:2]
    px = w / 1080.0
    r_full = w * cfg["radius"] / 100.0
    r_cur = max(12.0, r_full * (0.58 + 0.42 * u))
    zoom_cur = 1.0 + (cfg["zoom"] - 1.0) * u
    dim_cur = cfg["dim"] * u
    blur_cur = cfg["blur"] * px * u

    # 1) Dim & soften outer background smoothly
    bg = bgr
    if blur_cur > 0.6:
        small = cv2.resize(bgr, (max(2, w // 3), max(2, h // 3)), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), max(0.6, blur_cur * 0.45))
        bg = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    if dim_cur > 0.01:
        bg = np.clip(bg.astype(np.float32) * (1.0 - dim_cur), 0, 255).astype(np.uint8)
    else:
        bg = bg.copy()

    # 2) Sub-pixel magnified sample around target (sx, sy), placed at lens center (lx, ly)
    sx = w * cfg["x"] / 100.0
    sy = h * cfg["y"] / 100.0
    lx = w * cfg["lx"] / 100.0
    ly = h * cfg["ly"] / 100.0
    ring_w = max(2.0, cfg["ringWidth"] * px)
    ring_bgr = _hex_bgr(cfg["ringColor"])

    # Quantize r_cur slightly during hold for instant cache hits
    r_key = (int(round(r_cur)), round(ring_w, 1), ring_bgr, cfg["handle"])
    if assets_cache is not None and r_key in assets_cache:
        mask, chrome, acx, acy = assets_cache[r_key]
    else:
        mask, chrome, acx, acy = _build_lens_assets(w, h, r_cur, ring_w, ring_bgr, cfg["handle"])
        if assets_cache is not None:
            if len(assets_cache) > 24:
                assets_cache.clear()
            assets_cache[r_key] = (mask, chrome, acx, acy)

    psz = mask.shape[0]
    # Sub-pixel affine transform mapping source point (sx, sy) -> patch center (acx, acy) at zoom_cur!
    tx = acx - sx * zoom_cur
    ty = acy - sy * zoom_cur
    mat = np.array([[zoom_cur, 0.0, tx], [0.0, zoom_cur, ty]], dtype=np.float64)
    mag_patch = cv2.warpAffine(bgr, mat, (psz, psz), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    # Optional subtle leader ring + line if lens is offset from target
    if math.hypot(lx - sx, ly - sy) > r_cur * 0.45:
        cv2.circle(bg, (int(round(sx)), int(round(sy))), max(4, int(round(10 * px))), (255, 255, 255), max(2, int(round(2.5 * px))), cv2.LINE_AA)
        cv2.line(bg, (int(round(sx)), int(round(sy))), (int(round(lx)), int(round(ly))), (255, 255, 255), max(2, int(round(2.2 * px))), cv2.LINE_AA)

    # 3) Composite magnified circle + chrome bezel onto bg
    x0 = int(round(lx - acx))
    y0 = int(round(ly - acy))
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0 = max(0, x0), max(0, y0)
    cw = min(psz - sx0, w - dx0)
    ch = min(psz - sy0, h - dy0)
    if cw > 0 and ch > 0:
        roi = bg[dy0:dy0 + ch, dx0:dx0 + cw].astype(np.float32)
        m_crop = mask[sy0:sy0 + ch, sx0:sx0 + cw][..., None] * u
        mp_crop = mag_patch[sy0:sy0 + ch, sx0:sx0 + cw].astype(np.float32)
        comp = mp_crop * m_crop + roi * (1.0 - m_crop)

        ch_crop = chrome[sy0:sy0 + ch, sx0:sx0 + cw]
        ca = (ch_crop[..., 3:4].astype(np.float32) / 255.0) * u
        comp = ch_crop[..., :3].astype(np.float32) * ca + comp * (1.0 - ca)
        bg[dy0:dy0 + ch, dx0:dx0 + cw] = np.clip(comp, 0, 255).astype(np.uint8)
    return bg


def render_loupe_clip(inputs, chain, width, height, fps, total, count, out, loupe_cfg, head_sec=0.0):
    """Apply optical Loupe Spotlight across decoded segment frames, returning lossless MKV path."""
    cfg = normalize_loupe(loupe_cfg)
    if not cfg:
        raise ValueError("Cấu hình kính lúp không hợp lệ.")
    dur = max(0.15, total / max(1, fps))
    t0 = cfg["t0"] + head_sec
    t1 = (cfg["t1"] + head_sec) if cfg["t1"] is not None else dur
    t1 = min(dur, max(t0 + 0.15, t1))
    in_dur = min((t1 - t0) * 0.45, cfg["animDur"])
    out_dur = min((t1 - t0) * 0.35, 0.24)

    decode = ["ffmpeg", "-v", "error"] + inputs + [
        "-an", "-vf", ",".join(chain + ["format=bgr24"]), "-r", str(fps), "-frames:v", str(count),
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    encode = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}",
              "-r", str(fps), "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", out]
    reader = subprocess.Popen(decode, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    writer = subprocess.Popen(encode, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = width * height * 3
    dt = 1.0 / max(1, fps)
    cache = {}
    last = None
    try:
        for k in range(count):
            data = reader.stdout.read(size)
            if len(data) == size:
                last = np.frombuffer(data, np.uint8).reshape(height, width, 3)
            if last is None:
                raise RuntimeError("Không giải mã được cảnh để vẽ kính lúp.")
            t = k * dt
            if t < t0 or t >= t1:
                u = 0.0
            elif t < t0 + in_dur:
                u = smooth.ease((t - t0) / max(1e-6, in_dur), "expo")
            elif t > t1 - out_dur:
                u = 1.0 - smooth.ease((t - (t1 - out_dur)) / max(1e-6, out_dur), "in")
            else:
                u = 1.0
            frame = apply_loupe_frame(last, cfg, u, assets_cache=cache) if u > 0.002 else last
            writer.stdin.write(frame.tobytes())
    finally:
        reader.stdout.close()
        reader.kill()
        reader.wait()
        writer.stdin.close()
        code = writer.wait()
    if code != 0:
        raise RuntimeError("Không ghi được cảnh kính lúp.")
    return out
