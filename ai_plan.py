"""AI "prompt → flow": một AI lập trình (Claude / Codex / Antigravity, chạy ngầm bằng CLI đã cài + đăng nhập trên máy)
xem khung hình cảnh gốc rồi viết prompt ảnh/video; Studio ghi vào các node của flow 26Flow.
Vai trò: AI chỉ VIẾT PROMPT cho flow. Muse mới tạo ảnh/video, khi người dùng bấm Chạy trong flow (xem ext_link.py)."""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import uuid

import ai_scene
import clip_marks
import flow_workspace
import muse_setup

HERE = os.path.dirname(os.path.abspath(__file__))
PLANS_DIR = os.path.join(HERE, "data", "ai_plans")
AGENTS = [("claude", "Claude", "claude"), ("codex", "Codex", "codex"), ("antigravity", "Antigravity", "agy")]
TIMEOUT = 420
PLANS = {}
LOCK = threading.Lock()
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _exe(cmd):
    found = shutil.which(cmd)
    if found:
        return found
    extra = [os.path.expanduser("~/.local/bin"), "/usr/local/bin", "/opt/homebrew/bin", os.path.expandvars(r"%LOCALAPPDATA%\agy\bin"), os.path.expanduser("~/.agy/bin"),
             os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"), os.path.expandvars(r"%APPDATA%\npm")]   # cài xong khi Studio đang mở vẫn tìm thấy
    for d in extra:
        for name in (cmd, cmd + ".exe", cmd + ".cmd"):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return None


def _quick(cmd, timeout=12):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    except Exception as e:
        return -1, str(e)


def _logged_in(agent, exe):
    if agent == "claude":
        code, out = _quick([exe, "auth", "status"])
        try:
            return bool(json.loads(out[out.index("{"):out.rindex("}") + 1]).get("loggedIn"))
        except Exception:
            return code == 0 and "not logged" not in out.lower()
    if agent == "codex":
        code, out = _quick([exe, "login", "status"])
        return code == 0 and "not logged" not in out.lower()
    return True   # Antigravity: không có lệnh kiểm tra rõ ràng; lỗi (nếu có) hiện khi chạy


_AG_CACHE = {"at": 0, "val": None}


def agents(force=False):
    if not force and _AG_CACHE["val"] and time.time() - _AG_CACHE["at"] < 30:
        return _AG_CACHE["val"]
    _AG_CACHE.update(val=_agents_now(), at=time.time())
    return _AG_CACHE["val"]


def _agents_now():
    out = []
    for aid, label, cmd in AGENTS:
        exe = _exe(cmd)
        if not exe:
            state, hint = "missing", "Chưa cài trên máy này."
        elif not _logged_in(aid, exe):
            state, hint = "login", "Chưa đăng nhập."
        else:
            state, hint = "ready", ""
        out.append({"id": aid, "label": label, "state": state, "hint": hint, "get": DOWNLOAD[aid]})
    return out


DOWNLOAD = {"claude": "https://code.claude.com/docs/en/setup", "codex": "https://developers.openai.com/codex/cli",
            "antigravity": "https://antigravity.google/download"}
LOGIN = {"claude": ["auth", "login"], "codex": ["login"], "antigravity": []}   # agy mở lên là tự hỏi đăng nhập


def open_terminal(command):
    """Cửa sổ dòng lệnh người dùng nhìn thấy: đăng nhập diễn ra ở đó và trong trình duyệt, Studio không đụng mật khẩu."""
    if os.name == "nt":
        subprocess.Popen(["cmd", "/k", "call", *command], creationflags=subprocess.CREATE_NEW_CONSOLE, cwd=os.path.expanduser("~"))
    elif sys.platform == "darwin":
        line = " ".join(shlex.quote(c) for c in command).replace("\\", "\\\\").replace('"', '\\"')
        subprocess.Popen(["osascript", "-e", f'tell application "Terminal" to do script "{line}"', "-e", 'tell application "Terminal" to activate'])
    else:
        raise ValueError("Mở Terminal rồi chạy: " + " ".join(shlex.quote(c) for c in command))


def connect(agent):
    row = next((a for a in AGENTS if a[0] == agent), None)
    if not row:
        raise ValueError("Chọn Claude, Codex hoặc Antigravity.")
    exe = _exe(row[2])
    if not exe:
        raise ValueError(f"{row[1]} chưa được cài trên máy này.")
    open_terminal([exe, *LOGIN[agent]])
    _AG_CACHE["at"] = 0
    return {"ok": True}


def _task_prompt(context, scenes, notes):
    blocks = []
    for s in scenes:
        files = ", ".join(s["files"]) or "(no frames could be extracted)"
        segs = clip_marks.segments(s["dur"])
        if len(segs) == 1:
            clip = f"Muse will generate ONE {segs[0]}-second video for it" + (f"; only the first {s['dur']:.1f}s is used, the remaining {segs[0] - s['dur']:.1f}s are cropped away" if segs[0] - s["dur"] > 0.05 else "")
        else:
            clip = f"Muse will generate {len(segs)} consecutive clips ({' + '.join(str(x) for x in segs)} seconds) joined into one take; only the first {s['dur']:.1f}s of the joined result is used"
        blocks.append(f"SCENE index={s['index']} (scene {s['index'] + 1}), duration {s['dur']:.1f}s, type '{s['type'] or 'unknown'}'. {clip}.\n  Reference frames (open and LOOK at each file): {files}\n  Source on-screen/voice copy (reference only, never copy claims): {s['copy'] or '(none)'}\n  Visual plan hint: {s['visual'] or '(none)'}")
    ctx = {k: context.get(k) for k in ("name", "brief", "package_lock", "language")}
    return f"""ROLE: you are the PROMPT WRITER in a video pipeline ("prompt → flow"). You do not generate media. A different tool (Muse) will later generate the first-frame IMAGE and then animate it into a VIDEO from the prompts you write, node by node in a 26Flow canvas.

PRODUCT (authoritative; overrides anything seen in the reference video):
{json.dumps(ctx, ensure_ascii=False)}

TASK: for each scene below, look at its reference frames, then write NEW original prompts for THIS product that keep the reference shot's framing, camera movement, pacing and mood. Never reproduce a competitor's brand, product, people, logos, shade names or claims. No medical claims (cure/treat/remove/guaranteed results). Vertical 9:16.

{chr(10).join(blocks)}

USER NOTES (may be empty): {notes or '(none)'}

DURATION RULES (critical, the video fails if ignored): Muse can only produce clips of exactly 5 or 10 seconds, so every scene's clip is usually LONGER than the scene and the extra seconds at the end are cropped in editing. Therefore: (1) plan the action so the whole beat (subject action, product reveal, camera move) completes inside the scene duration given above; (2) for the extra seconds after the scene ends, describe only a calm, stable hold of the same shot (no new action, no cut, no text, no new objects) so the crop loses nothing; (3) never write in the prompt a different number of seconds than the scene duration; (4) when a scene uses several consecutive clips, the action continues seamlessly across them as ONE take.

OUTPUT: reply with ONE JSON object only, no markdown fences, no commentary:
{{"summary_vi": "1-2 câu tiếng Việt: bạn định làm gì",
  "scenes": [{{"index": <scene index>, "product_visible": <true if the product/package must appear in this scene, false if the shot has NO product at all>, "image_prompt":"English. FIRST FRAME still: subject, framing, lens, light, textures, exact product placement per the package lock", "video_prompt": "English. Motion over the scene duration: camera + subject movement, one continuous take, no cuts, match the reference pacing, then a calm hold for any extra seconds", "video_prompts": ["OPTIONAL, only for scenes that use several clips: one English prompt per clip in order"], "negative_prompt": "things to avoid"}}]}}
Include exactly one entry per scene index listed above. Each prompt max ~120 words."""


def _run(agent, exe, workdir, prompt, images):
    if agent == "claude":
        cmd = [exe, "-p", "--output-format", "text", "--allowedTools", "Read", "--no-session-persistence"]
        stdin, out_file = prompt.encode("utf-8"), None
    elif agent == "codex":
        out_file = os.path.join(workdir, "answer.txt")
        cmd = [exe, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-C", workdir, "-o", out_file]
        for f in images:
            cmd += ["-i", f]
        cmd.append("-")
        stdin = prompt.encode("utf-8")
    else:
        cmd = [exe, "-p", prompt, "--output-format", "text"]
        stdin, out_file = None, None
    r = subprocess.run(cmd, input=stdin, capture_output=True, cwd=workdir, timeout=TIMEOUT, creationflags=NO_WINDOW,
                       env={**os.environ, "NO_COLOR": "1"})
    text = ""
    if out_file and os.path.isfile(out_file):
        text = open(out_file, encoding="utf-8", errors="replace").read()
    if not text.strip():
        text = r.stdout.decode("utf-8", "replace")
    if r.returncode != 0 and not text.strip():
        raise RuntimeError((r.stderr.decode("utf-8", "replace") or "AI thoát với mã lỗi %s" % r.returncode).strip()[-400:])
    return text


def _parse(text):
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("AI không trả JSON. Thử lại hoặc chọn AI khác.")
    data = json.loads(text[a:b + 1])
    if not isinstance(data.get("scenes"), list) or not data["scenes"]:
        raise ValueError("AI trả về thiếu danh sách cảnh.")
    return data


NO_PRODUCT = ("SHOT WITHOUT PRODUCT: absolutely no product, tube, jar, bottle, box, packaging, label or hand holding any item "
              "anywhere in the frame. No text or captions. Vertical 9:16. Generate silent picture unless an approved voice script explicitly requires audio.")


def _apply(name, scope, data, agent_label):
    flow = flow_workspace.get_flow(name, scope)
    graph = flow.get("workflow", flow)
    by_id = {n["id"]: n for n in graph["nodes"]}
    c = muse_setup.require_context(flow_workspace.project(name).get("product"))
    p = flow_workspace.project(name)
    changed = 0
    for s in data["scenes"]:
        try:
            i = int(s["index"])
        except (KeyError, ValueError, TypeError):
            continue
        base = f"scene_{i + 1}_"
        image, video, neg = (str(s.get(k) or "").strip() for k in ("image_prompt", "video_prompt", "negative_prompt"))
        # cảnh không có sản phẩm thì KHÔNG nhét khóa sản phẩm vào prompt: Muse đọc mô tả bao bì là tự chèn tuýp (sai chữ) vào video
        shown = s.get("product_visible") is not False
        head = flow_workspace.lock_text(c) if shown else NO_PRODUCT
        if not shown:
            neg = (neg + " any product, cosmetic tube, jar, packaging, box, label, text.").strip()
        elif base + "image" in by_id and not any(e["source"] == "product_references" and e["target"] == base + "image" for e in graph["edges"]):
            graph["edges"].append({"id": f"product_references_image_{base}image_reference", "source": "product_references", "sourcePort": "image", "target": base + "image", "targetPort": "reference"})
        if base + "prompt" in by_id and image:
            slot = p["slots"][i]
            by_id[base + "prompt"]["data"]["text"] = head +f"\nSCENE {i + 1}; edit range {slot['a']}–{slot['b']} seconds.\n" + image
            by_id[base + "prompt"]["data"]["aiAgent"] = agent_label
            changed += 1
        if base + "motion" in by_id and video:
            slot = p["slots"][i]
            length = slot["b"] - slot["a"]
            # Muse makes 5 s or 10 s clips only: one motion node per clip; the extra seconds at the end are cropped when editing
            names = [("motion", "video")] + [(f"motion_{k}", f"video_{k}") for k in range(2, 12) if base + f"motion_{k}" in by_id]
            segs = [int((by_id.get(base + v) or {}).get("data", {}).get("duration") or 0) or clip_marks.mark_for(length) for _, v in names]
            per_clip = s.get("video_prompts") if isinstance(s.get("video_prompts"), list) else []
            for k, (m, _v) in enumerate(names):
                body = str(per_clip[k]).strip() if k < len(per_clip) and str(per_clip[k]).strip() else video
                by_id[base + m]["data"]["text"] = head + "\n" + body + "\nANIMATION: One continuous take. No cuts.\n" + clip_marks.timing_note(length, segs, k)
                by_id[base + m]["data"]["aiAgent"] = agent_label
        if base + "negative" in by_id and neg:
            by_id[base + "negative"]["data"]["text"] += " " + neg
    if not changed:
        raise ValueError("AI không viết được prompt cho cảnh nào trong flow.")
    graph.setdefault("settings", {})["studioRev"] = uuid.uuid4().hex[:8]   # canvas bỏ bản cũ trong trình duyệt, nạp flow AI vừa viết
    flow_workspace.save_flow({"project": name, "scope": scope, "flow": flow})
    return changed


def _worker(task, name, scope, idxs, agent, notes):
    t = PLANS[task]
    try:
        p = flow_workspace.project(name)
        c = muse_setup.require_context(p.get("product"))
        workdir = os.path.join(PLANS_DIR, task)
        os.makedirs(workdir, exist_ok=True)
        scenes, images = [], []
        for i in idxs:
            s = p["slots"][i]
            files = []
            try:
                for k, fn in enumerate(ai_scene.scene_frames(p["comp"], s["a"], s["b"], 3)):
                    dst = os.path.join(workdir, f"scene_{i + 1}_frame_{k + 1}.jpg")
                    shutil.copyfile(os.path.join(ai_scene.SFRAMES, fn), dst)
                    files.append(os.path.basename(dst))
                    images.append(dst)
            except Exception:
                pass
            scenes.append({"index": i, "dur": s["b"] - s["a"], "type": s.get("type", ""), "files": files, "copy": s.get("text_comp", ""),
                           "visual": (s.get("analysis") or {}).get("visual", "")})
        label = next(l for a, l, _ in AGENTS if a == agent)
        exe = _exe(dict((a, cmd) for a, _, cmd in AGENTS)[agent])
        if not exe:
            raise RuntimeError(f"{label} chưa được cài trên máy này.")
        t["message"] = f"{label} đang xem cảnh và viết prompt…"
        text = _run(agent, exe, workdir, _task_prompt(c, scenes, notes), images)
        data = _parse(text)
        n = _apply(name, scope, data, label)
        t.update(state="done", message=f"{label} đã viết prompt cho {n} cảnh vào flow.", summary=str(data.get("summary_vi") or "")[:400], scope=scope)
    except subprocess.TimeoutExpired:
        t.update(state="error", message="AI chạy quá lâu (hơn 7 phút). Thử lại hoặc chọn AI khác.")
    except Exception as e:
        t.update(state="error", message=str(e)[:400])
    finally:
        shutil.rmtree(os.path.join(PLANS_DIR, task), ignore_errors=True)


def start(name, idxs, agent, notes):
    if agent not in {a for a, _, _ in AGENTS}:
        raise ValueError("Chọn Claude, Codex hoặc Antigravity.")
    info = next(a for a in agents(force=True) if a["id"] == agent)
    if info["state"] != "ready":
        raise ValueError(f"{info['label']}: {info['hint']}")
    scope = str(idxs[0]) if len(idxs) == 1 else "all"
    task = uuid.uuid4().hex[:10]
    with LOCK:
        for k in [k for k, v in PLANS.items() if time.time() - v["at"] > 3600]:
            PLANS.pop(k, None)
        PLANS[task] = {"state": "running", "message": "Đang khởi động AI…", "agent": agent, "at": time.time(), "scope": scope}
    threading.Thread(target=_worker, args=(task, name, scope, idxs, agent, notes), daemon=True).start()
    return {"task": task, "scope": scope}


def status(task):
    t = PLANS.get(task)
    if not t:
        raise ValueError("Không thấy tác vụ AI này (Studio đã khởi động lại?).")
    return {k: t.get(k) for k in ("state", "message", "agent", "summary", "scope")} | {"seconds": int(time.time() - t["at"])}
