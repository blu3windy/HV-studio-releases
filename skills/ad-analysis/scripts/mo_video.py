"""Mổ một video mẫu thành bằng chứng đo được: điểm cắt, ảnh từng cảnh, chữ trên hình, lời nói.

    python mo_video.py <video> --out <thư mục> [--lang es] [--no-ocr] [--no-voice] [--download-model]

Ra: teardown.json, phieu-dung-lai.md (bảng từng cảnh, còn cột hình ảnh cho agent điền), sheets/*.jpg.
Chỉ cần opencv + ffmpeg. Đọc chữ cần rapidocr-onnxruntime, nghe lời cần faster-whisper; thiếu thì vẫn chạy và ghi rõ là thiếu.
"""
import argparse
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

MODELS = ("large-v3-turbo", "small", "base")


def probe(path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise SystemExit("Không mở được video: " + str(path))
    info = {"fps": cap.get(cv2.CAP_PROP_FPS) or 30.0, "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}
    cap.release()
    return info


def find_cuts(path, fps, min_gap=0.25):
    """Ba cách đo: đổi màu (cắt sang cảnh khác), nhảy điểm ảnh bất thường (jump cut cùng khung), đổi dần (chuyển mềm)."""
    cap = cv2.VideoCapture(str(path))
    hist_d, pix_d, hists, grays, prev_h, prev_g, count = [], [], [], [], None, None, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (96, 170), interpolation=cv2.INTER_AREA)
        hist = cv2.calcHist([cv2.cvtColor(small, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 8], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
        hist_d.append(0.0 if prev_h is None else float(cv2.compareHist(prev_h, hist, cv2.HISTCMP_BHATTACHARYYA)))
        pix_d.append(0.0 if prev_g is None else float(np.mean(np.abs(gray - prev_g))))
        prev_h, prev_g = hist, gray
        hists.append(hist)
        grays.append(cv2.GaussianBlur(gray, (7, 7), 0))
        count += 1
    cap.release()
    found = []
    for i in range(1, count):
        near = pix_d[max(1, i - 12):i] + pix_d[i + 1:i + 13]
        usual = float(np.median(near)) if near else 0.0
        by_colour = hist_d[i] > 0.35 and pix_d[i] > 6
        by_jump = pix_d[i] > 9 and pix_d[i] > 4.5 * max(usual, 0.8)
        if by_colour or by_jump:
            strength = round(max(hist_d[i] / 0.35, pix_d[i] / max(9.0, 4.5 * usual)), 2)
            cut = {"t": round(i / fps, 3), "kind": "đổi cảnh" if by_colour else "jump cut", "strength": strength}
            if found and cut["t"] - found[-1]["t"] < min_gap:
                if strength > found[-1]["strength"]:
                    found[-1] = cut
            else:
                found.append(cut)
    half = max(2, int(fps * 0.4))
    soft = []
    for i in range(half, count - half):
        colour = float(cv2.compareHist(hists[i - half], hists[i + half], cv2.HISTCMP_BHATTACHARYYA))
        if colour > 0.3 and np.mean(np.abs(grays[i - half] - grays[i + half])) > 20:
            soft.append((colour, i / fps))
    for colour, t in sorted(soft, reverse=True):
        if all(abs(t - c["t"]) > 0.8 for c in found):
            found.append({"t": round(t, 3), "kind": "chuyển mềm", "strength": round(colour / 0.3, 2)})
    duration = count / fps
    return sorted((c for c in found if 0.15 < c["t"] < duration - 0.15), key=lambda c: c["t"]), round(duration, 3)


def frames_at(path, times, fps):
    cap = cv2.VideoCapture(str(path))
    wanted = {}
    for t in times:
        wanted.setdefault(max(0, int(t * fps)), []).append(t)
    out, index, last = {}, 0, max(wanted, default=0)
    while index <= last and cap.grab():   # đọc tuần tự: tua theo số khung lệch ở nhiều file
        if index in wanted:
            ok, frame = cap.retrieve()
            if ok:
                for t in wanted[index]:
                    out[t] = frame
        index += 1
    cap.release()
    return out


def make_sheets(path, shots, fps, folder, columns=6, width=220):
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("canh_*.jpg"):
        old.unlink()
    plan = []
    for shot in shots:
        a, b = shot["a"], shot["b"]
        edge = min(0.2, (b - a) / 4)
        count = max(3, int((b - a) / 1.6) + 1)
        plan.append([round(float(t), 3) for t in np.linspace(a + edge, b - edge, count)])
    images = frames_at(path, [t for row in plan for t in row], fps)
    rows, labels = [], []
    for number, times in enumerate(plan, 1):
        for start in range(0, len(times), columns):
            cells = []
            for t in times[start:start + columns]:
                frame = images.get(t)
                if frame is None:
                    continue
                cell = cv2.resize(frame, (width, int(width * frame.shape[0] / frame.shape[1])))
                text = f"C{number} {t:.1f}s"
                cv2.rectangle(cell, (0, 0), (118, 22), (0, 0, 0), -1)
                cv2.putText(cell, text, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
                cells.append(cell)
            if cells:
                blank = np.zeros_like(cells[0])
                rows.append(np.hstack(cells + [blank] * (columns - len(cells))))
                labels.append(number)
    per_sheet = max(1, int(1700 // rows[0].shape[0])) if rows else 1
    names = []
    for page, start in enumerate(range(0, len(rows), per_sheet), 1):
        part = rows[start:start + per_sheet]
        divider = np.full((6, part[0].shape[1], 3), 255, np.uint8)
        stack = []
        for row in part:
            stack += [row, divider]
        name = f"canh_{page:02d}.jpg"
        ok, data = cv2.imencode(".jpg", np.vstack(stack[:-1]), [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            (folder / name).write_bytes(data.tobytes())   # imwrite không ghi được đường dẫn có chữ Việt trên Windows
            names.append({"file": "sheets/" + name, "shots": sorted(set(labels[start:start + per_sheet]))})
    return names


def _plain(text):
    return re.sub(r"[\W_]+", "", text.lower())


def read_text(path, duration, fps, step=0.5):
    """Chữ trên hình thành từng sự kiện: nội dung, lúc hiện, lúc tắt, vị trí (% khung)."""
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        return None, "thiếu rapidocr-onnxruntime"
    try:
        ocr = RapidOCR(intra_op_num_threads=4)   # để mặc định (mọi nhân) chậm gấp 4 trên CPU lai
    except Exception:
        ocr = RapidOCR()
    times = [round(float(t), 3) for t in np.arange(0.1, duration, step)]
    images = frames_at(path, times, fps)
    events, open_events = [], []
    for t in times:
        frame = images.get(t)
        if frame is None:
            continue
        if frame.shape[1] > 720:
            frame = cv2.resize(frame, (720, int(720 * frame.shape[0] / frame.shape[1])), interpolation=cv2.INTER_AREA)
        height, width = frame.shape[:2]
        result, _ = ocr(frame, use_cls=False)
        alive = []
        for box, text, confidence in result or []:
            text = text.strip()
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            size = (max(ys) - min(ys)) / height * 100
            if float(confidence) < 0.75 or len(_plain(text)) < 3 or size < 1.1:
                continue
            x, y = round((min(xs) + max(xs)) / 2 / width * 100), round(min(ys) / height * 100)
            match = next((e for e in open_events if e not in alive and abs(e["y"] - y) <= 4 and abs(e["x"] - x) <= 15
                          and difflib.SequenceMatcher(None, _plain(e["text"]), _plain(text)).ratio() > 0.72), None)
            if match:
                match["b"], match["seen"] = round(min(duration, t + step), 2), match["seen"] + 1
                if float(confidence) > match["confidence"]:
                    match.update(text=text, confidence=round(float(confidence), 2))
            else:
                match = {"text": text, "a": round(max(0.0, t - 0.1), 2), "b": round(min(duration, t + step), 2), "x": x, "y": y,
                         "h": round(size, 1), "confidence": round(float(confidence), 2), "seen": 1}
                events.append(match)
            alive.append(match)
        open_events = alive
    return events, ""


def listen(path, language=None, download=False):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None, "thiếu faster-whisper"
    pcm = subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path),
                          "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    if pcm.returncode or len(pcm.stdout) < 3200:
        return None, "video không có tiếng hoặc ffmpeg không đọc được tiếng"
    audio = np.frombuffer(pcm.stdout, np.int16).astype(np.float32) / 32768
    model, used, errors = None, "", []
    for name in MODELS:
        try:
            model, used = WhisperModel(name, device="cpu", compute_type="int8", local_files_only=True), name
            break
        except Exception as error:   # model chưa tải về máy
            errors.append(str(error)[:80])
    if model is None:
        if not download:
            return None, "chưa có model nghe trên máy (chạy lại với --download-model, tải khoảng 500 MB)"
        model, used = WhisperModel("small", device="cpu", compute_type="int8"), "small"
    segments, info = model.transcribe(audio, language=language, word_timestamps=True)
    rows = [{"a": round(s.start, 2), "b": round(s.end, 2), "text": s.text.strip(),
             "words": [{"a": round(w.start, 2), "b": round(w.end, 2), "w": w.word.strip()} for w in s.words or []]}
            for s in segments]
    return {"language": info.language, "probability": round(float(info.language_probability), 2), "model": used,
            "segments": rows}, ""


def solid(event):
    return event["seen"] > 1 or event["confidence"] >= 0.88


def mark_subtitles(texts, speech):
    """Chữ trùng lời đang nói = phụ đề; phần còn lại là tiêu đề, nhãn, chữ trên bao bì."""
    words = [w for s in (speech or {}).get("segments", []) for w in s["words"]]
    for e in texts or []:
        said = _plain("".join(w["w"] for w in words if w["b"] > e["a"] - 1.5 and w["a"] < e["b"] + 1.5))
        shown = _plain(e["text"])
        matched = sum(m.size for m in difflib.SequenceMatcher(None, shown, said, autojunk=False).get_matching_blocks() if m.size >= 3)
        e["subtitle"] = bool(shown) and e["b"] - e["a"] <= 5 and (shown in said or matched / len(shown) >= 0.72)


def subtitle_style(texts):
    subs = [e for e in texts or [] if e.get("subtitle") and solid(e)]
    if len(subs) < 3:
        return None
    starts = sorted({e["a"] for e in subs})
    return {"y": int(np.median([e["y"] for e in subs])), "x": int(np.median([e["x"] for e in subs])),
            "height": round(float(np.median([e["h"] for e in subs])), 1), "blocks": len(starts),
            "seconds": round(float(np.median([e["b"] - e["a"] for e in subs])), 1),
            "lines": round(len(subs) / len(starts), 1)}


def per_shot(shots, texts, speech):
    words = [w for s in (speech or {}).get("segments", []) for w in s["words"]]
    for shot in shots:
        shot["speech"] = " ".join(w["w"] for w in words if shot["a"] <= (w["a"] + w["b"]) / 2 < shot["b"])
        inside = [e for e in texts or [] if min(e["b"], shot["b"]) - max(e["a"], shot["a"]) > 0.2 and solid(e)]
        shot["texts"] = [{"text": e["text"], "y": e["y"], "a": e["a"], "b": e["b"], "subtitle": e["subtitle"]}
                         for e in sorted(inside, key=lambda e: (e["a"], e["y"]))]


def cell(value):
    return str(value).replace("|", "/").replace("\n", " ").strip() or "—"


def sheet_markdown(data):
    info, shots, speech = data["video"], data["shots"], data["speech"]
    words = sum(len(s["words"]) for s in (speech or {}).get("segments", []))
    hook_words = " ".join(w["w"] for s in (speech or {}).get("segments", []) for w in s["words"] if w["a"] < 3)
    hook_text = " / ".join(e["text"] for e in data["texts"] or [] if e["a"] < 3 and solid(e) and not e["subtitle"])
    style = data["subtitle_style"]
    subtitles = (f"giữa khung {style['x']}% ngang, đỉnh chữ {style['y']}% từ trên, chữ cao {style['height']}% khung, "
                 f"{style['blocks']} lượt, mỗi lượt khoảng {style['seconds']}s và {style['lines']} dòng"
                 if style else "không thấy phụ đề chạy theo lời")
    lines = [f"# Phiếu dựng lại · {info['name']}", "",
             f"- {info['width']}×{info['height']}, {info['fps']} hình/giây, {info['duration']} giây",
             f"- {len(shots)} cảnh, trung bình {info['duration'] / len(shots):.1f} giây/cảnh",
             f"- Lời: {words} từ ({words / info['duration']:.1f} từ/giây), ngôn ngữ {speech['language'] if speech else 'chưa nghe được'}",
             f"- Hook 0–3 giây, lời: {cell(hook_words)}",
             f"- Hook 0–3 giây, chữ ngoài phụ đề: {cell(hook_text)}",
             f"- Phụ đề: {subtitles}"]
    if data["missing"]:
        lines.append("- **Máy chưa đo được:** " + "; ".join(data["missing"]))
    lines += ["", "Lời và chữ do máy nghe/đọc: soát lại với ảnh trong `sheets/` trước khi dùng.", "",
              "## Từng cảnh", "",
              "| Cảnh | Giây | Dài | Cắt vào bằng | Lời nói | Chữ ngoài phụ đề (% từ đỉnh) | Hình: ai, cỡ cảnh, làm gì | Đồ hoạ, hiệu ứng, kiểu chữ | Kho mình có cảnh này? |",
              "|---|---|---|---|---|---|---|---|---|"]
    for number, shot in enumerate(shots, 1):
        texts = " · ".join(f"{t['text']} ({t['y']}%)" for t in shot["texts"] if not t["subtitle"])
        lines.append(f"| C{number} | {shot['a']:.2f}–{shot['b']:.2f} | {shot['b'] - shot['a']:.1f}s | {shot['cut']} | "
                     f"{cell(shot['speech'])} | {cell(texts)} | _điền_ | _điền_ | _điền_ |")
    lines += ["", "## Chữ theo dòng thời gian", "", "| Hiện | Tắt | Ngang % | Đỉnh % | Cao % | Loại | Chữ |", "|---|---|---|---|---|---|---|"]
    for e in data["texts"] or []:
        if solid(e):
            lines.append(f"| {e['a']} | {e['b']} | {e['x']} | {e['y']} | {e['h']} | {'phụ đề' if e['subtitle'] else 'khác'} | {cell(e['text'])} |")
    lines += ["", "## Lời theo câu", ""]
    lines += [f"- {s['a']}–{s['b']}: {s['text']}" for s in (speech or {}).get("segments", [])] or ["- (chưa có)"]
    lines += ["", "## Ảnh để soi", ""]
    lines += [f"- `{s['file']}`: cảnh {', '.join('C' + str(n) for n in s['shots'])}" for s in data["sheets"]]
    return "\n".join(lines) + "\n"


def teardown(video, out, language=None, use_ocr=True, use_voice=True, download=False):
    video, out = Path(video).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    cuts, duration = find_cuts(video, info["fps"])
    if duration <= 0:
        raise SystemExit("Video không có khung hình đọc được.")
    edges = [0.0] + [c["t"] for c in cuts] + [duration]
    kinds = ["mở đầu"] + [c["kind"] for c in cuts]
    shots = [{"a": edges[i], "b": edges[i + 1], "cut": kinds[i]} for i in range(len(edges) - 1)]
    sheets = make_sheets(video, shots, info["fps"], out / "sheets")
    missing = []
    texts, why = read_text(video, duration, info["fps"]) if use_ocr else (None, "bỏ đọc chữ theo yêu cầu")
    if why:
        missing.append("chữ trên hình (" + why + ")")
    speech, why = listen(video, language, download) if use_voice else (None, "bỏ nghe theo yêu cầu")
    if why:
        missing.append("lời nói (" + why + ")")
    mark_subtitles(texts, speech)
    per_shot(shots, texts, speech)
    data = {"video": {"name": video.name, "path": video.as_posix(), "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                      "width": info["width"], "height": info["height"], "fps": round(info["fps"], 3), "duration": duration},
            "cuts": cuts, "shots": shots, "texts": texts, "subtitle_style": subtitle_style(texts), "speech": speech,
            "sheets": sheets, "missing": missing}
    (out / "teardown.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "phieu-dung-lai.md").write_text(sheet_markdown(data), encoding="utf-8")
    return data


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("--out", required=True)
    parser.add_argument("--lang", help="mã ngôn ngữ nếu đã biết (es, en, vi, tl...)")
    parser.add_argument("--no-ocr", action="store_true")
    parser.add_argument("--no-voice", action="store_true")
    parser.add_argument("--download-model", action="store_true", help="cho tải model nghe nếu máy chưa có")
    args = parser.parse_args(argv)
    data = teardown(args.video, args.out, args.lang, not args.no_ocr, not args.no_voice, args.download_model)
    print(f"{len(data['shots'])} cảnh · {data['video']['duration']} giây · cắt tại: "
          + (", ".join(f"{c['t']:.2f}" for c in data["cuts"]) or "không có"))
    for line in data["missing"]:
        print("Chưa đo được:", line)
    print("Phiếu:", (Path(args.out).resolve() / "phieu-dung-lai.md").as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
