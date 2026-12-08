"""Direct Muse.ai Chrome controller via CDP + mandatory authenticating Proxy + IP Guard.

Eliminates the need for the Chrome extension and Tailscale:
- Launches an isolated Chrome profile (`app/data/muse_browser`) completely separate from
  other Chrome profiles (e.g., VN IP profiles), so it can never mix profiles.
- Runs a local fail-closed authenticating HTTP CONNECT forwarder (`127.0.0.1:<port>`) so
  `host:port:user:pass` proxies work in Chrome with zero auth popups and zero IP leaks.
- Verifies outbound proxy IP & country (IP Guard) before opening Muse or sending any job.
- Implements the exact same bridge ops (`ping`, `openMuse`, `showMuse`, `museWindow`,
  `tabs.query`, `scripting.inject`, `tabs.send`, `upload`) used by 26Flow Canvas & StudioAI.
"""
import asyncio
import base64
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from app_manager import atomic, read

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
CONFIG_FILE = DATA_DIR / "muse_browser_config.json"
PROFILE_DIR = DATA_DIR / "muse_browser"
MUSE_BRIDGE_JS = HERE / "muse-extension" / "muse-bridge.js"

DEFAULT_CDP_PORT = 9233
DEFAULT_PROXY_PORT = 19233
DEFAULT_MUSE_URL = "https://muse.ai/"

_LOCK = threading.RLock()
_PROXY_SERVER = None
_CHROME_PROC = None
_LAST_IP_CHECK = {"ts": 0.0, "ok": False, "ip": "", "country": "", "host_ip": "", "error": ""}


def parse_proxy(raw: str) -> dict:
    """Parse proxy string in formats:
    - host:port:user:pass
    - host:port
    - http://user:pass@host:port
    - https://user:pass@host:port
    - socks5://user:pass@host:port
    """
    s = (raw or "").strip()
    if not s:
        return {"raw": "", "scheme": "http", "host": "", "port": 0, "user": "", "password": ""}
    # Handle accidental markdown/url paste like [1.2.3.4:80](http://1.2.3.4:80/):user:pass
    m_md = re.match(r"^\[([^\]]+)\]\([^)]*\):(.*)$", s)
    if m_md:
        s = m_md.group(1).strip() + ":" + m_md.group(2).strip()
    if "://" in s:
        u = urllib.parse.urlparse(s)
        scheme = (u.scheme or "http").lower()
        if scheme not in ("http", "https"):
            raise ValueError("Hiện chỉ hỗ trợ Proxy HTTP/HTTPS (dạng host:port:user:pass hoặc http://user:pass@host:port). Không dùng proxy SOCKS5.")
        return {
            "raw": s,
            "scheme": scheme,
            "host": u.hostname or "",
            "port": int(u.port or 0),
            "user": urllib.parse.unquote(u.username or ""),
            "password": urllib.parse.unquote(u.password or ""),
        }
    parts = s.split(":")
    if len(parts) == 2:
        try:
            port = int(parts[1].strip())
        except ValueError:
            raise ValueError("Cổng (port) của proxy phải là số. Ví dụ: 12.34.56.78:8080:user:pass")
        return {"raw": s, "scheme": "http", "host": parts[0].strip(), "port": port, "user": "", "password": ""}
    if len(parts) >= 4:
        host = parts[0].strip()
        try:
            port = int(parts[1].strip())
        except ValueError:
            raise ValueError("Cổng (port) của proxy phải là số. Ví dụ: 12.34.56.78:8080:user:pass")
        user = parts[2].strip()
        password = ":".join(parts[3:]).strip()
        return {"raw": s, "scheme": "http", "host": host, "port": port, "user": user, "password": password}
    raise ValueError("Định dạng proxy không hợp lệ. Dùng host:port:user:pass hoặc http://user:pass@host:port")


def mask_proxy(raw: str) -> str:
    try:
        p = parse_proxy(raw)
        if not p["host"]:
            return ""
        auth = f"{p['user']}:****@" if p["user"] else ""
        return f"{p['scheme']}://{auth}{p['host']}:{p['port']}"
    except Exception:
        return "***"


def load_config() -> dict:
    cfg = read(CONFIG_FILE, {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "proxy": str(cfg.get("proxy", "") or ""),
        "allowed_countries": [str(x).upper().strip() for x in (cfg.get("allowed_countries") or ["US"]) if str(x).strip()],
        "require_proxy": bool(cfg.get("require_proxy", True)),
        "block_host_ip": bool(cfg.get("block_host_ip", True)),
        "chrome_path": str(cfg.get("chrome_path", "") or ""),
        "cdp_port": int(cfg.get("cdp_port") or DEFAULT_CDP_PORT),
        "local_proxy_port": int(cfg.get("local_proxy_port") or DEFAULT_PROXY_PORT),
        "muse_url": str(cfg.get("muse_url") or DEFAULT_MUSE_URL),
    }


def save_config(patch: dict) -> dict:
    with _LOCK:
        cur = load_config()
        if "proxy" in patch:
            raw = str(patch["proxy"] or "").strip()
            if raw:
                p = parse_proxy(raw)
                if not p["host"] or not p["port"]:
                    raise ValueError("Thiếu host hoặc port của proxy.")
            cur["proxy"] = raw
        if "enabled" in patch:
            cur["enabled"] = bool(patch["enabled"])
        if "require_proxy" in patch:
            cur["require_proxy"] = bool(patch["require_proxy"])
        if "block_host_ip" in patch:
            cur["block_host_ip"] = bool(patch["block_host_ip"])
        if "allowed_countries" in patch:
            vals = patch["allowed_countries"]
            if isinstance(vals, str):
                vals = [x.strip().upper() for x in re.split(r"[,;\s]+", vals) if x.strip()]
            cur["allowed_countries"] = [str(x).upper().strip() for x in (vals or []) if str(x).strip()]
        if "chrome_path" in patch:
            cur["chrome_path"] = str(patch["chrome_path"] or "").strip()
        if "muse_url" in patch and str(patch["muse_url"]).strip():
            cur["muse_url"] = str(patch["muse_url"]).strip()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        atomic(CONFIG_FILE, cur)
        _LAST_IP_CHECK["ts"] = 0.0
        if _PROXY_SERVER is not None:
            _PROXY_SERVER.update_upstream(cur["proxy"])
        return public_config(cur)


def public_config(cfg: dict = None) -> dict:
    c = cfg or load_config()
    p = parse_proxy(c["proxy"]) if c["proxy"] else {"host": "", "port": 0, "user": ""}
    return {
        "enabled": c["enabled"],
        "has_proxy": bool(p.get("host") and p.get("port")),
        "proxy_masked": mask_proxy(c["proxy"]),
        "proxy_host": p.get("host", ""),
        "proxy_port": p.get("port", 0),
        "allowed_countries": c["allowed_countries"],
        "require_proxy": c["require_proxy"],
        "block_host_ip": c["block_host_ip"],
        "chrome_path": c["chrome_path"] or find_chrome() or "",
        "cdp_port": c["cdp_port"],
        "profile_dir": str(PROFILE_DIR),
        "muse_url": c["muse_url"],
    }


def find_chrome(override: str = "") -> str:
    if override and Path(override).is_file():
        return override
    pf = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    pf86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
    lad = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates = [
        pf / "Google/Chrome/Application/chrome.exe",
        pf86 / "Google/Chrome/Application/chrome.exe",
        lad / "Google/Chrome/Application/chrome.exe",
        # Fallback Edge / Brave (Edge có sẵn trên 100% máy Windows, dùng chung nhân Chromium + CDP)
        pf86 / "Microsoft/Edge/Application/msedge.exe",
        pf / "Microsoft/Edge/Application/msedge.exe",
        pf / "BraveSoftware/Brave-Browser/Application/brave.exe",
        lad / "BraveSoftware/Brave-Browser/Application/brave.exe",
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        Path("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
        Path("/usr/bin/google-chrome"),
        Path("/usr/bin/chromium"),
    ]
    for c in candidates:
        if c and c.is_file():
            return str(c)
    return ""


# ---------- Local Fail-Closed Authenticating HTTP Proxy Forwarder ----------
class _LocalProxyForwarder:
    """Listens on 127.0.0.1:<port>, injects Proxy-Authorization, and forwards to upstream proxy.
    Strictly fail-closed: NEVER falls back to direct internet connection.
    """

    def __init__(self, port: int, upstream_raw: str):
        self.port = port
        self.upstream = parse_proxy(upstream_raw)
        self._loop = None
        self._thread = None
        self._ready = threading.Event()
        self._error = None

    def update_upstream(self, upstream_raw: str):
        self.upstream = parse_proxy(upstream_raw)

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="muse-proxy-forwarder")
        self._thread.start()
        self._ready.wait(timeout=5)
        if self._error:
            raise RuntimeError(f"Không mở được proxy cục bộ cổng {self.port}: {self._error}")

    def _run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            srv = self._loop.run_until_complete(asyncio.start_server(self._handle, "127.0.0.1", self.port))
            self._ready.set()
            self._loop.run_forever()
            srv.close()
        except Exception as e:
            self._error = e
            self._ready.set()

    def _auth_header(self, up: dict) -> bytes:
        if not up.get("user"):
            return b""
        tok = base64.b64encode(f"{up['user']}:{up['password']}".encode("utf-8")).decode("ascii")
        return f"Proxy-Authorization: Basic {tok}\r\n".encode("ascii")

    async def _pipe(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            while True:
                chunk = await reader.read(65536)
                if not chunk:
                    break
                writer.write(chunk)
                await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    async def _handle(self, c_reader: asyncio.StreamReader, c_writer: asyncio.StreamWriter):
        up = self.upstream
        if not up.get("host") or not up.get("port"):
            try:
                c_writer.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\nProxy not configured")
                await c_writer.drain()
            finally:
                c_writer.close()
            return
        u_writer = None
        try:
            head = await asyncio.wait_for(c_reader.readuntil(b"\r\n\r\n"), timeout=15)
            lines = head.split(b"\r\n")
            req_line = lines[0]
            auth_hdr = self._auth_header(up)
            # Strip any existing Proxy-Authorization from client and inject our own
            filtered = [l for l in lines[1:-2] if not l.lower().startswith(b"proxy-authorization:")]
            out_head = req_line + b"\r\n" + auth_hdr + b"\r\n".join(filtered) + b"\r\n\r\n"

            u_reader, u_writer = await asyncio.wait_for(asyncio.open_connection(up["host"], up["port"]), timeout=15)
            u_writer.write(out_head)
            await u_writer.drain()

            t1 = asyncio.create_task(self._pipe(c_reader, u_writer))
            t2 = asyncio.create_task(self._pipe(u_reader, c_writer))
            await asyncio.wait({t1, t2}, return_when=asyncio.FIRST_COMPLETED)
            t1.cancel()
            t2.cancel()
        except Exception:
            try:
                c_writer.write(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\n\r\nUpstream proxy error")
                await c_writer.drain()
            except Exception:
                pass
        finally:
            for w in (c_writer, u_writer):
                if w:
                    try:
                        w.close()
                    except Exception:
                        pass


def ensure_proxy_forwarder(cfg: dict = None) -> int:
    global _PROXY_SERVER
    c = cfg or load_config()
    if not c["proxy"]:
        raise ValueError("Chưa cấu hình Proxy trong Cài đặt → Muse. Bắt buộc có Proxy mới được mở trình duyệt Muse.")
    with _LOCK:
        if _PROXY_SERVER is None:
            _PROXY_SERVER = _LocalProxyForwarder(c["local_proxy_port"], c["proxy"])
            _PROXY_SERVER.start()
        else:
            _PROXY_SERVER.update_upstream(c["proxy"])
        return _PROXY_SERVER.port


# ---------- IP Guard (Kill-Switch against real/VN IP leak) ----------
def _fetch_ip_info(proxy_url: str = None, timeout: int = 10) -> dict:
    handlers = []
    if proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    urls = [
        ("https://ipwho.is/", lambda d: (d.get("ip", ""), d.get("country_code", ""), d.get("country", ""))),
        ("http://ip-api.com/json/?fields=status,countryCode,country,query", lambda d: (d.get("query", ""), d.get("countryCode", ""), d.get("country", ""))),
    ]
    last_err = ""
    for url, extract in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with opener.open(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
                ip, cc, cname = extract(data)
                if ip:
                    return {"ok": True, "ip": str(ip), "country": str(cc).upper(), "country_name": str(cname)}
        except Exception as e:
            last_err = str(e)
    return {"ok": False, "ip": "", "country": "", "country_name": "", "error": last_err or "Không kiểm tra được IP."}


def verify_ip_guard(force: bool = False) -> dict:
    """Verify proxy is alive, returns an allowed country (e.g. US), and differs from host IP."""
    c = load_config()
    now = time.time()
    if not force and _LAST_IP_CHECK["ok"] and (now - _LAST_IP_CHECK["ts"] < 90):
        return dict(_LAST_IP_CHECK)

    if c["require_proxy"] and not c["proxy"]:
        res = {"ts": now, "ok": False, "ip": "", "country": "", "host_ip": "", "error": "Chưa nhập Proxy US. Bị chặn để bảo vệ tài khoản Muse."}
        _LAST_IP_CHECK.update(res)
        return res

    proxy_url = None
    if c["proxy"]:
        p = parse_proxy(c["proxy"])
        auth = f"{urllib.parse.quote(p['user'], safe='')}:{urllib.parse.quote(p['password'], safe='')}@" if p["user"] else ""
        proxy_url = f"{p['scheme']}://{auth}{p['host']}:{p['port']}"

    p_info = _fetch_ip_info(proxy_url, timeout=12)
    if not p_info["ok"]:
        res = {"ts": now, "ok": False, "ip": "", "country": "", "host_ip": "", "error": f"Proxy không phản hồi ({p_info.get('error', '')}). Đã chặn để không lộ IP thật."}
        _LAST_IP_CHECK.update(res)
        return res

    host_ip = ""
    if c["block_host_ip"]:
        h_info = _fetch_ip_info(None, timeout=6)
        host_ip = h_info.get("ip", "")
        if host_ip and host_ip == p_info["ip"]:
            res = {"ts": now, "ok": False, "ip": p_info["ip"], "country": p_info["country"], "host_ip": host_ip,
                   "error": f"CẢNH BÁO: IP proxy ({p_info['ip']}) trùng IP thật của máy! Đã chặn để bảo vệ tài khoản."}
            _LAST_IP_CHECK.update(res)
            return res

    allowed = c["allowed_countries"]
    if allowed and p_info["country"] and p_info["country"] not in allowed:
        res = {"ts": now, "ok": False, "ip": p_info["ip"], "country": p_info["country"], "host_ip": host_ip,
               "error": f"CẢNH BÁO: IP đang là {p_info['ip']} ({p_info['country']}), không nằm trong danh sách cho phép ({', '.join(allowed)}). Đã chặn!"}
        _LAST_IP_CHECK.update(res)
        return res

    res = {
        "ts": now,
        "ok": True,
        "ip": p_info["ip"],
        "country": p_info["country"],
        "country_name": p_info.get("country_name", ""),
        "host_ip": host_ip,
        "error": "",
    }
    _LAST_IP_CHECK.update(res)
    return res


# ---------- Dedicated Isolated Chrome Launcher & CDP Helpers ----------
def _cdp_http(port: int, path: str, timeout: float = 3.0):
    url = f"http://127.0.0.1:{port}{path}"
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def cdp_targets(port: int = None) -> list:
    p = port or load_config()["cdp_port"]
    try:
        data = _cdp_http(p, "/json/list", timeout=2.0)
        return [t for t in data if t.get("type") == "page"]
    except Exception:
        return []


def is_chrome_running(port: int = None) -> bool:
    p = port or load_config()["cdp_port"]
    try:
        _cdp_http(p, "/json/version", timeout=1.5)
        return True
    except Exception:
        return False


def launch_muse_chrome(open_url: str = None) -> dict:
    """Launch isolated Muse Chrome with mandatory proxy & IP Guard check."""
    global _CHROME_PROC
    c = load_config()
    guard = verify_ip_guard(force=True)
    if not guard["ok"]:
        raise RuntimeError(guard["error"])

    local_port = ensure_proxy_forwarder(c)
    if is_chrome_running(c["cdp_port"]):
        tabs = muse_tabs(c["cdp_port"])
        if not tabs and (open_url or c["muse_url"]):
            open_tab(open_url or c["muse_url"], c["cdp_port"])
        elif tabs:
            activate_tab(tabs[0]["id"], c["cdp_port"])
        return {"ok": True, "already_running": True, "ip": guard, "cdp_port": c["cdp_port"]}

    chrome = find_chrome(c["chrome_path"])
    if not chrome:
        raise RuntimeError("Không tìm thấy Google Chrome hoặc Microsoft Edge trên máy. Cài Google Chrome hoặc chỉ định đường dẫn trong Cài đặt → Muse.")

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    target_url = open_url or c["muse_url"] or DEFAULT_MUSE_URL
    cmd = [
        chrome,
        f"--user-data-dir={PROFILE_DIR}",
        f"--remote-debugging-port={c['cdp_port']}",
        "--remote-allow-origins=*",
        f"--proxy-server=http://127.0.0.1:{local_port}",
        "--proxy-bypass-list=127.0.0.1;localhost",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        target_url,
    ]
    si = None
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 1  # SW_SHOWNORMAL — luôn hiện cửa sổ Chrome lên màn hình
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    _CHROME_PROC = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, startupinfo=si)

    deadline = time.time() + 15
    while time.time() < deadline:
        if is_chrome_running(c["cdp_port"]):
            return {"ok": True, "already_running": False, "ip": guard, "cdp_port": c["cdp_port"], "profile_dir": str(PROFILE_DIR)}
        time.sleep(0.35)
    raise RuntimeError("Chrome Muse khởi động quá lâu và chưa mở cổng điều khiển CDP.")


def muse_tabs(port: int = None) -> list:
    p = port or load_config()["cdp_port"]
    out = []
    for t in cdp_targets(p):
        u = t.get("url") or ""
        if re.match(r"^https://([\w-]+\.)?muse\.ai/", u, re.I):
            out.append(t)
    return out


def open_tab(url: str, port: int = None) -> dict:
    p = port or load_config()["cdp_port"]
    q = urllib.parse.quote(url, safe=":/?&=%#")
    req = urllib.request.Request(f"http://127.0.0.1:{p}/json/new?{q}", method="PUT")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError:
        with urllib.request.urlopen(f"http://127.0.0.1:{p}/json/new?{q}", timeout=5) as r:
            return json.loads(r.read().decode("utf-8", "replace"))


def activate_tab(target_id: str, port: int = None):
    p = port or load_config()["cdp_port"]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{p}/json/activate/{target_id}", timeout=3):
            pass
    except Exception:
        pass


async def _cdp_call_async(ws_url: str, commands: list, timeout: float = 30.0):
    import aiohttp
    results = []
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(ws_url, max_msg_size=64 * 1024 * 1024, timeout=timeout) as ws:
            seq = 0
            for method, params in commands:
                seq += 1
                await ws.send_json({"id": seq, "method": method, "params": params or {}})
                deadline = time.time() + timeout
                while True:
                    rem = max(0.5, deadline - time.time())
                    msg = await ws.receive(timeout=rem)
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        data = json.loads(msg.data)
                        if data.get("id") == seq:
                            if "error" in data:
                                raise RuntimeError(data["error"].get("message") or str(data["error"]))
                            results.append(data.get("result", {}))
                            break
                    elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                        raise RuntimeError("Kết nối CDP tới Chrome Muse bị ngắt.")
    return results


def _cdp_call(ws_url: str, commands: list, timeout: float = 30.0):
    return asyncio.run(_cdp_call_async(ws_url, commands, timeout=timeout))


def _find_target(tab_id: str, port: int = None) -> dict:
    p = port or load_config()["cdp_port"]
    tabs = muse_tabs(p)
    if tab_id:
        for t in tabs:
            if t.get("id") == tab_id:
                return t
    if tabs:
        return tabs[0]
    raise RuntimeError("Chưa có tab muse.ai nào đang mở trong Chrome Muse. Bấm 'Mở Chrome Muse' trong Cài đặt → Muse.")


_CDP_SHIM = r"""
(() => {
  if (window.__studioCdpShimReady) return true;
  window.__studioCdpShimReady = true;
  window.__studioCdpHandlers = window.__studioCdpHandlers || [];
  if (!window.chrome || !window.chrome.runtime || !window.chrome.runtime.onMessage) {
    window.chrome = window.chrome || {};
    window.chrome.runtime = window.chrome.runtime || {};
    window.chrome.runtime.onMessage = {
      addListener(fn) { window.__studioCdpHandlers.push(fn); }
    };
  }
  window.__studioCdpDispatch = (msg) => new Promise((resolve) => {
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(v); } };
    for (const fn of window.__studioCdpHandlers) {
      try { fn(msg, {}, finish); } catch (e) { finish({ ok: false, error: String(e && e.message || e) }); }
    }
    setTimeout(() => finish({ ok: false, error: "Tab Muse không phản hồi." }), 28000);
  });
  return true;
})();
"""


def inject_bridge(tab_id: str = None, port: int = None) -> dict:
    target = _find_target(tab_id, port)
    ws_url = target["webSocketDebuggerUrl"]
    bridge_code = MUSE_BRIDGE_JS.read_text(encoding="utf-8")
    _cdp_call(ws_url, [
        ("Emulation.setFocusEmulationEnabled", {"enabled": True}),
        ("Runtime.evaluate", {"expression": _CDP_SHIM, "returnByValue": True}),
        ("Runtime.evaluate", {"expression": bridge_code, "returnByValue": True}),
    ], timeout=15.0)
    return {"ok": True}


def send_to_muse(tab_id: str, message: dict, port: int = None) -> dict:
    target = _find_target(tab_id, port)
    ws_url = target["webSocketDebuggerUrl"]
    # Auto-inject if the tab was reloaded
    check_res = _cdp_call(ws_url, [
        ("Runtime.evaluate", {"expression": "Boolean(window.__museFlowBridgeInstalled && window.__studioCdpDispatch)", "returnByValue": True}),
    ], timeout=10.0)
    if not (check_res and check_res[0].get("result", {}).get("value")):
        inject_bridge(target["id"], port)

    expr = f"window.__studioCdpDispatch({json.dumps(message, ensure_ascii=False)})"
    res = _cdp_call(ws_url, [
        ("Emulation.setFocusEmulationEnabled", {"enabled": True}),
        ("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True}),
    ], timeout=32.0)
    ev = res[-1]
    if "exceptionDetails" in ev:
        exc = ev["exceptionDetails"].get("text") or str(ev["exceptionDetails"])
        raise RuntimeError(f"Lỗi trong tab Muse: {exc}")
    val = ev.get("result", {}).get("value")
    if isinstance(val, dict) and message.get("type") == "STUDIO_POLL":
        val["forced"] = True
        val["visible"] = True
    return val if val is not None else {"ok": False, "error": "Tab Muse trả rỗng."}


def download_muse_media(url: str, tab_id: str = None) -> bytes:
    """Download a generated image/video from Muse using the Muse tab's cookies via our configured proxy."""
    if url.startswith("data:"):
        _, b64 = url.split(",", 1)
        return base64.b64decode(b64)
    c = load_config()
    guard = verify_ip_guard(force=False)
    if not guard["ok"]:
        raise RuntimeError(guard["error"])
    target = _find_target(tab_id, c["cdp_port"])
    ws_url = target["webSocketDebuggerUrl"]
    # Fetch cookies from the Muse tab via CDP
    res = _cdp_call(ws_url, [("Network.getCookies", {"urls": [url, "https://muse.ai/"]})], timeout=10.0)
    cookies = res[0].get("cookies", []) if res else []
    cookie_header = "; ".join(f"{ck['name']}={ck['value']}" for ck in cookies if ck.get("name"))

    proxy_url = None
    if c["proxy"]:
        p = parse_proxy(c["proxy"])
        auth = f"{urllib.parse.quote(p['user'], safe='')}:{urllib.parse.quote(p['password'], safe='')}@" if p["user"] else ""
        proxy_url = f"{p['scheme']}://{auth}{p['host']}:{p['port']}"

    handlers = [urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url} if proxy_url else {})]
    opener = urllib.request.build_opener(*handlers)
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://muse.ai/"}
    if cookie_header:
        headers["Cookie"] = cookie_header
    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=180) as r:
        return r.read()


# ---------- Unified Bridge Dispatcher (drop-in replacement for Chrome Extension) ----------
def bridge_op(op: str, args: dict = None) -> dict:
    a = args or {}
    c = load_config()
    if not c["enabled"]:
        raise RuntimeError("Chế độ trình duyệt Muse trực tiếp đang tắt trong Cài đặt → Muse.")

    if op == "ping":
        running = is_chrome_running(c["cdp_port"])
        tabs = muse_tabs(c["cdp_port"]) if running else []
        return {
            "version": "direct-cdp-1.0",
            "mode": "direct",
            "chromeRunning": running,
            "museTabs": len(tabs),
            "museVisible": len(tabs) > 0,
            "hasProxy": bool(c["proxy"]),
        }

    if op == "openMuse":
        launch_muse_chrome(c["muse_url"])
        deadline = time.time() + 25
        while time.time() < deadline:
            tabs = muse_tabs(c["cdp_port"])
            if tabs:
                time.sleep(2.0)
                return {"museTabs": len(tabs)}
            time.sleep(0.6)
        return {"museTabs": len(muse_tabs(c["cdp_port"]))}

    if op == "showMuse":
        target = _find_target(a.get("tabId"), c["cdp_port"])
        activate_tab(target["id"], c["cdp_port"])
        return {"ok": True}

    if op == "museWindow":
        return {"windows": 1 if is_chrome_running(c["cdp_port"]) else 0, "states": ["normal"]}

    if op == "tabs.query":
        if not is_chrome_running(c["cdp_port"]):
            return []
        tabs = muse_tabs(c["cdp_port"])
        return [{"id": t["id"], "active": True, "url": t.get("url", "")} for t in tabs]

    if op == "scripting.inject":
        guard = verify_ip_guard(force=False)
        if not guard["ok"]:
            raise RuntimeError(guard["error"])
        return inject_bridge(a.get("tabId"), c["cdp_port"])

    if op == "tabs.send":
        guard = verify_ip_guard(force=False)
        if not guard["ok"]:
            raise RuntimeError(guard["error"])
        return send_to_muse(a.get("tabId"), a.get("message") or {}, c["cdp_port"])

    if op == "upload":
        url = a.get("url") or ""
        endpoint = a.get("endpoint") or ""
        filename = a.get("filename") or "muse.bin"
        if not url or not endpoint:
            raise ValueError("Thiếu url hoặc endpoint để tải file từ Muse.")
        data = download_muse_media(url, a.get("tabId"))
        # Route directly to ext_link.upload (same process, zero HTTP loop!)
        import ext_link
        parsed = urllib.parse.urlparse(endpoint)
        qs = urllib.parse.parse_qs(parsed.query)
        job_id = (qs.get("job") or [""])[0]
        if not job_id:
            raise ValueError("Thiếu mã job trong endpoint upload.")
        return ext_link.output(job_id, data, filename)

    raise ValueError(f"Lệnh Muse không hỗ trợ: {op}")


def status_summary(check_ip: bool = False) -> dict:
    c = load_config()
    if c["enabled"] and c["proxy"] and _PROXY_SERVER is None:
        try:
            ensure_proxy_forwarder(c)
        except Exception:
            pass
    running = is_chrome_running(c["cdp_port"])
    tabs = muse_tabs(c["cdp_port"]) if running else []
    ip_info = verify_ip_guard(force=True) if check_ip else dict(_LAST_IP_CHECK)
    session = None
    # Luôn kiểm tra phiên đăng nhập nếu Chrome Muse đang mở tab muse.ai (kể cả sau khi restart server chưa check IP lại)
    if running and tabs:
        try:
            session = send_to_muse(tabs[0]["id"], {"type": "MUSEFLOW_CHECK_SESSION"}, c["cdp_port"])
        except Exception as e:
            session = {"ok": False, "signedIn": False, "error": str(e)}
    pub = public_config(c)
    return {
        "ok": True,
        "config": pub,
        "browser_found": bool(pub.get("chrome_path")),
        "chrome_running": running,
        "muse_tabs": len(tabs),
        "ip": ip_info,
        "session": session,
        "ready": bool(c["enabled"] and (not c["require_proxy"] or c["proxy"]) and ip_info.get("ok") and running and tabs and (session or {}).get("signedIn")),
    }
