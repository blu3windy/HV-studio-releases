"""Mốc thời lượng video của Muse và cách phủ đủ thời lượng một cảnh.

Đo thật trên tài khoản Muse (12/2026): không có tham số thời lượng, Muse chỉ đọc chữ "N seconds long" trong prompt rồi tự chọn:
5 s -> 5,00 s đúng; 7 / 7,5 / 8 / 9 s -> 10,00 s (làm tròn LÊN); 15 s -> 10,00 s (trần mỗi lần tạo là 10 s).
Vì vậy: mỗi video chỉ có 5 s hoặc 10 s; cảnh dài hơn 10 s phải tạo nhiều đoạn nối nhau rồi ghép lại.
Clip luôn tạo DÀI HƠN hoặc bằng cảnh; phần thừa nằm ở cuối và được cắt khi dựng (clip đặt vào cảnh với "in" = 0).
Nếu Muse mở thêm mốc (ví dụ 15 s) chỉ cần sửa MARKS."""

MARKS = (5, 10)
MAX_CLIP = MARKS[-1]


def mark_for(seconds):
    """Mốc nhỏ nhất >= seconds (tối đa MAX_CLIP)."""
    s = float(seconds)
    return next((m for m in MARKS if m >= s - 1e-6), MAX_CLIP)


def segments(length):
    """Danh sách độ dài (mốc) các đoạn cần tạo để phủ đủ `length` giây. Ví dụ 3->[5], 7.5->[10], 12->[10,5], 20->[10,10]."""
    left = max(float(length), 0.1)
    out = []
    while left > MAX_CLIP + 1e-6:
        out.append(MAX_CLIP)
        left -= MAX_CLIP
    out.append(mark_for(left))
    return out


def snap(duration):
    """Đưa số giây tùy ý (flow cũ có thể ghi 6/8/9) về đúng mốc Muse sẽ làm."""
    try:
        d = float(duration)
    except (TypeError, ValueError):
        d = MARKS[0]
    return mark_for(d)


def timing_note(length, segs, k):
    """Câu dặn Muse/AI: toàn bộ hành động nằm gọn trong thời lượng cảnh, phần thừa chỉ là đoạn giữ yên để cắt bỏ."""
    total = sum(segs)
    start = sum(segs[:k])
    end = start + segs[k]
    shown = min(end, length) - start
    head = ""
    if len(segs) > 1:
        head = (f"SEGMENT {k + 1}/{len(segs)} of one continuous take (this clip covers scene seconds {start:g}-{min(end, length):.1f}). "
                + ("Start from the exact first frame image. " if k == 0 else "Continue seamlessly from the last frame of the previous clip, same subject, light and framing. "))
    if shown >= segs[k] - 0.05:
        tail = f"This clip is {segs[k]} seconds long and ALL of it is used: keep meaningful motion through the whole clip."
    else:
        tail = (f"This clip is generated as {segs[k]} seconds long but only its FIRST {shown:.1f} seconds are used (the scene lasts {length:.1f}s). "
                f"Put ALL meaningful action, the product reveal and the camera move inside the first {shown:.1f}s. From {shown:.1f}s to {segs[k]}s just hold a calm, stable, neutral continuation of the same shot "
                "(no new action, no cut, no text, no new objects): those extra seconds are cropped away in editing.")
    return "TIMING: " + head + tail
