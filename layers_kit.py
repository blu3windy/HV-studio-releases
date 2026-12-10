"""Dựng đủ lớp cho một cảnh mà AI không phải tự tính số: người nói (tách nền), ảnh/clip chèn, chú thích có mũi tên,
ghép trước/sau, lưới ảnh khách. Chỉ sửa dict project; easy.edit gọi rồi lưu.

Số tính đúng như giao diện Nâng cao (talkerSync trong studio-workspace.js, lớp trong index.html), nên mở dự án ở bản
Nâng cao vẫn thấy y như vậy. Mọi toạ độ là % khung hình: x, y = tâm, w = rộng, ar = cao / rộng của ô."""
import uuid

import graphics_kit
import loupe_fx
import shapes
import smooth
import text_styles

FRAME_AR = 1920 / 1080          # khung dọc 9:16: cao / rộng
SHAPES = {"rect", "rounded", "oval", *shapes.SQUARE}
ANIMS = {"none", "fade", "slide", "drop", "slideLeft", "slideRight", "pop", "bounce", "zoomBlur"}
LIMITS = {"text": 48, "label": 60}


class LayerError(ValueError):
    """Lời báo lỗi bằng tiếng Việt cho người dùng / AI."""


def number(value, name, low, high, default=None):
    if value is None or value == "":
        if default is None:
            raise LayerError(f"Thiếu {name}.")
        return default
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise LayerError(f"{name} phải là số.") from None
    if not low <= result <= high:
        raise LayerError(f"{name} phải từ {low:g} đến {high:g}.")
    return result


def moment(value, name):
    """Giây trong cảnh; None = tới hết cảnh."""
    return None if value in (None, "") else round(number(value, name, 0, 3600), 3)


def clip_ref(item, start=0):
    return {"id": item["id"], "path": item["path"], "name": item["name"], "w": item.get("w"), "h": item.get("h"), "in": start}


def slot_at(project, index):
    try:
        return project["slots"][int(index)]
    except (TypeError, ValueError, IndexError, KeyError):
        raise LayerError("Cảnh không hợp lệ.") from None


# ------------------------------------------------------------------ người nói
def talker_view(talker, slot, place=None):
    """Bản của lớp người nói trong một cảnh (khớp talkerSync): nguồn chạy liền theo giờ video nên miệng không lệch khi đổi cảnh.
    Tự gắn hiệu ứng vào mượt ở đúng điểm bắt đầu và mờ ra ở điểm kết thúc (không nhấp nháy giữa cảnh)."""
    start, end = max(talker["a"], slot["a"]), min(talker["b"], slot["b"])
    if end - start < .034:
        return None
    where = place or talker
    is_entry = abs(start - talker["a"]) < 0.05
    is_exit = abs(end - talker["b"]) < 0.05
    t_anim = str(talker.get("anim") or "fade")
    t_exit = str(talker.get("exit") or "fade")
    return {"uid": "talker", "talker": True,
            "clip": {"id": talker["id"], "path": talker["path"], "name": talker["name"], "w": talker["w"], "h": talker["h"],
                     "in": round(talker["in"] + slot["a"] - talker["a"], 3)},
            "x": where["x"], "y": where["y"], "w": where["sw"],
            "t0": 0 if start - slot["a"] < .001 else round(start - slot["a"], 3),
            "t1": None if slot["b"] - end < .001 else round(end - slot["a"], 3),
            "audio": talker["audio"], "vol": talker.get("vol", 1), "opacity": 1,
            "anim": t_anim if is_entry else "none",
            "exit": t_exit if is_exit else "none",
            "shape": "rect", "radius": 0,
            "cx": 50, "cy": 50, "cz": 1, "bw": 0, "sb": 0, "sdx": 0, "sdy": 0, "sop": 0}


def sync_talker(project):
    """Tính lại lớp người nói của mọi cảnh (gọi sau khi đổi người nói hoặc đổi ranh giới cảnh)."""
    talker = project.get("talker")
    for slot in project.get("slots", []):
        view = talker_view(talker, slot, slot.get("talkerPos")) if talker else None
        if view:
            slot["talkerView"] = view
        else:
            slot.pop("talkerView", None)


def set_talker(project, item, a=0, b=None, x=50, y=80, sw=60, audio=False, vol=1, src_in=None, anim="fade", exit_anim="fade", delay=0.0):
    """Đặt người nói (clip đã tách nền) từ giây a đến b của video. Tiếng của clip chỉ bật khi audio=True.
    src_in = giây của clip nguồn bắt đầu chạy tại giây a (chọn đoạn cho cử chỉ khớp mẫu).
    delay = trễ thêm vào đầu (ví dụ 0.45s để tránh hở miệng trơ trước khi bắt đầu nói)."""
    total = max((s["b"] for s in project["slots"]), default=0)
    a = number(a, "a", 0, total, 0) + max(0.0, float(delay or 0.0))
    b = number(b, "b", 0, total, total) if b not in (None, "") else total
    if b - a < .3:
        raise LayerError("Người nói phải hiện ít nhất 0,3 giây.")
    start = number(src_in, "in", 0, max(0, float(item.get("dur") or 0) - .3), 0) if src_in not in (None, "") else 0
    if item.get("dur"):
        b = min(b, a + float(item["dur"]) - start)
        if b - a < .3:
            raise LayerError("Điểm vào quá cuối clip, người nói không còn đủ 0,3 giây.")
    for slot in project["slots"]:
        slot["layers"] = [layer for layer in slot.get("layers") or [] if not layer.get("cutout")]
        slot.pop("talkerPos", None)
    project["talker"] = {"id": item["id"], "path": item["path"], "name": item["name"], "w": item.get("w"), "h": item.get("h"),
                         "dur": item.get("dur") or 0, "a": round(a, 3), "b": round(b, 3), "in": round(start, 3),
                         "x": number(x, "x", 0, 100, 50), "y": number(y, "y", 0, 100, 80), "sw": number(sw, "sw", 5, 200, 60),
                         "audio": bool(audio) and not item.get("img"), "vol": number(vol, "vol", 0, 2, 1),
                         "anim": str(anim or "fade"), "exit": str(exit_anim or "fade")}
    sync_talker(project)


def place_talker(project, slot, x, y, sw):
    """Cảnh này người nói đứng chỗ riêng (các cảnh khác giữ chỗ chung)."""
    if not project.get("talker"):
        raise LayerError("Chưa có người nói. Đặt người nói trước.")
    slot_at(project, slot)["talkerPos"] = {"x": number(x, "x", 0, 100), "y": number(y, "y", 0, 100), "sw": number(sw, "sw", 5, 200)}
    sync_talker(project)


def remove_talker(project):
    project.pop("talker", None)
    for slot in project["slots"]:
        slot.pop("talkerPos", None)
    sync_talker(project)


# ------------------------------------------------------------------ lớp ảnh / clip chèn
STYLE_KEYS = ("bw", "sb", "sdx", "sdy", "sop", "cz", "cx", "cy")   # viền, bóng đổ, phóng to trong ô (xem server.draw_layer)


def make_layer(item, x, y, w, ar=None, t0=0, t1=None, shape="rect", anim="none", label="", extra=None):
    extra = extra or {}
    if shape not in SHAPES:
        raise LayerError("Hình dạng lớp phải là một trong: " + ", ".join(sorted(SHAPES)) + ".")
    if anim not in ANIMS:
        raise LayerError("Hiệu ứng lớp phải là một trong: " + ", ".join(sorted(ANIMS)) + ".")
    layer = {"uid": str(uuid.uuid4()), "label": str(label or item["name"])[:LIMITS["label"]], "clip": clip_ref(item), "shape": shape,
             "x": number(x, "x", -50, 150), "y": number(y, "y", -50, 150), "w": number(w, "w", 1, 200), "radius": 0, "opacity": 1,
             "t0": t0 or 0, "t1": t1, "anim": anim, "keys": [], "audio": False, "locked": False}
    if ar not in (None, ""):
        layer["ar"] = round(number(ar, "ar", .05, 20), 4)
    for name in STYLE_KEYS:
        if extra.get(name) not in (None, ""):
            layer[name] = number(extra[name], name, 0, 100)
    if extra.get("bc"):
        layer["bc"] = str(extra["bc"])[:9]
    return layer


def add_layer(slot, item, **options):
    layer = make_layer(item, options.get("x"), options.get("y"), options.get("w"), options.get("ar"),
                       moment(options.get("t0"), "t0") or 0, moment(options.get("t1"), "t1"), options.get("shape") or "rect",
                       options.get("anim") or "none", options.get("label") or "", options)
    slot.setdefault("layers", []).append(layer)
    return layer


def add_compare(slot, before, after, label="TRƯỚC (nửa trên)"):
    """Ghép trước/sau: nền cảnh là ảnh SAU, nửa trên khung đè ảnh TRƯỚC."""
    slot["clip"] = {**clip_ref(after), "cx": 0.5, "speed": 1.0}
    slot.setdefault("layers", []).append(make_layer(before, 50, 25, 100, ar=round(FRAME_AR / 2, 4), label=label))


def add_grid(slot, items, cols=3, rows=4):
    """Lưới ảnh khách (cols × rows ô đều nhau phủ kín khung). Thiếu ảnh thì chỉ điền những ô đầu."""
    cols, rows = int(number(cols, "cols", 1, 8)), int(number(rows, "rows", 1, 8))
    if not 1 <= len(items) <= cols * rows:
        raise LayerError(f"Lưới {cols}×{rows} nhận 1 đến {cols * rows} ảnh.")
    made = []
    for index, item in enumerate(items):
        col, row = index % cols, index // cols
        made.append(make_layer(item, round(100 / cols * (col + .5), 3), round(100 / rows * (row + .5), 3), round(100 / cols, 3),
                               ar=round(FRAME_AR * cols / rows, 4), label=f"Khách {index + 1}"))
    slot.setdefault("layers", []).extend(made)
    return made


# ------------------------------------------------------------------ chú thích có mũi tên
def add_callout(slot, text, x, y, lx, ly, **options):
    """Mũi tên / đường chỉ từ (x, y) tới nhãn chữ đặt ở (lx, ly). style='tech' cho đường chỉ mảnh kiểu kỹ thuật Keyframes."""
    text = " ".join(str(text or "").split())
    if not text:
        raise LayerError("Chú thích cần có chữ.")
    tech = options.get("style") == "tech"
    callout = {"x": number(x, "x", 0, 100), "y": number(y, "y", 0, 100), "lx": number(lx, "lx", 0, 100), "ly": number(ly, "ly", 0, 100),
               "text": (text.upper() if tech else text)[:LIMITS["text"]],
               "line": str(options.get("line") or ("#dceaff" if tech else "#e11b22"))[:9],
               "marker": "ring" if tech else "arrow",
               "thin": tech,
               "background": "solid",
               "bg": str(options.get("bg") or ("#0d1220" if tech else "#ffffff"))[:9],
               "fg": str(options.get("fg") or ("#ffffff" if tech else "#111111"))[:9],
               "stroke": "#0d1220" if tech else "#ffffff",
               "size": number(options.get("size"), "size", .4, 3, .66 if tech else .8),
               "t0": moment(options.get("t0"), "t0") if options.get("t0") not in (None, "") else .25, "t1": moment(options.get("t1"), "t1")}
    slot.setdefault("callouts", []).append(callout)
    return callout


def add_text(slot, text, recipe, y=None, size=None, t0=0, t1=None, fg=None):
    """Thêm một khối chữ nữa (khối đầu do hành động "text" lo) theo kiểu trong text_styles.RECIPES."""
    if recipe not in text_styles.RECIPES:
        raise LayerError("Kiểu chữ phải là một trong: " + ", ".join(text_styles.RECIPES) + ".")
    block = {"t0": moment(t0, "t0") or 0, "t1": moment(t1, "t1"), "text": str(text or "").strip()[:140]}
    if not block["text"]:
        raise LayerError("Chữ không được trống.")
    override = {}
    if y not in (None, ""):
        override["y"] = number(y, "y", 0, 100)
    if size not in (None, ""):
        override["size"] = number(size, "size", .3, 3)
    if fg:
        override["fg"] = str(fg)[:9]
    slot.setdefault("texts", []).append(text_styles.dress(block, recipe, **override))
    return block


def clear(project, slot=None, what="layers"):
    """Xoá lớp phụ của một cảnh (slot=None: mọi cảnh). what: layers | callouts | texts | graphics | all. Không đụng người nói."""
    if what not in ("layers", "callouts", "texts", "graphics", "all"):
        raise LayerError("Chọn xoá layers, callouts, texts, graphics hoặc all.")
    targets = project["slots"] if slot in (None, "") else [slot_at(project, slot)]
    for target in targets:
        for key in ("layers", "callouts", "texts", "graphics") if what == "all" else (what,):
            target[key] = []


def set_camera(project, slot, preset="punch_hold", **options):
    """Gắn Camera Zoom động (Zoom In giữ rồi nhả, Punch-In, Nhịp thở, hoặc moves[] tuỳ chỉnh) lên một cảnh."""
    target = slot_at(project, slot)
    if not preset and not options.get("moves"):
        target.pop("camera", None)
        return None
    if preset and preset not in smooth.CAMERA_PRESETS and not options.get("moves"):
        raise LayerError("Kiểu camera phải là: " + ", ".join(smooth.CAMERA_PRESETS) + ".")
    cam = {"preset": preset or "", "motionBlur": bool(options.get("motionBlur", True))}
    for key in ("scale", "cx", "cy", "inAt", "inDur", "outAt", "outDur"):
        if options.get(key) not in (None, ""):
            cam[key] = float(options[key])
    if options.get("ease"):
        cam["ease"] = str(options["ease"])
    if options.get("scope") in ("clip", "scene"):
        cam["scope"] = options["scope"]
    if isinstance(options.get("moves"), list):
        cam["moves"] = options["moves"]
    target["camera"] = cam
    return cam


def add_graphic(slot, kind="notif", **options):
    """Thêm thẻ Motion Graphic dựng sẵn (notif / checklist / stat / review / money_loss / ...) vào cảnh."""
    if kind not in graphics_kit.CARD_KINDS:
        raise LayerError("Loại graphic phải là: " + ", ".join(graphics_kit.CARD_KINDS) + ".")
    card = graphics_kit.make_card(kind, **options)
    slot.setdefault("graphics", []).append(card)
    return card


def set_loupe(project, slot, enabled=True, **options):
    """Gắn hiệu ứng Kính Lúp phóng đại + làm tối/mờ phần nền xung quanh lên một cảnh."""
    target = slot_at(project, slot)
    if not enabled:
        target.pop("loupe", None)
        return None
    cfg = loupe_fx.normalize_loupe({"enabled": True, **options})
    target["loupe"] = cfg
    return cfg
