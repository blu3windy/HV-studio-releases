"""Browser access guard for the local agent.

The Studio UI can be served from the company domain (https://studio.example.com/...) while this agent keeps running on
each user's PC at http://127.0.0.1:<port>.  A browser page from another origin may then call the agent, so every request is
checked here:

  * Host header must be this PC's loopback address (stops DNS-rebinding tricks).
  * A request that carries an Origin header must come from this agent itself or from an origin listed in
    data/web_config.json ("origins").  Any other website gets 403 - it can neither read nor trigger anything.
  * Calls to /api/* from a listed (hosted) origin must also carry the pairing token (header X-Studio-Token), created on
    first run in data/web_token.txt.  The launcher opens the hosted UI as <ui_url>#pair=<token> (a URL fragment is never
    sent to the web server).
  * Plain browser loads without Origin (<img>, <video>, links) are accepted when Sec-Fetch-Site says same-origin/none, or
    when the Referer's origin is a listed one.  Non-browser clients (curl, scripts) send neither header and are accepted:
    anything that can run code on this PC can already read the files anyway.
"""
import hmac
import json
import os
import secrets
import threading
from urllib.parse import urlparse

AGENT_VERSION = 1          # bump when the API changes in a way the hosted UI must know about
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
CFG_FILE = os.path.join(DATA, "web_config.json")
TOKEN_FILE = os.path.join(DATA, "web_token.txt")
_lock = threading.Lock()


def _norm(o):
    return (o or "").strip().rstrip("/").lower()


def cfg():
    try:
        c = json.load(open(CFG_FILE, encoding="utf-8"))
    except Exception:
        c = {}
    c.setdefault("origins", [])
    c.setdefault("ui_url", "")
    c.setdefault("setup_url", "")
    c["origins"] = [_norm(o) for o in c["origins"] if _norm(o)]
    return c


def token():
    with _lock:
        try:
            t = open(TOKEN_FILE, encoding="utf-8").read().strip()
            if len(t) >= 24:
                return t
        except Exception:
            pass
        os.makedirs(DATA, exist_ok=True)
        t = secrets.token_urlsafe(24)
        open(TOKEN_FILE, "w", encoding="utf-8").write(t)
        return t


def own_origins(port):
    return {f"http://127.0.0.1:{port}", f"http://localhost:{port}", f"http://[::1]:{port}"}


def _origin_of(url):
    try:
        u = urlparse(url)
        return _norm(f"{u.scheme}://{u.netloc}") if u.scheme and u.netloc else ""
    except Exception:
        return ""


def check(headers, method, path, port):
    """-> (ok, http_status, message, cors_origin_or_None)"""
    host = (headers.get("Host") or "").lower()
    own = {o.split("://", 1)[1] for o in own_origins(port)}
    if host not in own:
        return False, 403, "Host không hợp lệ", None
    allowed = set(cfg()["origins"])
    origin = _norm(headers.get("Origin"))
    api = path.startswith("/api/") and path.split("?")[0] != "/api/agent"
    if origin:
        if origin in {_norm(o) for o in own_origins(port)}:
            return True, 200, "", None
        if origin not in allowed:
            return False, 403, "Nguồn gọi không được phép: " + origin, None
        if method != "OPTIONS" and api:
            got = headers.get("X-Studio-Token") or ""
            if not hmac.compare_digest(got.encode(), token().encode()):
                return False, 401, "Chưa ghép cặp: mở Studio bằng liên kết có mã từ Start-CloneStudio", origin
        return True, 200, "", origin
    site = (headers.get("Sec-Fetch-Site") or "").lower()
    if site == "cross-site":
        ref = _origin_of(headers.get("Referer") or "")
        if ref not in allowed:
            return False, 403, "Trang gọi không được phép", None
    return True, 200, "", None


def cors_headers(origin):
    if not origin:
        return {}
    return {"Access-Control-Allow-Origin": origin, "Vary": "Origin",
            "Access-Control-Allow-Private-Network": "true",
            "Access-Control-Expose-Headers": "Content-Length, Content-Range, Accept-Ranges"}


def preflight_headers(origin, req_headers):
    h = cors_headers(origin)
    h.update({"Access-Control-Allow-Methods": "GET, POST, OPTIONS",
              "Access-Control-Allow-Headers": req_headers or "Content-Type, X-Studio-Token, X-Filename, Range",
              "Access-Control-Max-Age": "600"})
    return h


def info(headers, port):
    """Body for GET /api/agent (readable by any allowed origin without the token)."""
    got = headers.get("X-Studio-Token") or ""
    own = _norm(headers.get("Origin")) in {_norm(o) for o in own_origins(port)} or not headers.get("Origin")
    c = cfg()
    out = {"agent": "clone-studio", "version": AGENT_VERSION,
           "paired": own or hmac.compare_digest(got.encode(), token().encode()),
           "ui_url": c["ui_url"], "setup_url": c["setup_url"]}
    if own and c["ui_url"]:   # only the local page itself may learn the pairing link
        out["pair_url"] = c["ui_url"].rstrip("/") + "/#pair=" + token() + "&agent=" + f"http://127.0.0.1:{port}"
    return out
