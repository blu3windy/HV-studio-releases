"""Copy uploaded sources into categorized media folders and index them."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.parse

import ai_scene
import categories
import index_library
from studio_paths import DEFAULT_PRODUCT, PRODUCTS, ROOT, abs_of, product_folder

FOLDERS = categories.FOLDERS   # same folder layout for every product
LIMIT = 500 * 1024 * 1024


def receive(stream, length, headers):
    if not 0 < length <= LIMIT:
        raise ValueError("Mỗi file phải từ 1 byte đến 500 MB")
    metadata = json.loads(urllib.parse.unquote(headers.get("X-Media-Meta", "{}")))
    category = metadata.get("cat", "other")
    if category not in FOLDERS:
        raise ValueError("Nhóm thư viện không hợp lệ")
    original = Path(urllib.parse.unquote(headers.get("X-Filename", ""))).name
    extension = Path(original).suffix.lower()
    if extension not in index_library.VID + index_library.IMG:
        raise ValueError("Chọn video MP4/MOV/MKV/M4V/WebM hoặc ảnh JPG/PNG/WebP")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(metadata.get("name") or original)).strip(" .")
    stem = Path(name).stem[:120] or "source"
    if stem.upper().split(".")[0] in {"CON", "PRN", "AUX", "NUL", *("COM"+str(i) for i in range(1,10)), *("LPT"+str(i) for i in range(1,10))}:
        stem = "_" + stem
    tags = metadata.get("tags", [])
    if not isinstance(tags, list) or len(tags) > 30:
        raise ValueError("Tối đa 30 tag cho mỗi file")
    tags = list(dict.fromkeys(str(t).strip()[:60] for t in tags if str(t).strip()))
    product = metadata.get("product") or DEFAULT_PRODUCT
    if product not in PRODUCTS:
        raise ValueError("Sản phẩm không hợp lệ")
    folder = product_folder(product, category).resolve()
    if not folder.is_relative_to(PRODUCTS[product]["sources"].resolve()):
        raise ValueError("Thư mục kho không hợp lệ")
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=folder, suffix=extension, delete=False) as target:
        pending = Path(target.name)
        try:
            remaining = length
            while remaining:
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ValueError("File tải lên chưa đầy đủ")
                target.write(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
        except Exception:
            target.close()
            pending.unlink(missing_ok=True)
            raise
    destination = None
    created = False
    try:
        with ai_scene.LOCK:
            checksum = digest.hexdigest()
            # A retry or repeat import reuses the indexed copy and keeps its ID.
            existing = next((item for item in index_library.read_index()
                             if item.get("sha256") == checksum and item.get("product", DEFAULT_PRODUCT) == product
                             and os.path.isfile(abs_of(item["rel"]))), None)
            if existing:
                item = dict(existing)
                item["tags"] = list(dict.fromkeys(item.get("tags", []) + tags))
                index_library.publish([item])
                return {**item, "reused": True}
            destination = folder / (stem + extension)
            number = 2
            while destination.exists():
                destination = folder / (stem + "_" + str(number) + extension)
                number += 1
            # Validate before making the copy visible in the library.
            metadata_item = index_library.one(str(pending))
            if not metadata_item or metadata_item["w"] <= 0 or metadata_item["h"] <= 0:
                raise ValueError("Không đọc được ảnh/video. Kiểm tra file rồi thử lại")
            os.replace(pending, destination)
            created = True
            item = index_library.one(str(destination))
            if not item:
                raise ValueError("Không tạo được thumbnail")
            item.update(cat=category, tags=tags, sha256=checksum, fin=False, product=product)
            index_library.publish([item])
            return {**item, "reused": False}
    except Exception:
        if created:
            destination.unlink(missing_ok=True)
        raise
    finally:
        pending.unlink(missing_ok=True)
        temporary_id = index_library.new_id(str(pending))
        (Path(index_library.THUMBS) / (temporary_id + ".jpg")).unlink(missing_ok=True)
