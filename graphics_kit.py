"""Built-in Viral Motion Graphic Cards (14 templates across Money/Pricing, Social/Comments, Alerts/Progress, Social Proof).

Renders 2x-supersampled frosted-glass & native-UI viral cards with internal micro-animations:
- Rolling money deduction / deposit counters (`money_loss`, `money_gain`)
- Animated diagonal red strikethrough on price comparison (`price_compare`)
- Digital order receipt with bouncing PAID stamp (`receipt`)
- Frosted iOS/IG notification pill (`notif`), TikTok/IG Reply comment bubble (`comment`), 2-bubble iMessage chat (`imessage`),
  live typewriter Google/TikTok search bar (`search_bar`)
- Pulsing red Warning/STOP pattern-interrupt (`warning`), animated glowing Toggle Switches (`checklist`),
  animated Myth vs Fact / Do vs Don't (`pros_cons`), animated Day 1 -> Day 14 progress bar (`progress`)
- Animated Stat Counter (`stat`) & sequential 5-Star Verified Review (`review`).
Works identically on Windows and macOS via PIL + OpenCV + motion_fx.
"""
import math
import os
import uuid

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import motion_fx
import smooth
import studio_paths

CARD_KINDS = {
    # Money & Conversion
    "money_loss": "💸 Mất tiền / Trừ tài khoản",
    "money_gain": "💰 Tiền về / Tiết kiệm",
    "price_compare": "⚖️ So sánh giá (Đắt vs Rẻ)",
    "receipt": "🧾 Hóa đơn / Đã thanh toán",
    # Social & Native UI
    "notif": "🔔 Thẻ thông báo (IG/iOS)",
    "comment": "💬 Trả lời bình luận (TikTok/IG)",
    "imessage": "📱 Tin nhắn iMessage / DM",
    "search_bar": "🔍 Thanh tìm kiếm gõ chữ",
    # Hooks, Alerts & Progress
    "warning": "🚨 Cảnh báo đỏ / STOP",
    "checklist": "☑️ Bảng công tắc gạt (Toggle)",
    "pros_cons": "✅❌ Tránh làm vs Nên làm",
    "progress": "⏳ Thanh lộ trình (Day 1 → 14)",
    # Social Proof
    "stat": "📊 Thẻ số liệu nhảy số",
    "review": "⭐ Đánh giá 5 sao khách hàng",
}

CARD_GROUPS = {
    "money": ["money_loss", "money_gain", "price_compare", "receipt"],
    "social": ["notif", "comment", "imessage", "search_bar"],
    "hook": ["warning", "checklist", "pros_cons", "progress"],
    "proof": ["stat", "review"],
}

_WIN = "C:/Windows/Fonts/"
_MAC = "/System/Library/Fonts/Supplemental/"
_FONT_CACHE = {}

_BOLD_PATHS = [
    _WIN + "segoeuib.ttf", _WIN + "arialbd.ttf",
    "/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/HelveticaNeue.ttc",
    _MAC + "Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
_REG_PATHS = [
    _WIN + "segoeui.ttf", _WIN + "arial.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc", _MAC + "Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _font(bold, px):
    px = max(10, int(round(px)))
    key = (bool(bold), px)
    if key not in _FONT_CACHE:
        paths = _BOLD_PATHS if bold else _REG_PATHS
        chosen = None
        for p in paths:
            if os.path.exists(p):
                try:
                    chosen = ImageFont.truetype(p, px)
                    break
                except OSError:
                    pass
        _FONT_CACHE[key] = chosen or ImageFont.load_default()
    return _FONT_CACHE[key]


def _hex_rgb(code, fallback=(249, 207, 31)):
    try:
        s = str(code or "").strip().lstrip("#")
        if len(s) == 3:
            s = "".join(c * 2 for c in s)
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except Exception:
        return fallback


def _fit_text(draw, text, font, max_w):
    s = " ".join(str(text or "").split())
    if not s:
        return ""
    if draw.textlength(s, font=font) <= max_w:
        return s
    while len(s) > 2 and draw.textlength(s + "…", font=font) > max_w:
        s = s[:-1]
    return s.rstrip() + "…"


def _wrap_lines(draw, text, font, max_w, max_lines=3):
    words = " ".join(str(text or "").split()).split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if not cur or draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    if cur:
        lines.append(_fit_text(draw, cur, font, max_w))
    return lines[:max_lines] or [""]


def _add_drop_shadow(im, radius=24, dy=14, opacity=0.38):
    pad = int(radius * 2 + abs(dy) + 8)
    w, h = im.size
    canvas = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    alpha = im.split()[3]
    sh = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    sh_alpha = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    sh_alpha.paste(alpha, (pad, pad + dy))
    sh_alpha = sh_alpha.filter(ImageFilter.GaussianBlur(radius))
    sh_alpha = sh_alpha.point(lambda p: int(p * opacity))
    sh.putalpha(sh_alpha)
    canvas.alpha_composite(sh)
    canvas.alpha_composite(im, (pad, pad))
    return canvas


def _draw_star(draw, cx, cy, r_outer, fill):
    r_inner = r_outer * 0.44
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def _load_avatar_image(raw_path):
    """Load optional avatar photo path (absolute or @product/... scoped ref) as RGBA PIL Image."""
    p = str(raw_path or "").strip()
    if not p:
        return None
    if p.startswith("@"):
        try:
            p = studio_paths.abs_of(p)
        except Exception:
            pass
    if not p or not os.path.isfile(p):
        return None
    try:
        with Image.open(p) as src:
            return src.convert("RGBA")
    except Exception:
        return None


def _paste_avatar(canvas, x, y, diameter, raw_path, rounded_rect=False):
    """Center-crop photo to square, mask cleanly (circle or rounded square), and alpha-composite onto canvas."""
    src = _load_avatar_image(raw_path)
    if src is None:
        return False
    sw, sh = src.size
    side = min(sw, sh)
    left = (sw - side) // 2
    # Bias vertical crop slightly upward (top 38%) so portrait faces stay centered in the circle!
    top = max(0, min(sh - side, int((sh - side) * 0.35)))
    cropped = src.crop((left, top, left + side, top + side)).resize((diameter, diameter), Image.Resampling.LANCZOS)
    mask_s = diameter * 2
    m = Image.new("L", (mask_s, mask_s), 0)
    md = ImageDraw.Draw(m)
    if rounded_rect:
        md.rounded_rectangle([0, 0, mask_s - 1, mask_s - 1], radius=max(8, mask_s // 5), fill=255)
    else:
        md.ellipse([0, 0, mask_s - 1, mask_s - 1], fill=255)
    m = m.resize((diameter, diameter), Image.Resampling.LANCZOS)
    cropped.putalpha(m)
    canvas.alpha_composite(cropped, (int(x), int(y)))
    return True


def _add_top_sheen(canvas, rect, radius, alpha_val):
    """Properly alpha-composite a soft frosted top highlight without erasing underlying alpha."""
    sheen = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    sd.rounded_rectangle(rect, radius=radius, fill=(255, 255, 255, alpha_val))
    return Image.alpha_composite(canvas, sheen)


def _draw_badge(draw, x, y, sz, badge, accent_rgb):
    r = max(6, sz // 4)
    if badge == "ig":
        draw.rounded_rectangle([x, y, x + sz, y + sz], radius=r, fill=(216, 45, 126, 255))
        draw.rounded_rectangle([x + sz * 0.16, y + sz * 0.16, x + sz * 0.84, y + sz * 0.84],
                               radius=max(4, r // 2), outline=(255, 255, 255, 245), width=max(3, sz // 14))
        c, cr = sz * 0.5, sz * 0.16
        draw.ellipse([x + c - cr, y + c - cr, x + c + cr, y + c + cr],
                     outline=(255, 255, 255, 245), width=max(3, sz // 14))
        dr = max(2, sz // 16)
        draw.ellipse([x + sz * 0.70 - dr, y + sz * 0.30 - dr, x + sz * 0.70 + dr, y + sz * 0.30 + dr],
                     fill=(255, 255, 255, 245))
    elif badge == "check":
        draw.rounded_rectangle([x, y, x + sz, y + sz], radius=r, fill=(24, 188, 122, 255))
        pts = [(x + sz * 0.25, y + sz * 0.52), (x + sz * 0.43, y + sz * 0.70), (x + sz * 0.76, y + sz * 0.32)]
        draw.line(pts, fill=(255, 255, 255, 255), width=max(4, sz // 10), joint="curve")
    elif badge == "star":
        draw.rounded_rectangle([x, y, x + sz, y + sz], radius=r, fill=(245, 178, 22, 255))
        _draw_star(draw, x + sz * 0.5, y + sz * 0.5, sz * 0.32, (255, 255, 255, 255))
    elif badge == "bank_red":
        draw.rounded_rectangle([x, y, x + sz, y + sz], radius=r, fill=(224, 42, 58, 255))
        # Downward arrow + dollar mark
        cx, cy = x + sz * 0.5, y + sz * 0.5
        f = _font(True, sz * 0.58)
        bw = draw.textlength("$", font=f)
        bb = draw.textbbox((0, 0), "$", font=f)
        draw.text((cx - bw / 2, cy - (bb[3] - bb[1]) / 2 - bb[1]), "$", font=f, fill=(255, 255, 255, 255))
    elif badge == "bank_green":
        draw.rounded_rectangle([x, y, x + sz, y + sz], radius=r, fill=(22, 182, 108, 255))
        cx, cy = x + sz * 0.5, y + sz * 0.5
        f = _font(True, sz * 0.58)
        bw = draw.textlength("$", font=f)
        bb = draw.textbbox((0, 0), "$", font=f)
        draw.text((cx - bw / 2, cy - (bb[3] - bb[1]) / 2 - bb[1]), "$", font=f, fill=(255, 255, 255, 255))
    elif badge == "bell":
        draw.rounded_rectangle([x, y, x + sz, y + sz], radius=r, fill=(*accent_rgb, 255))
        cx = x + sz * 0.5
        draw.pieslice([cx - sz * 0.22, y + sz * 0.22, cx + sz * 0.22, y + sz * 0.68], 180, 360, fill=(255, 255, 255, 255))
        draw.rectangle([cx - sz * 0.22, y + sz * 0.44, cx + sz * 0.22, y + sz * 0.65], fill=(255, 255, 255, 255))
        draw.rounded_rectangle([cx - sz * 0.28, y + sz * 0.62, cx + sz * 0.28, y + sz * 0.70], radius=4, fill=(255, 255, 255, 255))
        draw.ellipse([cx - sz * 0.08, y + sz * 0.71, cx + sz * 0.08, y + sz * 0.82], fill=(255, 255, 255, 255))
    else:
        draw.rounded_rectangle([x, y, x + sz, y + sz], radius=r, fill=(*accent_rgb, 255))
        _draw_star(draw, x + sz * 0.5, y + sz * 0.5, sz * 0.30, (255, 255, 255, 255))


# ==================== 1. MONEY & PRICING CARDS ====================

def _draw_money_flow_frame(card, wpx, local_t, is_loss=True):
    """Viral Bank Deduction (`-$450`) or Deposit/Savings (`+$320`) frosted card with live rolling counter."""
    S = 2
    w = int(wpx * S)
    h = int(w * 0.285)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    dark = str(card.get("theme") or "dark").lower() != "light"
    accent = (242, 68, 82) if is_loss else (34, 211, 128)
    pulse = 0.5 + 0.5 * math.sin(local_t * 6.5) if is_loss else 0.35
    bg = (24, 14, 18, 228) if (dark and is_loss) else ((12, 24, 20, 228) if dark else (250, 251, 254, 238))
    rim = (*accent, int(135 + 95 * pulse))
    fg1 = (255, 255, 255, 255) if dark else (20, 22, 30, 255)
    fg2 = (206, 212, 224, 225) if dark else (86, 94, 112, 235)

    rad = int(h * 0.22)
    d.rounded_rectangle([3, 3, w - 4, h - 4], radius=rad, fill=bg, outline=rim, width=max(3, S * 2))
    im = _add_top_sheen(im, [8, 6, w - 9, int(h * 0.42)], max(4, rad - 4), 16 if dark else 55)
    d = ImageDraw.Draw(im)

    pad = int(h * 0.17)
    isz = int(h - pad * 2)
    _draw_badge(d, pad, pad, isz, "bank_red" if is_loss else "bank_green", accent)

    # Animated rolling dollar/number counter
    amount = abs(float(card.get("amount") if card.get("amount") not in (None, "") else (450 if is_loss else 320)))
    count_dur = max(0.22, float(card.get("countDur") or 0.65))
    u = smooth.ease(max(0.0, min(1.0, (local_t - 0.08) / count_dur)), "expo")
    cur_amt = amount * u
    decimals = 2 if (abs(amount - round(amount)) > 1e-4) else 0
    currency = str(card.get("currency") if card.get("currency") is not None else "$")
    sign = "-" if is_loss else "+"
    amt_str = f"{sign}{currency}{cur_amt:,.{decimals}f}"

    f_amt = _font(True, h * 0.245)
    aw = d.textlength(amt_str, font=f_amt)
    amt_pill_pad = int(h * 0.11)
    px0 = w - pad - aw - amt_pill_pad * 2
    py0 = int(h * 0.25)
    py1 = int(h * 0.75)
    pill_bg = (*accent, 42 if dark else 34)
    d.rounded_rectangle([px0, py0, w - pad, py1], radius=(py1 - py0) // 2, fill=pill_bg, outline=(*accent, 150), width=max(2, S))
    bb = d.textbbox((0, 0), amt_str, font=f_amt)
    d.text((px0 + amt_pill_pad, (py0 + py1) // 2 - (bb[3] - bb[1]) // 2 - bb[1]), amt_str, font=f_amt,
           fill=(*accent, 255) if dark else ((208, 28, 44, 255) if is_loss else (14, 148, 84, 255)))

    tx = pad * 2 + isz
    max_tw = max(40, px0 - tx - int(pad * 0.55))
    f_title = _font(True, h * 0.19)
    f_sub = _font(False, h * 0.148)
    title = _fit_text(d, card.get("title") or ("Card Charged" if is_loss else "Money Saved"), f_title, max_tw)
    sub = _fit_text(d, card.get("text") or ("Laser Clinic · 1 Session" if is_loss else "At-Home Care vs Clinic"), f_sub, max_tw)
    d.text((tx, int(h * 0.23)), title, font=f_title, fill=fg1)
    d.text((tx, int(h * 0.54)), sub, font=f_sub, fill=fg2)

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(10, wpx // 40), dy=max(5, wpx // 65), opacity=0.40)


def _draw_price_compare_frame(card, wpx, local_t):
    """Side-by-side Price Comparison: LEFT expensive (animated red slash) vs RIGHT affordable (glowing green)."""
    S = 2
    w = int(wpx * S)
    h = int(w * 0.42)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    gap = int(w * 0.03)
    cw = (w - gap) // 2
    rad = int(h * 0.14)

    # Left card (Old / Expensive - muted dark red)
    d.rounded_rectangle([3, 3, cw - 3, h - 4], radius=rad, fill=(28, 18, 22, 224), outline=(235, 72, 85, 165), width=max(3, S * 2))
    # Right card (Ours / Smart - glowing emerald)
    u_glow = smooth.ease(max(0.0, min(1.0, (local_t - 0.35) / 0.25)), "expo")
    d.rounded_rectangle([cw + gap + 3, 3, w - 4, h - 4], radius=rad, fill=(14, 28, 24, 232),
                        outline=(34, 211, 130, int(110 + 145 * u_glow)), width=max(3, int((2 + u_glow * 1.5) * S)))

    f_tag = _font(True, h * 0.12)
    f_price = _font(True, h * 0.29)
    f_sub = _font(False, h * 0.115)

    # Left text
    lt = _fit_text(d, card.get("leftTitle") or "Clinic Laser", f_tag, cw * 0.86)
    lp = _fit_text(d, card.get("leftPrice") or "$500+", f_price, cw * 0.86)
    ls = _fit_text(d, card.get("leftSub") or "Painful & risky", f_sub, cw * 0.86)
    d.text(((cw - d.textlength(lt, font=f_tag)) / 2, int(h * 0.14)), lt, font=f_tag, fill=(248, 158, 166, 240))
    lpx = (cw - d.textlength(lp, font=f_price)) / 2
    lpy = int(h * 0.34)
    d.text((lpx, lpy), lp, font=f_price, fill=(255, 255, 255, 225))
    d.text(((cw - d.textlength(ls, font=f_sub)) / 2, int(h * 0.74)), ls, font=f_sub, fill=(205, 180, 185, 220))

    # Animated red strikethrough slashing across left price!
    u_slash = smooth.ease(max(0.0, min(1.0, (local_t - 0.22) / 0.24)), "expo")
    if u_slash > 0.02:
        sx0, sy0 = lpx - 10, lpy + h * 0.24
        sx1, sy1 = lpx + d.textlength(lp, font=f_price) + 10, lpy + h * 0.04
        d.line([(sx0, sy0), (sx0 + (sx1 - sx0) * u_slash, sy0 + (sy1 - sy0) * u_slash)],
               fill=(248, 56, 70, 250), width=max(5, int(h * 0.042)))

    # Right text
    rx = cw + gap
    rt = _fit_text(d, card.get("rightTitle") or "At-Home Care", f_tag, cw * 0.86)
    rp = _fit_text(d, card.get("rightPrice") or "$27.90", f_price, cw * 0.86)
    rs = _fit_text(d, card.get("rightSub") or "Gentle · 60-Day", f_sub, cw * 0.86)
    d.text((rx + (cw - d.textlength(rt, font=f_tag)) / 2, int(h * 0.14)), rt, font=f_tag, fill=(116, 244, 182, 250))
    d.text((rx + (cw - d.textlength(rp, font=f_price)) / 2, int(h * 0.34)), rp, font=f_price, fill=(52, 232, 146, 255))
    d.text((rx + (cw - d.textlength(rs, font=f_sub)) / 2, int(h * 0.74)), rs, font=f_sub, fill=(214, 242, 228, 240))

    # VS badge in center
    vr = int(h * 0.14)
    vcx, vcy = w // 2, h // 2
    d.ellipse([vcx - vr, vcy - vr, vcx + vr, vcy + vr], fill=(18, 22, 34, 255), outline=(255, 255, 255, 210), width=max(2, S * 2))
    f_vs = _font(True, vr * 0.92)
    vb = d.textbbox((0, 0), "VS", font=f_vs)
    d.text((vcx - (vb[2] - vb[0]) / 2, vcy - (vb[3] - vb[1]) / 2 - vb[1]), "VS", font=f_vs, fill=(255, 255, 255, 255))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(10, wpx // 40), dy=max(5, wpx // 65), opacity=0.40)


def _draw_receipt_frame(card, wpx, local_t):
    """Viral Paper/Digital Order Receipt with items ticking in + animated PAID/SAVED stamp."""
    S = 2
    raw_items = card.get("items") or ["Doctor Consult | $150", "Laser Session | $350", "Recovery Cream | $45"]
    if isinstance(raw_items, str):
        raw_items = [x.strip() for x in raw_items.splitlines() if x.strip()]
    rows = []
    for line in raw_items[:5]:
        if "|" in str(line):
            k, v = str(line).split("|", 1)
            rows.append((k.strip(), v.strip()))
        else:
            rows.append((str(line).strip(), ""))

    w = int(wpx * S)
    head_h = int(w * 0.18)
    row_h = int(w * 0.095)
    foot_h = int(w * 0.21)
    h = head_h + len(rows) * row_h + foot_h
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # Crisp receipt body with zigzag bottom edge
    zig = max(10, w // 26)
    pts = [(16, 4), (w - 16, 4), (w - 4, 16), (w - 4, h - zig)]
    x = w - 4
    up = True
    while x > 4:
        nx = max(4, x - zig)
        pts.append(((x + nx) // 2, h - 2 if up else h - zig))
        pts.append((nx, h - zig if up else h - 2))
        x = nx
        up = not up
    pts.append((4, 16))
    d.polygon(pts, fill=(252, 251, 247, 246), outline=(220, 218, 210, 255))

    pad = int(w * 0.07)
    f_hdr = _font(True, head_h * 0.36)
    f_row = _font(False, row_h * 0.44)
    f_tot = _font(True, foot_h * 0.32)
    title = _fit_text(d, card.get("title") or "RECEIPT", f_hdr, w - pad * 2)
    d.text(((w - d.textlength(title, font=f_hdr)) / 2, int(head_h * 0.26)), title, font=f_hdr, fill=(24, 26, 32, 255))
    # Dashed line
    y_dash = head_h - 6
    for dx in range(pad, w - pad, 18):
        d.line([(dx, y_dash), (min(w - pad, dx + 10), y_dash)], fill=(175, 178, 188, 255), width=2)

    cur_y = head_h + 6
    for idx, (k, v) in enumerate(rows):
        u_r = smooth.ease(max(0.0, min(1.0, (local_t - (0.10 + idx * 0.12)) / 0.14)), "out")
        al = int(255 * u_r)
        if al > 5:
            vw = d.textlength(v, font=f_row) if v else 0
            kt = _fit_text(d, k, f_row, w - pad * 2 - vw - 20)
            d.text((pad, cur_y + row_h * 0.22), kt, font=f_row, fill=(44, 48, 58, al))
            if v:
                d.text((w - pad - vw, cur_y + row_h * 0.22), v, font=f_row, fill=(24, 28, 36, al))
        cur_y += row_h

    # Dashed divider before total
    for dx in range(pad, w - pad, 18):
        d.line([(dx, cur_y + 4), (min(w - pad, dx + 10), cur_y + 4)], fill=(175, 178, 188, 255), width=2)

    total_lbl = str(card.get("totalLabel") or "TOTAL")
    total_val = str(card.get("total") or "$545.00")
    is_red = str(card.get("stampStyle") or "red").lower() != "green"
    d.text((pad, cur_y + int(foot_h * 0.22)), total_lbl, font=f_tot, fill=(24, 26, 32, 255))
    tvw = d.textlength(total_val, font=f_tot)
    d.text((w - pad - tvw, cur_y + int(foot_h * 0.22)), total_val, font=f_tot,
           fill=(216, 36, 48, 255) if is_red else (18, 152, 86, 255))

    # Animated rubber stamp slamming in ("WASTED" / "PAID ✓")
    stamp_txt = str(card.get("stamp") or ("OVERPAID" if is_red else "PAID ✓")).upper()
    t_st = (local_t - (0.28 + len(rows) * 0.12)) / 0.18
    if t_st > 0:
        u_s = smooth.ease(min(1.0, t_st), "back")
        sc_col = (224, 38, 52, int(235 * min(1.0, t_st * 2))) if is_red else (22, 168, 96, int(235 * min(1.0, t_st * 2)))
        f_st = _font(True, foot_h * 0.26)
        sw_t = d.textlength(stamp_txt, font=f_st) + 34
        sh_t = int(foot_h * 0.44)
        st_im = Image.new("RGBA", (int(sw_t + 16), int(sh_t + 16)), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st_im)
        sd.rounded_rectangle([6, 6, sw_t + 10, sh_t + 10], radius=10, outline=sc_col, width=max(4, S * 2))
        bb = sd.textbbox((0, 0), stamp_txt, font=f_st)
        sd.text(((sw_t + 16 - (bb[2] - bb[0])) / 2, (sh_t + 16 - (bb[3] - bb[1])) / 2 - bb[1]), stamp_txt, font=f_st, fill=sc_col)
        st_rot = st_im.rotate(10, expand=True, resample=Image.Resampling.BICUBIC)
        scale_f = max(0.5, 1.35 - 0.35 * u_s)
        st_fin = st_rot.resize((max(4, int(st_rot.width * scale_f)), max(4, int(st_rot.height * scale_f))), Image.Resampling.LANCZOS)
        im.alpha_composite(st_fin, (int(w * 0.50 - st_fin.width / 2), int(head_h + (len(rows) * row_h) * 0.35)))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(10, wpx // 42), dy=max(6, wpx // 64), opacity=0.36)


# ==================== 2. SOCIAL & NATIVE UI CARDS ====================

def _draw_notif_frame(card, wpx, local_t):
    """Frosted-glass notification pill (iOS / Instagram style)."""
    S = 2
    w = int(wpx * S)
    h = max(130, int(w * 0.23))
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    dark = str(card.get("theme") or "light").lower() == "dark"
    accent = _hex_rgb(card.get("accent"), (85, 198, 255))
    bg = (18, 22, 34, 218) if dark else (245, 247, 252, 232)
    rim = (255, 255, 255, 76) if dark else (255, 255, 255, 225)
    fg1 = (255, 255, 255, 255) if dark else (18, 20, 26, 255)
    fg2 = (210, 218, 232, 235) if dark else (62, 68, 82, 240)
    fg_time = (160, 170, 190, 210) if dark else (115, 122, 138, 220)

    rad = int(h * 0.28)
    d.rounded_rectangle([2, 2, w - 3, h - 3], radius=rad, fill=bg, outline=rim, width=max(2, S * 2))
    im = _add_top_sheen(im, [6, 5, w - 7, int(h * 0.46)], max(4, rad - 4), 18 if dark else 65)
    d = ImageDraw.Draw(im)

    pad = int(h * 0.16)
    isz = int(h - pad * 2)
    _draw_badge(d, pad, pad, isz, str(card.get("badge") or "ig").lower(), accent)

    # Optional right-side avatar/media thumbnail (like Instagram reel-shared notification!)
    av_raw = card.get("avatar") or card.get("avatar_path")
    has_thumb = _paste_avatar(im, w - pad - isz, pad, isz, av_raw, rounded_rect=True)
    right_edge = (w - pad * 2 - isz) if has_thumb else (w - pad)

    tx = pad * 2 + isz
    time_txt = str(card.get("time") or "now")
    f_time = _font(False, h * 0.18)
    tw = d.textlength(time_txt, font=f_time)
    d.text((right_edge - tw, int(h * 0.21)), time_txt, font=f_time, fill=fg_time)

    max_tw = max(40, right_edge - tx - tw - 16)
    f_title = _font(True, h * 0.24)
    f_sub = _font(False, h * 0.20)
    title = _fit_text(d, card.get("title") or "Instagram", f_title, max_tw)
    sub = _fit_text(d, card.get("text") or "Your reel has been shared.", f_sub, right_edge - tx - 10)
    d.text((tx, int(h * 0.19)), title, font=f_title, fill=fg1)
    d.text((tx, int(h * 0.54)), sub, font=f_sub, fill=fg2)

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 42), dy=max(4, wpx // 70), opacity=0.35)


def _draw_comment_frame(card, wpx, local_t):
    """Viral TikTok / IG 'Reply to comment' speech bubble with pointer tail + avatar initial."""
    S = 2
    w = int(wpx * S)
    body_h = int(w * 0.30)
    tail_h = int(w * 0.045)
    h = body_h + tail_h
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    dark = str(card.get("theme") or "light").lower() == "dark"
    bg = (22, 26, 36, 236) if dark else (255, 255, 255, 246)
    fg1 = (250, 252, 255, 255) if dark else (18, 20, 26, 255)
    fg_meta = (165, 174, 194, 230) if dark else (112, 118, 134, 240)
    rad = int(body_h * 0.18)

    d.rounded_rectangle([3, 3, w - 4, body_h], radius=rad, fill=bg, outline=(230, 234, 244, 180) if not dark else (255, 255, 255, 55), width=2)
    # Speech bubble tail on bottom-left
    d.polygon([(int(w * 0.12), body_h - 3), (int(w * 0.21), body_h - 3), (int(w * 0.09), h - 2)], fill=bg)

    pad = int(body_h * 0.15)
    av_d = int(body_h * 0.40)
    av_raw = card.get("avatar") or card.get("avatar_path")
    user = str(card.get("user") or "sarah.m").lstrip("@")
    if _paste_avatar(im, pad, pad, av_d, av_raw, rounded_rect=False):
        d.ellipse([pad, pad, pad + av_d, pad + av_d], outline=(230, 234, 242, 220) if not dark else (255, 255, 255, 90), width=max(2, S))
    else:
        accent = _hex_rgb(card.get("accent"), (254, 44, 85))
        d.ellipse([pad, pad, pad + av_d, pad + av_d], fill=(*accent, 255))
        initial = (user[:1] or "U").upper()
        f_init = _font(True, av_d * 0.50)
        ib = d.textbbox((0, 0), initial, font=f_init)
        d.text((pad + (av_d - (ib[2] - ib[0])) / 2, pad + (av_d - (ib[3] - ib[1])) / 2 - ib[1]), initial, font=f_init, fill=(255, 255, 255, 255))

    f_meta = _font(False, body_h * 0.13)
    f_q = _font(True, body_h * 0.17)
    tx = pad + av_d + int(pad * 0.65)
    hdr = _fit_text(d, f"Reply to {user}'s comment", f_meta, w - tx - pad)
    d.text((tx, pad + int(av_d * 0.08)), hdr, font=f_meta, fill=fg_meta)

    lines = _wrap_lines(d, card.get("text") or "Wait does this actually work on lips?", f_q, w - tx - pad, max_lines=2)
    qy = pad + int(av_d * 0.58)
    for ln in lines:
        d.text((tx, qy), ln, font=f_q, fill=fg1)
        qy += int(body_h * 0.22)

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 42), dy=max(4, wpx // 68), opacity=0.35)


def _draw_imessage_frame(card, wpx, local_t):
    """Two-bubble animated iMessage / DM chat exchange (incoming grey -> outgoing blue pop!)."""
    S = 2
    w = int(wpx * S)
    bub_h = int(w * 0.155)
    gap = int(bub_h * 0.22)
    h = bub_h * 2 + gap + 36
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    f_msg = _font(True, bub_h * 0.285)
    f_sm = _font(False, bub_h * 0.20)
    msg1 = _fit_text(d, card.get("incoming") or card.get("title") or "How did you clear those spots?", f_msg, w * 0.80)
    msg2 = _fit_text(d, card.get("reply") or card.get("text") or "Used this $27 cream for 2 weeks!", f_msg, w * 0.80)

    # Bubble 1: incoming grey on left
    pad_x = int(bub_h * 0.34)
    w1 = min(int(w * 0.90), int(d.textlength(msg1, font=f_msg) + pad_x * 2))
    rad = int(bub_h * 0.44)
    d.rounded_rectangle([8, 6, 8 + w1, 6 + bub_h], radius=rad, fill=(232, 234, 240, 246), outline=(255, 255, 255, 220), width=2)
    b1 = d.textbbox((0, 0), msg1, font=f_msg)
    d.text((8 + pad_x, 6 + (bub_h - (b1[3] - b1[1])) / 2 - b1[1]), msg1, font=f_msg, fill=(20, 22, 28, 255))

    # Bubble 2: outgoing blue on right (pops in at replyDelay = 0.42s!)
    delay = float(card.get("replyDelay") or 0.42)
    u2 = smooth.ease(max(0.0, min(1.0, (local_t - delay) / 0.22)), "back")
    if u2 > 0.04:
        w2 = min(int(w * 0.90), int(d.textlength(msg2, font=f_msg) + pad_x * 2))
        y2 = 6 + bub_h + gap + int((1.0 - min(1.0, u2)) * 28)
        al = int(255 * min(1.0, u2 * 1.4))
        d.rounded_rectangle([w - 8 - w2, y2, w - 8, y2 + bub_h], radius=rad, fill=(10, 132, 255, al))
        b2 = d.textbbox((0, 0), msg2, font=f_msg)
        d.text((w - 8 - w2 + pad_x, y2 + (bub_h - (b2[3] - b2[1])) / 2 - b2[1]), msg2, font=f_msg, fill=(255, 255, 255, al))
        if u2 > 0.7:
            dlv = "Delivered"
            dw = d.textlength(dlv, font=f_sm)
            d.text((w - 18 - dw, y2 + bub_h + 4), dlv, font=f_sm, fill=(235, 240, 250, 215))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 44), dy=max(4, wpx // 70), opacity=0.34)


def _draw_search_bar_frame(card, wpx, local_t):
    """Sleek Google / TikTok frosted search pill with live animated typewriter text + blinking cursor."""
    S = 2
    w = int(wpx * S)
    h = int(w * 0.165)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    dark = str(card.get("theme") or "light").lower() == "dark"
    bg = (20, 24, 36, 232) if dark else (255, 255, 255, 244)
    rim = (255, 255, 255, 90) if dark else (222, 226, 238, 255)
    fg = (250, 252, 255, 255) if dark else (22, 24, 30, 255)
    ico = (170, 182, 204, 255) if dark else (110, 118, 136, 255)

    d.rounded_rectangle([3, 3, w - 4, h - 4], radius=h // 2, fill=bg, outline=rim, width=max(3, S * 2))

    # Magnifying glass vector icon on left
    cx, cy, r = int(h * 0.48), int(h * 0.46), int(h * 0.18)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ico, width=max(4, h // 22))
    d.line([(cx + int(r * 0.72), cy + int(r * 0.72)), (cx + int(r * 1.45), cy + int(r * 1.45))],
           fill=ico, width=max(5, h // 18))

    full_q = str(card.get("text") or "how to fade white spots on lips")
    type_dur = max(0.35, float(card.get("typeDur") or 1.15))
    frac = max(0.0, min(1.0, (local_t - 0.10) / type_dur))
    shown = full_q[:max(1, int(round(len(full_q) * frac)))]
    f_q = _font(True, h * 0.285)
    tx = int(h * 0.90)
    shown = _fit_text(d, shown, f_q, w - tx - int(h * 0.42))
    bb = d.textbbox((0, 0), shown or "A", font=f_q)
    ty = (h - (bb[3] - bb[1])) / 2 - bb[1]
    d.text((tx, ty), shown, font=f_q, fill=fg)

    # Blinking caret cursor
    if int(local_t * 3.5) % 2 == 0 or frac < 1.0:
        cur_x = tx + d.textlength(shown, font=f_q) + 5
        d.rectangle([cur_x, int(h * 0.28), cur_x + max(3, S * 2), int(h * 0.72)], fill=(10, 132, 255, 255))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 44), dy=max(4, wpx // 70), opacity=0.34)


# ==================== 3. HOOKS, ALERTS & PROGRESS CARDS ====================

def _draw_warning_frame(card, wpx, local_t):
    """High-contrast red/amber Warning / STOP pattern-interrupt banner with pulsing hazard rim."""
    S = 2
    w = int(wpx * S)
    h = int(w * 0.26)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    amber = str(card.get("theme") or "red").lower() == "amber"
    accent = (245, 178, 22) if amber else (238, 44, 58)
    pulse = 0.5 + 0.5 * math.sin(local_t * 8.0)
    bg = (32, 24, 10, 232) if amber else (34, 12, 16, 234)
    rim = (*accent, int(155 + 100 * pulse))
    rad = int(h * 0.22)

    d.rounded_rectangle([3, 3, w - 4, h - 4], radius=rad, fill=bg, outline=rim, width=max(4, int((2.5 + pulse) * S)))

    # Hazard triangle icon on left
    pad = int(h * 0.17)
    isz = int(h - pad * 2)
    tri = [(pad + isz * 0.5, pad + isz * 0.06), (pad + isz * 0.96, pad + isz * 0.90), (pad + isz * 0.04, pad + isz * 0.90)]
    d.polygon(tri, fill=(*accent, 255))
    f_ex = _font(True, isz * 0.56)
    eb = d.textbbox((0, 0), "!", font=f_ex)
    d.text((pad + isz * 0.5 - (eb[2] - eb[0]) / 2, pad + isz * 0.56 - (eb[3] - eb[1]) / 2 - eb[1]),
           "!", font=f_ex, fill=(18, 16, 14, 255) if amber else (255, 255, 255, 255))

    tx = pad * 2 + isz
    max_tw = w - tx - pad
    f_t = _font(True, h * 0.22)
    f_s = _font(True, h * 0.175)
    t1 = _fit_text(d, str(card.get("title") or "WARNING").upper(), f_t, max_tw)
    t2 = _fit_text(d, card.get("text") or "STOP popping white spots on lips!", f_s, max_tw)
    d.text((tx, int(h * 0.20)), t1, font=f_t, fill=(*accent, 255))
    d.text((tx, int(h * 0.54)), t2, font=f_s, fill=(255, 255, 255, 250))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(10, wpx // 40), dy=max(5, wpx // 65), opacity=0.42)


def _draw_checklist_frame(card, wpx, local_t):
    """Dark frosted stack of interactive toggle rows flipping ON sequentially with accent highlight."""
    S = 2
    items = card.get("items") or ["Upload at highest quality", "Auto-generated captions", "Share to feed"]
    if isinstance(items, str):
        items = [line.strip() for line in items.splitlines() if line.strip()]
    items = [str(x).strip() for x in items if str(x).strip()][:6] or ["Step 1"]

    accent = _hex_rgb(card.get("accent"), (249, 207, 31))
    dark = str(card.get("theme") or "dark").lower() != "light"
    stagger = max(0.08, float(card.get("stagger") or 0.24))
    start_delay = float(card.get("toggleDelay") or 0.22)

    w = int(wpx * S)
    row_h = int(w * 0.125)
    gap = int(row_h * 0.14)
    total_h = len(items) * row_h + (len(items) - 1) * gap + 16
    im = Image.new("RGBA", (w, total_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    bg_row = (16, 20, 30, 212) if dark else (246, 248, 252, 232)
    fg_txt = (248, 250, 255, 255) if dark else (18, 22, 30, 255)
    f_lbl = _font(True, row_h * 0.36)

    for idx, label in enumerate(items):
        y0 = 8 + idx * (row_h + gap)
        y1 = y0 + row_h
        t_flip = (local_t - (start_delay + idx * stagger)) / 0.18
        u = smooth.ease(max(0.0, min(1.0, t_flip)), "expo")

        rim = (
            int(255 * (1 - u) + accent[0] * u),
            int(255 * (1 - u) + accent[1] * u),
            int(255 * (1 - u) + accent[2] * u),
            int(58 + 185 * u),
        )
        rad = int(row_h * 0.24)
        d.rounded_rectangle([4, y0, w - 4, y1], radius=rad, fill=bg_row, outline=rim, width=max(2, int((2 + u * 2) * S // 2)))

        dot_r = int(row_h * 0.14)
        dot_cx = int(row_h * 0.48)
        dot_cy = (y0 + y1) // 2
        dot_col = (*accent, int(90 + 165 * u)) if u > 0.1 else (150, 160, 180, 140)
        d.ellipse([dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r], fill=dot_col)

        sw_w = int(row_h * 1.12)
        sw_h = int(row_h * 0.56)
        sw_x1 = w - int(row_h * 0.32)
        sw_x0 = sw_x1 - sw_w
        sw_y0 = dot_cy - sw_h // 2
        sw_y1 = sw_y0 + sw_h
        off_bg = (90, 96, 112, 200) if dark else (195, 202, 214, 235)
        track_col = (
            int(off_bg[0] * (1 - u) + accent[0] * u),
            int(off_bg[1] * (1 - u) + accent[1] * u),
            int(off_bg[2] * (1 - u) + accent[2] * u),
            245,
        )
        d.rounded_rectangle([sw_x0, sw_y0, sw_x1, sw_y1], radius=sw_h // 2, fill=track_col)
        knob_pad = max(3, int(sw_h * 0.10))
        knob_d = sw_h - 2 * knob_pad
        kx0 = int(round((sw_x0 + knob_pad) * (1 - u) + (sw_x1 - knob_pad - knob_d) * u))
        d.ellipse([kx0, sw_y0 + knob_pad, kx0 + knob_d, sw_y0 + knob_pad + knob_d], fill=(255, 255, 255, 255))

        tx = int(row_h * 0.88)
        max_tw = max(40, sw_x0 - tx - int(row_h * 0.25))
        txt = _fit_text(d, label, f_lbl, max_tw)
        bbox = d.textbbox((0, 0), txt, font=f_lbl)
        th = bbox[3] - bbox[1]
        d.text((tx, dot_cy - th // 2 - bbox[1]), txt, font=f_lbl, fill=fg_txt)

    out = im.resize((wpx, max(2, total_h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 45), dy=max(4, wpx // 72), opacity=0.38)


def _draw_pros_cons_frame(card, wpx, local_t):
    """Viral Myth vs Fact / Don't vs Do contrast stack: red X row first -> emerald check row lights up!"""
    S = 2
    w = int(wpx * S)
    row_h = int(w * 0.15)
    gap = int(row_h * 0.18)
    h = row_h * 2 + gap + 12
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    f_lbl = _font(True, row_h * 0.34)
    rad = int(row_h * 0.24)
    pad = int(row_h * 0.20)
    isz = int(row_h - pad * 2)

    # Row 1: DON'T (Red X)
    d.rounded_rectangle([4, 4, w - 4, 4 + row_h], radius=rad, fill=(32, 16, 20, 224), outline=(240, 62, 76, 205), width=max(3, S * 2))
    d.ellipse([pad + 4, 4 + pad, pad + 4 + isz, 4 + pad + isz], fill=(232, 48, 64, 255))
    d.line([(pad + 4 + isz * 0.28, 4 + pad + isz * 0.28), (pad + 4 + isz * 0.72, 4 + pad + isz * 0.72)], fill=(255, 255, 255, 255), width=max(4, isz // 9))
    d.line([(pad + 4 + isz * 0.72, 4 + pad + isz * 0.28), (pad + 4 + isz * 0.28, 4 + pad + isz * 0.72)], fill=(255, 255, 255, 255), width=max(4, isz // 9))
    tx = pad * 2 + isz + 6
    bad_txt = _fit_text(d, card.get("dont") or card.get("title") or "Squeezing or harsh scrubs", f_lbl, w - tx - pad)
    bb1 = d.textbbox((0, 0), bad_txt, font=f_lbl)
    d.text((tx, 4 + (row_h - (bb1[3] - bb1[1])) / 2 - bb1[1]), bad_txt, font=f_lbl, fill=(255, 220, 224, 245))

    # Row 2: DO (Green check lighting up at 0.35s!)
    u2 = smooth.ease(max(0.0, min(1.0, (local_t - 0.32) / 0.22)), "back")
    if u2 > 0.04:
        y2 = 4 + row_h + gap + int((1.0 - min(1.0, u2)) * 24)
        al = int(255 * min(1.0, u2 * 1.5))
        d.rounded_rectangle([4, y2, w - 4, y2 + row_h], radius=rad, fill=(14, 30, 24, int(230 * min(1.0, u2))), outline=(34, 212, 130, al), width=max(3, S * 2))
        d.ellipse([pad + 4, y2 + pad, pad + 4 + isz, y2 + pad + isz], fill=(24, 188, 118, al))
        pts = [(pad + 4 + isz * 0.24, y2 + pad + isz * 0.52), (pad + 4 + isz * 0.43, y2 + pad + isz * 0.70), (pad + 4 + isz * 0.76, y2 + pad + isz * 0.32)]
        d.line(pts, fill=(255, 255, 255, al), width=max(4, isz // 9), joint="curve")
        good_txt = _fit_text(d, card.get("do") or card.get("text") or "Gentle targeted daily care", f_lbl, w - tx - pad)
        bb2 = d.textbbox((0, 0), good_txt, font=f_lbl)
        d.text((tx, y2 + (row_h - (bb2[3] - bb2[1])) / 2 - bb2[1]), good_txt, font=f_lbl, fill=(246, 255, 250, al))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 42), dy=max(4, wpx // 68), opacity=0.38)


def _draw_progress_frame(card, wpx, local_t):
    """Animated milestone / Day 1 -> Day 14 progress pill bar."""
    S = 2
    w = int(wpx * S)
    h = int(w * 0.22)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    accent = _hex_rgb(card.get("accent"), (85, 203, 237))
    rad = int(h * 0.24)
    d.rounded_rectangle([3, 3, w - 4, h - 4], radius=rad, fill=(14, 18, 30, 224), outline=(*accent, 155), width=max(3, S * 2))

    pad = int(w * 0.06)
    f_t = _font(True, h * 0.24)
    f_m = _font(False, h * 0.17)
    fill_dur = max(0.35, float(card.get("fillDur") or 1.4))
    u = smooth.ease(max(0.0, min(1.0, (local_t - 0.10) / fill_dur)), "inout")

    left_lbl = _fit_text(d, card.get("title") or "Visible Results Timeline", f_t, w * 0.65)
    pct_txt = f"{int(round(u * 100))}%"
    d.text((pad, int(h * 0.16)), left_lbl, font=f_t, fill=(255, 255, 255, 250))
    pw = d.textlength(pct_txt, font=f_t)
    d.text((w - pad - pw, int(h * 0.16)), pct_txt, font=f_t, fill=(*accent, 255))

    # Track + animated glowing fill + thumb dot
    bx0, bx1 = pad, w - pad
    by0, by1 = int(h * 0.56), int(h * 0.68)
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=(by1 - by0) // 2, fill=(255, 255, 255, 42))
    fx = bx0 + int((bx1 - bx0) * max(0.03, u))
    d.rounded_rectangle([bx0, by0, max(bx0 + (by1 - by0), fx), by1], radius=(by1 - by0) // 2, fill=(*accent, 255))
    kr = int((by1 - by0) * 0.85)
    d.ellipse([fx - kr, (by0 + by1) // 2 - kr, fx + kr, (by0 + by1) // 2 + kr], fill=(255, 255, 255, 255))

    # 3 milestone labels
    steps = card.get("steps") or ["Day 1", "Day 7", "Day 14"]
    if isinstance(steps, str):
        steps = [x.strip() for x in steps.split(",") if x.strip()]
    steps = (list(steps) + ["", "", ""])[:3]
    d.text((bx0, int(h * 0.73)), steps[0], font=f_m, fill=(190, 200, 220, 220))
    mw = d.textlength(steps[1], font=f_m)
    d.text(((bx0 + bx1 - mw) / 2, int(h * 0.73)), steps[1], font=f_m, fill=(190, 200, 220, 220))
    rw = d.textlength(steps[2], font=f_m)
    d.text((bx1 - rw, int(h * 0.73)), steps[2], font=f_m, fill=(*accent, 250))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 42), dy=max(4, wpx // 68), opacity=0.38)


# ==================== 4. SOCIAL PROOF CARDS ====================

def _draw_stat_frame(card, wpx, local_t):
    """Animated numeric counter + progress bar card."""
    S = 2
    w = int(wpx * S)
    h = int(w * 0.42)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    dark = str(card.get("theme") or "dark").lower() != "light"
    accent = _hex_rgb(card.get("accent"), (85, 203, 237))
    bg = (14, 18, 30, 224) if dark else (248, 250, 255, 236)
    rim = (*accent, 175)
    fg_sub = (212, 222, 238, 240) if dark else (54, 62, 78, 245)

    rad = int(h * 0.16)
    d.rounded_rectangle([3, 3, w - 4, h - 4], radius=rad, fill=bg, outline=rim, width=max(3, S * 2))

    from_v = float(card.get("fromVal") or 0)
    to_v = float(card.get("toVal") if card.get("toVal") not in (None, "") else 94)
    count_dur = max(0.20, float(card.get("countDur") or 0.78))
    u = smooth.ease(max(0.0, min(1.0, (local_t - 0.10) / count_dur)), "expo")
    cur_v = from_v + (to_v - from_v) * u
    decimals = 1 if (abs(to_v - round(to_v)) > 1e-4) else 0
    num_str = f"{cur_v:,.{decimals}f}"
    big_txt = f"{card.get('prefix') or ''}{num_str}{card.get('suffix') or '%'}"

    f_big = _font(True, h * 0.40)
    f_lbl = _font(False, h * 0.15)
    bw = d.textlength(big_txt, font=f_big)
    d.text(((w - bw) / 2, int(h * 0.12)), big_txt, font=f_big, fill=(*accent, 255) if dark else (18, 24, 38, 255))

    lbl = _fit_text(d, card.get("label") or card.get("text") or "Users saw visible results", f_lbl, w * 0.84)
    lw = d.textlength(lbl, font=f_lbl)
    d.text(((w - lw) / 2, int(h * 0.58)), lbl, font=f_lbl, fill=fg_sub)

    bx0, bx1 = int(w * 0.10), int(w * 0.90)
    by0, by1 = int(h * 0.80), int(h * 0.855)
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=(by1 - by0) // 2, fill=(255, 255, 255, 36 if dark else 60))
    fill_w = max(by1 - by0, int((bx1 - bx0) * max(0.04, u)))
    d.rounded_rectangle([bx0, by0, bx0 + fill_w, by1], radius=(by1 - by0) // 2, fill=(*accent, 255))

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(10, wpx // 40), dy=max(5, wpx // 65), opacity=0.40)


def _draw_review_frame(card, wpx, local_t):
    """Frosted 5-star customer review card with stars lighting up sequentially."""
    S = 2
    w = int(wpx * S)
    h = int(w * 0.36)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    dark = str(card.get("theme") or "light").lower() == "dark"
    bg = (18, 22, 34, 222) if dark else (252, 253, 255, 238)
    rim = (255, 255, 255, 68) if dark else (230, 234, 242, 255)
    fg1 = (250, 252, 255, 255) if dark else (20, 24, 34, 255)
    fg2 = (176, 188, 206, 225) if dark else (102, 110, 128, 235)

    rad = int(h * 0.16)
    d.rounded_rectangle([3, 3, w - 4, h - 4], radius=rad, fill=bg, outline=rim, width=max(2, S * 2))

    pad = int(w * 0.06)
    stars = max(1, min(5, int(card.get("stars") or 5)))
    star_r = h * 0.095
    sy = int(h * 0.22)
    for i in range(5):
        sx = pad + star_r + i * (star_r * 2.35)
        lit = i < stars
        t_st = (local_t - (0.12 + i * 0.07)) / 0.14
        u = smooth.ease(max(0.0, min(1.0, t_st)), "back") if lit else 0.0
        col = (250, 188, 20, 255) if (lit and u > 0.05) else (180, 188, 202, 110)
        _draw_star(d, sx, sy, star_r * (0.7 + 0.3 * max(0.0, u)), col)

    author = _fit_text(d, card.get("author") or "Verified Buyer", _font(False, h * 0.125), w * 0.38)
    f_auth = _font(False, h * 0.125)
    aw = d.textlength(author, font=f_auth)
    d.text((w - pad - aw, int(h * 0.15)), author, font=f_auth, fill=fg2)

    f_q = _font(True, h * 0.155)
    quote = str(card.get("quote") or card.get("text") or "Finally felt confident again in 2 weeks!").strip()
    if not quote.startswith(("“", '"')):
        quote = f"“{quote}”"
    lines = _wrap_lines(d, quote, f_q, w - pad * 2, max_lines=2)
    qy = int(h * 0.42)
    for ln in lines:
        d.text((pad, qy), ln, font=f_q, fill=fg1)
        qy += int(h * 0.22)

    out = im.resize((wpx, max(2, h // S)), Image.Resampling.LANCZOS)
    return _add_drop_shadow(out, radius=max(8, wpx // 42), dy=max(4, wpx // 68), opacity=0.34)


def draw_card_pil(card, W, local_t=1.2):
    """Render one frame of any of the 14 Motion Graphic Cards as a PIL RGBA Image."""
    kind = str(card.get("kind") or "notif").lower()
    w_pct = max(25.0, min(96.0, float(card.get("w") or (84 if kind in ("checklist", "price_compare", "progress") else 80))))
    wpx = max(120, int(round(W * w_pct / 100.0)) // 2 * 2)
    if kind == "money_loss":
        return _draw_money_flow_frame(card, wpx, local_t, is_loss=True)
    if kind == "money_gain":
        return _draw_money_flow_frame(card, wpx, local_t, is_loss=False)
    if kind == "price_compare":
        return _draw_price_compare_frame(card, wpx, local_t)
    if kind == "receipt":
        return _draw_receipt_frame(card, wpx, local_t)
    if kind == "comment":
        return _draw_comment_frame(card, wpx, local_t)
    if kind == "imessage":
        return _draw_imessage_frame(card, wpx, local_t)
    if kind == "search_bar":
        return _draw_search_bar_frame(card, wpx, local_t)
    if kind == "warning":
        return _draw_warning_frame(card, wpx, local_t)
    if kind == "checklist":
        return _draw_checklist_frame(card, wpx, local_t)
    if kind == "pros_cons":
        return _draw_pros_cons_frame(card, wpx, local_t)
    if kind == "progress":
        return _draw_progress_frame(card, wpx, local_t)
    if kind == "stat":
        return _draw_stat_frame(card, wpx, local_t)
    if kind == "review":
        return _draw_review_frame(card, wpx, local_t)
    return _draw_notif_frame(card, wpx, local_t)


def suggested_sfx_name(card):
    """Best Studio Pro SFX stem for each of the 14 Motion Graphic Cards."""
    kind = str((card or {}).get("kind") or "notif").lower()
    return {
        "money_loss": "pro_money_loss",
        "money_gain": "pro_cash_ching",
        "price_compare": "pro_pop_glass_clean",
        "receipt": "pro_cash_ching",
        "notif": "pro_notif_chime",
        "comment": "pro_pop_bubble_soft",
        "imessage": "pro_imessage_pop",
        "search_bar": "pro_key_type_soft",
        "warning": "pro_alert_ping",
        "checklist": "pro_toggle_on",
        "pros_cons": "pro_confirm_spark",
        "progress": "pro_whoosh_swish_soft",
        "stat": "pro_pop_bubble_soft",
        "review": "pro_ding_clean",
    }.get(kind, "pro_pop_bubble_soft")


def make_card(kind="notif", **opts):
    """Build a normalized slot['graphics'] entry for any of the 14 viral card kinds."""
    kind = str(kind or "notif").lower()
    if kind not in CARD_KINDS:
        kind = "notif"
    defaults = {
        "money_loss": {"title": "Card Charged", "text": "Laser Clinic · 1 Session", "amount": 450, "currency": "$", "theme": "dark", "w": 84, "y": 68, "anim": "slide"},
        "money_gain": {"title": "Money Saved", "text": "At-Home Care vs Clinic", "amount": 420, "currency": "$", "theme": "dark", "w": 84, "y": 68, "anim": "pop"},
        "price_compare": {"leftTitle": "Clinic Laser", "leftPrice": "$500+", "leftSub": "Painful & risky", "rightTitle": "At-Home Care", "rightPrice": "$27.90", "rightSub": "Gentle · 60-Day", "w": 86, "y": 66, "anim": "pop"},
        "receipt": {"title": "CLINIC RECEIPT", "items": ["Consult Fee | $150", "Laser Treatment | $350", "Aftercare Gel | $45"], "totalLabel": "TOTAL", "total": "$545.00", "stamp": "OVERPAID", "stampStyle": "red", "w": 74, "y": 64, "anim": "slide"},
        "notif": {"title": "Instagram", "text": "Your reel has been shared.", "time": "now", "badge": "ig", "theme": "light", "w": 80, "y": 68, "anim": "slide"},
        "comment": {"user": "sarah.m", "text": "Wait does this actually work on lips?", "theme": "light", "accent": "#fe2c55", "w": 82, "y": 24, "anim": "pop"},
        "imessage": {"incoming": "How did you clear those spots?", "reply": "Used this $27 cream for 2 weeks!", "replyDelay": 0.42, "w": 84, "y": 66, "anim": "slide"},
        "search_bar": {"text": "how to fade white spots on lips", "theme": "light", "typeDur": 1.15, "w": 86, "y": 22, "anim": "drop"},
        "warning": {"title": "WARNING", "text": "STOP popping white spots on lips!", "theme": "red", "w": 84, "y": 24, "anim": "bounce"},
        "checklist": {"items": ["Upload at highest quality", "Auto-generated captions", "Clean audio mix"], "accent": "#f9cf1f", "theme": "dark", "w": 82, "y": 66, "stagger": 0.24, "anim": "slide"},
        "pros_cons": {"dont": "Squeezing or harsh scrubs", "do": "Gentle targeted daily care", "w": 84, "y": 68, "anim": "slide"},
        "progress": {"title": "Visible Results Timeline", "steps": ["Day 1", "Day 7", "Day 14"], "accent": "#55cbed", "fillDur": 1.4, "w": 84, "y": 76, "anim": "slide"},
        "stat": {"fromVal": 0, "toVal": 94, "suffix": "%", "label": "noticed smoother results", "accent": "#55cbed", "theme": "dark", "w": 68, "y": 66, "anim": "pop"},
        "review": {"stars": 5, "quote": "So smooth and natural — zero irritation!", "author": "Verified Buyer", "theme": "light", "w": 80, "y": 68, "anim": "pop"},
    }[kind]
    card = {
        "uid": str(opts.get("uid") or uuid.uuid4()),
        "kind": kind,
        "x": float(opts.get("x", 50)),
        "y": float(opts.get("y", defaults["y"])),
        "w": float(opts.get("w", defaults["w"])),
        "t0": max(0.0, float(opts.get("t0", 0.35))),
        "t1": None if opts.get("t1") in (None, "") else float(opts["t1"]),
        "anim": str(opts.get("anim") or defaults.get("anim") or "slide"),
        "exit": str(opts.get("exit") or "slideDown"),
        "sfx": opts.get("sfx", "auto"),
        **{k: opts.get(k, v) for k, v in defaults.items() if k not in ("w", "y", "anim")},
    }
    if opts.get("accent"):
        card["accent"] = str(opts["accent"])[:9]
    if opts.get("prefix"):
        card["prefix"] = str(opts["prefix"])[:8]
    if opts.get("avatar") or opts.get("avatar_path"):
        card["avatar"] = str(opts.get("avatar") or opts.get("avatar_path")).strip()
    return card


def render_card_sequence(card, outdir, W, H, fps, t0, t1):
    """Render full animated RGBA sequence for any Motion Graphic Card with sub-pixel entrance, internal animation & exit."""
    dur = max(0.12, float(t1) - float(t0))
    n = max(2, int(math.ceil(dur * fps - 1e-6)))
    anim = str(card.get("anim") or "slide")
    exit_kind = str(card.get("exit") or "slideDown")
    in_span = min(dur * 0.45, max(0.14, float(card.get("animDur") or 0.32)))
    out_span = min(dur * 0.35, max(0.12, float(card.get("exitDur") or 0.24))) if exit_kind != "none" else 0.0
    kind = str(card.get("kind") or "notif").lower()
    has_internal = kind not in ("notif", "comment")

    sample = draw_card_pil(card, W, local_t=dur)
    sw, sh = sample.size
    pad_x = int(math.ceil(W * 0.16)) + 32
    pad_y = int(math.ceil(H * 0.08)) + 32
    cw = min(W, sw + pad_x * 2)
    ch = min(H, sh + pad_y * 2)
    cw = max(2, cw + (cw % 2))
    ch = max(2, ch + (ch % 2))
    cx0, cy0 = cw * 0.5, ch * 0.5

    poses = []
    for i in range(n):
        lt = i / max(1, fps)
        dx = dy = blur = 0.0
        sc = al = 1.0
        if anim != "none" and lt < in_span:
            dx, dy, sc, al, blur = motion_fx._anim_pose(anim, lt / max(1e-6, in_span), W, H)
        elif exit_kind != "none" and out_span > 0 and lt > dur - out_span:
            u_out = (lt - (dur - out_span)) / max(1e-6, out_span)
            dx, dy, sc, al, blur = motion_fx._exit_pose(exit_kind, u_out, W, H)
        poses.append((lt, dx, dy, sc, al, blur))

    os.makedirs(outdir, exist_ok=True)
    cached_bgra = None
    for i, (lt, dx, dy, sc, al, blur) in enumerate(poses):
        if has_internal or cached_bgra is None:
            pil_im = draw_card_pil(card, W, local_t=lt)
            rgba = np.array(pil_im)
            cached_bgra = cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA)
        vx = vy = 0.0
        if i < n - 1:
            vx, vy = poses[i + 1][1] - dx, poses[i + 1][2] - dy
        elif i > 0:
            vx, vy = dx - poses[i - 1][1], dy - poses[i - 1][2]
        frame = motion_fx.warp_rgba_subpixel(cached_bgra, cw, ch, cx0 + dx, cy0 + dy,
                                             scale=sc, alpha=al, blur_sigma=blur, vx=vx, vy=vy)
        cv2.imwrite(os.path.join(outdir, f"g_{i:05d}.png"), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])

    cx_px = W * float(card.get("x", 50)) / 100.0
    cy_px = H * float(card.get("y", 68)) / 100.0
    return os.path.join(outdir, "g_%05d.png"), cx_px, cy_px, cw, ch, n
