"""Kiểm âm thanh của bản dựng: có tiếng động thật không, nghe được không, tổng thể có quá nhỏ không.

    python audio_check.py <video.mp4> <du-an.json>      (thoát mã 0 khi không có lỗi nặng)

Đo bằng ffmpeg volumedetect đúng tại giây đặt tiếng động và so với đoạn ngay trước đó (chỉ có nhạc nền).
"""
import json
import re
import subprocess
import sys

QUIET_MEAN = -26.0           # dB: nhạc + tiếng không lời mà nhỏ hơn mức này là quá nhỏ (video mẫu hay ở −15 … −20 dB)
AUDIBLE_RISE = 3.0           # dB: tiếng động phải nổi hơn đoạn trước ít nhất bằng này
WINDOW = 0.6
AFTER = 1.0


def level(video, start=None, length=None):
    """{mean, max} dB của đoạn video; None nếu không có tiếng hoặc đoạn rỗng."""
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-v", "info"]
    if start is not None:
        cmd += ["-ss", f"{max(0.0, start):.3f}"]
    if length is not None:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-i", str(video), "-vn", "-af", "volumedetect", "-f", "null", "-"]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=180).stderr
    mean, peak = re.search(r"mean_volume:\s*(-?[\d.]+|-inf)", out), re.search(r"max_volume:\s*(-?[\d.]+|-inf)", out)
    if not mean or not peak or "-inf" in (mean[1], peak[1]):
        return None
    return {"mean": float(mean[1]), "max": float(peak[1])}


def has_audio(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, timeout=30).stdout.strip()
    return bool(out)


def _event(video, at, length, label):
    now = level(video, at, max(WINDOW, min(length, AFTER)))   # tiếng vút / tiếng lên dần mở đầu rất nhỏ nên nhìn cả giây đầu
    before = level(video, max(0.0, at - WINDOW), min(WINDOW, at)) if at > 0.1 else None
    rise = None
    if now and before:
        rise = round(max(now["max"] - before["max"], now["mean"] - before["mean"]), 1)
    audible = bool(now) and now["max"] > -40 and (rise is None or rise >= AUDIBLE_RISE)
    return {"at": round(at, 2), "name": label, "window": now, "before": before, "rise": rise, "audible": audible}


def check(video, project):
    """Báo cáo: tổng thể, từng tiếng động, tiếng vút ở điểm cắt, kết luận."""
    report = {"video": str(video), "hasAudio": has_audio(video), "overall": None, "sfx": [], "whoosh": [], "problems": []}
    if not report["hasAudio"]:
        report["problems"].append("Bản dựng KHÔNG có luồng âm thanh.")
        report["ok"] = False
        return report
    report["overall"] = level(video)
    clips = [c for c in project.get("soundClips", []) if c.get("kind") == "sfx" and not c.get("muted")]
    for clip in clips:
        report["sfx"].append(_event(video, float(clip.get("start", 0)), float(clip.get("duration", WINDOW)), clip.get("name", "")))
    if project.get("whoosh"):
        for slot in project.get("slots", [])[1:]:
            report["whoosh"].append(_event(video, max(0.0, float(slot["a"]) - .12), .4, "whoosh"))
    overall = report["overall"]
    if not overall:
        report["problems"].append("Bản dựng im lặng hoàn toàn.")
    elif overall["mean"] < QUIET_MEAN:
        report["problems"].append(f"Âm thanh quá nhỏ: trung bình {overall['mean']} dB (dưới {QUIET_MEAN}). Tăng volume của tiếng động (tối đa 2) hoặc nhạc nền (music.vol, tối đa 1).")
    if not clips and not report["whoosh"]:
        report["problems"].append("Không có tiếng động nào (chỉ nhạc nền hoặc im lặng).")
    for item in report["sfx"] + report["whoosh"]:
        if not item["audible"]:
            report["problems"].append(f"Tiếng «{item['name']}» tại {item['at']} s không nghe thấy rõ (nổi hơn đoạn trước {item['rise']} dB, cần ≥ {AUDIBLE_RISE}). Tăng volume của tiếng này (tối đa 2), chọn tiếng to hơn hoặc dời khỏi chỗ nhạc đang to.")
    report["ok"] = not report["problems"]
    return report


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) != 2:
        print(__doc__)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    project = json.loads(open(argv[1], encoding="utf-8-sig").read())
    report = check(argv[0], project)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
