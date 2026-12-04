"""Layer shape masks + border/shadow frames (used by server.render_segment).  Python mirror of shapePoly() in index.html."""
import math

import cv2
import numpy as np

SQUARE = {"circle", "hexagon", "diamond", "star", "heart", "triangle"}   # these crop the source to a centred square
_IMG = (".jpg", ".jpeg", ".png", ".webp")
_msz = {}


def media_size(p):
    if p not in _msz:
        w = h = 0
        try:
            if p.lower().endswith(_IMG):
                im = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
                h, w = im.shape[:2]
            else:
                cap = cv2.VideoCapture(p)
                w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                cap.release()
        except Exception:
            pass
        _msz[p] = (w or 1, h or 1)
    return _msz[p]


def _norm(raw):
    xs, ys = [p[0] for p in raw], [p[1] for p in raw]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return [((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y in raw]


def poly_norm(shape):
    if shape == "hexagon":
        return [(.25, .067), (.75, .067), (1, .5), (.75, .933), (.25, .933), (0, .5)]
    if shape == "diamond":
        return [(.5, 0), (1, .5), (.5, 1), (0, .5)]
    if shape == "triangle":
        return [(.5, 0), (1, 1), (0, 1)]
    if shape == "star":
        raw = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = .5 if i % 2 == 0 else .191
            raw.append((r * math.cos(a), r * math.sin(a)))
        return _norm(raw)
    if shape == "heart":
        raw = []
        for i in range(72):
            t = i * 2 * math.pi / 72
            raw.append((16 * math.sin(t) ** 3, -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))))
        return _norm(raw)
    return None


def shape_mask(shape, w, h, radius=18):
    """uint8 (h, w) alpha mask, 3x supersampled for smooth edges."""
    S = 3
    W, H = w * S, h * S
    m = np.zeros((H, W), np.uint8)
    if shape in ("circle", "oval"):
        cv2.ellipse(m, (W // 2, H // 2), (W // 2 - 1, H // 2 - 1), 0, 0, 360, 255, -1, cv2.LINE_AA)
    elif shape == "rounded":
        r = max(1, min(int(min(W, H) * float(radius) / 100), min(W, H) // 2))
        cv2.rectangle(m, (r, 0), (W - 1 - r, H - 1), 255, -1)
        cv2.rectangle(m, (0, r), (W - 1, H - 1 - r), 255, -1)
        for cx, cy in ((r, r), (W - 1 - r, r), (r, H - 1 - r), (W - 1 - r, H - 1 - r)):
            cv2.circle(m, (cx, cy), r, 255, -1, cv2.LINE_AA)
    elif poly_norm(shape):
        pts = np.array([(x * (W - 1), y * (H - 1)) for x, y in poly_norm(shape)], np.int32)
        cv2.fillPoly(m, [pts], 255, cv2.LINE_AA)
    else:
        m[:] = 255
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA)


def _rgb(hexs, default=(255, 255, 255)):
    try:
        s = hexs.lstrip("#")
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def frame_pad(bw, sb, sdx, sdy, sop):
    return int(bw) + (int(sb) * 2 + max(abs(int(sdx)), abs(int(sdy))) if sop > 0 else 0) + 2


def make_frame(mask, bw, bc, bo, bstyle, sb, sdx, sdy, sop, sc, pad):
    """RGBA uint8 canvas (h+2pad, w+2pad): drop shadow + border ring(s) around the shape; the shape itself stays transparent."""
    h, w = mask.shape
    m = np.zeros((h + 2 * pad, w + 2 * pad), np.uint8)
    m[pad:pad + h, pad:pad + w] = mask
    mf = m.astype(np.float32) / 255

    def dil(r):
        r = int(r)
        if r <= 0:
            return mf
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        return cv2.dilate(m, k).astype(np.float32) / 255

    rgb = np.zeros(m.shape + (3,), np.float32)
    alpha = np.zeros(m.shape, np.float32)

    def over(col, a):
        nonlocal rgb, alpha
        c = np.array(col, np.float32)[None, None, :] / 255
        oa = a + alpha * (1 - a)
        rgb = (c * a[..., None] + rgb * (alpha * (1 - a))[..., None]) / np.maximum(oa, 1e-6)[..., None]
        alpha = oa

    if sop > 0:
        sm = np.roll(dil(bw), (int(sdy), int(sdx)), (0, 1))
        if sb > 0:
            sm = cv2.GaussianBlur(sm, (0, 0), max(sb / 2, 0.3))
        over(_rgb(sc, (0, 0, 0)), np.clip(sm * sop, 0, 1))
    if bw > 0:
        col = _rgb(bc)
        if bstyle == "double" and bw >= 5:
            b1 = max(1, round(bw * .4))
            g = max(1, round(bw * .2))
            over(col, np.clip(dil(b1) - mf, 0, 1) * bo)
            over(col, np.clip(dil(bw) - dil(b1 + g), 0, 1) * bo)
        else:
            over(col, np.clip(dil(bw) - mf, 0, 1) * bo)
    out = np.dstack([np.clip(rgb * 255, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
    return out
