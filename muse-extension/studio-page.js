/* Chạy trong trang Clone Studio (127.0.0.1 / localhost): chuyển yêu cầu của canvas 26Flow sang service worker và trả kết quả về. */
(() => {
  if (window.__studioMuseBridge) return;
  window.__studioMuseBridge = true;
  const origin = location.origin;
  document.documentElement.dataset.studioMuse = chrome.runtime.getManifest().version;   // trang Studio nhìn thấy để biết đã cài tiện ích
  let pending = 0, timer = null;
  const keepAlive = () => {   // service worker MV3 tự tắt sau ~30 giây rảnh; 1 lượt tạo video có thể 3-5 phút
    if (pending > 0 && !timer) timer = setInterval(() => { try { chrome.runtime.sendMessage({ op: "keepalive" }) } catch (e) { } }, 20000);
    if (pending <= 0 && timer) { clearInterval(timer); timer = null }
  };
  const reply = (id, ok, res, error) => window.postMessage({ studioMuse: "res", id, ok, res, error }, origin);

  window.addEventListener("message", event => {
    const m = event.data;
    if (event.source !== window || !m || m.studioMuse !== "req") return;
    pending++; keepAlive();
    chrome.runtime.sendMessage({ op: m.op, args: m.args, id: m.id }).then(r => {
      if (r && r.async) return;               // kết quả sẽ tới sau qua onMessage bên dưới
      pending--; keepAlive();
      r && r.ok ? reply(m.id, true, r.r) : reply(m.id, false, null, (r && r.error) || "Tiện ích không trả lời.");
    }, e => { pending--; keepAlive(); reply(m.id, false, null, String(e && e.message || e)) });
  });

  chrome.runtime.onMessage.addListener(msg => {
    if (!msg || msg.studioMuse !== "res") return;
    pending--; keepAlive();
    reply(msg.id, msg.ok, msg.res, msg.error);
  });
})();
