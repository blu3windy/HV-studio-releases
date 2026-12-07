"""Dò chỗ có TIẾNG ĐỘNG (pop, whoosh, ding, nổ pháo giấy...) trong video mẫu.

    python sfx_probe.py <video> [--teardown teardown.json] [--min-hi 0.35]

Cách đo: tìm mốc âm thanh tăng đột ngột (onset) và tỉ lệ năng lượng cao tần (>3 kHz) tại mốc đó; tiếng động
thường nhiều cao tần hơn nhạc nền. Có --teardown thì mỗi mốc được gắn với điểm cắt hoặc chữ vừa bật ra gần nhất.

GIỚI HẠN (đã thử trên mẫu thật): nhạc nền có nhịp sẽ lẫn vào, nhiều mốc không tách khỏi nhạc bằng phổ. Kết quả chỉ là
DANH SÁCH GỢI Ý: mốc nào trùng điểm cắt / chữ bật ra / khoanh đỏ thì khả năng cao là tiếng động; nghe lại đoạn đó
(ffmpeg -ss <giây-0.3> -t 1 ...) và đưa danh sách cho người dùng duyệt trước khi đặt, đừng tự đặt hết.
"""
import argparse
import json
import subprocess
import sys

import numpy as np

SR = 16000
HOP = 320            # 20 ms
WINDOW = 512
NEAR = 0.25          # giây: mốc gần điểm cắt / chữ bật ra trong khoảng này thì gắn nhãn


def load(video):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def onsets(x, min_hi=0.0):
    n = len(x) // HOP
    if n < 5:
        return [], 0.0, 0.0
    env = np.sqrt((x[:n * HOP].reshape(n, HOP) ** 2).mean(axis=1))
    padded = np.pad(x, (0, WINDOW))
    window = np.hanning(WINDOW)
    hi = np.empty(n)
    for i in range(n):
        spectrum = np.abs(np.fft.rfft(padded[i * HOP:i * HOP + WINDOW] * window))
        hi[i] = spectrum[96:].sum() / (spectrum.sum() + 1e-9)
    flux = np.maximum(0, np.diff(env, prepend=env[0]))
    threshold = flux.mean() + 2.5 * flux.std()
    found, last = [], -99
    for i in range(1, n - 1):
        if flux[i] > threshold and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1] and i - last >= 8 and hi[i] >= min_hi:
            found.append({"t": round(i * HOP / SR, 2), "flux": round(float(flux[i]), 3), "hi": round(float(hi[i]), 2)})
            last = i
    return found, float(env.mean()), float(env.max())


def label(moments, teardown):
    events = [(c["t"], "điểm cắt") for c in teardown.get("cuts", []) if "t" in c]
    events += [(float(t.get("a", 0)), f"chữ bật ra «{str(t.get('text', ''))[:24]}»") for t in teardown.get("texts", []) or []]
    for moment in moments:
        near = [(abs(t - moment["t"]), name) for t, name in events if abs(t - moment["t"]) <= NEAR]
        moment["near"] = min(near)[1] if near else ""
    return moments


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("--teardown")
    parser.add_argument("--min-hi", type=float, default=0.0, help="chỉ giữ mốc có tỉ lệ cao tần từ mức này (0,35 là hợp lý)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    moments, mean, peak = onsets(load(args.video), args.min_hi)
    if args.teardown:
        moments = label(moments, json.loads(open(args.teardown, encoding="utf-8").read()))
    print(f"rms trung bình {mean:.4f}, lớn nhất {peak:.4f}; {len(moments)} mốc tăng đột ngột")
    for m in moments:
        print(f"  {m['t']:6.2f}s  tăng {m['flux']:.3f}  cao tần {m['hi']:.2f}  {m.get('near', '')}")
    if not moments:
        print("Không thấy mốc nào: video có thể không có tiếng động hoặc chỉ có nhạc/lời đều.")


if __name__ == "__main__":
    main()
