# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
"""Local GPU Lip-Sync runtime, hardware check, and 1-click installer for HV Studio (ByteDance LatentSync 1.5).

Uses a warm persistent GPU worker (`TOOLS/lipsync/worker.py`) kept alive for 15 minutes
so repeated clips skip cold model loading (~5x faster) and automatically frees VRAM
whenever Chatterbox/VieNeu TTS starts or after idle timeout.
"""
from __future__ import annotations

import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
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

CLOUD_ENGINES = {
    "sync-v2-pro": {
        "id": "sync-v2-pro",
        "label": "☁ Sync Labs v2 Pro (Đẹp nhất · giữ râu & răng thật · ~$0.083/s)",
        "short": "Sync Labs v2 Pro",
        "endpoint": "fal-ai/sync-lipsync/v2/pro",
        "model_param": "lipsync-2-pro",
        "rate_per_sec": 0.0833,
        "hint": "Giữ sợi râu bám chuyển động xương hàm & răng thật — khuyên dùng cho bác sĩ / cận mặt (~$0.29 / 3.5s).",
    },
    "sync-v2": {
        "id": "sync-v2",
        "label": "☁ Sync Labs v2 Chuẩn (Rất thật · tiết kiệm 40% · ~$0.05/s)",
        "short": "Sync Labs v2",
        "endpoint": "fal-ai/sync-lipsync/v2",
        "model_param": "lipsync-2",
        "rate_per_sec": 0.05,
        "hint": "Chất lượng cao, rẻ hơn 40% so với bản Pro (~$0.18 / 3.5s).",
    },
    "kling": {
        "id": "kling",
        "label": "☁ Kling LipSync Tiết kiệm ($0.014 / 5s · clip 2–10s)",
        "short": "Kling LipSync",
        "endpoint": "fal-ai/kling-video/lipsync/audio-to-video",
        "rate_per_5s": 0.014,
        "hint": "Siêu rẻ ($0.014/block 5s), hợp test nháp hoặc góc trung (video đầu vào 2–10s).",
    },
}


def normalize_engine(engine: str | None) -> str:
    s = str(engine or "local").strip().lower().replace("_", "-")
    if s in ("", "local", "gpu", "latentsync", "latentsync-1.6", "latentsync-1.5"):
        return "local"
    if s in ("sync-v2-pro", "sync-2-pro", "lipsync-2-pro", "pro", "cloud-pro", "cloud"):
        return "sync-v2-pro"
    if s in ("sync-v2", "sync-2", "lipsync-2", "sync"):
        return "sync-v2"
    if s in ("kling", "kling-lipsync", "cloud-cheap"):
        return "kling"
    raise ValueError(f"Engine Lip-sync không hỗ trợ: {engine} (chọn local | sync-v2-pro | sync-v2 | kling).")


def estimate_cloud_cost(engine: str, duration_sec: float) -> float:
    eng = normalize_engine(engine)
    if eng == "local" or duration_sec <= 0:
        return 0.0
    spec = CLOUD_ENGINES[eng]
    if "rate_per_5s" in spec:
        blocks = max(1, math.ceil(float(duration_sec) / 5.0))
        return round(blocks * spec["rate_per_5s"], 4)
    return round(max(1.0, float(duration_sec)) * spec["rate_per_sec"], 3)


def _fal_key_info() -> tuple[str, str]:
    try:
        import voice_library as vl
        k = vl.get_fal_key()
        return k, vl.mask_fal_key(k)
    except Exception:
        k = (os.environ.get("FAL_KEY") or "").strip()
        masked = (k[:8] + "…" + k[-4:]) if len(k) > 14 else ("****" if k else "")
        return k, masked


def _probe_duration(path: Path) -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            creationflags=NO_WINDOW, timeout=12,
        ).decode("utf-8", errors="ignore").strip()
        return round(float(out), 3) if out else 0.0
    except Exception:
        return 0.0


def _has_audio_stream(path: Path) -> bool:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
            creationflags=NO_WINDOW, timeout=10,
        ).decode("utf-8", errors="ignore").strip()
        return bool(out)
    except Exception:
        return False


def inspect_talking(
    video_path: str,
    *,
    start_sec: float | None = None,
    duration_sec: float | None = None,
    threshold_db: float = -45.0,
    merge_gap_sec: float = 0.65,
    min_seg_sec: float = 1.0,
) -> dict:
    """Detect whether a video clip (and optional window) has real continuous human speech for natural Lip-Sync."""
    import numpy as np

    vp = Path(str(video_path or "").strip().strip('"')).resolve()
    if not vp.is_file():
        raise ValueError(f"Không tìm thấy file video: {vp}")
    dur = _probe_duration(vp)
    has_aud = _has_audio_stream(vp)
    win_a = max(0.0, float(start_sec or 0.0))
    win_b = min(dur, win_a + float(duration_sec)) if (duration_sec and duration_sec > 0 and dur > 0) else dur
    if win_b <= win_a and dur > 0:
        win_a, win_b = 0.0, dur

    if not has_aud or dur <= 0:
        return {
            "ok": True,
            "video": str(vp),
            "duration": round(dur, 2),
            "has_audio": False,
            "status": "silent",
            "window": {"start": round(win_a, 2), "end": round(win_b, 2)},
            "window_speech_ratio": 0.0,
            "overall_speech_ratio": 0.0,
            "max_db": -96.0,
            "segments": [],
            "best_segment": None,
            "recommended_start": None,
            "message": "🚫 Cảnh báo: Clip đầu vào KHÔNG có tiếng nói (câm / ngậm miệng)! Chạy Lip-Sync sẽ bị đơ hàm giả chân. Hãy chọn clip gốc người đang nói thật.",
        }

    # Extract 16kHz mono s16le PCM and measure per-100ms frame RMS in numpy (~0.1-0.2s per clip!)
    res = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(vp), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
        capture_output=True, timeout=30, creationflags=NO_WINDOW,
    )
    pcm = np.frombuffer(res.stdout, dtype=np.int16)
    sr = 16000
    hop = int(sr * 0.10)  # 100ms frames
    n_frames = len(pcm) // hop
    if n_frames <= 0:
        return {
            "ok": True, "video": str(vp), "duration": round(dur, 2), "has_audio": True,
            "status": "silent", "window": {"start": round(win_a, 2), "end": round(win_b, 2)},
            "window_speech_ratio": 0.0, "overall_speech_ratio": 0.0, "max_db": -96.0,
            "segments": [], "best_segment": None, "recommended_start": None,
            "message": "🚫 Cảnh báo: Audio trong clip trống rỗng (im lặng). Chọn clip gốc người đang nói thật.",
        }

    frames = pcm[: n_frames * hop].reshape(n_frames, hop).astype(np.float32) / 32768.0
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    db = 20.0 * np.log10(rms + 1e-9)
    max_db = float(np.max(db))
    p15_db = float(np.percentile(db, 15))
    # Adaptive threshold tuned for both quiet camera mics (-45..-23 dB vs -58 dB room floor) & loud studio mics!
    if max_db < -43.5:
        active = np.zeros(n_frames, dtype=bool)
        eff_thresh = float(threshold_db)
    else:
        eff_thresh = max(float(threshold_db), min(p15_db + 11.0, max_db - 18.0, -34.0))
        active = db >= eff_thresh

    # Fill brief breathing pauses <= merge_gap_sec
    gap_frames = max(1, int(round(merge_gap_sec / 0.10)))
    merged = active.copy()
    i = 0
    while i < n_frames:
        if not merged[i]:
            j = i
            while j < n_frames and not merged[j]:
                j += 1
            if i > 0 and j < n_frames and (j - i) <= gap_frames:
                merged[i:j] = True
            i = j
        else:
            i += 1

    # Extract continuous talking segments >= min_seg_sec
    segments = []
    i = 0
    while i < n_frames:
        if merged[i]:
            j = i
            while j < n_frames and merged[j]:
                j += 1
            t0 = round(i * 0.10, 2)
            t1 = round(min(dur, j * 0.10), 2)
            seg_dur = round(t1 - t0, 2)
            if seg_dur >= min_seg_sec:
                seg_ratio = float(np.mean(active[i:j]))
                seg_mean_db = float(np.mean(db[i:j]))
                segments.append({
                    "start": t0, "end": t1, "duration": seg_dur,
                    "speech_ratio": round(seg_ratio, 3), "mean_db": round(seg_mean_db, 1),
                })
            i = j
        else:
            i += 1

    w0_i = max(0, min(n_frames - 1, int(round(win_a / 0.10))))
    w1_i = max(w0_i + 1, min(n_frames, int(round(win_b / 0.10))))
    win_ratio = float(np.mean(merged[w0_i:w1_i]))
    overall_ratio = float(np.mean(merged))

    need_d = float(duration_sec) if (duration_sec and duration_sec > 0) else 2.0
    long_enough = [s for s in segments if s["duration"] >= need_d]
    best_seg = max(long_enough, key=lambda s: (s["duration"], s["mean_db"])) if long_enough else (
        max(segments, key=lambda s: (s["duration"], s["mean_db"])) if segments else None
    )

    if max_db < -43.5 or win_ratio < 0.15:
        status_str = "silent"
        if best_seg:
            msg = (
                f"🚫 Đoạn cắt {win_a:.1f}–{win_b:.1f}s đang IM LẶNG ({int(win_ratio * 100)}% tiếng nói)! "
                f"Bấm «🎯 Nhảy tới đoạn nói» ({best_seg['start']}–{best_seg['end']}s) hoặc bật Tự tìm đoạn nói."
            )
        else:
            msg = (
                "🚫 Cảnh báo: Clip đầu vào đang IM LẶNG / ngậm miệng! "
                "Chạy Lip-Sync sẽ bị đơ hàm giả chân. Hãy chọn clip gốc người đang nói thật."
            )
    elif win_ratio < 0.45:
        status_str = "low_speech"
        if best_seg:
            msg = (
                f"⚠ Đoạn {win_a:.1f}–{win_b:.1f}s nói ít ({int(win_ratio * 100)}%) — dễ đơ hàm ở khúc ngưng. "
                f"Đoạn nói đều nhất trong clip: {best_seg['start']}–{best_seg['end']}s ({best_seg['duration']}s)."
            )
        else:
            msg = f"⚠ Đoạn {win_a:.1f}–{win_b:.1f}s nói ít ({int(win_ratio * 100)}%) — cân nhắc chọn clip nói liên tục hơn."
    else:
        status_str = "talking"
        msg = f"✔ Clip đang nói thật ({int(win_ratio * 100)}% có tiếng nói trong {win_a:.1f}–{win_b:.1f}s) — đạt chuẩn Lip-Sync!"

    return {
        "ok": True,
        "video": str(vp),
        "duration": round(dur, 2),
        "has_audio": True,
        "status": status_str,
        "window": {"start": round(win_a, 2), "end": round(win_b, 2)},
        "window_speech_ratio": round(win_ratio, 3),
        "overall_speech_ratio": round(overall_ratio, 3),
        "max_db": round(max_db, 1),
        "threshold_db": round(eff_thresh, 1),
        "segments": segments,
        "best_segment": best_seg,
        "recommended_start": best_seg["start"] if best_seg else None,
        "message": msg,
    }


def extract_talking_clips(
    target_path: str,
    *,
    product: str = "",
    out_dir: str = "",
    min_sec: float = 2.0,
    pad_sec: float = 0.12,
    merge_gap_sec: float = 0.45,
    reindex: bool = True,
) -> dict:
    """Clone & cut continuous talking-only segments from 1 video or a folder (NEVER modifies originals!)."""
    src = Path(str(target_path or "").strip().strip('"')).resolve()
    if not src.exists():
        raise ValueError(f"Không tìm thấy file hoặc thư mục: {src}")

    vid_exts = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
    if src.is_file():
        if src.suffix.lower() not in vid_exts:
            raise ValueError(f"Chỉ hỗ trợ video ({', '.join(sorted(vid_exts))}).")
        sources = [src]
    else:
        sources = sorted(
            p for p in src.rglob("*")
            if p.is_file()
            and p.suffix.lower() in vid_exts
            and not p.name.startswith("._")
            and "_TALKING_" not in p.stem
            and "00_TALKING_FOR_LIPSYNC" not in p.parts
        )
        if not sources:
            raise ValueError(f"Không tìm thấy clip video nào trong thư mục: {src}")

    # Decide destination directory (default: <product_sources>/00_TALKING_FOR_LIPSYNC/)
    in_product_sources = False
    if str(out_dir or "").strip():
        dst_root = Path(str(out_dir).strip().strip('"')).resolve()
    else:
        dst_root = HERE / "out" / "lipsync" / "talking_clips"
        if product:
            try:
                import studio_paths as sp
                if product in sp.PRODUCTS:
                    dst_root = Path(sp.PRODUCTS[product]["sources"]) / "00_TALKING_FOR_LIPSYNC"
                    in_product_sources = True
            except Exception:
                pass
    dst_root.mkdir(parents=True, exist_ok=True)

    ff, enc = _ffmpeg_for_trim()
    created = []
    skipped_silent = []
    min_s = max(0.8, float(min_sec or 2.0))
    pad_s = max(0.0, min(0.5, float(pad_sec or 0.12)))
    gap_s = max(0.15, min(1.5, float(merge_gap_sec or 0.45)))

    for vp in sources:
        info = inspect_talking(str(vp), merge_gap_sec=gap_s, min_seg_sec=min_s)
        segs = info.get("segments") or []
        if not segs:
            skipped_silent.append({"file": str(vp), "name": vp.name, "reason": info.get("message", "Im lặng")})
            continue
        dur = float(info.get("duration") or 0.0)
        clean_stem = re.sub(r"[^A-Za-z0-9_\-\u00C0-\u024F\u1E00-\u1EFF]+", "_", vp.stem).strip("_")[:64] or "clip"
        for seg in segs:
            a = max(0.0, round(float(seg["start"]) - pad_s, 2))
            b = min(dur, round(float(seg["end"]) + pad_s, 2)) if dur > 0 else round(float(seg["end"]) + pad_s, 2)
            seg_len = round(b - a, 2)
            if seg_len < min_s:
                continue
            a_tag = f"{a:.1f}".replace(".", "p")
            b_tag = f"{b:.1f}".replace(".", "p")
            out_fp = dst_root / f"{clean_stem}_TALKING_{a_tag}s-{b_tag}s.mp4"
            cmd = [
                ff, "-y", "-loglevel", "error", "-nostdin",
                "-ss", f"{a:.3f}", "-i", str(vp), "-t", f"{seg_len:.3f}",
                *enc, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(out_fp),
            ]
            subprocess.run(cmd, check=True, capture_output=True, creationflags=NO_WINDOW)
            created.append({
                "file": str(out_fp),
                "name": out_fp.name,
                "source": str(vp),
                "source_name": vp.name,
                "start": a,
                "end": b,
                "duration": seg_len,
                "speech_ratio": seg["speech_ratio"],
            })

    reindexed = False
    if reindex and created and in_product_sources:
        try:
            import index_library
            index_library.run()
            reindexed = True
        except Exception:
            pass

    return {
        "ok": True,
        "out_dir": str(dst_root),
        "scanned_videos": len(sources),
        "created_count": len(created),
        "skipped_silent_count": len(skipped_silent),
        "skipped_silent": skipped_silent,
        "clips": created,
        "reindexed": reindexed,
    }


def _fal_upload_file(path: Path, key: str) -> str:
    """Upload a local video/audio file to fal.ai CDN storage using stdlib urllib (zero extra deps)."""
    ctype = mimetypes.guess_type(path.name)[0] or (
        "video/mp4" if path.suffix.lower() in (".mp4", ".mov", ".m4v")
        else "audio/mpeg" if path.suffix.lower() == ".mp3"
        else "audio/wav" if path.suffix.lower() == ".wav"
        else "application/octet-stream"
    )
    payload = json.dumps({"file_name": path.name, "content_type": ctype}).encode("utf-8")
    init_res = None
    last_err = None
    for init_url in (
        "https://rest.alpha.fal.ai/storage/upload/initiate?storage_type=fal-cdn-v3",
        "https://rest.alpha.fal.ai/storage/upload/initiate",
    ):
        req = urllib.request.Request(
            init_url, data=payload, method="POST",
            headers={
                "Authorization": f"Key {key}",
                "Content-Type": "application/json",
                "User-Agent": "HVStudio/1.8.6",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                init_res = json.loads(r.read().decode("utf-8", "replace"))
                break
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:240]
            if e.code in (401, 403):
                raise RuntimeError(f"FAL_KEY không hợp lệ hoặc hết quyền truy cập (HTTP {e.code}): {body}")
            last_err = f"HTTP {e.code}: {body}"
        except Exception as e:
            last_err = str(e)
    if not init_res or not init_res.get("upload_url") or not init_res.get("file_url"):
        raise RuntimeError(f"Không khởi tạo được upload lên Fal Storage: {last_err}")

    raw_bytes = path.read_bytes()
    put_req = urllib.request.Request(
        init_res["upload_url"], data=raw_bytes, method="PUT",
        headers={"Content-Type": ctype, "User-Agent": "HVStudio/1.8.6"},
    )
    try:
        with urllib.request.urlopen(put_req, timeout=180) as r:
            if r.status not in (200, 201, 204):
                raise RuntimeError(f"Upload Fal Storage trả về HTTP {r.status}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Upload Fal Storage lỗi HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}")
    return str(init_res["file_url"])


def _fal_run_queue(endpoint: str, payload: dict, key: str, on_stage=None, timeout: int = 420) -> dict:
    """Submit an async job to https://queue.fal.run/<endpoint>, poll status, and return final result JSON."""
    sub_url = f"https://queue.fal.run/{endpoint.lstrip('/')}"
    req = urllib.request.Request(
        sub_url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Key {key}",
            "Content-Type": "application/json",
            "User-Agent": "HVStudio/1.8.6",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            queued = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")[:320]
        if e.code == 402 or "exhausted" in raw.lower() or "balance" in raw.lower() or "credit" in raw.lower():
            raise RuntimeError(f"Tài khoản fal.ai đã hết tiền/credit (HTTP {e.code}): {raw}")
        if e.code in (401, 403):
            raise RuntimeError(f"FAL_KEY sai hoặc chưa kích hoạt (HTTP {e.code}): {raw}")
        raise RuntimeError(f"fal.ai từ chối yêu cầu (HTTP {e.code}): {raw}")

    req_id = queued.get("request_id")
    status_url = queued.get("status_url") or (f"https://queue.fal.run/{endpoint.lstrip('/')}/requests/{req_id}/status" if req_id else "")
    response_url = queued.get("response_url") or (f"https://queue.fal.run/{endpoint.lstrip('/')}/requests/{req_id}" if req_id else "")
    if not status_url or not response_url:
        # Some endpoints return result synchronously
        if queued.get("video"):
            return queued
        raise RuntimeError(f"fal.ai không trả về request_id hợp lệ: {str(queued)[:200]}")

    t_start = time.time()
    while True:
        if time.time() - t_start > timeout:
            raise RuntimeError(f"fal.ai xử lý quá thời gian ({timeout}s). Kiểm tra lại tài khoản fal.ai.")
        time.sleep(2.5)
        sreq = urllib.request.Request(status_url, headers={"Authorization": f"Key {key}", "User-Agent": "HVStudio/1.8.6"})
        try:
            with urllib.request.urlopen(sreq, timeout=30) as sr:
                st = json.loads(sr.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                continue
            raise RuntimeError(f"fal.ai lỗi kiểm tra tiến độ (HTTP {e.code}): {e.read().decode('utf-8', 'replace')[:200]}")
        state = str(st.get("status") or "").upper()
        if state == "COMPLETED":
            break
        if state in ("FAILED", "ERROR", "CANCELLED"):
            raise RuntimeError(f"fal.ai xử lý thất bại: {st.get('error') or st}")
        if callable(on_stage):
            pos = st.get("queue_position")
            elapsed = int(time.time() - t_start)
            if state == "IN_QUEUE" and pos is not None:
                on_stage(f"Đang xếp hàng trên Fal Cloud (vị trí #{pos}) · {elapsed}s…")
            else:
                on_stage(f"Fal Cloud đang khớp khẩu hình · {elapsed}s…")

    rreq = urllib.request.Request(response_url, headers={"Authorization": f"Key {key}", "User-Agent": "HVStudio/1.8.6"})
    try:
        with urllib.request.urlopen(rreq, timeout=60) as rr:
            return json.loads(rr.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"fal.ai lỗi tải kết quả (HTTP {e.code}): {e.read().decode('utf-8', 'replace')[:280]}")


def _prepare_cloud_media(vin: Path, ain: Path, tmp_dir: Path, engine: str, start_sec: float | None, duration_sec: float | None) -> tuple[Path, Path, float, float]:
    """Smart trim video to match audio/requested window (saves Cloud $$!) and keep native crisp fps/resolution."""
    v_dur = _probe_duration(vin)
    a_dur = _probe_duration(ain)
    s0 = max(0.0, float(start_sec or 0.0))

    # Auto-trim video so we NEVER pay Cloud per-second billing for unused trailing video!
    target_v_dur = None
    if duration_sec is not None and duration_sec > 0:
        target_v_dur = float(duration_sec)
    elif a_dur > 0 and v_dur > 0 and (v_dur - s0) > (a_dur + 0.6):
        target_v_dur = a_dur + 0.25

    if engine == "kling":
        eff_v = target_v_dur if target_v_dur else max(0.0, v_dur - s0)
        if eff_v > 10.0:
            target_v_dur = 10.0
        elif 0 < eff_v < 2.0:
            raise ValueError("Kling LipSync yêu cầu video đầu vào dài ít nhất 2 giây (2–10s). Chọn Sync Labs v2 Pro cho clip ngắn.")

    actual_vin = vin
    need_trim = (s0 > 0) or (target_v_dur is not None) or (vin.suffix.lower() not in (".mp4", ".mov"))
    if need_trim:
        actual_vin = tmp_dir / "cloud_in.mp4"
        ff, enc = _ffmpeg_for_trim()
        cmd = [ff, "-y", "-loglevel", "error", "-nostdin"]
        if s0 > 0:
            cmd += ["-ss", f"{s0:.3f}"]
        cmd += ["-i", str(vin)]
        if target_v_dur is not None and target_v_dur > 0:
            cmd += ["-t", f"{target_v_dur:.3f}"]
        cmd += [*enc, "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(actual_vin)]
        subprocess.run(cmd, check=True, capture_output=True, creationflags=NO_WINDOW)
        v_dur = _probe_duration(actual_vin)

    # Kling requires audio <= 5 MB; compress large WAV cleanly to 256k MP3 if needed
    actual_ain = ain
    if (engine == "kling" and ain.stat().st_size > 4_800_000) or ain.suffix.lower() not in (".mp3", ".wav", ".m4a", ".aac", ".ogg"):
        actual_ain = tmp_dir / "cloud_in.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", str(ain), "-c:a", "libmp3lame", "-b:a", "256k", str(actual_ain)],
            check=True, capture_output=True, creationflags=NO_WINDOW,
        )
        a_dur = _probe_duration(actual_ain)

    return actual_vin, actual_ain, v_dur, a_dur


def _run_cloud_sync(
    vin: Path,
    ain: Path,
    vout: Path,
    *,
    engine: str,
    sync_mode: str = "auto",
    start_sec: float | None = None,
    duration_sec: float | None = None,
    on_stage=None,
) -> dict:
    key, _ = _fal_key_info()
    if not key:
        raise RuntimeError("Chưa cấu hình FAL_KEY (dán khóa fal.ai trong tab Lip-sync hoặc file .env trước khi chạy Cloud Pro).")
    spec = CLOUD_ENGINES[engine]
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="hv_ls_cloud_") as td:
        tdir = Path(td)
        if callable(on_stage):
            on_stage("Đang chuẩn bị & cắt gọn clip khớp độ dài thoại (tiết kiệm chi phí Cloud)…")
        actual_vin, actual_ain, v_dur, a_dur = _prepare_cloud_media(vin, ain, tdir, engine, start_sec, duration_sec)
        bill_sec = max(a_dur, v_dur) if engine == "kling" else (a_dur if a_dur > 0 else v_dur)
        est_usd = estimate_cloud_cost(engine, bill_sec)

        if callable(on_stage):
            on_stage(f"Đang tải video ({v_dur:.1f}s) & audio ({a_dur:.1f}s) lên Fal Cloud…")
        video_url = _fal_upload_file(actual_vin, key)
        audio_url = _fal_upload_file(actual_ain, key)

        if engine in ("sync-v2-pro", "sync-v2"):
            sm = str(sync_mode or "auto").strip().lower()
            if sm not in ("cut_off", "loop", "bounce", "silence", "remap"):
                sm = "bounce" if (a_dur > 0 and v_dur > 0 and a_dur > v_dur + 0.25) else "cut_off"
            payload = {
                "video_url": video_url,
                "audio_url": audio_url,
                "model": spec["model_param"],
                "sync_mode": sm,
            }
        else:  # kling
            payload = {
                "video_url": video_url,
                "audio_url": audio_url,
            }

        if callable(on_stage):
            on_stage(f"Đang gửi tới {spec['short']} (ước tính ~${est_usd:.2f})…")
        res = _fal_run_queue(spec["endpoint"], payload, key, on_stage=on_stage, timeout=420)
        out_url = (res.get("video") or {}).get("url")
        if not out_url:
            raise RuntimeError(f"{spec['short']} không trả về URL video kết quả: {str(res)[:240]}")

        if callable(on_stage):
            on_stage("Đang tải video HD kết quả về máy…")
        vout.parent.mkdir(parents=True, exist_ok=True)
        dl_req = urllib.request.Request(out_url, headers={"User-Agent": "HVStudio/1.8.6"})
        with urllib.request.urlopen(dl_req, timeout=180) as r:
            vout.write_bytes(r.read())

        return {
            "ok": True,
            "out": str(vout),
            "size": vout.stat().st_size,
            "engine": engine,
            "model": spec["short"],
            "endpoint": spec["endpoint"],
            "cloud": True,
            "video_sec": v_dur,
            "audio_sec": a_dur,
            "est_cost_usd": est_usd,
            "elapsed_sec": round(time.time() - t0, 2),
        }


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
    fal_key, fal_masked = _fal_key_info()
    return {
        "ok": True,
        "ready": ready,
        "cloud_ready": bool(fal_key),
        "fal": {"configured": bool(fal_key), "key_masked": fal_masked},
        "cloud_engines": list(CLOUD_ENGINES.values()),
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
    engine: str = "local",
    sync_mode: str = "auto",
    auto_talking_window: bool = False,
    block_silent: bool = False,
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
    on_stage=None,
) -> dict:
    eng = normalize_engine(engine)
    vin = Path(str(video_path or "").strip().strip('"')).resolve()
    ain = Path(str(audio_path or "").strip().strip('"')).resolve()
    if not vin.is_file():
        raise ValueError(f"Không tìm thấy file video: {vin}")
    if not ain.is_file():
        raise ValueError(f"Không tìm thấy file audio: {ain}")

    # Talking-Only Speech Guard + optional auto_talking_window snap!
    a_dur_probe = _probe_duration(ain)
    eff_win_dur = float(duration_sec) if (duration_sec and duration_sec > 0) else (a_dur_probe if a_dur_probe > 0 else None)
    talk_info = inspect_talking(str(vin), start_sec=start_sec, duration_sec=eff_win_dur)
    auto_snapped_start = None
    if auto_talking_window and talk_info.get("status") != "talking":
        best = talk_info.get("best_segment")
        if best:
            start_sec = float(best["start"])
            auto_snapped_start = start_sec
            talk_info = inspect_talking(str(vin), start_sec=start_sec, duration_sec=eff_win_dur)
        else:
            raise ValueError(
                "🚫 Clip đầu vào hoàn toàn im lặng / không có đoạn đang nói thật — đã tự dừng để không tốn tiền Cloud & tránh đơ hàm! "
                "Hãy chọn clip gốc nhân vật đang nói thật hoặc dùng kho 00_TALKING_FOR_LIPSYNC."
            )
    if block_silent and talk_info.get("status") == "silent":
        raise ValueError(talk_info.get("message") or "🚫 Clip đầu vào đang im lặng — không nên Lip-Sync.")

    if str(out_path or "").strip():
        vout = Path(str(out_path).strip().strip('"')).resolve()
    else:
        out_dir = HERE / "out" / "lipsync"
        out_dir.mkdir(parents=True, exist_ok=True)
        tag = eng.replace("-", "_")
        vout = out_dir / f"lipsync_{tag}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.mp4"
    vout.parent.mkdir(parents=True, exist_ok=True)

    # Cloud Pro Lip-Sync via FAL_KEY (no local NVIDIA GPU required, does not block GPU_LOCK!)
    if eng != "local":
        res = _run_cloud_sync(
            vin, ain, vout,
            engine=eng, sync_mode=sync_mode,
            start_sec=start_sec, duration_sec=duration_sec,
            on_stage=on_stage,
        )
        res["talking_check"] = talk_info
        if auto_snapped_start is not None:
            res["auto_snapped_start"] = auto_snapped_start
        return res

    st = status()
    if not st["ready"]:
        raise RuntimeError(f"Chưa cài xong bộ Lip-sync GPU tại {st['tools_dir']}.")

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
                "talking_check": talk_info,
                **({"auto_snapped_start": auto_snapped_start} if auto_snapped_start is not None else {}),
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

    eng = normalize_engine(body.get("engine") or "local")
    if eng != "local" and not _fal_key_info()[0]:
        raise ValueError("Chưa nhập FAL_KEY để chạy Lip-sync Cloud Pro. Dán khóa fal.ai ở trên rồi thử lại.")

    job_id = "ls_" + uuid.uuid4().hex[:10]
    JOBS[job_id] = {
        "id": job_id,
        "status": "queued",
        "engine": eng,
        "stage": f"Đang chuẩn bị chạy {CLOUD_ENGINES[eng]['short']}…" if eng != "local" else "Đang xếp hàng trên GPU…",
        "video_in": str(Path(vin).resolve()),
        "video_name": Path(vin).name,
        "audio_in": str(Path(ain).resolve()),
        "audio_name": Path(ain).name,
        "product": str(body.get("product") or ""),
        "kept": False,
        "created": time.time(),
    }

    def _on_stage(msg: str) -> None:
        JOBS[job_id]["stage"] = msg

    def _worker():
        JOBS[job_id]["status"] = "running"
        if eng == "local":
            JOBS[job_id]["stage"] = "Đang khớp khẩu hình trên GPU (lần đầu nạp model ~2–3 phút, lần sau ~50 giây)…" if not is_warm() else "Đang khớp khẩu hình trên GPU (~45–60 giây)…"
        try:
            res = run_sync(
                vin,
                ain,
                body.get("out") or body.get("out_mp4") or "",
                engine=eng,
                sync_mode=str(body.get("sync_mode", "auto")),
                auto_talking_window=bool(body.get("auto_talking_window", False)),
                block_silent=bool(body.get("block_silent", False)),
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
                on_stage=_on_stage,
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
