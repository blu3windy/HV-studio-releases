"""Xem kỹ video mẫu của một dự án clone, dùng công cụ mổ video của skill ad-analysis.

Cắt cảnh chạy ngay lúc tạo dự án (vài giây). Nghe lời + đọc chữ mất vài phút nên chạy ở tiến trình riêng, xong thì
giao diện hiện dưới từng cảnh và cho ghép lại clip đúng loại.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import categories

HERE = Path(__file__).resolve().parent
TOOL = HERE / "skills" / "ad-analysis" / "scripts"
sys.path.insert(0, str(TOOL))
import mo_video  # noqa: E402

JOBS = {}                   # tên dự án -> {"state": waiting | running | error, "msg": ...}
ONE_AT_A_TIME = threading.Lock()
LIMIT = 30 * 60

# loại cảnh đoán từ lời + chữ trên hình của mẫu (Anh, Tây Ban Nha, Việt); thứ tự = ưu tiên
TYPE_WORDS = [
    ("cert", r"\b(fda|gmp|certified|certificad\w*|certificación)\b|chứng nhận|giấy phép"),
    ("factory", r"\b(factory|manufactur\w*|laboratory|fábrica|laboratorio)\b|nhà máy|dây chuyền"),
    ("beforeafter", r"\b(before|after \d+|results?|antes|después|despues|resultados?|(week|day|month)s? ?\d|d[ií]a ?\d|semanas?)\b|trước|sau \d+ (ngày|tuần|tháng)|kết quả"),
    ("doctor", r"\b(buy|order|shop now|tap|link|amazon|get yours|compra\w*|consíguelo|pídelo|pide|doctor\w*|dermat\w*)\b|đặt (mua|hàng)|mua ngay|bấm vào|bác sĩ"),
    ("3d", r"\b(glands?|sebaceous|pores?|glándulas?|sebáceas?|poros?)\b|tuyến|lỗ chân lông"),
    ("ingredient", r"\b(vitamins?|ingredients?|ingredientes?|extract|oil|aceite|karité|shea|girasol|sunflower|formula|fórmula)\b|thành phần|chiết xuất|dầu"),
    ("collage", r"\b(customers|reviews|thousands|clientes|reseñas|miles de)\b|khách hàng|hàng ngàn"),
    ("product", r"\b(serum|cream|crema|balm|bálsamo|product|producto)\b|sản phẩm|kem|huyết thanh"),
]


def guess_type(text, index, count):
    low = (text or "").lower()
    if index == count - 1 and re.search(TYPE_WORDS[3][1], low):
        return "doctor"
    for kind, words in TYPE_WORDS:
        if re.search(words, low):
            return kind
    return ""


def ref_scenes(video, min_len=0.6, max_scenes=40):
    """[(a, b), ...] theo đúng điểm cắt của mẫu: gồm jump cut và chuyển mềm; cảnh quá ngắn thì gộp."""
    info = mo_video.probe(video)
    cuts, duration = mo_video.find_cuts(video, info["fps"])
    if duration <= 0:
        raise ValueError("Không đọc được video mẫu.")
    kept = []
    for cut in sorted(cuts, key=lambda c: -c["strength"]):
        t = cut["t"]
        if min_len <= t <= duration - min_len and len(kept) < max_scenes - 1 and all(abs(t - k) >= min_len for k in kept):
            kept.append(t)
    if not kept and duration > 5:   # mẫu một cú máy: chia đều để còn đổi được tư liệu
        parts = max(2, round(duration / 3.5))
        kept = [duration / parts * k for k in range(1, parts)]
    times = [0.0] + [round(t, 2) for t in sorted(kept)] + [duration]
    return [(times[k], times[k + 1]) for k in range(len(times) - 1)]


def folder(data_root, name):
    return Path(data_root) / "ad_analysis" / "mo" / name


def _python():
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" else exe)


def command(video, out, download=False):
    return [_python(), "-X", "utf8", str(TOOL / "mo_video.py"), str(video), "--out", str(out)] + (["--download-model"] if download else [])


def _run(name, video, out, download):
    with ONE_AT_A_TIME:
        JOBS[name] = {"state": "running", "msg": ""}
        try:
            done = subprocess.run(command(video, out, download), capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=LIMIT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if done.returncode or not (out / "teardown.json").is_file():
                raise RuntimeError((done.stderr or done.stdout or "công cụ dừng giữa chừng").strip().splitlines()[-1][:300])
            JOBS.pop(name, None)
        except subprocess.TimeoutExpired:
            JOBS[name] = {"state": "error", "msg": "Xem quá lâu (hơn 30 phút) nên đã dừng."}
        except Exception as error:  # noqa: BLE001
            JOBS[name] = {"state": "error", "msg": str(error)}


def start(data_root, name, video, download=False):
    if JOBS.get(name, {}).get("state") in ("waiting", "running"):
        return
    out = folder(data_root, name)
    out.mkdir(parents=True, exist_ok=True)
    (out / "teardown.json").unlink(missing_ok=True)
    JOBS[name] = {"state": "waiting", "msg": "", "since": time.time()}
    threading.Thread(target=_run, args=(name, Path(video), out, download), daemon=True).start()


def _load(data_root, name):
    path = folder(data_root, name) / "teardown.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def scene_notes(data, slots):
    """Mỗi cảnh của dự án: mẫu nói gì, hiện chữ gì, đoán là loại cảnh nào."""
    words = [w for s in (data.get("speech") or {}).get("segments", []) for w in s.get("words", [])]
    texts = [e for e in data.get("texts") or [] if mo_video.solid(e)]
    notes = []
    for index, slot in enumerate(slots):
        a, b = slot["a"], slot["b"]
        speech = re.sub(r" (?=[-'’])", "", " ".join(w["w"] for w in words if a <= (w["a"] + w["b"]) / 2 < b))
        shown = []
        for e in texts:
            if min(e["b"], b) - max(e["a"], a) > 0.25 and not (speech and e.get("subtitle")) and e["text"] not in shown:
                shown.append(e["text"])
        shown = shown[:4]
        kind = guess_type(speech + " " + " ".join(shown), index, len(slots))
        notes.append({"speech": speech, "text": " · ".join(shown), "type": kind,
                      "label": categories.SLOT_TYPES[kind]["label"] if kind else ""})
    return notes


def status(data_root, name, slots):
    job = JOBS.get(name)
    if job:
        return {"state": job["state"], "msg": job["msg"], "notes": [], "needModel": False, "missing": []}
    data = _load(data_root, name)
    if not data:
        return {"state": "none", "msg": "", "notes": [], "needModel": False, "missing": []}
    missing = data.get("missing") or []
    return {"state": "done", "msg": "", "notes": scene_notes(data, slots), "missing": missing,
            "needModel": any("model nghe" in m for m in missing)}
