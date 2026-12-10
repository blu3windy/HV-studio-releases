"""Mục "Tách" (trang /tach): người dùng kéo video/ảnh vào, Studio TÁCH CHỮ (xóa chữ chèn trên hình, kind "text") hoặc
TÁCH NỀN (giữ người, nền trong suốt, kind "bg"). Mỗi lần một file (máy chỉ kham một việc nặng).

Xóa chữ bộ xịn (PaddleOCR dò chữ + ProPainter lấp, cần card NVIDIA) là thư mục riêng ngoài app: biến CLONE_STUDIO_TEXT_ENGINE,
"text_engine" trong studio_paths.json, hoặc ~/tools/text-removal (có venv/ và vsr/). Máy không có thì dùng bản nhanh
(textengine/fast.py); ảnh luôn dùng bản nhanh. Tách nền: textengine/cutout.py (mô hình u2net_human_seg, chạy CPU).
File gốc của người dùng không bị đụng tới: Studio làm trên bản chép trong data/erase/, kết quả chép ra
<kho>/OUTPUTS/XOA_CHU hoặc OUTPUTS/TACH_NEN rồi tự vào kho clip của sản phẩm (nhóm "Người tách nền" / "Khác")."""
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
BG_PARTS = ("OUTPUTS", "TACH_NEN")
KINDS = ("text", "bg")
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


def _cutout_module():
    sys.path.insert(0, str(SCRIPTS))
    try:
        import cutout
        return cutout
    finally:
        sys.path.remove(str(SCRIPTS))


def cutout_ready():
    cutout = _cutout_module()
    return importlib.util.find_spec("onnxruntime") is not None and cutout.model_path() is not None


def cutout_engine():
    if importlib.util.find_spec("onnxruntime") is None:
        return ""
    return _cutout_module().model_info()[2]


def mode_for(kind, image):
    if kind == "bg":
        return "cutout" if cutout_ready() else ""
    return "fast" if image and fast_ready() else "" if image else best_mode()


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
    out = {k: job.get(k) for k in ("id", "name", "state", "stage", "pct", "mode", "msg", "at", "kept", "item")}
    out.update(kind=job.get("kind", "text"), image=bool(job.get("image")))
    if job["id"] == CURRENT["id"]:   # chỉ báo xong sau khi hàng đợi đã ghi và nhả việc, không thì "Làm lại" bị từ chối
        out["state"] = "running"
    if out["state"] == "done":
        out["saved"] = job.get("saved", "")
        out["file"] = Path(job.get("saved", "")).name
    return out


def state(kind=""):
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
            if not kind or job.get("kind", "text") == kind:
                jobs.append(public(job))
    return {"mode": best_mode(), "image": fast_ready(), "bg": cutout_ready(), "bgEngine": cutout_engine(), "jobs": sorted(jobs, key=lambda j: -j["at"])}


def clean_keep(raw):
    """X-Keep của tách nền: danh sách vùng giữ nguyên hoặc {"auto": false, "leaf": true, "zones": [...]}.
    Trả (vùng đã kiểm, tự giữ sản phẩm, bỏ lá cây)."""
    if not str(raw or "").strip():
        return [], True, False
    try:
        data = json.loads(raw)
    except ValueError:
        raise ValueError("X-Keep phải là JSON.") from None
    auto, leaf = True, False
    if isinstance(data, dict):
        auto = data.get("auto", True) is not False
        leaf = data.get("leaf") is True
        data = data.get("zones") or []
    if not isinstance(data, list) or len(data) > 20:
        raise ValueError("Tối đa 20 vùng giữ nguyên.")

    def num(value, low, high, name):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ValueError(f"{name} phải là số từ {low} đến {high}.")
        return float(value)

    zones = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("Mỗi vùng giữ nguyên là một đối tượng.")
        zone = {}
        for key in ("t0", "t1"):
            if item.get(key) is not None:
                zone[key] = num(item[key], 0, 3600, key)
        if "rect" in item:
            rect = item["rect"]
            if not isinstance(rect, list) or len(rect) != 4:
                raise ValueError("rect gồm 4 số [trái, trên, phải, dưới] từ 0 đến 1.")
            zone["rect"] = [num(v, 0, 1, "rect") for v in rect]
            if zone["rect"][2] <= zone["rect"][0] or zone["rect"][3] <= zone["rect"][1]:
                raise ValueError("rect phải có phải > trái và dưới > trên.")
        elif "color" in item:
            color = item["color"]
            if not isinstance(color, list) or len(color) != 3:
                raise ValueError("color gồm 3 số [r, g, b] từ 0 đến 255.")
            zone["color"] = [int(num(v, 0, 255, "color")) for v in color]
            zone["tol"] = num(item.get("tol", 28), 1, 80, "tol")
            zone["near"] = num(item.get("near", 30), 0, 200, "near")
        else:
            raise ValueError("Mỗi vùng cần rect hoặc color.")
        zones.append(zone)
    return zones, auto, leaf


def add(stream, length, filename, kind="text", product="", keep=""):
    name = Path(urllib.parse.unquote(filename or "")).name
    suffix = Path(name).suffix.lower()
    kind = kind if kind in KINDS else "text"
    image = suffix in index_library.IMG
    if suffix not in index_library.VID and not image:
        raise ValueError("Chọn video (MP4, MOV…) hoặc ảnh (JPG, PNG).")
    if not 0 < length <= LIMIT:
        raise ValueError("File tối đa 1 GB.")
    zones, auto, leaf = clean_keep(keep) if kind == "bg" else ([], True, False)
    mode = mode_for(kind, image)
    if not mode:
        raise ValueError("Máy này chưa có bộ tách nền." if kind == "bg" else "Máy này chưa có bộ xóa chữ.")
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
    job = {"id": jid, "name": name, "source": "in" + suffix, "at": time.time(), "kind": kind, "image": image, "product": product}
    if zones or not auto or leaf:
        (work / "keep.json").write_text(json.dumps(zones), encoding="utf-8")
        job.update(keep=len(zones), autoProduct=auto, leaf=leaf)
    queue(job, mode)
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
            job.update(state="running", stage="Đang mở bộ tách nền…" if job["mode"] == "cutout" else "Đang mở bộ xóa chữ…")
        try:
            {"pro": run_pro, "cutout": run_cutout}.get(job["mode"], run_fast)(job)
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


def app_python():
    python = Path(sys.executable)
    return python.with_name("python.exe") if python.name.lower() == "pythonw.exe" else python


def out_path(job):
    """File kết quả trong thư mục làm việc: video .mp4 (xóa chữ) / .webm trong suốt (tách nền), ảnh .png."""
    ext = ".png" if job.get("image") else ".webm" if job.get("kind") == "bg" else ".mp4"
    return folder(job["id"]) / ("out" + ext)


def run_fast(job):
    work = folder(job["id"])
    source, out = work / job["source"], out_path(job)
    out.unlink(missing_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    tail = stream(job, [str(app_python()), "-u", str(SCRIPTS / "fast.py"), "--src", str(source), "--out", str(out), "--codec", json.dumps(CODEC)],
                  env, [(r"^DO (\d+)/(\d+)", "Đang dò chữ…", 2, 60), (r"^XOA (\d+)/(\d+)", "Đang xóa chữ…", 60, 99)])
    if "KHONGCHU" in tail:
        job.update(state="nothing", msg="Không thấy chữ chèn trên " + ("ảnh" if job.get("image") else "video") + " này.")
        return
    finish(job, out)


def _cutout_python():
    """Prefer CUDA-enabled onnxruntime-gpu Python (from lipsync venv) for ~8-10x faster full 1080p RVM Pro cutout."""
    if os.environ.get("CLONE_STUDIO_CUTOUT_CPU") != "1":
        try:
            import lipsync_runtime
            py_gpu = lipsync_runtime.venv_python()
            if py_gpu.is_file():
                # Release warm Lip-Sync worker VRAM so CUDA RVM Pro has full headroom
                lipsync_runtime.close_worker()
                return py_gpu
        except Exception:
            pass
    return app_python()


def run_cutout(job):
    work = folder(job["id"])
    source, out = work / job["source"], out_path(job)
    out.unlink(missing_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    py_bin = _cutout_python()
    command = [str(py_bin), "-u", str(SCRIPTS / "cutout.py"), "--src", str(source), "--out", str(out)]
    if job.get("codec"):
        command += ["--codec", str(job["codec"])]
    if (work / "keep.json").is_file():   # vùng giữ nguyên do người dùng / agent chọn
        command += ["--keep", str(work / "keep.json")]
    if job.get("autoProduct") is False:
        command.append("--no-auto-product")
    if job.get("leaf"):
        command.append("--leaf")
    try:
        stream(job, command,
               env, [(r"^TACH (\d+)/(\d+)", "Đang tách người khỏi nền (1080p Studio Pro)…", 2, 99)])
    except Exception:
        # Automatic safe fallback to CPU app_python if GPU venv failed for any reason
        if py_bin != app_python() and not job.get("cancel"):
            out.unlink(missing_ok=True)
            command[0] = str(app_python())
            stream(job, command,
                   env, [(r"^TACH (\d+)/(\d+)", "Đang tách người khỏi nền (CPU)…", 2, 99)])
        else:
            raise
    finish(job, out)


def finish(job, out):
    if job.get("cancel"):
        return
    if not out.is_file() or not out.stat().st_size:
        raise RuntimeError("Không tạo được file kết quả.")
    bg = job.get("kind") == "bg"
    target = paths.ROOT.joinpath(*(BG_PARTS if bg else OUT_PARTS))
    target.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(job["name"]).stem)[:100].strip(" .") or "video"
    tail = "_tach_nen" if bg else "_xoa_chu"
    saved, number = target / (stem + tail + out.suffix), 2
    while saved.exists():
        saved, number = target / f"{stem}{tail}_{number}{out.suffix}", number + 1
    shutil.copyfile(out, saved)
    job.update(state="done", stage="Xong", pct=100, saved=str(saved), msg="")
    if job.get("product"):   # kết quả tự vào kho clip của sản phẩm để dùng lại trong video
        try:
            keep_job(job, job["product"])
        except (ValueError, OSError) as error:
            job["msg"] = "Chưa thêm được vào kho clip: " + str(error)[:160]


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
    mode = mode if mode == "fast" and fast_ready() and job.get("kind", "text") == "text" else mode_for(job.get("kind", "text"), job.get("image"))
    if not mode:
        raise ValueError("Máy này chưa có bộ tách nền." if job.get("kind") == "bg" else "Máy này chưa có bộ xóa chữ.")
    if not (folder(jid) / job["source"]).is_file():
        raise ValueError("Không còn video gốc. Kéo video vào lại nhé.")
    for key in ("saved", "kept", "item"):
        job.pop(key, None)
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
    """Đường dẫn file trước / sau (video hoặc ảnh) để trang xem lại."""
    job = load(jid)
    path = out_path(job) if which == "out" else folder(jid) / job["source"]
    return str(path) if which == "in" or job["state"] == "done" else ""


def saved_file(jid):
    job = load(jid)
    path = Path(job.get("saved") or "")
    if job["state"] != "done" or not path.is_file():
        raise ValueError("Không còn file kết quả (đã bị xóa hay chuyển đi?).")
    return job, path


def keep(jid, product):
    """Đưa kết quả vào kho clip của sản phẩm đang chọn."""
    job, _ = saved_file(jid)
    keep_job(job, product)
    save(job)
    return {"ok": True}


def keep_job(job, product):
    import source_import
    path = Path(job.get("saved") or "")
    bg = job.get("kind") == "bg"
    headers = {"X-Filename": urllib.parse.quote(path.name),
               "X-Media-Meta": urllib.parse.quote(json.dumps({"product": product, "cat": "cutout" if bg else "other"}))}
    with open(path, "rb") as stream_:
        item = source_import.receive(stream_, path.stat().st_size, headers)
    if bg:
        checker_thumb(path, Path(index_library.THUMBS) / (item["id"] + ".jpg"))
    job.update(kept=True, item=item["id"])


def checker_thumb(path, thumb):
    """Ảnh nhỏ trong kho: người trên nền ô cờ (đọc kênh trong suốt; ảnh nhỏ thường của video webm mất phần này)."""
    import cv2
    import numpy as np
    if path.suffix.lower() == ".png":
        rgba = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_UNCHANGED)
    else:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-ss", "1", "-i", str(path), "-frames:v", "1",
                              "-vf", "scale=180:-2", "-f", "rawvideo", "-pix_fmt", "bgra", "-"], capture_output=True,
                             creationflags=NO_WINDOW).stdout
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                "-of", "csv=p=0", str(path)], capture_output=True, text=True, creationflags=NO_WINDOW).stdout
        w, h = (int(v) for v in probe.strip().split(",")[:2])
        th = int(180 * h / w) // 2 * 2
        if len(raw) < 180 * th * 4:
            return
        rgba = np.frombuffer(raw[:180 * th * 4], np.uint8).reshape(th, 180, 4)
    if rgba is None or rgba.ndim != 3 or rgba.shape[2] != 4:
        return
    rgba = cv2.resize(rgba, (180, int(180 * rgba.shape[0] / rgba.shape[1])))
    yy, xx = np.indices(rgba.shape[:2])
    board = np.where(((yy // 12 + xx // 12) % 2)[..., None] == 0, 236, 200).astype(np.float32).repeat(3, 2)
    a = rgba[..., 3:4].astype(np.float32) / 255
    cv2.imwrite(str(thumb), (rgba[..., :3] * a + board * (1 - a)).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 75])


def open_folder(jid="", kind="text"):
    target = saved_file(jid)[1].parent if jid else paths.ROOT.joinpath(*(BG_PARTS if kind == "bg" else OUT_PARTS))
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
        return open_folder(jid, str(body.get("kind") or "text"))
    raise ValueError("not found")
