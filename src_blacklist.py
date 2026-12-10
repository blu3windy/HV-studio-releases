"""Global per-machine Source Blacklist (`app/data/src_blacklist.json`).

Marks bad / watermarked / off-brand footage IDs once so `auto_fill()`, `/api/library`, Easy mode,
and AI video editors automatically skip them across all future Ads & Organic projects.
Works cleanly on both owner and public builds (independent of Ads Monitor).
"""
import json
import os
import time
from pathlib import Path

STORE = Path(__file__).resolve().parent / "data" / "src_blacklist.json"


def _read():
    if not STORE.is_file():
        return {}
    try:
        d = json.loads(STORE.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STORE)


def all_entries():
    return _read()


def blocked_ids():
    return set(_read().keys())


def is_blocked(item_id):
    return str(item_id or "") in _read()


def set_blocked(item_id, blocked=True, reason="", name=""):
    key = str(item_id or "").strip()
    if not key:
        raise ValueError("Thiếu mã clip.")
    data = _read()
    if blocked:
        data[key] = {
            "id": key,
            "name": str(name or "")[:120],
            "reason": str(reason or "Đánh dấu né").strip()[:200],
            "updated": time.time(),
        }
    else:
        data.pop(key, None)
    _write(data)
    return {"ok": True, "id": key, "blocked": bool(blocked), "entry": data.get(key), "total": len(data)}
