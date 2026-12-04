"""Buoc 2: xoa chu bang ProPainter, chi thay pixel trong vung chu, giu nguyen do phan giai goc.

- DOC file nguon, KHONG BAO GIO ghi de / xoa file nguon.
- Ket qua ghi canh file goc voi duoi _no_text (neu truyen --out thi ghi vao do).
- Chi xoa chu "chen len video" (nam ngang, dung yen so voi khung hinh), giu chu in tren bao bi san pham.

Dung:  python inpaint.py --det work/abc.det.json --out ket_qua.mp4 [--max-frames N]
"""
import argparse, json, os, subprocess, sys, time

VSR = os.path.join(os.environ["TEXT_ENGINE"], "vsr")   # thu muc bo xoa chu (text_erase.py dat)
os.chdir(VSR)  # backend.config tao thu muc config/ o cwd
sys.path.insert(0, VSR)

import torch  # noqa: E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import scipy.ndimage  # noqa: E402
from PIL import Image  # noqa: E402

import backend.inpaint.propainter_inpaint as PP  # noqa: E402

# ----------------------------------------------------------------- tham so
MAX_ANGLE = 4.0          # do; chu chen thuong nam ngang. Chu tren vat the chuyen dong thi nghieng
MIN_SCORE = 0.45
PERSIST_HITS = 2         # phai xuat hien o it nhat 2 mau lan can voi IoU >= 0.5 (dung yen)
PERSIST_WINDOW = 3       # xet +-3 mau
PAD_FRAC = 0.007         # padding quanh chu theo chieu cao khung hinh
CONTEXT = 96             # px boi canh quanh vung lap
CHUNK = 80               # so frame moi lan chay ProPainter
OVERLAP = 10             # frame chong de tranh chop o moi noi chunk
MAX_CROP_PIXELS = 1000000  # uu tien chat luong; neu het VRAM se tu thu nho them
TEMPORAL_FRAMES = 4        # mask frame f = hop cac mau trong +-4 frame (bat duoc chu dang truot / mat mau)
FEATHER_SIGMA = 2.5        # lam mem vien cho chat ghep
EMOJI_LEFT = 0.6           # mo rong dau/cuoi moi dong chu (theo chieu cao dong) de bat emoji
EMOJI_RIGHT = 1.1
CRF = 14
# ffmpeg di kem VSR co libx264 (ban ffmpeg tren PATH thi khong co)
FFMPEG = os.path.join(VSR, "backend", "ffmpeg", "win_x64", "ffmpeg.exe")


def iou(a, b):
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0, ix1 - ix0), max(0, iy1 - iy0)
    inter = iw * ih
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def classify(det):
    """Giu lai cac hop chu 'overlay': nam ngang + dung yen qua nhieu mau."""
    samples = sorted(int(k) for k in det["dets"])
    boxes = {s: [b for b in det["dets"][str(s)] if b[5] >= MIN_SCORE] for s in samples}
    keep = {}
    for i, s in enumerate(samples):
        out = []
        for b in boxes[s]:
            a = b[4] % 180.0
            if a > 90:
                a -= 180.0
            if abs(a) > MAX_ANGLE:
                continue
            hits = 0
            bh = b[3] - b[1]
            bcx, bcy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            for j in range(i - PERSIST_WINDOW, i + PERSIST_WINDOW + 1):
                if j == i or j < 0 or j >= len(samples):
                    continue
                # chu chen thuong co hieu ung nhay/truot -> chap nhan di chuyen, chi can cung co chu
                for b2 in boxes[samples[j]]:
                    h2 = b2[3] - b2[1]
                    if abs(h2 - bh) <= 0.3 * max(bh, h2):
                        c2x, c2y = (b2[0] + b2[2]) / 2, (b2[1] + b2[3]) / 2
                        if abs(c2y - bcy) <= 0.15 * det["H"] and abs(c2x - bcx) <= 0.4 * det["W"]:
                            hits += 1
                            break
            if hits >= PERSIST_HITS:
                bb = list(b[:4])
                bw = bb[2] - bb[0]
                # Logo TikTok: dich "TikTok" hay duoc do rieng, bieu tuong not nhac ben trai co khi khong duoc do
                if 2.3 <= bw / max(bh, 1) <= 6 and bh < 0.045 * det["H"] and bcy < 0.4 * det["H"]:
                    bb[0] = max(0.0, bb[0] - 1.3 * bh)
                out.append(bb)
        keep[s] = out
    return samples, keep


def solid_box_mask(frame, grp, H, W):
    """Neu nhom chu nam tren hop nen mau dac (caption box), tra ve mask cua ca hop. Nguoc lai None."""
    x0, y0, x1, y1 = grp
    bw, bh = x1 - x0, y1 - y0
    P = 90
    cx0, cy0 = max(0, x0 - P), max(0, y0 - P)
    cx1, cy1 = min(W, x1 + P), min(H, y1 + P)
    crop = frame[cy0:cy1, cx0:cx1]
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.float32)
    # vong ngoai hop chu 4..9 px
    ring = np.zeros(crop.shape[:2], np.uint8)
    rx0, ry0, rx1, ry1 = x0 - cx0, y0 - cy0, x1 - cx0, y1 - cy0
    cv2.rectangle(ring, (rx0 - 9, ry0 - 9), (rx1 + 9, ry1 + 9), 1, -1)
    cv2.rectangle(ring, (rx0 - 4, ry0 - 4), (rx1 + 4, ry1 + 4), 0, -1)
    pts = lab[ring > 0]
    if len(pts) < 50:
        return None
    med = np.median(pts, axis=0)
    dist = np.linalg.norm(pts - med, axis=1)
    if np.percentile(dist, 80) > 9:      # vong ngoai khong dong nhat -> khong co hop nen
        return None
    # vung lien thong cung mau voi vong ngoai
    dmap = np.linalg.norm(lab - med, axis=2)
    same = (dmap < 14).astype(np.uint8)
    # lap lo chu ben trong
    cv2.rectangle(same, (rx0, ry0), (rx1, ry1), 1, -1)
    n, lbl, st, _ = cv2.connectedComponentsWithStats(same, connectivity=4)
    l = lbl[min(max(ry0 - 6, 0), same.shape[0] - 1), min(max((rx0 + rx1) // 2, 0), same.shape[1] - 1)]
    if l == 0:
        return None
    x, y, w, h, area = st[l]
    # hop kin: khong cham mep crop, kich thuoc hop ly so voi chu
    if x <= 1 or y <= 1 or x + w >= same.shape[1] - 1 or y + h >= same.shape[0] - 1:
        return None
    if w * h > 4.0 * bw * bh or w * h < bw * bh:
        return None
    comp = (lbl == l).astype(np.uint8)
    comp = cv2.morphologyEx(comp, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    comp = scipy.ndimage.binary_fill_holes(comp).astype(np.uint8)
    full = np.zeros((H, W), np.uint8)
    full[cy0:cy1, cx0:cx1] = comp
    return full


def group_boxes(boxes, gap):
    """Gop cac hop chu gan nhau thanh nhom (de tim hop nen chung)."""
    groups = []
    for b in boxes:
        b = list(b)
        merged = True
        while merged:
            merged = False
            for g in groups:
                if not (b[2] + gap < g[0] or g[2] + gap < b[0] or b[3] + gap < g[1] or g[3] + gap < b[1]):
                    b = [min(b[0], g[0]), min(b[1], g[1]), max(b[2], g[2]), max(b[3], g[3])]
                    groups.remove(g)
                    merged = True
                    break
        groups.append(b)
    return groups


def sample_mask(frame, boxes, H, W):
    m = np.zeros((H, W), np.uint8)
    if not boxes:
        return m
    pad = max(4, int(PAD_FRAC * H))
    for b in boxes:
        x0, y0, x1, y1 = [int(round(v)) for v in b]
        m[max(0, y0 - pad):min(H, y1 + pad), max(0, x0 - pad):min(W, x1 + pad)] = 1
    # Emoji / bieu tuong thuong dinh ngay sau dong chu (OCR khong do): mo rong 2 dau moi dong
    lines = []
    for b in sorted(boxes, key=lambda t: (t[1] + t[3]) / 2):
        cy, h = (b[1] + b[3]) / 2, b[3] - b[1]
        for ln in lines:
            if abs(ln["cy"] - cy) <= 0.6 * max(ln["h"], h):
                ln["x0"], ln["x1"] = min(ln["x0"], b[0]), max(ln["x1"], b[2])
                ln["y0"], ln["y1"] = min(ln["y0"], b[1]), max(ln["y1"], b[3])
                break
        else:
            lines.append(dict(cy=cy, h=h, x0=b[0], x1=b[2], y0=b[1], y1=b[3]))
    for ln in lines:
        h = ln["y1"] - ln["y0"]
        x0 = int(max(0, ln["x0"] - EMOJI_LEFT * h))
        x1 = int(min(W, ln["x1"] + EMOJI_RIGHT * h))
        m[max(0, int(ln["y0"]) - pad):min(H, int(ln["y1"]) + pad), x0:x1] = 1
    for g in group_boxes(boxes, gap=pad * 2):
        gi = [int(round(v)) for v in g]
        sm = solid_box_mask(frame, gi, H, W)
        if sm is not None:
            m |= sm
    return m


# --------------------------------------------------- ProPainter voi mask theo frame
_orig_read_mask = PP.read_mask


def _read_mask_list(mpath, length, size, flow_mask_dilates=8, mask_dilates=5):
    if isinstance(mpath, list):
        flow_masks, masks_dilated = [], []
        for mk in mpath:
            mk = mk.astype(np.uint8)
            fm = scipy.ndimage.binary_dilation(mk, iterations=flow_mask_dilates).astype(np.uint8) if flow_mask_dilates > 0 else mk
            md = scipy.ndimage.binary_dilation(mk, iterations=mask_dilates).astype(np.uint8) if mask_dilates > 0 else mk
            flow_masks.append(Image.fromarray(fm * 255))
            masks_dilated.append(Image.fromarray(md * 255))
        return flow_masks, masks_dilated
    return _orig_read_mask(mpath, length, size, flow_mask_dilates, mask_dilates)


PP.read_mask = _read_mask_list


def round8(lo, hi, limit):
    """Dua doan [lo,hi) ve do dai chia het cho 8, nam trong [0,limit)."""
    ln = hi - lo
    target = ln + (-ln) % 8
    if target > limit:
        target = limit - limit % 8
    extra = target - ln
    lo = max(0, lo - extra // 2)
    hi = lo + target
    if hi > limit:
        hi = limit
        lo = hi - target
    return lo, hi


def find_crops(union, H, W):
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (61, 61))
    d = cv2.dilate(union, k)
    n, _, st, _ = cv2.connectedComponentsWithStats(d, connectivity=8)
    crops = []
    for i in range(1, n):
        x, y, w, h, _a = st[i]
        x0, y0, x1, y1 = x + 30, y + 30, x + w - 30, y + h - 30   # bo phan dilate them
        x0, y0 = max(0, x0 - CONTEXT), max(0, y0 - CONTEXT)
        x1, y1 = min(W, x1 + CONTEXT), min(H, y1 + CONTEXT)
        x0, x1 = round8(x0, x1, W)
        y0, y1 = round8(y0, y1, H)
        crops.append((x0, y0, x1, y1))
    return crops


def run_crop(pp, frames, masks, crop):
    x0, y0, x1, y1 = crop
    w, h = x1 - x0, y1 - y0
    fr = [f[y0:y1, x0:x1] for f in frames]
    mk = [m[y0:y1, x0:x1] for m in masks]
    limit = MAX_CROP_PIXELS
    while True:
        scale = 1.0
        if w * h > limit:
            scale = (limit / float(w * h)) ** 0.5
            sw, sh = max(64, int(w * scale) // 8 * 8), max(64, int(h * scale) // 8 * 8)
            fr_s = [cv2.resize(f, (sw, sh), interpolation=cv2.INTER_AREA) for f in fr]
            mk_s = [cv2.resize(m, (sw, sh), interpolation=cv2.INTER_NEAREST) for m in mk]
        else:
            fr_s, mk_s = fr, mk
        try:
            comp = pp.inpaint(fr_s, mk_s)
            break
        except torch.OutOfMemoryError:
            # thieu VRAM: thu nho vung lap them roi thu lai (chi anh huong vung duoc lap)
            torch.cuda.empty_cache()
            limit = int(min(limit, w * h) * 0.65)
            print(f"  het VRAM, thu lai voi vung lap {limit} px", flush=True)
            if limit < 60000:
                raise
    if scale != 1.0:
        comp = [cv2.resize(c, (w, h), interpolation=cv2.INTER_CUBIC) for c in comp]
    return comp


class Encoder:
    def __init__(self, src, out, W, H, fps, crf=CRF):
        cmd = [FFMPEG, "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps}", "-i", "-",
               "-i", src,
               "-map", "0:v:0", "-map", "1:a?", "-c:a", "copy",
               "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", "-f", "mp4", out]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, fr):
        self.p.stdin.write(fr.tobytes())

    def close(self):
        self.p.stdin.close()
        return self.p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--det", required=True)
    ap.add_argument("--out", help="mac dinh: canh file goc, them _no_text")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--crf", type=int, default=CRF)
    ap.add_argument("--save-masks", help="thu muc luu mask de kiem tra")
    a = ap.parse_args()

    det = json.load(open(a.det, encoding="utf-8"))
    src = det["video"]
    W, H, fps, step = det["W"], det["H"], det["fps"], det["step"]
    n = det["n"] if not a.max_frames else min(det["n"], a.max_frames)
    out = a.out
    if not out:
        base, ext = os.path.splitext(src)
        out = base + "_no_text.mp4"
    if os.path.abspath(out).lower() == os.path.abspath(src).lower():
        sys.exit("Tu choi: dau ra trung file nguon.")
    if os.path.exists(out):
        sys.exit(f"Tu choi ghi de file da co: {out}")
    tmp = out + ".partial"

    samples, keep = classify(det)
    active = [s for s in samples if keep[s]]
    print(f"Mau co chu overlay: {len(active)}/{len(samples)}", flush=True)

    cap = cv2.VideoCapture(src)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    pp = PP.PropainterInpaint(dev, os.path.join(VSR, "backend", "models", "propainter"), sub_video_length=80, use_fp16=True)

    enc = Encoder(src, tmp, W, H, fps, a.crf)
    buf = {}        # idx -> frame goc
    next_read = 0

    def read_upto(end):
        nonlocal next_read
        while next_read < end:
            ok, fr = cap.read()
            if not ok:
                return False
            buf[next_read] = fr
            next_read += 1
        return True

    smask_cache = {}

    def get_smask(s):
        if s not in smask_cache:
            smask_cache[s] = sample_mask(buf[s], keep[s], H, W) if (s in keep and keep[s]) else None
        return smask_cache[s]

    def frame_mask(f):
        m = None
        for s in range(f - TEMPORAL_FRAMES, f + TEMPORAL_FRAMES + 1):
            if s in keep and keep[s] and s in buf:
                sm = get_smask(s)
                if sm is not None:
                    m = sm if m is None else (m | sm)
        return m if m is not None else np.zeros((H, W), np.uint8)

    t0 = time.time()
    s0 = 0
    while s0 < n:
        e0 = min(n, s0 + CHUNK)
        lo, hi = max(0, s0 - OVERLAP), min(n, e0 + OVERLAP)
        read_upto(hi + TEMPORAL_FRAMES + 1)      # doc them de lay mau lan can
        idxs = [i for i in range(lo, hi) if i in buf]
        masks = [frame_mask(i) for i in idxs]
        union = np.zeros((H, W), np.uint8)
        for m in masks:
            union |= m
        out_frames = {i: buf[i] for i in range(s0, e0) if i in buf}
        if union.any():
            frames = [buf[i] for i in idxs]
            for crop in find_crops(union, H, W):
                comp = run_crop(pp, frames, masks, crop)
                x0, y0, x1, y1 = crop
                dk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
                for k, i in enumerate(idxs):
                    if i < s0 or i >= e0:
                        continue
                    md = cv2.dilate(masks[k][y0:y1, x0:x1], dk)
                    if not md.any():
                        continue
                    if out_frames[i] is buf[i]:
                        out_frames[i] = buf[i].copy()
                    region = out_frames[i][y0:y1, x0:x1]
                    alpha = cv2.GaussianBlur(md.astype(np.float32), (0, 0), FEATHER_SIGMA)
                    alpha = np.clip(alpha * 1.15, 0, 1)[..., None]   # tam mask van phu kin 100%
                    blended = region.astype(np.float32) * (1 - alpha) + comp[k].astype(np.float32) * alpha
                    region[:] = np.clip(blended + 0.5, 0, 255).astype(np.uint8)
            if a.save_masks:
                os.makedirs(a.save_masks, exist_ok=True)
                for k, i in enumerate(idxs):
                    if i % 20 == 0 and masks[k].any():
                        cv2.imwrite(os.path.join(a.save_masks, f"mask_{i:05d}.png"), masks[k] * 255)
        for i in range(s0, e0):
            if i in out_frames:
                enc.write(out_frames[i])
        # giai phong bo nho
        margin = OVERLAP + TEMPORAL_FRAMES + 1
        for i in list(buf):
            if i < e0 - margin:
                del buf[i]
        for s in list(smask_cache):
            if s < e0 - margin:
                del smask_cache[s]
        s0 = e0
        el = time.time() - t0
        print(f"  {s0}/{n} frame  ({el:.0f}s)", flush=True)

    rc = enc.close()
    cap.release()
    if rc != 0:
        if os.path.exists(tmp):
            os.remove(tmp)
        sys.exit(f"ffmpeg loi ma {rc}")
    os.replace(tmp, out)
    print(f"XONG: {out}  ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
