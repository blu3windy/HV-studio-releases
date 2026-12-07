"""Chữ không được đè lên mặt người.

Học từ ghost-editor (kurbaitaev, giấy phép MIT): dò mặt trong khung đã dựng rồi đặt chữ DƯỚI CẰM, nếu không đủ chỗ thì TRÊN ĐẦU,
nếu vẫn không đủ thì thu nhỏ chữ; không bao giờ đè lên mắt và miệng. Mô hình dò mặt YuNet (opencv_zoo, MIT) nằm ở models/.

scan()        dựng từng cảnh KHÔNG chữ ở độ phân giải thấp, lấy vài khung, trả về các hộp mặt (toạ độ 0..1 của khung hình)
clear_spot()  chọn lại vị trí dọc cho một khối chữ sao cho không đè mặt (hoặc ít đè nhất)
"""
import os

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, "models", "face_detection_yunet_2023mar.onnx")
SAMPLES = (.15, .4, .65, .9)   # lấy khung ở các mốc này của cảnh
MIN_FACE = .035                # mặt nhỏ hơn 3,5% bề rộng khung thì bỏ (hình lẫn, chữ trên bao bì)
COVER_LIMIT = .02              # chữ che quá 2% diện tích của chính nó vào vùng mặt thì dời
GAP = 28                       # px giữa chữ và mặt (khung 1080x1920)
GAP_BELOW = 150                # dưới cằm chừa rộng hơn: tay cầm sản phẩm thường nằm ngay dưới cằm

_DETECTOR = {}


def available():
    return os.path.isfile(MODEL) and hasattr(cv2, "FaceDetectorYN")


def _detector(w, h):
    key = (w, h)
    if key not in _DETECTOR:
        _DETECTOR[key] = cv2.FaceDetectorYN.create(MODEL, "", (w, h), .6, .3, 50)
    return _DETECTOR[key]


def faces_in(frame):
    """Hộp mặt (trái, trên, phải, dưới) theo tỉ lệ 0..1. Hộp được nới ra phủ tóc và cằm: hộp gốc của YuNet chỉ từ chân mày đến miệng."""
    height, width = frame.shape[:2]
    if width > 720:   # dò trên khung nhỏ cho nhanh
        frame = cv2.resize(frame, (540, int(540 * height / width)), interpolation=cv2.INTER_AREA)
        height, width = frame.shape[:2]
    found = _detector(width, height).detect(frame)[1]
    boxes = []
    for row in found if found is not None else []:
        x, y, w, h = [float(v) for v in row[:4]]
        if w / width < MIN_FACE:
            continue
        top, bottom = y - .35 * h, y + 1.12 * h
        left, right = x - .08 * w, x + 1.08 * w
        boxes.append((max(0.0, left / width), max(0.0, top / height), min(1.0, right / width), min(1.0, bottom / height)))
    return boxes


def product_blobs(frame, limit=.12):
    """Vùng xanh dương-lục đặc trưng của tuýp kem (màu thương hiệu, sáng và đậm), dạng hộp 0..1. Áo scrub xanh navy tối nên không dính.
    Quá nhiều màu này (trang shop, nền xanh) thì không phải sản phẩm: trả về rỗng."""
    height, width = frame.shape[:2]
    small = cv2.resize(frame, (270, int(270 * height / width)), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (88, 110, 140), (108, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    if mask.mean() / 255 > limit:
        return []
    sh, sw = mask.shape
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    boxes = []
    for k in range(1, count):
        x, y, w, h, area = stats[k]
        if area >= .004 * sw * sh:
            boxes.append((max(0.0, (x - 6) / sw), max(0.0, (y - 6) / sh), min(1.0, (x + w + 6) / sw), min(1.0, (y + h + 6) / sh)))
    return boxes


def scan(project, render_plain, workdir, samples=SAMPLES):
    """{chỉ số cảnh: [hộp mặt...]} cho các cảnh có chữ. render_plain(slot, idx, thư_mục) → đường dẫn mp4 của cảnh đã dựng (không chữ)."""
    if not available() or project.get("faceGuard") == "off":
        return None
    os.makedirs(workdir, exist_ok=True)
    result = {}
    for index, slot in enumerate(project.get("slots") or []):
        if not (slot.get("texts") or slot.get("overlay") or slot.get("callouts")):
            continue
        plain = dict(slot, texts=[], overlay=None, callouts=[])
        try:
            path = render_plain(plain, index, workdir)
        except Exception:   # noqa: một cảnh lỗi thì bỏ qua cảnh đó, không làm hỏng cả lần dựng
            continue
        cap = cv2.VideoCapture(path)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        boxes, products = [], []
        for fraction in samples:
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(count * fraction)))
            ok, frame = cap.read()
            if ok:
                found = faces_in(frame)
                boxes.extend(found)
                if found:   # có người thì sản phẩm trên tay cũng không được che
                    products.extend(product_blobs(frame))
        cap.release()
        result[index] = _merge(boxes) + [box + ("product",) for box in _merge(products)]
    return result


def _merge(boxes, tolerance=.35):
    """Gộp các hộp của cùng một người ở các khung khác nhau thành hộp bao (người đi lại thì hộp rộng ra: chữ tránh cả vùng đó)."""
    merged = []
    for box in boxes:
        for k, other in enumerate(merged):
            ix = min(box[2], other[2]) - max(box[0], other[0])
            iy = min(box[3], other[3]) - max(box[1], other[1])
            small = min((box[2] - box[0]) * (box[3] - box[1]), (other[2] - other[0]) * (other[3] - other[1]))
            if ix > 0 and iy > 0 and ix * iy / max(small, 1e-9) > tolerance:
                merged[k] = (min(box[0], other[0]), min(box[1], other[1]), max(box[2], other[2]), max(box[3], other[3]))
                break
        else:
            merged.append(box)
    return merged


def cover(box, faces, W=1080, H=1920):
    """Phần diện tích của khối chữ `box` (px) nằm trong các vùng mặt (tỉ lệ 0..1)."""
    area = max(1.0, (box[2] - box[0]) * (box[3] - box[1]))
    inside = 0.0
    for item in faces:
        left, top, right, bottom = item[:4]
        w = min(box[2], right * W) - max(box[0], left * W)
        h = min(box[3], bottom * H) - max(box[1], top * H)
        if w > 0 and h > 0:
            inside += w * h
    return min(1.0, inside / area)


def candidates(box, faces, top_limit, bottom_limit, H=1920):
    """Các vị trí `trên` (px) để thử: dưới cằm, trên đầu, rồi quét đều. Mỗi mặt cho hai điểm neo."""
    height = box[3] - box[1]
    tops = []
    for item in faces:
        if len(item) == 4:   # chỉ mặt người mới cho điểm neo dưới cằm / trên đầu; sản phẩm (hộp có thêm cờ thứ 5) chỉ là vật cản
            tops += [item[3] * H + GAP_BELOW, item[1] * H - height - GAP]
    tops += [top_limit + k * (bottom_limit - top_limit - height) / 24 for k in range(25)]
    return [t for t in tops if top_limit <= t and t + height <= bottom_limit]


def clear_spot(box, faces, others, top_limit, bottom_limit, overlap, W=1080, H=1920):
    """Trả về (trên_px, phần_còn_che) tốt nhất; ưu tiên không che mặt, không đè khối khác, ít phải dời nhất. None nếu không có chỗ hợp lệ."""
    height = box[3] - box[1]
    best = None
    for top in candidates(box, faces, top_limit, bottom_limit, H):
        moved = (box[0], top, box[2], top + height)
        if any(overlap(moved, o) > .02 for o in others):
            continue
        covered = cover(moved, faces, W, H)
        score = covered * 100000 + abs(top - box[1])
        if best is None or score < best[0]:
            best = (score, top, covered)
    return None if best is None else (best[1], best[2])
