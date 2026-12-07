"""Tiếng động (SFX) cho dự án: tìm trong kho, đặt đúng giây, kiểm có thật sự trộn vào bản dựng.

Dự án lưu tiếng động trong project["soundClips"] (cùng chỗ với lớp âm thanh của trình dựng) và cờ project["whoosh"]
(tiếng vút ở mỗi điểm cắt). Trộn nằm ở server.build_audio.
"""
import re
import subprocess
import uuid

import sound_library

DEFAULT_VOLUME = 1.2         # tiếng động phải nổi hơn nhạc nền (tối đa 2)
MAX_LENGTH = 4.0             # giây: tiếng động dài hơn thì cắt bớt, không để đè cả cảnh
LIMIT = 40
GUIDE = {                    # gợi ý chọn tiếng theo việc đang xảy ra trên hình
    "chữ bật ra": "pop, click, ui", "chuyển cảnh": "whoosh, swipe", "khoanh đỏ / mũi tên": "ding, swipe, pop",
    "pháo giấy": "party popper, confetti", "chốt mua hàng": "cash, ding, success", "ảnh trước/sau": "swoosh, reveal",
}


class SfxError(ValueError):
    pass


def _find(sound):
    sound = str(sound or "").strip()
    if not sound:
        raise SfxError("Chọn tiếng động: mã hoặc tên (xem danh sách ở /api/easy/sfx?q=...).")
    catalog = [s for s in sound_library.catalog() if s["kind"] == "sfx"]
    exact = [s for s in catalog if s["id"] == sound or s["name"].lower() == sound.lower() or (s.get("title") or "").lower() == sound.lower()]
    if len(exact) == 1:
        return exact[0]
    words = [w for w in re.split(r"\W+", sound.lower()) if w]
    loose = [s for s in catalog if all(w in (s["name"] + " " + s["category"] + " " + (s.get("title") or "")).lower() for w in words)] if words else []
    if len(exact) > 1 or len(loose) > 1:
        names = ", ".join(s["name"] for s in (exact or loose)[:6])
        raise SfxError(f"Có nhiều tiếng khớp «{sound}»: {names}. Dùng mã hoặc tên đầy đủ.")
    if not loose:
        raise SfxError(f"Không có tiếng động «{sound}» trong kho.")
    return loose[0]


def search(query="", category="", limit=LIMIT):
    words = [w for w in re.split(r"\W+", str(query or "").lower()) if w]
    category = str(category or "").lower()
    found = []
    for item in sound_library.catalog():
        if item["kind"] != "sfx":
            continue
        text = (item["name"] + " " + item["category"] + " " + (item.get("title") or "")).lower()
        if all(w in text for w in words) and (not category or category in item["category"].lower()):
            found.append({"id": item["id"], "name": item["name"], "category": item["category"], "duration": item.get("duration")})
    return {"total": len(found), "items": found[:max(1, min(200, int(limit or LIMIT)))], "guide": GUIDE}


def length_of(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, timeout=30).stdout.strip()
    try:
        return max(0.05, float(out))
    except ValueError:
        raise SfxError("Không đọc được độ dài tiếng động.") from None


def total_of(project):
    return max((s["b"] for s in project.get("slots", [])), default=0)


def add(project, sound, at, slot=None, volume=None, duration=None, why=""):
    """Đặt một tiếng động tại giây `at` của video (hoặc `at` tính từ đầu cảnh `slot`)."""
    item = _find(sound)
    total = total_of(project)
    try:
        at = float(at)
        volume = DEFAULT_VOLUME if volume in (None, "") else float(volume)
    except (TypeError, ValueError):
        raise SfxError("Giây và âm lượng phải là số.") from None
    if slot not in (None, ""):
        try:
            at += float(project["slots"][int(slot)]["a"])
        except (IndexError, TypeError, ValueError):
            raise SfxError("Cảnh không hợp lệ.") from None
    if not 0 <= at < total:
        raise SfxError(f"Giây đặt tiếng phải nằm trong video (0 – {total:.1f}).")
    if not 0 <= volume <= 2:
        raise SfxError("Âm lượng từ 0 đến 2.")
    source = float(item.get("duration") or length_of(item["path"]))
    length = min(source, MAX_LENGTH, total - at)
    if duration not in (None, ""):
        length = min(length, max(.05, float(duration)))
    clip = {"id": str(uuid.uuid4()), "soundId": item["id"], "name": item["name"], "kind": "sfx", "start": round(at, 3), "duration": round(length, 3),
            "sourceDuration": round(source, 3), "offset": 0, "speed": 1, "volume": round(volume, 3), "fadeIn": .005, "fadeOut": .02, "muted": False}
    if why:
        clip["why"] = str(why)[:80]
    project.setdefault("soundClips", []).append(clip)
    project["soundClips"].sort(key=lambda c: c.get("start", 0))
    return clip


def clear(project, slot=None):
    """Xoá tiếng động đã đặt (cả video, hoặc chỉ trong một cảnh). Không đụng nhạc nền và tiếng gốc."""
    low, high = 0, float("inf")
    if slot not in (None, ""):
        try:
            s = project["slots"][int(slot)]
        except (IndexError, TypeError, ValueError):
            raise SfxError("Cảnh không hợp lệ.") from None
        low, high = s["a"], s["b"]
    keep = [c for c in project.get("soundClips", []) if not (c.get("kind") == "sfx" and low <= c.get("start", 0) < high)]
    removed = len(project.get("soundClips", [])) - len(keep)
    project["soundClips"] = keep
    return removed


def listing(project):
    return [{"at": c["start"], "name": c.get("name", ""), "volume": c.get("volume"), "length": c.get("duration"), "why": c.get("why", "")}
            for c in project.get("soundClips", []) if c.get("kind") == "sfx" and not c.get("muted")]
