"""Mục "Xóa chữ": người dùng kéo video vào, Studio xóa chữ chèn trên hình. Mỗi lần một video (card đồ họa chỉ kham một).

Bộ xịn (PaddleOCR dò chữ + ProPainter lấp, cần card NVIDIA) là thư mục riêng ngoài app: biến CLONE_STUDIO_TEXT_ENGINE,
"text_engine" trong studio_paths.json, hoặc ~/tools/text-removal (có venv/ và vsr/). Máy không có thì dùng bản nhanh
(textengine/fast.py). Video gốc của người dùng không bị đụng tới: Studio làm trên bản chép trong data/erase/, kết quả
chép thêm ra <kho>/OUTPUTS/XOA_CHU."""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from collections import deque
from pathlib import Path

import index_library
import studio_paths as paths
from app_manager import atomic, read

HERE = Path(__file__).resolve().parent
JOBS_DIR = HERE / "data" / "erase"
SCRIPTS = HERE / "textengine"
LIMIT = 1024 * 1024 * 1024
OUT_PARTS = ("OUTPUTS", "XOA_CHU")
CODEC = ["-c:v", "libx264", "-crf", "18"]   # server đổi theo bộ mã hóa của máy (bind)
LOCK = threading.RLock()
LIVE = {}        # mã -> trạng thái đang chạy / đang chờ trong lần mở này
QUEUE = deque()
CURRENT = {"id": None, "process": None, "worker": None}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def bind(codec):
    CODEC[:] = codec


def engine_dir():
    for value in (os.environ.get("CLONE_STUDIO_TEXT_ENGINE"), read(HERE / "studio_paths.json").get("text_engine"),
                  Path.home() / "tools" / "text-removal"):
        if not value:
            continue
        root = Path(value)
        models = root / "vsr" / "backend" / "models"
        if engine_python(root).is_file() and (models / "propainter" / "ProPainter.pth").is_file() and (models / "V5" / "ch_det").is_dir():
            return root
    return None


def engine_python(root):
    return Path(root) / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def fast_ready():
    return importlib.util.find_spec("rapidocr_onnxruntime") is not None


def best_mode():
    return "pro" if engine_dir() else "fast" if fast_ready() else ""


# ------------------------------------------------------------------ danh sách việc
def folder(jid):
    if not re.fullmatch(r"[0-9a-f]{10}", str(jid)):
        raise ValueError("Không tìm thấy video này.")
    return JOBS_DIR / jid


def load(jid):
    job = LIVE.get(jid) or read(folder(jid) / "job.json")
    if not job:
        raise ValueError("Không tìm thấy video này.")
    return job


def save(job):
    atomic(folder(job["id"]) / "job.json", job)


def public(job):
    out = {k: job.get(k) for k in ("id", "name", "state", "stage", "pct", "mode", "msg", "at", "kept")}
    if job["id"] == CURRENT["id"]:   # chỉ báo xong sau khi hàng đợi đã ghi và nhả việc, không thì "Làm lại" bị từ chối
        out["state"] = "running"
    if out["state"] == "done":
        out["saved"] = job.get("saved", "")
    return out


def state():
    jobs = []
    with LOCK:
        for item in JOBS_DIR.iterdir() if JOBS_DIR.is_dir() else []:
            try:
                job = load(item.name)
            except (ValueError, OSError):
                continue
            if job["state"] in ("queued", "running") and job["id"] not in LIVE:   # Studio tắt giữa chừng
                job.update(state="error", msg="Studio đã tắt giữa chừng. Bấm Làm lại.")
                save(job)
            jobs.append(public(job))
    mode = best_mode()
    return {"mode": mode, "jobs": sorted(jobs, key=lambda j: -j["at"])}


def add(stream, length, filename):
    name = Path(urllib.parse.unquote(filename or "")).name
    suffix = Path(name).suffix.lower()
    if suffix not in index_library.VID:
        raise ValueError("Chọn một file video (MP4, MOV…).")
    if not 0 < length <= LIMIT:
        raise ValueError("Video tối đa 1 GB.")
    if not best_mode():
        raise ValueError("Máy này chưa có bộ xóa chữ.")
    jid = uuid.uuid4().hex[:10]
    work = folder(jid)
    work.mkdir(parents=True)
    try:
        with open(work / ("in" + suffix), "wb") as target:
            left = length
            while left:
                chunk = stream.read(min(1024 * 1024, left))
                if not chunk:
                    raise ValueError("File tải lên chưa đầy đủ.")
                target.write(chunk)
                left -= len(chunk)
    except Exception:
        shutil.rmtree(work, ignore_errors=True)
        raise
    job = {"id": jid, "name": name, "source": "in" + suffix, "at": time.time()}
    queue(job, best_mode())
    return public(job)


def queue(job, mode):
    with LOCK:
        job.update(state="queued", stage="Đang xếp hàng…", pct=0, mode=mode, msg="", cancel=False)
        LIVE[job["id"]] = job
        save(job)
        QUEUE.append(job["id"])
        if not (CURRENT["worker"] and CURRENT["worker"].is_alive()):
            CURRENT["worker"] = threading.Thread(target=_work, daemon=True)
            CURRENT["worker"].start()


def _work():
    while True:
        with LOCK:
            if not QUEUE:
                CURRENT["worker"] = None
                return
            jid = QUEUE.popleft()
            job = LIVE.get(jid)
            if not job or job.get("cancel"):
                continue
            CURRENT["id"] = jid
            job.update(state="running", stage="Đang mở bộ xóa chữ…")
        try:
            (run_pro if job["mode"] == "pro" else run_fast)(job)
        except Exception as error:  # noqa: BLE001 — một video lỗi không làm đứng hàng đợi
            if not job.get("cancel"):
                job.update(state="error", msg=str(error)[:300])
        finally:
            with LOCK:
                CURRENT.update(id=None, process=None)
                if job.get("cancel"):
                    job.update(state="cancelled", msg="Đã dừng.")
                if (folder(jid)).is_dir():
                    save(job)
                LIVE.pop(jid, None)


# ------------------------------------------------------------------ chạy công cụ
def stream(job, command, env, spans):
    """Chạy một bước, đọc dòng tiến độ. spans: [(regex có 2 nhóm i/n, chữ hiện, từ %, đến %)]. Trả các dòng cuối."""
    if job.get("cancel"):
        raise RuntimeError("Đã dừng.")
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, encoding="utf-8",
                               errors="replace", creationflags=NO_WINDOW)
    CURRENT["process"] = process
    if job.get("cancel"):   # bấm Dừng đúng lúc đang mở công cụ
        kill(process)
    tail = deque(maxlen=40)
    for line in process.stdout:
        tail.append(line.rstrip())
        for pattern, label, low, high in spans:
            found = re.search(pattern, line)
            if found:
                done, total = int(found[1]), max(1, int(found[2]))
                job.update(stage=label, pct=int(low + (high - low) * min(1, done / total)))
    code = process.wait()
    process.stdout.close()
    try:
        (folder(job["id"]) / "log.txt").write_text("\n".join(tail), encoding="utf-8")
    except OSError:
        pass
    if code and not job.get("cancel"):
        last = next((l for l in reversed(tail) if l.strip()), "công cụ dừng giữa chừng")
        raise RuntimeError("Bộ xóa chữ báo lỗi: " + last[-220:])
    return list(tail)


def engine_env(root):
    env = dict(os.environ, TEXT_ENGINE=str(root), PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True", PYTHONIOENCODING="utf-8",
               PYTHONDONTWRITEBYTECODE="1")
    for key in ("PYTHONHOME", "PYTHONPATH"):   # python của app không được lẫn vào python của bộ xóa chữ
        env.pop(key, None)
    nvidia = Path(root) / "venv" / "Lib" / "site-packages" / "nvidia"
    extra = [str(nvidia / p / "bin") for p in ("cuda_nvrtc", "cuda_runtime", "cublas")]
    env["PATH"] = os.pathsep.join([*extra, env.get("PATH", "")])
    return env


def has_overlay(det):
    """Cùng bộ lọc với batch.py của bộ xóa chữ: ít nhất 5 hộp chữ nằm ngang, đủ chắc."""
    flat = lambda a: abs(a % 180 - 180 if a % 180 > 90 else a % 180) <= 4
    return sum(1 for boxes in det["dets"].values() for b in boxes if b[5] >= .4 and flat(b[4])) >= 5


def run_pro(job):
    root = engine_dir()
    if not root:
        raise RuntimeError("Không còn thấy bộ xóa chữ xịn trên máy.")
    work, python = folder(job["id"]), str(engine_python(root))
    source, out = work / job["source"], work / "out.mp4"
    for old in [*work.glob("*.det.json"), out, work / "out.mp4.partial"]:
        old.unlink(missing_ok=True)
    env = engine_env(root)
    stream(job, [python, "-u", str(SCRIPTS / "detect.py"), "--out", str(work), "--step", "1", "--thresh", "0.15", "--box-thresh", "0.4", str(source)],
           env, [(r"^DO (\d+)/(\d+)", "Đang dò chữ…", 2, 35)])
    if job.get("cancel"):
        return
    found = list(work.glob("*.det.json"))
    if not found:
        raise RuntimeError("Không đọc được video này.")
    if not has_overlay(json.loads(found[0].read_text(encoding="utf-8"))):
        job.update(state="nothing", msg="Không thấy chữ chèn trên video này.")
        return
    job.update(stage="Đang xóa chữ…", pct=36)
    stream(job, [python, "-u", str(SCRIPTS / "inpaint.py"), "--det", str(found[0]), "--out", str(out)], env,
           [(r"^\s+(\d+)/(\d+) frame", "Đang xóa chữ…", 36, 99)])
    finish(job, out)


def run_fast(job):
    work = folder(job["id"])
    source, out = work / job["source"], work / "out.mp4"
    out.unlink(missing_ok=True)
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    tail = stream(job, [str(python), "-u", str(SCRIPTS / "fast.py"), "--src", str(source), "--out", str(out), "--codec", json.dumps(CODEC)],
                  env, [(r"^DO (\d+)/(\d+)", "Đang dò chữ…", 2, 60), (r"^XOA (\d+)/(\d+)", "Đang xóa chữ…", 60, 99)])
    if "KHONGCHU" in tail:
        job.update(state="nothing", msg="Không thấy chữ chèn trên video này.")
        return
    finish(job, out)


def finish(job, out):
    if job.get("cancel"):
        return
    if not out.is_file() or not out.stat().st_size:
        raise RuntimeError("Không tạo được video kết quả.")
    target = paths.ROOT.joinpath(*OUT_PARTS)
    target.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(job["name"]).stem)[:100].strip(" .") or "video"
    saved, number = target / (stem + "_xoa_chu.mp4"), 2
    while saved.exists():
        saved, number = target / f"{stem}_xoa_chu_{number}.mp4", number + 1
    shutil.copyfile(out, saved)
    job.update(state="done", stage="Xong", pct=100, saved=str(saved), msg="")


# ------------------------------------------------------------------ nút trên giao diện
def kill(process):
    if not process or process.poll() is not None:
        return
    if os.name == "nt":   # kể cả ffmpeg con
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        process.kill()


def cancel(jid):
    with LOCK:
        job = LIVE.get(jid)
        if not job:
            return {"ok": True}
        job["cancel"] = True
        if CURRENT["id"] == jid:
            kill(CURRENT["process"])
        else:
            job.update(state="cancelled", msg="Đã dừng.")
            save(job)
            LIVE.pop(jid, None)
    return {"ok": True}


def retry(jid, mode=""):
    with LOCK:
        job = load(jid)
        if jid in LIVE:
            raise ValueError("Video này đang được xử lý.")
    mode = mode if mode == "fast" and fast_ready() else best_mode()
    if not mode:
        raise ValueError("Máy này chưa có bộ xóa chữ.")
    if not (folder(jid) / job["source"]).is_file():
        raise ValueError("Không còn video gốc. Kéo video vào lại nhé.")
    job.pop("saved", None)
    job.pop("kept", None)
    queue(job, mode)
    return public(job)


def remove(jid):
    """Bỏ khỏi danh sách (bản chép làm việc). Kết quả đã lưu trong kho giữ nguyên."""
    cancel(jid)
    if jid == CURRENT["id"]:
        raise ValueError("Đang dừng, đợi vài giây rồi bấm lại.")
    shutil.rmtree(folder(jid), ignore_errors=True)
    return {"ok": True}


def video(jid, which):
    job = load(jid)
    path = folder(jid) / ("out.mp4" if which == "out" else job["source"])
    return str(path) if which == "in" or job["state"] == "done" else ""


def saved_file(jid):
    job = load(jid)
    path = Path(job.get("saved") or "")
    if job["state"] != "done" or not path.is_file():
        raise ValueError("Không còn file kết quả (đã bị xóa hay chuyển đi?).")
    return job, path


def keep(jid, product):
    """Đưa video đã sạch chữ vào kho clip của sản phẩm đang chọn."""
    import source_import
    job, path = saved_file(jid)
    headers = {"X-Filename": urllib.parse.quote(path.name),
               "X-Media-Meta": urllib.parse.quote(json.dumps({"product": product, "cat": "other"}))}
    with open(path, "rb") as stream_:
        source_import.receive(stream_, path.stat().st_size, headers)
    job["kept"] = True
    save(job)
    return {"ok": True}


def open_folder(jid=""):
    target = saved_file(jid)[1].parent if jid else paths.ROOT.joinpath(*OUT_PARTS)
    target.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(target)  # noqa: S606 — thư mục do Studio tạo
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])
    return {"ok": True}


def handle(action, body):
    jid = str(body.get("id") or "")
    if action == "cancel":
        return cancel(jid)
    if action == "retry":
        return retry(jid, str(body.get("mode") or ""))
    if action == "remove":
        return remove(jid)
    if action == "keep":
        return keep(jid, str(body.get("product") or ""))
    if action == "open":
        return open_folder(jid)
    raise ValueError("not found")
