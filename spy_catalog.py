"""Register media already downloaded by a Spy Ads agent; no website scraping."""
import argparse
from contextlib import contextmanager
from datetime import date, datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

DEFAULT_DATA = Path(__file__).resolve().parent / "data"
VIDEO = {".mp4", ".webm"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def source_info(entry):
    raw = str(entry.get("sourceUrl") or "")
    note = str(entry.get("note") or "")
    platform = str(entry.get("platform") or "").lower()
    def instagram_url(value):
        try:
            parsed = urlparse(value)
            match = re.fullmatch(r"/(p|reel|reels|tv)/([A-Za-z0-9_-]+)/?", parsed.path)
            if parsed.scheme == "https" and parsed.hostname in {"instagram.com", "www.instagram.com", "m.instagram.com"} and match:
                kind = "reel" if match[1] == "reels" else match[1]
                return "https://www.instagram.com/" + kind + "/" + match[2] + "/"
        except ValueError:
            pass
        return None
    direct = instagram_url(raw)
    legacy_ig = not platform and (str(entry.get("page", "")).lower().startswith("instagram ") or note.lower().startswith("[instagram"))
    if platform == "instagram" or direct or legacy_ig:
        candidates = re.findall(r"https://(?:www\.|m\.)?instagram\.com/(?:p|reel|reels|tv)/[A-Za-z0-9_-]+/?", note)
        url = direct or next((instagram_url(value) for value in candidates if instagram_url(value)), None)
        return {"platform": "instagram", "sourceUrl": url}
    return {"platform": "facebook", "sourceUrl": "https://www.facebook.com/ads/library/?id=" + str(entry["id"])}


def load(data_root):
    path = Path(data_root) / "spy_catalog.json"
    entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    if not isinstance(entries, list):
        raise ValueError("Kho SPY không hợp lệ; không ghi đè dữ liệu hiện có.")
    return entries


def media_path(data_root, relative):
    root = (Path(data_root) / "spy_media").resolve()
    path = (root / relative).resolve()
    if root not in path.parents or path.suffix.lower() not in VIDEO | IMAGE or not path.is_file():
        raise ValueError("Không tìm thấy media trong kho SPY.")
    return path


def public_catalog(data_root):
    result = []
    for entry in load(data_root):
        item = {key: value for key, value in entry.items() if key != "media"}
        item.update(source_info(entry))
        item["media"] = []
        for media in entry.get("media", []):
            try:
                media_path(data_root, media["file"])
            except (ValueError, KeyError):
                continue
            item["media"].append({"url": "/spy-media/" + media["file"],
                                  "kind": media["kind"], "duration": media.get("duration"),
                                  "width": media["width"], "height": media["height"]})
        result.append(item)
    return result


@contextmanager
def catalog_lock(data_root):
    path = Path(data_root) / "spy_catalog.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if not path.stat().st_size:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def inspect_media(path):
    suffix = path.suffix.lower()
    if not path.is_file() or not path.stat().st_size or suffix not in VIDEO | IMAGE:
        raise ValueError("Media phải là MP4/WebM hoặc ảnh hợp lệ, không phải trang HTML.")
    if suffix in IMAGE:
        from PIL import Image
        with Image.open(path) as image:
            width, height = image.size
            image.verify()
        return {"kind": "image", "width": width, "height": height}
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                           check=True, capture_output=True, text=True, timeout=30)
    data = json.loads(probe.stdout)
    stream = next((item for item in data["streams"] if item.get("codec_type") == "video"), None)
    duration = float(data.get("format", {}).get("duration", 0))
    if not stream or stream.get("codec_name") not in {"h264", "vp8", "vp9", "av1"} or duration <= 0:
        raise ValueError("Video chưa phát được trên web. Chuyển sang MP4 H.264/AAC rồi nhập lại.")
    return {"kind": "video", "width": stream["width"], "height": stream["height"], "duration": duration}


def prepare(entry, batch_dir):
    if not isinstance(entry, dict) or not re.fullmatch(r"\d+", str(entry.get("id", ""))):
        raise ValueError("Mỗi quảng cáo cần Library ID dạng số.")
    fields = ("page", "topic", "status", "start", "end", "variants", "hook", "cta", "note")
    record = {key: entry[key] for key in fields if key in entry}
    for key in ("page", "hook"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise ValueError("Quảng cáo cần page và hook được quan sát thực tế.")
    date.fromisoformat(record["start"])
    if record.get("end") and date.fromisoformat(record["end"]) < date.fromisoformat(record["start"]):
        raise ValueError("Ngày kết thúc trước ngày bắt đầu.")
    if record.get("status") not in {"Active", "Inactive", "Unknown"}:
        raise ValueError("Trạng thái phải là Active hoặc Inactive theo dữ liệu quan sát.")
    if record.get("variants") is not None and (type(record["variants"]) is not int or record["variants"] < 1):
        raise ValueError("variants phải là số nguyên dương hoặc null nếu chưa biết.")
    record.update(id=str(entry["id"]), topic=record.get("topic") or "Khác",
                  **source_info(entry),
                  observedAt=datetime.now(timezone.utc).isoformat())
    sources = []
    for media in entry.get("media", []):
        path = Path(media["path"])
        if not path.is_absolute():
            path = batch_dir / path
        path = path.resolve()
        info = inspect_media(path)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        info.update(sha256=digest.hexdigest(), file=record["id"] + "/" + digest.hexdigest() + path.suffix.lower())
        sources.append((path, info))
    return record, sources


def publish(batch, data_root=DEFAULT_DATA):
    batch = Path(batch).resolve()
    entries = json.loads(batch.read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("Batch phải là mảng quảng cáo không rỗng.")
    prepared = [prepare(entry, batch.parent) for entry in entries]
    with catalog_lock(data_root):
        records = {item["id"]: item for item in load(data_root)}
        for record, sources in prepared:
            previous = records.get(record["id"], {})
            media = {item["sha256"]: item for item in previous.get("media", [])}
            for source, info in sources:
                destination = Path(data_root) / "spy_media" / info["file"]
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.exists():
                    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as stream:
                        temporary = Path(stream.name)
                    try:
                        shutil.copyfile(source, temporary)
                        os.replace(temporary, destination)
                    finally:
                        temporary.unlink(missing_ok=True)
                media[info["sha256"]] = info
            records[record["id"]] = {**previous, **record, "media": list(media.values())}
        destination = Path(data_root) / "spy_catalog.json"
        if destination.exists():
            shutil.copy2(destination, destination.with_suffix(".previous.json"))
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=data_root, suffix=".json", delete=False) as stream:
            json.dump(list(records.values()), stream, ensure_ascii=False, indent=2)
            temporary = Path(stream.name)
        try:
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return {"ads": len(prepared), "media": sum(len(sources) for _, sources in prepared), "url": "http://localhost:8780/spy"}

def import_instagram(url, data_root=DEFAULT_DATA):
    import tempfile
    source = source_info({"platform": "instagram", "sourceUrl": str(url)})["sourceUrl"]
    if not source:
        raise ValueError("Hãy nhập link bài viết hoặc Reel Instagram hợp lệ.")
    shortcode = source.rstrip('/').split('/')[-1]
    if importlib.util.find_spec('yt_dlp') is None:
        raise ValueError("Máy này chưa có bộ tải Instagram (yt-dlp). Cập nhật Studio hoặc chạy lại cài đặt rồi thử lại.")
    with catalog_lock(data_root):
        existing = next((x for x in load(data_root) if source_info(x).get("sourceUrl") == source), None)
    item_id = str(existing["id"]) if existing else str(int.from_bytes(hashlib.sha256(source.encode()).digest()[:12], 'big'))
    warning = ''
    with tempfile.TemporaryDirectory() as temp:
        out = str(Path(temp) / 'source.%(ext)s')
        try:
            subprocess.run([sys.executable, '-m', 'yt_dlp', '--no-playlist', '--no-warnings', '--write-info-json', '--merge-output-format', 'mp4', '-o', out, source], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            pass
        infofile = next(Path(temp).glob('*.info.json'), None)
        info = json.loads(infofile.read_text(encoding='utf-8')) if infofile else {}
        media = next(iter(Path(temp).glob('*.mp4')), None)
        if not media:
            warning = 'Instagram chưa cho tải video; link đã được lưu.'
        uploaded = info.get('upload_date') or ''
        start = f'{uploaded[:4]}-{uploaded[4:6]}-{uploaded[6:8]}' if re.fullmatch(r'\d{8}', uploaded) else date.today().isoformat()
        entry = {'id': item_id, 'page': info.get('uploader') or info.get('channel') or 'Instagram', 'topic': 'Khác', 'status': 'Unknown', 'start': start, 'hook': (info.get('description') or info.get('title') or 'Instagram Reel ' + shortcode)[:1000], 'note': 'Nhập từ Instagram; trạng thái quảng cáo chưa xác định.' + ('' if uploaded else ' Ngày hiển thị là ngày lưu.'), 'platform': 'instagram', 'sourceUrl': source, 'media': [{'path': str(media)}] if media else []}
        if existing:   # nhập lại link cũ: giữ ghi chú đã soạn tay, chỉ thay chỗ trước đó còn để tạm
            placeholder = {'page': 'Instagram', 'hook': 'Instagram Reel ' + shortcode}
            for key in ('page', 'topic', 'status', 'start', 'end', 'variants', 'hook', 'cta', 'note'):
                if existing.get(key) not in (None, '') and existing[key] != placeholder.get(key):
                    entry[key] = existing[key]
        batch = Path(temp) / 'batch.json'
        batch.write_text(json.dumps([entry], ensure_ascii=False), encoding='utf-8')
        publish(batch, data_root)
    return {'id': item_id, 'sourceUrl': source, 'downloaded': bool(media), 'warning': warning}


if __name__ == "__main__":
    # Shell pipes on Windows may default to cp1252, which cannot print ad emoji.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["publish", "list"])
    parser.add_argument("batch", nargs="?")
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    try:
        if args.command == "publish" and not args.batch:
            parser.error("publish cần đường dẫn batch JSON")
        result = publish(args.batch, args.data_root) if args.command == "publish" else public_catalog(args.data_root)
        print(json.dumps(result, ensure_ascii=False))
    except Exception as error:
        parser.exit(1, "SPY: " + str(error) + "\n")
