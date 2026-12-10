# Copyright (c) 2026 blu3windy (https://github.com/blu3windy) — Proprietary Software. All Rights Reserved.
"""Blender 3D Stage Add-on runtime for HV Studio (`🧊 3D Stage`).

Eliminates AI Slop on complex geometric products by locking product geometry, proportions, textures,
and props inside headless Blender 4.2+ (Cycles OptiX/CUDA/Metal/CPU), then exporting:
  - Interactive `.glb` previews for the in-browser Three.js 3D viewport
  - Single custom-angle `1080×1920` Start Frames / End Frames
  - 1-Click 6-Angle Locked Reference Packs (`pack6`) -> auto-import to product library & attach to Muse
  - Smooth 30fps `1080×1920` 3D showcase videos (orbit / turntable / push-in)
  - Extensible drop-in 3D items & props (`.glb`, `.gltf`, `.obj`, `.fbx`, `.stl`)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

import index_library
import muse_setup
import studio_paths as paths
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SCRIPT_PATH = HERE / "blender_scripts" / "stage3d_engine.py"
DATA_ROOT = HERE / "data" / "stage3d"
CACHE_GLB = DATA_ROOT / "glb_cache"
OUT_ROOT = HERE / "out" / "stage3d"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

RENDER_LOCK = threading.Lock()
INSTALL_LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
_INSTALL = {"state": "idle", "percent": 0, "stage": "", "error": ""}
_BLENDER_VER_CACHE: dict[str, str] = {}

BLENDER_WIN_ZIP_URL = "https://download.blender.org/release/Blender4.2/blender-4.2.9-windows-x64.zip"

BUILTIN_TEMPLATES = [
    {
        "id": "basketballhamper_oak",
        "label": "BasketballHamper Pro (Bảng Gỗ Sồi 18×13\")",
        "mount": "door",
        "products": ["basketballhamper"],
        "states": [
            {"id": "loaded", "label": "Có quần áo trong túi lưới"},
            {"id": "empty", "label": "Túi lưới rỗng"},
            {"id": "dumping", "label": "Mở khóa kéo xả đồ"},
        ],
        "default_camera": {"tx": 0.0, "ty": 0.14, "tz": 1.25, "azimuth": -28, "elevation": 5, "distance": 2.35, "fov": 44},
    },
    {
        "id": "basketballhamper_clear",
        "label": "BasketballHamper 2-in-1 Clear Pro (Trong suốt + Lưới 3 màu)",
        "mount": "door",
        "products": ["basketballhamper"],
        "states": [
            {"id": "loaded", "label": "Chế độ giỏ giặt (có đồ)"},
            {"id": "gamemode", "label": "Chế độ chơi bóng rổ (tháo túi)"},
            {"id": "dumping", "label": "Mở khóa kéo xả đồ"},
        ],
        "default_camera": {"tx": 0.0, "ty": 0.14, "tz": 1.25, "azimuth": -28, "elevation": 5, "distance": 2.35, "fov": 44},
    },
    {
        "id": "basketballhamper_dorm",
        "label": "BasketballHamper Foldable Dorm (Bảng Vải Đen Gấp Gọn)",
        "mount": "door",
        "products": ["basketballhamper"],
        "states": [
            {"id": "loaded", "label": "Có quần áo trong túi"},
            {"id": "empty", "label": "Túi rỗng"},
        ],
        "default_camera": {"tx": 0.0, "ty": 0.14, "tz": 1.25, "azimuth": -28, "elevation": 5, "distance": 2.35, "fov": 44},
    },
    {
        "id": "sneaker_rack",
        "label": "Sneaker Station (Kệ Giày 4 Tầng Khung Chữ X)",
        "mount": "floor",
        "products": ["sneakerrack", "basketballhamper"],
        "states": [{"id": "loaded", "label": "Mở đứng sẵn sàng"}],
        "default_camera": {"tx": 0.0, "ty": 0.28, "tz": 0.38, "azimuth": -32, "elevation": 16, "distance": 1.55, "fov": 40},
    },
]

BUILTIN_PROPS = [
    {"kind": "laundry_basket", "label": "🧺 Giỏ đựng đồ dây thừng trắng", "default_pos": [0.0, 0.34, 0.0], "default_rot": [0, 0, 0], "default_scale": 1.0},
    {"kind": "mini_basketball", "label": "🏀 Bóng rổ mini cam", "default_pos": [0.34, 0.38, 0.08], "default_rot": [0, 0, 18], "default_scale": 1.0},
    {"kind": "clothes_pile", "label": "👕 Quả cầu áo phông vo tròn", "default_pos": [-0.30, 0.42, 0.045], "default_rot": [0, 0, 28], "default_scale": 1.0},
    {"kind": "table_pedestal", "label": "🪵 Bục gỗ sồi trưng bày", "default_pos": [0.0, 0.30, 0.0], "default_rot": [0, 0, 0], "default_scale": 1.0},
]

ENVIRONMENTS = [
    {"id": "bedroom_door", "label": "🚪 Phòng ngủ Mỹ (Cửa trắng 6 ô + Sàn gỗ + Nắng tự nhiên)"},
    {"id": "dorm_room", "label": "🏫 Phòng Dorm / Teen (Tường xám đậm + Ánh sáng ấm)"},
    {"id": "studio_cyclorama", "label": "💡 Studio Phông Vô Cực (Ánh sáng thương mại 3 điểm)"},
    {"id": "transparent", "label": "✂ Tách nền trong suốt (PNG RGBA)"},
]


# ==============================================================================
# 1. BLENDER DISCOVERY & 1-CLICK INSTALLER
# ==============================================================================
def tools_dir() -> Path:
    env = (os.environ.get("HV_BLENDER_DIR") or "").strip()
    if env:
        return Path(env)
    candidates = [
        HERE.parents[2] / "TOOLS" / "blender" if len(HERE.parents) >= 3 else None,
        Path(r"D:\CreativeVideoFactory\TOOLS\blender"),
        HERE / "tools" / "blender",
    ]
    for c in candidates:
        if c and c.is_dir():
            return c
    if len(HERE.parents) >= 3 and (HERE.parents[2] / "TOOLS").is_dir():
        return HERE.parents[2] / "TOOLS" / "blender"
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    return base / "HVStudio" / "Blender"


def find_blender() -> Path | None:
    env_exe = (os.environ.get("HV_BLENDER_EXE") or "").strip()
    if env_exe and Path(env_exe).is_file():
        return Path(env_exe)

    # 1. Managed TOOLS/blender portable
    td = tools_dir()
    for name in ("blender.exe", "blender", "Blender.app/Contents/MacOS/Blender"):
        cand = td / name
        if cand.is_file():
            return cand

    # 2. System installations (Windows / macOS / Linux)
    if os.name == "nt":
        bf = Path(r"C:\Program Files\Blender Foundation")
        if bf.is_dir():
            exes = sorted(bf.glob("Blender*/blender.exe"), reverse=True)
            if exes:
                return exes[0]
    elif sys.platform == "darwin":
        for p in (Path("/Applications/Blender.app/Contents/MacOS/Blender"), Path.home() / "Applications/Blender.app/Contents/MacOS/Blender"):
            if p.is_file():
                return p

    on_path = shutil.which("blender")
    return Path(on_path) if on_path else None


def blender_version(exe: Path | None) -> str:
    if not exe or not exe.is_file():
        return ""
    key = str(exe)
    if key in _BLENDER_VER_CACHE:
        return _BLENDER_VER_CACHE[key]
    try:
        out = subprocess.check_output([str(exe), "--version"], stderr=subprocess.STDOUT, timeout=15, creationflags=NO_WINDOW).decode("utf-8", "ignore")
        m = re.search(r"Blender\s+\d+\.\d+[^\r\n]*", out)
        first = m.group(0).strip() if m else (out.splitlines()[0].strip() if out else "")
        _BLENDER_VER_CACHE[key] = first
        return first
    except Exception:
        return ""


def _set_install(state: str, percent: int, stage: str, error: str = "") -> None:
    _INSTALL.update(state=state, percent=percent, stage=stage, error=error)


def start_install() -> dict:
    with INSTALL_LOCK:
        if _INSTALL["state"] == "installing":
            return {"ok": True, "install": dict(_INSTALL)}
        exe = find_blender()
        if exe:
            _set_install("done", 100, f"Đã có sẵn {blender_version(exe) or 'Blender'}.")
            return {"ok": True, "already_ready": True, "install": dict(_INSTALL)}
        if os.name != "nt":
            raise ValueError("Trên macOS/Linux hãy tải Blender từ blender.org vào /Applications rồi bấm Kiểm tra lại.")
        _set_install("installing", 3, "Đang chuẩn bị tải Blender 4.2.9 LTS chính chủ (~385 MB)…")

    def _run():
        try:
            td = tools_dir()
            td.mkdir(parents=True, exist_ok=True)
            zp = td / "blender_download.zip"
            req = urllib.request.Request(BLENDER_WIN_ZIP_URL, headers={"User-Agent": "HVStudio/1.8.6"})
            with urllib.request.urlopen(req, timeout=300) as r, open(zp, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                while True:
                    chunk = r.read(2 * 1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if total > 0:
                        pct = int(5 + 75 * min(1.0, got / total))
                        _set_install("installing", pct, f"Đang tải Blender 4.2 LTS ({got / 1e6:.0f}/{total / 1e6:.0f} MB)…")
            _set_install("installing", 84, "Đang giải nén Blender vào thư mục công cụ…")
            tmp_ex = td / "_extract"
            if tmp_ex.exists():
                shutil.rmtree(tmp_ex, ignore_errors=True)
            with zipfile.ZipFile(zp) as z:
                z.extractall(tmp_ex)
            inner = next(tmp_ex.glob("blender-*"))
            for item in inner.iterdir():
                dst = td / item.name
                if dst.exists():
                    if dst.is_dir():
                        shutil.rmtree(dst, ignore_errors=True)
                    else:
                        dst.unlink(missing_ok=True)
                shutil.move(str(item), str(dst))
            shutil.rmtree(tmp_ex, ignore_errors=True)
            zp.unlink(missing_ok=True)
            _BLENDER_VER_CACHE.clear()
            _set_install("done", 100, "Đã cài xong Blender 4.2 LTS — sẵn sàng render 3D!")
        except Exception as exc:
            _set_install("error", 0, "Cài Blender bị lỗi.", str(exc))

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True, "install": dict(_INSTALL)}


# ==============================================================================
# 2. EXTENSIBLE 3D ASSET & PROP CATALOG (UPLOAD ANY .GLB / .OBJ / .FBX / .STL!)
# ==============================================================================
ALLOWED_3D_EXTS = {".glb", ".gltf", ".obj", ".fbx", ".stl"}


def _asset_dir(product: str) -> Path:
    pid = re.sub(r"[^A-Za-z0-9_\-]", "_", str(product or paths.DEFAULT_PRODUCT)) or paths.DEFAULT_PRODUCT
    d = DATA_ROOT / "assets" / pid
    d.mkdir(parents=True, exist_ok=True)
    return d


def _asset_index_path(product: str) -> Path:
    return _asset_dir(product) / "catalog.json"


def _read_custom_assets(product: str) -> list[dict]:
    p = _asset_index_path(product)
    if not p.is_file():
        return []
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _write_custom_assets(product: str, items: list[dict]) -> None:
    p = _asset_index_path(product)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def list_assets(product: str) -> dict:
    pid = str(product or paths.DEFAULT_PRODUCT)
    custom = [x for x in _read_custom_assets(pid) if Path(x.get("file") or "").is_file()]
    return {
        "ok": True,
        "product": pid,
        "templates": BUILTIN_TEMPLATES,
        "builtin_props": BUILTIN_PROPS,
        "custom_assets": custom,
        "environments": ENVIRONMENTS,
    }


def _run_blender_job(cfg: dict, on_progress=None, timeout=600) -> dict:
    exe = find_blender()
    if not exe:
        raise RuntimeError("Chưa cài Blender 4.2+. Hãy bấm nút «⬇ Cài Blender 1-click» trên trang 3D Stage.")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as tf:
        json.dump(cfg, tf, ensure_ascii=False, indent=2)
        job_file = tf.name
    try:
        cmd = [str(exe), "--background", "--factory-startup", "--python", str(SCRIPT_PATH), "--", job_file]
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW,
        )
        result_json = None
        tail = []
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            tail.append(line)
            if len(tail) > 40:
                tail.pop(0)
            if line.startswith("RENDER_PROGRESS ") and callable(on_progress):
                parts = line.split()
                if len(parts) >= 2 and "/" in parts[1]:
                    a, b = parts[1].split("/", 1)
                    try:
                        on_progress(int(a), int(b), parts[2] if len(parts) > 2 else "")
                    except ValueError:
                        pass
            elif line.startswith("{") and '"ok":' in line:
                try:
                    result_json = json.loads(line)
                except ValueError:
                    pass
        code = proc.wait(timeout=timeout)
        if code != 0 or not result_json or not result_json.get("ok"):
            raise RuntimeError("Blender render lỗi: " + " | ".join(tail[-6:]))
        return result_json
    finally:
        try:
            os.unlink(job_file)
        except OSError:
            pass


def ensure_preview_glb(kind: str, variant_state: str = "loaded", is_prop: bool = False) -> Path:
    """Export & cache a lightweight .glb of any built-in template or prop for the browser Three.js viewport."""
    CACHE_GLB.mkdir(parents=True, exist_ok=True)
    safe_k = re.sub(r"[^A-Za-z0-9_\-]", "_", str(kind))
    safe_s = re.sub(r"[^A-Za-z0-9_\-]", "_", str(variant_state or "loaded"))
    # Include engine script mtime bucket so edits to parametric models refresh GLB cache automatically!
    ver = int(SCRIPT_PATH.stat().st_mtime) if SCRIPT_PATH.is_file() else 1
    out = CACHE_GLB / f"{'prop_' if is_prop else 'tpl_'}{safe_k}_{safe_s}_{ver}.glb"
    if out.is_file() and out.stat().st_size > 1000:
        return out
    # Clean stale caches of same model
    for old in CACHE_GLB.glob(f"{'prop_' if is_prop else 'tpl_'}{safe_k}_{safe_s}_*.glb"):
        try:
            old.unlink()
        except OSError:
            pass
    cfg = {"mode": "export_glb", "out": str(out)}
    if is_prop:
        cfg["prop_kind"] = kind
    else:
        cfg["template"] = kind
        cfg["variant_state"] = variant_state
    with RENDER_LOCK:
        _run_blender_job(cfg, timeout=120)
    return out


def upload_asset(raw_bytes: bytes, filename: str, product: str, role: str = "prop", label: str = "", height_m: float = 0.35, mount: str = "floor") -> dict:
    """Upload ANY .glb / .gltf / .obj / .fbx / .stl item (main product or drop-in prop!)."""
    orig = Path(filename or "model.glb").name
    ext = Path(orig).suffix.lower()
    if ext not in ALLOWED_3D_EXTS:
        raise ValueError(f"Chỉ hỗ trợ file 3D: {', '.join(sorted(ALLOWED_3D_EXTS))}")
    if not 0 < len(raw_bytes) <= 200 * 1024 * 1024:
        raise ValueError("File 3D tối đa 200 MB.")

    adir = _asset_dir(product)
    aid = "a3d_" + uuid.uuid4().hex[:8]
    clean_stem = re.sub(r"[^A-Za-z0-9_\-]", "_", Path(orig).stem)[:60] or "item"
    dst = adir / f"{aid}_{clean_stem}{ext}"
    dst.write_bytes(raw_bytes)

    # Convert .obj/.fbx/.stl -> .glb preview automatically if Blender is installed so Three.js displays it!
    preview_glb = dst if ext == ".glb" else adir / f"{aid}_{clean_stem}_preview.glb"
    if ext != ".glb" and find_blender():
        try:
            with RENDER_LOCK:
                _run_blender_job({
                    "mode": "export_glb",
                    "custom_file": str(dst),
                    "height_m": float(height_m or 0.35),
                    "mount": mount,
                    "product_pos": [0, 0, 0],
                    "out": str(preview_glb),
                }, timeout=120)
        except Exception:
            preview_glb = dst

    entry = {
        "id": aid,
        "label": str(label or Path(orig).stem).strip()[:80],
        "role": "product" if role == "product" else "prop",
        "filename": orig,
        "file": str(dst),
        "preview_glb": str(preview_glb) if preview_glb.is_file() else "",
        "height_m": max(0.05, min(3.0, float(height_m or 0.35))),
        "mount": "door" if mount == "door" else "floor",
        "size": len(raw_bytes),
        "created": time.time(),
    }
    items = _read_custom_assets(product)
    items.insert(0, entry)
    _write_custom_assets(product, items)
    return {"ok": True, "asset": entry}


def delete_asset(product: str, asset_id: str) -> dict:
    items = _read_custom_assets(product)
    kept = []
    for it in items:
        if it.get("id") == asset_id:
            for k in ("file", "preview_glb"):
                p = Path(it.get(k) or "")
                if p.is_file() and _asset_dir(product) in p.parents:
                    try:
                        p.unlink()
                    except OSError:
                        pass
        else:
            kept.append(it)
    _write_custom_assets(product, kept)
    return {"ok": True, "id": asset_id}


def resolve_asset_glb(product: str, asset_id: str) -> Path | None:
    for it in _read_custom_assets(product):
        if it.get("id") == asset_id:
            p = Path(it.get("preview_glb") or it.get("file") or "")
            return p if p.is_file() else None
    return None


# ==============================================================================
# 3. RENDER PIPELINE (SINGLE / PACK6 / VIDEO) + LIBRARY & MUSE HANDOFF
# ==============================================================================
def _resolve_custom_refs(product: str, body: dict) -> dict:
    """Resolve custom_asset_id & prop asset_id references to real file paths."""
    custom_map = {it["id"]: it for it in _read_custom_assets(product)}
    cfg = dict(body)
    cid = str(cfg.get("custom_asset_id") or "").strip()
    if cid and cid in custom_map:
        ca = custom_map[cid]
        cfg["custom_file"] = ca["file"]
        cfg.setdefault("height_m", ca.get("height_m", 0.45))
        cfg.setdefault("mount", ca.get("mount", "floor"))

    resolved_props = []
    for pr in cfg.get("props") or []:
        if not isinstance(pr, dict):
            continue
        p = dict(pr)
        aid = str(p.get("asset_id") or "").strip()
        if aid and aid in custom_map:
            ca = custom_map[aid]
            p["kind"] = "custom"
            p["file"] = ca["file"]
            p.setdefault("height_m", ca.get("height_m", 0.32))
            p.setdefault("mount", ca.get("mount", "floor"))
        resolved_props.append(p)
    cfg["props"] = resolved_props
    return cfg


def _encode_frames_to_mp4(frames_dir: Path, out_mp4: Path, fps: int = 30) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-v", "error", "-y", "-framerate", str(int(fps)),
        "-i", str(frames_dir / "f_%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "medium",
        "-movflags", "+faststart", str(out_mp4),
    ]
    subprocess.run(cmd, check=True, creationflags=NO_WINDOW)


ASPECT_SIZES = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}

STORYBOARD_SIZES = {
    "9:16": (540, 960),
    "1:1": (540, 540),
    "4:5": (540, 675),
}

RULER_META = [
    ("door_top_z", "Mép cửa 80\"", (56, 212, 255)),
    ("board_bot_z", "Đáy bảng", (255, 214, 78)),
    ("knob_z", "Tay nắm 36\"", (96, 232, 128)),
    ("bag_bot_z", "Đáy túi", (255, 112, 112)),
]


def build_contact_sheet_qa(files: list[dict], out_path: Path, title: str = "QA CONTACT SHEET — THƯỚC CĂN TỶ LỆ 3D") -> Path | None:
    """Assemble horizontal Contact Sheet with exact camera-projected horizontal ruler lines for 5-second proportion QA!"""
    imgs = [f for f in files if f.get("file") and Path(f["file"]).is_file() and not f.get("video")]
    if not imgs:
        return None

    sample = Image.open(imgs[0]["file"])
    sw, sh = sample.size
    ar = sw / max(1, sh)
    # 1-row horizontal strip (max 6 tiles) so horizontal ruler lines line up side-by-side effortlessly!
    tile_w = 340 if len(imgs) >= 5 else 420
    tile_h = max(240, int(round(tile_w / max(0.45, ar))))
    pad = 16
    top_bar = 72
    cap_h = 34
    W = pad + len(imgs) * (tile_w + pad)
    H = top_bar + cap_h + tile_h + pad

    sheet = Image.new("RGB", (W, H), (14, 17, 26))
    d = ImageDraw.Draw(sheet)
    try:
        f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 20)
        f_cap = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 14)
        f_tag = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 12)
    except Exception:
        f_title = f_cap = f_tag = ImageFont.load_default()

    d.text((pad, 12), title, font=f_title, fill=(240, 244, 255))
    # Draw ruler legend strip
    lx = pad
    for _, lbl, col in RULER_META:
        d.line([(lx, 50), (lx + 24, 50)], fill=col, width=3)
        d.text((lx + 30, 41), lbl, font=f_cap, fill=col)
        lx += int(d.textlength(lbl, font=f_cap)) + 52

    for idx, f in enumerate(imgs):
        x0 = pad + idx * (tile_w + pad)
        y0 = top_bar + cap_h
        d.text((x0, top_bar + 8), str(f.get("label") or f.get("slug") or f"#{idx + 1}")[:34], font=f_cap, fill=(235, 240, 252))
        im = Image.open(f["file"])
        if f.get("transparent") or im.mode == "RGBA":
            im = im.convert("RGBA").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            chk = Image.new("RGBA", (tile_w, tile_h), (212, 216, 226, 255))
            cd = ImageDraw.Draw(chk)
            for yy in range(0, tile_h, 18):
                for xx in range(0, tile_w, 18):
                    if ((xx // 18) + (yy // 18)) % 2 == 0:
                        cd.rectangle([xx, yy, xx + 18, yy + 18], fill=(172, 178, 194, 255))
            tile = Image.alpha_composite(chk, im).convert("RGB")
        else:
            tile = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x0, y0))
        d.rectangle([x0 - 1, y0 - 1, x0 + tile_w, y0 + tile_h], outline=(62, 74, 108), width=2)

        # Draw mathematically exact camera-projected horizontal alignment rulers!
        lm = f.get("landmarks_y") or {}
        for key, lbl, col in RULER_META:
            if key in lm:
                ry = y0 + int(round(float(lm[key]) * tile_h))
                if y0 + 4 <= ry <= y0 + tile_h - 4:
                    for xx in range(x0, x0 + tile_w, 14):
                        d.line([(xx, ry), (min(x0 + tile_w, xx + 8), ry)], fill=col, width=2)
                    tw = int(d.textlength(lbl, font=f_tag)) + 8
                    d.rectangle([x0 + 4, ry - 15, x0 + 4 + tw, ry - 1], fill=(10, 12, 20))
                    d.text((x0 + 8, ry - 14), lbl, font=f_tag, fill=col)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="JPEG", quality=92, optimize=True)
    return out_path


def build_storyboard_sheet(files: list[dict], out_path: Path, title: str = "3D STORYBOARD PREVIEW — DUYỆT GÓC QUAY NHANH (0đ MUSE)") -> Path | None:
    """Assemble fast 3-6 shot Storyboard Preview strip with shot badges & exact camera coordinates."""
    imgs = [f for f in files if f.get("file") and Path(f["file"]).is_file() and not f.get("video")]
    if not imgs:
        return None
    with Image.open(imgs[0]["file"]) as sample:
        sw, sh = sample.size
    ar = sw / max(1, sh)
    tile_w = 380 if len(imgs) <= 4 else 320
    tile_h = max(240, int(round(tile_w / max(0.45, ar))))
    pad = 16
    top_bar = 54
    cap_h = 30
    foot_h = 26
    W = pad + len(imgs) * (tile_w + pad)
    H = top_bar + cap_h + tile_h + foot_h + pad

    sheet = Image.new("RGB", (W, H), (14, 17, 26))
    d = ImageDraw.Draw(sheet)
    try:
        f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 19)
        f_cap = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 14)
        f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 12)
    except Exception:
        f_title = f_cap = f_sub = ImageFont.load_default()

    d.text((pad, 15), title, font=f_title, fill=(240, 244, 255))
    for idx, f in enumerate(imgs):
        x0 = pad + idx * (tile_w + pad)
        y0 = top_bar + cap_h
        d.text((x0, top_bar + 6), str(f.get("label") or f"Shot {idx + 1}")[:36], font=f_cap, fill=(235, 240, 252))
        with Image.open(f["file"]) as src_im:
            tile = src_im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x0, y0))
        d.rectangle([x0 - 1, y0 - 1, x0 + tile_w, y0 + tile_h], outline=(82, 102, 165), width=2)
        cam = f.get("camera") or {}
        if cam:
            meta = f"Az {cam.get('azimuth', 0):g}° · El {cam.get('elevation', 0):g}° · {cam.get('distance', 0):g}m · Z {cam.get('tz', 0):g}m"
            d.text((x0 + 2, y0 + tile_h + 6), meta, font=f_sub, fill=(166, 184, 224))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="JPEG", quality=90, optimize=True)
    return out_path


def run_render(body: dict, job_state: dict | None = None) -> dict:
    """Synchronous Blender render (called directly by AI agents or inside async background thread)."""
    product = str(body.get("product") or paths.DEFAULT_PRODUCT)
    mode = str(body.get("mode") or "render_single")
    if mode not in ("render_single", "render_pack6", "render_ecom_pack", "render_storyboard", "render_video"):
        raise ValueError("Chế độ render không hợp lệ (render_single | render_pack6 | render_ecom_pack | render_storyboard | render_video).")

    cfg = _resolve_custom_refs(product, body)
    aspect = str(cfg.get("aspect") or "").strip()
    if mode == "render_storyboard":
        if not (body.get("width") and body.get("height")):
            cfg["width"], cfg["height"] = STORYBOARD_SIZES.get(aspect, STORYBOARD_SIZES["9:16"])
        if not body.get("samples"):
            cfg["samples"] = 14
    elif aspect in ASPECT_SIZES and not (body.get("width") and body.get("height")):
        cfg["width"], cfg["height"] = ASPECT_SIZES[aspect]
    elif mode == "render_ecom_pack" and not (body.get("width") and body.get("height")):
        cfg["width"], cfg["height"] = ASPECT_SIZES["1:1"]

    stamp = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:5]
    out_dir = OUT_ROOT / product / stamp
    out_dir.mkdir(parents=True, exist_ok=True)

    prefix = re.sub(r"[^A-Za-z0-9_\-]", "_", str(cfg.get("prefix") or cfg.get("template") or "stage3d"))[:40]
    want_blend = bool(cfg.get("save_blend", mode == "render_ecom_pack"))
    blend_file = str(out_dir / f"{prefix}_master.blend") if want_blend else ""
    t0 = time.time()

    def _prog(done, total, detail=""):
        if job_state is not None:
            pct = max(5, min(98, int(round(done * 100 / max(1, total)))))
            job_state["percent"] = pct
            job_state["stage"] = f"Đang render {done}/{total}" + (f" ({detail})" if detail else "") + "…"

    with RENDER_LOCK:
        try:
            import lipsync_runtime
            if lipsync_runtime.is_warm():
                lipsync_runtime.close_worker()
        except Exception:
            pass

        if mode == "render_single":
            trans = (cfg.get("env") == "transparent") or bool(cfg.get("transparent"))
            ext = ".png" if trans else ".jpg"
            out_file = out_dir / f"{prefix}_shot{ext}"
            bcfg = {**cfg, "mode": "render_single", "out": str(out_file), "save_blend": blend_file}
            res = _run_blender_job(bcfg, on_progress=_prog, timeout=300)
            files = [{"slug": "shot", "label": "Góc chụp tùy chỉnh", "file": str(out_file), "name": out_file.name,
                      "url": f"/3d-out/{product}/{stamp}/{out_file.name}", "transparent": trans,
                      "landmarks_y": res.get("landmarks_y") or {}}]
        elif mode in ("render_pack6", "render_ecom_pack", "render_storyboard"):
            bcfg = {**cfg, "mode": mode, "out_dir": str(out_dir), "prefix": prefix, "save_blend": blend_file}
            res = _run_blender_job(bcfg, on_progress=_prog, timeout=600)
            files = []
            for item in res.get("files") or []:
                fp = Path(item["file"])
                files.append({
                    "slug": item["slug"],
                    "label": item["label"],
                    "file": str(fp),
                    "name": fp.name,
                    "url": f"/3d-out/{product}/{stamp}/{fp.name}",
                    "transparent": bool(item.get("transparent")),
                    "landmarks_y": item.get("landmarks_y") or {},
                    "camera": item.get("camera") or {},
                })
        else:  # render_video
            fdir = out_dir / "_frames"
            fps = int(cfg.get("fps") or 30)
            bcfg = {**cfg, "mode": "render_video", "frames_dir": str(fdir), "fps": fps, "save_blend": blend_file}
            res = _run_blender_job(bcfg, on_progress=_prog, timeout=900)
            out_mp4 = out_dir / f"{prefix}_3d_{cfg.get('motion', 'orbit')}.mp4"
            if job_state is not None:
                job_state["stage"] = "Đang đóng gói video MP4 30fps…"
            _encode_frames_to_mp4(fdir, out_mp4, fps=fps)
            shutil.rmtree(fdir, ignore_errors=True)
            files = [{"slug": "video", "label": "Video 3D Showcase", "file": str(out_mp4), "name": out_mp4.name,
                      "url": f"/3d-out/{product}/{stamp}/{out_mp4.name}", "video": True}]

    # Save product_master_spec.json & auto-build Contact Sheet QA with horizontal alignment rulers!
    spec_path = None
    if cfg.get("spec") or mode == "render_ecom_pack":
        spec_path = out_dir / "product_master_spec.json"
        spec_doc = {
            "product": product,
            "template": cfg.get("template") or "",
            "env": cfg.get("env") or "bedroom_door",
            "width": cfg.get("width"),
            "height": cfg.get("height"),
            "spec": cfg.get("spec") or {},
            "props": cfg.get("props") or [],
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        spec_path.write_text(json.dumps(spec_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    qa_sheet = None
    storyboard_sheet = None
    if mode in ("render_pack6", "render_ecom_pack"):
        qa_path = out_dir / f"{prefix}_CONTACT_SHEET_QA.jpg"
        built = build_contact_sheet_qa(files, qa_path, title=f"QA 3D CONTACT SHEET · {prefix} ({cfg.get('width', 1080)}×{cfg.get('height', 1080)})")
        if built:
            qa_sheet = {"file": str(built), "name": built.name, "url": f"/3d-out/{product}/{stamp}/{built.name}"}
    elif mode == "render_storyboard":
        sb_path = out_dir / f"{prefix}_STORYBOARD_PREVIEW.jpg"
        built = build_storyboard_sheet(
            files, sb_path,
            title=f"STORYBOARD PREVIEW (0đ MUSE) · {prefix} · {cfg.get('width', 540)}×{cfg.get('height', 960)} · {cfg.get('samples', 14)} samples",
        )
        if built:
            storyboard_sheet = {"file": str(built), "name": built.name, "url": f"/3d-out/{product}/{stamp}/{built.name}"}
            qa_sheet = storyboard_sheet

    out_payload = {
        "ok": True,
        "mode": mode,
        "product": product,
        "device": res.get("device", ""),
        "elapsed_sec": round(time.time() - t0, 2),
        "out_dir": str(out_dir),
        "blend_file": blend_file if (blend_file and Path(blend_file).is_file()) else "",
        "spec_file": str(spec_path) if spec_path else "",
        "contact_sheet": qa_sheet,
        "storyboard_sheet": storyboard_sheet,
        "files": files,
    }

    # Optional direct archive into standardized `src_master/<prefix>/` (Rule 5 of ecom-product-visuals!)
    if body.get("save_src_master") or body.get("master_dir"):
        out_payload["src_master"] = archive_src_master(
            product, prefix, out_payload, custom_dir=str(body.get("master_dir") or "")
        )
    if body.get("keep_to_library"):
        out_payload["library"] = import_files_to_library(
            product, [f["file"] for f in files], attach_muse=bool(body.get("attach_muse"))
        )
    return out_payload


def archive_src_master(product: str, slug: str, render_result: dict, custom_dir: str = "") -> dict:
    """Save clean renders + .blend master + product_master_spec.json + CONTACT_SHEET_QA.jpg into standardized src_master/."""
    if custom_dir:
        dst_dir = Path(custom_dir)
    else:
        if product not in paths.PRODUCTS:
            raise ValueError(f"Sản phẩm không tồn tại: {product}")
        dst_dir = Path(paths.PRODUCTS[product]["sources"]) / "src_master" / re.sub(r"[^A-Za-z0-9_\-]", "_", slug or "master")
    dst_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for f in render_result.get("files") or []:
        fp = Path(f["file"])
        if fp.is_file():
            shutil.copy2(fp, dst_dir / fp.name)
            saved.append(str(dst_dir / fp.name))
    for extra in (
        render_result.get("blend_file"),
        render_result.get("spec_file"),
        (render_result.get("contact_sheet") or {}).get("file"),
    ):
        if extra and Path(extra).is_file():
            shutil.copy2(extra, dst_dir / Path(extra).name)
            saved.append(str(dst_dir / Path(extra).name))
    return {"ok": True, "dir": str(dst_dir), "files": saved}


def start_render_job(body: dict) -> dict:
    if not find_blender():
        raise ValueError("Chưa cài Blender 4.2+. Bấm «⬇ Cài Blender 1-click» trước nhé.")
    jid = "s3d_" + uuid.uuid4().hex[:10]
    job = {
        "id": jid,
        "status": "queued",
        "percent": 2,
        "stage": "Đang xếp hàng render GPU Blender…",
        "mode": str(body.get("mode") or "render_single"),
        "product": str(body.get("product") or paths.DEFAULT_PRODUCT),
        "template": str(body.get("template") or "basketballhamper_oak"),
        "created": time.time(),
        "kept": False,
        "muse_attached": False,
    }
    JOBS[jid] = job

    def _worker():
        job["status"] = "running"
        job["stage"] = "Đang dựng cảnh & render bằng Blender GPU…"
        try:
            res = run_render(body, job_state=job)
            job.update(
                status="done",
                percent=100,
                stage="Hoàn tất",
                result=res,
                files=res.get("files") or [],
                device=res.get("device", ""),
                elapsed_sec=res.get("elapsed_sec", 0),
                finished=time.time(),
            )
        except Exception as exc:
            job.update(status="error", stage="Lỗi", error=str(exc), finished=time.time())

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "job_id": jid, "job": job}


def import_files_to_library(product: str, file_paths: list[str], attach_muse: bool = False) -> dict:
    """Copy rendered 3D shots/videos into `<product_sources>/01_product/3d_stage/`, re-index library, & optionally attach as Muse refs."""
    if product not in paths.PRODUCTS:
        raise ValueError(f"Sản phẩm không tồn tại: {product}")
    src_root = Path(paths.PRODUCTS[product]["sources"])
    dst_dir = src_root / "01_product" / "3d_stage"
    dst_dir.mkdir(parents=True, exist_ok=True)

    copied = []
    for raw in file_paths:
        fp = Path(str(raw))
        if not fp.is_file():
            continue
        dst = dst_dir / fp.name
        if dst.exists():
            dst = dst_dir / f"{fp.stem}_{uuid.uuid4().hex[:4]}{fp.suffix}"
        shutil.copy2(fp, dst)
        copied.append(dst)

    if not copied:
        raise ValueError("Không tìm thấy file render 3D để lưu vào kho.")

    # Re-index library so HV Studio & Muse recognize the new 3D renders immediately!
    try:
        index_library.run()
    except Exception:
        pass

    # Find newly indexed item IDs
    lib = muse_setup.library()
    norm_targets = {str(p.resolve()).lower() for p in copied}
    matched_ids = []
    for it in lib:
        raw_p = paths.abs_of(it["rel"]) if it.get("rel") else it.get("path", "")
        try:
            if str(Path(paths.remap(raw_p)).resolve()).lower() in norm_targets:
                matched_ids.append(it["id"])
        except Exception:
            pass

    muse_info = None
    if attach_muse and matched_ids:
        img_ids = [
            it["id"] for it in lib
            if it["id"] in matched_ids and Path(it.get("name", "")).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        ]
        if img_ids:
            try:
                cur = muse_setup.context(product)
                old_ids = [r["id"] for r in cur.get("references") or []]
                # Put new 3D locked refs FIRST (max 8 refs allowed by Muse profile!)
                merged = []
                for rid in (*img_ids, *old_ids):
                    if rid not in merged:
                        merged.append(rid)
                merged = merged[:8]
                if cur.get("brief") and cur.get("package_lock"):
                    muse_info = muse_setup.save_profile({
                        "product_id": product,
                        "brief": cur["brief"],
                        "package_lock": cur["package_lock"],
                        "language": cur.get("language") or "en",
                        "reference_ids": merged,
                    })
            except Exception as exc:
                muse_info = {"warning": str(exc)}

    return {
        "ok": True,
        "saved_dir": str(dst_dir),
        "saved_files": [str(p) for p in copied],
        "library_ids": matched_ids,
        "muse_attached": bool(muse_info and muse_info.get("ready")),
        "muse": muse_info,
    }


def keep_job(job_id: str, attach_muse: bool = False) -> dict:
    job = JOBS.get(str(job_id or ""))
    if not job or job.get("status") != "done":
        raise ValueError("Chưa có kết quả render 3D hoàn tất.")
    files = [f["file"] for f in job.get("files") or [] if f.get("file")]
    res = import_files_to_library(job["product"], files, attach_muse=attach_muse)
    job["kept"] = True
    if res.get("muse_attached"):
        job["muse_attached"] = True
    return res


def status(product: str = "") -> dict:
    exe = find_blender()
    pid = str(product or paths.DEFAULT_PRODUCT)
    recent = sorted(JOBS.values(), key=lambda x: x.get("created", 0), reverse=True)[:15]
    return {
        "ok": True,
        "ready": bool(exe),
        "blender_path": str(exe) if exe else "",
        "blender_version": blender_version(exe),
        "tools_dir": str(tools_dir()),
        "busy": RENDER_LOCK.locked(),
        "install": dict(_INSTALL),
        "assets": list_assets(pid),
        "jobs": recent,
    }
