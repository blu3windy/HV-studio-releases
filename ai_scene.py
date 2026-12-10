"""AI helpers for HV Studio: scene frames of the competitor video -> structured generation prompt / flow (via the local
Claude Code CLI, i.e. the user's own login), and import of AI-generated media back into the library (category 'ai')."""
import hashlib
import json
import os
import re
import shutil
import threading

import cv2

from studio_paths import AI_MEDIA, REFERENCE
import studio_paths
import muse_setup
import project_storage

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SFRAMES = os.path.join(DATA, "sframes")
PROJECTS_DIR = os.path.join(DATA, "projects")
SPY = os.fspath(REFERENCE)
AI_DIR = os.fspath(AI_MEDIA)
IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")
VID_EXTS = (".mp4", ".mov", ".webm", ".mkv", ".m4v")
os.makedirs(SFRAMES, exist_ok=True)
os.makedirs(AI_DIR, exist_ok=True)


def _read_project_doc(project_name):
    if not re.fullmatch(r"[\w-]+", str(project_name or "")):
        raise ValueError("Tên dự án không hợp lệ.")
    fp = os.path.join(PROJECTS_DIR, f"{project_name}.json")
    if not os.path.isfile(fp):
        raise ValueError(f"Không tìm thấy dự án: {project_name}")
    with open(fp, encoding="utf-8-sig") as stream:
        doc = json.load(stream)
    return fp, studio_paths.remap_tree(doc)


def _library_items(product=None):
    lp = os.path.join(DATA, "library.json")
    if not os.path.isfile(lp):
        return []
    try:
        with open(lp, encoding="utf-8-sig") as stream:
            items = json.load(stream)
    except Exception:
        return []
    out = []
    for it in items if isinstance(items, list) else []:
        if product and it.get("product") and it.get("product") != product:
            continue
        out.append(it)
    return out


def _stage_sframe(src_path, prefix="ref"):
    """Copy or convert an image file into SFRAMES as a crisp JPEG with deterministic content-hash name."""
    fp = studio_paths.remap(str(src_path or ""))
    if not fp or not os.path.isfile(fp):
        raise ValueError("Không tìm thấy ảnh tham chiếu trên máy.")
    with open(fp, "rb") as _f:
        raw = _f.read()
    digest = hashlib.sha1(raw).hexdigest()[:12]
    safe_pre = re.sub(r"[^a-z0-9_]+", "", str(prefix or "ref").lower()) or "ref"
    fn = f"{safe_pre}_{digest}.jpg"
    dst = os.path.join(SFRAMES, fn)
    if not os.path.isfile(dst):
        img = cv2.imread(fp)
        if img is None:
            raise ValueError(f"Không đọc được file ảnh: {os.path.basename(fp)}")
        cv2.imwrite(dst, img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return fn, dst


def _resolve_image_ref(ref, product=None):
    """Resolve a library ID, SFRAMES filename, dict, or local image path into a clean setting-ref record."""
    if isinstance(ref, dict):
        ref = ref.get("id") or ref.get("filename") or ref.get("path") or ""
    raw = str(ref or "").strip()
    if not raw:
        raise ValueError("Thiếu ảnh tham chiếu.")
    # 1. Library item ID
    for it in _library_items(product):
        if it.get("id") == raw:
            p = studio_paths.remap(str(it.get("path") or ""))
            if not p or not os.path.isfile(p) or not p.lower().endswith(IMG_EXTS):
                raise ValueError(f"Mục thư viện '{raw}' không phải ảnh hợp lệ.")
            fn, staged = _stage_sframe(p, prefix="lock")
            return {"id": it["id"], "name": it.get("name") or os.path.basename(p), "path": p, "filename": fn, "url": "/sframe/" + fn}
    # 2. Existing filename in SFRAMES
    if re.fullmatch(r"[\w.\-]+\.(?:jpg|jpeg|png|webp)", raw, re.I):
        sf = os.path.join(SFRAMES, raw)
        if os.path.isfile(sf):
            fn, staged = _stage_sframe(sf, prefix="lock")
            return {"id": "", "name": raw, "path": staged, "filename": fn, "url": "/sframe/" + fn}
    # 3. Direct image path on disk
    p = studio_paths.remap(raw)
    if os.path.isfile(p) and p.lower().endswith(IMG_EXTS):
        fn, staged = _stage_sframe(p, prefix="lock")
        return {"id": "", "name": os.path.basename(p), "path": p, "filename": fn, "url": "/sframe/" + fn}
    raise ValueError(f"Không tìm thấy ảnh tham chiếu hợp lệ: {raw[:80]}")


def _project_setting_refs(project_doc):
    """Return resolved valid setting_refs (up to 2) from a project dict."""
    prod = project_doc.get("product") or studio_paths.DEFAULT_PRODUCT
    out = []
    seen = set()
    for entry in (project_doc.get("settingRefs") or [])[:4]:
        try:
            rec = _resolve_image_ref(entry, product=prod)
            key = rec["filename"]
            if key not in seen:
                seen.add(key)
                out.append(rec)
            if len(out) >= 2:
                break
        except ValueError:
            continue
    return out


def get_setting_refs(project_name):
    """Return active project setting_refs (Scene Lock) + selectable library image candidates."""
    _, doc = _read_project_doc(project_name)
    prod = doc.get("product") or studio_paths.DEFAULT_PRODUCT
    active = _project_setting_refs(doc)
    items = _library_items(prod)
    cands = []
    for it in items:
        p = studio_paths.remap(str(it.get("path") or ""))
        if not it.get("img") and not p.lower().endswith(IMG_EXTS):
            continue
        if not p or not os.path.isfile(p):
            continue
        # Prioritize 3D stage renders & product room stills at the top!
        cat = str(it.get("cat") or "").lower()
        prio = 0 if "3d_stage" in p.lower() else (1 if cat in ("ai", "01_product", "product") else 2)
        cands.append({
            "id": it["id"],
            "name": it.get("name") or os.path.basename(p),
            "cat": it.get("cat") or "",
            "thumb": f"/thumb/{it['id']}.jpg" if it.get("id") else "",
            "w": it.get("w") or 0,
            "h": it.get("h") or 0,
            "_prio": prio,
        })
    cands.sort(key=lambda x: (x["_prio"], str(x["name"]).lower()))
    for c in cands:
        c.pop("_prio", None)
    return {"ok": True, "project": project_name, "product": prod, "refs": active, "candidates": cands[:48]}


def set_setting_refs(project_name, refs):
    """Persist up to 2 project-level room/setting reference images (Scene Lock) in project.json."""
    if not isinstance(refs, list):
        raise ValueError("Danh sách ảnh khóa bối cảnh phải là mảng (tối đa 2 ảnh).")
    if len(refs) > 2:
        raise ValueError("Chỉ chọn tối đa 2 ảnh khóa bối cảnh để Muse bám phòng chuẩn nhất.")
    fp, doc = _read_project_doc(project_name)
    prod = doc.get("product") or studio_paths.DEFAULT_PRODUCT
    saved = []
    seen = set()
    for r in refs:
        rec = _resolve_image_ref(r, product=prod)
        if rec["filename"] in seen:
            continue
        seen.add(rec["filename"])
        saved.append({"id": rec["id"], "name": rec["name"], "path": rec["path"], "filename": rec["filename"]})
    doc["settingRefs"] = saved
    project_storage.write(fp, doc)
    return get_setting_refs(project_name)


def _resolve_video_for_last_frame(video_path=None, project=None, slot=None, from_prev=False, clip_id=None):
    """Find the concrete video path + metadata for Chain Last Frame extraction."""
    used_slot = None
    if video_path:
        fp = studio_paths.remap(str(video_path))
        if os.path.isfile(fp):
            return fp, used_slot, None
        raise ValueError(f"Không tìm thấy video nguồn: {video_path}")

    if clip_id:
        for it in _library_items():
            if it.get("id") == str(clip_id):
                fp = studio_paths.remap(str(it.get("path") or ""))
                if os.path.isfile(fp) and not it.get("img"):
                    return fp, used_slot, it.get("product")
        raise ValueError(f"Không tìm thấy clip video '{clip_id}' trong thư viện.")

    if project is not None and slot is not None:
        _, doc = _read_project_doc(project)
        slots = doc.get("slots") or []
        idx = int(slot) - 1 if from_prev else int(slot)
        if idx < 0:
            raise ValueError("Cảnh đầu tiên không có cảnh trước để nối khung cuối.")
        if idx >= len(slots):
            raise ValueError(f"Cảnh {idx + 1} không tồn tại trong dự án.")
        used_slot = idx
        s = slots[idx]
        # 1. Assigned slot clip (video)
        c = s.get("clip") or {}
        cand = studio_paths.remap(str(c.get("path") or ""))
        if cand and os.path.isfile(cand) and cand.lower().endswith(VID_EXTS):
            return cand, used_slot, doc.get("product")
        # 2. Latest AI-generated video output on that slot
        for o in reversed((s.get("ai") or {}).get("outputs") or []):
            if o.get("img"):
                continue
            op = studio_paths.remap(str(o.get("path") or ""))
            if op and os.path.isfile(op) and op.lower().endswith(VID_EXTS):
                return op, used_slot, doc.get("product")
        raise ValueError(f"Cảnh {idx + 1} chưa có clip video (chỉ có ảnh hoặc đang trống) nên chưa rút được khung cuối.")

    raise ValueError("Cần truyền project + slot, hoặc clip_id, hoặc path của video.")


def extract_last_frame(video_path=None, project=None, slot=None, from_prev=False, clip_id=None, import_library=False, product=None):
    """Extract the sharpest non-black frame from the final 0.35s of a video clip for seamless Chain Last Frame."""
    fp, used_slot, inferred_prod = _resolve_video_for_last_frame(
        video_path=video_path, project=project, slot=slot, from_prev=from_prev, clip_id=clip_id,
    )
    cap = cv2.VideoCapture(fp)
    if not cap.isOpened():
        raise ValueError(f"Không mở được video để rút khung cuối: {os.path.basename(fp)}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
        if fps <= 1.0 or fps > 240.0:
            fps = 30.0
        n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        dur = (n_frames / fps) if n_frames > 0 else 0.0

        # Sample 4 candidate timestamps in the last ~0.45s so we avoid black fade-outs and motion blur!
        offsets = (0.08, 0.18, 0.28, 0.42)
        candidates = []
        if dur > 0.15:
            times = sorted({max(0.0, dur - off) for off in offsets}, reverse=True)
            for t in times:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ok, fr = cap.read()
                if ok and fr is not None and fr.size > 0:
                    candidates.append((t, fr))
        if not candidates and n_frames > 0:
            for fidx in range(max(0, n_frames - 1), max(-1, n_frames - 12), -3):
                cap.set(cv2.CAP_PROP_POS_FRAMES, fidx)
                ok, fr = cap.read()
                if ok and fr is not None and fr.size > 0:
                    candidates.append((fidx / fps, fr))
        if not candidates:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, fr = cap.read()
            if ok and fr is not None and fr.size > 0:
                candidates.append((0.0, fr))
    finally:
        cap.release()

    if not candidates:
        raise ValueError(f"Video không có khung hình đọc được: {os.path.basename(fp)}")

    best_score = -1.0
    best_t, best_fr, best_sharp, best_luma = candidates[0][0], candidates[0][1], 0.0, 0.0
    for idx_c, (t, fr) in enumerate(candidates):
        gray = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        luma = float(gray.mean())
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        # Heavily penalize near-black fade-out frames (<18 luma) and slightly prefer frames closer to the exact end!
        luma_weight = 1.0 if luma >= 18.0 else max(0.02, luma / 360.0)
        recency_bonus = 1.0 + max(0.0, 0.12 - idx_c * 0.03)
        score = (sharp + 1.0) * luma_weight * recency_bonus
        if score > best_score:
            best_score, best_t, best_fr, best_sharp, best_luma = score, t, fr, sharp, luma

    st_info = os.stat(fp)
    key = f"{fp}|{st_info.st_size}|{int(st_info.st_mtime)}|{best_t:.3f}"
    fn = f"chain_{hashlib.sha1(key.encode('utf-8')).hexdigest()[:12]}.jpg"
    out_fp = os.path.join(SFRAMES, fn)
    cv2.imwrite(out_fp, best_fr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    h, w = best_fr.shape[:2]

    imported = None
    if import_library:
        pid = product or inferred_prod or studio_paths.DEFAULT_PRODUCT
        stem = os.path.splitext(os.path.basename(fp))[0][:40]
        with open(out_fp, "rb") as _f:
            imported = import_file(_f.read(), f"chain_last_{stem}.jpg", source="ChainFrame", product=pid)

    return {
        "ok": True,
        "filename": fn,
        "url": "/sframe/" + fn,
        "path": out_fp,
        "width": int(w),
        "height": int(h),
        "source_path": fp,
        "source_name": os.path.basename(fp),
        "source_time": round(best_t, 3),
        "sharpness": round(best_sharp, 1),
        "luma": round(best_luma, 1),
        "slot": used_slot,
        "imported": imported,
    }


def scene_frames(comp, a, b, n=3):
    """n evenly spaced frames inside [a,b] of the competitor video -> list of file names in data/sframes"""
    cap = cv2.VideoCapture(os.fspath(studio_paths.ref_video(SPY, comp)))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    out = []
    for k in range(n):
        t = a + (b - a) * (k + 0.5) / n
        fn = f"{comp}_{int(a*100)}_{int(b*100)}_{k}.jpg"
        fp = os.path.join(SFRAMES, fn)
        if not os.path.exists(fp):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, fr = cap.read()
            if not ok:
                continue
            fr = cv2.resize(fr, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)  # source is only 360x640
            cv2.imwrite(fp, fr, [cv2.IMWRITE_JPEG_QUALITY, 88])
        out.append(fn)
    cap.release()
    return out


PROMPT = """You are a senior prompt engineer for AI image/video generators (text-to-image, image-to-video).
Look at the frame image files listed below with the Read tool. They are consecutive frames of ONE scene (a {dur:.1f}s shot) of a vertical (9:16) social-media ad.
Recreate this scene as a NEW original shot for this product: {product_context}.
Keep the same shot type, framing, camera movement, pacing and mood, but do NOT copy identifiable people, logos, clinic watermarks or competitor brand text.

Frames:
{frames}

On-screen text in the original scene: {text}
Voice-over in the original scene: {voice}
Extra wishes from the user: {notes}

Reply with ONE JSON object only (no markdown fences, no commentary) with exactly these keys:
{{
 "summary_vi": "1-2 câu tiếng Việt mô tả cảnh gốc",
 "shot": {{"type": "", "framing": "", "camera_motion": "", "lighting": "", "setting": "", "style": ""}},
 "subject": "who/what is in frame (generic, no real person)",
 "onscreen_text": "text overlay seen in the scene, or empty",
 "image_prompt": "English prompt for the FIRST FRAME (photoreal, 9:16, very concrete: subject, framing, lens, light, skin/texture details, product placement)",
 "video_prompt": "English prompt for the motion over the whole {dur:.0f}s shot (camera + subject movement, no cuts)",
 "negative_prompt": "things to avoid (text artifacts, extra fingers, watermark, distorted faces, ...)",
 "duration_s": {dur:.1f},
 "flow": [
   {{"step": 1, "goal": "", "tool_hint": "text-to-image | image-to-video | upscale | lip-sync | edit", "prompt": "", "note": "settings: 9:16, seed/consistency, what to check"}}
 ],
 "tips_vi": ["2-4 gợi ý ngắn tiếng Việt để cảnh khớp phong cách và dễ ghép vào video"]
}}
The flow must be a runnable step-by-step plan (usually: 1 generate the first-frame image, 2 animate it to a {dur:.0f}s clip, 3 optional fixes) that works with generic tools (Midjourney/Flux/GPT-image style image models and Veo/Kling/Seedance/Runway style video models)."""


def product_id(body):
    pid = body.get("product")
    if not pid and body.get("comp"):
        with open(os.path.join(DATA, "competitors.json"), encoding="utf-8") as stream:
            pid = json.load(stream).get(body["comp"], {}).get("product")
    pid = pid or studio_paths.DEFAULT_PRODUCT
    if pid not in studio_paths.PRODUCTS:
        raise ValueError("Unknown product: " + str(pid))
    return pid


def build_prompt(frames, dur, text, voice, notes, product=None):
    fl = "\n".join(f"- data/sframes/{f}" for f in frames)
    pid = product or studio_paths.DEFAULT_PRODUCT
    context = product_text(pid) + '. Use the supplied authentic package photos; preserve package shape, label and proportions; never invent readable label text or promised results'
    return PROMPT.format(product_context=context, frames=fl, dur=dur, text=text or "(none readable)", voice=voice or "(none)", notes=notes or "(none)")


JOBS_DIR = os.path.join(DATA, "ai_jobs")
os.makedirs(JOBS_DIR, exist_ok=True)

TYPE_DESC = {
    "macro": "extreme macro close-up of the area the product is used on, natural texture, shallow depth of field",
    "product": "clean product shot of {product} on a soft background",
    "ingredient": "flat-lay of natural ingredients next to {product}",
    "beforeafter": "close-up of the area the product is used on, looking more even and cared for, soft daylight, clinical but warm",
    "3d": "clean 3D explainer animation of how the product is used, soft pastel palette",
    "factory": "bright modern factory, workers in cleanroom suits packing {product} on a conveyor",
    "cert": "official certificate document laid on a dark blue grid background, slow push-in (use your real document photo if you have it)",
    "collage": "grid collage of diverse smiling customers holding {product}, social-media style",
    "doctor": "friendly specialist in a bright clinic holding {product} toward the camera",
    "koc": "young woman using {product} by a window, natural light, handheld selfie-style framing",
    "": "close-up lifestyle shot related to {product}, soft natural light",
}


def product_text(pid):
    """What the product is, from the product profile the owner filled in (never written into the code)."""
    label = studio_paths.PRODUCTS[pid]["label"]
    profile = muse_setup.read(muse_setup.PROFILES).get(pid) or {}
    parts = [label, str(profile.get("brief") or "").strip().rstrip("."), str(profile.get("package_lock") or "").strip().rstrip(".")]
    return ". ".join(p for p in parts if p)


def draft(type_, notes, dur, text, product=None):
    """Rule-based starting point (no AI): fill the same structure so the user can edit/copy it."""
    base = TYPE_DESC.get(type_, TYPE_DESC[""]).format(product=product_text(product or studio_paths.DEFAULT_PRODUCT))
    extra = f", {notes}" if notes else ""
    d = max(1, round(dur))
    img = f"{base}{extra}, vertical 9:16, photorealistic, natural skin texture, 85mm lens, soft key light, high detail"
    vid = f"{base}{extra}. Slow subtle camera move (gentle push-in), natural micro-movements, no cuts, {d} seconds, 9:16"
    return {
        "mode": "draft", "summary_vi": f"(mẫu theo loại cảnh '{type_ or 'chưa rõ'}', chưa phân tích hình thật). Chữ gốc: {text or '-'}",
        "shot": {}, "subject": "", "onscreen_text": text or "",
        "image_prompt": img, "video_prompt": vid,
        "negative_prompt": "text artifacts, watermark, logo of other brands, extra fingers, distorted faces, blurry, oversaturated",
        "duration_s": dur,
        "flow": [
            {"step": 1, "goal": "Tạo khung đầu", "tool_hint": "text-to-image", "prompt": img, "note": "9:16, tạo 3-4 biến thể, chọn cái đẹp nhất"},
            {"step": 2, "goal": f"Làm chuyển động {d}s", "tool_hint": "image-to-video", "prompt": vid, "note": f"dùng ảnh bước 1 làm khung đầu, thời lượng {d}s, 9:16"},
            {"step": 3, "goal": "Kiểm tra & ghép", "tool_hint": "edit", "prompt": "", "note": "kéo file vào mục 'Nhập kết quả AI' bên dưới để thay clip nền của cảnh"},
        ],
        "tips_vi": ["Giữ cùng tỉ lệ 9:16 và độ sáng với cảnh trước/sau để ghép mượt.", "Nếu AI vẽ sai chữ/logo trên tuýp, thêm chữ bằng khối chữ của studio thay vì để AI vẽ."],
    }


def create_job(body):
    product = product_id(body)
    context = muse_setup.require_context(product)
    jid = os.urandom(4).hex()
    a, b = float(body["a"]), float(body["b"])
    frames = scene_frames(body["comp"], a, b, 3) if body.get("comp") else []
    dur = max(0.5, b - a)

    # Scene Lock (setting_refs, max 2 room/setting images) + Chain Last Frame (start_frame)
    extra_frames = []
    setting_refs = []
    raw_srefs = body.get("setting_refs")
    if raw_srefs is None and body.get("project"):
        try:
            _, pdoc = _read_project_doc(body["project"])
            raw_srefs = pdoc.get("settingRefs") or []
        except ValueError:
            raw_srefs = []
    for sr in (raw_srefs or [])[:2]:
        try:
            rec = _resolve_image_ref(sr, product=product)
            setting_refs.append({"id": rec["id"], "name": rec["name"], "filename": rec["filename"], "url": rec["url"]})
            if rec["filename"] not in extra_frames:
                extra_frames.append(rec["filename"])
        except ValueError:
            continue

    start_frame = None
    if body.get("start_frame"):
        rec = _resolve_image_ref(body["start_frame"], product=product)
        fn, _ = _stage_sframe(rec["path"], prefix="chain")
        start_frame = {"filename": fn, "name": rec["name"], "url": "/sframe/" + fn}
        if fn not in extra_frames:
            extra_frames.append(fn)
    elif body.get("chain_from_slot") is not None and body.get("project"):
        ext = extract_last_frame(project=body["project"], slot=int(body["chain_from_slot"]), from_prev=False)
        start_frame = {"filename": ext["filename"], "name": ext["source_name"], "url": ext["url"], "source_time": ext["source_time"]}
        if ext["filename"] not in extra_frames:
            extra_frames.append(ext["filename"])

    job = {
        "id": jid, "product": product, "project": body.get("project"), "status": "pending",
        "created": __import__("time").strftime("%Y-%m-%d %H:%M:%S"), "comp": body.get("comp", ""), "a": a, "b": b, "dur": dur,
        "type": body.get("type", ""), "text": body.get("text", ""), "voice": body.get("voice", ""), "notes": body.get("notes", ""),
        "frames": frames, "extra_frames": extra_frames, "setting_refs": setting_refs, "start_frame": start_frame,
        "instruction": build_prompt(frames, dur, body.get("text", ""), body.get("voice", ""), body.get("notes", ""), product),
        "result": None,
    }
    job.update(contract_version=2, context_hash=context["context_hash"], product_context=context, review_required=True)
    if setting_refs:
        sr_names = ", ".join(r["filename"] for r in setting_refs)
        job["instruction"] += f"\nSCENE LOCK (SETTING REFERENCES): Keep the exact room architecture, walls, door style, floor texture, and lighting mood shown in setting_refs ({sr_names})."
    if start_frame:
        job["instruction"] += f"\nCHAIN START FRAME (SEAMLESS CONTINUITY): Use start_frame ({start_frame['filename']}) as the exact opening frame of this scene; continue subject pose, camera angle, lighting, and setting smoothly from that moment with zero jump cut."
    job["instruction"] += "\nAUTHORITATIVE PRODUCT SNAPSHOT: " + json.dumps(context, ensure_ascii=False) + "\nReturn product_id/context_hash in result JSON and X-Studio-Product/X-Studio-Context in uploads. Do not reuse another job's product or references."
    _save_job(job)
    return {"id": jid, "frames": frames, "setting_refs": setting_refs, "start_frame": start_frame}


LOCK = threading.RLock()  # studio UI thread and the muse agent thread both write jobs / library.json


def get_job(jid):
    p = os.path.join(JOBS_DIR, re.sub(r"\W", "", jid) + ".json")
    with LOCK:
        if not os.path.exists(p):return {}
        with open(p,encoding="utf-8") as stream:return json.load(stream)


def _save_job(j):
    from app_manager import atomic
    atomic(os.path.join(JOBS_DIR, j["id"] + ".json"),j)


def set_result(jid, result):
    with LOCK:
        j = get_job(jid)
        if not j:
            raise RuntimeError("job không tồn tại")
        muse_setup.validate_job_contract(j,result.get("product_id"),result.get("context_hash"))
        has_media = bool(j.get("outputs"))
        if j.get("job_kind") == "production_batch":
            has_media = bool(j.get("children")) and all(get_job(c["job"]).get("status") == "done" for c in j["children"])
        j["result"], j["status"] = result, ("done" if j.get("contract_version") != 2 or has_media else "awaiting_media")
        _save_job(j)
    return {"ok": True, "id": jid}


def add_output(jid, raw, filename, product=None, context_hash=None):
    """File generated by the agent: into library (category 'ai') and listed in job['outputs']."""
    with LOCK:
        job = get_job(jid)
        if not job:
            raise RuntimeError("job không tồn tại")
        muse_setup.validate_job_contract(job, product, context_hash)
        it = import_file(raw, filename, source="Muse", product=job.get("product"))
        j = get_job(jid)
        j.setdefault("outputs", []).append({"id": it["id"], "name": it["name"], "img": it["img"], "path": it["path"], "dur": it["dur"], "product": j.get("product"), "context_hash": j.get("context_hash"), "review_required": j.get("contract_version") == 2})
        _save_job(j)
    return {"ok": True, "item": it}


def import_file(raw, filename, source=None, product=None):
    import index_library as il  # reuse thumbnail + metadata logic
    name = re.sub(r"[^\w.\- ]", "_", os.path.basename(filename)) or "ai.bin"
    stem, ext = os.path.splitext(name)
    destination = os.fspath(studio_paths.product_folder(product, "ai")) if product else AI_DIR
    os.makedirs(destination, exist_ok=True)
    path = os.path.join(destination, name)
    k = 1
    while os.path.exists(path):
        path = os.path.join(destination, f"{stem}_{k}{ext}")
        k += 1
    open(path, "wb").write(raw)
    it = il.one(path)
    if not it:
        os.remove(path)
        raise RuntimeError("Không đọc được file (cần ảnh hoặc video)")
    if source:
        it["source"] = source
    lp = os.path.join(DATA, "library.json")
    with LOCK:
        items = json.load(open(lp, encoding="utf-8"))
        items.append(it)
        json.dump(items, open(lp, "w", encoding="utf-8"), ensure_ascii=False)
    return it


def handle_get(path, q):
    if path == "/api/ai/job":
        return get_job(q["id"][0])
    if path == "/api/ai/setting-refs":
        return get_setting_refs(q["project"][0])
    return {"error": "unknown"}


def handle_post(path, raw, headers):
    if path == "/api/ai/import":
        pid = headers.get("X-Product")
        if pid and pid not in studio_paths.PRODUCTS:
            raise ValueError("Unknown product")
        return import_file(raw, urllib_unquote(headers.get("X-Filename", "ai.bin")), product=pid)
    body = json.loads(raw or b"{}")
    if path == "/api/ai/frames":
        return {"frames": scene_frames(body["comp"], float(body["a"]), float(body["b"]), 3)}
    if path == "/api/ai/setting-refs":
        return set_setting_refs(body["project"], body.get("refs") or [])
    if path == "/api/ai/last-frame":
        return extract_last_frame(
            video_path=body.get("path"),
            project=body.get("project"),
            slot=body.get("slot"),
            from_prev=bool(body.get("from_prev")),
            clip_id=body.get("clip_id"),
            import_library=bool(body.get("import_library")),
            product=body.get("product"),
        )
    if path == "/api/ai/job":
        return create_job(body)
    if path == "/api/ai/draft":
        return draft(body.get("type", ""), body.get("notes", ""), float(body.get("dur", 3)), body.get("text", ""), product_id(body))
    return {"error": "unknown"}


def urllib_unquote(s):
    import urllib.parse
    return urllib.parse.unquote(s)
