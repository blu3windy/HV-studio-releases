# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
# Unauthorized copying, modification, rebranding, redistribution, or license bypass is strictly prohibited.
"""HV Studio - local server (127.0.0.1:8780).  Run: python server.py"""
import asyncio
import copy
import faulthandler
import hashlib
import html
import json
import math
import mimetypes
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import agent_api
import ai_prompts
import web_access
import ai_scene
import cut_effects
import layer_anim
import shapes
import smooth
import face_guard
import text_check
import text_styles
import categories
import studio_paths
from studio_paths import ENCODER, REFERENCE, ROOT, SOUND, open_path
import voice_library
import voice_rhythm
import muse_browser
import lipsync_runtime
import license_guard
try:
    import ads_monitor
except ImportError:
    ads_monitor = None
try:
    import src_ranking
except ImportError:
    src_ranking = None
HAS_ADS_SUITE = bool(ads_monitor and src_ranking and os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ads.html")))
import source_import
import sound_library
import original_audio
import project_manager
import project_storage
import spy_catalog
import spy_clone
import easy
import text_erase
import talker_preview
import app_manager
import autostart
import muse_setup
import flow_workspace
import ext_link

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
THUMBS = os.path.join(DATA, "thumbs")
CTHUMBS = os.path.join(DATA, "ctumbs")
FILM = os.path.join(DATA, "film")
PROJ = os.path.join(DATA, "projects")
TTS = os.path.join(DATA, "tts")
OUT = os.path.join(HERE, "out")
FINAL_OUT = os.fspath(studio_paths.FINAL_OUTPUT)
BUILD = os.path.join(HERE, "build")
for d in (FILM, PROJ, TTS, OUT, FINAL_OUT, BUILD):
    os.makedirs(d, exist_ok=True)
SPY = os.fspath(REFERENCE)
SND = os.fspath(SOUND)
PORT = int(os.environ.get("CLONE_STUDIO_PORT", "8780"))   # change only if 8780 is taken on this PC


def _code_stamp():
    """Newest source-file time: the launcher compares it with the running agent's to replace a stale (older code) agent."""
    newest = 0
    for f in os.listdir(HERE):
        if f.endswith((".py", ".js", ".html", ".css")):
            try:
                newest = max(newest, os.path.getmtime(os.path.join(HERE, f)))
            except OSError:
                pass
    return int(newest)


CODE_STAMP = _code_stamp()

_lib = {"items": [], "mtime": 0}
JOBS = {}
RENDER_START_LOCK = threading.Lock()
ACTIVE_RENDER = None


FXP_FILE = os.path.join(DATA, "fx_presets.json")


def fx_presets():
    try:
        return json.load(open(FXP_FILE, encoding="utf-8"))
    except Exception:
        return []


def load_lib():
    """Library items with paths rebuilt for THIS machine (library.json keeps a workspace-relative `rel`)."""
    p = os.path.join(DATA, "library.json")
    if os.path.exists(p) and os.path.getmtime(p) != _lib["mtime"]:
        try:
            items = json.load(open(p, encoding="utf-8"))
            for i in items:
                rel = (i.get("rel") or "").replace("\\", "/")
                if rel and not re.match(r"^([A-Za-z]:)?/", rel):
                    try:
                        i["path"] = studio_paths.remap(studio_paths.abs_of(rel))
                    except (KeyError, ValueError):
                        i["path"] = None
                        continue
                else:
                    i["path"] = studio_paths.remap(i.get("path", ""))
                i["rel"] = rel or i["rel"]
                i["product"] = studio_paths.item_product(i["path"])
            items = [item for item in items if item.get("path") and (not item.get("rel", "").startswith("@product/") or item["rel"].split("/")[1] in studio_paths.PRODUCTS)]
            _lib["items"] = items
            _lib["mtime"] = os.path.getmtime(p)
            _lib["by_id"] = {i["id"]: i for i in items}
        except Exception:
            pass
    return _lib["items"]


_proj_product_cache = {}


def project_product(name):
    fp = os.path.join(PROJ, name + ".json")
    try:
        stamp = os.path.getmtime(fp)
        hit = _proj_product_cache.get(name)
        if hit and hit[0] == stamp:
            return hit[1]
        with open(fp, encoding="utf-8") as stream:
            pid = json.load(stream).get("product") or studio_paths.DEFAULT_PRODUCT
        _proj_product_cache[name] = (stamp, pid)
        return pid
    except Exception:
        return studio_paths.DEFAULT_PRODUCT


def product_arg(q):
    """Product selected by the UI (?product=...), default product when absent/unknown."""
    pid = (q.get("product", [""])[0] if isinstance(q, dict) else "") or studio_paths.DEFAULT_PRODUCT
    return pid if pid in studio_paths.PRODUCTS else studio_paths.DEFAULT_PRODUCT


def in_product(item, pid):
    return item.get("product") in (pid, "shared")


def comps():
    p = os.path.join(DATA, "competitors.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


# ---------------------------------------------------------------- overlay rendering (PIL)
_MAC = "/System/Library/Fonts/Supplemental/"
_FALLBACK = ["/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
_WIN = os.path.join(os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows", "Fonts") + os.sep
FONTS = {"bold": [_WIN + "arialbd.ttf", _WIN + "segoeuib.ttf", _MAC + "Arial Bold.ttf", *_FALLBACK],
         "impact": [_WIN + "impact.ttf", _MAC + "Impact.ttf", _WIN + "arialbd.ttf", _MAC + "Arial Bold.ttf", *_FALLBACK]}
FONTS["narrow"] = [_WIN + "ARIALNB.TTF", _MAC + "Arial Narrow Bold.ttf", *FONTS["bold"]]
FONTS["segoe"] = [_WIN + "segoeuib.ttf", *FONTS["bold"]]
FONTS["calibri"] = [_WIN + "calibrib.ttf", *FONTS["bold"]]
FONTS["serif"] = [_WIN + "georgiab.ttf", _MAC + "Georgia Bold.ttf", *FONTS["bold"]]   # chữ có chân: tiêu đề nhìn như người viết
FONTS["times"] = [_WIN + "timesbd.ttf", _MAC + "Times New Roman Bold.ttf", *FONTS["serif"]]


def font_for(kind, text):
    """Georgia không có chữ tiếng Việt (ô vuông): chữ có dấu Việt thì dùng Times New Roman, cùng kiểu có chân."""
    if kind == "serif" and any(0x1E00 <= ord(c) <= 0x1EFF or ord(c) in (0x110, 0x111, 0x1A0, 0x1A1, 0x1AF, 0x1B0) for c in str(text)):
        return "times"
    return kind


def font(kind, size):
    for p in FONTS[kind]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def wrap(draw, text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


STYLES = {
    "chip-white": dict(bg=(255, 255, 255, 245), fg=(20, 20, 20), font="bold", size=0.036, radius=0.4, outline=None),
    "chip-yellow": dict(bg=(255, 214, 10, 245), fg=(20, 20, 20), font="bold", size=0.036, radius=0.4, outline=None),
    "chip-blue": dict(bg=(0, 120, 230, 245), fg=(255, 255, 255), font="bold", size=0.036, radius=0.4, outline=None),
    "chip-red": dict(bg=(215, 30, 40, 245), fg=(255, 255, 255), font="bold", size=0.036, radius=0.4, outline=None),
    "title-white": dict(bg=None, fg=(255, 255, 255), font="impact", size=0.055, radius=0, outline=(0, 0, 0)),
    "title-yellow": dict(bg=None, fg=(255, 220, 0), font="impact", size=0.055, radius=0, outline=(0, 0, 0)),
    "cta-burst": dict(bg=(255, 214, 10, 255), fg=(190, 20, 20), font="impact", size=0.05, radius=0.3, outline=(190, 20, 20)),
}


def _rgb(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def text_scale_filter(scale):
    return f",scale=w='max(2,trunc(iw*({scale})/2)*2)':h='max(2,trunc(ih*({scale})/2)*2)':eval=frame"


def alpha_wipe_filter(start, duration):
    front = f"(W+4)*clip((T-{start:.6f})/{duration:.6f},0,1)"
    return f",format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*clip(({front}-X)/4,0,1)',format=rgba"


def heartbeat_scale(text, start):
    if text.get("emphasis") != "heartbeat":
        return ""
    cycle = min(2.4, max(.60, float(text.get("beatPeriod") or .95)))
    amount = min(.25, max(.05, float(text.get("beatStrength") or .14)))
    phase = f"(mod(max(0,t-{start:.6f}),{cycle:.6f})/{cycle:.6f})"
    first = f"pow(sin(PI*clip(({phase}-.04)/.22,0,1)),2)"
    second = f"pow(sin(PI*clip(({phase}-.28)/.22,0,1)),2)"
    return f"(1+{amount:.6f}*({first}+.58*{second}))"


def _figma_auto_bracket(text):
    if "[" in text and "]" in text:
        return text
    m = re.search(r"(\d+[\d.,%]*\s*(?:tuần|ngày|giờ|tháng|năm|lần|phút|M|K|%|weeks?|days?|hours?|months?)?)", text, flags=re.I)
    if m:
        s, e = m.span(1)
        return text[:s] + "[" + m.group(1).strip() + "]" + text[e:]
    parts = text.strip().rsplit(None, 2)
    if len(parts) >= 3:
        return f"{parts[0]} [{parts[1]} {parts[2]}]"
    if len(parts) == 2:
        return f"{parts[0]} [{parts[1]}]"
    return f"[{text.strip()}]" if text.strip() else text


def _figma_tokens_lines(d, text, f, limit_w):
    raw = _figma_auto_bracket(text)
    lines = []
    gid = 0
    for para in raw.split("\n"):
        tokens = []
        for seg in re.split(r"(\[[^\]]+\])", para):
            if not seg:
                continue
            if seg.startswith("[") and seg.endswith("]"):
                inner = seg[1:-1].strip()
                if inner:
                    gid += 1
                    for w in inner.split():
                        tokens.append((w, gid))
            else:
                for w in seg.split():
                    tokens.append((w, 0))
        if not tokens:
            lines.append([])
            continue
        cur, cur_text = [], ""
        for w, g in tokens:
            cand = f"{cur_text} {w}".strip() if cur_text else w
            if cur and d.textlength(cand, font=f) > limit_w:
                lines.append(cur)
                cur, cur_text = [(w, g)], w
            else:
                cur.append((w, g))
                cur_text = cand
        if cur:
            lines.append(cur)
    return lines or [[]]


def make_overlay(text, style, pos, W, H, path, size=1.0, y=None, fg=None, bg=None, x=None, background="auto", design=None, plate_path=None):
    """Draw text block, crop to its bbox, save PNG. Returns (cx, cy) block centre in the WxH frame."""
    st = STYLES.get(style) or STYLES["chip-white"]
    design = design or {}
    plate = design.get("plate")
    bgc = _rgb(bg, 245) if bg else st["bg"]
    outline = st["outline"]
    if background == "transparent" or plate == "figma":
        bgc = None
        outline = outline or (0, 0, 0)
    elif background == "solid" or design.get("bgOpacity") is not None:
        raw_op = design.get("bgOpacity")
        alpha = int(round(max(0.0, min(1.0, float(1.0 if raw_op is None else raw_op))) * 255))
        if alpha <= 0:
            bgc = None
            outline = outline or (0, 0, 0)
        else:
            bgc = (*bgc[:3], alpha) if bgc else (20, 20, 20, alpha)
    fgc = _rgb(fg)[:3] if fg else st["fg"]
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    sc = W / 1080.0   # exact-size keys below are authored in 1080-wide pixels
    fs = max(8 if design.get("font") else 14, int(H * st["size"] * float(size or 1)))
    if design.get("fontPx"):
        fs = max(8, int(round(float(design["fontPx"]) * sc)))
    clean_for_font = text.replace("[", "").replace("]", "") if plate == "figma" else text
    font_kind = design.get("font")
    f = font(font_for(font_kind if font_kind in FONTS else st["font"], clean_for_font), fs)
    maxw = int(W * max(.3, min(.95, (design.get("maxWidth") or 90) / 100)))
    if design.get("boxW"):
        maxw = W + 2 * int(round(float(design.get("padX") or 0) * sc))   # fixed-width bar: lines break only where the text has "\n" (the bar widens if a line is wider)
    padx, pady = int(fs * 0.7), int(fs * (0.72 if plate == "burst" else .45))
    if design.get("padX") is not None:
        padx = int(round(float(design["padX"]) * sc))
    if design.get("padY") is not None:
        pady = int(round(float(design["padY"]) * sc))
    figma_lines = _figma_tokens_lines(d, text, f, maxw - 2 * padx) if plate == "figma" else None
    if figma_lines is not None:
        lines = [" ".join(w for w, _ in row) for row in figma_lines]
    else:
        lines = []
        for part in text.split("\n"):
            lines += wrap(d, part, f, maxw - 2 * padx) or [""]
    lh = int(fs * float(design.get("lh") or 1.2))
    tw = max(int(d.textlength(l, font=f)) for l in lines)
    bw = max(tw + 2 * padx, min(W, round(W * (design.get("minWidth") or 0) / 100)))
    if design.get("boxW"):
        bw = max(tw + 2 * padx, int(round(float(design["boxW"]) * sc)))
    bh = lh * len(lines) + 2 * pady
    x0 = (W - bw) // 2
    if x is not None and x != "":
        x0 = max(0, min(W - bw, int(W * float(x) / 100 - bw / 2)))
    if y is not None and y != "":
        y0 = int(H * float(y) / 100)
    else:
        y0 = {"top": int(H * 0.10), "mid": int(H * 0.42), "bottom": int(H * 0.70), "low": int(H * 0.80)}.get(pos, int(H * 0.10))
    y0 = max(0, min(H - bh, y0))
    if bgc:
        if plate == "burst":
            points = [(x0 + bw * x, y0 + bh * y) for x, y in [
                (.04, .12), (.27, .16), (.37, 0), (.48, .1), (.74, .04), (.78, .15), (.97, .15),
                (.92, .40), (1, .56), (.91, .65), (.96, .88), (.74, .83), (.63, 1), (.49, .89),
                (.22, .95), (.18, .85), (.03, .88), (.08, .67), (0, .52), (.09, .41),
            ]]
            d.polygon(points, fill=bgc, outline=(25, 18, 14), width=max(1, fs // 15))
        elif plate == "pixel":
            step = max(2, fs // 6)
            # Stepped speech bubble, with the pale-gold edge outside the cyan outline.
            for inset, fill in ((0, "#f6d889"), (step, "#75c4ff"), (2 * step, bgc)):
                l, r, a, b = x0+inset, x0+bw-inset, y0+inset, y0+bh-inset
                d.polygon([(l+step,a),(r-step,a),(r-step,a+step),(r,a+step),(r,b-step),
                           (r-step,b-step),(r-step,b),(l+6*step,b),(l+6*step,b+2*step),(l+4*step,b+2*step),
                           (l+4*step,b),(l+step,b),(l+step,b-step),(l,b-step),(l,a+step),(l+step,a+step)],fill=fill)
        else:
            radius = 0 if plate == "rect" else int(fs * (st["radius"] or 0.4) * 1.6)
            if design.get("radiusPx") is not None:
                radius = int(round(float(design["radiusPx"]) * sc))
            border = None if plate else st["outline"]
            d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=radius, fill=bgc, outline=border, width=max(2, fs // 10) if border else 0)
    stroke_width = design.get("strokeWidth")
    outer_width = design.get("edgeWidth") or 0
    has_custom_edge = stroke_width is not None or outer_width > 0
    stroke_px = max(0, round(fs * (stroke_width or 0)))
    edge_px = max(0, round(fs * outer_width))
    stroke = _rgb(design.get("stroke") or "#111111")
    edge = _rgb(design.get("edge") or "#62e4ff")
    plate_image = None
    if plate_path:
        plate_image, im = im, Image.new("RGBA", (W, H))
        d = ImageDraw.Draw(im)
    shadow_op = max(0.0, min(1.0, float(design.get("shadow") or 0)))
    if shadow_op > 0 and figma_lines is None:
        sh_im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sh_d = ImageDraw.Draw(sh_im)
        sh_off = max(2, round(fs * 0.055))
        sh_col = (0, 0, 0, int(round(shadow_op * 235)))
        sh_sw = (stroke_px + edge_px) if has_custom_edge else (max(1, fs // 15) if not bgc else 0)
        for i, l in enumerate(lines):
            lw = d.textlength(l, font=f)
            tx, ty = x0 + (bw - lw) / 2, y0 + pady + i * lh
            if design.get("align") == "left":
                tx = x0 + padx
            sh_d.text((tx + sh_off, ty + sh_off), l, font=f, fill=sh_col, stroke_width=sh_sw, stroke_fill=sh_col)
        sh_im = sh_im.filter(ImageFilter.GaussianBlur(radius=max(2, round(fs * 0.085))))
        im = Image.alpha_composite(im, sh_im)
        d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        lw = d.textlength(l, font=f)
        tx, ty = x0 + (bw - lw) / 2, y0 + pady + i * lh
        if design.get("align") == "left":
            tx = x0 + padx
        if figma_lines is not None:
            row = figma_lines[i]
            space_w = d.textlength(" ", font=f)
            cx = tx
            placed = []
            for idx_w, (word, g) in enumerate(row):
                ww = d.textlength(word, font=f)
                placed.append((word, g, cx, cx + ww))
                cx += ww + (space_w if idx_w + 1 < len(row) else 0)
            spans = {}
            for _word, g, sx0, sx1 in placed:
                if g > 0:
                    spans[g] = (min(spans.get(g, (sx0, sx1))[0], sx0), max(spans.get(g, (sx0, sx1))[1], sx1))
            pad_kx = max(6, round(fs * 0.14))
            pad_top = max(4, round(fs * 0.08))
            pad_bot = max(6, round(fs * 0.18))
            bw_line = max(2, round(fs * 0.042))
            hr = max(4, round(fs * 0.115))
            for bx0_raw, bx1_raw in spans.values():
                bx0, by0 = round(bx0_raw - pad_kx), round(ty - pad_top)
                bx1, by1 = round(bx1_raw + pad_kx), round(ty + fs + pad_bot)
                d.rectangle([bx0, by0, bx1, by1], fill=(56, 132, 255, 54), outline=(77, 163, 255, 248), width=bw_line)
                for hx, hy in ((bx0, by0), (bx1, by1)):
                    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=(14, 18, 30, 255), outline=(120, 192, 255, 255), width=bw_line)
            for word, g, sx0, _sx1 in placed:
                fill_c = (255, 255, 255, 255) if g > 0 else (196, 206, 226, 178)
                strk_c = (*stroke[:3], 235 if g > 0 else 185)
                d.text((sx0, ty), word, font=f, fill=fill_c, stroke_width=max(2, stroke_px), stroke_fill=strk_c)
        elif has_custom_edge:
            if edge_px:
                d.text((tx, ty), l, font=f, fill=fgc, stroke_width=stroke_px + edge_px, stroke_fill=edge)
            d.text((tx, ty), l, font=f, fill=fgc, stroke_width=stroke_px, stroke_fill=stroke)
        elif not bgc and outline:
            d.text((tx, ty), l, font=f, fill=fgc, stroke_width=max(1, fs // 15) if background == "transparent" else max(3, fs // 9), stroke_fill=outline)
        else:
            d.text((tx, ty), l, font=f, fill=fgc)
    bb = (Image.alpha_composite(plate_image, im) if plate_image else im).getbbox() or (0, 0, 2, 2)
    if plate_image:
        plate_image.crop(bb).save(plate_path)
    im.crop(bb).save(path)
    return (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2


def text_font(text):
    """Phông mà make_overlay sẽ dùng cho khối chữ này (cho lớp soi chữ)."""
    kind = text.get("font")
    st = STYLES.get(text.get("style", "chip-white")) or STYLES["chip-white"]
    return font(font_for(kind if kind in FONTS else st["font"], text.get("text", "")), 64)


def text_box(text, W=1080, H=1920):
    """(hộp x0,y0,x1,y1 ; cỡ chữ px) của khối chữ trên khung 1080x1920, vẽ y như lúc dựng."""
    st = STYLES.get(text.get("style", "chip-white")) or STYLES["chip-white"]
    px = int(round(float(text["fontPx"]) * W / 1080)) if text.get("fontPx") else int(H * st["size"] * float(text.get("size") or 1))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "t.png")
        cx, cy = make_overlay(text["text"], text.get("style", "chip-white"), text.get("pos", "top"), W, H, path, text.get("size", 1), text.get("y"), text.get("fg"), text.get("bg"), text.get("x"), text.get("background", "auto"), design=text)
        with Image.open(path) as image:
            width, height = image.size
    return (cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2), px


def draw_callout(callout, width, height):
    """Return separate RGBA frames for the marker and its delayed label."""
    marker = Image.new("RGBA", (width, height))
    label = Image.new("RGBA", (width, height))
    marks, letters = ImageDraw.Draw(marker), ImageDraw.Draw(label)
    x = width * float(callout.get("x", 45)) / 100
    y = height * float(callout.get("y", 52)) / 100
    lx = width * float(callout.get("lx", 72)) / 100
    ly = height * float(callout.get("ly", 40)) / 100
    color = _rgb(callout.get("line", "#00e5ff"))
    size = max(10, round(width * .047 * float(callout.get("size", 1))))
    typeface = font("bold", size)
    text = (callout.get("text") or "").strip()[:48]
    while text and letters.textlength(text, font=typeface) > width * .90:
        text = text[:-1]
    text_width = letters.textlength(text, font=typeface)
    pad = width * .012
    half_width, half_height = text_width / 2 + pad, size * .62 + pad / 2
    lx = max(half_width + pad, min(width - half_width - pad, lx))
    ly = max(half_height + pad, min(height - half_height - pad, ly))
    underline = callout.get("layout") == "underline"
    direction = 1 if x <= lx else -1
    edge = lx - direction * half_width
    elbow = edge if underline else edge + (x - edge) * .48
    line_y = min(height - width * .025, ly + size * .74) if underline else ly
    end = max(width * .025, min(width * .975, lx + direction * (half_width + width * .004))) if underline else edge
    thin = bool(callout.get("thin"))
    weight = max(2, round(width * (.0024 if thin else .005)))
    marks.line([(x, y), (elbow, line_y), (end, line_y)], fill=color, width=weight, joint="curve")
    radius = width * (.020 if underline else (.0085 if thin else .010))
    if underline:
        marks.ellipse((end - radius, line_y - radius, end + radius, line_y + radius), fill=color)
    if callout.get("marker") == "arrow":
        angle = math.atan2(line_y - y, elbow - x)
        base_x, base_y = x + math.cos(angle) * radius * 3, y + math.sin(angle) * radius * 3
        dx, dy = -math.sin(angle) * radius, math.cos(angle) * radius
        marks.polygon([(x, y), (base_x + dx, base_y + dy), (base_x - dx, base_y - dy)], fill=color)
    elif callout.get("marker") == "ring":
        marks.ellipse((x - radius * 1.25, y - radius * 1.25, x + radius * 1.25, y + radius * 1.25),
                      fill=(13, 18, 32, 145), outline=color, width=max(2, weight))
        dot_r = max(2, radius * 0.35)
        marks.ellipse((x - dot_r, y - dot_r, x + dot_r, y + dot_r), fill=color)
    else:
        marks.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color,
                      outline=None if underline else "white", width=max(1, weight // 2))
    if text:
        solid = callout.get("background") == "solid"
        if solid:
            bg_fill = _rgb(callout.get("bg", "#101820"), 225 if thin else 255)
            pill_outline = (*color[:3], 155) if thin else None
            letters.rounded_rectangle((lx - half_width, ly - half_height, lx + half_width, ly + half_height),
                                      radius=round(pad), fill=bg_fill, outline=pill_outline, width=max(1, weight // 2) if pill_outline else 0)
        letters.text((lx, ly), text, font=typeface, anchor="mm", fill=_rgb(callout.get("fg", "#ffffff")),
                     stroke_width=0 if solid else max(1, round(size * (.115 if underline else .075))),
                     stroke_fill=_rgb(callout.get("stroke", "#a5172a")))
    return marker, label


def slot_texts(slot):
    """New format slot['texts']; falls back to the old single slot['overlay']."""
    if slot.get("texts") is not None:
        return slot["texts"]
    ov = slot.get("overlay") or {}
    return [ov] if ov.get("text") else []


# ---------------------------------------------------------------- render
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "")[-1200:])
    return r.stdout


def probe_dur(p):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).strip())


def enc_args(quality):
    if ENCODER == "libx264":
        return ["-c:v", ENCODER, "-preset", "fast", "-crf", "19"] if quality == "final" else [
            "-c:v", ENCODER, "-preset", "ultrafast", "-crf", "28"]
    if ENCODER == "libopenh264":  # Windows without NVIDIA, FFmpeg built without libx264 (the installer's build)
        return ["-c:v", ENCODER, "-b:v", "12M" if quality == "final" else "4M"]
    if ENCODER == "h264_videotoolbox":  # Mac (Apple Silicon / Intel)
        return ["-c:v", ENCODER, "-b:v", "10M", "-allow_sw", "1"] if quality == "final" else [
            "-c:v", ENCODER, "-b:v", "4M", "-allow_sw", "1"]
    if quality == "final":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "10M"]
    return ["-c:v", "h264_nvenc", "-preset", "p1", "-cq", "30"]


_alpha = {}


def alpha_decoder(path):
    """["-c:v", "libvpx-vp9"] cho video WebM có kênh trong suốt (bộ giải mã có sẵn của ffmpeg bỏ kênh này), còn lại []."""
    if not path.lower().endswith(".webm"):
        return []
    if path not in _alpha:
        try:
            out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name:stream_tags=alpha_mode",
                       "-of", "default=nw=1", path]).lower()
        except Exception:
            out = ""
        _alpha[path] = (["-c:v", "libvpx-vp9" if "vp9" in out else "libvpx"] if "alpha_mode=1" in out else [])
    return _alpha[path]


def render_segment(slot, idx, W, H, quality, bdir, limit=None, fps=30):   # limit: stop encoding early (single-frame preview) while timings still use the full slot length
    a, b = float(slot["a"]), float(slot["b"])
    dur = max(0.2, b - a)
    frames = max(1, round((a + dur) * fps) - round(a * fps))   # tính trên trục chung để các cảnh cộng lại không lệch tiếng
    pad = dur + .3   # nguồn dư một chút, số khung đầu ra chốt bằng -frames:v
    clip = slot.get("clip") or {}
    fx = set(slot.get("fx") or [])
    out = os.path.join(bdir, f"seg_{idx:02d}.mp4")
    cx = float(clip.get("cx", 0.5))
    cover = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=bicubic,crop={W}:{H}:(iw-{W})*{cx}:(ih-{H})/2"
    p = clip.get("path")
    film = slot.get("collageLayout") == "film"
    if film:
        inp = ["-f", "lavfi", "-t", f"{pad:.3f}", "-i", f"color=c=0x111216:s={W}x{H}:r={fps}"]
        chain = [f"drawgrid=w={max(1,W//8)}:h={max(1,round(H*.07))}:t=1:c=white@0.15"]
    elif p and os.path.exists(p):
        if p.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            inp = ["-loop", "1", "-framerate", str(fps), "-t", f"{pad:.3f}", "-i", p]
            chain = [cover, f"fps={fps}"]
        else:
            speed = max(0.25, min(4.0, float(clip.get("speed", 1.0))))
            ratio = 1.0
            if abs(speed - 1) <= .01:
                ratio = smooth.retime_ratio(smooth.source_fps(p), fps, locked=bool(clip.get("audio")))
            inp = ["-stream_loop", "-1", "-ss", f"{float(clip.get('in', 0)):.3f}", "-t", f"{pad*speed/ratio:.3f}", "-i", p]
            chain = [cover, f"setpts=(PTS-STARTPTS)*{ratio/speed:.8f}", f"fps={fps}"]
    else:
        inp = ["-f", "lavfi", "-t", f"{pad:.3f}", "-i", f"color=c=0x202020:s={W}x{H}:r={fps}"]
        chain = []
    count = frames if limit is None else min(frames, int(limit * fps) + 2)
    # --- clip effects (t = seconds from slot start)
    zoom = next((z for z in ("zoomin", "zoomout") if z in fx), None)
    if zoom:
        zoomed = smooth.zoom_clip(inp, chain, W, H, fps, frames, count, zoom == "zoomin", os.path.join(bdir, f"zoom_{idx:02d}.mkv"))
        inp, chain = ["-i", zoomed], []
    if "shake" in fx:
        chain.append(f"scale=iw*1.08:ih*1.08,crop={W}:{H}:x='(in_w-out_w)/2*(1+sin(n*1.9))':y='(in_h-out_h)/2*(1+cos(n*2.3))'")
    if "bw" in fx:
        chain.append("hue=s=0")
    if "boost" in fx:
        chain.append("hue=s=1.3,lutyuv=y='clip(val*1.1+8,16,235)'")
    if "flash" in fx:
        chain.append("fade=t=in:st=0:d=0.2:color=white")
    if "fadein" in fx:
        chain.append("fade=t=in:st=0:d=0.25")
    if "fadeout" in fx:
        chain.append(f"fade=t=out:st={max(0, dur-0.25):.3f}:d=0.25")
    chain += ["setsar=1", "format=yuv420p"]
    # --- text layers
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + inp
    parts = [f"[0:v]{','.join(chain)}[v0]"]
    prev, k = "v0", 1
    ni = 1   # next ffmpeg input index (a layer can use up to 3 inputs: source, shape mask, border frame)
    dim = slot.get("baseDim") or {}
    if dim:
        from_t = max(0, float(dim.get("t0", 0)))
        to_t = min(dur, float(dim.get("t1", dur)))
        amount = min(.85, max(0, float(dim.get("amount", .4))))
        if to_t > from_t and amount:
            fade = min((to_t - from_t) / 2, max(0, float(dim.get("fade", .2))))
            ramp = ""
            if fade:
                ramp = f",fade=t=in:st={from_t:.6f}:d={fade:.6f}:alpha=1,fade=t=out:st={to_t-fade:.6f}:d={fade:.6f}:alpha=1"
            cmd += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", f"color=c=black@{amount:.5f}:s={W}x{H}:r={fps},format=rgba"]
            parts.append(f"[{ni}:v]format=rgba{ramp}[baseShade]")
            parts.append(f"[{prev}][baseShade]overlay=enable='gte(t,{from_t:.6f})*lt(t,{to_t:.6f})':format=auto[baseDim]")
            prev, ni = "baseDim", ni + 1

    def anim_f(anim, t0):
        """(extra filter chain on the overlay stream, extra y-offset expr)"""
        f, ypl = "", ""
        if anim in ("fade", "slide"):
            f += f",fade=t=in:st={t0:.3f}:d=0.25:alpha=1"
        if anim == "slide":
            ypl = f"+{int(H*0.04)}*(1-min(1,max(0,(t-{t0:.3f})/0.3)))"
        if anim == "pop":
            s = f"(0.4+0.6*min(1,max(0,(t-{t0:.3f})/0.2)))"
            f += f",scale=w='max(2,trunc(iw*{s}/2)*2)':h='max(2,trunc(ih*{s}/2)*2)':eval=frame"
        return f, ypl

    def tspan(o):
        t0 = max(0.0, float(o.get("t0") or 0))
        return t0, (float(o["t1"]) if o.get("t1") not in (None, "") else dur)

    def film_center(layer, center):
        cell = layer.get("collageCell")
        if not film or not isinstance(cell, int) or not 0 <= cell < 9:
            return None
        speed = max(10, min(100, float(slot.get("filmSpeed") or 40))) * W / 100
        direction = 1 if (cell // 3) % 2 else -1
        # The 3 tiles repeat every 1.5 frame widths; wrap while the tile is off-screen.
        return f"(mod({center:.5f}+{W/4:.5f}{direction*speed:+.5f}*t,{W*1.5:.5f})-{W/4:.5f})"

    # --- extra image/video layers (below the text)
    def draw_layer(li, L):
        nonlocal cmd, parts, prev, k, ni
        lc = L.get("clip") or {}
        lp = lc.get("path")
        if not lp or not os.path.exists(lp):
            return
        t0, t1 = tspan(L)
        t1 = min(dur, t1)
        if t0 >= t1:
            return
        en = f"enable='gte(t,{t0:.6f})*lt(t,{t1:.6f})':format=auto"
        lx = W * float(L.get("x", 50)) / 100
        scroll = film_center(L, lx)
        if L.get("keys"):   # EFFECT mode: keyframed layer, drawn frame by frame into a transparent PNG sequence
            fdir = os.path.join(bdir, f"la_{idx:02d}_{li}")
            animated = L
            if scroll:
                shift = 50 - float(L.get("x", 50))
                animated = {**L, "x": 50, "keys": [
                    {**key, "x": float(key["x"]) + shift} if key.get("x") is not None else key
                    for key in L["keys"]]}
            layer_anim.render_frames(animated, fdir, W, H, fps, t0, min(t1, dur))
            cmd += ["-framerate", str(fps), "-i", os.path.join(fdir, "f_%05d.png")]
            # Hold the last source frame across timestamp rounding; the exact layer gate ends it.
            parts.append(f"[{ni}:v]format=rgba,tpad=stop_mode=clone:stop=1,setpts=PTS+{t0:.6f}/TB[o{k}]")
            x = f"'{scroll}-{W/2:.5f}'" if scroll else "0"
            parts.append(f"[{prev}][o{k}]overlay=x={x}:y=0:eof_action=pass:{en}[v{k}]")
            prev, k, ni = f"v{k}", k + 1, ni + 1
            return
        if lp.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", lp]
        else:
            cmd += ["-stream_loop", "-1", "-ss", f"{max(0.0, float(lc.get('in', 0))):.3f}", "-t", f"{dur:.3f}", *alpha_decoder(lp), "-i", lp]
        src_i, ni = ni, ni + 1
        wpx = max(16, int(W * float(L.get("w", 45)) / 100) // 2 * 2)
        shape = L.get("shape") or "rect"
        sq = shape in shapes.SQUARE
        sw, sh_ = shapes.media_size(lp)
        fixed_aspect = L.get("ar")
        aspect = 1.0 if sq else float(fixed_aspect or sh_ / max(1, sw))
        hpx = max(2, int(round(wpx * aspect)) // 2 * 2)
        px = W / 1080.0   # border/shadow sizes are authored in 1080-wide pixels
        bw = int(round(float(L.get("bw", 12 if L.get("border") else 0)) * px))
        sb, sdx, sdy = (int(round(float(L.get(n, 0)) * px)) for n in ("sb", "sdx", "sdy"))
        sop = float(L.get("sop", 0))
        radius = float(L.get("radius", 18))
        op = float(L.get("opacity", 1))
        post = (f",colorchannelmixer=aa={op:.2f}" if op < 0.99 else "")
        af, ypl = anim_f(L.get("anim", "none"), t0)
        post += af
        ly = H * float(L.get("y", 50)) / 100
        left = f"{scroll or f'{lx:.5f}'}-w/2"
        # crop window inside the source: size = (square|source aspect)/zoom, position from focus point cx,cy (%): x=(sw-cw)*cx
        cz = max(1.0, float(L.get("cz", 1)))
        if sq or fixed_aspect:
            target = wpx / hpx
            fit_w, fit_h = (sh_ * target, sh_) if sw / max(1, sh_) > target else (sw, sw / target)
            cw, ch = max(2, int(fit_w / cz)), max(2, int(fit_h / cz))
        else:
            cw, ch = max(2, int(sw / cz)), max(2, int(sh_ / cz))
        cxp, cyp = float(L.get("cx", 50)), float(L.get("cy", 50))
        cx0, cy0 = int((sw - cw) * cxp / 100), int((sh_ - ch) * cyp / 100)
        wait = max(0.0, -float(lc.get("in", 0)))   # người nói bắt đầu giữa cảnh: nguồn chờ tới đúng giây đó
        is_alpha = bool(alpha_decoder(lp))
        scale_f = f"format=rgba,scale=w={wpx}:h={hpx}:flags=bilinear" if is_alpha else f"scale=w={wpx}:h={hpx}:flags=bicubic,format=rgba"
        csrc = (f"setpts=PTS-STARTPTS+{wait:.6f}/TB," if is_alpha or wait else "") + (f"crop={cw}:{ch}:{cx0}:{cy0}:exact=1," if (sq or fixed_aspect or cz > 1.001) else "") + scale_f
        mask = shapes.shape_mask(shape, wpx, hpx, radius)
        if shape != "rect":
            mp = os.path.join(bdir, f"lm_{idx:02d}_{li}.png")
            cv2.imwrite(mp, mask)
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", mp]
            parts += [f"[{src_i}:v]{csrc}[s{idx}_{li}]", f"[{ni}:v]format=gray[m{idx}_{li}]", f"[s{idx}_{li}][m{idx}_{li}]alphamerge[c{idx}_{li}]"]
            ni += 1
        else:
            parts.append(f"[{src_i}:v]{csrc}[c{idx}_{li}]")
        if bw > 0 or sop > 0:   # border ring(s) + drop shadow go UNDER the picture as their own overlay
            pad = shapes.frame_pad(bw, sb, sdx, sdy, sop)
            fp = os.path.join(bdir, f"lf_{idx:02d}_{li}.png")
            Image.fromarray(shapes.make_frame(mask, bw, L.get("bc", "#ffffff"), float(L.get("bo", 1)), L.get("bstyle", "solid"), sb, sdx, sdy, sop, L.get("sc", "#000000"), pad), "RGBA").save(fp)
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", fp]
            parts.append(f"[{ni}:v]format=rgba{post}[fr{k}]")
            parts.append(f"[{prev}][fr{k}]overlay=x='{left}':y='{ly:.1f}-h/2{ypl}':{en}[vf{k}]")
            prev, ni = f"vf{k}", ni + 1
        parts.append(f"[c{idx}_{li}]format=rgba{post}[o{k}]")
        parts.append(f"[{prev}][o{k}]overlay=x='{left}':y='{ly:.1f}-h/2{ypl}':{en}[v{k}]")
        prev, k = f"v{k}", k + 1
    tv = slot.get("talkerView")
    tv_z = (tv.get("z") if isinstance(tv, dict) else None) or "below_overlay"
    if tv and tv_z == "below_overlay":
        draw_layer(99, tv)
    for li, L in enumerate(slot.get("layers") or []):
        draw_layer(li, L)
    if tv and tv_z == "below_text":
        draw_layer(99, tv)
    # --- text layers
    for ti, t in enumerate(slot_texts(slot)):
        if not (t.get("text") or "").strip() or t.get("style", "chip-white") == "none":
            continue
        pth = os.path.join(bdir, f"ov_{idx:02d}_{ti}.png")
        t0, t1 = tspan(t)
        t1 = min(dur, t1)
        if t1 <= t0:
            continue
        anim = t.get("anim", "none")
        beat = heartbeat_scale(t, t0)
        plate_path = os.path.join(bdir, f"ov_plate_{idx:02d}_{ti}.png") if anim == "wipe" and t.get("background") == "solid" else None
        ox, oy = make_overlay(t["text"], t.get("style", "chip-white"), t.get("pos", "top"), W, H, pth, t.get("size", 1), t.get("y"), t.get("fg"), t.get("bg"), t.get("x"), t.get("background", "auto"), design=t, plate_path=plate_path)
        gate = f"enable='gte(t,{t0:.6f})*lt(t,{t1:.6f})':format=auto"
        fade = ""
        if t.get("exit") == "fade":
            fade_out = min(.20, (t1 - t0) / 2)
            fade = f",fade=t=out:st={t1-fade_out:.6f}:d={fade_out:.6f}:alpha=1"
        if plate_path:
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", plate_path]
            plate_scale = text_scale_filter(beat) if beat else ""
            parts.append(f"[{ni}:v]format=rgba{plate_scale}{fade}[plate{k}]")
            parts.append(f"[{prev}][plate{k}]overlay=x='{ox:.1f}-w/2':y='{oy:.1f}-h/2':{gate}[textbase{k}]")
            prev, ni = f"textbase{k}", ni + 1
        cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", pth]
        af, xpl, ypl, scale = "", "", "", ""
        if t.get("animDur") is None and anim in ("none", "fade", "slide", "pop") and not (beat and anim == "pop"):
            af, ypl = anim_f(anim, t0)
        else:
            default_span = .20 if anim == "pop" else .25
            span = min(t1 - t0, max(.06, float(t.get("animDur") or default_span)))
            progress = f"min(1,max(0,(t-{t0:.6f})/{span:.6f}))"
            if anim in ("fade", "slide", "drop", "slideLeft"):
                af += f",fade=t=in:st={t0:.6f}:d={span:.6f}:alpha=1"
            if anim in ("slide", "drop"):
                shift = int(H * .04) * (1 if anim == "slide" else -1)
                ypl = f"{shift:+d}*(1-{progress})"
            if anim == "slideLeft":
                xpl = f"+{int(W * .14)}*(1-{progress})"
            if anim == "wipe":
                delay = min(max(0, float(t.get("revealDelay") or 0)), max(0, t1-t0-.04))
                span = min(span, t1 - t0 - delay)
                af += alpha_wipe_filter(t0 + delay, span)
            if anim in ("pop", "bounce"):
                scale = f"(0.4+0.6*{progress})" if anim == "pop" else (
                    f"if(lt({progress},0.65),0.62+0.52*{progress}/0.65,1.14-0.14*({progress}-0.65)/0.35)"
                )
        if beat:
            scale = f"({scale})*{beat}" if scale else beat
        if scale:
            af += text_scale_filter(scale)
        parts.append(f"[{ni}:v]format=rgba{af}{fade}[o{k}]")
        parts.append(f"[{prev}][o{k}]overlay=x='{ox:.1f}-w/2{xpl}':y='{oy:.1f}-h/2{ypl}':{gate}[v{k}]")
        prev, k, ni = f"v{k}", k + 1, ni + 1
    for ci, callout in enumerate(slot.get("callouts") or []):
        t0, t1 = tspan(callout)
        if t1 <= t0:
            continue
        label_start = t0 + min(.13, max(0, (t1 - t0) / 2 - 1 / 30))
        for label_layer, (frame, start) in enumerate(zip(draw_callout(callout, W, H), (t0, label_start))):
            bounds = frame.getbbox()
            if not bounds:
                continue
            path = os.path.join(bdir, f"callout_{idx:02d}_{ci}_{k}.png")
            frame.crop(bounds).save(path)
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", path]
            reveal = alpha_wipe_filter(start, min(.12, t1 - start)) if label_layer and callout.get("layout") == "underline" else ""
            parts.append(f"[{ni}:v]format=rgba{reveal}[o{k}]")
            parts.append(f"[{prev}][o{k}]overlay=x={bounds[0]}:y={bounds[1]}:enable='gte(t,{start:.3f})*lt(t,{t1:.3f})':format=auto[v{k}]")
            prev, k, ni = f"v{k}", k + 1, ni + 1
    if tv and tv_z == "top":   # lớp "Người nói" khi người dùng chọn nằm trên cùng
        draw_layer(99, tv)
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{prev}]"]
    cmd += ["-frames:v", str(count), "-an", "-r", str(fps), "-pix_fmt", "yuv420p"]
    try:
        run(cmd + enc_args(quality) + [out])
    except RuntimeError:
        run(cmd + ["-c:v", "libopenh264", "-b:v", "6M"] + [out])
    return out


async def _edge_save(text, voice, rate, tmp):
    import edge_tts

    candidates = [text]
    if "?" in text and str(voice).startswith("vi-"):
        fixed = re.sub(r"\?+(?=\s|$)", ".", text)
        if fixed != text:
            candidates.append(fixed)
    last_exc = None
    for cand in candidates:
        try:
            await edge_tts.Communicate(cand, voice, rate=rate).save(tmp)
            return
        except Exception as exc:
            last_exc = exc
    raise last_exc


async def _tts(lines, voice, rate):
    offline = voice_library.is_local_voice(voice)
    default_rate = rate
    suffix = ".wav" if offline else ".mp3"
    paths = []
    for ln in lines:
        rate = f"{voice_library.rate_percent(ln.get('voiceRate') or default_rate):+d}%"
        key = hashlib.md5(f"{voice}|{rate}|{ln['text']}".encode()).hexdigest()
        p = os.path.join(TTS, key + suffix)
        if os.path.exists(p):
            try:
                probe_dur(p)  # cached file may be a truncated download from a failed run
            except Exception:
                try:
                    os.remove(p)
                except FileNotFoundError:
                    pass
        if not os.path.exists(p):
            attempts = 1 if offline else 3
            for attempt in range(attempts):
                with tempfile.NamedTemporaryFile(dir=TTS, suffix=suffix, delete=False) as pending:
                    tmp = pending.name
                try:
                    if offline:
                        await asyncio.to_thread(voice_library.synthesize, ln["text"], voice, rate, tmp)
                    else:
                        await _edge_save(ln["text"], voice, rate, tmp)
                    probe_dur(tmp)
                    if not os.path.exists(p):
                        try:
                            os.replace(tmp, p)
                        except PermissionError:
                            if not os.path.isfile(p):
                                raise
                    break
                except Exception as exc:
                    if attempt + 1 == attempts:
                        engine = voice.split(":", 1)[0].capitalize() if offline else "Edge"
                        raise RuntimeError(f"Không tạo được giọng đọc {engine}: {exc}") from exc
                    await asyncio.sleep(1.5)
                finally:
                    if os.path.exists(tmp):
                        os.remove(tmp)
        paths.append(p)
    return paths


_aud = {}


def has_audio(p):
    if p not in _aud:
        try:
            _aud[p] = bool(run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", p]).strip())
        except Exception:
            _aud[p] = False
    return _aud[p]


def clip_audio_sources(proj):
    out = []
    ok = lambda c: c.get("path") and os.path.exists(c["path"]) and not c["path"].lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and has_audio(c["path"])
    for s in proj["slots"]:
        a, b = float(s["a"]), float(s["b"])
        c = s.get("clip") or {}
        if c.get("audio") and ok(c):
            out.append(dict(path=c["path"], ss=float(c.get("in", 0)), start=a, dur=b - a, speed=max(0.25, min(4.0, float(c.get("speed", 1)))), vol=float(c.get("vol", 1))))
        for L in (s.get("layers") or []) + ([s["talkerView"]] if s.get("talkerView") else []):
            lc = L.get("clip") or {}
            if L.get("audio") and ok(lc):
                t0 = max(0.0, float(L.get("t0") or 0))
                t1 = float(L["t1"]) if L.get("t1") not in (None, "") else b - a
                if t1 > t0:
                    out.append(dict(path=lc["path"], ss=float(lc.get("in", 0)) + t0, start=a + t0, dur=t1 - t0, speed=1.0, vol=float(L.get("vol", 1))))
    return out


VOICE_SYNC_FIELDS = ("a", "b", "text", "trimStart", "trimEnd")


def speech_window(line, raw, voice, rate):
    trim = line.get("trimVoice") == voice and line.get("trimRate") == rate and line.get("trimText") == line.get("text")
    start = min(raw, max(0, float(line.get("trimStart") or 0))) if trim else 0
    end = min(raw, max(start, float(line.get("trimEnd") or raw))) if trim else raw
    if end - start < .05:
        start, end = 0, raw
    slot = max(.4, float(line["b"]) - float(line["a"]))
    return start, end, min(1.5, max(1., (end - start) / slot))


def speech_parts(line, raw, voice, rate):
    rate = f"{voice_library.rate_percent(line.get('voiceRate') or rate):+d}%"
    start, end, tempo = speech_window(line, raw, voice, rate)
    offset = float(line["a"])
    default = [(start, end, offset, tempo)]
    edit = line.get("speechEdit")
    if not edit or (line.get("trimVoice"), line.get("trimRate"), line.get("trimText")) != (voice, rate, line["text"]):
        return default
    duration = float(line["b"]) - offset
    if abs(duration - edit["duration"]) > .002:
        return default
    return [(src_start, src_end, offset + dst_start, (src_end - src_start) / (dst_end - dst_start))
            for src_start, src_end, dst_start, dst_end in edit["parts"]]


def speech_cues(project):
    if project.get("voiceEnabled") is False or project.get("originalAudio"):
        return []
    track = project.get("captionTrack") or {}
    spoken = [line for line in project.get("lines", []) if (line.get("text") or "").strip()]
    if track.get("rates", [None] * len(spoken)) != [line.get("voiceRate") for line in spoken]:
        return []
    lines = [{key: line.get(key) for key in VOICE_SYNC_FIELDS} for line in spoken]
    edits = [line.get("speechEdit") for line in spoken]
    if any(edits) and track.get("edits") != edits:
        return []
    if (track.get("voice"), track.get("rate"), track.get("lines")) != (
        project.get("voice"), project.get("rate"), lines
    ):
        return []
    return track.get("cues") or []


def subtitle_document(cues, webvtt=False):
    def stamp(seconds):
        millis = max(0, round(seconds * 1000))
        h, rest = divmod(millis, 3600000)
        m, rest = divmod(rest, 60000)
        s, ms = divmod(rest, 1000)
        return f"{h:02d}:{m:02d}:{s:02d}{'.' if webvtt else ','}{ms:03d}"

    blocks = []
    for i, cue in enumerate(cues, 1):
        text = html.escape(cue["text"], quote=False) if webvtt else cue["text"]
        blocks.append(f"{i}\n{stamp(cue['a'])} --> {stamp(cue['b'])}\n{text}")
    return ("WEBVTT\n\n" if webvtt else "") + "\n\n".join(blocks) + "\n"


def build_audio(proj, total, bdir, log):
    original_audio.migrate(proj, SPY)
    voice = proj.get("voice", "es-MX-JorgeNeural")
    rate = proj.get("rate", "+12%")
    lines = [l for l in proj.get("lines", []) if (l.get("text") or "").strip()] if proj.get("voiceEnabled", True) else []
    if not lines and not proj.get("whoosh") and (proj.get("musicMuted") or not (proj.get("music") or {}).get("path")) and not clip_audio_sources(proj):
        source = original_audio.passthrough(proj, total)
        if source:
            log("Audio gốc · layer riêng")
            return source
    ins, fl, labels = [], [], []
    n = 0
    polish = bool((proj.get("mix") or {}).get("polish"))   # trộn kiểu dựng phim: nhạc bớt trầm/chói, nhạc hạ xuống dưới giọng, SFX bớt rít, chuẩn âm lượng cuối
    if lines:
        log("TTS " + str(len(lines)) + " dòng…")
        paths = asyncio.run(_tts(lines, voice, rate))
        for ln, p in zip(lines, paths):
            raw = probe_dur(p)
            for start, end, offset, tempo in speech_parts(ln, raw, voice, rate):
                trim = f"atrim=start={start:.4f}:end={end:.4f}," if start or end < raw else ""
                ins += ["-i", p]
                fl.append(f"[{n}:a]{trim}asetpts=PTS-STARTPTS,atempo={tempo:.4f},aresample=48000,volume=1.25,adelay={round(offset*1000)}:all=1[a{n}]")
                labels.append(f"[a{n}]")
                n += 1
    voice_labels = list(labels)
    for cs in clip_audio_sources(proj):  # original sound of src clips the user ticked "lấy âm thanh"
        ins += ["-stream_loop", "-1", "-ss", f"{cs['ss']:.3f}", "-t", f"{cs['dur'] * cs['speed']:.3f}", "-i", cs["path"]]
        tempo = f"atempo={cs['speed']:.4f}," if abs(cs["speed"] - 1) > 0.01 else ""
        fl.append(f"[{n}:a]asetpts=PTS-STARTPTS,{tempo}aresample=48000,volume={cs['vol']:.2f},adelay={round(cs['start'] * 1000)}:all=1[a{n}]")
        labels.append(f"[a{n}]")
        n += 1
    mus = proj.get("music") or {}
    if not proj.get("musicMuted") and mus.get("path") and os.path.exists(mus["path"]):
        ins += ["-stream_loop", "-1", "-i", mus["path"]]
        # không có lời đọc / tiếng gốc thì nhạc là âm thanh chính: đưa về mức nghe được (kho nhạc nền thu rất nhỏ, mean ≈ −40 dB ở vol 0,25)
        main_sound = not lines and not clip_audio_sources(proj) and not any(c.get("kind") == "original" and not c.get("muted") for c in proj.get("soundClips", []))
        norm = "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000," if main_sound and mus.get("norm", True) else ""
        tone = ",highpass=f=45,lowshelf=f=140:g=-4,highshelf=f=6500:g=-2,lowpass=f=12000" if polish else ""
        fl.append(f"[{n}:a]atrim=0:{total},asetpts=PTS-STARTPTS,{norm}volume={float(mus.get('vol',0.2))},afade=t=in:d=0.4,afade=t=out:st={max(0,total-1.2)}:d=1.2{tone}[a{n}]")
        if polish and lines:   # nhạc tự hạ khi có người nói (sidechain), lên lại ở khoảng lặng
            speech = [l for l in labels if l in voice_labels]
            fl.append("".join(speech) + f"amix=inputs={len(speech)}:duration=longest:normalize=0,asplit=2[vobus][vokey]")
            fl.append(f"[a{n}][vokey]sidechaincompress=threshold=0.02:ratio=5:attack=15:release=450[a{n}d]")
            labels = [l for l in labels if l not in voice_labels] + ["[vobus]", f"[a{n}d]"]
        else:
            labels.append(f"[a{n}]")
        n += 1
    sounds = {item["id"]: item for item in sound_library.catalog()}
    for clip in proj.get("soundClips", []):
        sound = sounds.get(clip.get("soundId"))
        start = max(0, float(clip.get("start", 0)))
        duration = min(float(clip.get("duration", 0)), total - start)
        if clip.get("muted") or not sound or duration <= 0:
            continue
        speed = max(.25, min(4, float(clip.get("speed", 1))))
        offset = max(0, float(clip.get("offset", 0)))
        head = max(0, float(clip.get("_head", 0)))
        full_duration = max(duration, float(clip.get("_fullDuration", duration)))
        ins += ["-ss", str(offset), "-t", str((head + duration) * speed), "-i", sound["path"]]
        effect = sound_library.audio_filter(clip, full_duration) + (",highpass=f=90,lowpass=f=9500" if polish else "")
        fl.append(f"[{n}:a]asetpts=PTS-STARTPTS,{effect},atrim=start={head}:duration={duration},asetpts=PTS-STARTPTS,adelay={round(start*1000)}:all=1[a{n}]")
        labels.append(f"[a{n}]")
        n += 1
    if proj.get("whoosh"):
        wp = os.path.join(SND, "SFX", "Whooshes_Transitions", "whoosh_fast_swipe.wav")
        if os.path.exists(wp):
            for s in proj["slots"][1:]:
                ins += ["-i", wp]
                fl.append(f"[{n}:a]asetpts=PTS-STARTPTS,volume={float(proj.get('whooshVol', 0.14))},adelay={max(0,round((float(s['a'])-0.12)*1000))}:all=1[a{n}]")
                labels.append(f"[a{n}]")
                n += 1
    if not n:
        return None
    has_original = any(c.get("kind") == "original" and not c.get("muted") for c in proj.get("soundClips", []))
    limiter = "alimiter=limit=0.92:level=false:latency=true" if has_original else "alimiter=limit=0.92"
    if polish:
        limiter = "loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000,alimiter=limit=0.97"
    fl.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0,apad=whole_dur={total},{limiter}[out]")
    out = os.path.join(bdir, "mix.wav")
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + ins + ["-filter_complex", ";".join(fl), "-map", "[out]", "-t", f"{total:.3f}", "-ar", "48000", "-ac", "2", out])  # no atrim in graph: it dropped delayed inputs
    return out


XFADE_TRANSITIONS = {
    "fade", "fadewhite", "fadeblack", "wipeleft", "wiperight", "wipeup", "wipedown",
    "slideleft", "slideright", "slideup", "slidedown", "coverleft", "revealright", "wipetl",
    "zoomin", "hblur", "circleopen", "circleclose", "horzopen", "vertopen",
    "pixelize", "dissolve", "squeezeh",
}
TRANSITIONS = XFADE_TRANSITIONS | cut_effects.EFFECTS.keys()


def join_scenes_with_transitions(segs, slots, output, quality, fps=30):
    frames = [int(run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                       "-show_entries", "stream=nb_frames", "-of", "csv=p=0", path]).strip())
              for path in segs]
    cuts = []
    for i, slot in enumerate(slots[:-1]):
        fx = slot.get("transition") or {}
        kind = fx.get("kind")
        pre = post = 0
        if kind in TRANSITIONS:
            requested = max(2, min(fps, round(float(fx.get("duration", .3)) * fps)))
            align = fx.get("align")
            if align == "after":
                post = min(requested, frames[i + 1] // 3)
            elif align == "before":
                pre = min(requested, frames[i] // 3)
            else:
                pre = post = min(round(requested / 2), frames[i] // 3, frames[i + 1] // 3, fps // 2)
        cuts.append((kind, pre, post) if pre + post >= 2 else (None, 0, 0))

    graph, order, custom_inputs = [], [], []
    normalize = f"setpts=PTS-STARTPTS,format=yuv420p,settb=1/{fps}"
    for i, count in enumerate(frames):
        head = cuts[i - 1][2] if i else 0
        kind, pre, post = cuts[i] if i < len(cuts) else (None, 0, 0)
        graph.append(f"[{i}:v]trim=start_frame={head}:end_frame={count-pre},{normalize}[body{i}]")
        order.append(f"[body{i}]")
        length = pre + post
        if kind in cut_effects.EFFECTS:
            stream = len(segs) + len(custom_inputs)
            folder = os.path.join(os.path.dirname(output), f"cut_{i:02d}")
            custom_inputs.append(cut_effects.write_frames(kind, segs[i], segs[i+1], count, pre, post, folder))
            graph.append(f"[{stream}:v]{normalize},setsar=1[cut{i}]")
        elif length:
            # Extend each side with its boundary frame inside the selected window.
            graph.extend([
                f"[{i}:v]trim=start_frame={count-max(1, pre)},{normalize},tpad=stop_mode=clone:stop={post-(not pre)}[left{i}]",
                f"[{i+1}:v]trim=end_frame={max(1, post)},{normalize},tpad=start_mode=clone:start={pre-(not post)}[right{i}]",
                f"[left{i}][right{i}]xfade=transition={kind}:duration={(length-1)/fps:.6f}:offset=0,"
                f"trim=end_frame={length},setpts=PTS-STARTPTS[cut{i}]",
            ])
        if length:
            order.append(f"[cut{i}]")
    graph.append(f"{''.join(order)}concat=n={len(order)}:v=1:a=0[out]")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-filter_complex_threads", "1"]
    for path in segs:
        cmd.extend(["-i", path])
    for path in custom_inputs:
        cmd.extend(["-framerate", str(fps), "-i", path])
    run(cmd + ["-filter_complex", ";".join(graph), "-map", "[out]", "-an"]
        + enc_args(quality) + ["-pix_fmt", "yuv420p", output])
    return sum(kind is not None for kind, _, _ in cuts)


def start_render(proj, quality):
    global ACTIVE_RENDER
    with RENDER_START_LOCK:
        if ACTIVE_RENDER and JOBS[ACTIVE_RENDER]["status"] == "running":
            return None
        job_id = hashlib.md5(str(time.time_ns()).encode()).hexdigest()[:10]
        JOBS[job_id] = {"status": "running", "pct": 0, "msg": "Bắt đầu…"}
        ACTIVE_RENDER = job_id
        try:
            threading.Thread(target=do_render, args=(job_id, proj, quality), daemon=True).start()
        except Exception:
            JOBS[job_id].update(status="error", msg="Không khởi động được render.")
            raise
        return job_id


def do_render(job_id, proj, quality):
    J = JOBS[job_id]

    def log(m):
        J["msg"] = m

    try:
        W, H = (1080, 1920) if quality == "final" else (540, 960)
        bdir = os.path.join(BUILD, job_id)
        os.makedirs(bdir, exist_ok=True)
        ft = proj.get("_frame_t")
        checked = None
        if ft is None:   # lớp soi chữ: sửa trên bản sao rồi mới dựng, dự án đã lưu không bị đụng
            log("Dò mặt…")
            proj = copy.deepcopy(proj)
            plain_fps = smooth.timeline_fps(proj)
            faces = face_guard.scan(proj, lambda slot, idx, folder: render_segment(slot, idx, 540, 960, "preview", folder, fps=plain_fps),
                                    os.path.join(bdir, "faces"))   # dựng từng cảnh không chữ ở 540x960 rồi dò mặt
            log("Soi chữ…")
            checked = text_check.fix(proj, text_box, text_font, faces=faces)
        slots = proj["slots"]
        if ft is not None:   # one-frame preview: encode only up to that instant, then grab the frame as a JPG
            ft = max(0.0, float(ft))
            log("Dựng 1 khung hình…")
            seg = render_segment(slots[0], 0, W, H, quality, bdir, limit=ft + 0.08, fps=smooth.timeline_fps(proj))
            name = re.sub(r"[^A-Za-z0-9_\-]", "_", proj.get("name", "clone")) + time.strftime("_%H%M%S") + "_f.jpg"
            outp = os.path.join(OUT, name)
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{ft:.3f}", "-i", seg, "-frames:v", "1", "-q:v", "2", outp])
            J.update(status="done", pct=100, msg="Xong", url="/out/" + name, file=outp)
            return
        segs = []
        fps = smooth.timeline_fps(proj)
        for i, s in enumerate(slots):
            log(f"Cảnh {i+1}/{len(slots)}")
            J["pct"] = int(80 * i / max(1, len(slots)))
            segs.append(render_segment(s, i, W, H, quality, bdir, fps=fps))
        lst = os.path.join(bdir, "list.txt")
        open(lst, "w", encoding="utf-8").write("".join(f"file '{p.replace(chr(92), '/')}'\n" for p in segs))
        silent = os.path.join(bdir, "silent.mp4")
        log("Ghép cảnh…")
        transitions = 0
        if any((s.get("transition") or {}).get("kind") in TRANSITIONS for s in slots[:-1]):
            transitions = join_scenes_with_transitions(segs, slots, silent, quality, fps)
        else:
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])
        total = probe_dur(silent)
        J["pct"] = 85
        mix = build_audio(proj, total, bdir, log)
        pname = re.sub(r"[^A-Za-z0-9_\-]", "_", proj.get("name", "clone")) or "clone"
        prod = str(proj.get("product") or studio_paths.DEFAULT_PRODUCT)
        pfolder = project_manager.normalize_folder(proj.get("folder"))
        is_ads_final = (quality == "final" and HAS_ADS_SUITE and not pfolder)
        hvr_code = ("HVR" + hashlib.sha1(f"{pname}:{time.time_ns()}".encode()).hexdigest()[:6].upper()) if is_ads_final else ""
        if quality == "final":
            name = f"{pname}_{hvr_code}_FINAL.mp4" if hvr_code else f"{pname}_FINAL.mp4"
            final_dir = studio_paths.final_output_dir(prod, pname, folder=pfolder, create=True)
            outp = os.path.join(os.fspath(final_dir), name)
        else:
            name = pname + time.strftime("_%H%M%S") + "_preview.mp4"
            final_dir = None
            outp = os.path.join(OUT, name)
        log("Ghép âm thanh…")
        captions = speech_cues(proj)
        copy_original = bool(mix and os.path.splitext(mix)[1].lower() == ".m4a")
        audio_encoding = ["-c:a", "copy"] if copy_original else ["-c:a", "aac", "-b:a", "192k"]
        output_duration = total
        if copy_original:
            original_duration = probe_dur(mix)
            # Preserve the last complete AAC packet for matching source timelines.
            if abs(original_duration - total) < .1:
                output_duration = max(total, original_duration)
        if mix and captions:
            subtitle = os.path.join(bdir, "speech.srt")
            with open(subtitle, "w", encoding="utf-8") as stream:
                stream.write(subtitle_document(captions))
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", silent, "-i", mix, "-i", subtitle,
                 "-map", "0:v", "-map", "1:a", "-map", "2:s", "-c:v", "copy"] + audio_encoding + [
                 "-c:s", "mov_text", "-metadata:s:s:0", "language=spa", "-disposition:s:0", "0",
                 "-t", f"{total:.3f}", "-movflags", "+faststart", outp])
        elif mix:
            end_args = ["-t", f"{output_duration:.3f}"] if copy_original else ["-shortest"]
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", silent, "-i", mix,
                 "-map", "0:v", "-map", "1:a", "-c:v", "copy"] + audio_encoding
                + end_args + ["-movflags", "+faststart", outp])
        else:
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", silent, "-c", "copy", "-movflags", "+faststart", outp])
        if quality == "final" and final_dir is not None and os.path.isfile(outp) and os.path.getsize(outp) > 10000:
            studio_paths.cleanup_old_finals(final_dir, keep_file=outp, legacy_out_dir=OUT, project_prefix=pname)
        sheet_path = os.path.join(OUT, name[:-4] + "_soi-chu.jpg")
        if text_check.sheet(outp, checked, sheet_path):
            checked.update(sheet="/out/" + os.path.basename(sheet_path), sheetFile=sheet_path)
        checked["summary"] = text_check.summary(checked)
        render_manifest_id = ""
        if is_ads_final and src_ranking is not None:
            try:
                m = src_ranking.save_render_manifest(proj, outp, output_duration, hvr_code=hvr_code)
                render_manifest_id = m.get("render_id", "")
            except Exception:
                pass
        J.update(status="done", pct=100, msg="Xong · " + checked["summary"], url="/out/" + name, file=outp, renderId=render_manifest_id, hvrCode=hvr_code, transitions=transitions, textCheck=checked)
    except Exception as e:  # noqa
        J.update(status="error", msg=str(e)[-800:])


# ---------------------------------------------------------------- filmstrip
def filmstrip(item, n=10):
    out = []
    p = item["path"]
    if item["img"]:
        return []
    cap = cv2.VideoCapture(p)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    dur = total / fps
    for k in range(n):
        t = dur * (k + 0.5) / n
        fp = os.path.join(FILM, f"{item['id']}_{n}_{k}.jpg")
        if not os.path.exists(fp):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, fr = cap.read()
            if not ok:
                continue
            h, w = fr.shape[:2]
            cv2.imwrite(fp, cv2.resize(fr, (140, int(140 * h / w))), [cv2.IMWRITE_JPEG_QUALITY, 70])
        out.append({"t": round(t, 2), "url": f"/film/{item['id']}_{n}_{k}.jpg"})
    cap.release()
    return out


# ---------------------------------------------------------------- auto-fill
def auto_fill(proj, seed=None, keep=False):
    pid = proj.get("product") or studio_paths.DEFAULT_PRODUCT
    items = [i for i in load_lib() if in_product(i, pid)]   # never draws footage from the other product
    rnd = random.Random(seed)
    used = {(s.get("clip") or {}).get("id") for s in proj["slots"] if keep}
    for s in proj["slots"]:
        if keep and s.get("clip"):
            continue
        cats = categories.autofill_categories(s.get("type", ""))
        usable = [i for i in items if not i["fin"] and (i["img"] or i["dur"] >= (s["b"] - s["a"]) + 0.3)]
        pool = [i for i in usable if i["cat"] in cats] or [i for i in items if i["cat"] in cats]
        if not pool or (not s.get("type") and len(pool) < 3):   # kho còn mỏng (máy mới, file tự thêm): lấy thêm clip chưa phân loại
            pool = pool + [i for i in usable if i["cat"] in (categories.RAW, categories.OTHER, "ai") and i not in pool]
        pool = pool or usable   # thà lấy clip khác loại của đúng sản phẩm còn hơn để cảnh đen
        if not pool:
            continue
        it = rnd.choice([i for i in pool if i["id"] not in used] or pool)
        used.add(it["id"])
        need = s["b"] - s["a"]
        ss = 0.0 if it["img"] else round(rnd.uniform(0, max(0.0, it["dur"] - need - 0.2)), 2)
        s["clip"] = {"id": it["id"], "path": it["path"], "name": it["name"], "in": ss, "cx": 0.5, "speed": 1.0}
        fx = s.setdefault("fx", [])
        if it["img"] and "zoomin" not in fx and "zoomout" not in fx:
            fx.append("zoomin")


def new_project(vid, name, product=None):
    c = comps()[vid]
    product = product if product in studio_paths.PRODUCTS else studio_paths.DEFAULT_PRODUCT
    slots = []
    for s in c["slots"]:
        txt = s["text"].split(" | ")[0].replace(" / ", " ") if s["text"] else ""
        slots.append({"a": s["a"], "b": s["b"], "type": s["type"], "text_comp": s["text"], "clip": None, "fx": [], "layers": [], "ct": s["i"],
                      "texts": [text_styles.auto({"text": txt, "t0": 0, "t1": None}, len(slots), len(c["slots"]))] if txt else []})
    lines = [{"a": l["a"], "b": l["b"], "text_comp": l["text"], "text": l["text"]} for l in c["lines"]] if c.get("lang") == "es" else \
            [{"a": l["a"], "b": l["b"], "text_comp": l["text"], "text": ""} for l in c["lines"]]
    lang = c.get("lang") if c.get("lang") in ("vi", "en", "es") else "es"
    p = {"name": name, "comp": vid, "product": product, "voice": voice_library.default_voice_for(lang), "rate": "+0%", "music": {"path": "", "vol": 0.2}, "whoosh": False, "slots": slots, "lines": lines}
    auto_fill(p, seed=hash(name) & 0xFFFF)
    return p


# ---------------------------------------------------------------- http
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    _cors_origin = None

    def _is_ads_cors(self):
        p = urllib.parse.urlparse(self.path).path
        return self.client_address[0] in ("127.0.0.1", "::1") and (p in ("/api/ads/links-lite", "/api/ads/token-import") or p.startswith("/api/ads/retention/"))

    def _cors(self):   # headers that let the hosted UI (company domain) read answers from this local agent
        if self._cors_origin == "*":
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            return
        for k, v in web_access.cors_headers(self._cors_origin).items():
            self.send_header(k, v)

    def _guard(self):
        """Reject requests from unknown websites / wrong Host / missing pairing token (see web_access.py)."""
        if self._is_ads_cors():
            self._cors_origin = "*"
            return True
        ok, status, msg, origin = web_access.check(self.headers, self.command, self.path, PORT)
        self._cors_origin = origin
        if not ok:
            self.close_connection = True
            self._json({"error": msg}, status)
        return ok

    def do_OPTIONS(self):
        if self._is_ads_cors():
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        ok, status, msg, origin = web_access.check(self.headers, "OPTIONS", self.path, PORT)
        self.send_response(204 if ok and origin else (403 if not ok else 204))
        if ok:
            for k, v in web_access.preflight_headers(origin, self.headers.get("Access-Control-Request-Headers")).items():
                self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _bytes(self, code, data, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._bytes(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _file(self, path, ctype=None):
        if not path or not os.path.isfile(path):
            return self._bytes(404, b"not found", "text/plain")
        ctype = ctype or mimetypes.guess_type(path)[0] or "application/octet-stream"
        size = os.path.getsize(path)
        rng = self.headers.get("Range")
        start, end, code = 0, size - 1, 200
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else 0
            end = min(int(b), size - 1) if b else size - 1
            code = 206
        length = end - start + 1
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        # mã giao diện phải tải mới mỗi lần, để vừa cập nhật xong không bao giờ bị cache cũ trên Chrome/Safari
        self.send_header("Cache-Control", "no-store" if str(path).lower().endswith((".html", ".js", ".css")) else "max-age=60")
        self._cors()
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(262144, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def _license_gate(self, path, is_post=False):
        if not license_guard.is_locked(HERE):
            return True
        allow_exact = {
            "/api/app/session", "/api/app/session/recheck",
            "/api/app/license", "/api/app/version",
            "/favicon.ico",
        }
        if path in allow_exact or path.startswith("/ui-assets/"):
            return True
        if not is_post and not path.startswith("/api/"):
            self._bytes(403, license_guard.render_lock_page(HERE), "text/html; charset=utf-8")
            return False
        st = license_guard.status(HERE)
        self._json({
            "ok": False,
            "locked": True,
            "code": st.get("code") or "APP_LOCKDOWN",
            "error": st.get("message") or "HV Studio đã tạm ngừng cấp phép sử dụng.",
        }, 403)
        return False

    def do_GET(self):
        if not self._guard():
            return
        u = urllib.parse.urlparse(self.path)
        p, q = u.path, urllib.parse.parse_qs(u.query)
        if not self._license_gate(p, is_post=False):
            return
        try:
            if p == "/api/agent":   # hosted UI asks: is the agent here, which version, is this browser paired?
                return self._json({**web_access.info(self.headers, PORT), "dir": HERE, "build": CODE_STAMP})
            if p == "/" and "project" not in q:   # simple mode is the front door; the full editor stays at /pro (and for ?project= links)
                return self._file(os.path.join(HERE, "easy.html"), "text/html; charset=utf-8")
            if p in ("/", "/index.html", "/pro"):
                return self._file(os.path.join(HERE, "index.html"), "text/html; charset=utf-8")
            if p in ("/easy.js", "/easy.css", "/pro.css", "/studio-voice.js", "/studio-pro-ux.js", "/studio-inspector.js"):
                return self._file(os.path.join(HERE, p[1:]), ("text/css" if p.endswith(".css") else "application/javascript") + "; charset=utf-8")
            if p.startswith("/api/easy/"):
                try:
                    return self._json(easy.get(p, q))
                except project_manager.ProjectError as e:
                    return self._json({"error": str(e)}, e.status)
            if p.lower().rstrip("/") in ("/kho-sang-tao", "/spy"):   # "/spy": địa chỉ cũ, giữ cho dấu trang đã lưu
                return self._file(os.path.join(HERE, "spy.html"), "text/html; charset=utf-8")
            if p == "/api/features":
                return self._json({"ads": HAS_ADS_SUITE})
            if p.lower().rstrip("/") == "/ads":
                if not HAS_ADS_SUITE:
                    return self._bytes(404, b"not found", "text/plain")
                return self._file(os.path.join(HERE, "ads.html"), "text/html; charset=utf-8")
            if p == "/api/ads/dashboard":
                if not HAS_ADS_SUITE:
                    return self._json({"ok": False, "error": "Chưa kích hoạt."}, 404)
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                try:
                    preset = (q.get("preset") or ["today"])[0]
                    active_only = (q.get("active_only") or ["1"])[0] != "0"
                    reset = (q.get("reset") or ["0"])[0] == "1"
                    return self._json(ads_monitor.fetch_dashboard(preset, active_only=active_only, reset=reset))
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)}, 400)
            if p == "/api/ads/manifests":
                if not HAS_ADS_SUITE:
                    return self._json({"ok": False, "error": "Chưa kích hoạt."}, 404)
                return self._json({"ok": True, "items": src_ranking.list_manifests(include_projects=True)})
            if p == "/api/ads/links-lite":
                if not HAS_ADS_SUITE:
                    return self._json({"ok": False, "error": "Chưa kích hoạt."}, 404)
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                return self._json({"ok": True, "items": src_ranking.links_lite()})
            if p.startswith("/api/ads/retention/"):
                if not HAS_ADS_SUITE:
                    return self._json({"ok": False, "error": "Chưa kích hoạt."}, 404)
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                ad_id = urllib.parse.unquote(p.split("/api/ads/retention/", 1)[1]).strip("/")
                try:
                    reset = (q.get("reset") or ["0"])[0] == "1"
                    return self._json(ads_monitor.fetch_ad_retention(ad_id, reset=reset))
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)}, 400)
            if p == "/api/src-rankings":
                if not HAS_ADS_SUITE:
                    return self._json({"ok": False, "items": {}}, 404)
                return self._json({"ok": True, **src_ranking.load_rankings()})
            if p in ("/spy.css", "/spy.js", "/spy-data.js"):
                mime = "text/css" if p.endswith(".css") else "application/javascript"
                return self._file(os.path.join(HERE, p[1:]), mime + "; charset=utf-8")
            if p.lower().rstrip("/") == "/huong-dan":
                return self._file(os.path.join(HERE, "huong-dan.html"), "text/html; charset=utf-8")
            if p.lower().rstrip("/") == "/tach":   # mục TÁCH: tách nền / tách chữ (text_erase.py)
                return self._file(os.path.join(HERE, "tach.html"), "text/html; charset=utf-8")
            if p == "/tach.js":
                return self._file(os.path.join(HERE, "tach.js"), "application/javascript; charset=utf-8")
            if p == "/api/spy/prompt":
                word = lambda key, default="": (q.get(key) or [default])[0]
                try:
                    return self._json({"prompt": ai_prompts.search_prompt(word("q"), word("source", "meta"), word("country", "ALL"), word("count", "10"),
                                                                          studio_paths.ROOT, DATA, PORT)})
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
            if p == "/api/spy/catalog":
                return self._json(spy_catalog.public_catalog(DATA))
            if p == "/api/spy/tests":
                return self._json(spy_clone.tests(DATA))
            if p.startswith("/spy-media/"):
                try:
                    path = spy_catalog.media_path(DATA, urllib.parse.unquote(p[len("/spy-media/"):]))
                except ValueError:
                    return self._bytes(404, b"not found", "text/plain")
                return self._file(path)
            if p == "/api/competitors":
                return self._json(comps())
            if p == "/api/products":
                return self._json({"products": studio_paths.products_public(), "default": studio_paths.DEFAULT_PRODUCT,
                                   "setup": studio_paths.SETUP_NEEDED, "root": str(studio_paths.ROOT)})
            if p == "/api/cats":
                cnt = {}
                pid = product_arg(q)
                for i in load_lib():
                    if in_product(i, pid):
                        cnt[i["cat"]] = cnt.get(i["cat"], 0) + 1
                return self._json(cnt)
            if p == "/api/library":
                cats = [c for c in (q.get("cat", [""])[0]).split(",") if c]
                s = (q.get("q", [""])[0]).lower()
                kind = q.get("kind", [""])[0]
                tag = q.get("tag", [""])[0]
                custom_cat = q.get("customCat", [""])[0]
                off, lim = int(q.get("off", ["0"])[0]), int(q.get("limit", ["60"])[0])
                pid = product_arg(q)
                items = [i for i in load_lib() if in_product(i, pid) and (not cats or i["cat"] in cats) and (not s or s in (i["rel"]+" "+i["name"]+" "+" ".join(i.get("tags", []))).lower())
                         and (not kind or (kind == "img") == i["img"])
                         and (not custom_cat or any(str(v).lower() == custom_cat.lower() for v in i.get("tags", [])))
                         and (not tag or str(i.get("source", "")).lower() == tag.lower()
                              or (tag.lower() == "muse" and i["cat"] == "ai" and not i.get("source")
                                  and re.match(r"^media-generation-clone-[0-9a-f]{8}-", i["name"], re.I)))]
                perf_map = src_ranking.get_perf_map() if (HAS_ADS_SUITE and src_ranking is not None) else {}
                sort_mode = (q.get("sort", [""])[0] or "").lower()
                if "ids" in q:
                    requested = q["ids"][0].split(",")[:30]
                    order = {key: index for index, key in enumerate(requested)}
                    items = [item for item in items if item["id"] in order]
                    items.sort(key=lambda item: order[item["id"]])
                elif HAS_ADS_SUITE and sort_mode == "score":
                    items.sort(key=lambda i: (-(perf_map.get(i["id"], {}).get("score", -1) if perf_map.get(i["id"], {}).get("grade", "NEW") != "NEW" else -1), i["rel"]))
                elif HAS_ADS_SUITE and sort_mode == "drop":
                    items.sort(key=lambda i: (perf_map.get(i["id"], {}).get("avg_drop_per_sec", 999) if perf_map.get(i["id"], {}).get("used_count", 0) > 0 else 999, i["rel"]))
                elif HAS_ADS_SUITE and sort_mode == "new":
                    items.sort(key=lambda i: (0 if perf_map.get(i["id"], {}).get("grade", "NEW") == "NEW" else 1, i["rel"]))
                elif HAS_ADS_SUITE and sort_mode == "used":
                    items.sort(key=lambda i: (-perf_map.get(i["id"], {}).get("used_count", 0), i["rel"]))
                else:
                    items.sort(key=lambda i: i["rel"])
                if HAS_ADS_SUITE:
                    page_items = [{**it, "perf": perf_map.get(it["id"]) or {"score": 55.0, "grade": "NEW", "used_count": 0, "avg_drop_per_sec": 0.0, "hook_3s_avg": None, "ctr_avg": 0.0, "best_zone": None, "zone_scores": {}, "blacklist": False, "note": ""}} for it in items[off:off + lim]]
                else:
                    page_items = list(items[off:off + lim])
                return self._json({"total": len(items), "items": page_items, "tag": tag, "sort": sort_mode})
            if p == "/studio-schema.js":   # CATS / TYPES / TYPE_CATS for the UI, generated from categories.py
                return self._bytes(200, categories.schema_js().encode("utf-8"), "application/javascript; charset=utf-8")
            if p == "/studio-voice-rhythm.js":
                return self._file(os.path.join(HERE, "studio-voice-rhythm.js"), "application/javascript; charset=utf-8")
            if p == "/studio-sources.js":
                return self._file(os.path.join(HERE, "studio-sources.js"), "application/javascript; charset=utf-8")
            if p == "/api/library/tags":
                pid = product_arg(q)
                return self._json(sorted({str(v) for i in load_lib() if in_product(i, pid) for v in i.get("tags", [])}))
            if p == "/api/item":
                load_lib()
                it = _lib.get("by_id", {}).get(q["id"][0])
                return self._json(it or {}, 200 if it else 404)
            if p == "/api/film":
                load_lib()
                it = _lib.get("by_id", {}).get(q["id"][0])
                return self._json(filmstrip(it, int(q.get("n", ["10"])[0])) if it else [])
            if p == "/api/fxpresets":   # user-saved EFFECT presets (keyframes relative to the first key)
                return self._json(fx_presets())
            if p == "/api/lastprev":   # latest full preview render of this project (so Play works right after opening it)
                safe = re.sub(r"[^A-Za-z0-9_\-]", "_", q["name"][0])
                rx = re.compile("^" + re.escape(safe) + r"_\d{6}_preview\.mp4$")
                fs = sorted((os.path.getmtime(os.path.join(OUT, f)), f) for f in os.listdir(OUT) if rx.match(f))
                if not fs:
                    return self._json({})
                pj = os.path.join(PROJ, re.sub(r"[^\w\-]", "_", q["name"][0]) + ".json")
                return self._json({"url": "/out/" + fs[-1][1], "time": time.strftime("%H:%M:%S", time.localtime(fs[-1][0])),
                                   "stale": os.path.exists(pj) and os.path.getmtime(pj) > fs[-1][0] + 1})
            if p == "/api/project-list":
                return self._json(project_manager.projects(PROJ, OUT))
            if p == "/api/project-folders":
                pid = (q.get("product") or [studio_paths.DEFAULT_PRODUCT])[0]
                return self._json({"product": pid, "folders": project_manager.folders_for(pid, PROJ, DATA)})
            if p == "/api/project-trash":
                return self._json(project_manager.trash_items(DATA))
            if p == "/api/project-renders":
                return self._json(project_manager.render_files(None if q.get("all") == ["1"] else project_manager.name_key(q["name"][0]), OUT))
            if p == "/studio-projects.js":
                return self._file(os.path.join(HERE, "studio-projects.js"), "application/javascript; charset=utf-8")
            if p == "/studio-workspace.js":
                return self._file(os.path.join(HERE, "studio-workspace.js"), "application/javascript; charset=utf-8")
            if p == "/studio-director.js":
                return self._file(os.path.join(HERE, "studio-director.js"), "application/javascript; charset=utf-8")
            if p == "/studio-app-settings.js":
                return self._file(os.path.join(HERE, "studio-app-settings.js"), "application/javascript; charset=utf-8")
            if p == "/studio-folder-picker.js":
                return self._file(os.path.join(HERE, "studio-folder-picker.js"), "application/javascript; charset=utf-8")
            if p == "/studio-ai-scene.js":
                return self._file(os.path.join(HERE, "studio-ai-scene.js"), "application/javascript; charset=utf-8")
            if p == "/studio-muse-setup.js":
                return self._file(os.path.join(HERE, "studio-muse-setup.js"), "application/javascript; charset=utf-8")
            if p == "/ui-assets/support-avatar.png":
                return self._file(os.path.join(HERE, "assets", "support-avatar.png"), "image/png")
            if p == "/ui-assets/hv-icon.png":
                return self._file(os.path.join(HERE, "assets", "hv-icon.png"), "image/png")
            if p in ("/favicon.ico", "/ui-assets/hv-icon.ico"):
                return self._file(os.path.join(HERE, "assets", "hv-icon.ico"), "image/x-icon")
            if p.startswith("/26flow/"):
                root = Path(HERE) / "vendor" / "26flow"
                file = (root / urllib.parse.unquote(p[len("/26flow/"):])).resolve()
                if not file.is_relative_to(root.resolve()) or not file.is_file():
                    return self._bytes(404, b"not found", "text/plain")
                return self._file(str(file), mimetypes.guess_type(str(file))[0] or "text/plain")
            if p == "/api/projects":
                items = sorted((os.path.getmtime(os.path.join(PROJ, f)), f[:-5]) for f in os.listdir(PROJ) if f.endswith(".json") and not f.startswith("._"))
                names = [name for _, name in reversed(items)]
                if q.get("product"):   # only the projects of the chosen product
                    pid = product_arg(q)
                    names = [n for n in names if project_product(n) == pid]
                return self._json(names)
            if p == "/api/project":
                fp = os.path.join(PROJ, re.sub(r"[^\w\-]", "_", q["name"][0]) + ".json")
                if not os.path.exists(fp):
                    return self._json({}, 404)
                with open(fp, encoding="utf-8") as stream:
                    project = original_audio.migrate(json.load(stream), SPY)
                project.setdefault("product", studio_paths.DEFAULT_PRODUCT)   # projects made before products existed
                return self._json(studio_paths.remap_tree(project))
            if p == "/api/speech-subtitles":
                name = re.sub(r"[^\w\-]", "_", q.get("name", [""])[0])
                path = os.path.join(PROJ, name + ".json")
                if not os.path.isfile(path):
                    return self._json({"error": "Không tìm thấy dự án."}, 404)
                with open(path, encoding="utf-8") as stream:
                    cues = speech_cues(json.load(stream))
                if not cues:
                    return self._json({"error": "Chưa có phụ đề khớp với lời đọc hiện tại."}, 404)
                webvtt = q.get("format", ["vtt"])[0] == "vtt"
                data = subtitle_document(cues, webvtt).encode("utf-8")
                headers = None if webvtt else {"Content-Disposition": 'attachment; filename="loi-doc-es.srt"'}
                return self._bytes(200, data, "text/vtt; charset=utf-8" if webvtt else "application/x-subrip; charset=utf-8", headers)
            if p.startswith("/sound-preview/"):
                name = p.removeprefix("/sound-preview/")
                if not re.fullmatch(r"[0-9a-f]{64}\.wav", name):
                    return self._json({"error": "Invalid preview"}, 404)
                return self._file(os.path.join(DATA, "sound_previews", name), "audio/wav")
            if p == "/api/sounds":
                return self._json([{k: v for k, v in item.items() if k != "path"} for item in sound_library.catalog()])
            if p.startswith("/sound/") or p == "/api/sound-info":
                key = os.path.basename(p) if p.startswith("/sound/") else q.get("id", [""])[0]
                item = next((x for x in sound_library.catalog() if x["id"] == key), None)
                if not item:
                    return self._json({"error": "Không tìm thấy âm thanh"}, 404)
                return self._file(item["path"]) if p.startswith("/sound/") else self._json(sound_library.inspect(item["path"]))
            if p == "/studio-audio.js":
                return self._file(os.path.join(HERE, "studio-audio.js"), "application/javascript; charset=utf-8")
            if p == "/api/music":
                res = []
                for dp, _, fns in os.walk(os.path.join(SND, "BGM")):
                    for fn in fns:
                        if fn.lower().endswith((".mp3", ".wav")):
                            res.append({"name": os.path.relpath(os.path.join(dp, fn), os.path.join(SND, "BGM")), "path": os.path.join(dp, fn)})
                return self._json(res)
            if p == "/api/job":
                return self._json(JOBS.get(q["id"][0], {}))
            if p == "/api/voices":
                return self._json(voice_library.catalog())
            if p.startswith("/voice-sample/"):
                filename = p.removeprefix("/voice-sample/")
                if not re.fullmatch(r"[0-9a-f]{32}\.(wav|mp3)", filename):
                    return self._json({"error": "Mẫu giọng không hợp lệ."}, 404)
                return self._file(os.path.join(TTS, filename), "audio/wav" if filename.endswith(".wav") else "audio/mpeg")
            if p.startswith("/thumb/"):
                base = os.path.basename(p)
                tpath = os.path.join(THUMBS, base)
                if not os.path.isfile(tpath) and src_ranking is not None and base.lower().endswith(".jpg"):
                    cid = base[:-4]
                    p_hint = (q.get("path") or [""])[0]
                    o_hint = (q.get("out") or [""])[0]
                    try:
                        t_sec = float((q.get("t") or ["0.5"])[0])
                    except ValueError:
                        t_sec = 0.5
                    found = src_ranking.resolve_and_ensure_thumb(cid, path_hint=p_hint, seek=t_sec, out_hint=o_hint)
                    if found and os.path.isfile(str(found)):
                        tpath = str(found)
                return self._file(tpath, "image/jpeg")
            if p.startswith("/cthumb/"):
                return self._file(os.path.join(CTHUMBS, os.path.basename(p)), "image/jpeg")
            if p.startswith("/film/"):
                return self._file(os.path.join(FILM, os.path.basename(p)), "image/jpeg")
            if p.startswith("/comp/"):
                cid = os.path.basename(p)[:-4]
                tpl = os.path.join(DATA, "templates", cid + ".mp4")  # own videos registered as templates (e.g. the running ad)
                return self._file(tpl if os.path.isfile(tpl) else os.fspath(studio_paths.ref_video(SPY, cid)), "video/mp4")
            if p.startswith("/erase/"):   # video trước / sau của mục "Xóa chữ"
                parts = p.split("/")
                found = text_erase.video(parts[2], parts[3]) if len(parts) == 4 else ""
                return self._file(found, mimetypes.guess_type(found)[0] or "video/mp4")
            if p.startswith("/lipsync-file/"):   # video trước / sau của mục "Khớp khẩu hình"
                parts = p.split("/")
                found = lipsync_runtime.job_file(parts[2], parts[3]) if len(parts) == 4 else ""
                return self._file(found, "video/mp4") if found else self._bytes(404, b"not found", "text/plain")
            if p.startswith(("/media/", "/talker-preview/")):
                load_lib()
                it = _lib.get("by_id", {}).get(os.path.basename(p).split(".")[0])
                media_path = it["path"] if it else ""
                if not media_path and q.get("path"):
                    cand = studio_paths.remap((q.get("path") or [""])[0])
                    if cand and os.path.isfile(cand) and (studio_paths.product_of(cand) or Path(cand).resolve().is_relative_to(Path(ROOT).resolve())):
                        media_path = cand
                if media_path and p.startswith("/talker-preview/"):
                    decoder = alpha_decoder(media_path)
                    if not decoder:
                        return self._json({"error": "Video người nói chưa có lớp nền trong suốt."}, 422)
                    preview = talker_preview.packed_video(media_path, decoder, enc_args("preview"), Path(BUILD) / "talker-preview")
                    return self._file(preview, "video/mp4")
                return self._file(media_path) if media_path else self._bytes(404, b"", "text/plain")
            if p.startswith("/out/"):
                return self._file(project_manager.output_file(os.path.basename(p), OUT), "image/jpeg" if p.lower().endswith(".jpg") else "video/mp4")
            if p == "/api/fs/list":
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                try:
                    return self._json(app_manager.list_directory((q.get("path") or [""])[0]))
                except Exception as error:
                    return self._json({"ok": False, "error": str(error)}, 400)
            if p == "/api/app/settings":
                return self._json(app_manager.settings())
            if p == "/api/app/version":
                return self._json(app_manager.version_info())
            if p == "/api/app/autostart":
                return self._json(autostart.state())
            if p == "/api/app/update/status":
                return self._json(app_manager.update_status())
            if p == "/api/app/license":
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                return self._json(app_manager.license_status())
            if p == "/api/app/session":
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                return self._json(license_guard.status(HERE))
            if p == "/api/muse/product":
                return self._json(muse_setup.context((q.get("product") or [studio_paths.DEFAULT_PRODUCT])[0]))
            if p == "/api/muse/assets":
                pid = (q.get("product") or [studio_paths.DEFAULT_PRODUCT])[0]
                options = []
                for item in muse_setup.library():
                    try:
                        muse_setup.asset(pid, item["id"])
                        options.append({"id":item["id"],"name":item["name"],"cat":item.get("cat"),"thumb":"/thumb/"+item["id"]+".jpg"})
                    except (ValueError, KeyError, OSError):pass
                options.sort(key=lambda x:(x["cat"]!="product",x["name"]))
                return self._json(options[:150])
            if p == "/api/muse/browser/status":
                return self._json(muse_browser.status_summary(check_ip=(q.get("check_ip", ["0"])[0] == "1")))
            if p == "/api/lipsync/status":
                return self._json(lipsync_runtime.status())
            if p == "/api/lipsync/job":
                return self._json(lipsync_runtime.get_job((q.get("id") or [""])[0]))
            if p == "/api/muse/setup/status":
                return self._json(muse_setup.setup_status(q["id"][0],agent_api.token()))
            if p == "/api/ai/flow":
                return self._json(flow_workspace.get_flow(q["project"][0],q.get("scope",["all"])[0]))
            if p == "/api/agent/status":  # UI-only (127.0.0.1): connection panel for the muse agent
                return self._json(agent_api.status())
            if p.startswith("/api/ai/"):
                return self._json(ai_scene.handle_get(p, q))
            if p.startswith("/sframe/"):
                return self._file(os.path.join(ai_scene.SFRAMES, os.path.basename(p)), "image/jpeg")
        except Exception as e:  # noqa
            return self._json({"error": str(e)}, 500)
        return self._bytes(404, b"not found", "text/plain")

    def do_POST(self):
        if not self._guard():
            return
        if not self._license_gate(self.path.split("?")[0], is_post=True):
            return
        n = int(self.headers.get("Content-Length", "0"))
        if self.path == "/api/sounds/import" and n > 30 * 1024 * 1024:
            self.close_connection = True
            return self._json({"error": "Tối đa 30 MB mỗi file âm thanh"}, 413)
        if self.path == "/api/easy/ref-import":   # người dùng thêm video mẫu của mình
            try:
                if not 0 < n <= source_import.LIMIT:
                    raise ValueError("Video tối đa 500 MB.")
                name = Path(urllib.parse.unquote(self.headers.get("X-Filename", ""))).name
                if Path(name).suffix.lower() not in source_import.index_library.VID:
                    raise ValueError("Chọn một file video (MP4, MOV…).")
                with tempfile.TemporaryDirectory(prefix="clone-upload-") as folder:
                    upload = Path(folder) / ("upload" + Path(name).suffix.lower())
                    with open(upload, "wb") as target:
                        left = n
                        while left:
                            chunk = self.rfile.read(min(1024 * 1024, left))
                            if not chunk:
                                raise ValueError("File tải lên chưa đầy đủ.")
                            target.write(chunk)
                            left -= len(chunk)
                    return self._json(easy.add_sample(upload, Path(name).stem))
            except Exception as e:
                self.close_connection = True
                return self._json({"error": str(e)}, 400)
        if self.path.split("?")[0] == "/api/easy/erase-upload":   # video/ảnh cần tách chữ hoặc tách nền
            try:
                return self._json(text_erase.add(self.rfile, n, self.headers.get("X-Filename", ""),
                                                 self.headers.get("X-Kind", "text"), easy._product(self.headers.get("X-Product", "")),
                                                 self.headers.get("X-Keep", "")))
            except Exception as e:
                self.close_connection = True
                return self._json({"error": str(e)}, 400)
        if self.path == "/api/lipsync/upload":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                if not 0 < n <= 500 * 1024 * 1024:
                    raise ValueError("File tải lên tối đa 500 MB.")
                fname = urllib.parse.unquote(self.headers.get("X-Filename", "upload.bin"))
                role = (self.headers.get("X-Role", "video") or "video").strip().lower()
                return self._json(lipsync_runtime.save_upload(self.rfile.read(n), fname, role))
            except Exception as e:
                self.close_connection = True
                return self._json({"error": str(e)}, 400)
        if self.path == "/api/voices/clone":
            try:
                if not 0 < n <= 150 * 1024 * 1024:
                    raise ValueError("File mẫu giọng tối đa 150 MB.")
                fname = urllib.parse.unquote(self.headers.get("X-Filename", "sample.wav"))
                vname = urllib.parse.unquote(self.headers.get("X-Voice-Name", ""))
                start = float(self.headers.get("X-Start", "0") or 0)
                dur = float(self.headers.get("X-Duration", "10") or 10)
                return self._json(voice_library.add_custom_voice(self.rfile.read(n), fname, vname, start=start, duration=dur))
            except Exception as e:
                self.close_connection = True
                return self._json({"error": str(e)}, 400)
        if self.path == "/api/library/import":
            try:
                item = source_import.receive(self.rfile, n, self.headers)
                _lib["mtime"] = 0
                return self._json(item)
            except Exception as e:
                self.close_connection = True
                return self._json({"error": str(e)}, 400)
        raw = self.rfile.read(n)
        if self.path.startswith("/api/ext/"):
            obj, code = ext_link.handle(self.path, raw, self.headers, self.client_address[0])
            return self._json(obj, code)
        if self.path == "/api/lipsync/install":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                return self._json(lipsync_runtime.start_install(force=bool(body.get("force"))))
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/lipsync/send-to-bg":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                out_file = lipsync_runtime.job_file(body.get("id", ""), "out")
                if not out_file or not os.path.isfile(out_file):
                    raise ValueError("Chưa có video kết quả để đẩy sang Tách nền.")
                size = os.path.getsize(out_file)
                with open(out_file, "rb") as fp:
                    queued = text_erase.add(fp, size, os.path.basename(out_file), "bg", easy._product(str(body.get("product") or "")), "1")
                return self._json({"ok": True, "erase_job": queued})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/lipsync/keep":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                jid = str(body.get("id") or "")
                out_file = lipsync_runtime.job_file(jid, "out")
                if not out_file or not os.path.isfile(out_file):
                    raise ValueError("Không tìm thấy file kết quả Lip-sync.")
                pid = easy._product(str(body.get("product") or ""))
                dst_dir = Path(studio_paths.PRODUCTS[pid]["sources"]) / "OUTPUTS" / "LIPSYNC"
                dst_dir.mkdir(parents=True, exist_ok=True)
                dst = dst_dir / os.path.basename(out_file)
                shutil.copy2(out_file, dst)
                if jid in lipsync_runtime.JOBS:
                    lipsync_runtime.JOBS[jid]["kept"] = True
                    lipsync_runtime.JOBS[jid]["kept_path"] = str(dst)
                _lib["mtime"] = 0
                return self._json({"ok": True, "path": str(dst)})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/lipsync/open":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                out_file = lipsync_runtime.job_file(body.get("id", ""), "out")
                folder = os.path.dirname(out_file) if out_file else str(lipsync_runtime.HERE / "out" / "lipsync")
                os.makedirs(folder, exist_ok=True)
                if os.name == "nt":
                    os.startfile(folder)
                else:
                    subprocess.Popen(["open", folder])
                return self._json({"ok": True, "folder": folder})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/lipsync/unload":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            lipsync_runtime.close_worker()
            return self._json({"ok": True, "warm": False})
        if self.path == "/api/lipsync":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                if body.get("async"):
                    return self._json(lipsync_runtime.start_job(body))
                res = lipsync_runtime.run_sync(
                    body.get("video") or body.get("video_mp4") or "",
                    body.get("audio") or body.get("audio_wav") or "",
                    body.get("out") or body.get("out_mp4") or "",
                    model=str(body.get("model", "1.5")),
                    steps=int(body.get("steps", 20)),
                    guidance=float(body.get("guidance", 1.5)),
                    seed=int(body.get("seed", 1247)),
                    deepcache=bool(body.get("deepcache", True)),
                    start_sec=float(body["start_sec"]) if body.get("start_sec") is not None else None,
                    duration_sec=float(body["duration_sec"]) if body.get("duration_sec") is not None else None,
                )
                return self._json(res)
            except ValueError as error:
                return self._json({"ok": False, "error": str(error)}, 400)
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 500)
        if self.path in ("/api/muse/browser/config", "/api/muse/browser/check-ip", "/api/muse/browser/launch", "/api/muse/bridge"):
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                if self.path == "/api/muse/browser/config":
                    return self._json({"ok": True, "config": muse_browser.save_config(body)})
                if self.path == "/api/muse/browser/check-ip":
                    return self._json(muse_browser.verify_ip_guard(force=True))
                if self.path == "/api/muse/browser/launch":
                    return self._json(muse_browser.launch_muse_chrome(body.get("url")))
                if self.path == "/api/muse/bridge":
                    res = muse_browser.bridge_op(body.get("op", ""), body.get("args") or {})
                    return self._json({"ok": True, "r": res})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if (self.path.startswith("/api/ads/") or self.path.startswith("/api/src-rankings") or self.path == "/api/render-manifests/approve") and not HAS_ADS_SUITE:
            return self._json({"ok": False, "error": "Chưa kích hoạt."}, 404)
        if self.path == "/api/ads/config":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                return self._json({"ok": True, "config": ads_monitor.save_config(body)})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/ads/token-import":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                return self._json(ads_monitor.import_token(body.get("token", "")))
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/render-manifests/approve":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                m = src_ranking.approve_render_manifest(
                    render_id=body.get("render_id", ""),
                    output_file=body.get("output_file", ""),
                    project_name=body.get("project_name", ""),
                )
                return self._json({"ok": True, "manifest": m})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/ads/auto-match":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                load_lib()
                scan = src_ranking.scan_final_ads(auto_detect=True)
                res = ads_monitor.auto_match_ads(lib_by_id=_lib.get("by_id") or {})
                res["scanned_finals"] = len(scan["items"])
                res["created_manifests"] = scan["created"]
                res["final_ads_dir"] = scan["root"]
                return self._json(res)
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/ads/open-final-dir":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                d = studio_paths.final_ads_dir(create=True)
                open_path(os.fspath(d))
                return self._json({"ok": True, "path": os.fspath(d)})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/ads/link":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                entry = src_ranking.link_ad(
                    ad_id=body.get("ad_id", ""), render_id=body.get("render_id", ""),
                    video_id=body.get("video_id", ""), page_id=body.get("page_id", ""),
                    campaign_id=body.get("campaign_id", ""), ad_name=body.get("ad_name", ""),
                    project_name=body.get("project_name", ""),
                )
                return self._json({"ok": True, "link": entry})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/ads/retention/import" or (self.path.startswith("/api/ads/retention/") and self.path.endswith("/import")):
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                path_ad_id = ""
                if self.path != "/api/ads/retention/import":
                    path_ad_id = urllib.parse.unquote(self.path[len("/api/ads/retention/"):-len("/import")]).strip("/")
                load_lib()
                res = src_ranking.import_ad_retention(
                    ad_id=path_ad_id or body.get("ad_id", ""),
                    video_id=body.get("video_id", ""),
                    points=body.get("points") if "points" in body else body.get("curve"),
                    duration=float(body.get("duration") or 0),
                    source=body.get("source") or "meta_business_suite_1s",
                    lib_by_id=_lib.get("by_id") or {},
                )
                return self._json(res)
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/src-rankings/sync":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                load_lib()
                return self._json(ads_monitor.sync_all_linked_ads(lib_by_id=_lib.get("by_id") or {}))
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path.startswith("/api/src-rankings/") and self.path.endswith("/flag"):
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                cid = urllib.parse.unquote(self.path[len("/api/src-rankings/"):-len("/flag")]).strip("/")
                body = json.loads(raw or b"{}")
                item = src_ranking.set_clip_flag(cid, blacklist=body.get("blacklist"), note=body.get("note"))
                return self._json({"ok": True, "item": item})
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path in ("/api/muse/product", "/api/muse/setup/prompt", "/api/ai/flow/save", "/api/ai/flow/publish"):
            try:
                if n > 128*1024*1024:raise ValueError("Flow tối đa 128 MB.")   # flow nhúng nguyên ảnh bao bì (tới 8 ảnh, mỗi ảnh ~6 MB)
                body = json.loads(raw or b"{}")
                if self.path == "/api/muse/product":return self._json(muse_setup.save_profile(body))
                if self.path == "/api/muse/setup/prompt":
                    url = "http://"+agent_api.STATUS["ip"]+":"+str(agent_api.PORT) if agent_api.STATUS.get("ip") else None
                    return self._json(muse_setup.create_prompt(body["product_id"],body.get("project"),url,agent_api.token(),body.get("job_id")))
                if self.path == "/api/ai/flow/save":return self._json(flow_workspace.save_flow(body))
                if self.path == "/api/ai/flow/publish":return self._json(flow_workspace.publish(body))
            except (ValueError, KeyError) as error:return self._json({"error":str(error)},409)
        if self.path.startswith("/api/app/"):
            try:
                body = json.loads(raw or b"{}")
                if self.path == "/api/app/update/check":
                    return self._json(app_manager.check_update())
                if self.path == "/api/app/update/apply":
                    if ACTIVE_RENDER and JOBS.get(ACTIVE_RENDER, {}).get("status") == "running":
                        return self._json({"error": "Đợi render xong trước khi cập nhật app."}, 409)
                    return self._json(app_manager.start_update(restart_app, PORT))
                if self.path == "/api/app/autostart":
                    try:
                        if "enabled" in body:
                            if not isinstance(body["enabled"], bool):
                                raise ValueError("Tùy chọn không hợp lệ.")
                            return self._json(autostart.set_enabled(body["enabled"], port=PORT))
                        if body.get("asked") is True:
                            autostart.mark_asked()
                        return self._json(autostart.state())
                    except (ValueError, OSError) as error:
                        return self._json({"error": str(error)}, 400)
                if self.path == "/api/app/settings":
                    if ACTIVE_RENDER and JOBS.get(ACTIVE_RENDER, {}).get("status") == "running":
                        return self._json({"error": "Đợi render xong trước khi đổi thư mục."}, 409)
                    return self._json(app_manager.save_settings(body))
                if self.path == "/api/app/restart":
                    if ACTIVE_RENDER and JOBS.get(ACTIVE_RENDER, {}).get("status") == "running":
                        return self._json({"error": "Đợi render xong trước khi khởi động lại."}, 409)
                    restart_app()
                    return self._json({"ok": True, "restarting": True})
                if self.path == "/api/app/license":
                    if self.client_address[0] not in ("127.0.0.1", "::1"):
                        return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                    res = app_manager.save_license(body.get("key", ""))
                    try:
                        license_guard.check_remote(HERE, timeout=8)
                    except Exception:
                        pass
                    return self._json(res)
                if self.path == "/api/app/session/recheck":
                    if self.client_address[0] not in ("127.0.0.1", "::1"):
                        return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                    return self._json(license_guard.check_remote(HERE, timeout=10))
                if self.path == "/api/app/folder":
                    return self._json({"path": app_manager.pick_folder(body.get("initial", ""))})
                return self._json({"error": "Không có thao tác này"}, 404)
            except app_manager.updater.LicenseRequired as error:
                return self._json({"error": str(error), "code": error.code, "needs_key": True}, 401)
            except ValueError as error:
                return self._json({"error": str(error)}, 400)
            except Exception as error:
                return self._json({"error": str(error)}, 500)
        if self.path == "/api/fs/mkdir":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
            try:
                body = json.loads(raw or b"{}")
                return self._json(app_manager.make_directory(body.get("parent", ""), body.get("name", "")))
            except Exception as error:
                return self._json({"ok": False, "error": str(error)}, 400)
        if self.path == "/api/spy/import-link":
            try:
                body = json.loads(raw)
                return self._json(spy_catalog.import_link(body.get("url", ""), DATA, body.get("known")))
            except (ValueError, KeyError, TypeError) as e:
                return self._json({"error": str(e)}, 400)
            except Exception as e:
                return self._json({"error": str(e)}, 500)
        if self.path == "/api/muse/extension-folder":
            try:
                folder = Path(HERE) / "muse-extension"
                if not (folder / "manifest.json").is_file():
                    return self._json({"error": "Thiếu tiện ích HV Studio · Muse. Cài lại bộ Studio đầy đủ."}, 404)
                if json.loads(raw).get("open") is True:
                    open_path(str(folder))
                return self._json({"path": str(folder)})
            except (ValueError, AttributeError, OSError) as error:
                return self._json({"error": str(error)}, 400)
        if self.path == "/api/spy/open-folder":
            try:
                path = spy_catalog.media_path(DATA, json.loads(raw)["file"])
                open_path(str(path.parent))
                return self._json({"ok": True})
            except (ValueError, KeyError, TypeError) as e:
                return self._json({"error": str(e)}, 400)
            except Exception as e:
                return self._json({"error": str(e)}, 500)
        if self.path == "/api/library/open-folder":
            try:
                load_lib()
                item = _lib.get("by_id", {}).get(json.loads(raw)["id"])
                if not item or not os.path.isfile(item["path"]):
                    raise ValueError("Không tìm thấy nguồn")
                open_path(os.path.dirname(item["path"]))
                return self._json({"ok": True})
            except Exception as e:
                return self._json({"error": str(e)}, 400)
        if self.path == "/api/sound-preview":
            try:
                return self._json({"url": sound_library.preview(json.loads(raw))})
            except Exception as e:
                return self._json({"error": str(e)}, 400)
        if self.path == "/api/sounds/import":
            try:
                return self._json(sound_library.import_sound(raw, urllib.parse.unquote(self.headers.get("X-Filename", "sound.wav"))))
            except Exception as e:
                return self._json({"error": str(e)}, 400)
        if self.path.startswith("/api/ai/"):
            try:
                return self._json(ai_scene.handle_post(self.path, raw, self.headers))
            except Exception as e:  # noqa
                return self._json({"error": str(e)}, 500)
        if self.path.startswith("/api/agent/"):
            try:
                b = json.loads(raw or b"{}")
                if self.path == "/api/agent/config":
                    agent_api.update_config(b)
                elif self.path == "/api/agent/detect":
                    peer = agent_api.find_peer(agent_api.cfg().get("device_name", "muse"))
                    if not peer or not peer["ip"]:
                        return self._json({"error": "Chưa thấy thiết bị tên 'muse' trong tailnet (chưa được duyệt hoặc chưa online)"})
                    agent_api.update_config({"allowed_ips": [peer["ip"]]})
                elif self.path == "/api/agent/check":
                    return self._json(agent_api.connection_check())
                elif self.path == "/api/agent/rotate":
                    agent_api.rotate_token()
                return self._json(agent_api.status())
            except Exception as e:  # noqa
                return self._json({"error": str(e)}, 500)
        body = json.loads(raw or b"{}")
        try:
            if self.path.startswith("/api/easy/"):
                try:
                    return self._json(easy.post(self.path, body))
                except project_manager.ProjectError as e:
                    return self._json({"error": str(e)}, e.status)
            if self.path == "/api/spy/clone":
                try:
                    created = spy_clone.create(body, DATA, PROJ, SPY, lambda vid, name: new_project(vid, name, body.get("product")))
                    if not created.get("reused"):
                        easy.prepare_spy(created["project"])   # cắt cảnh đúng nhịp mẫu + xem kỹ mẫu
                    return self._json(created)
                except project_manager.ProjectError as e:
                    return self._json({"error": str(e)}, e.status)
            if self.path.startswith("/api/project-manager/"):
                try:
                    return self._json(project_manager.handle_post(self.path, body, PROJ, OUT, DATA))
                except project_manager.ProjectError as e:
                    return self._json({"error": str(e)}, e.status)
            if self.path == "/api/audio/original":
                return self._json(original_audio.make_clip(body["project"], SPY))
            if self.path == "/api/voices/rhythm":
                project = body["project"]
                if not voice_library.has_voice(project.get("voice")):
                    return self._json({"error": "Chọn giọng trong thư viện."}, 400)
                return self._json(asyncio.run(voice_rhythm.plan(project, _tts)))
            if self.path == "/api/voices/download":
                return self._json(voice_library.start_download(body.get("model")))
            if self.path == "/api/voices/warmup":
                return self._json(voice_library.prewarm(body.get("voice") or body.get("engine")))
            if self.path == "/api/voices/clone-ref":
                cid = str(body.get("comp") or "").strip()
                if not cid or "/" in cid or "\\" in cid or ".." in cid:
                    return self._json({"error": "Chưa có video đối thủ để bóc giọng."}, 400)
                tpl = os.path.join(DATA, "templates", cid + ".mp4")
                ref = tpl if os.path.isfile(tpl) else os.fspath(studio_paths.ref_video(SPY, cid))
                if not os.path.isfile(ref):
                    return self._json({"error": "Không tìm thấy file video đối thủ."}, 404)
                label = str(body.get("name") or f"Đối thủ {cid[:6]}").strip()
                return self._json(voice_library.add_custom_voice_from_file(ref, label=label, start=body.get("start", 0), duration=body.get("duration", 10)))
            if self.path == "/api/music/youtube":
                url = str(body.get("url") or "").strip()
                if not re.match(r"^https?://", url, re.I):
                    return self._json({"error": "Dán link YouTube hợp lệ (bắt đầu bằng https://)."}, 400)
                yt_dir = Path(SND) / "BGM" / "YouTube"
                yt_dir.mkdir(parents=True, exist_ok=True)
                before = {p.name for p in yt_dir.glob("*")}
                cmd = [
                    sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-warnings",
                    "--max-filesize", "50m", "-x", "--audio-format", "mp3", "--audio-quality", "2",
                    "-o", str(yt_dir / "%(title).55s_%(id)s.%(ext)s"),
                    "--print", "after_move:filepath", "--", url,
                ]
                res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                     timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if res.returncode != 0:
                    err = (res.stderr.strip() or res.stdout.strip())[-350:]
                    return self._json({"error": "Không tải được nhạc YouTube: " + err}, 400)
                printed = [ln.strip() for ln in res.stdout.splitlines() if ln.strip() and os.path.isfile(ln.strip())]
                saved = printed[-1] if printed else next((str(p) for p in yt_dir.glob("*.mp3") if p.name not in before), "")
                if not saved or not os.path.isfile(saved):
                    return self._json({"error": "Tải xong nhưng không tìm thấy file MP3 đầu ra."}, 500)
                rel = os.path.relpath(saved, os.path.join(SND, "BGM"))
                return self._json({"ok": True, "path": saved, "name": rel})
            if self.path == "/api/voices/clone-delete":
                return self._json(voice_library.delete_custom_voice(body.get("id")))
            if self.path == "/api/voices/fal-config":
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return self._json({"error": "Chỉ nhận từ máy chạy HV Studio."}, 403)
                return self._json({"ok": True, "fal": voice_library.save_fal_key(body.get("key", ""))})
            if self.path == "/api/voices/folder":
                target = body.get("engine")
                folder = voice_library.engine_dir_for(target).parent if target in ("vieneu", "chatterbox") else voice_library.tools_root()
                folder.mkdir(parents=True, exist_ok=True)
                ai_prompts.show_folder(folder)
                return self._json({"ok": True, "path": str(folder)})
            if self.path == "/api/voices/sample":
                voice = body.get("voice")
                if not voice_library.has_voice(voice):
                    return self._json({"error": "Giọng này chưa có trong thư viện."}, 400)
                default_sample = voice_library.SAMPLES.get(voice_library.voice_lang(voice), voice_library.SAMPLE_TEXT)
                text = body.get("text") or default_sample
                if not isinstance(text, str) or not 0 < len(text.strip()) <= 5000:
                    return self._json({"error": "Mẫu nghe thử cần từ 1 đến 5000 ký tự."}, 400)
                path, = asyncio.run(_tts([{"text": text.strip()}], voice, body.get("rate", "+0%")))
                return self._json({"url": "/voice-sample/" + os.path.basename(path), "duration": probe_dur(path)})
            if self.path == "/api/project/new":
                project = new_project(body["comp"], body.get("name") or ("clone_" + body["comp"][:6]), body.get("product"))
                folder = project_manager.normalize_folder(body.get("folder"))
                if folder:
                    project["folder"] = folder
                project["_projectGeneration"] = os.urandom(16).hex()
                return self._json(project)
            if self.path == "/api/project/save":
                with project_manager.LOCK:
                    try:
                        project_manager.check_save(body, PROJ, DATA)
                    except project_manager.ProjectError as e:
                        return self._json({"error": str(e)}, e.status)
                    body.setdefault("product", studio_paths.DEFAULT_PRODUCT)
                    try:
                        studio_paths.check_products(body)
                    except ValueError as e:
                        return self._json({"error": str(e)}, 409)
                    name = re.sub(r"[^\w\-]", "_", body["name"])
                    saved_path = os.path.join(PROJ, name + ".json")
                    if os.path.isfile(saved_path):
                        with open(saved_path, encoding="utf-8") as stream:
                            previous = json.load(stream)
                        if "folder" not in body and previous.get("folder"):
                            body["folder"] = previous["folder"]
                        if "audioLayersVersion" not in body and previous.get("audioLayersVersion"):
                            for key in ("originalAudio", "soundClips", "originalAudioClipId", "voiceEnabled", "musicMuted", "audioLayersVersion"):
                                if key in previous:
                                    body[key] = previous[key]
                    if "folder" in body:
                        body["folder"] = project_manager.normalize_folder(body.get("folder"))
                    original_audio.migrate(body, SPY)
                    project_storage.write(saved_path, body)
                    # safety net: timestamped copy at most every 30s, keep the newest 80 per project
                    bk = os.path.join(DATA, "backups")
                    os.makedirs(bk, exist_ok=True)
                    old = sorted(f for f in os.listdir(bk) if f.startswith(name + "__"))
                    if not old or time.time() - os.path.getmtime(os.path.join(bk, old[-1])) > 30:
                        project_storage.write(os.path.join(bk, f"{name}__{time.strftime('%Y%m%d_%H%M%S')}.json"), body)
                        for f in old[:-79]:
                            os.remove(os.path.join(bk, f))
                    return self._json({"ok": True})
            if self.path in ("/api/fxpresets/save", "/api/fxpresets/delete"):
                pr = [x for x in fx_presets() if x["name"] != body["name"]]
                if self.path.endswith("save"):
                    pr.append({"name": body["name"], "keys": body["keys"]})
                json.dump(pr, open(FXP_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                return self._json(pr)
            if self.path == "/api/shuffle":
                proj = body["project"]
                idx = body.get("slot")
                if idx is None:
                    auto_fill(proj, seed=random.randint(0, 99999), keep=False)
                else:
                    sub = {"slots": [proj["slots"][idx]], "product": proj.get("product")}
                    auto_fill(sub, seed=random.randint(0, 99999))
                return self._json(proj)
            if self.path == "/api/render":
                if app_manager.RUNNING:
                    return self._json({"error": "App đang cập nhật. Đợi cập nhật xong rồi render."}, 409)
                project = studio_paths.remap_tree(body["project"])   # paths saved on another machine -> this one
                project.setdefault("product", studio_paths.DEFAULT_PRODUCT)
                try:
                    studio_paths.check_products(project)
                except ValueError as e:
                    return self._json({"error": str(e)}, 409)
                if "audioLayersVersion" not in project:
                    name = re.sub(r"[^\w\-]", "_", project.get("name", ""))
                    saved_path = os.path.join(PROJ, name + ".json")
                    if os.path.isfile(saved_path):
                        with open(saved_path, encoding="utf-8") as stream:
                            saved = json.load(stream)
                        if saved.get("audioLayersVersion"):
                            for key in ("originalAudio", "soundClips", "originalAudioClipId", "voiceEnabled", "musicMuted", "audioLayersVersion"):
                                if key in saved:
                                    project[key] = saved[key]
                original_audio.migrate(project, SPY)
                jid = start_render(project, body.get("quality", "preview"))
                if jid is None:
                    return self._json({"error": "Studio đang render. Hãy đợi lượt hiện tại hoàn tất."}, 409)
                return self._json({"job": jid})
        except Exception as e:  # noqa
            return self._json({"error": str(e)}, 500)
        return self._bytes(404, b"not found", "text/plain")


_index = {"waiting": False, "process": None}


def indexing():
    """The start-up scan for new files is still running (the first one after choosing a folder can take minutes)."""
    return _index["waiting"] or bool(_index["process"] and _index["process"].poll() is None)


def _auto_index():
    """Pick up files dropped straight into a product's SOURCES folder (also after plugging the SSD into another machine)."""
    try:
        log = open(os.path.join(DATA, "index.log"), "w", encoding="utf-8")
        _index["process"] = subprocess.Popen([sys.executable, os.path.join(HERE, "index_library.py")], cwd=HERE, stdout=log, stderr=subprocess.STDOUT)
    except Exception:
        pass
    _index["waiting"] = False


def restart_app(python=None, external=False):
    """Respond first, then release ports; a separate helper starts the new interpreter."""
    def stop():
        managed = os.environ.get("CLONE_STUDIO_LAUNCHD") == "1"
        if not managed and not external:
            app_manager.spawn_restart(PORT, python)
        time.sleep(.7)
        print("Studio dừng để khởi động lại.", flush=True)
        srv.shutdown()
        srv.server_close()
        os._exit(75 if managed and not external else 0)
    threading.Thread(target=stop, daemon=True).start()


if __name__ == "__main__":
    if os.name == "nt":  # redirected Windows log files otherwise inherit a legacy code page
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if sys.stderr is not None:
        faulthandler.enable()
    print(f"Studio bắt đầu: pid={os.getpid()}, cổng={PORT}, Python={sys.executable}", flush=True)
    load_lib()
    easy.bind(load_lib=load_lib, in_product=in_product, comps=comps, new_project=new_project, auto_fill=auto_fill, start_render=start_render,
              tts=_tts, probe_dur=probe_dur,
              PROJ=PROJ, OUT=OUT, DATA=DATA, SPY=SPY, SND=SND, HERE=HERE, restart_app=restart_app, run=run, enc_args=enc_args, indexing=indexing, PORT=PORT)
    text_erase.bind(enc_args("final"))
    _home = os.environ.get("CLONE_STUDIO_HOME")   # the macOS app keeps its pid here so the launcher can always stop THIS process
    if _home:
        try:
            open(os.path.join(_home, "agent.pid"), "w").write(str(os.getpid()))
        except OSError:
            pass
    try:   # a workspace with no map yet gets one in the background (the Studio lists workspaces from it)
        import workspace_map
        mapped = app_manager.read(os.path.join(ROOT, "WORKSPACE.json"))
        if not studio_paths.SETUP_NEEDED and (not mapped or mapped.get("pending")):
            threading.Thread(target=lambda: workspace_map.write(ROOT, {k: {"label": v["label"], "sources": os.path.relpath(v["sources"], ROOT)} for k, v in studio_paths.PRODUCTS.items()}), daemon=True).start()
    except Exception:
        pass
    try:   # đã bật "tự mở khi bật máy" mà thư mục cài đổi chỗ: ghi lại cho đúng
        autostart.refresh(port=PORT)
    except Exception:
        pass
    try:   # bản cài: đặt skill đi kèm vào chỗ Claude / Codex nhận (agent_kit.py)
        import agent_kit
        agent_kit.start(ROOT, PORT)
    except Exception:
        pass
    try:   # tự động cập nhật icon Desktop / Start Menu / macOS .app sau OTA
        import icon_sync
        icon_sync.sync_async(HERE, DATA)
    except Exception:
        pass
    if os.environ.get("CLONE_STUDIO_NO_AUTOINDEX") != "1" and not studio_paths.SETUP_NEEDED:
        _index["waiting"] = True
        threading.Timer(3.0, _auto_index).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    interrupted = []
    def stop_on_signal(signum, frame):
        ppid = os.getppid() if hasattr(os, "getppid") else "?"
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Studio (pid={os.getpid()}, ppid={ppid}) nhận {signal.Signals(signum).name}; đang đóng server.", flush=True)
        interrupted.append(signum)
        threading.Thread(target=srv.shutdown, daemon=True).start()
    # Bỏ qua SIGHUP trên macOS/Linux để nohup / đóng Terminal / sleep-wake không bao giờ làm tắt server
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop_on_signal)
    app_manager.finish_restart()
    if app_manager.recovery.supported(HERE):
        def prepare_recovery():
            try:
                app_manager.recovery.configure(HERE, PORT)
            except Exception as error:
                print(f"Chưa tạo được lối tắt khôi phục: {error}", flush=True)
        threading.Thread(target=prepare_recovery, daemon=True).start()
    threading.Thread(target=app_manager.ensure_license_background, daemon=True).start()
    license_guard.start_background(HERE)
    agent_api.start()  # restricted muse-only API, bound to this PC's Tailscale IP only
    print(f"HV Studio: http://localhost:{PORT}/  | muse agent: {agent_api.STATUS}", flush=True)
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
        print("Studio đã đóng server.", flush=True)
    if interrupted and os.environ.get("CLONE_STUDIO_LAUNCHD") == "1":
        sys.exit(128 + interrupted[0])
