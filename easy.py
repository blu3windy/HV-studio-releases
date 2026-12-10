"""Simple mode ("Chế độ đơn giản"): a few endpoints that wrap the existing studio pipeline for non-editors.

The browser page (easy.html) only ever does: pick a product -> pick a reference ad (or own clips) -> look at the result ->
swap a clip / edit a line of text -> export.  Everything is stored as ordinary studio projects, so the full editor opens the same
file.  server.py binds its helpers with bind() (this module can't import server.py: it runs as __main__).
"""
import asyncio
import copy
import audio_check
import clip_match
import layers_kit
import preflight_check
import sfx_kit
import text_styles
import voice_rhythm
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
import voice_library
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
    folder = project_manager.normalize_folder(body.get("folder"))
    if body.get("kind") == "comp":
        cid = str(body.get("id", ""))
        if cid not in S["comps"]():
            raise ProjectError("Không tìm thấy mẫu này.", 404)
        name = "easy_" + cid[:6] + "_" + datetime.now().strftime("%m%d_%H%M%S")
        project = _stamp(S["new_project"](cid, name, product))
        if folder:
            project["folder"] = folder
        if S["comps"]()[cid].get("mine"):   # mẫu tự thêm: giữ tiếng gốc như mẫu spy
            project["originalAudio"] = True
        else:
            track = pick_music(None)   # video câm không ai muốn
            if track:
                project["music"] = {"path": track, "vol": MUSIC_VOLUME}
        _save(project)
        if S["comps"]()[cid].get("mine"):
            clone_study.start(S["DATA"], name, studio_paths.ref_video(S["SPY"], cid))
        return {"project": name, "folder": folder}
    ad_id = str(body.get("id", ""))
    created = spy_clone.create({"id": ad_id, "mediaFile": body.get("file"), "product": product}, S["DATA"], S["PROJ"], S["SPY"],
                               lambda vid, name: S["new_project"](vid, name, product))
    if created.get("reused"):
        return {"project": created["project"], "reused": True}
    if folder:
        project_manager.set_folder({"name": created["project"], "folder": folder}, S["PROJ"], S["DATA"])
    prepare_spy(created["project"])
    return {"project": created["project"], "folder": folder}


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
    folder = project_manager.normalize_folder(body.get("folder"))
    track = pick_music(None)   # background music by default: a silent video is never what people want
    project = _stamp({"name": name, "comp": comps[0] if comps else "", "product": product, "folder": folder, "voice": voice_library.default_voice_for("vi"), "rate": "+0%",
                      "music": {"path": track, "vol": MUSIC_VOLUME}, "mix": {"polish": True}, "whoosh": False, "slots": slots, "lines": [], "voiceEnabled": False, "musicMuted": not track})
    _save(project)
    return {"project": name, "folder": folder}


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


def _slot_say(lines, slot):
    sa, sb = float(slot["a"]), float(slot["b"])
    parts = []
    for ln in lines or []:
        txt = (ln.get("text") or "").strip()
        if not txt:
            continue
        mid = (float(ln.get("a", sa)) + float(ln.get("b", sb))) / 2.0
        if sa - 0.05 <= mid <= sb + 0.05:
            parts.append(txt)
    return " ".join(parts)


def view(name):
    project = _load(name)
    lines = project.get("lines") or []
    scenes = []
    for i, s in enumerate(project["slots"]):
        clip = s.get("clip") or {}
        texts = s.get("texts") or []
        ai = s.get("ai") if (s.get("ai") or {}).get("job") else None
        scenes.append({"i": i, "a": s["a"], "b": s["b"], "clip": clip.get("id"), "name": clip.get("name", ""), "in": clip.get("in"), "speed": clip.get("speed"), "thumb": _thumb(clip["id"]) if clip.get("id") else "",
                       "text": (texts[0].get("text") if texts else "") or "", "texts": len(texts), "say": _slot_say(lines, s),
                       "layers": [{"label": L.get("label", ""), "clip": (L.get("clip") or {}).get("id"), "x": L.get("x"), "y": L.get("y"), "w": L.get("w")}
                                  for L in s.get("layers") or []],
                       "callouts": [c.get("text", "") for c in s.get("callouts") or []], "talker": bool(s.get("talkerView")),
                       "ai": ({"job": ai["job"], "finished": bool(ai.get("finished")), "notes": ai.get("notes", ""), "problem": ai.get("problem", ""),
                               "outputs": [{"id": o["id"], "name": o.get("name", ""), "img": bool(o.get("img")), "dur": o.get("dur"), "thumb": _thumb(o["id"]),
                                            "using": o["id"] == clip.get("id")} for o in ai.get("outputs", [])]} if ai else None)})
    clips = project.get("soundClips") or []
    has_lines = any((l.get("text") or "").strip() for l in lines)
    voice_on = bool(project.get("voiceEnabled")) if "voiceEnabled" in project else has_lines
    if project.get("originalAudio") or any(c.get("kind") == "original" and not c.get("muted") for c in clips):
        audio = "original"
    elif voice_on:
        audio = "voice"
    elif not project.get("musicMuted") and (project.get("music") or {}).get("path"):
        audio = "music"
    else:
        audio = "none"
    prev = _last_render(name)
    has_reference = bool(project.get("comp")) and project.get("comp") in S["comps"]() and not name.startswith("easy_clips_")
    talker = project.get("talker")
    cur_voice = project.get("voice") if voice_library.has_voice(project.get("voice")) else voice_library.default_voice_for("vi")
    return {"name": name, "product": project["product"], "folder": project_manager.normalize_folder(project.get("folder")), "dur": max((s["b"] for s in project["slots"]), default=0), "scenes": scenes,
            "voice": cur_voice, "voiceLang": voice_library.voice_lang(cur_voice), "rate": project.get("rate", "+0%"), "voiceEnabled": voice_on,
            "talker": {"clip": talker["id"], "name": talker["name"], "a": talker["a"], "b": talker["b"], "in": talker.get("in", 0), "x": talker["x"], "y": talker["y"],
                       "sw": talker["sw"], "audio": talker["audio"]} if talker else None,
            "sfx": sfx_kit.listing(project), "whoosh": bool(project.get("whoosh")),
            "music": {"vol": (project.get("music") or {}).get("vol"), "muted": bool(project.get("musicMuted"))},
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


MUSIC_VOLUME = 1.0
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
    extra = {}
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
        if not 0 <= idx < n:
            raise ProjectError("Cảnh không hợp lệ.")
        slot = project["slots"][idx]
        if body.get("clip"):
            item = next((i for i in _items(project["product"]) if i["id"] == str(body.get("clip"))), None)
            if not item:
                raise ProjectError("Clip này không thuộc sản phẩm đang chọn.", 409)
            slot["clip"] = _fill_clip(item, slot["b"] - slot["a"], random.Random())
            if "in" in body or "speed" in body:   # đổi clip và chọn luôn đoạn: không để điểm vào ngẫu nhiên
                slot["clip"]["in"] = 0.0
        elif not slot.get("clip"):
            raise ProjectError("Cảnh chưa có clip. Đưa thêm \"clip\": mã clip.")
        if "in" in body or "speed" in body:
            _set_in_speed(project, slot, body)
    elif action == "text":
        idx = int(body["slot"])
        text = str(body.get("text", "")).strip()[:140]
        slot = project["slots"][idx]
        recipe = body.get("recipe") or None
        try:
            if text and body.get("add"):   # thêm một khối chữ nữa vào cảnh (khối đầu giữ nguyên)
                layers_kit.add_text(slot, text, recipe or "chipWhite", body.get("y"), body.get("size"), body.get("t0"), body.get("t1"), body.get("fg"))
                target_t = slot["texts"][-1]
                for k, hi in (("bgOpacity", 1), ("strokeWidth", 0.3), ("shadow", 1)):
                    if body.get(k) not in (None, ""):
                        target_t[k] = layers_kit.number(body[k], k, 0, hi)
                        if k == "bgOpacity":
                            target_t["background"] = "transparent" if target_t[k] <= 0 else "solid"
                if body.get("bg"):
                    target_t["bg"] = str(body["bg"])[:9]
                if body.get("anim") in ("none", "fade", "slide", "drop", "pop", "bounce", "wipe", "slideLeft"):
                    target_t["anim"] = body["anim"]
            elif text:
                first = slot["texts"][0] if slot.get("texts") else {"t0": 0, "t1": None}
                plain = not slot.get("texts") or text_styles.is_plain(first)
                first["text"] = text
                if recipe:   # kiểu chữ chọn đúng, không để máy đoán
                    if recipe not in text_styles.RECIPES:
                        raise layers_kit.LayerError("Kiểu chữ phải là một trong: " + ", ".join(text_styles.RECIPES) + ".")
                    override = {k: layers_kit.number(body[k], k, 0, 100 if k == "y" else 3) for k in ("y", "size") if body.get(k) not in (None, "")}
                    text_styles.dress(first, recipe, **override, **({"fg": str(body["fg"])[:9]} if body.get("fg") else {}))
                elif plain:   # chữ chưa ai chỉnh kiểu → tự mặc kiểu của chủ kênh
                    text_styles.auto(first, idx, len(project["slots"]))
                for k, hi in (("bgOpacity", 1), ("strokeWidth", 0.3), ("shadow", 1)):
                    if body.get(k) not in (None, ""):
                        first[k] = layers_kit.number(body[k], k, 0, hi)
                        if k == "bgOpacity":
                            first["background"] = "transparent" if first[k] <= 0 else "solid"
                if body.get("bg"):
                    first["bg"] = str(body["bg"])[:9]
                if body.get("anim") in ("none", "fade", "slide", "drop", "pop", "bounce", "wipe", "slideLeft"):
                    first["anim"] = body["anim"]
                if not slot.get("texts"):
                    slot["texts"] = [first]
            else:
                slot["texts"] = []
        except layers_kit.LayerError as error:
            raise ProjectError(str(error)) from None
    elif action == "audio":
        mode = body.get("mode")
        if mode == "original":
            if not (project.get("comp") and project["comp"] in S["comps"]()):
                raise ProjectError("Video này không có mẫu gốc để lấy tiếng.")
            project["originalAudio"] = True
            project["voiceEnabled"] = False
        elif mode == "voice":
            _enable_voice_mix(project, keep_music=True, lang=body.get("lang"), voice=body.get("voice"))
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
                try:   # video không có lời đọc: nhạc là âm thanh duy nhất nên không để nhỏ (0,25 chỉ hợp làm nền dưới giọng)
                    project["music"] = {"path": track, "vol": layers_kit.number(body.get("vol"), "vol", 0, 1, MUSIC_VOLUME)}
                except layers_kit.LayerError as error:
                    raise ProjectError(str(error)) from None
        else:
            raise ProjectError("Kiểu âm thanh không hợp lệ.")
    elif action == "voice":
        _voice_action(project, body)
    elif action == "voice_fit":
        extra["voiceFit"] = _voice_fit_action(project)
    elif action == "match":
        _match_reference(project)
    elif action == "split":
        _split_slot(project, int(body["slot"]), float(body.get("at", 0)))
    elif action in LAYER_ACTIONS:
        extra["fit"] = _layer_action(project, action, body)
    elif action in SOUND_ACTIONS:
        _sound_action(project, action, body, extra)
    elif action == "fit":
        extra["fit"] = _fit_action(project, body)
    elif action == "folder":
        project["folder"] = project_manager.normalize_folder(body.get("folder"))
        if project["folder"]:
            project_manager.create_folder({"product": project.get("product"), "folder": project["folder"]}, S["PROJ"], S["DATA"])
    elif action == "auto_sfx":
        import sound_library
        project["soundClips"] = sound_library.auto_sfx_clips(project)
        project["audioLayersVersion"] = 1
        extra["autoSfxAdded"] = sum(1 for c in project["soundClips"] if c.get("autoSync"))
    elif action == "cover":
        import cover_kit
        extra["cover"] = cover_kit.export_project_cover(
            project, title=body.get("title") or "", badge=body.get("badge") or "",
            style=body.get("style") or "editorial", pos=body.get("pos") or "bottom",
            accent=body.get("accent") or "#ffe27a", slot_idx=int(body.get("slot", 0) or 0),
            t_sec=body.get("t"), source_path=body.get("source") or "",
        )
    elif action == "transition":
        idx = int(body["slot"])
        if not 0 <= idx < n - 1:
            raise ProjectError("Cảnh chuyển tiếp không hợp lệ.")
        kind = str(body.get("kind") or "").strip()
        if not kind:
            project["slots"][idx].pop("transition", None)
        else:
            dur = max(0.07, min(1.0, float(body.get("duration") or 0.30)))
            align = body.get("align") if body.get("align") in ("center", "before", "after") else "center"
            project["slots"][idx]["transition"] = {"kind": kind, "duration": dur, "align": align}
    else:
        raise ProjectError("Thao tác không hợp lệ.")
    layers_kit.sync_talker(project)   # đổi cảnh (tách, ghép lại) thì lớp người nói của từng cảnh phải tính lại
    try:
        studio_paths.check_products(project)
    except ValueError as e:
        raise ProjectError(str(e), 409)
    _save(project)
    result = view(name)
    result.update({k: v for k, v in extra.items() if v is not None})
    return result


LAYER_ACTIONS = {"talker", "talker_place", "talker_remove", "layer", "callout", "compare", "grid", "clear", "camera", "graphic", "loupe"}
SOUND_ACTIONS = {"sfx", "sfx_clear", "whoosh"}
WHOOSH_VOLUME = 1.4   # mặc định cũ 0,14 chỉ hợp khi nhạc 0,25; bật qua action "whoosh" thì tiếng vút phải nghe thấy
VOICE_BGM_VOLUME = 0.22


def _enable_voice_mix(project, keep_music=True, lang=None, voice=None):
    project["originalAudio"] = False
    for c in project.get("soundClips", []):
        if c.get("kind") == "original":
            c["muted"] = True
    project["voiceEnabled"] = True
    project.setdefault("mix", {})["polish"] = True
    if voice:
        if not voice_library.has_voice(voice):
            raise ProjectError("Giọng đọc này chưa có trong thư viện.")
        project["voice"] = voice
    elif lang in ("vi", "en", "es") and voice_library.voice_lang(project.get("voice")) != lang:
        project["voice"] = voice_library.default_voice_for(lang)
    elif not voice_library.has_voice(project.get("voice")):
        project["voice"] = voice_library.default_voice_for(lang if lang in ("vi", "en", "es") else "vi")
    if keep_music and not project.get("musicMuted"):
        mus = project.get("music") or {}
        track = mus.get("path") if mus.get("path") and os.path.exists(mus["path"]) else pick_music(None)
        if track:
            vol = float(mus.get("vol", VOICE_BGM_VOLUME))
            project["music"] = {"path": track, "vol": VOICE_BGM_VOLUME if vol > 0.35 or vol <= 0 else vol}
            project["musicMuted"] = False
    voice_library.prewarm(project.get("voice"))


def _voice_action(project, body):
    slots = project["slots"]
    n = len(slots)
    if body.get("voice"):
        if not voice_library.has_voice(body["voice"]):
            raise ProjectError("Giọng đọc này chưa có trong thư viện.")
        project["voice"] = body["voice"]
    elif body.get("lang") in ("vi", "en", "es"):
        if voice_library.voice_lang(project.get("voice")) != body["lang"] or not voice_library.has_voice(project.get("voice")):
            project["voice"] = voice_library.default_voice_for(body["lang"])
    if body.get("rate") is not None:
        project["rate"] = f"{voice_library.rate_percent(body['rate']):+d}%"
    if "music" in body:
        if body["music"]:
            project["musicMuted"] = False
            mus = project.get("music") or {}
            track = mus.get("path") if mus.get("path") and os.path.exists(mus["path"]) else pick_music(None)
            if track:
                project["music"] = {"path": track, "vol": VOICE_BGM_VOLUME}
        else:
            project["musicMuted"] = True
    if body.get("fill") == "text":
        new_lines = []
        for s in slots:
            txt = ((s.get("texts") or [{}])[0].get("text") or "").strip() if s.get("texts") else ""
            if txt:
                new_lines.append({"a": s["a"], "b": s["b"], "text": txt})
        if not new_lines:
            raise ProjectError("Các cảnh chưa có chữ trên video để lấy làm lời đọc.")
        project["lines"] = new_lines
        _enable_voice_mix(project)
    elif body.get("fill") == "study":
        notes = clone_study.status(S["DATA"], _safe(project["name"]), slots).get("notes") or []
        new_lines = []
        for s, note in zip(slots, notes):
            txt = (note.get("speech") or note.get("text") or "").strip()
            if txt:
                new_lines.append({"a": s["a"], "b": s["b"], "text": txt})
        if not new_lines:
            raise ProjectError("Chưa có lời thoại từ video mẫu. Hãy bấm “Xem kỹ video mẫu” trước.")
        project["lines"] = new_lines
        _enable_voice_mix(project)
    if isinstance(body.get("lines"), list):
        built = []
        for idx, item in enumerate(body["lines"]):
            if isinstance(item, str):
                if idx < n and item.strip():
                    built.append({"a": slots[idx]["a"], "b": slots[idx]["b"], "text": item.strip()[:400]})
            elif isinstance(item, dict):
                txt = str(item.get("text") if "text" in item else item.get("say", "")).strip()[:400]
                if not txt:
                    continue
                if "slot" in item:
                    si = int(item["slot"])
                    if not 0 <= si < n:
                        raise ProjectError("Cảnh không hợp lệ.")
                    built.append({"a": slots[si]["a"], "b": slots[si]["b"], "text": txt})
                else:
                    a, b = float(item.get("a", 0)), float(item.get("b", 0))
                    if b > a:
                        built.append({"a": round(a, 3), "b": round(b, 3), "text": txt})
        built.sort(key=lambda x: x["a"])
        project["lines"] = built
        if built:
            _enable_voice_mix(project)
    if "slot" in body and "say" in body:
        si = int(body["slot"])
        if not 0 <= si < n:
            raise ProjectError("Cảnh không hợp lệ.")
        sa, sb = float(slots[si]["a"]), float(slots[si]["b"])
        say = str(body.get("say") or "").strip()[:400]
        kept = []
        for ln in project.get("lines") or []:
            mid = (float(ln.get("a", sa)) + float(ln.get("b", sb))) / 2.0
            if not (sa - 0.05 <= mid <= sb + 0.05):
                kept.append(ln)
        if say:
            kept.append({"a": sa, "b": sb, "text": say})
            _enable_voice_mix(project)
        kept.sort(key=lambda x: float(x.get("a", 0)))
        project["lines"] = kept
    if "enabled" in body:
        if body["enabled"]:
            _enable_voice_mix(project)
        else:
            project["voiceEnabled"] = False


def _ref_video(project, body):
    """Video mẫu của dự án (hoặc đường dẫn `ref` do người gọi đưa)."""
    given = str(body.get("ref") or "")
    if given:
        if not Path(given).is_file():
            raise ProjectError("Không thấy video mẫu ở đường dẫn ref.")
        return given
    if project.get("comp") and project["comp"] in S["comps"]():
        return studio_paths.ref_video(S["SPY"], project["comp"])
    raise ProjectError("Dự án không có video mẫu. Đưa thêm \"ref\": đường dẫn video mẫu.")


def _set_in_speed(project, slot, body):
    """Đặt tay điểm vào và tốc độ của clip trong cảnh; không cho vượt quá độ dài clip (ảnh tĩnh thì không có in/speed)."""
    clip = slot["clip"]
    item = _item(project["product"], clip.get("id"))
    if item["img"]:
        raise ProjectError("Clip này là ảnh tĩnh, không có điểm vào hay tốc độ.")
    try:
        speed = layers_kit.number(body.get("speed"), "speed", .25, 4, float(clip.get("speed") or 1))
        start = layers_kit.number(body.get("in"), "in", 0, max(0, item["dur"]), float(clip.get("in") or 0))
    except layers_kit.LayerError as error:
        raise ProjectError(str(error)) from None
    need = (slot["b"] - slot["a"]) * speed
    if start + need > item["dur"] + .05:
        raise ProjectError(f"Clip dài {item['dur']:.1f} giây: từ giây {start:g} với tốc độ ×{speed:g} cần {need:.1f} giây nên không đủ. "
                           f"Lùi điểm vào về ≤ {max(0, item['dur'] - need):.1f} hoặc đổi tốc độ.")
    clip["in"], clip["speed"] = round(start, 3), round(speed, 3)


def _fit_action(project, body):
    """Chọn điểm vào (in) và tốc độ (speed) của clip trong một cảnh cho khớp nhịp cử động của mẫu. Điểm thấp thì không đổi gì."""
    slot = layers_kit.slot_at(project, body.get("slot"))
    ref = _ref_video(project, body)
    a = float(body.get("ref_a", slot["a"]))
    b = float(body.get("ref_b", slot["b"]))
    ids = body.get("clips")
    if ids is None:
        ids = [(slot.get("clip") or {}).get("id")]
    if not isinstance(ids, list) or not ids or not all(ids):
        raise ProjectError("Cảnh chưa có clip. Đưa \"clips\": [mã clip ứng viên].")
    items = [_item(project["product"], i) for i in ids[:12]]
    speeds = tuple(layers_kit.number(s, "speed", .25, 4) for s in body["speeds"]) if body.get("speeds") else clip_match.SPEEDS
    options = {"speeds": speeds, "min_score": layers_kit.number(body.get("min_score"), "min_score", 0, 1, clip_match.MIN_SCORE),
               "focus": "center" if body.get("focus") == "center" else "full"}
    try:
        ranked = clip_match.best_of(ref, a, b, items, **options)
    except clip_match.MatchError as error:
        raise ProjectError(str(error)) from None
    best = next((r for r in ranked if r.get("ok")), None)
    out = {"slot": body.get("slot"), "ok": bool(best), "ranked": [{k: r.get(k) for k in ("id", "name", "ok", "in", "speed", "score", "reason")} for r in ranked[:5]]}
    if not best:
        out["reason"] = (ranked[0].get("reason") if ranked else "") or "Không có đoạn khớp."
        return out
    item = next(i for i in items if i["id"] == best["id"])
    if body.get("apply", True):
        slot["clip"] = {"id": item["id"], "path": item["path"], "name": item["name"], "in": best["in"], "cx": 0.5, "speed": best["speed"]}
    out["chosen"] = {"id": best["id"], "in": best["in"], "speed": best["speed"], "score": best["score"]}
    out["note"] = "Điểm chỉ đo nhịp cử động, không biết hành động. Mở ảnh cạnh nhau (GET /api/easy/sheet) rồi chỉnh in/speed nếu còn lệch."
    return out


def _fit_talker(project, body):
    talker = project["talker"]
    if talker.get("img") or not talker.get("dur"):
        return {"ok": False, "reason": "Người nói là ảnh tĩnh, không có cử động để khớp."}
    try:
        result = clip_match.fit_clip(_ref_video(project, body), talker["a"], talker["b"], talker["path"], talker["dur"], speeds=(1.0,),
                                     min_score=layers_kit.number(body.get("min_score"), "min_score", 0, 1, clip_match.MIN_SCORE), focus="center")
    except clip_match.MatchError as error:
        raise ProjectError(str(error)) from None
    if result.get("ok"):
        talker["in"] = result["in"]
        layers_kit.sync_talker(project)
    return {"ok": result["ok"], "talker": True, "in": result.get("in"), "score": result.get("score"), "reason": result.get("reason", ""),
            "note": "Chỉ đo nhịp cử động, hãy xem ảnh cạnh nhau (GET /api/easy/sheet) rồi chỉnh \"in\" nếu cử chỉ chưa trùng."}


def _sound_action(project, action, body, extra):
    try:
        if action == "sfx":
            clip = sfx_kit.add(project, body.get("sound"), body.get("at", 0), body.get("slot"), body.get("volume"), body.get("duration"), body.get("why", ""))
            extra["sfx"] = sfx_kit.listing(project)
            extra["sfxAdded"] = {"at": clip["start"], "name": clip["name"], "length": clip["duration"]}
        elif action == "sfx_clear":
            extra["sfxRemoved"] = sfx_kit.clear(project, body.get("slot"))
        else:   # whoosh
            on = body.get("on", True) not in (False, 0, "0", "false")
            project["whoosh"] = on
            if on:
                project["whooshVol"] = layers_kit.number(body.get("volume"), "volume", 0, 2, WHOOSH_VOLUME)
    except (sfx_kit.SfxError, layers_kit.LayerError) as error:
        raise ProjectError(str(error)) from None


def sheet(name, ref=""):
    """Ảnh cạnh nhau cho từng cảnh: ba khung của mẫu (trên) và ba khung của bản dựng xem thử gần nhất (dưới)."""
    project = _load(name)
    video = _ref_video(project, {"ref": ref})
    render = _render_path(name)
    scenes = [(s["a"], s["b"]) for s in project["slots"]]
    prefix = str(Path(S["OUT"]) / (project_manager.name_key(name) + "_so-canh"))
    files = clip_match.compare_sheets(video, render, scenes, prefix)
    return {"sheets": [{"path": f, "url": "/out/" + Path(f).name} for f in files], "scenesPerSheet": 6}


def _render_path(name, quality=""):
    files = project_manager.render_files(project_manager.name_key(name), S["OUT"])
    pick = next((f for f in files if not quality or f["kind"] == quality), None)
    if not pick:
        raise ProjectError("Chưa có bản dựng. Dựng xem thử trước (POST /api/easy/render).", 404)
    for root in project_manager.output_roots(S["OUT"]):
        if (Path(root) / pick["name"]).is_file():
            return str(Path(root) / pick["name"])
    raise ProjectError("Không thấy file bản dựng.", 404)


def audio_report(name, quality=""):
    project = _load(name)
    return audio_check.check(_render_path(name, quality), project)


def _item(product, clip_id, what="Clip"):
    item = next((i for i in _items(product) if i["id"] == str(clip_id)), None)
    if not item:
        raise ProjectError(f"{what} này không thuộc sản phẩm đang chọn.", 409)
    return item


def _layer_action(project, action, body):
    """Dựng lớp cho cảnh (người nói, ảnh chèn, chú thích, trước/sau, lưới). Số tính trong layers_kit.py."""
    product = project["product"]
    scene = lambda: layers_kit.slot_at(project, body.get("slot"))
    try:
        if action == "talker":
            layers_kit.set_talker(project, _item(product, body.get("clip"), "Người nói"), body.get("a"), body.get("b"), body.get("x"), body.get("y"),
                                  body.get("sw"), body.get("audio"), body.get("vol"), body.get("in"),
                                  anim=body.get("anim", "fade"), exit_anim=body.get("exit", "fade"), delay=body.get("delay", 0.0))
            if body.get("fit"):   # chọn điểm vào cho cử chỉ trùng nhịp với người trong mẫu
                return _fit_talker(project, body)
        elif action == "talker_place":
            layers_kit.place_talker(project, body.get("slot"), body.get("x"), body.get("y"), body.get("sw"))
        elif action == "talker_remove":
            layers_kit.remove_talker(project)
        elif action == "layer":
            layers_kit.add_layer(scene(), _item(product, body.get("clip")), **{k: body.get(k) for k in
                                 ("x", "y", "w", "ar", "t0", "t1", "shape", "anim", "label", *layers_kit.STYLE_KEYS, "bc")})
        elif action == "callout":
            layers_kit.add_callout(scene(), body.get("text"), body.get("x"), body.get("y"), body.get("lx"), body.get("ly"),
                                   **{k: body.get(k) for k in ("line", "bg", "fg", "size", "t0", "t1", "style")})
        elif action == "compare":
            layers_kit.add_compare(scene(), _item(product, body.get("before"), "Ảnh trước"), _item(product, body.get("after"), "Ảnh sau"))
        elif action == "grid":
            ids = body.get("clips") or []
            if not isinstance(ids, list):
                raise ProjectError("clips phải là danh sách mã clip.")
            layers_kit.add_grid(scene(), [_item(product, i) for i in ids], body.get("cols", 3), body.get("rows", 4))
        elif action == "clear":
            layers_kit.clear(project, body.get("slot"), body.get("what") or "layers")
        elif action == "camera":
            layers_kit.set_camera(project, body.get("slot"), body.get("preset"), **{
                k: body.get(k) for k in ("scale", "cx", "cy", "inAt", "inDur", "outAt", "outDur", "ease", "motionBlur", "scope", "moves")
                if k in body
            })
        elif action == "graphic":
            layers_kit.add_graphic(scene(), body.get("kind") or "notif", **{
                k: body.get(k) for k in ("title", "text", "time", "badge", "theme", "accent", "items", "stagger",
                                         "toggleDelay", "fromVal", "toVal", "prefix", "suffix", "label", "countDur",
                                         "stars", "quote", "author", "amount", "currency", "leftTitle", "leftPrice",
                                         "leftSub", "rightTitle", "rightPrice", "rightSub", "totalLabel", "total",
                                         "stamp", "stampStyle", "user", "incoming", "reply", "replyDelay", "typeDur",
                                         "dont", "do", "steps", "fillDur", "avatar", "avatar_path", "x", "y", "w", "t0", "t1", "anim", "exit", "sfx")
                if k in body
            })
        elif action == "loupe":
            layers_kit.set_loupe(project, body.get("slot"), enabled=bool(body.get("enabled", True)), **{
                k: body.get(k) for k in ("x", "y", "lx", "ly", "radius", "zoom", "dim", "blur", "ringColor", "ringWidth", "handle", "t0", "t1", "animDur")
                if k in body
            })
    except layers_kit.LayerError as error:
        raise ProjectError(str(error)) from None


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


def _voice_fit_action(project):
    """Voice-First Timing (học từ Keyframes): tổng hợp giọng đọc trước, đo thời lượng nói thực tế
    của từng câu rồi co giãn độ dài từng cảnh khớp đúng nhịp thở câu nói (không tua méo giọng)."""
    if "tts" not in S:
        raise ProjectError("Chức năng đo nhịp giọng chỉ chạy khi mở qua server Studio.")
    slots = project["slots"]
    lines = project.get("lines") or []
    say_per_slot = [_slot_say(lines, s) for s in slots]
    if not any(say_per_slot):
        raise ProjectError("Hãy gõ lời đọc AI cho các cảnh trước khi co cảnh khớp nhịp lời.")
    voice = project.get("voice") if voice_library.has_voice(project.get("voice")) else voice_library.default_voice_for("vi")
    rate = f"{voice_library.rate_percent(project.get('rate') or '+0%'):+d}%"
    active_idxs = [i for i, txt in enumerate(say_per_slot) if txt]
    paths = asyncio.run(S["tts"]([{"text": say_per_slot[i]} for i in active_idxs], voice, rate))
    lib_by_id = {it["id"]: it for it in _items(project["product"])}
    measured = {}
    for idx, p in zip(active_idxs, paths):
        try:
            st, en = voice_rhythm.speech_bounds(p)
        except Exception:
            st, en = 0.0, float(S["probe_dur"](p))
        measured[idx] = (round(float(st), 4), round(float(en), 4))

    t = 0.0
    new_lines = []
    report = []
    for i, s in enumerate(slots):
        old_dur = max(0.5, float(s["b"]) - float(s["a"]))
        if i in measured:
            st, en = measured[i]
            dur = round(max(1.2, (en - st) + 0.24), 2)
        else:
            dur = round(old_dur, 2)
        s["a"], s["b"] = round(t, 2), round(t + dur, 2)
        clip = s.get("clip") or {}
        item = lib_by_id.get(clip.get("id"))
        if item and not item.get("img") and float(item.get("dur") or 0) > 0:
            src_dur = float(item["dur"])
            spd = float(clip.get("speed") or 1.0)
            cin = float(clip.get("in") or 0.0)
            if cin + dur * spd > src_dur:
                clip["in"] = round(max(0.0, src_dur - dur * spd), 3)
                if clip["in"] == 0.0 and dur * spd > src_dur:
                    clip["speed"] = round(max(0.5, min(spd, (src_dur - 0.05) / dur)), 3)
        if i in measured:
            st, en = measured[i]
            new_lines.append({
                "a": s["a"], "b": s["b"], "text": say_per_slot[i],
                "voiceRate": rate, "trimStart": st, "trimEnd": en,
                "trimVoice": voice, "trimRate": rate, "trimText": say_per_slot[i],
            })
            report.append({"scene": i + 1, "speech": round(en - st, 2), "duration": dur})
        t += dur
    project["lines"] = new_lines
    _enable_voice_mix(project)
    return {"scenesRetimed": len(report), "totalDuration": round(t, 2), "report": report}


def preflight(name):
    return preflight_check.check_project(_load(name))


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
    gate = preflight_check.check_project(project)
    if quality == "final" and not gate["ok"] and not body.get("force") and not body.get("ui"):
        bullets = "; ".join(gate["blockers"])
        raise ProjectError(f"Chưa qua cổng kiểm định preflight trước khi xuất bản cuối: {bullets}", 422)
    _save(project)   # keeps the extracted audio layer so the next render is instant
    job = S["start_render"](project, quality)
    if job is None:
        raise ProjectError("Studio đang làm một video khác. Chờ xong rồi bấm lại.", 409)
    return {"job": job, "preflight": gate}


def list_projects(product):
    items = []
    for it in project_manager.projects(S["PROJ"], S["OUT"]):
        if it.get("valid") and it.get("product") == product:
            items.append({"name": it["name"], "folder": it.get("folder", ""), "modified": it["modified"], "scenes": it["scenes"], "duration": round(it["duration"], 1),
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
    # Optional Chain Last Frame (auto-extract previous scene's sharpest final frame, or accept pre-extracted frame)
    chain_frames = {}
    chain_mode = "ref" if str(body.get("chain_mode") or "").lower() == "ref" else "direct"
    raw_chain = body.get("chain_last_frame")
    if raw_chain:
        if isinstance(raw_chain, dict):
            for k, v in raw_chain.items():
                if v:
                    chain_frames[int(k)] = v
        elif isinstance(raw_chain, str) and raw_chain.strip():
            chain_frames[idxs[0]] = raw_chain.strip()
        elif raw_chain is True and idxs[0] > 0:
            try:
                ext = ai_scene.extract_last_frame(project=name, slot=idxs[0], from_prev=True)
                chain_frames[idxs[0]] = ext["filename"]
            except ValueError as e:
                raise ProjectError(str(e), 409)
    setting_refs_override = body.get("setting_refs") if "setting_refs" in body else None
    if body.get("agent") == "template":
        import base64
        import ai_scene as _ai_scene
        import clip_marks
        import flow_workspace
        scope = str(idxs[0]) if len(idxs) == 1 else "all"
        flow = flow_workspace.new_flow(name, scope)
        instructions = str(body.get("notes", "")).strip()[:600]
        c = muse_setup.require_context(project["product"])
        graph = flow["workflow"]
        by_id = {n["id"]: n for n in graph["nodes"]}
        comp = project.get("comp") or ""
        n_prod_refs = len(c.get("references") or [])
        for i in idxs:
            slot = project["slots"][i]
            base = f"scene_{i + 1}_"
            length = max(0.5, float(slot["b"]) - float(slot["a"]))
            has_layout_ref = False
            if comp and base + "image" in by_id and not (i in chain_frames and chain_mode == "direct"):
                try:
                    frames = _ai_scene.scene_frames(comp, float(slot["a"]), float(slot["b"]), 3)
                    pick = frames[len(frames) // 2] if frames else ""
                    fp = os.path.join(_ai_scene.SFRAMES, pick) if pick else ""
                    if fp and os.path.isfile(fp):
                        b64 = base64.b64encode(open(fp, "rb").read()).decode("ascii")
                        img_node = by_id[base + "image"]
                        ref_id = base + "layout_ref"
                        graph["nodes"].append({
                            "id": ref_id, "type": "imageInput",
                            "x": int(img_node.get("x", 670)) - 370, "y": int(img_node.get("y", 0)) - 220,
                            "data": {"localDataUrl": "data:image/jpeg;base64," + b64,
                                     "customName": f"Khung mẫu cảnh {i + 1} (chỉ lấy bố cục)",
                                     "studioLayoutRef": True},
                        })
                        graph["edges"].append({
                            "id": f"{ref_id}_{base}image_reference",
                            "source": ref_id, "sourcePort": "image",
                            "target": base + "image", "targetPort": "reference",
                        })
                        has_layout_ref = True
                except Exception:
                    pass
            visual = str((slot.get("analysis") or {}).get("visual") or "").strip()
            has_prod_edge = any(e.get("source") == "product_references" and e.get("target") == base + "image" for e in graph["edges"])
            attached_prod = n_prod_refs if has_prod_edge else 0
            lines = [flow_workspace.lock_text(c), f"SCENE {i + 1} ({length:.1f}s)."]
            if has_layout_ref:
                if attached_prod > 0:
                    lines.append(
                        f"Reference guide: attached photo(s) 1–{attached_prod} show our product ({c['name']}). "
                        "Use the LAST attached photo for camera angle, framing and lighting layout only, creating a fresh original shot featuring our product with clean natural details."
                    )
                else:
                    lines.append(
                        "Reference guide: match the attached photo's camera angle, framing and lighting mood as a fresh original shot for our product."
                    )
            if visual:
                lines.append("Shot: " + visual)
            if instructions:
                lines.append("Direction: " + instructions)
            elif not visual and not has_layout_ref:
                lines.append("Shot: " + flow_workspace._default_scene_visual(slot, c))
            prompt_text = "\n".join(lines)
            if base + "prompt" in by_id:
                by_id[base + "prompt"]["data"]["text"] = prompt_text
                by_id[base + "prompt"]["data"]["studioTemplateNotes"] = instructions
            segs = clip_marks.segments(length)
            motion_names = [("motion", "video")] + [(f"motion_{k}", f"video_{k}") for k in range(2, 12) if base + f"motion_{k}" in by_id]
            for k, (m, _v) in enumerate(motion_names):
                if base + m in by_id:
                    motion_lines = [
                        f"Motion: {instructions}" if instructions else "Motion: smooth natural subject movement and gentle camera motion starting from the attached first frame. One continuous take.",
                        clip_marks.timing_note(length, segs, k),
                    ]
                    by_id[base + m]["data"]["text"] = "\n".join(motion_lines)
                    by_id[base + m]["data"]["studioTemplateNotes"] = instructions
        flow_workspace.apply_continuity_to_graph(
            graph, project, idxs,
            setting_refs=setting_refs_override, chain_frames=chain_frames, chain_mode=chain_mode,
        )
        graph["settings"]["studioRev"] = os.urandom(5).hex()
        flow_workspace.save_flow({"project": name, "scope": scope, "flow": flow})
        return {"scope": scope, "ready": True, "chain_direct": bool(chain_frames and chain_mode == "direct")}
    try:
        return ai_plan.start(
            name, idxs, str(body.get("agent", "")), str(body.get("notes", ""))[:600],
            setting_refs=setting_refs_override, chain_frames=chain_frames, chain_mode=chain_mode,
        )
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
    if path == "/api/easy/sfx":   # tìm tiếng động trong kho: ?q=pop&category=&limit=
        return sfx_kit.search((q.get("q") or [""])[0], (q.get("category") or [""])[0], (q.get("limit") or ["40"])[0])
    if path == "/api/easy/audio-check":   # đo âm thanh bản dựng gần nhất: ?name=&quality=preview|final
        return audio_report(q["name"][0], (q.get("quality") or [""])[0])
    if path == "/api/easy/preflight":   # cổng kiểm định đủ luật trước khi dựng: ?name=
        return preflight(q["name"][0])
    if path == "/api/easy/sheet":   # ảnh mẫu / bản dựng cạnh nhau từng cảnh: ?name=
        return sheet(q["name"][0], (q.get("ref") or [""])[0])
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
