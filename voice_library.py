"""Thư viện giọng đọc AI đa ngôn ngữ (Tiếng Việt · Tiếng Anh · Tây Ban Nha),
cài đặt model 1-click vào thư mục TOOLS riêng và nhân bản giọng (Voice Cloning 3–12 giây).
"""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid
import wave
from functools import lru_cache
from pathlib import Path

import studio_paths

HERE = Path(__file__).resolve().parent
ROOT = HERE / "data" / "voices"
RAW_CACHE = HERE / "build" / "tts_raw"
HF = "https://huggingface.co/rhasspy/piper-voices"
REVISION = "e9c8a39444359388adaa94255becb37a5a2b8e51"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

SAMPLES = {
    "vi": "Da bạn vẫn không đều màu, dù đã thử rất nhiều loại sản phẩm? Hãy xem tôi đã tìm ra điều gì. Chỉ sau hai tuần, làn da của tôi thay đổi hoàn toàn.",
    "en": "Are you tired of trying cream after cream, and your skin still looks uneven? Look at what I found. In just two weeks, my skin completely changed.",
    "es": "¿Sientes que las manchas en tu piel no se van, por más cremas que pruebes? Mira lo que descubrí. Con solo dos semanas, mi piel cambió por completo.",
}
SAMPLE_TEXT = SAMPLES["es"]

LANGUAGES = [
    {"id": "vi", "label": "🇻🇳 Tiếng Việt", "short": "Tiếng Việt", "sample": SAMPLES["vi"]},
    {"id": "en", "label": "🇺🇸 Tiếng Anh", "short": "Tiếng Anh", "sample": SAMPLES["en"]},
    {"id": "es", "label": "🇪🇸 Tây Ban Nha", "short": "Tây Ban Nha", "sample": SAMPLES["es"]},
]

# Piper models (offline CPU nhẹ cho Tây Ban Nha - giữ tương thích 100% dự án cũ).
MODELS = {
    "es_MX-claude-high": ("es/es_MX/claude/high", "Apache-2.0", 63122309,
                          "cb1966e0ff20ca3aa010f6c9a0ce296a", "36882201922fabb409f18d284af3eddd"),
    "es_MX-ald-medium": ("es/es_MX/ald/medium", "Unlicense", 63221984,
                         "3b9af44658b3912214dd6397d5089764", "c2d1d1645f4b64eb0b18692fda751d81"),
    "es_AR-daniela-high": ("es/es_AR/daniela/high", "CC BY-SA 4.0", 114199011,
                           "e373fb657c93877dbc438badeadff4cb", "b68d699a1779d98ee94c0cd9a08ba95b"),
    "es_ES-sharvard-medium": ("es/es_ES/sharvard/medium", "CC BY 3.0", 76753841,
                              "f1c228def498dbfefe3b946369510748", "aa08e0069d839544e3384e39cc9f8b98"),
    "es_ES-davefx-medium": ("es/es_ES/davefx/medium", "CC0", 63221984,
                            "0e0aa6d60c4cf692f86c27ee31801e01", "8e9cb5395dc87dea98b87406b407c963"),
}

# VieNeu-TTS v3 Turbo (Tiếng Việt AI tự nhiên, 48 kHz, GPU CUDA hoặc CPU ONNX).
VIENEU_VOICES = {
    "vieneu:Trúc Ly": ("Trúc Ly", "vi", "Nữ · miền Bắc · Tự nhiên", "Hợp quảng cáo mỹ phẩm, review, UGC", True),
    "vieneu:Hải Đăng": ("Hải Đăng", "vi", "Nam · miền Bắc · Tự nhiên", "Giọng nam tự nhiên, rõ chữ", True),
    "vieneu:Thục Đoan": ("Thục Đoan", "vi", "Nữ · miền Nam · Kể chuyện", "Giọng miền Nam mềm mại, gần gũi", True),
    "vieneu:Thái Sơn": ("Thái Sơn", "vi", "Nam · miền Nam · Kể chuyện", "Giọng nam miền Nam ấm áp", False),
    "vieneu:Ngọc Trân": ("Ngọc Trân", "vi", "Nữ · miền Trung · Tự nhiên", "Giọng nữ miền Trung tự nhiên", False),
    "vieneu:Quang Sơn": ("Quang Sơn", "vi", "Nam · miền Trung · Tự nhiên", "Giọng nam miền Trung tự nhiên", False),
    "vieneu:Thiện Minh": ("Thiện Minh", "vi", "Nam · miền Bắc · Kể chuyện", "Nhịp kể cuốn hút cho video câu chuyện", False),
    "vieneu:Ngọc Huyền": ("Ngọc Huyền", "vi", "Nữ · miền Bắc · Tự nhiên", "Nhịp đọc êm, rõ ràng", False),
    "vieneu:Mai Anh": ("Mai Anh", "vi", "Nữ · miền Bắc · Chuyên gia", "Phong cách tin tức / giải thích khoa học", False),
    "vieneu:Thùy Dung": ("Thùy Dung", "vi", "Nữ · miền Nam · Chuyên gia", "Phong cách tin tức miền Nam rõ nét", False),
}

# Chatterbox Multilingual AI (Tiếng Anh & Tây Ban Nha tự nhiên có hơi thở + nhấn nhá cảm xúc).
# Value: (name, lang, locale, hint, recommended, exag, cfg)
CHATTERBOX_VOICES = {
    "chatterbox:en:expressive": ("Chatterbox EN · Cảm xúc Ads", "en", "Hoa Kỳ · AI biểu cảm",
                                 "Nhấn mạnh Hook & chuyển đổi · rất tự nhiên", True, 0.75, 0.35),
    "chatterbox:en:natural": ("Chatterbox EN · Tự nhiên", "en", "Hoa Kỳ · AI đời thường",
                              "Nhịp nói như người thật kể chuyện (UGC)", True, 0.50, 0.50),
    "chatterbox:en:calm": ("Chatterbox EN · Chuyên gia", "en", "Hoa Kỳ · AI điềm tĩnh",
                           "Trầm tĩnh, hợp giải thích thành phần / cơ chế", False, 0.32, 0.60),
    "chatterbox:es:expressive": ("Chatterbox ES · Cảm xúc Ads", "es", "LatAm · AI biểu cảm",
                                 "Nhấn mạnh Hook & cảm xúc tự nhiên thay cho Jorge", True, 0.75, 0.35),
    "chatterbox:es:natural": ("Chatterbox ES · Tự nhiên", "es", "LatAm · AI đời thường",
                              "Nhịp nói tự nhiên như người bản xứ", True, 0.50, 0.50),
    "chatterbox:es:calm": ("Chatterbox ES · Chuyên gia", "es", "LatAm · AI điềm tĩnh",
                           "Điềm tĩnh, rõ ràng cho giải thích sản phẩm", False, 0.32, 0.60),
}

# Edge-TTS (online nhẹ, chạy ngay không cần tải model - dùng làm dự phòng hoặc nháp nhanh).
EDGE = {
    # Tiếng Việt
    "vi-VN-HoaiMyNeural": ("Hoài My (Edge)", "Việt Nam · nữ", "Online nhẹ · không cần tải model"),
    "vi-VN-NamMinhNeural": ("Nam Minh (Edge)", "Việt Nam · nam", "Online nhẹ · dự phòng"),
    # Tiếng Anh
    "en-US-AvaMultilingualNeural": ("Ava (Edge)", "Hoa Kỳ · tiếng Anh · nữ", "Online nhẹ · giọng nữ rõ ràng"),
    "en-US-AndrewMultilingualNeural": ("Andrew (Edge)", "Hoa Kỳ · tiếng Anh · nam", "Online nhẹ · giọng nam ấm"),
    "en-US-EmmaMultilingualNeural": ("Emma (Edge)", "Hoa Kỳ · tiếng Anh · nữ", "Online nhẹ · nhịp kể chuyện"),
    "en-US-GuyNeural": ("Guy (Edge)", "Hoa Kỳ · tiếng Anh · nam", "Giọng tiếng Anh cũ trong dự án mẫu"),
    # Tiếng Tây Ban Nha
    "es-PE-CamilaNeural": ("Camila (Edge)", "Peru · nữ", "Online nhẹ · tốc độ +10–12%"),
    "es-VE-PaolaNeural": ("Paola (Edge)", "Venezuela · nữ", "Online nhẹ · tông cao"),
    "es-MX-DaliaNeural": ("Dalia (Edge)", "Mexico · nữ", "Online nhẹ · nhịp nhanh"),
    "es-US-PalomaNeural": ("Paloma (Edge)", "Hoa Kỳ · Tây Ban Nha · nữ", "Online nhẹ · tông LatAm"),
    "es-MX-JorgeNeural": ("Jorge (Edge)", "Mexico · nam", "Giọng mặc định cũ trong dự án mẫu"),
    "es-US-AlonsoNeural": ("Alonso (Edge)", "Hoa Kỳ · Tây Ban Nha · nam", "Online nhẹ"),
    "es-ES-AlvaroNeural": ("Álvaro (Edge)", "Tây Ban Nha · nam", "Online nhẹ"),
}

LOCAL = {
    "piper:es_AR-daniela-high": ("Daniela (Piper)", "Argentina · nữ", "Offline CPU nhẹ · 114 MB"),
    "piper:es_MX-claude-high": ("Claude (Piper)", "Mexico", "Offline CPU nhẹ · 63 MB"),
    "piper:es_MX-ald-medium": ("Ald (Piper)", "Mexico", "Offline CPU nhẹ · 63 MB"),
    "piper:es_ES-sharvard-medium:1": ("Sharvard F (Piper)", "Tây Ban Nha · nữ", "Offline CPU nhẹ · 77 MB"),
    "piper:es_ES-sharvard-medium:0": ("Sharvard M (Piper)", "Tây Ban Nha · nam", "Offline CPU nhẹ · 77 MB"),
    "piper:es_ES-davefx-medium": ("DaveFX (Piper)", "Tây Ban Nha", "Offline CPU nhẹ · 63 MB"),
}

PACK_SPECS = {
    "pack:vieneu": {
        "engine": "vieneu",
        "name": "VieNeu-TTS v3 Turbo · Tiếng Việt AI",
        "langs": ["vi"],
        "size_mb": 390,
        "license": "Apache-2.0",
        "card": "https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo",
        "hf_repos": ("models--pnnbao-ump--VieNeu-TTS-v3-Turbo",),
        "pkg": "vieneu",
        "desc": "Giọng AI Tiếng Việt tự nhiên 48 kHz (Bắc · Trung · Nam) + nhân bản giọng 3–8 giây. Chạy tốt cả GPU NVIDIA lẫn CPU.",
    },
    "pack:chatterbox": {
        "engine": "chatterbox",
        "name": "Chatterbox Multilingual AI · Anh & Tây Ban Nha",
        "langs": ["en", "es"],
        "size_mb": 2100,
        "license": "MIT",
        "card": "https://huggingface.co/ResembleAI/chatterbox",
        "hf_repos": ("models--ResembleAI--chatterbox",),
        "pkg": "chatterbox",
        "desc": "Giọng AI tự nhiên có hơi thở, nhấn nhá cảm xúc quảng cáo + nhân bản giọng 3–8 giây cho Tiếng Anh & Tây Ban Nha.",
    },
}

DOWNLOADS = {}
DOWNLOAD_LOCK = threading.Lock()
SPEAK_LOCK = threading.Lock()
WORKER_LOCK = threading.Lock()
WORKER_IDLE_SECONDS = 1800


def ssd_tools_root():
    """Thư mục lưu runtime giọng AI trên ổ hệ thống (thường là NVMe SSD C:) để tránh nghẽn khi kho video nằm ở ổ HDD cơ."""
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    return base / "HVStudio" / "VoiceTools"


@lru_cache(maxsize=1)
def _drive_media_types():
    """Map ký tự ổ đĩa ('C', 'D'...) -> 'SSD' | 'HDD' trên Windows (chạy 1 lần, tốn ~0.3s)."""
    if os.name != "nt":
        return {}
    cmd = (
        "Get-Partition | Where-Object {$_.DriveLetter} | ForEach-Object { "
        "$d = Get-PhysicalDisk -DeviceNumber $_.DiskNumber -ErrorAction SilentlyContinue; "
        "if ($d) { \"$($_.DriveLetter)=$($d.MediaType)\" } }"
    )
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                             capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW)
        res = {}
        for line in out.stdout.splitlines():
            if "=" in line:
                drv, mtype = line.strip().split("=", 1)
                res[drv.strip().upper()] = mtype.strip().upper()
        return res
    except Exception:
        return {}


def _media_type_of(path):
    drive = Path(path).resolve().drive.rstrip(":").upper()
    return _drive_media_types().get(drive, "")


def tools_root():
    """Thư mục chứa dữ liệu giọng riêng (giọng nhân bản, piper...). Mặc định <workspace>/TOOLS."""
    override = os.environ.get("CLONE_STUDIO_VOICE_TOOLS", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    ws = getattr(studio_paths, "ROOT", None)
    if ws and Path(ws).is_dir():
        return Path(ws) / "TOOLS"
    return HERE / "data" / "voice_tools"


def _engine_has_pkg(base_dir, pkg_folder):
    py = base_dir / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.is_file():
        return False
    venv = base_dir / "venv"
    if os.name == "nt":
        return (venv / "Lib" / "site-packages" / pkg_folder).exists()
    return any(p.exists() for p in (venv / "lib").glob("python*/site-packages/" + pkg_folder))


def engine_dir_for(engine, for_install=False):
    """Chọn nơi đặt venv của engine:
    - Nếu người dùng ép CLONE_STUDIO_VOICE_TOOLS -> luôn dùng thư mục đó (giúp test độc lập).
    - Nếu bản SSD đã cài -> ưu tiên bản SSD (nạp nhanh gấp ~15-25 lần ổ HDD cơ).
    - Khi cài mới (for_install=True): nếu kho TOOLS nằm trên HDD mà ổ C: là SSD còn trống >= 20 GB -> tự cài vào SSD!
    """
    if os.environ.get("CLONE_STUDIO_VOICE_TOOLS", "").strip():
        return tools_root() / engine
    pkg = PACK_SPECS["pack:" + engine]["pkg"]
    ssd_dir = ssd_tools_root() / engine
    ws_dir = tools_root() / engine
    if _engine_has_pkg(ssd_dir, pkg):
        return ssd_dir
    if not for_install and _engine_has_pkg(ws_dir, pkg):
        return ws_dir
    if _media_type_of(ws_dir) == "HDD" and _media_type_of(ssd_dir) == "SSD" and free_disk_gb(ssd_dir) >= 20.0:
        return ssd_dir
    return ws_dir


def custom_voices_dir():
    return tools_root() / "voices" / "custom"


def _piper_roots():
    """Ưu tiên thư mục TOOLS/voices/piper mới nhưng vẫn đọc được data/voices cũ nếu đã tải trước đó."""
    return (tools_root() / "voices" / "piper", ROOT)


def _venv_python(engine, base_dir=None):
    base = (Path(base_dir) if base_dir else engine_dir_for(engine)) / "venv"
    return base / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _site_packages_has(engine, pkg_folder, base_dir=None):
    return _engine_has_pkg(Path(base_dir) if base_dir else engine_dir_for(engine), pkg_folder)


def _hf_hub_dirs():
    dirs = [tools_root() / "hf_cache" / "hub"]
    if os.environ.get("HF_HUB_CACHE"):
        dirs.append(Path(os.environ["HF_HUB_CACHE"]))
    if os.environ.get("HF_HOME"):
        dirs.append(Path(os.environ["HF_HOME"]) / "hub")
    dirs.append(Path.home() / ".cache" / "huggingface" / "hub")
    return dirs


def _hf_repo_cached(repo_dir_name):
    for hub in _hf_hub_dirs():
        snapshots = hub / repo_dir_name / "snapshots"
        if snapshots.is_dir():
            try:
                if any(snapshots.iterdir()):
                    return True
            except OSError:
                pass
    return False


def pack_installed(pack_id):
    spec = PACK_SPECS.get(pack_id)
    if not spec:
        return False
    engine = spec["engine"]
    edir = engine_dir_for(engine)
    if not _venv_python(engine, edir).is_file() or not _site_packages_has(engine, spec["pkg"], edir):
        return False
    if (edir / "ready.json").is_file():
        return True
    return all(_hf_repo_cached(repo) for repo in spec["hf_repos"])


def _system_ram_gb():
    try:
        if os.name == "nt":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024 ** 3), 1)
        elif sys.platform == "darwin":
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=3).strip()
            return round(int(out) / (1024 ** 3), 1)
        else:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if pages > 0 and page_size > 0:
                return round((pages * page_size) / (1024 ** 3), 1)
    except Exception:
        pass
    return 0.0


def free_disk_gb(folder=None):
    target = Path(folder or tools_root())
    while not target.exists() and target.parent != target:
        target = target.parent
    try:
        return round(shutil.disk_usage(target).free / (1024 ** 3), 1)
    except OSError:
        return 0.0


@lru_cache(maxsize=1)
def hardware_info():
    gpu_name, vram_mb = "", 0
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW,
        )
        if out.returncode == 0 and out.stdout.strip():
            first = out.stdout.strip().splitlines()[0].split(",")
            gpu_name = first[0].strip()
            vram_mb = int(float(first[1].strip())) if len(first) > 1 else 0
    except Exception:
        pass
    apple_silicon = sys.platform == "darwin" and platform.machine() == "arm64"
    accel = "cuda" if gpu_name else ("mps" if apple_silicon else "cpu")
    return {
        "accel": accel,
        "gpu": gpu_name or ("Apple Silicon GPU" if apple_silicon else ""),
        "vram_mb": vram_mb,
        "ram_gb": _system_ram_gb(),
        "cpu_cores": os.cpu_count() or 2,
    }


def assess_pack_hardware(pack_id, hw=None, free_gb=None, already_installed=False):
    """Đánh giá cấu hình máy cho từng bộ model AI; trả {'level': ''|'warn'|'danger'|'block', 'warning': str}."""
    hw = hw or hardware_info()
    if free_gb is None:
        free_gb = free_disk_gb()
    accel = hw.get("accel", "cpu")
    vram_mb = int(hw.get("vram_mb") or 0)
    ram_gb = float(hw.get("ram_gb") or 0)
    cores = int(hw.get("cpu_cores") or 2)

    min_disk = 5.5 if pack_id == "pack:chatterbox" else 2.0
    if not already_installed and 0 < free_gb < min_disk:
        return {
            "level": "block",
            "warning": f"Ổ đĩa chỉ còn {free_gb:.1f} GB trống (cần ít nhất {min_disk:g} GB để tải & cài bộ giọng này).",
        }

    if pack_id == "pack:chatterbox":
        if accel == "cpu" and 0 < ram_gb < 7.5:
            return {
                "level": "danger",
                "warning": f"Máy yếu (không có GPU rời, RAM {ram_gb:.1f} GB < 8 GB): cài Chatterbox dễ treo máy hoặc tràn RAM. Khuyên dùng giọng Edge online hoặc Piper nhẹ bên dưới.",
            }
        if accel == "cpu":
            return {
                "level": "warn",
                "warning": "Máy không có GPU NVIDIA / Apple Silicon (chạy CPU): Chatterbox sẽ đọc khá chậm (~25–45 giây/câu). Nếu cần dựng nhanh nên chọn giọng Edge online hoặc Piper.",
            }
        if accel == "cuda" and 0 < vram_mb < 3800:
            return {
                "level": "warn",
                "warning": f"Card rời chỉ có {vram_mb / 1024:.1f} GB VRAM (khuyến nghị ≥ 4 GB cho Chatterbox): có thể thiếu VRAM khi vừa dựng video vừa đọc.",
            }
        if 0 < ram_gb < 7.5:
            return {
                "level": "warn",
                "warning": f"RAM máy chỉ có {ram_gb:.1f} GB (khuyến nghị ≥ 8–16 GB): mở model AI lớn có thể làm máy chậm khi xuất video.",
            }
    elif pack_id == "pack:vieneu":
        if (0 < ram_gb < 5.5) or (accel == "cpu" and cores <= 2):
            return {
                "level": "danger",
                "warning": f"Máy quá yếu (RAM {ram_gb:.1f} GB · {cores} luồng CPU): chạy model AI tại chỗ dễ đơ máy. Nên dùng giọng Hoài My / Nam Minh (Edge online) không tốn cấu hình.",
            }
        if accel == "cpu" and ((0 < ram_gb < 7.5) or cores <= 4):
            return {
                "level": "warn",
                "warning": f"Máy không có GPU rời ({cores} luồng CPU · RAM {ram_gb:.1f} GB): VieNeu sẽ chạy chế độ CPU ONNX (~8–15 giây/câu).",
            }
    return {"level": "", "warning": ""}


def voice_lang(voice):
    voice = str(voice or "")
    if voice.startswith("vieneu:") or voice.startswith("vi-"):
        return "vi"
    if voice.startswith("chatterbox:en:") or voice.startswith("en-"):
        return "en"
    return "es"


def is_local_voice(voice):
    return str(voice or "").startswith(("piper:", "vieneu:", "chatterbox:"))


def load_custom_voices():
    idx = custom_voices_dir() / "index.json"
    try:
        items = json.loads(idx.read_text(encoding="utf-8-sig")) if idx.is_file() else []
    except (OSError, ValueError):
        items = []
    valid = []
    for item in items if isinstance(items, list) else []:
        cid = str(item.get("id") or "")
        wav = custom_voices_dir() / f"{cid}.wav"
        if re.fullmatch(r"[a-z0-9_-]{3,40}", cid) and wav.is_file():
            valid.append({"id": cid, "name": str(item.get("name") or cid)[:60],
                          "duration": float(item.get("duration") or 0), "path": str(wav)})
    return valid


def _custom_voice_map():
    mapping = {}
    for item in load_custom_voices():
        cid, name, path, dur = item["id"], item["name"], item["path"], item["duration"]
        hint = f"Giọng nhân bản từ mẫu ({dur:.1f}s)" if dur else "Giọng nhân bản từ mẫu của bạn"
        mapping[f"vieneu:clone:{cid}"] = {
            "name": f"🎤 {name}", "lang": "vi", "locale": "Tiếng Việt · Nhân bản giọng",
            "hint": hint, "engine": "vieneu", "pack": "pack:vieneu", "ref": path, "custom_id": cid,
        }
        mapping[f"chatterbox:en:clone:{cid}"] = {
            "name": f"🎤 {name} (EN)", "lang": "en", "locale": "Tiếng Anh · Nhân bản giọng",
            "hint": hint, "engine": "chatterbox", "pack": "pack:chatterbox", "ref": path, "custom_id": cid,
        }
        mapping[f"chatterbox:es:clone:{cid}"] = {
            "name": f"🎤 {name} (ES)", "lang": "es", "locale": "Tây Ban Nha · Nhân bản giọng",
            "hint": hint, "engine": "chatterbox", "pack": "pack:chatterbox", "ref": path, "custom_id": cid,
        }
    return mapping


def has_voice(voice):
    if not isinstance(voice, str) or not voice:
        return False
    return (voice in VIENEU_VOICES or voice in CHATTERBOX_VOICES
            or voice in EDGE or voice in LOCAL or voice in _custom_voice_map())


def voice_ready(voice):
    if voice in EDGE:
        return True
    if voice in LOCAL:
        return installed(voice.split(":")[1])
    if voice in VIENEU_VOICES:
        return pack_installed("pack:vieneu")
    if voice in CHATTERBOX_VOICES:
        return pack_installed("pack:chatterbox")
    custom = _custom_voice_map().get(voice)
    if custom:
        return pack_installed(custom["pack"])
    return False


def default_voice_for(lang="es"):
    if lang == "vi":
        ok = pack_installed("pack:vieneu") and assess_pack_hardware("pack:vieneu", already_installed=True)["level"] != "danger"
        return "vieneu:Trúc Ly" if ok else "vi-VN-HoaiMyNeural"
    if lang == "en":
        ok = pack_installed("pack:chatterbox") and assess_pack_hardware("pack:chatterbox", already_installed=True)["level"] != "danger"
        return "chatterbox:en:expressive" if ok else "en-US-AvaMultilingualNeural"
    ok = pack_installed("pack:chatterbox") and assess_pack_hardware("pack:chatterbox", already_installed=True)["level"] != "danger"
    return "chatterbox:es:expressive" if ok else "es-MX-JorgeNeural"


def add_custom_voice(raw_bytes, filename, label=""):
    if not raw_bytes or len(raw_bytes) > 40 * 1024 * 1024:
        raise ValueError("File mẫu giọng cần từ 1 KB đến 40 MB.")
    ext = Path(filename or "sample.wav").suffix.lower()
    if ext not in (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mov", ".webm"):
        raise ValueError("Chọn file âm thanh hoặc video ngắn (.wav, .mp3, .m4a, .mp4…).")
    clean_label = " ".join(str(label or Path(filename or "Giọng mới").stem).split())[:50] or "Giọng nhân bản"
    cid = "v_" + uuid.uuid4().hex[:8]
    folder = custom_voices_dir()
    folder.mkdir(parents=True, exist_ok=True)
    out_wav = folder / f"{cid}.wav"
    with tempfile.TemporaryDirectory(prefix="clone-voice-") as tmpd:
        src = Path(tmpd) / ("input" + ext)
        src.write_bytes(raw_bytes)
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
             "-vn", "-ac", "1", "-ar", "24000", "-t", "12",
             "-af", "highpass=f=70,silenceremove=start_periods=1:start_silence=0.1:start_threshold=-42dB",
             str(out_wav)],
            capture_output=True, text=True, timeout=45, creationflags=NO_WINDOW,
        )
        if res.returncode != 0 or not out_wav.is_file():
            raise ValueError("Không tách được giọng từ file này. Hãy chọn đoạn ghi âm rõ lời.")
    try:
        with wave.open(str(out_wav), "rb") as wf:
            dur = wf.getnframes() / float(wf.getframerate() or 24000)
    except Exception:
        out_wav.unlink(missing_ok=True)
        raise ValueError("File âm thanh mẫu không hợp lệ.")
    if dur < 1.8:
        out_wav.unlink(missing_ok=True)
        raise ValueError(f"Mẫu giọng quá ngắn ({dur:.1f}s). Cần đoạn nói rõ từ 3 đến 10 giây.")
    items = load_custom_voices()
    items.insert(0, {"id": cid, "name": clean_label, "duration": round(dur, 1)})
    _save_custom_index(items)
    return {"ok": True, "id": cid, "name": clean_label, "duration": round(dur, 1),
            "voices": {"vi": f"vieneu:clone:{cid}", "en": f"chatterbox:en:clone:{cid}", "es": f"chatterbox:es:clone:{cid}"}}


def delete_custom_voice(cid):
    cid = str(cid or "").strip()
    items = load_custom_voices()
    kept = [x for x in items if x["id"] != cid]
    if len(kept) == len(items):
        raise ValueError("Không tìm thấy giọng nhân bản này.")
    (custom_voices_dir() / f"{cid}.wav").unlink(missing_ok=True)
    _save_custom_index(kept)
    return {"ok": True, "deleted": cid}


def _save_custom_index(items):
    folder = custom_voices_dir()
    folder.mkdir(parents=True, exist_ok=True)
    idx = folder / "index.json"
    pending = folder / "index.pending.json"
    clean = [{"id": x["id"], "name": x["name"], "duration": x.get("duration", 0)} for x in items]
    pending.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(pending, idx)


def model_paths(model):
    for base in _piper_roots():
        d = base / model
        w, c = d / (model + ".onnx"), d / (model + ".onnx.json")
        if w.is_file() and c.is_file():
            return w, c
    target = _piper_roots()[0] / model
    return target / (model + ".onnx"), target / (model + ".onnx.json")


def installed(model):
    if model in PACK_SPECS:
        return pack_installed(model)
    if model not in MODELS:
        return False
    weights, config = model_paths(model)
    try:
        return weights.stat().st_size == MODELS[model][2] and 0 < config.stat().st_size < 128 * 1024
    except OSError:
        return False


def _pack_status(pack_id):
    spec = PACK_SPECS[pack_id]
    engine = spec["engine"]
    boost_id = "boost:" + engine
    dl = DOWNLOADS.get(boost_id) if DOWNLOADS.get(boost_id, {}).get("state") == "downloading" else DOWNLOADS.get(pack_id, {})
    ready = pack_installed(pack_id) and DOWNLOADS.get(boost_id, {}).get("state") != "downloading"
    state = "ready" if ready else dl.get("state", "missing")
    edir = engine_dir_for(engine)
    disk_type = _media_type_of(edir)
    ssd_dir = ssd_tools_root() / engine
    can_boost_ssd = (
        ready and not os.environ.get("CLONE_STUDIO_VOICE_TOOLS", "").strip()
        and disk_type == "HDD" and _media_type_of(ssd_dir) == "SSD" and free_disk_gb(ssd_dir) >= 15.0
    )
    check = assess_pack_hardware(pack_id, already_installed=ready)
    warm = _ACTIVE_WORKER.get("engine") == engine and _ACTIVE_WORKER.get("proc") is not None and _ACTIVE_WORKER["proc"].poll() is None
    warming = _WARMING.get("engine") == engine
    return {
        "id": pack_id,
        "engine": engine,
        "name": spec["name"],
        "langs": spec["langs"],
        "size": spec["size_mb"] * 1000 * 1000,
        "size_mb": spec["size_mb"],
        "license": spec["license"],
        "card": spec["card"],
        "desc": spec["desc"],
        "folder": str(edir),
        "disk_type": disk_type,
        "can_boost_ssd": can_boost_ssd,
        "boost_id": boost_id if can_boost_ssd else "",
        "ssd_target": str(ssd_dir) if can_boost_ssd else "",
        "warm": warm,
        "warming": warming,
        "state": state,
        "warn_level": check["level"],
        "warning": check["warning"],
        **({k: dl[k] for k in ("percent", "stage", "error") if k in dl} if not ready else {}),
    }


def catalog():
    packs = [_pack_status(pid) for pid in ("pack:vieneu", "pack:chatterbox")]
    pack_map = {p["id"]: p for p in packs}
    voices = []

    # 0) Giọng nhân bản của người dùng (đưa lên đầu mỗi ngôn ngữ để chọn ngay)
    for vid, meta in _custom_voice_map().items():
        p = pack_map[meta["pack"]]
        voices.append({
            "id": vid, "name": meta["name"], "lang": meta["lang"], "locale": meta["locale"],
            "hint": meta["hint"], "engine": meta["engine"], "tier": "ai", "model": meta["pack"],
            "size": p["size"], "license": "Giọng riêng", "card": p["card"], "recommended": True,
            "custom_id": meta["custom_id"], "state": p["state"],
            **({k: p[k] for k in ("percent", "stage", "error") if k in p}),
        })

    # 1) VieNeu-TTS v3 Turbo (Tiếng Việt AI tự nhiên)
    p_vn = pack_map["pack:vieneu"]
    for key, (name, lang, locale, hint, rec) in VIENEU_VOICES.items():
        voices.append({
            "id": key, "name": name, "lang": lang, "locale": locale, "hint": hint,
            "engine": "vieneu", "tier": "ai", "model": "pack:vieneu",
            "size": p_vn["size"], "license": p_vn["license"], "card": p_vn["card"],
            "recommended": rec, "state": p_vn["state"],
            **({k: p_vn[k] for k in ("percent", "stage", "error") if k in p_vn}),
        })

    # 2) Chatterbox Multilingual AI (Tiếng Anh & Tây Ban Nha tự nhiên)
    p_cb = pack_map["pack:chatterbox"]
    for key, (name, lang, locale, hint, rec, *_params) in CHATTERBOX_VOICES.items():
        voices.append({
            "id": key, "name": name, "lang": lang, "locale": locale, "hint": hint,
            "engine": "chatterbox", "tier": "ai", "model": "pack:chatterbox",
            "size": p_cb["size"], "license": p_cb["license"], "card": p_cb["card"],
            "recommended": rec, "state": p_cb["state"],
            **({k: p_cb[k] for k in ("percent", "stage", "error") if k in p_cb}),
        })

    # 3) Piper Offline CPU nhẹ
    for key, (name, locale, hint) in LOCAL.items():
        model = key.split(":")[1]
        folder, license_name, size, *_ = MODELS[model]
        download = DOWNLOADS.get(model, {})
        ready = installed(model)
        voices.append({
            "id": key, "name": name, "lang": "es", "locale": locale, "hint": hint,
            "engine": "piper", "tier": "offline", "model": model, "size": size,
            "license": license_name, "card": f"{HF}/blob/{REVISION}/{folder}/MODEL_CARD",
            "recommended": False,
            **(dict(state="ready") if ready else dict(state="missing") | download),
        })

    # 4) Edge-TTS Online dự phòng
    for key, (name, locale, hint) in EDGE.items():
        voices.append({
            "id": key, "name": name, "lang": voice_lang(key), "locale": locale, "hint": hint,
            "engine": "edge", "tier": "online", "state": "ready", "recommended": False,
        })

    hw = {**hardware_info(), "free_gb": free_disk_gb()}
    return {
        "voices": voices,
        "packs": packs,
        "languages": LANGUAGES,
        "samples": SAMPLES,
        "sample": SAMPLE_TEXT,
        "tools_dir": str(tools_root()),
        "hardware": hw,
        "custom_voices": load_custom_voices(),
        "defaults": {lang["id"]: default_voice_for(lang["id"]) for lang in LANGUAGES},
    }


# ------------------------------------------------------------------ 1-Click Installer (Packs & Piper)
def _find_base_python():
    candidates = []
    if not getattr(sys, "frozen", False) and Path(sys.executable).is_file():
        candidates.append([sys.executable])
    if os.name == "nt":
        for ver in ("-3.12", "-3.11", "-3.10"):
            if shutil.which("py"):
                candidates.append(["py", ver])
        for name in ("python", "python3"):
            if shutil.which(name):
                candidates.append([name])
    else:
        for name in ("python3.12", "python3.11", "python3.10", "python3"):
            if shutil.which(name):
                candidates.append([name])
    for cmd in candidates:
        try:
            r = subprocess.run([*cmd, "-c", "import sys, venv; assert (3,10)<=sys.version_info[:2]<=(3,13)"],
                               capture_output=True, timeout=8, creationflags=NO_WINDOW)
            if r.returncode == 0:
                return cmd
        except Exception:
            continue
    raise RuntimeError("Cần Python 3.10–3.12 trên máy để tạo môi trường model giọng AI.")


def _set_dl(model, state, percent=None, stage=None, error=None):
    entry = {"state": state}
    if percent is not None:
        entry["percent"] = percent
    if stage:
        entry["stage"] = stage
    if error:
        entry["error"] = error
    DOWNLOADS[model] = entry


def _run_pip(py, args, model, pct, stage, timeout=1800):
    _set_dl(model, "downloading", pct, stage)
    env = {**os.environ, "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONUTF8": "1"}
    res = subprocess.run([str(py), "-m", "pip", "install", "--no-input", *args],
                         capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=timeout, env=env, creationflags=NO_WINDOW)
    if res.returncode != 0:
        tail = (res.stderr.strip() or res.stdout.strip())[-450:]
        raise RuntimeError(f"Lỗi cài thư viện ({stage}): {tail}")


def _install_pack(pack_id, force_ssd=False, status_key=None):
    skey = status_key or pack_id
    spec = PACK_SPECS[pack_id]
    engine = spec["engine"]
    engine_dir = (ssd_tools_root() / engine) if force_ssd else engine_dir_for(engine, for_install=True)
    engine_dir.mkdir(parents=True, exist_ok=True)
    py = _venv_python(engine, engine_dir)
    hw = hardware_info()

    if not py.is_file():
        _set_dl(skey, "downloading", 8, "Đang tạo môi trường Python trên ổ tốc độ cao…")
        base_py = _find_base_python()
        res = subprocess.run([*base_py, "-m", "venv", str(engine_dir / "venv")],
                             capture_output=True, text=True, timeout=180, creationflags=NO_WINDOW)
        if res.returncode != 0 or not py.is_file():
            raise RuntimeError("Không tạo được venv trong " + str(engine_dir))

    if not _site_packages_has(engine, spec["pkg"], engine_dir):
        _run_pip(py, ["--upgrade", "pip", "setuptools", "wheel"], skey, 16, "Chuẩn bị bộ cài…", timeout=300)
        if engine == "vieneu":
            if hw["accel"] == "cuda":
                try:
                    _run_pip(py, ["torch", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cu128"],
                             skey, 35, "Đang cài PyTorch GPU CUDA trên SSD cho VieNeu…")
                except Exception:
                    _run_pip(py, ["torch", "torchaudio", "--index-url", "https://download.pytorch.org/whl/cu124"],
                             skey, 35, "Đang cài PyTorch GPU CUDA (cu124)…")
            _run_pip(py, ["vieneu", "soundfile", "onnxruntime"], skey, 65, "Đang cài VieNeu-TTS v3 Turbo…")
        else:
            if hw["accel"] == "cuda":
                _run_pip(py, ["torch==2.6.0", "torchaudio==2.6.0", "--index-url", "https://download.pytorch.org/whl/cu124"],
                         skey, 35, "Đang cài PyTorch GPU CUDA trên SSD cho Chatterbox…")
            _run_pip(py, ["chatterbox-tts", "peft"], skey, 65, "Đang cài Chatterbox Multilingual…")

    _set_dl(skey, "downloading", 85, "Đang xác minh & nạp model giọng AI…")
    cached = all(_hf_repo_cached(repo) for repo in spec["hf_repos"])
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}
    if cached:
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    else:
        hf_local = (ssd_tools_root() if _media_type_of(ssd_tools_root()) == "SSD" else tools_root()) / "hf_cache"
        hf_local.mkdir(parents=True, exist_ok=True)
        env["HF_HOME"] = str(hf_local)

    _close_worker()
    worker = HERE / "voice_worker.py"
    res = subprocess.run([str(py), "-X", "utf8", str(worker), engine, "--warmup"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=1800, env=env, creationflags=NO_WINDOW)
    if res.returncode != 0:
        tail = (res.stderr.strip() or res.stdout.strip())[-450:]
        raise RuntimeError(f"Không nạp được model {engine}: {tail}")
    (engine_dir / "ready.json").write_text(
        json.dumps({"engine": engine, "ready_at": time.time(), "accel": hw["accel"]}, indent=2),
        encoding="utf-8",
    )


def _fetch_file(url, path, expected, max_size, progress=None):
    digest = hashlib.md5()
    size = 0
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "HVStudio/1.0"})
            with urllib.request.urlopen(request, timeout=35) as stream:
                while chunk := stream.read(128 * 1024):
                    size += len(chunk)
                    if size > max_size:
                        raise RuntimeError("Tệp tải về vượt kích thước trong thư viện.")
                    digest.update(chunk)
                    tmp.write(chunk)
                    if progress:
                        progress(size)
            if digest.hexdigest() != expected:
                raise RuntimeError("Tệp tải về không khớp checksum của model.")
            tmp.close()
            os.replace(pending, path)
        finally:
            tmp.close()
            pending.unlink(missing_ok=True)


def download_model(model):
    if model in ("boost:vieneu", "boost:chatterbox"):
        eng = model.split(":", 1)[1]
        _install_pack("pack:" + eng, force_ssd=True, status_key=model)
        return
    if model in PACK_SPECS:
        if pack_installed(model):
            return
        _install_pack(model)
        return
    folder, _, size, model_hash, config_hash = MODELS[model]
    if installed(model):
        return
    weights, config = model_paths(model)
    weights.parent.mkdir(parents=True, exist_ok=True)
    root = f"{HF}/resolve/{REVISION}/{folder}"
    _fetch_file(f"{root}/{config.name}", config, config_hash, 128 * 1024)
    _fetch_file(f"{root}/{weights.name}", weights, model_hash, size,
                lambda got: _set_dl(model, "downloading", min(99, round(got / size * 100)), "Đang tải model Piper…"))


def _download_job(model):
    try:
        download_model(model)
        _set_dl(model, "ready")
    except Exception as exc:
        _set_dl(model, "error", error=str(exc))


def start_download(model):
    boost = model in ("boost:vieneu", "boost:chatterbox")
    if model not in MODELS and model not in PACK_SPECS and not boost:
        raise ValueError("Model này chưa có trong thư viện Studio.")
    with DOWNLOAD_LOCK:
        if not boost and installed(model):
            return {"state": "ready"}
        if model in PACK_SPECS:
            chk = assess_pack_hardware(model, already_installed=False)
            if chk["level"] == "block":
                raise ValueError(chk["warning"])
        if DOWNLOADS.get(model, {}).get("state") != "downloading":
            stage = "Đang chuyển bộ giọng sang ổ SSD tốc độ cao…" if boost else (
                "Đang khởi tạo cài đặt…" if model in PACK_SPECS else "Đang tải model…"
            )
            _set_dl(model, "downloading", 1, stage)
            threading.Thread(target=_download_job, args=(model,), daemon=True).start()
        return DOWNLOADS[model]


# ------------------------------------------------------------------ Persistent Worker & Pre-warm
_ACTIVE_WORKER = {"engine": None, "proc": None, "last_used": 0.0}
_WARMING = {"engine": None}


def _worker_log_path(engine):
    folder = HERE / "build"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"voice_worker_{engine}.log"


def _read_worker_err(engine):
    p = _worker_log_path(engine)
    try:
        return p.read_text(encoding="utf-8", errors="replace").strip()[-500:] if p.is_file() else ""
    except OSError:
        return ""


def _close_worker_unlocked():
    proc = _ACTIVE_WORKER.get("proc")
    log_fp = _ACTIVE_WORKER.pop("log_fp", None)
    _ACTIVE_WORKER["engine"] = None
    _ACTIVE_WORKER["proc"] = None
    if proc is not None and proc.poll() is None:
        try:
            proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
            proc.stdin.flush()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    if log_fp is not None:
        try:
            log_fp.close()
        except Exception:
            pass


def _close_worker():
    with WORKER_LOCK:
        _close_worker_unlocked()


def _idle_watchdog():
    while True:
        time.sleep(30)
        with WORKER_LOCK:
            proc = _ACTIVE_WORKER.get("proc")
            if proc is not None and time.time() - _ACTIVE_WORKER["last_used"] > WORKER_IDLE_SECONDS:
                _close_worker_unlocked()


threading.Thread(target=_idle_watchdog, daemon=True).start()


def _ensure_worker_unlocked(engine):
    proc = _ACTIVE_WORKER.get("proc")
    if _ACTIVE_WORKER.get("engine") == engine and proc is not None and proc.poll() is None:
        _ACTIVE_WORKER["last_used"] = time.time()
        return proc
    _close_worker_unlocked()
    py = _venv_python(engine)
    if not py.is_file():
        raise RuntimeError(f"Bộ giọng {engine} chưa được cài. Hãy bấm nút “Cài model 1-click” trong mục Giọng đọc.")
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}
    spec = PACK_SPECS["pack:" + engine]
    if all(_hf_repo_cached(r) for r in spec["hf_repos"]):
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    for hf_cand in (ssd_tools_root() / "hf_cache", tools_root() / "hf_cache"):
        if (hf_cand / "hub").is_dir() and not all(
            (Path.home() / ".cache" / "huggingface" / "hub" / r / "snapshots").is_dir() for r in spec["hf_repos"]
        ):
            env["HF_HOME"] = str(hf_cand)
            break
    log_fp = open(_worker_log_path(engine), "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        [str(py), "-X", "utf8", str(HERE / "voice_worker.py"), engine],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log_fp,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
        env=env, creationflags=NO_WINDOW,
    )
    line = proc.stdout.readline().strip()
    if not line:
        log_fp.flush()
        err = _read_worker_err(engine)
        proc.kill()
        log_fp.close()
        raise RuntimeError(f"Worker giọng {engine} không khởi động được: {err}")
    hello = json.loads(line)
    if not hello.get("ready"):
        proc.kill()
        log_fp.close()
        raise RuntimeError(hello.get("error") or f"Không nạp được model {engine}.")
    _ACTIVE_WORKER.update(engine=engine, proc=proc, log_fp=log_fp, last_used=time.time())
    return proc


def prewarm(voice_or_engine):
    """Nạp ngầm worker giọng AI lên GPU ở luồng nền ngay khi người dùng mở mục Giọng đọc — tới lúc bấm Đọc/Dựng là chạy tức thì."""
    s = str(voice_or_engine or "")
    if s in ("vieneu", "chatterbox"):
        engine = s
    elif s.startswith("vieneu:"):
        engine = "vieneu"
    elif s.startswith("chatterbox:"):
        engine = "chatterbox"
    else:
        return {"ok": False, "reason": "not_neural"}
    if not pack_installed("pack:" + engine):
        return {"ok": False, "reason": "not_installed"}
    if _ACTIVE_WORKER.get("engine") == engine and _ACTIVE_WORKER.get("proc") is not None and _ACTIVE_WORKER["proc"].poll() is None:
        _ACTIVE_WORKER["last_used"] = time.time()
        return {"ok": True, "state": "warm", "engine": engine}
    if _WARMING.get("engine") == engine:
        return {"ok": True, "state": "warming", "engine": engine}

    def _bg():
        _WARMING["engine"] = engine
        try:
            with WORKER_LOCK:
                _ensure_worker_unlocked(engine)
        except Exception:
            pass
        finally:
            if _WARMING.get("engine") == engine:
                _WARMING["engine"] = None

    threading.Thread(target=_bg, daemon=True).start()
    return {"ok": True, "state": "warming", "engine": engine}


def _worker_infer(engine, payload):
    with WORKER_LOCK:
        proc = _ensure_worker_unlocked(engine)
        try:
            proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            reply_line = proc.stdout.readline().strip()
        except Exception as exc:
            _close_worker_unlocked()
            raise RuntimeError(f"Mất kết nối với bộ đọc {engine}: {exc}") from exc
        if not reply_line:
            err = _read_worker_err(engine)
            _close_worker_unlocked()
            raise RuntimeError(f"Bộ đọc {engine} dừng đột ngột: {err}")
        _ACTIVE_WORKER["last_used"] = time.time()
        reply = json.loads(reply_line)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error") or f"Lỗi tổng hợp giọng {engine}.")
        return reply


def rate_percent(rate):
    match = re.fullmatch(r"([+-]?\d{1,3})%?", str(rate or "+0%").strip())
    return max(-50, min(100, int(match[1]))) if match else 0


def _atempo_chain(factor):
    """FFmpeg atempo nhận 0.5..2.0 mỗi mắt xích."""
    parts = []
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        parts.append("atempo=0.5")
        factor /= 0.5
    parts.append(f"atempo={factor:.4f}")
    return ",".join(parts)


def _apply_rate_wav(src_wav, target_wav, pct):
    if pct == 0:
        shutil.copyfile(src_wav, target_wav)
        return
    factor = max(0.5, min(2.0, 1.0 + pct / 100.0))
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src_wav),
         "-af", _atempo_chain(factor), str(target_wav)],
        capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW,
    )
    if res.returncode != 0:
        raise RuntimeError("Không chỉnh được tốc độ giọng đọc: " + res.stderr.strip()[-200:])


@lru_cache(maxsize=2)
def get_piper_voice(model):
    from piper import PiperVoice

    if not installed(model):
        raise RuntimeError("Model Piper chưa tải xong. Mở mục Giọng đọc để bấm Tải model 1-click.")
    weights, config = model_paths(model)
    with config.open(encoding="utf-8") as stream:
        settings = json.load(stream).get("inference", {})
    return PiperVoice.load(weights, config_path=config), settings


def _synthesize_neural(text, voice, rate, target):
    custom = _custom_voice_map().get(voice)
    if custom:
        engine = custom["engine"]
        payload = {"text": text, "ref": custom["ref"]}
        if engine == "chatterbox":
            payload.update(lang=custom["lang"], exag=0.62, cfg=0.42)
    elif voice in VIENEU_VOICES:
        engine = "vieneu"
        payload = {"text": text, "voice": voice.split(":", 1)[1]}
    elif voice in CHATTERBOX_VOICES:
        engine = "chatterbox"
        _, lang, _, _, _, exag, cfg = CHATTERBOX_VOICES[voice]
        payload = {"text": text, "lang": lang, "exag": exag, "cfg": cfg}
    else:
        raise ValueError("Giọng AI này chưa có trong thư viện Studio.")

    if not pack_installed("pack:" + engine):
        raise RuntimeError(f"Model {PACK_SPECS['pack:' + engine]['name']} chưa cài. Hãy bấm nút “⬇ Cài model 1-click”.")

    RAW_CACHE.mkdir(parents=True, exist_ok=True)
    raw_key = hashlib.md5(json.dumps({"v": voice, **payload}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    raw_wav = RAW_CACHE / f"{raw_key}.wav"
    if not raw_wav.is_file() or raw_wav.stat().st_size < 256:
        with tempfile.NamedTemporaryFile(dir=RAW_CACHE, suffix=".wav", delete=False) as tmp:
            pending = Path(tmp.name)
        try:
            _worker_infer(engine, {**payload, "out": str(pending)})
            if not pending.is_file() or pending.stat().st_size < 256:
                raise RuntimeError("File giọng tạo ra bị rỗng.")
            os.replace(pending, raw_wav)
        finally:
            pending.unlink(missing_ok=True)
    _apply_rate_wav(raw_wav, target, rate_percent(rate))


def synthesize(text, voice, rate, target):
    if str(voice or "").startswith(("vieneu:", "chatterbox:")):
        _synthesize_neural(text, voice, rate, target)
        return

    from piper import SynthesisConfig

    if voice not in LOCAL:
        raise ValueError("Giọng này chưa có trong thư viện Studio.")
    _, model, *speaker = voice.split(":")
    with SPEAK_LOCK:
        piper_voice, settings = get_piper_voice(model)
        syn = SynthesisConfig(speaker_id=int(speaker[0]) if speaker else None,
                              length_scale=settings.get("length_scale", 1.0) / (1 + rate_percent(rate) / 100),
                              normalize_audio=False)
        with wave.open(str(target), "wb") as output:
            piper_voice.synthesize_wav(text, output, syn_config=syn)
