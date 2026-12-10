"""Persist project JSON atomically and use portable references for media."""
import json
import os
from pathlib import Path
import tempfile

import studio_paths


def portable(value):
    """Encode only explicit media paths. Leave URLs, library rels and text alone."""
    if isinstance(value, list):
        return [portable(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key: studio_paths.portable_media_path(item)
        if key in ("path", "avatar", "avatar_path") and isinstance(item, str)
        else portable(item)
        for key, item in value.items()
    }


def write(path, project):
    target = Path(path)
    pending = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, suffix=".tmp", delete=False
        ) as stream:
            pending = Path(stream.name)
            json.dump(portable(project), stream, ensure_ascii=False, indent=1)
        os.replace(pending, target)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
