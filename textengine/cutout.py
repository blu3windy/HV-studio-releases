"""Tách người khỏi nền (video hoặc ảnh) chất lượng studio cho HV Studio.

Ưu tiên tự động theo chất lượng cao nhất có sẵn trên máy:
  1. RobustVideoMatting ResNet50 (rvm_resnet50_fp32.onnx) — nhớ ngữ cảnh theo chuỗi khung hình, giữ sợi tóc/ngón tay sắc nét,
     tự khử ám màu nền ở viền (fgr + pha).
  2. RobustVideoMatting MobileNetV3 (rvm_mobilenetv3_fp32.onnx) — nhanh gấp ~3.5 lần trên CPU, vẫn giữ chuỗi khung hình.
  3. u2net_human_seg.onnx — dự phòng tương thích cho máy chỉ có bản cũ.

Cộng thêm hậu kỳ VFX:
  - Lọc đảo nền rời (bỏ lá cây / góc ghế tách rời khỏi người, giữ nguyên tóc tơ quanh viền).
  - Khử ám màu & kéo màu nền trước ra vùng trong suốt (color bleed) để nén WebM yuva420p và phóng to/thu nhỏ không bị viền halo.
  - Vùng giữ nguyên (protect zone) cho sản phẩm cầm tay (tuýp kem, hộp).

Video ra WebM VP9 có kênh trong suốt (Chrome phát được, Studio chồng làm lớp trên cùng), giữ tiếng gốc. Ảnh ra PNG trong suốt.
Chỉ đọc file nguồn. In tiến độ "TACH i/n"; xong in "XONG".
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

MODEL_NAME = "u2net_human_seg.onnx"
RVM_PRO = "rvm_resnet50_fp32.onnx"
RVM_FAST = "rvm_mobilenetv3_fp32.onnx"
SIDE = 320                 # cỡ ảnh mô hình u2net cũ
MAX_LONG = 1920            # video ra tối đa 1080x1920
MAX_IMAGE = 2400
MEAN, STD = np.array([.485, .456, .406], np.float32), np.array([.229, .224, .225], np.float32)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _model_dirs():
    """Các thư mục tìm mô hình tách nền (ưu tiên biến môi trường, thư mục app, runtime, TOOLS/matting, cache)."""
    here = Path(__file__).resolve().parent.parent
    dirs = [
        here / "models",
        here.parent / "runtime" / "models",
    ]
    # Kiểm tra kho TOOLS/matting cạnh PROJECTS (hoặc studio_paths.ROOT)
    try:
        sp = here / "studio_paths.json"
        if sp.is_file():
            root = json.loads(sp.read_text(encoding="utf-8")).get("root")
            if root:
                dirs.append(Path(root) / "TOOLS" / "matting")
    except Exception:
        pass
    for ancestor in (here.parent.parent, here.parent.parent.parent):
        cand = ancestor / "TOOLS" / "matting"
        if cand not in dirs:
            dirs.append(cand)
    dirs += [
        Path.home() / ".cache" / "hyperframes" / "background-removal" / "models",
        Path.home() / ".u2net",
    ]
    return dirs


def _find_file(filename):
    for d in _model_dirs():
        p = d / filename
        if p.is_file():
            return p
    return None


def model_info(prefer="auto"):
    """Trả (kind, path, label) cho mô hình tốt nhất hiện có, hoặc (None, None, '') nếu thiếu.
    kind: 'rvm-pro' | 'rvm-fast' | 'u2net'
    """
    env_override = os.environ.get("CLONE_STUDIO_BG_MODEL")
    if env_override and Path(env_override).is_file():
        p = Path(env_override)
        low = p.name.lower()
        if "rvm" in low and "resnet50" in low:
            return ("rvm-pro", p, "RVM Pro (ResNet50)")
        if "rvm" in low:
            return ("rvm-fast", p, "RVM Fast (MobileNetV3)")
        return ("u2net", p, "U2Net Human")

    order = {
        "pro": [("rvm-pro", RVM_PRO, "RVM Pro (ResNet50)"), ("rvm-fast", RVM_FAST, "RVM Fast (MobileNetV3)"), ("u2net", MODEL_NAME, "U2Net Human")],
        "rvm-pro": [("rvm-pro", RVM_PRO, "RVM Pro (ResNet50)")],
        "fast": [("rvm-fast", RVM_FAST, "RVM Fast (MobileNetV3)"), ("rvm-pro", RVM_PRO, "RVM Pro (ResNet50)"), ("u2net", MODEL_NAME, "U2Net Human")],
        "rvm-fast": [("rvm-fast", RVM_FAST, "RVM Fast (MobileNetV3)")],
        "u2net": [("u2net", MODEL_NAME, "U2Net Human")],
    }.get(prefer, [
        ("rvm-pro", RVM_PRO, "RVM Pro (ResNet50)"),
        ("rvm-fast", RVM_FAST, "RVM Fast (MobileNetV3)"),
        ("u2net", MODEL_NAME, "U2Net Human"),
    ])
    for kind, fname, label in order:
        found = _find_file(fname)
        if found is not None:
            return (kind, found, label)
    return (None, None, "")


def model_path(prefer="auto"):
    """Giữ tương thích ngược: trả Path của mô hình tách nền tốt nhất hiện có (hoặc None)."""
    return model_info(prefer)[1]


def _ort_providers(onnxruntime):
    avail = set(onnxruntime.get_available_providers())
    if "CUDAExecutionProvider" in avail:
        # On Windows, onnxruntime-gpu needs CUDA/cuDNN DLLs from torch/lib preloaded before InferenceSession!
        try:
            import torch  # noqa: F401
        except Exception:
            if hasattr(onnxruntime, "preload_dlls"):
                try:
                    onnxruntime.preload_dlls()
                except Exception:
                    pass
    ordered = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider") if p in avail]
    return ordered or ["CPUExecutionProvider"]


class Segmenter:
    """Bộ tách nền thống nhất: tự dùng RVM (ResNet50/MobileNetV3) khi có, dự phòng u2net_human_seg."""

    def __init__(self, prefer="auto"):
        import onnxruntime
        kind, found, label = model_info(prefer)
        if not found:
            raise SystemExit("Thieu mo hinh tach nen (can rvm_resnet50_fp32.onnx / rvm_mobilenetv3_fp32.onnx / " + MODEL_NAME + ")")
        self.kind = kind
        self.label = label
        self.path = found
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = min(8, max(2, os.cpu_count() or 4))
        self.session = onnxruntime.InferenceSession(str(found), options, providers=_ort_providers(onnxruntime))
        self.active_providers = self.session.get_providers()
        self.on_gpu = any(p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider") for p in self.active_providers)
        self.is_rvm = kind.startswith("rvm")
        self.name = self.session.get_inputs()[0].name
        self.reset()

    def reset(self):
        self._rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]
        self._prev_thumb = None

    def _downsample_ratio(self, h, w):
        # On GPU CUDA, run higher backbone ratio (0.50 at 1080p) for razor-sharp hair/collar edges!
        longest = max(h, w)
        if longest >= 1600:
            return 0.50 if self.on_gpu else 0.375
        if longest >= 900:
            return 0.55 if self.on_gpu else 0.45
        return 0.60 if self.on_gpu else 0.50

    def infer(self, rgb):
        """rgb uint8 HxWx3 -> (alpha 0..1 float32, fgr 0..1 float32 HxWx3 hoặc None)."""
        if not self.is_rvm:
            return self.mask(rgb), None
        h, w = rgb.shape[:2]
        # Tự reset trí nhớ nếu đổi cảnh đột ngột để không dính bóng ma cảnh trước
        thumb = cv2.resize(rgb, (64, 64), interpolation=cv2.INTER_AREA).astype(np.float32)
        if self._prev_thumb is not None and float(np.abs(thumb - self._prev_thumb).mean()) > 35.0:
            self.reset()
        self._prev_thumb = thumb

        rgb_f = rgb.astype(np.float32) * (1.0 / 255.0)
        src_t = rgb_f.transpose(2, 0, 1)[None]
        dsr = np.array([self._downsample_ratio(h, w)], dtype=np.float32)
        fgr, pha, *self._rec = self.session.run([], {
            "src": src_t,
            "r1i": self._rec[0],
            "r2i": self._rec[1],
            "r3i": self._rec[2],
            "r4i": self._rec[3],
            "downsample_ratio": dsr,
        })
        fgr_hwc = np.clip(fgr[0].transpose(1, 2, 0), 0.0, 1.0)
        pha_hw = np.clip(pha[0, 0], 0.0, 1.0)
        return pha_hw, fgr_hwc

    def mask(self, rgb):
        """rgb uint8 HxWx3 -> độ đậm 0..1 cùng cỡ."""
        if self.is_rvm:
            return self.infer(rgb)[0]
        small = cv2.resize(rgb, (SIDE, SIDE), interpolation=cv2.INTER_AREA).astype(np.float32)
        small = (small / max(1.0, float(small.max())) - MEAN) / STD
        pred = self.session.run(None, {self.name: small.transpose(2, 0, 1)[None]})[0][0, 0]
        low, high = float(pred.min()), float(pred.max())
        pred = (pred - low) / (high - low) if high - low > 1e-6 else np.zeros_like(pred)
        return cv2.resize(pred, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)


def finish(soft):
    """Viền gọn cho mô hình u2net cũ: bỏ vệt mờ quanh người, giữ mép mềm vài điểm ảnh."""
    alpha = np.clip((soft - .12) / .76, 0, 1)
    return cv2.GaussianBlur(alpha, (3, 3), 0)


def clean_matte(pha):
    """Hậu kỳ matte Studio Pro cho RVM: khử sương nền yếu, chống viền halo sáng khi chồng nền tối, và bỏ đảo nền rời."""
    # Tighter low-cut (0.08) + gentle anti-halo toe curve on faint edge haze (<0.26) while keeping crisp hair strands
    a = np.clip((pha - 0.08) / 0.89, 0.0, 1.0).astype(np.float32)
    toe = np.clip(a / 0.28, 0.0, 1.0)
    a = np.where(a < 0.28, a * (0.45 + 0.55 * toe), a)
    h, w = a.shape
    solid = (a > 0.25).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    if count > 2:
        areas = stats[1:, cv2.CC_STAT_AREA]
        max_a = int(areas.max())
        keep = np.zeros(count, dtype=bool)
        keep[1:] = areas >= 0.04 * max_a
        main = keep[labels].astype(np.uint8)
        pad = max(7, int(round(29 * (w / 1080.0))) | 1)
        allowed = cv2.dilate(main, _ellipse(pad))
        a = a * allowed
    return a


def bleed_foreground(rgb, alpha, fgr=None, keep_mask=None):
    """Khử ám màu viền Studio Pro (Pure-Interior Decontamination + Color Bleed):

    - Chỉ lấy mẫu màu bleed từ LÕI ĐẶC 100% (alpha >= 0.96, co vào 2px) nên TUYỆT ĐỐI không kéo màu tường trắng/xanh vào viền!
    - Trong lòng người (alpha >= 0.95 — mặt, mắt, môi, râu, áo): giữ 100% ảnh gốc sắc nét không suy giảm.
    - Vùng bán trong suốt (viền tóc/vai): dùng fgr khử ám của RVM trộn pure-interior bleed -> 0% viền halo khi chồng nền đỏ/tối!
    """
    h, w = alpha.shape
    rgb_f = rgb.astype(np.float32) * (1.0 / 255.0)
    fgr_f = rgb_f if fgr is None else fgr.astype(np.float32)

    # Pure eroded interior so semi-transparent wall-contaminated edge pixels NEVER leak into color bleed!
    er_px = max(3, int(round(3 * (w / 1080.0))) | 1)
    core_bin = (alpha >= 0.95).astype(np.uint8)
    pure_core = cv2.erode(core_bin, _ellipse(er_px)).astype(np.float32)
    if float(pure_core.sum()) < 64.0:
        pure_core = core_bin.astype(np.float32)

    sh, sw = max(2, h // 2), max(2, w // 2)
    w_sm = cv2.resize(pure_core, (sw, sh), interpolation=cv2.INTER_AREA)
    c_sm = cv2.resize(rgb_f * pure_core[..., None], (sw, sh), interpolation=cv2.INTER_AREA)

    # Hai tầng bleed từ lõi sạch: tầng sát viền (sigma=2.5) + tầng rộng (sigma=9.0) cho 4:2:0 / scale
    w1 = cv2.GaussianBlur(w_sm, (0, 0), 2.5)
    c1 = cv2.GaussianBlur(c_sm, (0, 0), 2.5)
    b1 = c1 / np.maximum(w1[..., None], 1e-4)

    w2 = cv2.GaussianBlur(w_sm, (0, 0), 9.0)
    c2 = cv2.GaussianBlur(c_sm, (0, 0), 9.0)
    b2 = c2 / np.maximum(w2[..., None], 1e-4)

    t1 = np.clip(w1 / 0.08, 0.0, 1.0)[..., None]
    bleed_sm = b1 * t1 + b2 * (1.0 - t1)
    bleed = cv2.resize(bleed_sm, (w, h), interpolation=cv2.INTER_LINEAR)

    # Lõi đặc (alpha >= 0.96 -> 100% ảnh gốc nét tuyệt đối); mép bán trong suốt -> RVM fgr khử ám + pure bleed (không pha rgb tường!)
    in_w = np.clip((alpha - 0.88) / 0.10, 0.0, 1.0)[..., None]
    if fgr is not None:
        # Clamp fgr lightly toward bleed on faint outer hair fringe so white wall spill cannot brighten hair edge
        fgr_w = (np.clip((alpha - 0.20) / 0.68, 0.0, 1.0) * (1.0 - in_w[..., 0]))[..., None] * 0.60
    else:
        fgr_w = 0.0
    out = rgb_f * in_w + fgr_f * fgr_w + bleed * (1.0 - in_w - fgr_w)

    # Vùng giữ nguyên (tuýp sản phẩm cầm tay): giữ 100% màu gốc để sản phẩm luôn tươi đúng màu
    if keep_mask is not None:
        km = np.clip(keep_mask, 0.0, 1.0)[..., None]
        out = out * (1.0 - km) + rgb_f * km
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


# ---- Vùng giữ nguyên (protect zone) ----------------------------------------------------------------------------------
# Vật cầm trên tay (tuýp kem, hộp) đôi khi bị mô hình coi là nền và thủng một mảng. Các vùng dưới đây được cộng thêm vào
# kênh trong suốt SAU khi mô hình chạy, nên không bao giờ bị xoá:
#   sản phẩm tự nhận (mặc định bật): mảng xanh dương-lục của tuýp, nằm lọt trong người, kèm khe giữa phần trắng và phần xanh
#   {"rect": [x0, y0, x1, y1], "t0": s, "t1": s}  khung chữ nhật theo tỉ lệ 0..1 của khung hình, theo khoảng giây (không ghi = cả clip)
#   {"color": [r, g, b], "tol": 28, "near": 30}   "chọn vùng cùng màu" như cây đũa thần của Photoshop: giữ mọi điểm có màu gần màu
#                                                  đã chọn (độ lệch Lab ≤ tol) nằm trong vòng `near` điểm ảnh (khung 540 rộng) quanh người

def _ellipse(size):
    size = max(3, int(size) | 1)
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


def _lab(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32) * np.array([100 / 255, 1, 1], np.float32) - np.array([0, 128, 128], np.float32)


def _surrounded(mask, person, scale, min_area, max_area, ring=25, share=.35):
    h, w = mask.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    kernel = _ellipse(ring * scale)
    kept = np.zeros_like(mask)
    for k in range(1, count):
        area = stats[k, cv2.CC_STAT_AREA]
        if not min_area * h * w <= area <= max_area * h * w:
            continue
        piece = (labels == k).astype(np.uint8)
        around = (cv2.dilate(piece, kernel) > 0) & (piece == 0)
        if around.any() and person[around].mean() >= share:
            kept |= piece
    return kept


def keep_zones(rgb, soft, rules=(), t=0.0, auto_product=True):
    h, w = soft.shape
    work = 540 / w if w > 540 else 1.0
    small = cv2.resize(rgb, (max(2, int(w * work)), max(2, int(h * work))), interpolation=cv2.INTER_AREA) if work < 1 else rgb
    sm = cv2.resize(soft, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_AREA) if work < 1 else soft
    sh, sw = sm.shape
    scale = sw / 540.0
    person = sm > .5
    keep = np.zeros((sh, sw), np.uint8)
    if auto_product:
        hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
        cyan = ((hsv[..., 0] >= 80) & (hsv[..., 0] <= 112) & (hsv[..., 1] >= 75) & (hsv[..., 2] >= 135)).astype(np.uint8)
        cyan = cv2.morphologyEx(cyan, cv2.MORPH_CLOSE, _ellipse(7 * scale))
        cand = _surrounded(cyan, person, scale, .00015, .012, share=.45)
        if cand.any():
            # Reject pieces whose color matches the immediately adjacent background wall (e.g. teal clinic wall behind ear/neck)
            lab_sm = _lab(small)
            bg_bin = (sm < 0.08)
            cnt_c, lbl_c, _, _ = cv2.connectedComponentsWithStats(cand, connectivity=8)
            k_ring = _ellipse(19 * scale)
            for k in range(1, cnt_c):
                pc = (lbl_c == k).astype(np.uint8)
                near_bg = (cv2.dilate(pc, k_ring) > 0) & bg_bin & (pc == 0)
                if int(near_bg.sum()) >= 20:
                    d_wall = float(np.linalg.norm(lab_sm[pc > 0].mean(axis=0) - lab_sm[near_bg].mean(axis=0)))
                    if d_wall < 16.0:
                        continue
                keep |= pc
    for rule in rules:
        t0, t1 = rule.get("t0"), rule.get("t1")
        if (t0 is not None and t < float(t0)) or (t1 is not None and t > float(t1)):
            continue
        if "rect" in rule:
            x0, y0, x1, y1 = (float(v) for v in rule["rect"])
            keep[int(y0 * sh):int(np.ceil(y1 * sh)), int(x0 * sw):int(np.ceil(x1 * sw))] = 1
        elif "color" in rule:
            target = _lab(np.array([[rule["color"][:3]]], np.uint8))[0, 0]
            diff = np.sqrt(((_lab(small) - target) ** 2).sum(axis=2))
            near = cv2.dilate(person.astype(np.uint8), _ellipse(2 * float(rule.get("near", 30)) * scale)) > 0
            keep |= ((diff <= float(rule.get("tol", 28))) & near).astype(np.uint8)
    if auto_product and keep.any():
        zone = cv2.dilate(keep, _ellipse(40 * scale)) > 0
        gap = cv2.morphologyEx((person | (keep > 0)).astype(np.uint8), cv2.MORPH_CLOSE, _ellipse(21 * scale)) > 0
        keep |= (gap & zone).astype(np.uint8)
    if not keep.any():
        return None
    keep = cv2.dilate(keep, _ellipse(3 * scale))
    out = cv2.GaussianBlur(keep.astype(np.float32), (0, 0), max(.8, 1.2 * scale))
    return cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR) if work < 1 else out


def clean_leaves(rgb, alpha):
    """Bỏ lá cây còn sót quanh người (nền phòng khám có chậu cây): xoá điểm ảnh xanh lá, mảng rời nhỏ và nét mảnh như gân lá.
    Chạy trên viền người TRƯỚC khi cộng vùng giữ nguyên, nên tuýp kem và vật cầm tay không bị xoá theo."""
    h, w = alpha.shape
    k = w / 1080.0
    red, green, blue = (rgb[..., i].astype(np.int16) for i in range(3))
    leaf = ((green > red + 14) & (green > blue + 6) & (alpha > 0)).astype(np.uint8)
    out = alpha.copy()
    out[cv2.dilate(leaf, _ellipse(9 * k)) > 0] = 0
    solid = (out > 40 / 255).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    if count > 2:
        areas = stats[1:, cv2.CC_STAT_AREA]
        keep = np.zeros(count, bool)
        keep[1:] = areas >= .08 * areas.max()
        out[~keep[labels] & (solid > 0)] = 0
    core = cv2.morphologyEx((out > 40 / 255).astype(np.uint8), cv2.MORPH_OPEN, _ellipse(29 * k))
    out[(cv2.dilate(core, _ellipse(7 * k)) == 0) & (out > 0)] = 0
    return out


def with_keep(soft, rgb, rules=(), t=0.0, auto_product=True, leaf=False, rvm=False):
    """Kênh trong suốt cuối cùng = viền người đã gọn (tuỳ chọn bỏ lá cây), cộng các vùng giữ nguyên."""
    alpha = clean_matte(soft) if rvm else finish(soft)
    if leaf:
        alpha = clean_leaves(rgb, alpha)
    zone = keep_zones(rgb, soft, rules, t, auto_product)
    return alpha if zone is None else np.maximum(alpha, zone)


def compose_rgba(rgb, soft, fgr=None, rules=(), t=0.0, auto_product=True, leaf=False, rvm=False):
    """Ghép thành ảnh RGBA 8-bit sạch viền: matte gọn + khử ám màu viền + vùng giữ nguyên."""
    alpha = clean_matte(soft) if rvm else finish(soft)
    if leaf:
        alpha = clean_leaves(rgb, alpha)
    zone = keep_zones(rgb, soft, rules, t, auto_product)
    final_alpha = alpha if zone is None else np.maximum(alpha, zone)
    clean_rgb = bleed_foreground(rgb, final_alpha, fgr=fgr, keep_mask=zone)
    return np.dstack([clean_rgb, np.clip(final_alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)])


def probe(source):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate,nb_frames:stream_side_data=rotation:format=duration", "-of", "json", source],
                         capture_output=True, text=True, creationflags=NO_WINDOW)
    data = json.loads(out.stdout or "{}")
    stream = (data.get("streams") or [{}])[0]
    width, height = int(stream.get("width") or 0), int(stream.get("height") or 0)
    if not width or not height:
        raise SystemExit("Khong doc duoc video.")
    rotation = next((int(d.get("rotation", 0)) for d in stream.get("side_data_list") or [] if "rotation" in d), 0)
    if abs(rotation) % 180 == 90:
        width, height = height, width
    num, _, den = (stream.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(num or 0) else 30.0
    fps = fps if 1 <= fps <= 120 else 30.0
    duration = float((data.get("format") or {}).get("duration") or 0)
    return width, height, fps, duration


def even_size(width, height, limit):
    scale = min(1.0, limit / max(width, height))
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


def _codec_args(out, codec="auto"):
    """Select crisp studio alpha encoder:
    - .mov / prores  -> ProRes 4444 10-bit 4:4:4:4 (yuva444p10le) — broadcast quality, zero chroma subsampling!
    - vp9-444        -> VP9 4:4:4 alpha (yuva444p crf 8) — full chroma for FFmpeg render
    - vp9-hq (default .webm) -> VP9 yuva420p crf 8 cpu-used 2 — 100% Chrome + FFmpeg compatible, razor sharp!
    - vp9-fast       -> VP9 yuva420p crf 16 cpu-used 4 (legacy fast)
    """
    c = str(codec or "auto").lower()
    if c == "auto":
        c = "prores" if str(out).lower().endswith(".mov") else "vp9-hq"
    if c == "prores":
        return ["-c:v", "prores_ks", "-profile:v", "4", "-vendor", "apl0",
                "-pix_fmt", "yuva444p10le", "-alpha_bits", "16", "-qscale:v", "5",
                "-c:a", "aac", "-b:a", "256k"]
    if c == "vp9-444":
        return ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva444p", "-crf", "8", "-b:v", "0",
                "-deadline", "good", "-cpu-used", "2", "-row-mt", "1", "-auto-alt-ref", "0",
                "-c:a", "libopus", "-b:a", "192k"]
    if c == "vp9-fast":
        return ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", "16", "-b:v", "0",
                "-deadline", "good", "-cpu-used", "4", "-row-mt", "1", "-auto-alt-ref", "0",
                "-c:a", "libopus", "-b:a", "128k"]
    # vp9-hq: Chrome-compatible + razor sharp 1080p alpha!
    return ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", "10", "-b:v", "0",
            "-deadline", "good", "-cpu-used", "3", "-row-mt", "1", "-auto-alt-ref", "0",
            "-c:a", "libopus", "-b:a", "192k"]


def video(source, out, ffmpeg, rules=(), auto_product=True, leaf=False, prefer="auto", codec="auto", max_long=MAX_LONG):
    width, height, fps, duration = probe(source)
    w, h = even_size(width, height, int(max_long or MAX_LONG))
    total = max(1, int(round(duration * fps)))
    seg = Segmenter(prefer=prefer)
    v_args = _codec_args(out, codec)
    print(f"ENGINE {seg.kind} ({seg.label}) | {w}x{h} | GPU={seg.on_gpu} | codec={codec}", flush=True)

    reader = subprocess.Popen([ffmpeg, "-v", "error", "-i", source, "-vf", f"scale={w}:{h}:flags=lanczos", "-f", "rawvideo",
                               "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, creationflags=NO_WINDOW)
    writer = subprocess.Popen([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", f"{fps:.6f}",
                               "-i", "-", "-i", source, "-map", "0:v:0", "-map", "1:a?", *v_args,
                               "-shortest", out], stdin=subprocess.PIPE, creationflags=NO_WINDOW)

    size = w * h * 3
    index = 0
    if seg.is_rvm:
        # RVM xử lý tuần tự mọi khung hình để trí nhớ thời gian (r1..r4) mượt tuyệt đối, không bóng ma nội suy
        while True:
            raw = reader.stdout.read(size)
            if len(raw) < size:
                break
            frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            pha, fgr = seg.infer(frame)
            rgba = compose_rgba(frame, pha, fgr=fgr, rules=rules, t=index / fps, auto_product=auto_product, leaf=leaf, rvm=True)
            writer.stdin.write(rgba.tobytes())
            index += 1
            if index % 5 == 0 or index == 1:
                print(f"TACH {index}/{max(total, index)}", flush=True)
    else:
        step = 2 if fps >= 20 else 1
        pending, last_mask, emitted = [], None, [0]

        def emit(frames, start_mask, end_mask):
            for k, frame in enumerate(frames):
                mix = (k + 1) / (len(frames) + 1) if start_mask is not None else 1
                soft = end_mask if start_mask is None else start_mask * (1 - mix) + end_mask * mix
                rgba = compose_rgba(frame, soft, fgr=None, rules=rules, t=emitted[0] / fps, auto_product=auto_product, leaf=leaf, rvm=False)
                emitted[0] += 1
                writer.stdin.write(rgba.tobytes())

        while True:
            raw = reader.stdout.read(size)
            if len(raw) < size:
                break
            frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            if index % step == 0:
                current = seg.mask(frame)
                if last_mask is not None and np.abs(current - last_mask).mean() > .03:
                    emit(pending, None, current)
                else:
                    emit(pending, last_mask, current)
                emit([frame], None, current)
                pending, last_mask = [], current
            else:
                pending.append(frame)
            index += 1
            if index % 10 == 0:
                print(f"TACH {index}/{max(total, index)}", flush=True)
        emit(pending, None, last_mask if last_mask is not None else np.zeros((h, w), np.float32))

    reader.stdout.close()
    reader.wait()
    writer.stdin.close()
    if writer.wait() != 0 or not index:
        raise SystemExit("ffmpeg loi khi ghi video tach nen.")
    print("XONG", flush=True)


def image(source, out, rules=(), auto_product=True, leaf=False, prefer="auto"):
    picture = cv2.imdecode(np.fromfile(source, np.uint8), cv2.IMREAD_COLOR)
    if picture is None:
        raise SystemExit("Khong doc duoc anh.")
    h, w = picture.shape[:2]
    scale = min(1.0, MAX_IMAGE / max(w, h))
    if scale < 1:
        picture = cv2.resize(picture, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)
    seg = Segmenter(prefer=prefer)
    if seg.is_rvm:
        # Chạy 2 nhịp để trạng thái hồi quy ổn định hoàn toàn trên ảnh tĩnh
        seg.infer(rgb)
        pha, fgr = seg.infer(rgb)
        rgba = compose_rgba(rgb, pha, fgr=fgr, rules=rules, t=0.0, auto_product=auto_product, leaf=leaf, rvm=True)
    else:
        soft = seg.mask(rgb)
        rgba = compose_rgba(rgb, soft, fgr=None, rules=rules, t=0.0, auto_product=auto_product, leaf=leaf, rvm=False)
    print("TACH 1/1", flush=True)
    bgra = cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA)
    ok, data = cv2.imencode(".png", bgra)
    if not ok:
        raise SystemExit("Khong ghi duoc anh.")
    data.tofile(out)
    print("XONG", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--keep", default="", help="file JSON: danh sách vùng giữ nguyên (rect / color), xem phần Vùng giữ nguyên")
    parser.add_argument("--no-auto-product", action="store_true", help="tắt tự giữ tuýp kem")
    parser.add_argument("--leaf", action="store_true", help="bỏ lá cây còn sót quanh người")
    parser.add_argument("--model", default="auto", choices=["auto", "pro", "fast", "rvm-pro", "rvm-fast", "u2net"],
                        help="chọn bộ tách nền (mặc định auto: ưu tiên RVM Pro -> RVM Fast -> u2net)")
    parser.add_argument("--codec", default="auto", choices=["auto", "vp9-hq", "vp9-444", "prores", "vp9-fast"],
                        help="bộ mã hóa alpha (mặc định auto: .mov -> ProRes 4444 10-bit; .webm -> VP9 HQ crf 8)")
    parser.add_argument("--max-long", type=int, default=MAX_LONG, help="cạnh dài tối đa (mặc định 1920 giữ full 1080p)")
    a = parser.parse_args()
    rules = json.loads(Path(a.keep).read_text(encoding="utf-8")) if a.keep else []
    if os.path.abspath(a.src) == os.path.abspath(a.out):
        sys.exit("Dau ra trung file nguon.")
    auto = not a.no_auto_product
    (image(a.src, a.out, rules, auto, a.leaf, a.model) if a.out.lower().endswith(".png")
     else video(a.src, a.out, a.ffmpeg, rules, auto, a.leaf, a.model, a.codec, a.max_long))
