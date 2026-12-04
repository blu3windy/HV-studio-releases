"""Cầu nối tiện ích Chrome "Clone Studio · Muse" → Studio (chỉ từ máy này, 127.0.0.1).

Khi bấm Chạy trong canvas 26Flow, canvas tạo job con cho từng node ảnh/video (flow_workspace.publish) rồi tiện ích
đẩy node sang tab Muse đã đăng nhập. Mỗi file Muse tạo xong được gửi vào đúng job con ở đây; lỗi từng node cũng vậy.
Không dùng khóa/Tailscale: chỉ nhận kết nối loopback.
"""
import base64
import os
import subprocess
import tempfile
import urllib.parse

import ai_scene


def _job(jid):
    job = ai_scene.get_job(jid or "")
    if not job or not job.get("master_job"):
        raise ValueError("Việc không tồn tại hoặc không thuộc flow nào.")
    return job


def _ctx(job):
    return {"product_id": job.get("product"), "context_hash": job.get("context_hash")}


def _finish_master(master_id):
    master = ai_scene.get_job(master_id)
    if master and master.get("children") and all(ai_scene.get_job(c["job"]).get("status") == "done" for c in master["children"]):
        ai_scene.set_result(master_id, {**_ctx(master), "summary_vi": "Muse đã tạo xong mọi node của flow.", "source": "extension"})


def _join_segments(master_id, scene_index):
    """Cảnh dài hơn 10 s được Muse làm thành nhiều clip nối nhau: khi đủ các đoạn thì ghép thành 1 file gắn vào việc của cảnh (đoạn cuối)."""
    master = ai_scene.get_job(master_id)
    kids = [ai_scene.get_job(c["job"]) for c in master.get("children", []) if c.get("scene_index") == scene_index and c.get("kind") == "video"]
    kids.sort(key=lambda k: k.get("segment", 1))
    if len(kids) < 2 or any(not k.get("outputs") for k in kids):
        return None
    last = kids[-1]
    if any("_ghep" in o.get("name", "") for o in last["outputs"]):
        return None
    parts = [k["outputs"][-1]["path"] for k in kids]
    with tempfile.TemporaryDirectory() as tmp:
        listing = os.path.join(tmp, "list.txt")
        with open(listing, "w", encoding="utf-8") as f:
            f.write("".join("file '" + p.replace("\\", "/").replace("'", "'\\''") + "'\n" for p in parts))
        out = os.path.join(tmp, "joined.mp4")
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", out],
                           capture_output=True, timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0 or not os.path.isfile(out):
            raise RuntimeError("Không ghép được các đoạn video của cảnh: " + r.stderr.decode("utf-8", "replace")[-200:])
        c = _ctx(last)
        with open(out, "rb") as f:
            ai_scene.add_output(last["id"], f.read(), f"muse_video_scene_{scene_index + 1}_ghep_{len(kids)}doan.mp4", c["product_id"], c["context_hash"])
    j = ai_scene.get_job(last["id"])   # file ghép lên đầu danh sách: đó là clip dùng cho cảnh, các đoạn lẻ chỉ để tham khảo
    j["outputs"].insert(0, j["outputs"].pop())
    ai_scene._save_job(j)
    return last["id"]


def _video_info(path):
    """Kích thước + khung hình cuối của video, đọc bằng ffmpeg để canvas không phải tự nạp video (tab nền của Chrome không nạp)."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    info = {}
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
                           capture_output=True, timeout=60, creationflags=flags)
        width, height = (int(x) for x in r.stdout.decode().strip().split(",")[:2])
        info = {"width": width, "height": height}
        with tempfile.TemporaryDirectory() as tmp:
            frame = os.path.join(tmp, "end.jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.5", "-i", path, "-update", "1", "-q:v", "2", frame],
                           capture_output=True, timeout=60, creationflags=flags)
            with open(frame, "rb") as f:
                info["end_frame"] = {"url": "data:image/jpeg;base64," + base64.b64encode(f.read()).decode(), "width": width, "height": height}
    except (OSError, ValueError, subprocess.SubprocessError):
        pass   # thiếu thông tin thì canvas tự đọc như cũ
    return info


def output(jid, raw, filename):
    job = _job(jid)
    if not raw:
        raise ValueError("File rỗng.")
    c = _ctx(job)
    ai_scene.add_output(jid, raw, filename, c["product_id"], c["context_hash"])
    info = _video_info(ai_scene.get_job(jid)["outputs"][-1]["path"]) if job.get("output_kind") == "video" else {}
    joined, note = None, "Muse đã tạo xong node này (qua tiện ích Chrome)."
    if job.get("segments", 1) > 1 and job.get("output_kind") == "video":
        try:
            joined = _join_segments(job["master_job"], job.get("scene_index"))
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            note = str(e)[:400]
    # báo xong SAU khi ghép: báo trước thì trang có thể đọc trúng lúc cảnh mới có 1 đoạn và giữ luôn đoạn lẻ đó
    ai_scene.set_result(jid, {**c, "summary_vi": note, "source": "extension"})
    _finish_master(job["master_job"])
    return {"ok": True, "job": jid, "joined": joined, **info}


def fail(jid, message):
    job = _job(jid)
    ai_scene.set_result(jid, {**_ctx(job), "summary_vi": str(message or "Muse chưa tạo được node này.")[:400], "source": "extension"})
    return {"ok": True, "job": jid}


def handle(path, raw, headers, client_ip):
    """Trả (đối tượng JSON, mã HTTP)."""
    if client_ip not in ("127.0.0.1", "::1"):
        return {"error": "Chỉ nhận từ chính máy chạy Studio."}, 403
    url = urllib.parse.urlparse(path)
    q = urllib.parse.parse_qs(url.query)
    try:
        if url.path == "/api/ext/output":
            return output((q.get("job") or [""])[0], raw, urllib.parse.unquote(headers.get("X-Filename", "muse.bin"))), 200
        if url.path == "/api/ext/fail":
            import json
            body = json.loads(raw or b"{}")
            return fail(body.get("job"), body.get("message")), 200
    except (ValueError, RuntimeError) as e:
        return {"error": str(e)}, 409
    return {"error": "unknown"}, 404
