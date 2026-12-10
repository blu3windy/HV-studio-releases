# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
"""Local GPU Lip-Sync runtime, hardware check, and 1-click installer for HV Studio (ByteDance LatentSync 1.5).

Uses a warm persistent GPU worker (`TOOLS/lipsync/worker.py`) kept alive for 15 minutes
so repeated clips skip cold model loading (~5x faster) and automatically frees VRAM
whenever Chatterbox/VieNeu TTS starts or after idle timeout.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GPU_LOCK = threading.Lock()
WORKER_LOCK = threading.Lock()
INSTALL_LOCK = threading.Lock()
WORKER_IDLE_SECONDS = 900

JOBS: dict[str, dict] = {}
_WORKER = {"model": None, "proc": None, "log_fp": None, "last_used": 0.0}
_INSTALL = {"state": "idle", "percent": 0, "stage": "", "error": ""}


def tools_dir() -> Path:
    env = (os.environ.get("HV_LIPSYNC_DIR") or "").strip()
    if env:
        return Path(env)
    candidates = [
        HERE.parents[2] / "TOOLS" / "lipsync" if len(HERE.parents) >= 3 else None,
        Path(r"D:\CreativeVideoFactory\TOOLS\lipsync"),
        HERE / "tools" / "lipsync",
    ]
    for c in candidates:
        if c and c.is_dir():
            return c
    if len(HERE.parents) >= 3 and (HERE.parents[2] / "TOOLS").is_dir():
        return HERE.parents[2] / "TOOLS" / "lipsync"
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    return base / "HVStudio" / "LipSyncTools"


def venv_python() -> Path:
    root = tools_dir()
    return root / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def sync_script() -> Path:
    return tools_dir() / "sync.py"


def worker_script() -> Path:
    return tools_dir() / "worker.py"


def checkpoint_path(model: str = "1.5") -> Path:
    root = tools_dir()
    if model == "1.6":
        for name in ("latentsync_unet_fp16.safetensors", "latentsync_unet.pt"):
            p = root / "checkpoints" / "v1.6" / name
            if p.is_file():
                return p
        return root / "checkpoints" / "v1.6" / "latentsync_unet.pt"
    for name in ("latentsync_unet_fp16.safetensors", "latentsync_unet.pt"):
        p = root / "LatentSync" / "checkpoints" / name
        if p.is_file():
            return p
    return root / "checkpoints" / "v1.5" / "latentsync_unet.pt"


def is_warm() -> bool:
    proc = _WORKER.get("proc")
    return proc is not None and proc.poll() is None


def _free_disk_gb(path: Path) -> float:
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        return round(shutil.disk_usage(probe).free / (1024 ** 3), 1)
    except OSError:
        return 0.0


def _hardware_info() -> dict:
    try:
        import voice_library as vl
        hw = dict(vl.hardware_info())
    except Exception:
        hw = {"accel": "cpu", "gpu": "", "vram_mb": 0, "ram_gb": 0, "cpu_cores": os.cpu_count() or 2}
    hw["free_gb"] = _free_disk_gb(tools_dir())
    hw["os"] = sys.platform
    hw["has_git"] = bool(shutil.which("git"))
    return hw


def assess_hardware(already_installed: bool = False) -> dict:
    hw = _hardware_info()
    accel = hw.get("accel", "cpu")
    vram_mb = int(hw.get("vram_mb") or 0)
    vram_gb = round(vram_mb / 1024.0, 1) if vram_mb else 0.0
    ram_gb = float(hw.get("ram_gb") or 0)
    free_gb = float(hw.get("free_gb") or 0)
    has_git = bool(hw.get("has_git"))

    checks = [
        {
            "label": "Card đồ họa NVIDIA (CUDA ≥ 6 GB VRAM)",
            "ok": accel == "cuda" and vram_mb >= 5800,
            "detail": (
                f"{hw['gpu']} ({vram_gb:.1f} GB VRAM) — chạy mượt ~3.7 GB VRAM"
                if accel == "cuda" and vram_mb >= 5800
                else (
                    f"{hw['gpu']} ({vram_gb:.1f} GB VRAM) — quá thấp (cần ≥ 6 GB)"
                    if accel == "cuda"
                    else "Chưa có card rời NVIDIA CUDA (Mac/CPU hiện chưa hỗ trợ chạy trực tiếp LatentSync)"
                )
            ),
        },
        {
            "label": "Dung lượng ổ đĩa trống (≥ 10 GB để cài)",
            "ok": already_installed or free_gb >= 10.0,
            "detail": f"Còn trống {free_gb:.1f} GB tại {tools_dir().anchor or tools_dir()}" + (" (đã cài sẵn)" if already_installed else ""),
        },
        {
            "label": "RAM hệ thống (khuyến nghị ≥ 16 GB)",
            "ok": ram_gb <= 0 or ram_gb >= 14.0,
            "detail": f"RAM {ram_gb:.0f} GB" if ram_gb else "Không đọc được thông số RAM",
        },
        {
            "label": "Công cụ nền (Git + Python 3.12)",
            "ok": already_installed or (has_git and sys.version_info >= (3, 10)),
            "detail": f"Python {sys.version_info.major}.{sys.version_info.minor} · {'Đã có Git' if has_git else 'Chưa thấy Git trên PATH'}",
        },
    ]

    level = "ok"
    warning = ""
    if accel != "cuda":
        level = "block"
        warning = "Lip-sync LatentSync bắt buộc cần card rời NVIDIA (CUDA ≥ 6 GB VRAM). Máy không có GPU NVIDIA (hoặc máy Mac) không chạy được tại chỗ."
    elif vram_mb < 5800:
        level = "block"
        warning = f"Card rời chỉ có {vram_gb:.1f} GB VRAM (tối thiểu 6 GB, khuyến nghị 8–12 GB như RTX 3060)."
    elif not already_installed and 0 < free_gb < 10.0:
        level = "block"
        warning = f"Ổ đĩa chỉ còn {free_gb:.1f} GB trống (cần tối thiểu 10 GB cho PyTorch CUDA + trọng số LatentSync)."
    elif not already_installed and not has_git:
        level = "block"
        warning = "Máy chưa có lệnh git trên PATH để tải mã nguồn LatentSync. Cài Git for Windows rồi bấm kiểm tra lại."
    elif vram_mb < 7800:
        level = "warn"
        warning = f"Card {vram_gb:.1f} GB VRAM chạy được LatentSync 1.5 (~3.7 GB VRAM), nên đóng bớt app đồ họa nặng khi xử lý."
    elif 0 < ram_gb < 14.0:
        level = "warn"
        warning = f"RAM máy {ram_gb:.0f} GB (khuyến nghị ≥ 16 GB): nạp model lần đầu có thể hơi chậm."

    badge = (
        f"✔ Đạt chuẩn GPU ({hw['gpu']} · {vram_gb:.0f} GB VRAM)"
        if level == "ok"
        else ("⚠ Chạy được (cần lưu ý cấu hình)" if level == "warn" else "✖ Chưa đủ cấu hình GPU NVIDIA")
    )
    return {"hardware": hw, "level": level, "badge": badge, "warning": warning, "checks": checks}


def _worker_log_path() -> Path:
    folder = HERE / "build"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "lipsync_worker.log"


def _read_worker_err() -> str:
    p = _worker_log_path()
    try:
        return p.read_text(encoding="utf-8", errors="replace").strip()[-600:] if p.is_file() else ""
    except OSError:
        return ""


def _close_worker_unlocked() -> None:
    proc = _WORKER.get("proc")
    log_fp = _WORKER.get("log_fp")
    _WORKER.update(model=None, proc=None, log_fp=None)
    if proc is not None and proc.poll() is None:
        try:
            proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
            proc.stdin.flush()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    if log_fp is not None:
        try:
            log_fp.close()
        except Exception:
            pass


def close_worker() -> None:
    with WORKER_LOCK:
        _close_worker_unlocked()


def _idle_watchdog() -> None:
    while True:
        time.sleep(30)
        with WORKER_LOCK:
            proc = _WORKER.get("proc")
            if proc is not None and not GPU_LOCK.locked() and (time.time() - _WORKER["last_used"] > WORKER_IDLE_SECONDS):
                _close_worker_unlocked()


threading.Thread(target=_idle_watchdog, daemon=True).start()


def status() -> dict:
    root = tools_dir()
    py = venv_python()
    sc = sync_script()
    wk = worker_script()
    ckpt15 = checkpoint_path("1.5")
    ckpt16 = checkpoint_path("1.6")
    whisper = root / "LatentSync" / "checkpoints" / "whisper" / "tiny.pt"
    models = []
    if ckpt15.is_file():
        models.append("1.5")
    if ckpt16.is_file():
        models.append("1.6")
    ready = py.is_file() and sc.is_file() and wk.is_file() and bool(models) and whisper.is_file()
    compat = assess_hardware(already_installed=ready)
    recent_jobs = sorted(JOBS.values(), key=lambda x: x.get("created", 0), reverse=True)[:15]
    return {
        "ok": True,
        "ready": ready,
        "warm": is_warm(),
        "warm_model": _WORKER.get("model") if is_warm() else "",
        "engine": "ByteDance LatentSync 1.6 (512×512 HD)" if "1.6" in models else "ByteDance LatentSync 1.5",
        "models": models,
        "default_model": "1.6" if "1.6" in models else (models[0] if models else ""),
        "has_v16": "1.6" in models,
        "tools_dir": str(root),
        "python": str(py) if py.is_file() else "",
        "script": str(sc) if sc.is_file() else "",
        "size_mb": 8200,
        "busy": GPU_LOCK.locked(),
        "hardware": compat["hardware"],
        "compat": {k: compat[k] for k in ("level", "badge", "warning", "checks")},
        "install": dict(_INSTALL),
        "jobs": recent_jobs,
    }


def _set_install(state: str, percent: int, stage: str, error: str = "") -> None:
    _INSTALL.update(state=state, percent=percent, stage=stage, error=error)


def _patch_latentsync_repo(repo: Path) -> None:
    """Áp dụng các bản vá Windows (không cần decord, dùng imageio-ffmpeg có libx264, chống crash frame mất mặt, cache FaceDetector)."""
    util_py = repo / "latentsync" / "utils" / "util.py"
    if util_py.is_file():
        txt = util_py.read_text("utf-8", errors="ignore")
        if "def _ffmpeg_bin" not in txt:
            txt = txt.replace(
                "from decord import AudioReader, VideoReader",
                "try:\n    from decord import AudioReader, VideoReader\nexcept ImportError:\n    AudioReader = None\n    VideoReader = None",
            )
            txt = txt.replace(
                "import subprocess",
                "import subprocess\nimport tempfile\n\ndef _ffmpeg_bin() -> str:\n    try:\n        import imageio_ffmpeg\n        return imageio_ffmpeg.get_ffmpeg_exe()\n    except Exception:\n        return 'ffmpeg'",
                1,
            )
            txt = re.sub(
                r"def read_video\(video_path: str, change_fps=True, use_decord=True\):.*?return read_video_cv2\(target_video_path\)",
                "def read_video(video_path: str, change_fps=True, use_decord=True):\n"
                "    tmp_ctx = None\n"
                "    if change_fps:\n"
                "        tmp_ctx = tempfile.TemporaryDirectory(prefix='latentsync_fps_')\n"
                "        target_video_path = os.path.join(tmp_ctx.name, 'video.mp4')\n"
                "        subprocess.run([_ffmpeg_bin(), '-loglevel', 'error', '-y', '-nostdin', '-i', str(video_path), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-r', '25', '-crf', '12', target_video_path], check=True)\n"
                "    else:\n"
                "        target_video_path = video_path\n"
                "    try:\n"
                "        if use_decord and VideoReader is not None:\n"
                "            return read_video_decord(target_video_path)\n"
                "        return read_video_cv2(target_video_path)\n"
                "    finally:\n"
                "        if tmp_ctx is not None:\n"
                "            tmp_ctx.cleanup()",
                txt,
                flags=re.S,
            )
            txt = re.sub(
                r"def read_audio\(audio_path: str, audio_sample_rate: int = 16000\):.*?return audio_samples",
                "def read_audio(audio_path: str, audio_sample_rate: int = 16000):\n"
                "    if audio_path is None:\n"
                "        raise ValueError('Audio path is required.')\n"
                "    if AudioReader is not None:\n"
                "        ar = AudioReader(audio_path, sample_rate=audio_sample_rate, mono=True)\n"
                "        return torch.from_numpy(ar[:].asnumpy()).squeeze(0)\n"
                "    res = subprocess.run([_ffmpeg_bin(), '-loglevel', 'error', '-nostdin', '-i', str(audio_path), '-ar', str(audio_sample_rate), '-ac', '1', '-f', 'f32le', 'pipe:1'], capture_output=True, check=True)\n"
                "    return torch.from_numpy(np.frombuffer(res.stdout, dtype=np.float32).copy())",
                txt,
                flags=re.S,
            )
            util_py.write_text(txt, encoding="utf-8")

    pipe_py = repo / "latentsync" / "pipelines" / "lipsync_pipeline.py"
    if pipe_py.is_file():
        txt = pipe_py.read_text("utf-8", errors="ignore")
        if "_cached_ip_key" not in txt:
            txt = txt.replace(
                'mask_image = load_fixed_mask(height, mask_image_path)\n        self.image_processor = ImageProcessor(height, device="cuda", mask_image=mask_image)',
                'if getattr(self, "_cached_ip_key", None) != (height, mask_image_path):\n'
                '            mask_image = load_fixed_mask(height, mask_image_path)\n'
                '            self.image_processor = ImageProcessor(height, device="cuda", mask_image=mask_image)\n'
                '            self._cached_ip_key = (height, mask_image_path)\n'
                '        else:\n'
                '            self.image_processor._last_landmarks3 = None',
            )
        if "synced_video_frames.append(decoded_latents)" in txt:
            txt = txt.replace(
                "synced_video_frames.append(decoded_latents)",
                "synced_video_frames.append(decoded_latents.detach().cpu())\n            torch.cuda.empty_cache()",
            )
        if "-pix_fmt" not in txt:
            txt = re.sub(
                r'command = f"ffmpeg -y -loglevel error -nostdin -i \{os\.path\.join\(temp_dir, \'video\.mp4\'\)\}.*?\n\s*subprocess\.run\(command, shell=True\)',
                'os.makedirs(os.path.dirname(os.path.abspath(video_out_path)), exist_ok=True)\n'
                '        try:\n'
                '            import imageio_ffmpeg\n'
                '            ff = imageio_ffmpeg.get_ffmpeg_exe()\n'
                '        except Exception:\n'
                '            ff = "ffmpeg"\n'
                '        subprocess.run([ff, "-y", "-loglevel", "error", "-nostdin", "-i", os.path.join(temp_dir, "video.mp4"), "-i", os.path.join(temp_dir, "audio.wav"), "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(video_out_path)], check=True)',
                txt,
                flags=re.S,
            )
        pipe_py.write_text(txt, encoding="utf-8")

    ip_py = repo / "latentsync" / "utils" / "image_processor.py"
    if ip_py.is_file():
        txt = ip_py.read_text("utf-8", errors="ignore")
        if "_last_landmarks3" not in txt:
            txt = txt.replace(
                "            self.face_detector = FaceDetector(device=device)\n",
                "            self.face_detector = FaceDetector(device=device)\n        self._last_landmarks3 = None\n",
            )
            txt = txt.replace(
                '        bbox, landmark_2d_106 = self.face_detector(image)\n        if bbox is None:\n            raise RuntimeError("Face not detected")',
                '        bbox, landmark_2d_106 = self.face_detector(image)\n'
                '        if bbox is None:\n'
                '            bbox, landmark_2d_106 = self.face_detector(image, threshold=0.25)\n'
                '        if bbox is None:\n'
                '            if self._last_landmarks3 is None:\n'
                '                raise RuntimeError("Không phát hiện được khuôn mặt trong video.")\n'
                '            landmarks3 = self._last_landmarks3',
            )
            ip_py.write_text(txt, encoding="utf-8")


def _download_file(url: str, dst: Path, pct_start: int, pct_end: int, label: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size > 1_000_000:
        return
    tmp = dst.with_suffix(dst.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "HVStudio/1.8"})
    with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = r.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total > 0:
                frac = min(1.0, got / total)
                pct = int(pct_start + (pct_end - pct_start) * frac)
                _set_install("installing", pct, f"{label} ({got / 1e6:.0f}/{total / 1e6:.0f} MB)…")
    tmp.replace(dst)


def start_install(force: bool = False, target_model: str = "auto") -> dict:
    with INSTALL_LOCK:
        if _INSTALL["state"] == "installing":
            return {"ok": True, "install": dict(_INSTALL)}
        st = status()
        want_v16 = (target_model == "1.6") or (target_model == "auto" and int((st.get("hardware") or {}).get("vram_mb") or 0) >= 9500)
        if st["ready"] and (not want_v16 or st.get("has_v16")):
            _set_install("done", 100, f"Đã cài sẵn {st['engine']}.")
            return {"ok": True, "already_ready": True, "install": dict(_INSTALL)}
        if not force and st["compat"]["level"] == "block":
            raise ValueError(st["compat"]["warning"])
        lbl_ver = "LatentSync 1.6 (512×512 HD)" if want_v16 else "LatentSync 1.5"
        _set_install("installing", 2, f"Đang chuẩn bị cài đặt Lip-sync ({lbl_ver})…")

    def _run():
        try:
            root = tools_dir()
            root.mkdir(parents=True, exist_ok=True)
            repo = root / "LatentSync"
            venv = root / "venv"
            py = venv_python()
            env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}

            # 1. Clone LatentSync
            if not (repo / ".git").is_dir():
                _set_install("installing", 6, "Đang tải mã nguồn ByteDance LatentSync…")
                subprocess.run(
                    ["git", "clone", "--depth", "1", "https://github.com/bytedance/LatentSync.git", str(repo)],
                    check=True, capture_output=True, text=True, env=env, creationflags=NO_WINDOW,
                )
            _patch_latentsync_repo(repo)

            # Copy local runner templates if running on fresh machine
            for fname in ("worker.py", "sync.py"):
                dst = root / fname
                if not dst.is_file():
                    src_tpl = HERE.parents[2] / "TOOLS" / "lipsync" / fname if len(HERE.parents) >= 3 else None
                    if src_tpl and src_tpl.is_file():
                        shutil.copy2(src_tpl, dst)

            # 2. Create venv & PyTorch CUDA
            if not py.is_file():
                _set_install("installing", 14, "Đang tạo môi trường Python riêng cho Lip-sync…")
                subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True, creationflags=NO_WINDOW)
            _set_install("installing", 22, "Đang cài PyTorch CUDA 12.4 (~2.5 GB)…")
            subprocess.run(
                [str(py), "-m", "pip", "install", "--upgrade", "pip"],
                check=True, capture_output=True, env=env, creationflags=NO_WINDOW,
            )
            subprocess.run(
                [str(py), "-m", "pip", "install", "torch==2.6.0", "torchvision==0.21.0",
                 "--index-url", "https://download.pytorch.org/whl/cu124"],
                check=True, capture_output=True, text=True, env=env, creationflags=NO_WINDOW,
            )

            # 3. Install core inference deps
            _set_install("installing", 42, "Đang cài Diffusers, ONNX Runtime GPU, DeepCache…")
            pkgs = [
                "diffusers==0.32.2", "transformers==4.48.0", "accelerate==0.26.1",
                "einops==0.7.0", "omegaconf==2.3.0", "opencv-python",
                "librosa==0.10.1", "soundfile", "imageio>=2.33", "imageio-ffmpeg==0.5.1",
                "kornia==0.8.0", "onnxruntime-gpu==1.21.0", "DeepCache==0.1.1",
                "huggingface-hub==0.30.2", "scikit-image>=0.25", "albumentations",
                "matplotlib", "tqdm", "scipy", "easydict", "prettytable",
                "ffmpeg-python==0.2.0", "onnx",
            ]
            subprocess.run(
                [str(py), "-m", "pip", "install", *pkgs],
                check=True, capture_output=True, text=True, env=env, creationflags=NO_WINDOW,
            )

            # 4. Install pure-Python insightface (no C++ compiler required)
            _set_install("installing", 56, "Đang cài InsightFace nhận diện khuôn mặt (không cần Visual Studio)…")
            with tempfile.TemporaryDirectory(prefix="hv_ins_") as td:
                tdp = Path(td)
                subprocess.run([str(py), "-m", "pip", "download", "--no-deps", "insightface==0.7.3", "-d", str(tdp)],
                               check=True, capture_output=True, env=env, creationflags=NO_WINDOW)
                tgz = next(tdp.glob("insightface-*.tar.gz"))
                with tarfile.open(tgz) as tf:
                    tf.extractall(tdp)
                src = next(tdp.glob("insightface-*"))
                sp = src / "setup.py"
                sp.write_text(re.sub(r"ext_modules\s*=\s*cythonize\(extensions\)", "ext_modules=[]", sp.read_text("utf-8")), encoding="utf-8")
                subprocess.run([str(py), "-m", "pip", "install", "--no-deps", "--no-build-isolation", str(src)],
                               check=True, capture_output=True, env=env, creationflags=NO_WINDOW)
            init_py = venv / "Lib" / "site-packages" / "insightface" / "app" / "__init__.py"
            if init_py.is_file():
                itxt = init_py.read_text("utf-8", errors="ignore")
                if "try:" not in itxt:
                    itxt = itxt.replace("from .mask_renderer import *", "try:\n    from .mask_renderer import *\nexcept Exception:\n    pass")
                    init_py.write_text(itxt, encoding="utf-8")

            # 5. Download LatentSync weights (1.6 512x512 HD on >=10GB VRAM, or 1.5 on 6-8GB) & convert FP16 safetensors
            ckpt_dir = (root / "checkpoints" / "v1.6") if want_v16 else (repo / "checkpoints")
            hf_repo = "ByteDance/LatentSync-1.6" if want_v16 else "ByteDance/LatentSync-1.5"
            _download_file(
                f"https://huggingface.co/{hf_repo}/resolve/main/latentsync_unet.pt",
                ckpt_dir / "latentsync_unet.pt", 60, 86, f"Đang tải trọng số {lbl_ver}",
            )
            _download_file(
                f"https://huggingface.co/{hf_repo}/resolve/main/whisper/tiny.pt",
                repo / "checkpoints" / "whisper" / "tiny.pt", 86, 89, "Đang tải Whisper audio encoder",
            )
            fp16_st = ckpt_dir / "latentsync_unet_fp16.safetensors"
            if not fp16_st.is_file():
                _set_install("installing", 90, "Đang tối ưu trọng số FP16 safetensors (tăng tốc nạp model)…")
                conv_code = (
                    "import torch; from safetensors.torch import save_file; "
                    f"c=torch.load(r'{ckpt_dir / 'latentsync_unet.pt'}', map_location='cpu', weights_only=True); "
                    "sd=c['state_dict'] if 'state_dict' in c else c; "
                    f"save_file({{k:(v.half().contiguous() if v.is_floating_point() else v.contiguous()) for k,v in sd.items()}}, r'{fp16_st}')"
                )
                subprocess.run([str(py), "-X", "utf8", "-c", conv_code], check=True, capture_output=True, env=env, creationflags=NO_WINDOW)

            # 6. Pre-download buffalo_l & sd-vae-ft-mse
            _set_install("installing", 95, "Đang tải model nhận diện mặt buffalo_l & bộ giải mã VAE…")
            init_code = (
                f"import os, sys, torch; os.chdir(r'{repo}'); sys.path.insert(0, os.getcwd()); "
                "from diffusers import AutoencoderKL; AutoencoderKL.from_pretrained('stabilityai/sd-vae-ft-mse', torch_dtype=torch.float16); "
                "from latentsync.utils.face_detector import FaceDetector; FaceDetector(device='cuda')"
            )
            subprocess.run([str(py), "-X", "utf8", "-c", init_code], check=True, capture_output=True, env=env, creationflags=NO_WINDOW)

            _set_install("done", 100, f"Đã cài xong Lip-sync GPU ({lbl_ver}) — sẵn sàng chạy!")
        except Exception as exc:
            msg = str(exc)
            if isinstance(exc, subprocess.CalledProcessError):
                msg = ((exc.stderr or "") + "\n" + (exc.stdout or "")).strip()[-400:] or msg
            _set_install("error", 0, "Cài đặt bị lỗi.", msg)

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True, "install": dict(_INSTALL)}


def _free_tts_vram() -> None:
    try:
        import voice_runtime
        voice_runtime.close_worker()
    except Exception:
        pass


def _ensure_worker(model: str):
    with WORKER_LOCK:
        proc = _WORKER.get("proc")
        if _WORKER.get("model") == model and proc is not None and proc.poll() is None:
            _WORKER["last_used"] = time.time()
            return proc
        _close_worker_unlocked()
        _free_tts_vram()
        py = venv_python()
        wk = worker_script()
        if not py.is_file() or not wk.is_file():
            raise RuntimeError(f"Thiếu worker Lip-sync tại {wk}")
        env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}
        log_fp = open(_worker_log_path(), "w", encoding="utf-8", errors="replace")
        proc = subprocess.Popen(
            [str(py), "-X", "utf8", "-u", str(wk), model],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log_fp,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            creationflags=NO_WINDOW,
        )
        line = proc.stdout.readline().strip()
        if not line:
            log_fp.flush()
            err = _read_worker_err()
            proc.kill()
            log_fp.close()
            raise RuntimeError(f"Không khởi động được worker Lip-sync: {err}")
        info = json.loads(line)
        if not info.get("ready"):
            proc.kill()
            log_fp.close()
            raise RuntimeError(f"Worker Lip-sync báo lỗi: {info}")
        _WORKER.update(model=model, proc=proc, log_fp=log_fp, last_used=time.time())
        return proc


def _ffmpeg_for_trim() -> tuple[str, list[str]]:
    cand = sorted((tools_dir() / "venv" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries").glob("ffmpeg*.exe"))
    if cand:
        return str(cand[0]), ["-c:v", "libx264", "-crf", "12"]
    return "ffmpeg", ["-c:v", "h264_nvenc", "-cq", "14"]


def _trim_video(src: Path, dst: Path, start_sec: float | None, duration_sec: float | None) -> None:
    ff, enc = _ffmpeg_for_trim()
    cmd = [ff, "-y", "-loglevel", "error", "-nostdin"]
    if start_sec is not None and start_sec > 0:
        cmd += ["-ss", f"{start_sec:.3f}"]
    cmd += ["-i", str(src)]
    if duration_sec is not None and duration_sec > 0:
        cmd += ["-t", f"{duration_sec:.3f}"]
    cmd += [*enc, "-pix_fmt", "yuv420p", "-r", "25", "-an", str(dst)]
    subprocess.run(cmd, check=True, capture_output=True, creationflags=NO_WINDOW)


def save_upload(raw_bytes: bytes, filename: str, role: str = "video") -> dict:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename or "file").name).strip("._") or f"{role}.bin"
    up_dir = HERE / "build" / "lipsync_uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    dst = up_dir / f"{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}_{clean}"
    dst.write_bytes(raw_bytes)
    dur = 0.0
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(dst)],
            creationflags=NO_WINDOW, timeout=10,
        ).decode("utf-8", errors="ignore").strip()
        dur = round(float(out), 2) if out else 0.0
    except Exception:
        pass
    return {"ok": True, "path": str(dst), "name": Path(filename or clean).name, "role": role, "size": len(raw_bytes), "duration": dur}


def run_sync(
    video_path: str,
    audio_path: str,
    out_path: str = "",
    *,
    model: str = "auto",
    quality: str = "studio",
    steps: int | None = None,
    guidance: float = 1.5,
    seed: int = 1247,
    deepcache: bool | None = None,
    mouth_restore: bool = True,
    target_fps: int = 25,
    crf: int = 13,
    start_sec: float | None = None,
    duration_sec: float | None = None,
) -> dict:
    st = status()
    if not st["ready"]:
        raise RuntimeError(f"Chưa cài xong bộ Lip-sync GPU tại {st['tools_dir']}.")

    vin = Path(str(video_path or "").strip().strip('"')).resolve()
    ain = Path(str(audio_path or "").strip().strip('"')).resolve()
    if not vin.is_file():
        raise ValueError(f"Không tìm thấy file video: {vin}")
    if not ain.is_file():
        raise ValueError(f"Không tìm thấy file audio: {ain}")

    if str(out_path or "").strip():
        vout = Path(str(out_path).strip().strip('"')).resolve()
    else:
        out_dir = HERE / "out" / "lipsync"
        out_dir.mkdir(parents=True, exist_ok=True)
        vout = out_dir / f"lipsync_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.mp4"
    vout.parent.mkdir(parents=True, exist_ok=True)

    q_mode = str(quality or "studio").lower()
    if steps is None:
        steps = 18 if q_mode == "fast" else 25
    if deepcache is None:
        deepcache = (q_mode == "fast")
    steps = max(5, min(50, int(steps)))
    guidance = max(1.0, min(3.5, float(guidance)))
    target_fps = 30 if int(target_fps or 25) == 30 else 25
    crf = max(10, min(22, int(crf or 13)))

    req_model = str(model or "auto").strip()
    if req_model == "auto":
        model = "1.6" if "1.6" in st["models"] else "1.5"
    else:
        model = "1.6" if req_model == "1.6" and "1.6" in st["models"] else "1.5"

    t0 = time.time()
    was_warm = is_warm()
    with GPU_LOCK:
        tmp_ctx = None
        actual_vin = vin
        try:
            if (start_sec is not None and start_sec > 0) or (duration_sec is not None and duration_sec > 0):
                tmp_ctx = tempfile.TemporaryDirectory(prefix="hv_ls_trim_")
                actual_vin = Path(tmp_ctx.name) / "trimmed.mp4"
                _trim_video(vin, actual_vin, start_sec, duration_sec)

            proc = _ensure_worker(model)
            req = {
                "video": str(actual_vin),
                "audio": str(ain),
                "out": str(vout),
                "steps": steps,
                "guidance": guidance,
                "seed": int(seed),
                "deepcache": bool(deepcache),
                "mouth_restore": bool(mouth_restore),
                "target_fps": target_fps,
                "crf": crf,
            }
            proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            resp_line = proc.stdout.readline().strip()
            _WORKER["last_used"] = time.time()
            if not resp_line:
                close_worker()
                raise RuntimeError("Worker Lip-sync bị ngắt giữa chừng: " + _read_worker_err())
            res = json.loads(resp_line)
            if not res.get("ok") or not vout.is_file():
                raise RuntimeError("Lip-sync lỗi: " + str(res.get("error") or _read_worker_err()))

            return {
                "ok": True,
                "out": str(vout),
                "size": vout.stat().st_size,
                "model": f"LatentSync-{model}",
                "quality": q_mode,
                "steps": steps,
                "guidance": guidance,
                "deepcache": bool(deepcache),
                "mouth_restore": bool(mouth_restore),
                "target_fps": target_fps,
                "warm": was_warm,
                "infer_sec": res.get("infer_sec"),
                "elapsed_sec": round(time.time() - t0, 2),
                "peak_vram": res.get("peak_vram", ""),
            }
        finally:
            if tmp_ctx is not None:
                tmp_ctx.cleanup()


def start_job(body: dict) -> dict:
    vin = str(body.get("video") or body.get("video_mp4") or "").strip().strip('"')
    ain = str(body.get("audio") or body.get("audio_wav") or "").strip().strip('"')
    if not vin or not Path(vin).is_file():
        raise ValueError("Chưa chọn file video hợp lệ.")
    if not ain or not Path(ain).is_file():
        raise ValueError("Chưa chọn file audio lời thoại mới hợp lệ.")

    job_id = "ls_" + uuid.uuid4().hex[:10]
    JOBS[job_id] = {
        "id": job_id,
        "status": "queued",
        "stage": "Đang xếp hàng trên GPU…",
        "video_in": str(Path(vin).resolve()),
        "video_name": Path(vin).name,
        "audio_in": str(Path(ain).resolve()),
        "audio_name": Path(ain).name,
        "product": str(body.get("product") or ""),
        "kept": False,
        "created": time.time(),
    }

    def _worker():
        JOBS[job_id]["status"] = "running"
        JOBS[job_id]["stage"] = "Đang khớp khẩu hình trên GPU (lần đầu nạp model ~2–3 phút, lần sau ~50 giây)…" if not is_warm() else "Đang khớp khẩu hình trên GPU (~45–60 giây)…"
        try:
            res = run_sync(
                vin,
                ain,
                body.get("out") or body.get("out_mp4") or "",
                model=str(body.get("model", "auto")),
                quality=str(body.get("quality", "studio")),
                steps=int(body["steps"]) if body.get("steps") not in (None, "") else None,
                guidance=float(body.get("guidance", 1.5)),
                seed=int(body.get("seed", 1247)),
                deepcache=bool(body["deepcache"]) if body.get("deepcache") not in (None, "") else None,
                mouth_restore=bool(body.get("mouth_restore", True)),
                target_fps=int(body.get("target_fps", body.get("fps", 25)) or 25),
                crf=int(body.get("crf", 13) or 13),
                start_sec=float(body["start_sec"]) if body.get("start_sec") not in (None, "") else None,
                duration_sec=float(body["duration_sec"]) if body.get("duration_sec") not in (None, "") else None,
            )
            JOBS[job_id].update(
                status="done",
                stage="Hoàn tất",
                out_path=res["out"],
                out_file=Path(res["out"]).name,
                result=res,
                finished=time.time(),
            )
        except Exception as exc:
            JOBS[job_id].update(status="error", stage="Lỗi", error=str(exc), finished=time.time())

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "job_id": job_id, "status": "queued", "job": JOBS[job_id]}


def get_job(job_id: str) -> dict:
    j = JOBS.get(str(job_id or ""))
    if not j:
        return {"ok": False, "error": "Không tìm thấy tác vụ lip-sync."}
    return {"ok": True, **j}


def job_file(job_id: str, which: str) -> str:
    j = JOBS.get(str(job_id or ""))
    if not j:
        return ""
    if which == "in":
        return j.get("video_in") or ""
    if which == "out":
        return j.get("out_path") or ""
    return ""
