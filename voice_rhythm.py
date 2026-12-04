"""Estimate and synthesize natural per-sentence pacing without changing words."""
import copy
import os
import subprocess

import numpy as np


def speech_bounds(path):
    data = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1",
                                    "-ar", "16000", "-f", "f32le", "-"])
    samples = np.frombuffer(data, dtype="<f4")
    size = len(samples) // 320
    if not size:
        raise ValueError("Không đọc được mẫu giọng")
    frames = samples[:size * 320].reshape(-1, 320)
    energy = np.sqrt(np.mean(frames * frames, axis=1))
    active = np.flatnonzero(energy > max(.0008, float(energy.max()) * .025))
    if not len(active):
        raise ValueError("Mẫu giọng không có lời rõ")
    return max(0, active[0] * .02 - .06), min(len(samples) / 16000, (active[-1] + 1) * .02 + .10)


async def plan(project, synthesize):
    voice = project["voice"]
    lines = copy.deepcopy(project.get("lines", []))
    if not any((line.get("text") or "").strip() for line in lines):
        raise ValueError("Thêm lời đọc trước khi phân tích nhịp")
    if len(lines) > 100 or sum(len(line.get("text", "")) for line in lines) > 20000:
        raise ValueError("Mỗi lượt phân tích tối đa 100 câu và 20.000 ký tự")
    report = []
    for index, line in enumerate(lines):
        if not (line.get("text") or "").strip():
            continue
        window = float(line["b"]) - float(line["a"])
        if window < .4:
            raise ValueError(f"Câu {index + 1} có ô thời gian quá ngắn")
        neutral, = await synthesize([{"text": line["text"]}], voice, "+0%")
        start, end = speech_bounds(neutral)
        target = max(.3, window - .25)
        percent = max(-15, min(15, round(((end - start) / target - 1) * 100)))
        for attempt in range(3):
            rate = f"{percent:+d}%"
            path, = await synthesize([{"text": line["text"]}], voice, rate)
            start, end = speech_bounds(path)
            if end - start <= window - .08 or percent >= 35:
                break
            percent = min(35, percent + max(2, round(((end - start) / target - 1) * 100)))
        if end - start > window:
            raise ValueError(f"Câu {index + 1} còn dài hơn ô. Hãy tăng thời gian câu này.")
        line.update(voiceRate=rate, trimStart=round(float(start), 4), trimEnd=round(float(end), 4),
                    trimVoice=voice, trimRate=rate, trimText=line["text"])
        line.pop("speechEdit", None)
        report.append({"index": index, "rate": rate, "speech": round(float(end - start), 2),
                       "window": round(window, 2), "gap": round(float(window - (end - start)), 2),
                       "sample": "/voice-sample/" + os.path.basename(path)})
    return {"voice": voice, "rate": "+0%", "lines": lines, "report": report}