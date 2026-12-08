"""Chọn đúng ĐOẠN clip và TỐC ĐỘ cho một cảnh dựng lại.

Đo "đường cong chuyển động" (mỗi 0,1 giây khung hình đổi bao nhiêu) của cảnh trong video mẫu, rồi trượt cửa sổ
trên clip ứng viên, thử thêm các tốc độ, lấy điểm vào (in) có đường cong giống nhất. Điểm thấp thì nói thẳng
"không có đoạn khớp", không lấy bừa. Đây chỉ đo nhịp cử động, KHÔNG biết hành động là gì: người dựng vẫn phải
xem ảnh cạnh nhau (compare_sheet) rồi chỉnh in / speed tới khi khớp.
"""
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

STEP = 0.1                       # giây giữa hai mẫu đo
SIZE = (48, 84)                  # khung thu nhỏ để đo (rộng, cao)
SPEEDS = (1.0, 0.75, 1.25, 0.5, 1.5, 2.0)
MIN_SCORE = 0.5                  # dưới mức này: không có đoạn khớp
MIN_POINTS = 6                   # cảnh ngắn hơn ~0,7 s thì đường cong quá ít điểm để tin
_CACHE = {}


class MatchError(ValueError):
    pass


def _frames(path, start, length):
    """Khung xám thu nhỏ, đúng STEP giây một khung, qua FFmpeg (nhanh hơn nhiều so với đọc từng khung video 4K bằng OpenCV)."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(0.0, start):.3f}"]
    if length is not None:
        cmd += ["-t", f"{length + STEP:.3f}"]
    cmd += ["-i", str(path), "-an", "-sn", "-vf", f"fps={1 / STEP:g},scale={SIZE[0]}:{SIZE[1]}:flags=area,format=gray", "-f", "rawvideo", "-"]
    try:
        raw = subprocess.run(cmd, capture_output=True, timeout=300).stdout
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MatchError(f"Không đọc được video: {Path(str(path)).name} ({error})") from None
    size = SIZE[0] * SIZE[1]
    count = len(raw) // size
    return np.frombuffer(raw[:count * size], np.uint8).reshape(count, SIZE[1], SIZE[0]).astype(np.float32)


def energy(path, start=0.0, length=None, focus="full"):
    """(giây, năng lượng chuyển động) mỗi STEP giây trong [start, start+length] của video."""
    if not Path(str(path)).is_file():
        raise MatchError(f"Không thấy video: {Path(str(path)).name}")
    frames = _frames(path, start, length)
    if focus == "center" and len(frames):
        h, w = frames.shape[1:]
        frames = frames[:, int(h * .2):int(h * .8), int(w * .2):int(w * .8)]
    if len(frames) < 2:
        return np.zeros(0, np.float32), np.zeros(0, np.float32)
    values = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    times = (np.arange(1, len(frames)) - .5) * STEP
    if length is not None:
        keep = times <= length
        times, values = times[keep], values[keep]
    return times.astype(np.float32), values.astype(np.float32)


def _candidate(path, focus):
    path = str(path)
    try:
        key = (path, Path(path).stat().st_mtime, focus)
    except OSError:
        raise MatchError(f"Không thấy file: {Path(path).name}") from None
    if key not in _CACHE:
        if len(_CACHE) > 24:
            _CACHE.clear()
        _CACHE[key] = energy(path, 0, 120, focus)
    return _CACHE[key]


def _smooth(values):
    if len(values) < 3:
        return values
    return np.convolve(np.pad(values, 1, mode="edge"), np.ones(3) / 3, mode="valid")


def _z(matrix):
    mean = matrix.mean(axis=-1, keepdims=True)
    std = matrix.std(axis=-1, keepdims=True)
    return (matrix - mean) / np.maximum(std, 1e-6), std[..., 0], mean[..., 0]


def fit_clip(ref_path, a, b, clip_path, clip_dur=None, speeds=SPEEDS, min_score=MIN_SCORE, focus="full", ref_curve=None):
    """Điểm vào và tốc độ tốt nhất cho clip ứng viên. Trả {ok, in, speed, score, top, reason}."""
    a, b = float(a), float(b)
    length = b - a
    if length < .3:
        raise MatchError("Cảnh quá ngắn để đo.")
    ref_t, ref_e = ref_curve if ref_curve is not None else energy(ref_path, a, length, focus)
    ref_e = _smooth(ref_e)
    n = len(ref_e)
    if n < MIN_POINTS:
        return {"ok": False, "reason": "Cảnh quá ngắn để đo nhịp cử động; chọn tay rồi xem ảnh cạnh nhau.", "top": []}
    times, values = _candidate(clip_path, focus)
    values = _smooth(values)
    if len(values) < MIN_POINTS:
        return {"ok": False, "reason": "Clip này quá ngắn hoặc là ảnh tĩnh.", "top": []}
    duration = float(clip_dur or (times[-1] + STEP / 2))
    ref_z, ref_std, ref_mean = _z(ref_e[None, :])
    static = float(ref_std[0]) < 0.05 * max(float(ref_mean[0]), 1e-3) or float(ref_std[0]) < 0.15
    found = []
    for speed in speeds:
        window = length * speed
        if window > duration + 1e-6:
            continue
        starts = np.arange(0, max(0.0, duration - window) + 1e-6, STEP)
        if not len(starts):
            continue
        sample = starts[:, None] + (ref_t[None, :] if len(ref_t) == n else np.arange(n)[None, :] * STEP) * speed
        matrix = np.interp(sample, times, values).astype(np.float32)
        if static:
            # mẫu gần như đứng yên: chọn đoạn cũng đứng yên, mức chuyển động gần mức của mẫu (gần = 1, xa = 0)
            level = matrix.mean(axis=1)
            score = 1.0 - np.minimum(1.0, np.abs(level - ref_mean[0] * speed) / (ref_mean[0] * speed + level + 1e-3)) \
                - np.minimum(.4, matrix.std(axis=1) / (level + 1e-3) * .4)
        else:
            z, std, _ = _z(matrix)
            score = (z * ref_z).mean(axis=1)
            # đoạn gần như đứng yên (chỉ nhiễu) sẽ có điểm cao ngẫu nhiên khi thử hàng trăm vị trí: đòi hỏi nó cũng có nhịp thật
            variation = std / (matrix.mean(axis=1) + .3)
            weak = variation < .3 * (float(ref_std[0]) / (float(ref_mean[0]) + .3))
            score = np.where(std < 1e-3, -1.0, np.where(weak, np.minimum(score, .2), score))
        score = score - 0.03 * abs(math.log2(speed))   # thích tốc độ gốc khi điểm ngang nhau
        for i in np.argsort(score)[::-1][:3]:
            found.append({"in": round(float(starts[i]), 2), "speed": float(speed), "score": round(float(score[i]), 3)})
    if not found:
        return {"ok": False, "reason": "Clip ngắn hơn cảnh ngay cả khi tăng tốc.", "top": []}
    found.sort(key=lambda x: -x["score"])
    best = found[0]
    threshold = min_score + (.1 if static else 0)
    ok = best["score"] >= threshold
    return {"ok": ok, "in": best["in"], "speed": best["speed"], "score": best["score"], "static": bool(static), "top": found[:4],
            "reason": "" if ok else "Không có đoạn khớp nhịp cử động của mẫu (điểm %.2f < %.2f). Đổi clip, cắt cận hoặc tạo cảnh mới." % (best["score"], threshold)}


def best_of(ref_path, a, b, candidates, **options):
    """Xếp hạng nhiều clip ứng viên [{id, path, dur}] cho một cảnh; kết hợp khớp nhịp cử động (+ Ranking Ads nếu bật)."""
    zone = options.pop("zone", None)
    recent = options.pop("recent_clip_ids", None) or []
    try:
        import src_ranking
        zone = zone or src_ranking.zone_of(float(a))
        prefiltered = src_ranking.rank_candidates(candidates, zone=zone, recent_clip_ids=recent)
        eff_by_id = {str(c.get("id") or ""): float(c.get("effective_score") or 55.0) for c in prefiltered}
    except ImportError:
        prefiltered = list(candidates)
        eff_by_id = {}

    ref_curve = energy(ref_path, a, float(b) - float(a), options.get("focus", "full"))
    ranked = []
    for item in prefiltered:
        if item.get("img"):
            continue
        try:
            result = fit_clip(ref_path, a, b, item["path"], item.get("dur"), ref_curve=ref_curve, **options)
        except MatchError as error:
            result = {"ok": False, "reason": str(error), "top": []}
        motion_score = float(result.get("score") or -9)
        perf_norm = eff_by_id.get(str(item["id"]), 55.0) / 100.0
        combined = motion_score + 0.25 * perf_norm if motion_score > -8 else motion_score
        ranked.append({"id": item["id"], "name": item.get("name", ""), "perf": item.get("perf"), "combined_score": round(combined, 4), **result})
    ranked.sort(key=lambda r: -(r.get("combined_score") or -9))
    return ranked


# ------------------------------------------------------------------ ảnh cạnh nhau: mẫu (trên) và bản dựng (dưới)
def _frame_at(path, t):
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000)
    ok, frame = cap.read()
    cap.release()
    return frame if ok else None


def compare_sheets(ref_path, render_path, scenes, out_prefix, marks=(0.12, 0.5, 0.88), tile=(120, 213), per_sheet=6):
    """Mỗi cảnh một hàng: ba khung của mẫu rồi ba khung của bản dựng (đầu, giữa, cuối cảnh). Trả danh sách file ảnh."""
    tw, th = tile
    rows = []
    for index, (a, b) in enumerate(scenes):
        cells = []
        for path in (ref_path, render_path):
            for mark in marks:
                t = a + (b - a) * mark
                frame = _frame_at(path, t)
                image = cv2.resize(frame, tile) if frame is not None else np.zeros((th, tw, 3), np.uint8)
                label = ("MAU " if path == ref_path else "DUNG ") + f"c{index + 1} {t:.1f}s"
                cv2.rectangle(image, (0, 0), (tw, 14), (0, 0, 0), -1)
                cv2.putText(image, label, (3, 11), cv2.FONT_HERSHEY_SIMPLEX, .38, (255, 255, 255), 1, cv2.LINE_AA)
                cells.append(image)
        gap = np.full((th, 6, 3), 255, np.uint8)
        rows.append(np.hstack(cells[:3] + [gap] + cells[3:]))
    files = []
    for start in range(0, len(rows), per_sheet):
        sheet = np.vstack([np.vstack([r, np.full((4, r.shape[1], 3), 255, np.uint8)]) for r in rows[start:start + per_sheet]])
        target = f"{out_prefix}_{start // per_sheet + 1}.jpg"
        cv2.imencode(".jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tofile(target)   # imwrite hỏng với đường dẫn có tiếng Việt
        files.append(target)
    return files
