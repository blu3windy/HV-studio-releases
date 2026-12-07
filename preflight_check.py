"""Trạm kiểm định tự động trước khi dựng video (Preflight Gate).

Đảm bảo mọi quy tắc cốt lõi trong studio-rules + Keyframes được kiểm bằng CODE (0.02 giây)
thay vì chỉ trông chờ AI nhớ đọc hết nhiều file SKILL.md:
  1. Cảnh đủ clip hợp lệ, không hụt thời lượng gây đứng hình cuối cảnh.
  2. Hook 3 giây đầu có chữ tiêu đề và có chuyển động (slide/pop/drop...), không đứng im.
  3. Chữ đã gắn kiểu (không để chip trắng trơn), không dùng gạch ngang dài (—), nằm trong vùng an toàn.
  4. Âm thanh rõ ràng: có Giọng đọc AI (ưu tiên VieNeu/Chatterbox khi máy đã cài), khớp nhịp cảnh (Voice-First).
  5. Nhạc nền tự hạ dưới giọng (mix.polish + vol nhỏ) hoặc đủ to khi không có lời.
  6. Tiếng động (SFX / Whoosh) có mặt và không lặp cùng một file 2 lần liên tiếp.

Chạy tay:  python preflight_check.py <tên_dự_án_hoặc_file.json>
"""
import json
import os
import sys
from pathlib import Path

import studio_paths
import text_styles
import voice_library


def _texts_of(slot):
    texts = slot.get("texts")
    if texts is None:
        ov = slot.get("overlay") or {}
        texts = [ov] if ov.get("text") else []
    return [t for t in texts if str(t.get("text") or "").strip() and t.get("style", "chip-white") != "none"]


def check_project(project):
    """Trả {'ok': bool, 'blockers': [...], 'warnings': [...], 'checks': {...}, 'fix_hints': [...]}."""
    project = studio_paths.remap_tree(json.loads(json.dumps(project)))
    blockers = []
    warnings = []
    checks = {}

    slots = project.get("slots") or []
    if not slots:
        blockers.append("Dự án chưa có cảnh nào.")
        return {"ok": False, "blockers": blockers, "warnings": warnings, "checks": {"clips": False}}

    # 1. Kiểm clip từng cảnh
    clip_errors = []
    for idx, s in enumerate(slots):
        a, b = float(s.get("a", 0)), float(s.get("b", 0))
        dur = round(b - a, 3)
        if dur <= 0.1:
            clip_errors.append(f"Cảnh {idx + 1} có độ dài không hợp lệ ({dur}s).")
            continue
        clip = s.get("clip") or {}
        cpath = clip.get("path") or ""
        if not cpath or not os.path.exists(cpath):
            clip_errors.append(f"Cảnh {idx + 1} chưa có clip (hoặc file clip không tồn tại).")
            continue
        is_img = str(cpath).lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        src_dur = float(clip.get("dur") or 0)
        if not is_img and src_dur > 0:
            need = float(clip.get("in") or 0) + dur * float(clip.get("speed") or 1.0)
            if need > src_dur + 0.12:
                clip_errors.append(f"Cảnh {idx + 1}: clip nguồn dài {src_dur:.1f}s nhưng cần tới giây {need:.1f}s (sẽ bị đứng hình cuối cảnh).")
    checks["clips"] = not clip_errors
    blockers.extend(clip_errors)

    # 2. Kiểm Hook 3 giây đầu (tiêu đề + chuyển động)
    early_texts = []
    for s in slots:
        if float(s.get("a", 0)) >= 3.0:
            break
        for t in _texts_of(s):
            if float(s.get("a", 0)) + float(t.get("t0") or 0) < 3.0:
                early_texts.append(t)
    if not early_texts:
        checks["hook_3s"] = False
        blockers.append("3 giây đầu chưa có chữ Hook trên hình (dễ bị người xem lướt qua). Thêm chữ bằng action:\"text\" ở cảnh 0.")
    else:
        moving = any((t.get("anim") or "none") != "none" for t in early_texts)
        checks["hook_3s"] = moving
        if not moving:
            blockers.append("Chữ Hook ở 3 giây đầu đang đứng im (anim=\"none\"). Chọn recipe có chuyển động như serifTitle, serifCard, figmaSpotlight, hookRed.")

    # 3. Kiểm kiểu chữ, dấu gạch dài (—) và vùng an toàn
    text_issues = []
    for idx, s in enumerate(slots):
        for t in _texts_of(s):
            raw = str(t.get("text") or "").strip()
            if text_styles.is_plain(t) and t.get("plate") != "figma":
                text_issues.append(f"Cảnh {idx + 1}: chữ «{raw[:28]}» chưa gắn kiểu (recipe) của kênh.")
            if "—" in raw:
                text_issues.append(f"Cảnh {idx + 1}: chữ «{raw[:28]}» chứa gạch ngang dài (—), cần đổi sang dấu phẩy hoặc xuống dòng.")
            y = t.get("y")
            if y not in (None, ""):
                yv = float(y)
                if yv < 3 or yv > 91:
                    text_issues.append(f"Cảnh {idx + 1}: chữ đặt ở y={yv:g}% nằm ngoài vùng an toàn nền tảng (nên giữ trong 4%..88%).")
    checks["text_style"] = not text_issues
    blockers.extend(text_issues)

    # 4. Kiểm Giọng đọc AI, Nhịp câu (Voice-First) và Âm thanh chính
    sound_clips = project.get("soundClips") or []
    has_orig = bool(project.get("originalAudio")) or any(c.get("kind") == "original" and not c.get("muted") for c in sound_clips)
    lines = [ln for ln in (project.get("lines") or []) if str(ln.get("text") or "").strip()]
    voice_enabled = project.get("voiceEnabled", bool(lines))
    mus = project.get("music") or {}
    has_music = not project.get("musicMuted") and bool(mus.get("path"))

    if project.get("voiceEnabled") is True and not lines and not has_orig:
        blockers.append("Đang bật chế độ Giọng đọc AI nhưng chưa có câu lời thoại nào (lines đang trống).")
        checks["voice"] = False
    elif not has_orig and not (voice_enabled and lines) and not has_music:
        blockers.append("Video đang hoàn toàn không có tiếng (không lời đọc, không tiếng gốc, không nhạc nền).")
        checks["voice"] = False
    else:
        checks["voice"] = True
        if not has_orig and not (voice_enabled and lines):
            warnings.append("Video mới chỉ có nhạc nền, chưa có Giọng đọc AI. Nên thêm lời đọc (action:\"voice\") để giữ chân tốt hơn.")
        elif voice_enabled and lines:
            vname = project.get("voice") or ""
            vlang = voice_library.voice_lang(vname)
            best_ai = voice_library.default_voice_for(vlang)
            if not voice_library.is_local_voice(vname) and voice_library.is_local_voice(best_ai):
                warnings.append(f"Đang dùng giọng Edge online ({vname}) trong khi máy đã có sẵn giọng AI tự nhiên ({best_ai}). Nên đổi sang {best_ai}.")
            for li, ln in enumerate(lines):
                span = max(0.2, float(ln.get("b", 0)) - float(ln.get("a", 0)))
                words = len(str(ln.get("text") or "").split())
                if words / span > 4.6:
                    warnings.append(f"Câu thoại {li + 1} có {words} từ trong {span:.1f}s (hơi gấp, dễ bị tua nhanh). Có thể gọi action:\"voice_fit\" để co cảnh khớp nhịp lời.")

    # 5. Kiểm Nhạc nền & Ducking
    if voice_enabled and lines and has_music:
        vol = float(mus.get("vol", 0.2))
        polish = bool((project.get("mix") or {}).get("polish"))
        if vol > 0.45 and not polish:
            warnings.append(f"Nhạc nền đang để khá to (vol={vol:.2f}) khi có giọng đọc và chưa bật mix.polish — nhạc dễ át lời.")
    elif not has_orig and not (voice_enabled and lines) and has_music:
        vol = float(mus.get("vol", 0.2))
        if vol < 0.55:
            warnings.append(f"Video không có lời đọc mà nhạc nền đặt nhỏ (vol={vol:.2f}) — bản xuất dễ dưới -26 dB.")

    # 6. Kiểm Tiếng động (SFX / Whoosh) & lỗi lặp 2 file liên tiếp
    sfx_items = [c for c in sound_clips if c.get("kind") == "sfx" and not c.get("muted")]
    sfx_items.sort(key=lambda c: float(c.get("start", 0)))
    dup_sfx = False
    for prev_c, cur_c in zip(sfx_items, sfx_items[1:]):
        if prev_c.get("soundId") and prev_c.get("soundId") == cur_c.get("soundId"):
            dup_sfx = True
            blockers.append(f"Tiếng động «{cur_c.get('name') or cur_c.get('soundId')}» bị đặt trùng 2 lần liên tiếp (tại {prev_c.get('start')}s và {cur_c.get('start')}s). Hãy đổi file khác.")
            break
    has_sfx = bool(sfx_items) or bool(project.get("whoosh"))
    checks["sfx"] = has_sfx and not dup_sfx
    if not has_sfx:
        warnings.append("Chưa có tiếng động (SFX) hay tiếng vút chuyển cảnh (whoosh). Thêm action:\"sfx\" hoặc action:\"whoosh\" để tạo điểm nhấn.")

    ok = not blockers
    summary = ("✔ Đạt cổng kiểm định trước khi dựng"
               + (f" ({len(warnings)} lưu ý nhỏ)" if warnings else "")
               if ok else f"✖ Chưa đạt cổng kiểm định: {len(blockers)} lỗi cần sửa trước khi xuất bản cuối")
    return {
        "ok": ok,
        "summary": summary,
        "blockers": blockers,
        "warnings": warnings,
        "checks": checks,
    }


def load_and_check(name_or_path, proj_dir=None):
    p = Path(name_or_path)
    if not p.is_file():
        root = Path(proj_dir) if proj_dir else (Path(__file__).resolve().parent / "data" / "projects")
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(name_or_path))
        p = root / f"{safe}.json"
    if not p.is_file():
        raise FileNotFoundError(f"Không tìm thấy dự án: {p}")
    project = json.loads(p.read_text(encoding="utf-8-sig"))
    return check_project(project)


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) != 1:
        print(__doc__)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    report = load_and_check(argv[0])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
