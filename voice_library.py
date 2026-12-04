"""Curated TTS voices and verified local Piper downloads."""

import hashlib
import json
import os
import re
import tempfile
import threading
import urllib.request
import wave
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "data" / "voices"
HF = "https://huggingface.co/rhasspy/piper-voices"
REVISION = "e9c8a39444359388adaa94255becb37a5a2b8e51"
SAMPLE_TEXT = "Te cuento lo que pasó. Al principio me preocupé, pero después entendí qué estaba pasando."

# Subdirectory, declared dataset license, model size and checksums at the pinned revision.
MODELS = {
    "es_MX-claude-high": ("es/es_MX/claude/high", "Apache-2.0", 63122309,
                         "cb1966e0ff20ca3aa010f6c9a0ce296a", "36882201922fabb409f18d284af3eddd"),
    "es_MX-ald-medium": ("es/es_MX/ald/medium", "Unlicense", 63221984,
                         "3b9af44658b3912214dd6397d5089764", "c2d1d1645f4b64eb0b18692fda751d81"),
    "es_AR-daniela-high": ("es/es_AR/daniela/high", "CC BY-SA 4.0", 114199011,
                           "e373fb657c93877dbc438badeadff4cb", "b68d699a1779d98ee94c0cd9a08ba95b"),
    "es_ES-sharvard-medium": ("es/es_ES/sharvard/medium", "CC BY 3.0", 76753841,
                                "f1c228def498dbfefe3b946369510748", "aa08e0069d839544e3384e39cc9f8b98"),
    "es_ES-davefx-medium": ("es/es_ES/davefx/medium", "CC0", 63221984,
                             "0e0aa6d60c4cf692f86c27ee31801e01", "8e9cb5395dc87dea98b87406b407c963"),
}
EDGE = {
    "es-PE-CamilaNeural": ("Camila", "Peru · nữ", "Gợi ý thử trước · tốc độ +10–12%"),
    "es-VE-PaolaNeural": ("Paola", "Venezuela · nữ", "Tông cao hơn · thử tốc độ +20–25%"),
    "es-MX-DaliaNeural": ("Dalia", "Mexico · nữ", "Thử tốc độ +15–20% cho nhịp kể nhanh"),
    "es-US-PalomaNeural": ("Paloma", "Hoa Kỳ · Tây Ban Nha · nữ", "So tông nữ LatAm và nhịp kể"),
    "es-MX-JorgeNeural": ("Jorge", "Mexico · nam", "Giọng đang có trong dự án mẫu"),
    "es-US-AlonsoNeural": ("Alonso", "Hoa Kỳ · Tây Ban Nha · nam", ""),
    "es-ES-AlvaroNeural": ("Álvaro", "Tây Ban Nha · nam", ""),
    "en-US-GuyNeural": ("Guy", "Hoa Kỳ · tiếng Anh · nam", ""),
}
LOCAL = {
    "piper:es_AR-daniela-high": ("Daniela", "Argentina · nữ", "Giọng nữ chạy offline"),
    "piper:es_MX-claude-high": ("Claude", "Mexico", "Piper high"),
    "piper:es_MX-ald-medium": ("Ald", "Mexico", "Piper medium"),
    "piper:es_ES-sharvard-medium:1": ("Sharvard F", "Tây Ban Nha · nữ", "Cách phát âm Tây Ban Nha"),
    "piper:es_ES-sharvard-medium:0": ("Sharvard M", "Tây Ban Nha · nam", ""),
    "piper:es_ES-davefx-medium": ("DaveFX", "Tây Ban Nha", ""),
}
DOWNLOADS = {}
DOWNLOAD_LOCK = threading.Lock()
SPEAK_LOCK = threading.Lock()


def model_paths(model):
    directory = ROOT / model
    return directory / (model + ".onnx"), directory / (model + ".onnx.json")


def installed(model):
    weights, config = model_paths(model)
    try:
        return weights.stat().st_size == MODELS[model][2] and 0 < config.stat().st_size < 128 * 1024
    except OSError:
        return False


def catalog():
    voices = [
        dict(id=key, name=name, locale=locale, hint=hint, engine="edge", state="ready")
        for key, (name, locale, hint) in EDGE.items()
    ]
    for key, (name, locale, hint) in LOCAL.items():
        model = key.split(":")[1]
        folder, license_name, size, *_ = MODELS[model]
        download = DOWNLOADS.get(model, {})
        voices.append(dict(id=key, name=name, locale=locale, hint=hint, engine="piper", model=model,
                           size=size, license=license_name, card=f"{HF}/blob/{REVISION}/{folder}/MODEL_CARD",
                           **(dict(state="ready") if installed(model) else dict(state="missing") | download)))
    return {"voices": voices, "sample": SAMPLE_TEXT}


def _fetch_file(url, path, expected, max_size, progress=None):
    digest = hashlib.md5()
    size = 0
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "CloneStudio/1.0"})
            with urllib.request.urlopen(request, timeout=35) as stream:
                while chunk := stream.read(128 * 1024):
                    size += len(chunk)
                    if size > max_size:
                        raise RuntimeError("Tệp tải về vượt kích thước trong thư viện.")
                    digest.update(chunk)
                    tmp.write(chunk)
                    if progress:
                        progress(size)
            if digest.hexdigest() != expected:
                raise RuntimeError("Tệp tải về không khớp checksum của model.")
            tmp.close()
            os.replace(pending, path)
        finally:
            tmp.close()
            pending.unlink(missing_ok=True)


def download_model(model):
    folder, _, size, model_hash, config_hash = MODELS[model]
    if installed(model):
        return
    weights, config = model_paths(model)
    weights.parent.mkdir(parents=True, exist_ok=True)
    root = f"{HF}/resolve/{REVISION}/{folder}"
    _fetch_file(f"{root}/{config.name}", config, config_hash, 128 * 1024)
    _fetch_file(f"{root}/{weights.name}", weights, model_hash, size,
                lambda got: DOWNLOADS.update({model: dict(state="downloading", percent=min(99, round(got / size * 100)))}))


def _download_job(model):
    try:
        download_model(model)
        DOWNLOADS[model] = {"state": "ready"}
    except Exception as exc:
        DOWNLOADS[model] = {"state": "error", "error": str(exc)}


def start_download(model):
    if model not in MODELS:
        raise ValueError("Model này chưa có trong thư viện Studio.")
    with DOWNLOAD_LOCK:
        if installed(model):
            return {"state": "ready"}
        if DOWNLOADS.get(model, {}).get("state") != "downloading":
            DOWNLOADS[model] = {"state": "downloading", "percent": 0}
            threading.Thread(target=_download_job, args=(model,), daemon=True).start()
        return DOWNLOADS[model]


def rate_percent(rate):
    match = re.fullmatch(r"([+-]?\d{1,3})%?", str(rate or "+0%").strip())
    return max(-50, min(100, int(match[1]))) if match else 0


@lru_cache(maxsize=2)
def get_piper_voice(model):
    from piper import PiperVoice

    if not installed(model):
        raise RuntimeError("Model Piper chưa tải xong. Mở tab Âm thanh để tải.")
    weights, config = model_paths(model)
    with config.open(encoding="utf-8") as stream:
        settings = json.load(stream).get("inference", {})
    return PiperVoice.load(weights, config_path=config), settings


def synthesize(text, voice, rate, target):
    from piper import SynthesisConfig

    if voice not in LOCAL:
        raise ValueError("Giọng Piper này chưa có trong thư viện Studio.")
    _, model, *speaker = voice.split(":")
    with SPEAK_LOCK:
        piper_voice, settings = get_piper_voice(model)
        syn = SynthesisConfig(speaker_id=int(speaker[0]) if speaker else None,
                              length_scale=settings.get("length_scale", 1.0) / (1 + rate_percent(rate) / 100),
                              normalize_audio=False)
        with wave.open(str(target), "wb") as output:
            piper_voice.synthesize_wav(text, output, syn_config=syn)
