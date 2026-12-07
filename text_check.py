"""Lớp soi chữ: chạy tự động mỗi lần Studio dựng video (server.do_render).

Tự sửa : chữ chip trắng trơn → kiểu chủ kênh · ký tự ra ô vuông · chữ quá nhỏ · tràn mép · hai khối đè nhau
Báo lại: còn đè nhau · chữ quá dài · hiện quá nhanh · sát đáy · đầu video chưa có chữ
Xuất   : "phiếu soi chữ" (1 ảnh, mỗi khối chữ 1 khung hình, khung đỏ = còn lỗi)

Chạy tay (bắt buộc trước khi giao video):  python text_check.py <tên dự án>     (mã thoát 1 = còn lỗi)
Tắt cho 1 dự án: "textCheck": "off".
Máy không tự biết chữ có che mặt/sản phẩm hay không → phải nhìn phiếu soi chữ.
"""
import copy
import json
import os
import sys

import cv2
import numpy as np

import face_guard
import text_styles

W, H = 1080, 1920
TOP, BOTTOM, HARD_BOTTOM, SIDE = .04, .90, .94, .015   # vùng an toàn (đáy bị nút Reels/TikTok che)
MIN_PX = 44
ERROR, NOTE = "lỗi", "lưu ý"


def _live(slot):
    texts = slot.get("texts")
    if texts is None:
        ov = slot.get("overlay") or {}
        texts = [ov] if ov.get("text") else []
    return [t for t in texts if str(t.get("text") or "").strip() and t.get("style", "chip-white") != "none"]


def _span(t, dur):
    start = max(0.0, float(t.get("t0") or 0))
    end = dur if t.get("t1") in (None, "") else min(dur, float(t["t1"]))
    return start, end


def _overlap(a, b, shrink=8):
    w = min(a[2], b[2]) - max(a[0], b[0]) - 2 * shrink
    h = min(a[3], b[3]) - max(a[1], b[1]) - 2 * shrink
    if w <= 0 or h <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h / max(1.0, smaller)


def _together(a, b):
    return min(a[1], b[1]) - max(a[0], b[0]) > .15


def _missing(font, text):
    """Những ký tự mà phông không có (sẽ ra ô vuông)."""
    blank = font.getmask("\U0010FFFD")
    hole = (blank.size, bytes(blank))
    out = []
    for ch in set(text):
        if ch.isspace() or ch in "️‍":
            continue
        mask = font.getmask(ch)
        if (mask.size, bytes(mask)) == hole:
            out.append(ch)
    return out


def _layer_boxes(slot):
    """Các lớp ảnh nhỏ trong cảnh (biểu tượng thành phần, ảnh trước/sau nhỏ...) mà chữ không được đè; hộp theo tỉ lệ 0..1.
    Bỏ lớp phủ gần hết khung (ghép trước/sau, trang shop) và lưới nhiều ô (chữ nằm giữa lưới là chủ ý)."""
    layers = [layer for layer in slot.get("layers") or [] if (layer.get("clip") or {}).get("path")]
    if len(layers) >= 6:
        return []
    boxes = []
    for layer in layers:
        w = float(layer.get("w") or 0) / 100
        h = w * float(layer.get("ar") or 1) * W / H
        if w <= 0 or w * h > .12:
            continue
        x, y = float(layer.get("x", 50)) / 100, float(layer.get("y", 50)) / 100
        boxes.append((max(0.0, x - w / 2), max(0.0, y - h / 2), min(1.0, x + w / 2), min(1.0, y + h / 2)))
    return boxes


def _off_faces(t, box, faces, others, measure, note):
    """Dời khối chữ khỏi mặt: dưới cằm, rồi trên đầu, rồi thu nhỏ (tối thiểu 70%). Hết cách thì chọn chỗ ít che nhất và báo lưu ý."""
    if not faces or face_guard.cover(box, faces, W, H) <= face_guard.COVER_LIMIT:
        return box
    start_y, key = t.get("y"), "fontPx" if t.get("fontPx") else "size"
    base = float(t.get(key) or 1)
    best = None
    for scale in (1.0, .88, .76):
        if scale != 1.0:
            t[key] = round(base * scale, 3)
            t.pop("boxW", None)
        moved_box, px = measure(t)
        if px < MIN_PX and scale != 1.0:
            break
        spot = face_guard.clear_spot(moved_box, faces, others, H * TOP, H * BOTTOM, _overlap, W, H)
        if spot is None:
            continue
        top, covered = spot
        if best is None or covered < best[2]:
            best = (scale, top, covered)
        if covered <= face_guard.COVER_LIMIT:
            break
    if best is None:
        t[key] = base
        t["y"] = start_y
        note(NOTE, "chữ che mặt mà không tìm được chỗ trống")
        return box
    scale, top, covered = best
    t[key] = round(base * scale, 3) if scale != 1.0 else base
    t["y"] = round(top / H * 100, 2)
    moved_box, _ = measure(t)
    if covered <= face_guard.COVER_LIMIT:
        note("fixed", "chữ che mặt → dời xuống dưới cằm/lên trên đầu" + (f", thu {int(round(scale * 100))}%" if scale != 1.0 else ""))
    else:
        note(NOTE, f"mặt chiếm gần hết khung, đã chọn chỗ ít che nhất (còn che {int(covered * 100)}% chữ)")
    return moved_box


def fix(project, measure, font_for, faces=None):
    """Sửa trực tiếp trên `project` (truyền bản sao). measure(text) → (hộp, cỡ px) trên khung 1080x1920.
    faces: {chỉ số cảnh: [hộp mặt 0..1]} từ face_guard.scan; có thì chữ được dời khỏi mặt."""
    report = {"fixed": [], "issues": [], "blocks": [], "faces": {str(k): v for k, v in (faces or {}).items() if v}}
    if project.get("textCheck") == "off":
        return report
    slots = project.get("slots") or []
    offset, first_text = 0.0, None
    chains, open_chains = [], {}   # một câu kéo qua nhiều cảnh được tính là một lần hiện
    for index, slot in enumerate(slots):
        dur = max(.2, float(slot["b"]) - float(slot["a"]))
        texts = _live(slot)
        placed = []   # (khối, thời gian, hộp)
        carried = {}
        for t in texts:
            words = " ".join(str(t["text"]).split())
            start, end = _span(t, dur)
            if end <= start:
                continue
            flags = []

            def note(kind, message):
                item = {"scene": index + 1, "text": words[:60], "note": message, "t": round(offset + start, 2)}
                if kind == "fixed":
                    report["fixed"].append(item)
                else:
                    report["issues"].append(dict(item, level=kind))
                    flags.append(kind)

            if text_styles.is_plain(t):
                keep = {k: t[k] for k in ("x", "y") if t.get(k) not in (None, "") and not (k == "x" and t[k] == 50)}
                text_styles.auto(t, index, len(slots))
                t.update(keep)
                note("fixed", "chữ nền trắng trơn → đổi sang kiểu của bạn")
            lost = _missing(font_for(t), str(t["text"]))
            if lost:
                for kind in ("bold", "segoe"):
                    if not _missing(font_for(dict(t, font=kind)), str(t["text"])):
                        t["font"] = kind
                        note("fixed", "phông thiếu ký tự " + "".join(lost) + " → đổi phông")
                        break
                else:
                    t["text"] = "".join(c for c in str(t["text"]) if c not in lost and c not in "️‍").strip()
                    note("fixed", "bỏ ký tự không hiển thị được: " + "".join(lost))
                    if not t["text"]:
                        continue
            box, px = measure(t)
            if px < MIN_PX:
                if t.get("fontPx"):
                    t["fontPx"] = 48
                else:
                    t["size"] = round(float(t.get("size") or 1) * 48 / px, 3)
                note("fixed", f"chữ nhỏ ({px}px) → phóng lên 48px")
                box, px = measure(t)
            for _ in range(4):   # rộng quá khung → thu cỡ
                if box[2] - box[0] <= W * (1 - 2 * SIDE) or px <= MIN_PX:
                    break
                key = "fontPx" if t.get("fontPx") else "size"
                t[key] = round(float(t.get(key) or 1) * .9, 3)
                t.pop("boxW", None)
                note("fixed", "chữ rộng quá khung → thu nhỏ")
                box, px = measure(t)
            height, width = box[3] - box[1], box[2] - box[0]
            if box[1] < H * TOP - 2 or box[3] > H * HARD_BOTTOM:
                top = min(max(box[1], H * TOP), H * BOTTOM - height)
                t["y"] = round(top / H * 100, 2)
                note("fixed", "chữ ngoài vùng an toàn → kéo vào trong")
                box, px = measure(t)
            elif box[3] > H * BOTTOM:
                note(NOTE, "chữ sát đáy, nút của Reels/TikTok có thể che")
            if box[0] < W * SIDE - 2 or box[2] > W * (1 - SIDE) + 2:
                centre = min(max((box[0] + box[2]) / 2, W * SIDE + width / 2), W * (1 - SIDE) - width / 2)
                t["x"] = round(centre / W * 100, 2)
                note("fixed", "chữ chạm mép → dịch vào trong")
                box, px = measure(t)
            # đè lên khối chữ khác đang hiện cùng lúc
            others = [p for p in placed if _together(p[1], (start, end))]
            if any(_overlap(box, p[2]) > .06 for p in others):
                height = box[3] - box[1]
                tries = [p[2][3] + 14 for p in others] + [p[2][1] - height - 14 for p in others] + [H * .73, H * .62, H * .19]
                tries.sort(key=lambda y: abs(y - box[1]))
                before = t.get("y")
                for top in tries:
                    if top < H * TOP or top + height > H * BOTTOM:
                        continue
                    t["y"] = round(top / H * 100, 2)
                    moved, _ = measure(t)
                    if all(_overlap(moved, p[2]) <= .02 for p in others):
                        box = moved
                        note("fixed", "đè lên chữ khác → dời chỗ")
                        break
                else:
                    t["y"] = before
                    note(ERROR, "hai khối chữ đè lên nhau, không tự dời được")
            if faces is not None:
                pictures = _layer_boxes(slot)
                def inside(f):   # mặt nằm trong một ảnh nhỏ (>25% hộp mặt) đã được tính bằng chính khung ảnh
                    area = (f[2] - f[0]) * (f[3] - f[1])
                    return any(max(0, min(f[2], p[2]) - max(f[0], p[0])) * max(0, min(f[3], p[3]) - max(f[1], p[1])) > .25 * area for p in pictures)
                found = faces.get(index) or []
                people = [f for f in found if len(f) == 4 and not inside(f)]
                obstacles = people + ([f for f in found if len(f) > 4] if people else []) + pictures   # sản phẩm chỉ tính khi có người cầm
                box = _off_faces(t, box, obstacles, [p[2] for p in placed if _together(p[1], (start, end))], measure, note)
            chain = open_chains.get(words) if start < .05 else None
            if chain is None:
                chain = {"scene": index + 1, "text": words, "t": round(offset + start, 2), "span": 0.0, "tall": False}
                chains.append(chain)
            chain["span"] += end - start
            chain["tall"] = chain["tall"] or box[3] - box[1] > H * .2
            if end > dur - .05:
                carried[words] = chain
            placed.append((t, (start, end), box))
            first_text = offset + start if first_text is None else min(first_text, offset + start)
            report["blocks"].append({"scene": index + 1, "words": words, "at": round(offset + start + (end - start) * .75, 3),
                                     "bad": ERROR in flags, "warn": NOTE in flags})
        offset += dur
        open_chains = carried
    for chain in chains:
        words, span = chain["text"], chain["span"]
        found = []
        if len(words) > 80 or chain["tall"]:
            found.append(f"chữ dài ({len(words)} ký tự), nên tách làm 2 đoạn")
        if span < .6 and len(words) > 10:
            found.append(f"chỉ hiện {span:.1f} giây, đọc không kịp")
        elif span >= .6 and len(words) / span > 28:
            found.append("quá nhiều chữ so với thời gian hiện")
        for message in found:
            report["issues"].append({"scene": chain["scene"], "text": words[:60], "t": chain["t"], "level": NOTE, "note": message})
            for block in report["blocks"]:
                if block["scene"] == chain["scene"] and block["words"] == words:
                    block["warn"] = True
    if first_text is None or first_text > 1.5:
        report["issues"].append({"scene": 1, "text": "", "t": 0, "level": NOTE, "note": "1,5 giây đầu chưa có chữ hook"})
    return report


def summary(report):
    errors = sum(i["level"] == ERROR for i in report["issues"])
    notes = len(report["issues"]) - errors
    return f"Soi chữ: tự sửa {len(report['fixed'])} · lỗi {errors} · lưu ý {notes}"


def sheet(video, report, out, columns=6):
    """Phiếu soi chữ: mỗi lần chữ thay đổi 1 khung hình lấy từ video đã dựng. Trả về đường dẫn ảnh hoặc None."""
    moments = {}
    for block in report.get("blocks") or []:
        seen = moments.setdefault(round(block["at"], 1), dict(block))
        seen["bad"], seen["warn"] = seen["bad"] or block["bad"], seen["warn"] or block["warn"]
    blocks = [moments[at] for at in sorted(moments)]
    if not blocks:
        return None
    cap = cv2.VideoCapture(video)
    tiles = []
    for n, block in enumerate(blocks[:60]):
        cap.set(cv2.CAP_PROP_POS_MSEC, block["at"] * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        frame = cv2.resize(frame, (360, 640), interpolation=cv2.INTER_AREA)
        colour = (0, 0, 255) if block["bad"] else (0, 190, 255) if block["warn"] else (0, 200, 0)
        cv2.rectangle(frame, (0, 0), (359, 639), colour, 8 if block["bad"] or block["warn"] else 2)
        cv2.putText(frame, f"canh {block['scene']}  {block['at']:.1f}s", (10, 628), cv2.FONT_HERSHEY_SIMPLEX, .6, colour, 2)
        tiles.append(frame)
    cap.release()
    if not tiles:
        return None
    columns = min(columns, len(tiles))
    while len(tiles) % columns:
        tiles.append(np.zeros_like(tiles[0]))
    grid = np.vstack([np.hstack(tiles[i:i + columns]) for i in range(0, len(tiles), columns)])
    ok, data = cv2.imencode(".jpg", grid, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        return None
    data.tofile(out)   # cv2.imwrite không ghi được đường dẫn có chữ Việt
    return out


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    import server
    path = argv[0] if os.path.isfile(argv[0]) else os.path.join(server.DATA, "projects", argv[0] + ".json")
    with open(path, encoding="utf-8") as stream:
        project = json.load(stream)
    import studio_paths
    project = studio_paths.remap_tree(project)   # đường dẫn trong dự án lưu dạng @product/...; không đổi ra đường dẫn thật thì clip "không tồn tại" và phiếu soi chỉ có nền xám
    server.JOBS["textcheck"] = {"status": "running"}
    server.do_render("textcheck", copy.deepcopy(project), "preview")
    job = server.JOBS["textcheck"]
    if job["status"] != "done":
        print("Dựng không được:", job.get("msg"))
        return 2
    report = job["textCheck"]
    print(summary(report))
    for item in report["fixed"]:
        print(f"  đã sửa  cảnh {item['scene']} «{item['text']}»: {item['note']}")
    for item in report["issues"]:
        label = f" «{item['text']}»" if item["text"] else ""
        print(f"  {item['level']:7} cảnh {item['scene']}{label}: {item['note']}")
    print("Phiếu soi chữ:", report.get("sheetFile"))
    print("Video xem thử:", job.get("file"))
    return 1 if any(i["level"] == ERROR for i in report["issues"]) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
