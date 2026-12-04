"""Index the src library: thumbnail + duration + category + product per file -> data/library.json (resumable).

Portable: item["rel"] is the path relative to the workspace root with "/" separators; the absolute path is rebuilt from it
on whatever machine the workspace is plugged into (server.load_lib).  IDs of already indexed files never change.
"""
import hashlib
import json
import os
import subprocess
import tempfile
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2

import categories
from studio_paths import EXTRA_MEDIA, PRODUCTS, RESERVED_FOLDERS, ROOT, item_product, product_of, rel_of
from studio_paths import abs_of, remap

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
THUMBS = os.path.join(DATA, "thumbs")
os.makedirs(THUMBS, exist_ok=True)
OUT = os.path.join(DATA, "library.json")
R = os.fspath(ROOT)

VID = (".mp4", ".mov", ".mkv", ".m4v", ".webm")
IMG = (".jpg", ".jpeg", ".png", ".webp")


def rel_posix(p):
    return rel_of(p)


def norm_rel(rel):
    return rel.replace("\\", "/").lower()


def is_junk(name):
    return name.startswith("._") or name in {".DS_Store", "Thumbs.db", categories.PACK_DIR}   # macOS AppleDouble / Finder / Windows leftovers


def cat_of(p):
    rel = rel_posix(p)
    low = rel.lower()
    if low.startswith("ai_gen/"):
        return "ai"
    if low.startswith("staged_footage/"):
        if "01_Hook" in rel or "07_After" in rel:
            return "beforeafter"
        if "05_Factory" in rel:
            return "factory"
        if "02_UGC" in rel or "06_Female" in rel:
            return "koc"
        return "product"
    if low.startswith("sound_collection/graphics"):
        return "other"
    pid = product_of(p)
    if pid:
        base = os.fspath(PRODUCTS[pid]["sources"])
        return categories.category_for(base, Path(os.path.relpath(p, base)).as_posix())
    return categories.OTHER


def finished(p):
    pl = p.lower()
    return "finished" in pl or "_finished" in pl


def new_id(p):
    return hashlib.md5(("rel:" + norm_rel(rel_posix(p))).encode("utf-8")).hexdigest()[:16]


def probe_duration(p):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                             capture_output=True, text=True, timeout=30).stdout
        return float(out.strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def one(p):
    h = new_id(p)
    th = os.path.join(THUMBS, h + ".jpg")
    is_img = p.lower().endswith(IMG)
    dur, w, hh = 0.0, 0, 0
    try:
        if is_img:
            import numpy as np
            im = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)
            if im is None:
                return None
            hh, w = im.shape[:2]
            if not os.path.exists(th):
                cv2.imwrite(th, cv2.resize(im, (180, int(180 * hh / w))), [cv2.IMWRITE_JPEG_QUALITY, 70])
        else:
            cap = cv2.VideoCapture(p)
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            n = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            hh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            dur = n / fps if fps and n > 0 else 0
            if dur <= 0:
                dur = probe_duration(p)
            if not os.path.exists(th):
                cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(1.5 * fps), max(int(n) - 2, 0)))
                ok, fr = cap.read()
                if not ok:
                    cap.release()
                    return None
                cap.release()
                fh, fw = fr.shape[:2]
                cv2.imwrite(th, cv2.resize(fr, (180, int(180 * fh / fw))), [cv2.IMWRITE_JPEG_QUALITY, 70])
            else:
                cap.release()
    except Exception as e:  # noqa
        print("ERR", p, e, flush=True)
        return None
    return {"id": h, "path": p, "name": os.path.basename(p), "cat": cat_of(p), "img": is_img, "dur": round(dur, 2), "w": w, "h": hh,
            "fin": finished(p), "rel": rel_posix(p), "product": item_product(p)}


def read_index():
    try:
        with open(OUT, encoding="utf-8") as stream:
            return json.load(stream)
    except FileNotFoundError:
        return []


def publish(additions):
    # Read again at each checkpoint so completed Muse imports are kept.
    items = {item["id"]: item for item in read_index()}
    items.update({item["id"]: item for item in additions})
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=DATA, delete=False) as stream:
        pending = stream.name
        json.dump(list(items.values()), stream, ensure_ascii=False)
    try:
        os.replace(pending, OUT)
    finally:
        if os.path.exists(pending):
            os.unlink(pending)
    return len(items)


def main():
    parser = ArgumentParser()
    parser.add_argument("--product", action="store_true", help="Index only 01_product folders")
    parser.add_argument("--product-id", choices=sorted(PRODUCTS), help="Index only this product's SOURCES")
    args = parser.parse_args()
    product_roots = [os.fspath(spec["sources"]) for pid, spec in PRODUCTS.items() if not args.product_id or pid == args.product_id]
    if args.product:
        roots = [os.path.join(r, "01_product") for r in product_roots]
    else:
        roots = list(product_roots)
        if not args.product_id:
            roots += [os.path.join(R, "STAGED_FOOTAGE"), *(os.fspath(path) for path in EXTRA_MEDIA),
                      os.path.join(R, "SOUND_COLLECTION", "GRAPHICS")]
    seen = set()
    for item in read_index():
        try:
            seen.add(norm_rel(rel_of(remap(abs_of(item["rel"])))))
        except (KeyError, ValueError):
            pass
    todo = []
    for root in roots:
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if not is_junk(d)]
            if os.path.normcase(os.path.abspath(dp)) == os.path.normcase(R):   # a product that IS the whole workspace
                dns[:] = [d for d in dns if d.lower() not in RESERVED_FOLDERS]
            for fn in fns:
                if is_junk(fn) or not fn.lower().endswith(VID + IMG):
                    continue
                p = os.path.join(dp, fn)
                key = norm_rel(rel_posix(p))
                if key in seen:
                    continue
                seen.add(key)
                if cat_of(p) == categories.SKIP:
                    continue
                todo.append(p)
    print("New sources:", len(todo), flush=True)
    additions = []
    with ThreadPoolExecutor(6) as ex:
        for i, (path, item) in enumerate(zip(todo, ex.map(one, todo)), 1):
            if item:
                additions.append(item)
            else:
                print("Skipped unreadable source:", path, flush=True)
            if i % 100 == 0 and additions:
                print(i, "/", len(todo), flush=True)
                publish(additions)
    total = publish(additions) if additions else len(read_index())
    print("DONE", total, "| added", len(additions), flush=True)


if __name__ == "__main__":
    main()
