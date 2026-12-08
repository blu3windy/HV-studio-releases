"""Runtime chạy nền cho giọng đọc AI (giữ ấm GPU worker 30 phút, pre-warm, cache tốc độ FFmpeg atempo & Piper)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW_CACHE = HERE / "build" / "tts_raw"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SPEAK_LOCK = threading.Lock()
WORKER_LOCK = threading.Lock()
WORKER_IDLE_SECONDS = 1800

_ACTIVE_WORKER = {"engine": None, "proc": None, "last_used": 0.0}
_WARMING = {"engine": None}


def is_warm(engine):
    proc = _ACTIVE_WORKER.get("proc")
    return _ACTIVE_WORKER.get("engine") == engine and proc is not None and proc.poll() is None


def is_warming(engine):
    return _WARMING.get("engine") == engine


def _worker_log_path(engine):
    folder = HERE / "build"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"voice_worker_{engine}.log"


def _read_worker_err(engine):
    p = _worker_log_path(engine)
    try:
        return p.read_text(encoding="utf-8", errors="replace").strip()[-500:] if p.is_file() else ""
    except OSError:
        return ""


def _close_worker_unlocked():
    proc = _ACTIVE_WORKER.get("proc")
    log_fp = _ACTIVE_WORKER.pop("log_fp", None)
    _ACTIVE_WORKER["engine"] = None
    _ACTIVE_WORKER["proc"] = None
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


def close_worker():
    with WORKER_LOCK:
        _close_worker_unlocked()


def _idle_watchdog():
    while True:
        time.sleep(30)
        with WORKER_LOCK:
            proc = _ACTIVE_WORKER.get("proc")
            if proc is not None and time.time() - _ACTIVE_WORKER["last_used"] > WORKER_IDLE_SECONDS:
                _close_worker_unlocked()


threading.Thread(target=_idle_watchdog, daemon=True).start()


def _ensure_worker_unlocked(engine, vl):
    proc = _ACTIVE_WORKER.get("proc")
    if _ACTIVE_WORKER.get("engine") == engine and proc is not None and proc.poll() is None:
        _ACTIVE_WORKER["last_used"] = time.time()
        return proc
    _close_worker_unlocked()
    try:
        import lipsync_runtime
        lipsync_runtime.close_worker()
    except Exception:
        pass
    py = vl._venv_python(engine)
    if not py.is_file():
        raise RuntimeError(f"Bộ giọng {engine} chưa được cài. Hãy bấm nút “Cài model 1-click” trong mục Giọng đọc.")
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}
    spec = vl.PACK_SPECS["pack:" + engine]
    if all(vl._hf_repo_cached(r) for r in spec["hf_repos"]):
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    for hf_cand in (vl.ssd_tools_root() / "hf_cache", vl.tools_root() / "hf_cache"):
        if (hf_cand / "hub").is_dir() and not all(
            (Path.home() / ".cache" / "huggingface" / "hub" / r / "snapshots").is_dir() for r in spec["hf_repos"]
        ):
            env["HF_HOME"] = str(hf_cand)
            break
    log_fp = open(_worker_log_path(engine), "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        [str(py), "-X", "utf8", str(HERE / "voice_worker.py"), engine],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log_fp,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        env=env, creationflags=NO_WINDOW,
    )
    line = proc.stdout.readline().strip()
    if not line:
        log_fp.flush()
        err = _read_worker_err(engine)
        proc.kill()
        log_fp.close()
        raise RuntimeError(f"Worker giọng {engine} không khởi động được: {err}")
    hello = json.loads(line)
    if not hello.get("ready"):
        proc.kill()
        log_fp.close()
        raise RuntimeError(hello.get("error") or f"Không nạp được model {engine}.")
    _ACTIVE_WORKER.update(engine=engine, proc=proc, log_fp=log_fp, last_used=time.time())
    return proc


def prewarm(voice_or_engine, vl):
    """Nạp ngầm worker giọng AI lên GPU ở luồng nền — tới lúc bấm Đọc/Dựng là chạy tức thì."""
    s = str(voice_or_engine or "")
    if s in ("vieneu", "chatterbox"):
        engine = s
    elif s.startswith("vieneu:"):
        engine = "vieneu"
    elif s.startswith("chatterbox:"):
        engine = "chatterbox"
    else:
        return {"ok": False, "reason": "not_neural"}
    if not vl.pack_installed("pack:" + engine):
        return {"ok": False, "reason": "not_installed"}
    if is_warm(engine):
        _ACTIVE_WORKER["last_used"] = time.time()
        return {"ok": True, "state": "warm", "engine": engine}
    if is_warming(engine):
        return {"ok": True, "state": "warming", "engine": engine}

    def _bg():
        _WARMING["engine"] = engine
        try:
            with WORKER_LOCK:
                _ensure_worker_unlocked(engine, vl)
        except Exception:
            pass
        finally:
            if _WARMING.get("engine") == engine:
                _WARMING["engine"] = None

    threading.Thread(target=_bg, daemon=True).start()
    return {"ok": True, "state": "warming", "engine": engine}


def _worker_infer(engine, payload, vl):
    with WORKER_LOCK:
        proc = _ensure_worker_unlocked(engine, vl)
        try:
            proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            reply_line = proc.stdout.readline().strip()
        except Exception as exc:
            _close_worker_unlocked()
            raise RuntimeError(f"Mất kết nối với bộ đọc {engine}: {exc}") from exc
        if not reply_line:
            err = _read_worker_err(engine)
            _close_worker_unlocked()
            raise RuntimeError(f"Bộ đọc {engine} dừng đột ngột: {err}")
        _ACTIVE_WORKER["last_used"] = time.time()
        reply = json.loads(reply_line)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error") or f"Lỗi tổng hợp giọng {engine}.")
        return reply


def rate_percent(rate):
    match = re.fullmatch(r"([+-]?\d{1,3})%?", str(rate or "+0%").strip())
    return max(-50, min(100, int(match[1]))) if match else 0


def _atempo_chain(factor):
    parts = []
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        parts.append("atempo=0.5")
        factor /= 0.5
    parts.append(f"atempo={factor:.4f}")
    return ",".join(parts)


def _apply_rate_wav(src_wav, target_wav, pct):
    if pct == 0:
        shutil.copyfile(src_wav, target_wav)
        return
    factor = max(0.5, min(2.0, 1.0 + pct / 100.0))
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src_wav),
         "-af", _atempo_chain(factor), str(target_wav)],
        capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW,
    )
    if res.returncode != 0:
        raise RuntimeError("Không chỉnh được tốc độ giọng đọc: " + res.stderr.strip()[-200:])


@lru_cache(maxsize=2)
def _load_piper_voice(weights_str, config_str):
    from piper import PiperVoice

    with open(config_str, encoding="utf-8") as stream:
        settings = json.load(stream).get("inference", {})
    return PiperVoice.load(Path(weights_str), config_path=Path(config_str)), settings


def synthesize(text, voice, rate, target, vl):
    if str(voice or "").startswith(("vieneu:", "chatterbox:")):
        custom = vl._custom_voice_map().get(voice)
        if custom:
            engine = custom["engine"]
            payload = {"text": text, "ref": custom["ref"]}
            if engine == "chatterbox":
                payload.update(lang=custom["lang"], exag=0.62, cfg=0.42)
        elif voice in vl.VIENEU_VOICES:
            engine = "vieneu"
            payload = {"text": text, "voice": voice.split(":", 1)[1]}
        elif voice in vl.CHATTERBOX_VOICES:
            engine = "chatterbox"
            _, lang, _, _, _, exag, cfg = vl.CHATTERBOX_VOICES[voice]
            payload = {"text": text, "lang": lang, "exag": exag, "cfg": cfg}
        else:
            raise ValueError("Giọng AI này chưa có trong thư viện Studio.")

        if not vl.pack_installed("pack:" + engine):
            raise RuntimeError(f"Model {vl.PACK_SPECS['pack:' + engine]['name']} chưa cài. Hãy bấm nút “⬇ Cài model 1-click”.")

        RAW_CACHE.mkdir(parents=True, exist_ok=True)
        raw_key = hashlib.md5(json.dumps({"v": voice, **payload}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        raw_wav = RAW_CACHE / f"{raw_key}.wav"
        if not raw_wav.is_file() or raw_wav.stat().st_size < 256:
            with tempfile.NamedTemporaryFile(dir=RAW_CACHE, suffix=".wav", delete=False) as tmp:
                pending = Path(tmp.name)
            try:
                _worker_infer(engine, {**payload, "out": str(pending)}, vl)
                if not pending.is_file() or pending.stat().st_size < 256:
                    raise RuntimeError("File giọng tạo ra bị rỗng.")
                os.replace(pending, raw_wav)
            finally:
                pending.unlink(missing_ok=True)
        _apply_rate_wav(raw_wav, target, rate_percent(rate))
        return

    from piper import SynthesisConfig

    if voice not in vl.LOCAL:
        raise ValueError("Giọng này chưa có trong thư viện Studio.")
    _, model, *speaker = voice.split(":")
    if not vl.installed(model):
        raise RuntimeError("Model Piper chưa tải xong. Mở mục Giọng đọc để bấm Tải model 1-click.")
    weights, config = vl.model_paths(model)
    with SPEAK_LOCK:
        piper_voice, settings = _load_piper_voice(str(weights), str(config))
        syn = SynthesisConfig(speaker_id=int(speaker[0]) if speaker else None,
                              length_scale=settings.get("length_scale", 1.0) / (1 + rate_percent(rate) / 100),
                              normalize_audio=False)
        with wave.open(str(target), "wb") as output:
            piper_voice.synthesize_wav(text, output, syn_config=syn)
