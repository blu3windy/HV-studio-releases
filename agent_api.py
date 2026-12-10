"""Restricted API for ONE external agent ("muse") over Tailscale.
Listens ONLY on this PC's Tailscale IP (never 0.0.0.0), separate port from the studio UI (which stays on 127.0.0.1).
Every request needs the secret token (header X-Studio-Token) and, if configured, a source IP from the allow-list.
Exposed: list pending AI jobs, read a job, download its frames, post the result, upload generated files. Nothing else."""
import hmac
import ipaddress
import json
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ai_scene
import muse_setup

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
TOKEN_FILE = os.path.join(DATA, "agent_token.txt")
CFG_FILE = os.path.join(DATA, "agent_config.json")
PORT = int(os.environ.get("CLONE_STUDIO_AGENT_PORT", "8781"))   # only changes for a second (test) copy running next to the real Studio
MAX_UPLOAD = 300 * 1024 * 1024
OK_EXT = (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm")
STATUS = {"listening": False, "ip": None, "port": PORT, "error": "chưa khởi động", "last_request": None}


def token():
    if not os.path.exists(TOKEN_FILE):
        open(TOKEN_FILE, "w").write(secrets.token_urlsafe(32))
    return open(TOKEN_FILE).read().strip()


def rotate_token():
    open(TOKEN_FILE, "w").write(secrets.token_urlsafe(32))
    STATUS.pop("last_authenticated_request", None)
    STATUS.pop("last_authenticated_at", None)
    return token()


def cfg():
    if not os.path.exists(CFG_FILE):
        return {"allowed_ips": []}  # no file yet: token alone protects the port
    try:
        with open(CFG_FILE, encoding="utf-8-sig") as stream:
            return json.load(stream)
    except Exception:
        return {"allowed_ips": ["0.0.0.0"]}  # file exists but unreadable: fail closed (nobody matches)


def save_cfg(c):
    with open(CFG_FILE, "w", encoding="utf-8") as stream:
        json.dump(c, stream)


def update_config(body):
    c = cfg()
    if "allowed_ips" in body:
        ips = body["allowed_ips"]
        if not isinstance(ips, list) or not ips:
            raise ValueError("Nhập ít nhất một IP Tailscale của máy Muse.")
        network = ipaddress.ip_network("100.64.0.0/10")
        parsed = [ipaddress.ip_address(str(ip).strip()) for ip in ips]
        if any(ip not in network for ip in parsed):
            raise ValueError("IP Muse phải là địa chỉ Tailscale hợp lệ.")
        c["allowed_ips"] = list(dict.fromkeys(str(ip) for ip in parsed))
    if "device_name" in body:
        name = str(body["device_name"]).strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name):
            raise ValueError("Tên thiết bị chỉ gồm chữ, số và dấu gạch ngang.")
        c["device_name"] = name
    for key in ("account_label", "account_email"):
        if key in body:
            value = str(body[key]).strip()
            if len(value) > 160 or any(ord(ch) < 32 for ch in value):
                raise ValueError("Thông tin tài khoản không hợp lệ.")
            if key == "account_email" and value and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
                raise ValueError("Email Muse không hợp lệ.")
            c[key] = value
    save_cfg(c)
    return c


def _ts(*args):
    return subprocess.run(["tailscale", *args], capture_output=True, text=True, timeout=15)


def tailscale_ip():
    try:
        r = _ts("ip", "-4")
        ip = r.stdout.strip().splitlines()[0]
        return ip if re.fullmatch(r"100\.\d+\.\d+\.\d+", ip) else None
    except Exception:
        return None


def find_peer(name="muse"):
    """IP of the tailnet device whose host name is `name` (from `tailscale status --json`)."""
    try:
        st = json.loads(_ts("status", "--json").stdout)
        for p in (st.get("Peer") or {}).values():
            if (p.get("HostName") or "").lower() == name or (p.get("DNSName") or "").lower().startswith(name + "."):
                return {"ip": (p.get("TailscaleIPs") or [None])[0], "online": p.get("Online"), "host": p.get("HostName")}
    except Exception:
        pass
    return None


def status():
    c = cfg()
    return {**STATUS, "token": token(), "allowed_ips": c.get("allowed_ips", []), "muse": find_peer(c.get("device_name", "muse")),
            "profile": {key: c.get(key, "muse" if key == "device_name" else "") for key in ("account_label", "account_email", "device_name")},
            "url": f"http://{STATUS['ip']}:{PORT}" if STATUS["ip"] else None}


def connection_check():
    s = status()
    peer = s.get("muse") or {}
    allowed = not s["allowed_ips"] or peer.get("ip") in s["allowed_ips"]
    s["checks"] = [
        {"label": "Cổng nhận của Studio", "ok": bool(s["listening"]), "detail": s["url"] or s.get("error") or "Chưa mở cổng"},
        # informational only: Muse is a chat agent that calls INTO Studio, so Tailscale's "online" flag flaps and says nothing about the link
        {"label": "Máy Muse trên Tailscale (chỉ tham khảo)", "ok": bool(peer.get("online")), "optional": True, "detail": (peer.get("ip") or "Chưa tìm thấy thiết bị")},
        {"label": "IP Muse được phép kết nối", "ok": bool(peer.get("ip") and allowed), "detail": ", ".join(s["allowed_ips"]) or "Chưa giới hạn IP"},
        {"label": "Muse đã xác thực với Studio", "ok": bool(s.get("last_authenticated_request")), "detail": s.get("last_authenticated_request") or "Chưa nhận yêu cầu đúng mã từ Muse trong lần chạy này"},
    ]
    s["ready"] = all(check["ok"] for check in s["checks"] if not check.get("optional"))
    return s


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None, raw=None, ctype="application/json; charset=utf-8"):
        data = raw if raw is not None else json.dumps(obj if obj is not None else {}, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _auth(self):
        ip = self.client_address[0]
        STATUS["last_request"] = f"{time.strftime('%H:%M:%S')} {ip} {self.command} {self.path[:60]}"
        allow = cfg().get("allowed_ips") or []
        if allow and ip not in allow:
            self._send(403, {"error": "ip not allowed"})
            return False
        # same secret, three common header spellings (a generic "API key" connector may send any of them)
        got = self.headers.get("X-Studio-Token") or self.headers.get("X-API-Key") or re.sub(r"^Bearer\s+", "", self.headers.get("Authorization", ""), flags=re.I)
        if not hmac.compare_digest(got.encode(), token().encode()):
            time.sleep(0.5)  # slow down guessing
            self._send(401, {"error": "bad token"})
            return False
        STATUS["last_authenticated_request"] = STATUS["last_request"]
        STATUS["last_authenticated_at"] = time.time()
        return True

    def do_GET(self):
        if not self._auth():
            return
        p = self.path.split("?")[0]
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        try:
            if p == "/agent/ping":
                return self._send(200, {"ok": True, "name": "clone-studio"})
            if p == "/agent/jobs":
                product = q.get("product", [self.headers.get("X-Studio-Product")])[0]
                out = []
                for f in sorted(os.listdir(ai_scene.JOBS_DIR)):
                    j = ai_scene.get_job(f[:-5])
                    if j.get("status") == "pending" and ((j.get("product") == product) if product else j.get("contract_version") != 2):
                        out.append({k: j.get(k) for k in ("id", "created", "product", "project", "contract_version", "context_hash", "dur", "type", "text", "voice", "notes", "frames", "setting_refs", "start_frame")})
                return self._send(200, {"jobs": out})
            m = re.fullmatch(r"/agent/product/([\w-]+)(?:/asset/([\w-]+))?", p)
            if m:
                c = muse_setup.require_context(m.group(1))
                if self.headers.get("X-Studio-Product") != c["product_id"] or self.headers.get("X-Studio-Context") != c["context_hash"]:
                    return self._send(409, {"error": "Product/context headers do not match this profile"})
                if m.group(2):
                    data, ctype = muse_setup.serve_asset(c["product_id"], m.group(2))
                    return self._send(200, raw=data, ctype=ctype)
                return self._send(200, c)
            m = re.fullmatch(r"/agent/job/([0-9a-f]{8})/flow", p)
            if m:
                j = ai_scene.get_job(m.group(1))
                muse_setup.validate_job_contract(j,self.headers.get("X-Studio-Product"),self.headers.get("X-Studio-Context"))
                if j.get("flow"):return self._send(200,j["flow"])
                return self._send(404,{"error":"This job has no bound flow"})
            m = re.fullmatch(r"/agent/job/([0-9a-f]{8})", p)
            if m:
                j = ai_scene.get_job(m.group(1))
                muse_setup.validate_job_contract(j,self.headers.get("X-Studio-Product"),self.headers.get("X-Studio-Context"))
                return self._send(200 if j else 404, j or {"error": "no such job"})
            m = re.fullmatch(r"/agent/job/([0-9a-f]{8})/frame/([\w.\-]+\.jpg)", p)
            if m:
                j = ai_scene.get_job(m.group(1))
                if not j:return self._send(404,{"error":"no such job"})
                muse_setup.validate_job_contract(j,self.headers.get("X-Studio-Product"),self.headers.get("X-Studio-Context"))
                allowed_frames = set(j.get("frames") or []) | set(j.get("extra_frames") or [])
                if m.group(2) not in allowed_frames:return self._send(404,{"error":"Frame not in this job"})
                fp = os.path.join(ai_scene.SFRAMES, m.group(2))
                if os.path.isfile(fp):
                    with open(fp,"rb") as source:return self._send(200,raw=source.read(),ctype="image/jpeg")
                return self._send(404,{"error":"Frame missing"})
            m = re.fullmatch(r"/agent/frame/([\w.\-]+\.jpg)", p)
            if m:
                fp = os.path.join(ai_scene.SFRAMES, os.path.basename(m.group(1)))
                if os.path.isfile(fp):
                    return self._send(200, raw=open(fp, "rb").read(), ctype="image/jpeg")
            return self._send(404, {"error": "not found"})
        except ValueError as e:
            return self._send(409, {"error": str(e)})
        except Exception as e:  # noqa
            return self._send(500, {"error": str(e)})

    def do_POST(self):
        if not self._auth():
            return
        p = self.path.split("?")[0]
        n = int(self.headers.get("Content-Length", "0"))
        if p == "/agent/setup/confirm":
            if not 0 < n < 20000:return self._send(400,{"error":"Invalid confirmation size"})
            try:return self._send(200,muse_setup.confirm_setup(json.loads(self.rfile.read(n)),self.client_address[0]))
            except ValueError as error:return self._send(409,{"error":str(error)})
        m = re.fullmatch(r"/agent/job/([0-9a-f]{8})/(result|upload)", p)
        if not m:
            return self._send(404, {"error": "not found"})
        if n > (MAX_UPLOAD if m.group(2) == "upload" else 2_000_000):
            return self._send(413, {"error": "too large"})
        raw = self.rfile.read(n)
        try:
            if m.group(2) == "result":
                res = json.loads(raw)
                if not isinstance(res, dict) or not (res.get("image_prompt") or res.get("flow") or res.get("video_prompt")):
                    return self._send(400, {"error": "result needs image_prompt / video_prompt / flow"})
                res.setdefault("mode", "muse")
                return self._send(200, ai_scene.set_result(m.group(1), res))
            name = ai_scene.urllib_unquote(self.headers.get("X-Filename", "muse.bin"))
            if not name.lower().endswith(OK_EXT):
                return self._send(400, {"error": "only " + ", ".join(OK_EXT)})
            return self._send(200, ai_scene.add_output(m.group(1), raw, name, self.headers.get("X-Studio-Product"), self.headers.get("X-Studio-Context")))
        except ValueError as e:
            return self._send(409, {"error": str(e)})
        except Exception as e:  # noqa
            return self._send(500, {"error": str(e)})


def start():
    ip = tailscale_ip()
    if not ip:
        STATUS.update(listening=False, ip=None, error="Tailscale chưa chạy / không có IP – cổng cho muse chưa mở")
        return
    try:
        srv = ThreadingHTTPServer((ip, PORT), H)
    except OSError as e:
        STATUS.update(listening=False, ip=ip, error=f"không mở được {ip}:{PORT}: {e}")
        return
    STATUS.update(listening=True, ip=ip, error=None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
