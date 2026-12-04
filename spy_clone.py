"""Start a Studio project from downloaded Kho sáng tạo media and count unique used ideas."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile

from add_reference import add_reference
import project_manager
import spy_catalog


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def tests(data_root):
    path = Path(data_root) / "spy_tests.json"
    records = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(records, dict):
        raise ValueError("Không đọc được lịch sử ý tưởng đã dùng.")
    return {"count": len(records), "ads": records}


def create(body, data_root, project_root, reference_root, project_factory):
    ad_id = str(body.get("id", ""))
    if not re.fullmatch(r"\d+", ad_id):
        raise project_manager.ProjectError("Library ID không hợp lệ.")
    with project_manager.LOCK:
        ad = next((item for item in spy_catalog.load(data_root) if item["id"] == ad_id), None)
        if not ad:
            raise project_manager.ProjectError("Quảng cáo chưa có media trong kho của agent.", 404)
        media = next((item for item in ad.get("media", []) if item.get("file") == body.get("mediaFile")), None)
        if not media:
            raise project_manager.ProjectError("Chọn video đã lưu để dựng theo.")
        try:
            source = spy_catalog.media_path(data_root, media["file"])
        except ValueError as error:
            raise project_manager.ProjectError(str(error), 404) from error
        if media.get("kind") != "video" or source.suffix.lower() != ".mp4":
            raise project_manager.ProjectError("Chọn video MP4 đã lưu để đưa sang Studio.")
        history = tests(data_root)["ads"]
        previous = history.get(ad_id, {})
        existing = previous.get("project", "")
        if (previous.get("mediaFile") == media["file"] and existing
                and re.fullmatch(r"[\w\-]+", existing)
                and (Path(project_root) / (existing + ".json")).is_file()):
            return {"project": existing, "url": "/?project=" + existing, "reused": True, "count": len(history)}
        reference = add_reference(source, data_root=data_root, reference_root=reference_root)
        name = "mau_" + ad_id + "_" + datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + os.urandom(2).hex()
        project = project_factory(reference, name)
        project["_projectGeneration"] = os.urandom(16).hex()
        project["spySource"] = {"adId": ad_id, "page": ad["page"], "mediaFile": media["file"],
                                "url": spy_catalog.source_info(ad)["sourceUrl"],
                                "platform": spy_catalog.source_info(ad)["platform"]}
        destination = Path(project_root) / (name + ".json")
        atomic_json(destination, project)
        # Count only after a real, saved project exists. Reusing an idea stays one test.
        history[ad_id] = {"project": name, "reference": reference, "page": ad["page"],
                          "mediaFile": media["file"], "usedAt": datetime.now(timezone.utc).isoformat()}
        try:
            atomic_json(Path(data_root) / "spy_tests.json", history)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return {"project": name, "url": "/?project=" + name, "reused": False, "count": len(history)}
