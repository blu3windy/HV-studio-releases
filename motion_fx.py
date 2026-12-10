"""Sub-pixel motion, easing curves & shutter motion blur for HV Studio overlays (text, graphics, layers).

Replaces linear integer-snapped FFmpeg animations (`trunc(.../2)*2`) with crisp float64 affine transforms,
CapCut/AE easing curves (Ease-Out-Expo, Ease-Out-Back, Spring), and velocity-driven directional/radial blur.
Only renders the short entrance/exit frames (~6-12 frames each) so render speed stays fast.
"""
import math
import os

import cv2
import numpy as np

import smooth

SMOOTH_ANIMS = {"fade", "slide", "drop", "slideLeft", "slideRight", "pop", "bounce", "zoomBlur"}
SMOOTH_EXITS = {"fade", "slideDown", "popOut", "zoomOut"}


def directional_blur(img, dx, dy, strength=0.65):
    """Apply fast 1D directional motion blur along vector (dx, dy) in pixels (works on BGR or BGRA)."""
    dist = math.hypot(dx, dy) * strength
    if dist < 1.2:
        return img
    k = min(31, max(3, int(round(dist)) | 1))
    kernel = np.zeros((k, k), dtype=np.float32)
    c = (k - 1) / 2.0
    ang = math.atan2(dy, dx)
    ca, sa = math.cos(ang), math.sin(ang)
    steps = k * 2
    for i in range(steps + 1):
        t = (i / steps - 0.5) * (k - 1)
        x = int(round(c + ca * t))
        y = int(round(c + sa * t))
        if 0 <= x < k and 0 <= y < k:
            kernel[y, x] += 1.0
    s = kernel.sum()
    if s <= 0:
        return img
    kernel /= s
    return cv2.filter2D(img, -1, kernel, borderType=cv2.BORDER_CONSTANT)


def radial_zoom_blur(bgr, strength, samples=7):
    """True multi-sample progressive radial zoom blur (zero 2-frame double-ghosting)."""
    strength = max(0.0, min(0.45, float(strength)))
    if strength < 0.008:
        return bgr
    h, w = bgr.shape[:2]
    cx, cy = (w - 1) * 0.5, (h - 1) * 0.5
    acc = np.zeros((h, w, 3), dtype=np.float32)
    wsum = 0.0
    for i in range(samples):
        f = i / max(1, samples - 1)   # 0..1
        wt = 1.0 - 0.45 * abs(f - 0.5) * 2.0
        sc = 1.0 + strength * (f - 0.35)
        tx, ty = cx * (1.0 - sc), cy * (1.0 - sc)
        mat = np.array([[sc, 0.0, tx], [0.0, sc, ty]], dtype=np.float64)
        warped = cv2.warpAffine(bgr, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        acc += warped.astype(np.float32) * wt
        wsum += wt
    return np.clip(acc / max(1e-6, wsum), 0, 255).astype(np.uint8)


def _anim_pose(anim, u, W, H):
    """Return (dx_px, dy_px, scale, alpha, blur_sigma) for normalized progress u in [0, 1]."""
    u = max(0.0, min(1.0, float(u)))
    if anim == "fade":
        return 0.0, 0.0, 1.0, smooth.ease(u, "out"), 0.0
    if anim == "slide":
        e = smooth.ease(u, "expo")
        return 0.0, (1.0 - e) * (H * 0.048), 1.0, min(1.0, u * 2.6), 0.0
    if anim == "drop":
        e = smooth.ease(u, "expo")
        return 0.0, -(1.0 - e) * (H * 0.048), 1.0, min(1.0, u * 2.6), 0.0
    if anim == "slideLeft":
        e = smooth.ease(u, "expo")
        return (1.0 - e) * (W * 0.14), 0.0, 1.0, min(1.0, u * 2.8), 0.0
    if anim == "slideRight":
        e = smooth.ease(u, "expo")
        return -(1.0 - e) * (W * 0.14), 0.0, 1.0, min(1.0, u * 2.8), 0.0
    if anim == "pop":
        e = smooth.ease(u, "back")
        sc = max(0.08, 0.64 + 0.36 * e)
        return 0.0, (1.0 - min(1.0, e)) * (H * 0.012), sc, min(1.0, u * 3.0), max(0.0, (1.0 - u * 2.2) * 2.2)
    if anim == "bounce":
        # Smooth damped spring (overshoot 1.09 -> 0.975 -> 1.00)
        if u >= 1.0:
            sc = 1.0
        else:
            sc = 1.0 - 0.48 * math.exp(-5.4 * u) * math.cos(2.35 * math.pi * u)
        return 0.0, 0.0, max(0.1, sc), min(1.0, u * 3.2), max(0.0, (1.0 - u * 2.4) * 2.5)
    if anim == "zoomBlur":
        e = smooth.ease(u, "expo")
        sc = 1.24 - 0.24 * e
        blur = (1.0 - e) * 7.5
        return 0.0, 0.0, sc, smooth.ease(min(1.0, u * 1.8), "out"), blur
    return 0.0, 0.0, 1.0, 1.0, 0.0


def _exit_pose(exit_kind, u, W, H):
    """Return (dx_px, dy_px, scale, alpha, blur_sigma) for exit progress u in [0, 1] (0=visible, 1=gone)."""
    u = max(0.0, min(1.0, float(u)))
    e = smooth.ease(u, "in")
    if exit_kind == "fade":
        return 0.0, 0.0, 1.0, 1.0 - smooth.ease(u, "out"), 0.0
    if exit_kind == "slideDown":
        return 0.0, e * (H * 0.042), 1.0, max(0.0, 1.0 - u * 1.25), 0.0
    if exit_kind == "popOut":
        return 0.0, 0.0, max(0.1, 1.0 - 0.28 * e), max(0.0, 1.0 - u * 1.25), e * 2.0
    if exit_kind == "zoomOut":
        return 0.0, 0.0, 1.0 + 0.18 * e, max(0.0, 1.0 - u * 1.2), e * 5.0
    return 0.0, 0.0, 1.0, 1.0, 0.0


def warp_rgba_subpixel(src_bgra, out_w, out_h, cx, cy, scale=1.0, alpha=1.0, blur_sigma=0.0, vx=0.0, vy=0.0):
    """Place src_bgra (with premultiplied-safe alpha) centered at float (cx, cy) with sub-pixel precision + motion blur."""
    sh, sw = src_bgra.shape[:2]
    # Premultiply BGR by alpha before filtering/warping to avoid dark edge fringes!
    a = src_bgra[..., 3:4].astype(np.float32) / 255.0
    premul = np.empty((sh, sw, 4), dtype=np.float32)
    premul[..., :3] = src_bgra[..., :3].astype(np.float32) * a
    premul[..., 3:4] = a * 255.0

    # Pad slightly if blurring so glow/blur isn't clipped at bbox edge
    pad = int(math.ceil(max(blur_sigma * 2.5, math.hypot(vx, vy) * 0.55))) + 2
    if pad > 2:
        premul = cv2.copyMakeBorder(premul, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        sh, sw = premul.shape[:2]

    if blur_sigma > 0.35:
        premul = cv2.GaussianBlur(premul, (0, 0), blur_sigma, borderType=cv2.BORDER_CONSTANT)
    if math.hypot(vx, vy) > 2.2:
        premul = directional_blur(premul, vx, vy, strength=0.52)

    sc = max(0.05, float(scale))
    tx = float(cx) - (sw * 0.5) * sc
    ty = float(cy) - (sh * 0.5) * sc
    mat = np.array([[sc, 0.0, tx], [0.0, sc, ty]], dtype=np.float64)
    warped = cv2.warpAffine(premul, mat, (out_w, out_h), flags=cv2.INTER_CUBIC,
                            borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    wa = np.clip(warped[..., 3:4], 0.0, 255.0)
    mask = wa > 0.5
    out = np.zeros((out_h, out_w, 4), dtype=np.uint8)
    rgb = np.zeros((out_h, out_w, 3), dtype=np.float32)
    np.divide(warped[..., :3], np.maximum(wa / 255.0, 1e-4), out=rgb, where=mask)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(wa[..., 0] * max(0.0, min(1.0, float(alpha))), 0, 255).astype(np.uint8)
    return out


def render_overlay_transition(png_path, outdir, W, H, fps, anim, span, mode="in", motion_blur=True):
    """Render an RGBA PNG's smooth sub-pixel entrance or exit into tight cropped frames.

    Returns (frame_pattern, box_x, box_y, frame_count) — tightly cropped to the animation bounding box
    so FFmpeg compositing stays blazing fast even at 1080x1920!
    """
    src = cv2.imdecode(np.fromfile(png_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if src is None:
        return None
    if src.ndim == 2:
        src = cv2.cvtColor(src, cv2.COLOR_GRAY2BGRA)
    elif src.shape[2] == 3:
        src = cv2.cvtColor(src, cv2.COLOR_BGR2BGRA)

    sh, sw = src.shape[:2]
    n = max(2, int(round(max(0.06, float(span)) * fps)))
    pose_fn = _anim_pose if mode == "in" else _exit_pose

    poses = [pose_fn(anim, i / max(1, n - 1), W, H) for i in range(n)]
    max_sc = max(p[2] for p in poses)
    max_dx = max(abs(p[0]) for p in poses)
    max_dy = max(abs(p[1]) for p in poses)
    max_blur = max(p[4] for p in poses)

    # Tight padded canvas centered on overlay's resting center
    pad_x = int(math.ceil(max_dx + sw * max(0.0, max_sc - 1.0) * 0.55 + max_blur * 3.0 + 24))
    pad_y = int(math.ceil(max_dy + sh * max(0.0, max_sc - 1.0) * 0.55 + max_blur * 3.0 + 24))
    cw = min(W, sw + pad_x * 2)
    ch = min(H, sh + pad_y * 2)
    cw = max(2, cw + (cw % 2))
    ch = max(2, ch + (ch % 2))
    cx0, cy0 = cw * 0.5, ch * 0.5

    os.makedirs(outdir, exist_ok=True)
    for i, (dx, dy, sc, al, bl) in enumerate(poses):
        vx = vy = 0.0
        if motion_blur and i < n - 1:
            ndx, ndy = poses[i + 1][0], poses[i + 1][1]
            vx, vy = (ndx - dx), (ndy - dy)
        elif motion_blur and i > 0:
            pdx, pdy = poses[i - 1][0], poses[i - 1][1]
            vx, vy = (dx - pdx), (dy - pdy)
        frame = warp_rgba_subpixel(src, cw, ch, cx0 + dx, cy0 + dy, scale=sc, alpha=al,
                                   blur_sigma=bl, vx=vx, vy=vy)
        cv2.imwrite(os.path.join(outdir, f"f_{i:04d}.png"), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])

    return os.path.join(outdir, "f_%04d.png"), cw, ch, n
