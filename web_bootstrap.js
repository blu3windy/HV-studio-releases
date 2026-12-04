/* Clone Studio - hosted-UI bootstrap (injected at the very top of web/index.html by build_web.py).
   The page is served from the company domain; everything heavy lives in the agent on this PC (default http://127.0.0.1:8780).
   - <base> points every relative URL ("/api/...", "/thumb/...", "/media/...") at the agent.
   - fetch/XHR to the agent carry the pairing token (X-Studio-Token).
   - Pair once by opening  <this page>#pair=<token>  (setup\Studio.ps1 -Action Start does that); the token is kept in localStorage.
   - If the agent is missing / not paired / too old, a full-screen notice explains what to do. */
(function () {
  var CFG = window.STUDIO_BUILD || {};
  window.STUDIO_HOSTED = true;
  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  var h = new URLSearchParams(location.hash.slice(1));
  if (h.get("pair")) {
    set("cs_agent_token", h.get("pair"));
    if (h.get("agent")) set("cs_agent_url", h.get("agent"));
    history.replaceState(null, "", location.pathname + location.search);   // keep the token out of history / bookmarks
  }
  var AGENT = (get("cs_agent_url") || CFG.agent || "http://127.0.0.1:8780").replace(/\/$/, "") + "/";
  var TOKEN = get("cs_agent_token") || "";
  window.STUDIO_AGENT = AGENT;
  var base = document.createElement("base");
  base.href = AGENT;
  document.head.prepend(base);
  var ORIGIN = new URL(AGENT).origin;
  function toAgent(u) { try { return new URL(u, document.baseURI).origin === ORIGIN; } catch (e) { return false; } }

  var nativeFetch = window.fetch;
  window.fetch = function (u, o) {
    o = o || {};
    if (toAgent(typeof u === "string" ? u : u.url)) {
      var hd = new Headers(o.headers || (typeof u !== "string" ? u.headers : undefined) || {});
      hd.set("X-Studio-Token", TOKEN);
      o = Object.assign({}, o, { headers: hd });
    }
    return nativeFetch.call(this, u, o);
  };
  var xo = XMLHttpRequest.prototype.open, xs = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this._csu = u; return xo.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () {
    if (toAgent(this._csu)) this.setRequestHeader("X-Studio-Token", TOKEN);
    return xs.apply(this, arguments);
  };

  // ---- agent status notice
  var box, timer;
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function show(kind, extra) {
    if (!box) {
      box = document.createElement("div");
      box.style.cssText = "position:fixed;inset:0;z-index:99999;background:#0b0d12f2;color:#e8ebf4;display:flex;align-items:center;justify-content:center;font:14px/1.5 system-ui,Segoe UI,sans-serif;padding:20px";
      document.body.appendChild(box);
    }
    var t = {
      missing: ["Chưa thấy Clone Studio Agent trên máy này",
        "<ol><li>Cài agent (làm một lần)" + (CFG.setupUrl ? ': <a style="color:#8ab4ff" href="' + esc(CFG.setupUrl) + '" target="_blank">tải bộ cài</a>' : " - xem hướng dẫn của công ty") + ".</li><li>Chạy <b>Start-CloneStudio</b> trên Desktop. Nó mở lại trang này đã ghép cặp sẵn.</li><li>Quay lại đây, trang tự nhận khi agent chạy.</li></ol><p style='color:#9aa3c7'>Hoặc mở bản chạy hẳn trên máy: <a style='color:#8ab4ff' href='" + esc(AGENT) + "'>" + esc(AGENT) + "</a></p>"],
      pair: ["Agent đang chạy nhưng trình duyệt này chưa ghép cặp",
        "<p>Dùng <b>Start-CloneStudio</b> trên Desktop để mở Studio: nó mở trang web kèm mã ghép cặp của máy này.</p><p style='color:#9aa3c7'>" + esc(extra || "") + "</p>"],
      old: ["Agent trên máy cần cập nhật",
        "<p>Phiên bản agent (" + esc(extra) + ") cũ hơn giao diện yêu cầu (" + esc(CFG.minAgent) + "). Chạy lại bộ cài hoặc <b>Studio.ps1 -Action Update</b> rồi tải lại trang.</p>"]
    }[kind];
    box.innerHTML = "<div style='max-width:560px;background:#141824;border:1px solid #323b54;border-radius:16px;padding:24px 28px;box-shadow:0 20px 60px #000a'><h2 style='margin:0 0 10px;font-size:18px'>" + t[0] + "</h2>" + t[1] + "<button id='csRetry' style='margin-top:6px;padding:8px 16px;border-radius:8px;border:0;background:#7480ff;color:#fff;cursor:pointer'>Thử lại</button></div>";
    box.querySelector("#csRetry").onclick = check;
    box.style.display = "flex";
    clearTimeout(timer);
    timer = setTimeout(check, 4000);
  }
  function hide() { if (box) box.style.display = "none"; clearTimeout(timer); timer = setTimeout(check, 30000); }
  function check() {
    nativeFetch(AGENT + "api/agent", { headers: { "X-Studio-Token": TOKEN } }).then(function (r) {
      if (r.status === 401 || r.status === 403) return r.json().catch(function () { return {}; }).then(function (j) { show("pair", j.error); });
      return r.json().then(function (j) {
        if (!j.paired) return show("pair");
        if ((CFG.minAgent || 1) > j.version) return show("old", j.version);
        hide();
      });
    }).catch(function () { show("missing"); });
  }
  document.addEventListener("DOMContentLoaded", check);
})();
