"""Persistent stdio JSON-lines worker for heavy neural TTS engines (VieNeu-TTS & Chatterbox).

Runs inside the engine's isolated venv (`<TOOLS>/<engine>/venv`), keeping weights warm in GPU/CPU
memory across lines during a render or voice preview session so each sentence takes <1-3s instead
of cold-loading PyTorch every line. Redirects fd 1 -> fd 2 so library prints never corrupt JSON.
"""
import argparse
import json
import os
import re
import sys
import traceback


def _split_long_text(text, limit=240):
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return [text] if text else []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…。！？])\s+", text) if s.strip()]
    chunks, current = [], ""
    for sent in sentences:
        if current and len(current) + 1 + len(sent) > limit:
            chunks.append(current)
            current = sent
        else:
            current = f"{current} {sent}".strip() if current else sent
    if current:
        chunks.append(current)
    return chunks or [text]


def _save_wav_tensor(path, wav_2d, sr):
    try:
        import torchaudio as ta
        ta.save(path, wav_2d.detach().cpu(), sr)
    except Exception:
        import numpy as np
        import wave
        arr = wav_2d.detach().cpu().numpy().squeeze()
        arr = np.clip(arr, -1.0, 1.0)
        pcm = (arr * 32767.0).astype("<i2")
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(int(sr))
            wf.writeframes(pcm.tobytes())


def run_vieneu(proto, warmup=False):
    from vieneu import Vieneu

    tts = Vieneu(mode="v3turbo")
    proto.write(json.dumps({"ready": True, "backend": getattr(tts, "backend", "auto"), "sr": tts.sample_rate}) + "\n")
    proto.flush()
    if warmup:
        tts.close()
        return
    try:
        for raw in sys.stdin:
            raw = raw.strip()
            if not raw:
                continue
            req = json.loads(raw)
            if req.get("cmd") == "quit":
                break
            try:
                ref = req.get("ref") or None
                voice = None if ref else (req.get("voice") or None)
                temp = float(req.get("temperature", 0.8))
                wav = tts.infer(str(req["text"]), ref_audio=ref, voice=voice, temperature=temp)
                if wav is None or len(wav) == 0:
                    raise RuntimeError("Model trả về âm thanh rỗng.")
                tts.save(wav, req["out"])
                dur = round(len(wav) / float(tts.sample_rate), 3)
                proto.write(json.dumps({"ok": True, "duration": dur}) + "\n")
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                proto.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
            proto.flush()
    finally:
        try:
            tts.close()
        except Exception:
            pass


def run_chatterbox(proto, warmup=False):
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    if torch.cuda.is_available():
        device = "cuda"
    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        device = "mps"
    else:
        device = "cpu"
    model = ChatterboxMultilingualTTS.from_pretrained(device=device)
    proto.write(json.dumps({"ready": True, "backend": device, "sr": model.sr}) + "\n")
    proto.flush()
    if warmup:
        return
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        req = json.loads(raw)
        if req.get("cmd") == "quit":
            break
        try:
            lang = str(req.get("lang") or "en")
            ref = req.get("ref") or None
            exag = float(req.get("exag", 0.5))
            cfg = float(req.get("cfg", 0.5))
            chunks = _split_long_text(req["text"], limit=240)
            if not chunks:
                raise RuntimeError("Văn bản đọc đang trống.")
            parts = []
            pause = torch.zeros((1, int(model.sr * 0.14)), dtype=torch.float32)
            for idx, chunk in enumerate(chunks):
                wav = model.generate(chunk, language_id=lang, audio_prompt_path=ref, exaggeration=exag, cfg_weight=cfg)
                if idx > 0:
                    parts.append(pause)
                parts.append(wav.detach().cpu().float())
            full = torch.cat(parts, dim=-1) if len(parts) > 1 else parts[0]
            _save_wav_tensor(req["out"], full, model.sr)
            dur = round(full.shape[-1] / float(model.sr), 3)
            proto.write(json.dumps({"ok": True, "duration": dur}) + "\n")
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            proto.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
        proto.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("engine", choices=("vieneu", "chatterbox"))
    ap.add_argument("--warmup", action="store_true", help="Tải weights từ HuggingFace và kiểm tra khởi tạo rồi thoát")
    args = ap.parse_args()

    sys.stdin.reconfigure(encoding="utf-8")
    proto_fd = os.dup(1)
    os.dup2(2, 1)
    proto = os.fdopen(proto_fd, "w", encoding="utf-8", buffering=1)

    try:
        if args.engine == "vieneu":
            run_vieneu(proto, warmup=args.warmup)
        else:
            run_chatterbox(proto, warmup=args.warmup)
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        proto.write(json.dumps({"ready": False, "error": str(exc)}) + "\n")
        proto.flush()
        sys.exit(1)


if __name__ == "__main__":
    main()
