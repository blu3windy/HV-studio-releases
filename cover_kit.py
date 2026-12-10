"""Reels Cover / Thumbnail Generator (`1080×1920` JPEG with IG Profile 3:4 Safe Zone).

Exports `<project>_COVER.jpg` directly next to `<project>_FINAL.mp4` (never embedded inside the MP4
so 0-3s hook retention stays 100% live motion), keeping headline & badge strictly inside the centered
3:4 profile grid crop (`1080×1440`, y = 240..1680).
"""
import io
import os
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import graphics_kit
import project_manager
import studio_paths

W_OUT, H_OUT = 1080, 1920
# Centered 3:4 profile grid inside 9:16 (1080x1440 -> top=240, bottom=1680)
GRID_TOP = 240
GRID_BOT = 1680

COVER_STYLES = {
    "editorial": "Editorial 2-Font (Sang · Reels)",
    "bold": "Tiêu đề Đậm Nổi (Hook mạnh)",
    "card": "Thẻ Kính Mờ (Dễ đọc trên lưới)",
}

_WIN = "C:/Windows/Fonts/"
_MAC = "/System/Library/Fonts/Supplemental/"
_FONT_PATHS = {
    "bold": [_WIN + "segoeuib.ttf", _WIN + "arialbd.ttf", "/System/Library/Fonts/SFNS.ttf", _MAC + "Arial Bold.ttf"],
    "impact": [_WIN + "impact.ttf", _MAC + "Impact.ttf", _WIN + "arialbd.ttf", _MAC + "Arial Bold.ttf"],
    "serifItalic": [_WIN + "georgiai.ttf", _WIN + "georgiaz.ttf", _MAC + "Georgia Italic.ttf", _WIN + "timesi.ttf"],
    "timesItalic": [_WIN + "timesi.ttf", _WIN + "timesbi.ttf", _MAC + "Times New Roman Italic.ttf"],
    "sans": [_WIN + "segoeui.ttf", _WIN + "arial.ttf", "/System/Library/Fonts/HelveticaNeue.ttc", _MAC + "Arial.ttf"],
}


def _has_vi(text):
    return any(0x1E00 <= ord(c) <= 0x1EFF or ord(c) in (0x110, 0x111, 0x1A0, 0x1A1, 0x1AF, 0x1B0) for c in str(text))


def _font(kind, px, text=""):
    if kind == "serifItalic" and _has_vi(text):
        kind = "timesItalic"
    for p in _FONT_PATHS.get(kind, _FONT_PATHS["bold"]):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, max(12, int(round(px))))
            except OSError:
                pass
    return ImageFont.load_default()


def _extract_source_frame(source_path, t_sec=0.4):
    """Load an image or grab a crisp frame at t_sec from a video, cover-fitted to 1080×1920 RGB."""
    p = str(source_path or "").strip()
    if p.startswith("@"):
        try:
            p = studio_paths.abs_of(p)
        except Exception:
            pass
    if not p or not os.path.isfile(p):
        return Image.new("RGB", (W_OUT, H_OUT), (22, 26, 38))
    ext = Path(p).suffix.lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        im = Image.open(p).convert("RGB")
    else:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tmp = tf.name
        try:
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, float(t_sec)):.3f}", "-i", p,
                 "-frames:v", "1", tmp],
                check=True, timeout=25,
            )
            im = Image.open(tmp).convert("RGB")
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    # Center-cover fit to 1080×1920 (keep upper-center portrait bias)
    sw, sh = im.size
    sc = max(W_OUT / max(1, sw), H_OUT / max(1, sh))
    nw, nh = max(W_OUT, int(round(sw * sc))), max(H_OUT, int(round(sh * sc)))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - W_OUT) // 2
    y0 = int((nh - H_OUT) * 0.35)
    return im.crop((x0, y0, x0 + W_OUT, y0 + H_OUT))


def _apply_vignette(im, pos="bottom"):
    """Add smooth dark gradient behind the headline area inside the 3:4 zone for razor legibility (fast 1px strip)."""
    w, h = im.size
    strip = Image.new("RGBA", (1, h), (0, 0, 0, 0))
    px = strip.load()
    for y in range(h):
        a = 0.0
        if pos == "top":
            if y < 950:
                a = max(a, (1.0 - y / 950.0) ** 1.3 * 0.68)
        elif pos == "center":
            dist = abs(y - h * 0.5) / (h * 0.36)
            if dist < 1.0:
                a = max(a, (1.0 - dist) ** 1.2 * 0.55)
        else:   # bottom inside 3:4 safe zone
            if y > 960:
                a = max(a, ((y - 960) / (h - 960)) ** 1.2 * 0.78)
        if y < 480:
            a = max(a, (1.0 - y / 480.0) ** 1.6 * 0.35)
        if a > 0.005:
            px[0, y] = (8, 10, 18, int(min(220, a * 255)))
    grad = strip.resize((w, h), Image.Resampling.NEAREST)
    return Image.alpha_composite(im.convert("RGBA"), grad)


def _balanced_lines(draw, text, font, max_w):
    """Split headline into balanced lines with ZERO single-character/widow word wrap."""
    words = " ".join(str(text or "").split()).split()
    if not words:
        return [""]
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if not cur or draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    # Rebalance last line if it is a single tiny orphan/widow word
    if len(lines) >= 2:
        last_words = lines[-1].split()
        prev_words = lines[-2].split()
        if len(last_words) == 1 and len(prev_words) >= 3:
            cand_last = prev_words[-1] + " " + lines[-1]
            if draw.textlength(cand_last, font=font) <= max_w * 1.04:
                lines[-2] = " ".join(prev_words[:-1])
                lines[-1] = cand_last
    return lines


def render_cover(source_path, title="Stop Guessing — [See Real Results]", badge="", style="editorial",
                 pos="bottom", accent="#ffe27a", t_sec=0.4, show_guide=False, scale=1.0):
    """Build a crisp 1080×1920 PIL RGB cover image strictly aligned to IG's 3:4 profile safe zone."""
    base = _extract_source_frame(source_path, t_sec=t_sec)
    im = _apply_vignette(base, pos=pos)
    d = ImageDraw.Draw(im)

    style = str(style or "editorial").lower()
    if style not in COVER_STYLES:
        style = "editorial"
    acc_rgb = graphics_kit._hex_rgb(accent, (255, 226, 122))
    safe_margin_x = 92
    max_w = W_OUT - safe_margin_x * 2

    # Position anchor strictly inside 3:4 safe zone (y = 240..1680 -> text kept inside y = 360..1540!)
    if pos == "top":
        anchor_y = 430
    elif pos == "center":
        anchor_y = 920
    else:
        anchor_y = 1290

    # Optional small top category badge pill
    badge_txt = " ".join(str(badge or "").split()).upper()
    if badge_txt:
        fb = _font("bold", 34, badge_txt)
        bw = d.textlength(badge_txt, font=fb) + 54
        bh = 62
        bx0 = (W_OUT - bw) / 2
        by0 = anchor_y - 96
        pill = Image.new("RGBA", (W_OUT, H_OUT), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pill)
        pd.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=bh // 2,
                             fill=(14, 18, 28, 205), outline=(*acc_rgb, 215), width=3)
        bb = pd.textbbox((0, 0), badge_txt, font=fb)
        pd.text((bx0 + 27, by0 + (bh - (bb[3] - bb[1])) / 2 - bb[1]), badge_txt, font=fb, fill=(*acc_rgb, 255))
        im = Image.alpha_composite(im, pill)
        d = ImageDraw.Draw(im)

    clean_title = str(title or "").strip() or "Watch Before Buying"
    if style == "editorial":
        # 2-font Editorial cover: crisp sans + larger italic serif for [keywords]
        if "[" not in clean_title:
            parts = clean_title.rsplit(None, 2)
            raw = f"{parts[0]} [{' '.join(parts[1:])}]" if len(parts) >= 3 else f"[{clean_title}]"
        else:
            raw = clean_title
        plain = raw.replace("[", "").replace("]", "")
        f_reg = _font("bold", 78, plain)
        f_emp = _font("serifItalic", 118, plain)
        space_w = d.textlength(" ", font=f_reg) * 1.15
        rows = []
        for para in raw.split("\n"):
            toks = []
            for seg in re.split(r"(\[[^\]]+\])", para):
                if not seg:
                    continue
                emp = seg.startswith("[") and seg.endswith("]")
                body = seg[1:-1].strip() if emp else seg
                for w_tok in body.split():
                    ff = f_emp if emp else f_reg
                    toks.append((w_tok, emp, ff, d.textlength(w_tok, font=ff)))
            cur, cw = [], 0.0
            for tok in toks:
                add = tok[3] + (space_w if cur else 0.0)
                if cur and cw + add > max_w:
                    rows.append(cur)
                    cur, cw = [tok], tok[3]
                else:
                    cur.append(tok)
                    cw += add
            if cur:
                rows.append(cur)
        rows = rows[:4] or [[(plain, False, f_reg, d.textlength(plain, font=f_reg))]]
        asc_r, _ = f_reg.getmetrics()
        asc_e, _ = f_emp.getmetrics()
        sh = Image.new("RGBA", (W_OUT, H_OUT), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        placements = []
        cy = anchor_y
        for row in rows:
            rw = sum(t[3] for t in row) + space_w * max(0, len(row) - 1)
            has_e = any(t[1] for t in row)
            base_asc = asc_e if has_e else asc_r
            cx = (W_OUT - rw) / 2
            for idx_w, (word, emp, ff, ww) in enumerate(row):
                ty = cy + (base_asc - (asc_e if emp else asc_r))
                placements.append((cx, ty, word, emp, ff))
                sd.text((cx + 5, ty + 6), word, font=ff, fill=(0, 0, 0, 210), stroke_width=4, stroke_fill=(0, 0, 0, 210))
                cx += ww + (space_w if idx_w + 1 < len(row) else 0.0)
            cy += 126 if has_e else 94
        sh = sh.filter(ImageFilter.GaussianBlur(10))
        im = Image.alpha_composite(im, sh)
        d = ImageDraw.Draw(im)
        for cx, ty, word, emp, ff in placements:
            col = (*acc_rgb, 255) if emp else (255, 255, 255, 255)
            d.text((cx, ty), word, font=ff, fill=col, stroke_width=3, stroke_fill=(12, 14, 22, 215))
    elif style == "card":
        plain = clean_title.replace("[", "").replace("]", "")
        f_hd = _font("bold", 78, plain)
        lines = _balanced_lines(d, plain, f_hd, max_w - 84)[:3]
        lh = 98
        bh = len(lines) * lh + 76
        by0 = max(GRID_TOP + 60, min(GRID_BOT - bh - 70, anchor_y - 20))
        card_im = Image.new("RGBA", (W_OUT, H_OUT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card_im)
        cd.rounded_rectangle([68, by0, W_OUT - 68, by0 + bh], radius=32,
                             fill=(14, 18, 30, 218), outline=(*acc_rgb, 210), width=4)
        for i, ln in enumerate(lines):
            lw = cd.textlength(ln, font=f_hd)
            cd.text(((W_OUT - lw) / 2, by0 + 36 + i * lh), ln, font=f_hd, fill=(255, 255, 255, 255))
        im = Image.alpha_composite(im, card_im)
        d = ImageDraw.Draw(im)
    else:   # "bold" high-CTR hook headline
        plain = clean_title.replace("[", "").replace("]", "")
        f_hd = _font("impact", 96, plain)
        lines = _balanced_lines(d, plain, f_hd, max_w)[:3]
        lh = 114
        sh = Image.new("RGBA", (W_OUT, H_OUT), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        cy = anchor_y
        for i, ln in enumerate(lines):
            lw = d.textlength(ln, font=f_hd)
            tx = (W_OUT - lw) / 2
            sd.text((tx + 6, cy + i * lh + 8), ln, font=f_hd, fill=(0, 0, 0, 220), stroke_width=14, stroke_fill=(0, 0, 0, 220))
        sh = sh.filter(ImageFilter.GaussianBlur(10))
        im = Image.alpha_composite(im, sh)
        d = ImageDraw.Draw(im)
        for i, ln in enumerate(lines):
            lw = d.textlength(ln, font=f_hd)
            tx = (W_OUT - lw) / 2
            col = (*acc_rgb, 255) if (i == len(lines) - 1 and len(lines) > 1) else (255, 255, 255, 255)
            d.text((tx, cy + i * lh), ln, font=f_hd, fill=col, stroke_width=10, stroke_fill=(12, 14, 22, 255))

    # Optional 3:4 IG Profile Grid guide overlay (for UI preview only, NEVER saved to final file)
    if show_guide:
        g = Image.new("RGBA", (W_OUT, H_OUT), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        gd.rectangle([0, 0, W_OUT, GRID_TOP], fill=(0, 0, 0, 95))
        gd.rectangle([0, GRID_BOT, W_OUT, H_OUT], fill=(0, 0, 0, 95))
        for x in range(0, W_OUT, 28):
            gd.line([(x, GRID_TOP), (min(W_OUT, x + 16), GRID_TOP)], fill=(85, 203, 237, 235), width=4)
            gd.line([(x, GRID_BOT), (min(W_OUT, x + 16), GRID_BOT)], fill=(85, 203, 237, 235), width=4)
        fg = _font("bold", 28)
        gd.text((28, GRID_TOP + 14), "KHUNG AN TOÀN LƯỚI IG PROFILE 3:4", font=fg, fill=(85, 203, 237, 240))
        im = Image.alpha_composite(im, g)

    rgb = im.convert("RGB")
    if scale and 0.15 <= float(scale) < 0.99:
        rgb = rgb.resize((max(100, int(W_OUT * float(scale))), max(100, int(H_OUT * float(scale)))), Image.Resampling.LANCZOS)
    return rgb


def pick_project_cover_source(proj, slot_idx=0):
    """Find best visual source path for a project's cover (chosen slot clip -> first valid clip -> latest final video)."""
    slots = proj.get("slots") or []
    if 0 <= slot_idx < len(slots):
        p = ((slots[slot_idx].get("clip") or {}).get("path") or "").strip()
        if p and os.path.isfile(p):
            return p, float((slots[slot_idx].get("clip") or {}).get("in") or 0.0) + 0.35
    for s in slots:
        p = ((s.get("clip") or {}).get("path") or "").strip()
        if p and os.path.isfile(p):
            return p, float((s.get("clip") or {}).get("in") or 0.0) + 0.35
    return "", 0.0


def export_project_cover(proj, title="", badge="", style="editorial", pos="bottom", accent="#ffe27a",
                         slot_idx=0, t_sec=None, source_path=""):
    """Export `<project>_COVER.jpg` directly inside the project's canonical output folder (FINAL_ORGANIC / FINAL_ADS)."""
    pname = re.sub(r"[^A-Za-z0-9_\-]", "_", str(proj.get("name") or "video")) or "video"
    prod = str(proj.get("product") or studio_paths.DEFAULT_PRODUCT)
    pfolder = project_manager.normalize_folder(proj.get("folder"))
    src = str(source_path or "").strip()
    if src and src.startswith("@"):
        try:
            src = studio_paths.abs_of(src)
        except Exception:
            pass
    if not src or not os.path.isfile(src):
        src, auto_t = pick_project_cover_source(proj, int(slot_idx or 0))
        if t_sec in (None, ""):
            t_sec = auto_t
    if t_sec in (None, ""):
        t_sec = 0.4
    if not title:
        # Grab first scene's headline as sensible default
        for s in proj.get("slots") or []:
            txts = [t.get("text", "").strip() for t in (s.get("texts") or []) if (t.get("text") or "").strip()]
            if txts:
                title = txts[0]
                break
    out_dir = studio_paths.final_output_dir(prod, pname, folder=pfolder, create=True)
    out_path = Path(out_dir) / f"{pname}_COVER.jpg"
    im = render_cover(src, title=title, badge=badge, style=style, pos=pos, accent=accent, t_sec=float(t_sec), show_guide=False)
    im.save(out_path, format="JPEG", quality=93, optimize=True)
    return {"ok": True, "file": str(out_path), "name": out_path.name, "url": "/out/" + out_path.name}
