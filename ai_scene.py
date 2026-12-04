"""AI helpers for Clone Studio: scene frames of the competitor video -> structured generation prompt / flow (via the local
Claude Code CLI, i.e. the user's own login), and import of AI-generated media back into the library (category 'ai')."""
import json
import os
import re
import threading

import cv2

from studio_paths import AI_MEDIA, REFERENCE
import studio_paths
import muse_setup

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SFRAMES = os.path.join(DATA, "sframes")
SPY = os.fspath(REFERENCE)
AI_DIR = os.fspath(AI_MEDIA)
os.makedirs(SFRAMES, exist_ok=True)
os.makedirs(AI_DIR, exist_ok=True)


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
    frames = scene_frames(body["comp"], a, b, 3)
    dur = max(0.5, b - a)
    job = {"id": jid, "product": product, "project": body.get("project"), "status": "pending", "created": __import__("time").strftime("%Y-%m-%d %H:%M:%S"), "comp": body["comp"], "a": a, "b": b, "dur": dur,
           "type": body.get("type", ""), "text": body.get("text", ""), "voice": body.get("voice", ""), "notes": body.get("notes", ""), "frames": frames,
           "instruction": build_prompt(frames, dur, body.get("text", ""), body.get("voice", ""), body.get("notes", ""), product), "result": None}
    job.update(contract_version=2, context_hash=context["context_hash"], product_context=context, review_required=True)
    job["instruction"] += "\nAUTHORITATIVE PRODUCT SNAPSHOT: " + json.dumps(context, ensure_ascii=False) + "\nReturn product_id/context_hash in result JSON and X-Studio-Product/X-Studio-Context in uploads. Do not reuse another job's product or references."
    _save_job(job)
    return {"id": jid, "frames": frames}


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
    if path == "/api/ai/job":
        return create_job(body)
    if path == "/api/ai/draft":
        return draft(body.get("type", ""), body.get("notes", ""), float(body.get("dur", 3)), body.get("text", ""), product_id(body))
    return {"error": "unknown"}


def urllib_unquote(s):
    import urllib.parse
    return urllib.parse.unquote(s)
