"""Simple mode ("Chế độ đơn giản"): a few endpoints that wrap the existing studio pipeline for non-editors.

The browser page (easy.html) only ever does: pick a product -> pick a reference ad (or own clips) -> look at the result ->
swap a clip / edit a line of text -> export.  Everything is stored as ordinary studio projects, so the full editor opens the same
file.  server.py binds its helpers with bind() (this module can't import server.py: it runs as __main__).
"""
import copy
import text_styles
import json
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
import tempfile

import cv2

import add_reference
import ai_prompts
import app_manager
import clone_study
import original_audio
import project_manager
import project_storage
import source_setup
import spy_catalog
import spy_clone
import studio_paths
import text_erase
from project_manager import ProjectError

S = {}   # helpers bound by server.py


def bind(**fns):
    S.update(fns)


def _safe(name):
    return re.sub(r"[^\w\-]", "_", str(name))


def _proj_path(name):
    return os.path.join(S["PROJ"], _safe(name) + ".json")


def _load(name):
    path = _proj_path(name)
    if not os.path.isfile(path):
        raise ProjectError("Không tìm thấy video này.", 404)
    with open(path, encoding="utf-8") as stream:
        project = json.load(stream)
    project.setdefault("product", studio_paths.DEFAULT_PRODUCT)
    return studio_paths.remap_tree(project)


def _save(project):
    path = _proj_path(project["name"])
    with project_manager.LOCK:
        project_storage.write(path, project)


def _product(value):
    return value if value in studio_paths.PRODUCTS else studio_paths.DEFAULT_PRODUCT


def _items(product):
    return [i for i in S["load_lib"]() if S["in_product"](i, product)]


# ------------------------------------------------------------------ scene detection
def detect_scenes(path, max_scenes=12, min_len=1.0):
    """Cut a video into scenes with a colour-histogram difference (cheap, no extra dependency). Returns [(a, b), ...] seconds."""
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        duration = round(total / fps, 3) if total else 0.0
        step = max(1, int(round(fps / 6)))
        prev, diffs, i = None, [], 0
        while True:
            if not cap.grab():
                break
            if i % step == 0:
                ok, frame = cap.retrieve()
                if ok:
                    small = cv2.cvtColor(cv2.resize(frame, (64, 112)), cv2.COLOR_BGR2HSV)
                    hist = cv2.calcHist([small], [0, 1], None, [16, 8], [0, 180, 0, 256])
                    cv2.normalize(hist, hist)
                    if prev is not None:
                        diffs.append((i / fps, cv2.compareHist(prev, hist, cv2.HISTCMP_BHATTACHARYYA)))
                    prev = hist
            i += 1
    finally:
        cap.release()
    if duration <= 0:
        raise ProjectError("Không đọc được video mẫu.")
    cuts = []
    for t, d in diffs:
        if d > 0.42 and t >= min_len and duration - t >= min_len and (not cuts or t - cuts[-1][0] >= min_len):
            cuts.append((t, d))
    if len(cuts) + 1 > max_scenes:   # keep the strongest cuts
        cuts = sorted(sorted(cuts, key=lambda c: -c[1])[:max_scenes - 1])
    times = [0.0] + [round(t, 2) for t, _ in cuts] + [duration]
    scenes = [(times[k], times[k + 1]) for k in range(len(times) - 1)]
    want = max(2, round(duration / 3.5))   # an ad with few detectable cuts still gets scenes of ~3.5 s so the footage varies
    if len(scenes) < want:
        step_len = duration / want
        scenes = [(round(k * step_len, 2), round((k + 1) * step_len, 2) if k < want - 1 else duration) for k in range(want)]
    return scenes


# ------------------------------------------------------------------ catalogue
def info(product):
    items = _items(product)
    clips = [i for i in items if not i["img"]]
    tests = spy_clone.tests(S["DATA"])["ads"]
    ads = [a for a in spy_catalog.public_catalog(S["DATA"]) if any(m.get("kind") == "video" and str(m.get("url", "")).endswith(".mp4") for m in a.get("media", []))]
    return {"product": product, "products": studio_paths.products_public(), "clips": len(clips), "images": len(items) - len(clips),
            "refs": len(ads), "used": len(tests), "projects": len(list_projects(product)), "workspace": str(studio_paths.ROOT),
            "indexing": bool(S.get("indexing") and S["indexing"]())}


def refs(product):
    tests = spy_clone.tests(S["DATA"])["ads"]
    out = []
    flags = _flags()
    for ad in spy_catalog.public_catalog(S["DATA"]):
        media = next((m for m in ad.get("media", []) if m.get("kind") == "video" and str(m.get("url", "")).endswith(".mp4")), None)
        if not media:
            continue
        out.append({"id": ad["id"], "kind": "spy", "title": ad.get("page") or "", "topic": ad.get("topic") or "", "hook": ad.get("hook") or "",
                    "dur": round(float(media.get("duration") or 0), 1), "url": media["url"], "file": media["url"][len("/spy-media/"):],
                    "used": ad["id"] in tests, "project": (tests.get(ad["id"]) or {}).get("project"), "ai": bool((flags.get(ad["id"]) or {}).get("ai"))})
    comps = []
    for cid, c in S["comps"]().items():
        if len(c.get("slots", [])) > 1:
            comps.append({"id": cid, "kind": "comp", "dur": c.get("dur"), "scenes": len(c["slots"]), "thumb": f"/cthumb/{cid}_0.jpg",
                          "url": f"/comp/{cid}.mp4", "mine": bool(c.get("mine")), "title": c.get("title") or f"Mẫu {c.get('rank', '')} đã chia cảnh sẵn"})
    comps.sort(key=lambda c: not c["mine"])   # video của người dùng đứng đầu
    return {"refs": out, "comps": comps}


# ------------------------------------------------------------------ make a video
def _fill_clip(item, need, rnd):
    ss = 0.0 if item["img"] else round(rnd.uniform(0, max(0.0, item["dur"] - need - 0.2)), 2)
    return {"id": item["id"], "path": item["path"], "name": item["name"], "in": ss, "cx": 0.5, "speed": 1.0}


def _blank_slot(i, a, b):
    return {"a": a, "b": b, "type": "", "text_comp": "", "clip": None, "fx": [], "layers": [], "ct": i, "texts": []}


def _stamp(project):
    project["_projectGeneration"] = os.urandom(16).hex()
    return project


def make_from_ref(body):
    product = _product(body.get("product"))
    if body.get("kind") == "comp":
        cid = str(body.get("id", ""))
        if cid not in S["comps"]():
            raise ProjectError("Không tìm thấy mẫu này.", 404)
        name = "easy_" + cid[:6] + "_" + datetime.now().strftime("%m%d_%H%M%S")
        project = _stamp(S["new_project"](cid, name, product))
        if S["comps"]()[cid].get("mine"):   # mẫu tự thêm: giữ tiếng gốc như mẫu spy
            project["originalAudio"] = True
        else:
            track = pick_music(None)   # video câm không ai muốn
            if track:
                project["music"] = {"path": track, "vol": 0.25}
        _save(project)
        if S["comps"]()[cid].get("mine"):
            clone_study.start(S["DATA"], name, studio_paths.ref_video(S["SPY"], cid))
        return {"project": name}
    ad_id = str(body.get("id", ""))
    created = spy_clone.create({"id": ad_id, "mediaFile": body.get("file"), "product": product}, S["DATA"], S["PROJ"], S["SPY"],
                               lambda vid, name: S["new_project"](vid, name, product))
    if created.get("reused"):
        return {"project": created["project"], "reused": True}
    prepare_spy(created["project"])
    return {"project": created["project"]}


def prepare_spy(name):
    """Dự án vừa tạo từ Kho sáng tạo: cắt cảnh đúng nhịp mẫu, ghép tạm clip, rồi xem kỹ mẫu ở chạy ngầm."""
    project = _load(name)
    video = studio_paths.ref_video(S["SPY"], project["comp"])
    scenes = _scenes_of(video)
    project["slots"] = [_blank_slot(i, a, b) for i, (a, b) in enumerate(scenes)]
    project["lines"] = []
    S["auto_fill"](project, seed=int(time.time()) & 0xFFFF)
    project["originalAudio"] = True   # keep the reference's own voice/music until the user changes it
    if (_flags().get((project.get("spySource") or {}).get("adId")) or {}).get("ai"):
        project["aiMode"] = True   # the reference is an AI video: the real clips are only placeholders until the scenes are made with AI
    _save(project)
    _set_reference_scenes(project["comp"], scenes)
    clone_study.start(S["DATA"], name, video)


def _scenes_of(video):
    try:
        return clone_study.ref_scenes(video)
    except ValueError:
        raise ProjectError("Không đọc được video mẫu.")


def _set_reference_scenes(cid, scenes, **extra):
    """Ghi các cảnh của mẫu (kèm ảnh nhỏ) vào danh mục mẫu, để bản Nâng cao thấy đúng từng cảnh."""
    index = Path(S["DATA"]) / "competitors.json"
    if not index.is_file():
        return
    entries = json.loads(index.read_text(encoding="utf-8"))
    entry = entries.get(cid)
    if not entry:
        return
    if scenes is not None and len(entry.get("slots", [])) <= 1:
        entry["slots"] = [{"i": i, "a": a, "b": b, "text": "", "type": ""} for i, (a, b) in enumerate(scenes)]
        capture = cv2.VideoCapture(str(studio_paths.ref_video(S["SPY"], cid)))
        try:
            for slot in entry["slots"]:
                capture.set(cv2.CAP_PROP_POS_MSEC, (slot["a"] + slot["b"]) * 500)
                ok, frame = capture.read()
                if ok:
                    cv2.imwrite(str(Path(S["DATA"]) / "ctumbs" / f"{cid}_{slot['i']}.jpg"), cv2.resize(frame, (120, 213)))
        finally:
            capture.release()
    elif not extra:
        return
    entry.update(extra)
    pending = index.with_name("competitors.pending.json")
    pending.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(pending, index)


def make_from_clips(body):
    product = _product(body.get("product"))
    ids = [str(x) for x in body.get("clips", [])][:40]
    if not ids:
        raise ProjectError("Chọn ít nhất 1 clip.")
    each = max(1.0, min(8.0, float(body.get("seconds", 3))))
    lib = {i["id"]: i for i in _items(product)}
    chosen = [lib[x] for x in ids if x in lib]
    if len(chosen) != len(ids):
        raise ProjectError("Có clip không thuộc sản phẩm đang chọn.", 409)
    rnd = random.Random()
    slots, t = [], 0.0
    for k, item in enumerate(chosen):
        length = each if item["img"] else min(each, max(1.0, item["dur"] - 0.2))
        slot = _blank_slot(k, round(t, 2), round(t + length, 2))
        slot["clip"] = _fill_clip(item, length, rnd)
        if item["img"]:
            slot["fx"].append("zoomin")
        slots.append(slot)
        t += length
    comps = list(S["comps"]().keys())
    name = "easy_clips_" + datetime.now().strftime("%m%d_%H%M%S")
    track = pick_music(None)   # background music by default: a silent video is never what people want
    project = _stamp({"name": name, "comp": comps[0] if comps else "", "product": product, "voice": "es-MX-JorgeNeural", "rate": "+0%",
                      "music": {"path": track, "vol": 0.25}, "whoosh": False, "slots": slots, "lines": [], "voiceEnabled": False, "musicMuted": not track})
    _save(project)
    return {"project": name}


# ------------------------------------------------------------------ video mẫu người dùng tự thêm
def add_sample(source, title=""):
    """Một video bất kỳ trên máy thành mẫu dùng được ngay: chép vào kho mẫu và chia cảnh sẵn."""
    source = Path(source)
    with tempfile.TemporaryDirectory(prefix="clone-sample-") as folder:
        if source.suffix.lower() != ".mp4":   # trình duyệt không xem được .mov/.mkv của điện thoại
            converted = Path(folder) / "sample.mp4"
            S["run"](["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), *S["enc_args"]("final"),
                      "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(converted)])
            source = converted
        try:
            cid = add_reference.add_reference(source, data_root=S["DATA"], reference_root=S["SPY"])
        except ValueError:
            raise ProjectError("Không đọc được video này. Hãy chọn video khác.")
    index = Path(S["DATA"]) / "competitors.json"
    scenes = None
    if len(json.loads(index.read_text(encoding="utf-8"))[cid]["slots"]) <= 1:
        scenes = _scenes_of(studio_paths.ref_video(S["SPY"], cid))
    _set_reference_scenes(cid, scenes, mine=True, title=str(title).strip()[:80] or "Video của tôi")
    return {"id": cid, "scenes": len(json.loads(index.read_text(encoding="utf-8"))[cid]["slots"])}


# ------------------------------------------------------------------ view / edit
def _thumb(item_id):
    return f"/thumb/{item_id}.jpg"


def view(name):
    project = _load(name)
    scenes = []
    for i, s in enumerate(project["slots"]):
        clip = s.get("clip") or {}
        texts = s.get("texts") or []
        ai = s.get("ai") if (s.get("ai") or {}).get("job") else None
        scenes.append({"i": i, "a": s["a"], "b": s["b"], "clip": clip.get("id"), "name": clip.get("name", ""), "thumb": _thumb(clip["id"]) if clip.get("id") else "",
                       "text": (texts[0].get("text") if texts else "") or "",
                       "ai": ({"job": ai["job"], "finished": bool(ai.get("finished")), "notes": ai.get("notes", ""), "problem": ai.get("problem", ""),
                               "outputs": [{"id": o["id"], "name": o.get("name", ""), "img": bool(o.get("img")), "dur": o.get("dur"), "thumb": _thumb(o["id"]),
                                            "using": o["id"] == clip.get("id")} for o in ai.get("outputs", [])]} if ai else None)})
    clips = project.get("soundClips") or []
    if project.get("originalAudio") or any(c.get("kind") == "original" and not c.get("muted") for c in clips):
        audio = "original"
    elif not project.get("musicMuted") and (project.get("music") or {}).get("path"):
        audio = "music"
    else:
        audio = "none"
    prev = _last_render(name)
    has_reference = bool(project.get("comp")) and project.get("comp") in S["comps"]() and not name.startswith("easy_clips_")
    return {"name": name, "product": project["product"], "dur": max((s["b"] for s in project["slots"]), default=0), "scenes": scenes,
            "audio": audio, "hasReference": bool(project.get("comp")) and project.get("comp") in S["comps"](), "comp": project.get("comp"), "preview": prev,
            "aiMode": bool(project.get("aiMode")), "isSpy": bool((project.get("spySource") or {}).get("adId")),
            "study": clone_study.status(S["DATA"], _safe(name), project["slots"]) if has_reference else None}


# ------------------------------------------------------------------ xem kỹ video mẫu
def study(name):
    project = _load(name)
    return clone_study.status(S["DATA"], _safe(name), project["slots"])


def study_action(body):
    name = _safe(body.get("name", ""))
    project = _load(name)
    if not (project.get("comp") and project["comp"] in S["comps"]()):
        raise ProjectError("Video này không có mẫu để xem.")
    video = studio_paths.ref_video(S["SPY"], project["comp"])
    action = body.get("action")
    if action in ("start", "download"):
        clone_study.start(S["DATA"], name, video, download=action == "download")
        return study(name)
    out = clone_study.folder(S["DATA"], name)
    if action == "prompt":
        return {"prompt": ai_prompts.clone_prompt(name, project["product"], video, out, S["DATA"], S["PORT"])}
    if action == "folder":
        out.mkdir(parents=True, exist_ok=True)
        ai_prompts.show_folder(out)
        return {"ok": True}
    raise ProjectError("Thao tác không hợp lệ.")


def _match_reference(project):
    """Ghép lại: cảnh nào đoán được loại từ lời / chữ của mẫu thì lấy clip đúng loại đó. Cảnh đang dùng kết quả AI giữ nguyên."""
    notes = clone_study.status(S["DATA"], _safe(project["name"]), project["slots"])["notes"]
    if not notes:
        raise ProjectError("Chưa xem xong video mẫu.")
    typed = []
    for slot, note in zip(project["slots"], notes):
        if note["type"] and not (slot.get("ai") or {}).get("outputs"):
            slot["type"] = note["type"]
            typed.append((slot, slot.pop("clip", None)))
    if not typed:
        raise ProjectError("Lời và chữ của mẫu không đủ để đoán loại cảnh. Hãy dùng “Chép prompt cho AI”.")
    S["auto_fill"]({"slots": [s for s, _ in typed], "product": project.get("product")}, seed=int(time.time() * 1000) & 0xFFFFF, keep=False)
    for slot, before in typed:
        if not slot.get("clip"):
            slot["clip"] = before


def _last_render(name):
    files = project_manager.render_files(project_manager.name_key(name), S["OUT"])
    pv = next((f for f in files if f["kind"] == "preview"), None)
    fin = next((f for f in files if f["kind"] == "final"), None)
    return {"preview": pv, "final": fin}


MUSIC_STYLES = {"vui": "Upbeat_Pop_Bounce", "nhe": "LoFi_Beauty_Chill", "hien-dai": "Tech_Corporate_Explainer", "am-ap": "Acoustic_Warm"}


def pick_music(style):
    root = Path(S["SND"]) / "BGM"
    folder = root / MUSIC_STYLES.get(style or "", "")
    if not folder.is_dir():
        folder = root / random.choice(list(MUSIC_STYLES.values()))
    files = [p for p in folder.rglob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a") and not p.name.startswith("._")] if folder.is_dir() else []
    return str(random.choice(files)) if files else ""


def edit(body):
    name = body["name"]
    project = _load(name)
    action = body.get("action")
    n = len(project["slots"])
    if action == "shuffle":
        idx = body.get("slot")
        if idx is None:
            S["auto_fill"](project, seed=int(time.time() * 1000) & 0xFFFFF, keep=False)
        else:
            idx = int(idx)
            if not 0 <= idx < n:
                raise ProjectError("Cảnh không hợp lệ.")
            sub = {"slots": [project["slots"][idx]], "product": project.get("product")}
            S["auto_fill"](sub, seed=int(time.time() * 1000) & 0xFFFFF, keep=False)
    elif action == "clip":
        idx = int(body["slot"])
        item = next((i for i in _items(project["product"]) if i["id"] == str(body.get("clip"))), None)
        if not item:
            raise ProjectError("Clip này không thuộc sản phẩm đang chọn.", 409)
        slot = project["slots"][idx]
        slot["clip"] = _fill_clip(item, slot["b"] - slot["a"], random.Random())
    elif action == "text":
        idx = int(body["slot"])
        text = str(body.get("text", "")).strip()[:140]
        slot = project["slots"][idx]
        if text:
            first = slot["texts"][0] if slot.get("texts") else {"t0": 0, "t1": None}
            plain = not slot.get("texts") or text_styles.is_plain(first)
            first["text"] = text
            if plain:   # chữ chưa ai chỉnh kiểu → tự mặc kiểu của chủ kênh
                text_styles.auto(first, idx, len(project["slots"]))
            if not slot.get("texts"):
                slot["texts"] = [first]
        else:
            slot["texts"] = []
    elif action == "audio":
        mode = body.get("mode")
        if mode == "original":
            if not (project.get("comp") and project["comp"] in S["comps"]()):
                raise ProjectError("Video này không có mẫu gốc để lấy tiếng.")
            project["originalAudio"] = True
            project["voiceEnabled"] = False
        elif mode in ("music", "none"):
            project["originalAudio"] = False
            for c in project.get("soundClips", []):
                if c.get("kind") == "original":
                    c["muted"] = True
            project["voiceEnabled"] = False
            project["musicMuted"] = mode == "none"
            if mode == "music":
                track = pick_music(body.get("style"))
                if not track:
                    raise ProjectError("Chưa có nhạc nền trong thư viện.")
                project["music"] = {"path": track, "vol": 0.25}
        else:
            raise ProjectError("Kiểu âm thanh không hợp lệ.")
    elif action == "match":
        _match_reference(project)
    elif action == "split":
        _split_slot(project, int(body["slot"]), float(body.get("at", 0)))
    else:
        raise ProjectError("Thao tác không hợp lệ.")
    try:
        studio_paths.check_products(project)
    except ValueError as e:
        raise ProjectError(str(e), 409)
    _save(project)
    return view(name)


def _split_slot(project, idx, at):
    """Tách 1 cảnh thành 2 tại giây `at` (mẫu chuyển cảnh mềm nên máy không tự thấy). Flow đã lưu theo số cảnh cũ được cất đi, không xoá."""
    slots = project["slots"]
    if not 0 <= idx < len(slots):
        raise ProjectError("Cảnh không hợp lệ.")
    left = slots[idx]
    at = round(at, 2)
    if not left["a"] + 0.5 <= at <= left["b"] - 0.5:
        raise ProjectError(f"Điểm tách phải nằm giữa {left['a'] + 0.5:.2f} và {left['b'] - 0.5:.2f} giây.")
    right = copy.deepcopy(left)
    cut = at - left["a"]
    left["b"] = right["a"] = at
    left.pop("transition", None)
    clip = right.get("clip")
    if clip and not str(clip.get("path", "")).lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        clip["in"] = round(float(clip.get("in", 0)) + cut * float(clip.get("speed", 1)), 3)
    texts = left.get("texts") or []
    left["texts"] = [dict(t, t1=None if t.get("t1") is None else min(t["t1"], cut)) for t in texts if float(t.get("t0") or 0) < cut]
    right["texts"] = [dict(t, t0=max(0, float(t.get("t0") or 0) - cut), t1=None if t.get("t1") is None else t["t1"] - cut)
                      for t in texts if t.get("t1") is None or t["t1"] > cut]
    right["layers"] = []
    for s in (left, right):
        s.pop("ai", None)
    if len(project.get("lines") or []) == len(slots):
        project["lines"].insert(idx + 1, dict(project["lines"][idx], text=""))
    slots.insert(idx + 1, right)
    project.pop("museFlow", None)
    project["cutRev"] = f"cut{int(time.time())}"   # canvas bỏ bản flow cũ trong trình duyệt (số cảnh đã đổi)
    import flow_workspace
    folder = flow_workspace.FLOW_DIR / project["name"]
    for f in folder.glob("*.json") if folder.is_dir() else []:
        if re.fullmatch(r"all|\d+", f.stem):
            os.replace(f, folder / f"{f.stem}.truoc-tach-{int(time.time())}.json")


def video_head_glitch(path, need):
    """Clip Muse đôi khi nháy 1–3 khung lỗi (hình chồng) rồi mới vào cảnh: trả số giây cần bỏ ở đầu, 0 nếu clip sạch."""
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    frames = []
    for _ in range(40):
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(cv2.resize(fr, (96, 170)))
    cap.release()
    if len(frames) < 20:
        return 0.0
    diffs = [float(cv2.absdiff(a, b).mean()) for a, b in zip(frames, frames[1:])]
    calm = sorted(diffs[2:])[len(diffs[2:]) // 2]
    jumps = [i for i, d in enumerate(diffs[:8]) if d > max(18.0, calm * 2.5)]
    if not jumps:
        return 0.0
    skip = (jumps[-1] + 1) / fps
    return round(skip, 3) if total - skip >= need else 0.0


def render(body):
    name = body["name"]
    quality = "final" if body.get("quality") == "final" else "preview"
    project = _load(name)
    try:
        studio_paths.check_products(project)
    except ValueError as e:
        raise ProjectError(str(e), 409)
    if "audioLayersVersion" not in project and project.get("originalAudio") is None:
        project["originalAudio"] = False
    original_audio.migrate(project, S["SPY"])
    _save(project)   # keeps the extracted audio layer so the next render is instant
    job = S["start_render"](project, quality)
    if job is None:
        raise ProjectError("Studio đang làm một video khác. Chờ xong rồi bấm lại.", 409)
    return {"job": job}


def list_projects(product):
    items = []
    for it in project_manager.projects(S["PROJ"], S["OUT"]):
        if it.get("valid") and it.get("product") == product:
            items.append({"name": it["name"], "modified": it["modified"], "scenes": it["scenes"], "duration": round(it["duration"], 1),
                          "latest": it.get("latestRender")})
    items.sort(key=lambda x: -x["modified"])
    return items


def delete_project(body):
    name = _safe(body["name"])
    src = Path(S["PROJ"]) / (name + ".json")
    if not src.is_file():
        raise ProjectError("Video này đã được xóa.", 404)
    return project_manager.delete_project({"name": name, "revision": project_manager.revision(src.read_bytes())}, S["PROJ"], S["DATA"])


def open_folder():
    return project_manager.open_location({"kind": "output-folder"}, S["PROJ"], S["OUT"])


# ------------------------------------------------------------------ workspace ("Kho tư liệu")
import string
import threading

_SKIP = {"windows", "program files", "program files (x86)", "programdata", "users", "system volume information", "$recycle.bin", "recovery",
         "perflogs", "inetpub", "appdata", "library", "applications", "system", "private", "usr", "bin", "sbin", "opt", "etc", "var", "tmp", "cores"}


def is_workspace(p):
    p = Path(p)
    try:
        return p.is_dir() and bool(studio_paths.workspace_products(p))
    except OSError:
        return False


def _roots():
    if os.name == "nt":
        return [Path(f"{c}:\\") for c in string.ascii_uppercase if Path(f"{c}:\\").exists()]
    roots = []
    try:
        roots += [Path("/Volumes") / n for n in os.listdir("/Volumes")]
    except OSError:
        pass
    return roots


def _scan_root(root, found, deadline):
    """Workspaces directly in a drive/volume or one or two folders below it (bounded; a failing disk must not hang the screen)."""
    try:
        level1 = [Path(e.path) for e in os.scandir(root) if e.is_dir(follow_symlinks=False) and e.name.lower() not in _SKIP and not e.name.startswith((".", "$"))]
    except OSError:
        return
    if is_workspace(root):
        found.append(root)
    for d in level1[:80]:
        if time.time() > deadline:
            return
        if is_workspace(d):
            found.append(d)
            continue
        try:
            for e in list(os.scandir(d))[:80]:
                if e.is_dir(follow_symlinks=False) and not e.name.startswith((".", "$")) and e.name.lower() not in _SKIP and is_workspace(e.path):
                    found.append(Path(e.path))
        except OSError:
            pass


def _peek(path):
    """What a workspace holds, cheaply: WORKSPACE.json when present, else a bounded look (never walks terabytes)."""
    path = Path(path)
    info = {"products": [], "mapped": False, "generated": None}
    try:
        m = json.loads((path / "WORKSPACE.json").read_text(encoding="utf-8"))
        if not m.get("pending"):   # bản đồ đầy đủ đã đếm sẵn
            info["mapped"] = True
            info["generated"] = m.get("generated")
            for pid, p in (m.get("products") or {}).items():
                info["products"].append({"id": pid, "label": p.get("label", pid), "videos": p.get("videos", 0), "images": p.get("images", 0)})
            return info
    except (OSError, ValueError):
        pass
    for pid, spec in studio_paths.workspace_products(path, source_setup.known_products()).items():
        n = 0
        for _, _, files in os.walk(path / spec["sources"]):
            n += sum(1 for f in files if not f.startswith("._"))
            if n >= 300:
                break
        info["products"].append({"id": pid, "label": spec["label"], "videos": n, "images": 0, "approx": True})
    return info


def workspaces():
    found, threads = [], []
    deadline = time.time() + 6
    extras = [Path.home() / "Clone Studio Media", Path.home() / "CreativeVideoFactory", studio_paths.ROOT]
    for r in _roots():
        t = threading.Thread(target=_scan_root, args=(r, found, deadline), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join(max(0.1, deadline - time.time()))
    for x in extras:
        if is_workspace(x):
            found.append(x)
    seen, items = set(), []
    cur = os.path.normcase(os.path.abspath(str(studio_paths.ROOT)))
    for p in found:
        key = os.path.normcase(os.path.abspath(str(p)))
        if key in seen:
            continue
        seen.add(key)
        info = _peek(p)
        score = sum(x["videos"] + x["images"] for x in info["products"])
        items.append({"path": str(p), "name": p.name or str(p), "current": key == cur, **info, "score": score, "small": score < 30})
    # the folder in use comes first only when it really holds footage; otherwise the fullest folder leads and is recommended
    items.sort(key=lambda i: (not (i["current"] and not i["small"]), i["small"], -i["score"], i["path"].lower()))
    for i in items:
        if not i["small"] and not i["current"]:
            i["best"] = True
            break
    return {"current": str(studio_paths.ROOT), "items": items}


def _relink_data(workspace):
    """DMG app: its data folder is a symlink; point it at the workspace's own data (or back to the local one)."""
    home = os.environ.get("CLONE_STUDIO_HOME")
    link = Path(S["HERE"]) / "data"
    if not home or not link.is_symlink():
        return
    wsdata = Path(workspace) / "PROJECTS" / "clone-studio" / "data"
    target = wsdata if wsdata.is_dir() and Path(workspace) != Path.home() / "Clone Studio Media" else Path(home) / "data"
    link.unlink()
    link.symlink_to(target, target_is_directory=True)


def set_workspace(body):
    """Chuyển sang một thư mục đã sắp sẵn: sản phẩm lấy theo chính thư mục đó."""
    raw = str(body.get("path") or "").strip()
    if raw:
        target = Path(raw).expanduser()
        if not target.is_absolute() or not target.is_dir():
            raise ProjectError("Không tìm thấy thư mục này trên máy.")
        known = source_setup.known_products()
        products = studio_paths.workspace_products(target, known)
        if not products:
            raise ProjectError("Thư mục này chưa được thiết lập (chưa có WORKSPACE.json hay thư mục SOURCES). Bấm “Thiết lập thư mục” để nhận diện.")
        source_setup.write_config(S["HERE"], target, products, studio_paths.DEFAULT_PRODUCT)
    else:   # "tự tìm": forget the manual choice
        home = os.environ.get("CLONE_STUDIO_HOME")
        if home:
            (Path(home) / "workspace.txt").unlink(missing_ok=True)
        config_path = Path(S["HERE"]) / "studio_paths.json"
        config = app_manager.read(config_path)
        config.pop("root", None)
        app_manager.atomic(config_path, config)
        target = studio_paths.ROOT
    _relink_data(target)
    S["restart_app"]()
    return {"ok": True, "path": str(target)}


def setup(action, body):
    """Màn "Thiết lập thư mục làm việc" (source_setup.py)."""
    try:
        if action == "state":
            return source_setup.state(body.get("agents"), body.get("fresh"))
        if action == "connect":
            import ai_plan
            return ai_plan.connect(str(body.get("agent") or ""), body.get("install") is True)
        if action == "pack":
            return source_setup.pack(body.get("path"), body.get("names"), "http://127.0.0.1:%s" % S.get("PORT", 8780), bool(body.get("resume")))
        if action == "status":
            return source_setup.status(body.get("task"))
        if action == "inspect":
            return source_setup.inspect(body.get("path"))
        if action == "analyze":
            return source_setup.analyze(body.get("path"), str(body.get("agent") or ""), body.get("names"))
        if action in ("apply", "create", "undo"):
            result = {"apply": source_setup.apply, "create": source_setup.create}[action](body, app=S["HERE"]) if action != "undo" \
                else source_setup.undo(app=S["HERE"])
            _relink_data(result.get("path") or studio_paths.ROOT)
            S["restart_app"]()
            return result
    except (ValueError, OSError) as error:
        raise ProjectError(str(error))
    raise ProjectError("not found", 404)


def pick_folder(body):
    import app_manager
    try:
        return {"path": app_manager.pick_folder(str(body.get("initial") or ""))}
    except ValueError as e:
        raise ProjectError(str(e))


# ------------------------------------------------------------------ AI scenes ("AI Đạo diễn" + Muse)
# Same data as the full editor (slot["ai"] = {job, notes, nOut, outputs, result, finished}), so a scene started here shows up there.
# Studio never calls Muse itself: it creates a job; the user pastes one line into Muse; Muse uploads the result back to the job.
import ai_scene
import muse_setup

MUSE_CMD = "Xử lý job mới của HV Studio"
FLAGS_FILE = "spy_flags.json"


def _flags():
    try:
        with open(os.path.join(S["DATA"], FLAGS_FILE), encoding="utf-8-sig") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return {}


def ref_flag(body):
    """Mark a reference ad as 'made with AI' (people can't tell from the file): projects made from it open in AI mode."""
    from app_manager import atomic
    ad = str(body.get("id", ""))
    if not re.fullmatch(r"[\w\-]{1,64}", ad):
        raise ProjectError("Mẫu không hợp lệ.")
    flags = _flags()
    if body.get("ai"):
        flags[ad] = {"ai": True}
    else:
        flags.pop(ad, None)
    atomic(os.path.join(S["DATA"], FLAGS_FILE), flags)
    return {"ok": True, "id": ad, "ai": bool(body.get("ai"))}


def ai_mode(body):
    project = _load(body["name"])
    on = bool(body.get("on"))
    project["aiMode"] = on
    _save(project)
    ad = (project.get("spySource") or {}).get("adId")
    if ad:
        ref_flag({"id": ad, "ai": on})
    return view(project["name"])


def ai_ready(product):
    why = ""
    try:
        muse_setup.require_context(product)
    except ValueError as e:
        why = str(e)
    online = seen = None
    try:
        import agent_api
        peer = agent_api.find_peer(agent_api.cfg().get("device_name", "muse"))
        online = bool(peer and peer.get("online"))
        at = agent_api.STATUS.get("last_authenticated_at")   # Muse only appears when IT calls Studio, so this is the real "is it linked" signal
        seen = int(__import__("time").time() - at) if at else None
    except Exception:
        pass
    return {"ready": not why, "why": why, "muse_online": online, "muse_seen": seen}


def _voice_of(project, slot):
    comp = S["comps"]().get(project.get("comp")) or {}
    return " ".join(str(l.get("text", "")) for l in comp.get("lines", []) if l.get("b", 0) > slot["a"] and l.get("a", 0) < slot["b"])


def _ai_slot(project, idx):
    idx = int(idx)
    if not 0 <= idx < len(project["slots"]):
        raise ProjectError("Cảnh không hợp lệ.")
    if not project.get("comp") or project["comp"] not in S["comps"]():
        raise ProjectError("Video này không có mẫu gốc để làm lại bằng AI.")
    return idx, project["slots"][idx]


def ai_frames(name, idx):
    project = _load(name)
    _, s = _ai_slot(project, idx)
    try:
        frames = ai_scene.scene_frames(project["comp"], s["a"], s["b"], 3)
    except Exception:
        frames = []
    return {"frames": ["/sframe/" + f for f in frames]}


def ai_start(body):
    name = body["name"]
    project = _load(name)
    product = project["product"]
    try:
        muse_setup.require_context(product)
    except ValueError as e:
        raise ProjectError(str(e), 409)
    raw = body.get("slots")
    idxs = list(range(len(project["slots"]))) if raw in (None, "all") else [int(x) for x in raw]
    if not idxs:
        raise ProjectError("Chọn ít nhất 1 cảnh.")
    for i in idxs:
        _ai_slot(project, i)   # validates (needs a reference video)
    notes = str(body.get("notes", ""))[:600]
    scope = str(idxs[0]) if len(idxs) == 1 else "all"   # same 26Flow graph the full editor uses: one scene, or the whole video
    import agent_api
    import flow_workspace
    try:
        flow = flow_workspace.get_flow(name, scope)
        r = flow_workspace.publish({"project": name, "scope": scope, "flow": flow, "notes": notes})
        ip = agent_api.STATUS.get("ip")
        if not ip:
            raise ValueError("Cổng Studio chưa mở. Bật Tailscale rồi mở lại Studio.")
        # A Muse chat does not remember anything between chats, so the command must carry the address, key, product profile and job.
        prompt = muse_setup.create_prompt(product, name, f"http://{ip}:{agent_api.PORT}", agent_api.token(), r["master_job"])
    except (ValueError, OSError, KeyError) as e:
        raise ProjectError("Không tạo được yêu cầu cho Muse: " + str(e), 409)
    return {"jobs": list(r["scene_jobs"].values()), "master": r["master_job"], "scope": scope, "setup_id": prompt["setup_id"], "cmd": prompt["prompt"]}


def ai_agents(force=False):
    """Which of Claude / Codex / Antigravity can write the prompts on this computer (installed + signed in)."""
    import ai_plan
    if force:
        import agent_kit
        agent_kit.start(studio_paths.ROOT, S["PORT"])
    return {"agents": ai_plan.agents(force=force)}


def ai_plan_start(body):
    """AI (chosen by the user) writes the prompts into the 26Flow nodes of the chosen scene(s). Muse only runs later, from the flow's Run button."""
    import ai_plan
    name = body["name"]
    project = _load(name)
    try:
        muse_setup.require_context(project["product"])
    except ValueError as e:
        raise ProjectError(str(e), 409)
    raw = body.get("slots")
    idxs = list(range(len(project["slots"]))) if raw in (None, "all") else [int(x) for x in raw]
    if not idxs:
        raise ProjectError("Chọn ít nhất 1 cảnh.")
    for i in idxs:
        _ai_slot(project, i)
    if body.get("agent") == "template":
        import flow_workspace
        scope = str(idxs[0]) if len(idxs) == 1 else "all"
        flow = flow_workspace.get_flow(name, scope)
        instructions = str(body.get("notes", "")).strip()[:600]
        graph = flow["workflow"]
        for node in graph["nodes"]:
            if node["type"] != "prompt":
                continue
            data = node["data"]
            if not data.get("studioTemplateNotes") and not instructions:
                continue
            previous = str(data.get("studioTemplateNotes") or "")
            suffix = "\n\nEDITOR DIRECTION: "
            text = str(data.get("text", ""))
            if previous and text.endswith(suffix + previous):
                text = text[:-len(suffix + previous)]
            data["text"] = text + suffix + instructions if instructions else text
            data["studioTemplateNotes"] = instructions
        graph["settings"]["studioRev"] = os.urandom(5).hex()
        flow_workspace.save_flow({"project": name, "scope": scope, "flow": flow})
        return {"scope": scope, "ready": True}
    try:
        return ai_plan.start(name, idxs, str(body.get("agent", "")), str(body.get("notes", ""))[:600])
    except ValueError as e:
        raise ProjectError(str(e), 409)


def ai_plan_status(task):
    import ai_plan
    try:
        return ai_plan.status(task)
    except ValueError as e:
        raise ProjectError(str(e), 404)


def _ai_sync(project):
    """Pull new Muse results into the project's slots (the full editor does the same every 4 s)."""
    changed = False
    for s in project["slots"]:
        a = s.get("ai")
        if not a or not a.get("job") or a.get("finished"):
            continue
        job = ai_scene.get_job(a["job"])
        if not job:
            continue
        outs = job.get("outputs") or []
        if len(outs) > a.get("nOut", 0):
            a["nOut"], a["outputs"], changed = len(outs), outs, True
        if job.get("status") == "done" and job.get("result"):
            a["result"], a["finished"], a["outputs"], changed = job["result"], True, outs, True
            a.pop("problem", None)
        elif job.get("status") == "awaiting_media" and job.get("result"):
            # Muse answered but could not make the picture/video (it says so instead of faking "done"): show its reason, keep waiting for a retry
            res = job["result"]
            why = str(res.get("summary_vi") or res.get("notes") or "Muse chưa tạo được cảnh này.")[:400]
            if a.get("problem") != why:
                a["problem"], changed = why, True
    return changed


def ai_poll(name):
    project = _load(name)
    if _ai_sync(project):
        _save(project)
    return view(name)


def ai_use(body):
    project = _load(body["name"])
    idx, s = _ai_slot(project, body["slot"])
    a = s.get("ai") or {}
    out = next((o for o in a.get("outputs", []) if o.get("id") == str(body.get("output"))), None)
    item = next((i for i in _items(project["product"]) if out and i["id"] == out["id"]), None)
    if not item:
        raise ProjectError("Không tìm thấy file AI này trong thư viện của sản phẩm.", 404)
    head = 0.0 if item["img"] else video_head_glitch(item["path"], s["b"] - s["a"])
    s["clip"] = {"id": item["id"], "path": item["path"], "name": item["name"], "in": head, "cx": 0.5, "speed": 1.0}
    if item["img"] and "zoomin" not in s.setdefault("fx", []):
        s["fx"].append("zoomin")
    a["manualClip"], a["autoClipId"] = True, None
    try:
        studio_paths.check_products(project)
    except ValueError as e:
        raise ProjectError(str(e), 409)
    _save(project)
    return view(project["name"])


# ------------------------------------------------------------------ http glue
def get(path, q):
    product = _product((q.get("product") or [""])[0])
    if path == "/api/easy/ai":
        return ai_poll(q["name"][0])
    if path == "/api/easy/ai-ready":
        return ai_ready(product)
    if path == "/api/easy/ai-frames":
        return ai_frames(q["name"][0], q["slot"][0])
    if path == "/api/easy/ai-agents":
        return ai_agents(q.get("refresh") == ["1"])
    if path == "/api/easy/ai-plan-status":
        return ai_plan_status(q["task"][0])
    if path == "/api/easy/info":
        return info(product)
    if path == "/api/easy/refs":
        return refs(product)
    if path == "/api/easy/projects":
        return list_projects(product)
    if path == "/api/easy/workspaces":
        return workspaces()
    if path == "/api/easy/erase":
        return text_erase.state((q.get("kind") or [""])[0])
    if path in ("/api/easy/setup", "/api/easy/setup/status"):
        return setup("state" if path.endswith("setup") else "status", {"task": (q.get("task") or [""])[0], "agents": bool(q.get("agents")), "fresh": bool(q.get("fresh"))})
    if path == "/api/easy/view":
        return view(q["name"][0])
    if path == "/api/easy/study":
        return study(q["name"][0])
    raise ProjectError("not found", 404)


def post(path, body):
    if path == "/api/easy/make":
        return make_from_clips(body) if body.get("kind") == "clips" else make_from_ref(body)
    if path == "/api/easy/edit":
        return edit(body)
    if path == "/api/easy/render":
        return render(body)
    if path == "/api/easy/delete":
        return delete_project(body)
    if path == "/api/easy/folder":
        return open_folder()
    if path == "/api/easy/workspace":
        return set_workspace(body)
    if path.startswith("/api/easy/erase/"):   # mục "Xóa chữ" (text_erase.py)
        try:
            return text_erase.handle(path.rsplit("/", 1)[1], {**body, "product": _product(str(body.get("product") or ""))})
        except (ValueError, OSError) as error:
            raise ProjectError(str(error))
    if path == "/api/easy/pick-folder":
        return pick_folder(body)
    if path.startswith("/api/easy/setup/") and path.rsplit("/", 1)[1] in ("connect", "inspect", "analyze", "pack", "apply", "create", "undo"):
        return setup(path.rsplit("/", 1)[1], body)
    if path == "/api/easy/ai-start":
        return ai_start(body)   # đường cũ (Tailscale + dán lệnh vào Muse): không còn hiện trên giao diện
    if path == "/api/easy/ai-plan":
        return ai_plan_start(body)
    if path == "/api/easy/ai-use":
        return ai_use(body)
    if path == "/api/easy/ai-mode":
        return ai_mode(body)
    if path == "/api/easy/ref-flag":
        return ref_flag(body)
    if path == "/api/easy/study":
        return study_action(body)
    raise ProjectError("not found", 404)
