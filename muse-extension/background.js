chrome.action.onClicked.addListener(async () => {
  const url = chrome.runtime.getURL('app.html');
  const tabs = await chrome.tabs.query({ url });
  if (tabs.length && tabs[0].id) {
    await chrome.tabs.update(tabs[0].id, { active: true });
    if (tabs[0].windowId) await chrome.windows.update(tabs[0].windowId, { focused: true });
    return;
  }
  await chrome.tabs.create({ url });
});

/* ---- Clone Studio bridge (thêm vào 26Flow 0.5.2) ----
   Trang Clone Studio (127.0.0.1 / localhost) gửi lệnh qua studio-page.js; service worker chuyển cho tab muse.ai đã đăng nhập
   (muse-bridge.js có sẵn) và trả kết quả về đúng khung trang. */
const STUDIO_MUSE = ["https://muse.ai/*", "https://*.muse.ai/*"];
const studioMuseTabs = () => chrome.tabs.query({ url: STUDIO_MUSE });
const studioIsPage = sender => /^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(sender?.origin || new URL(sender?.url || "http://x").origin);
const STUDIO_ALLOWED = new Set(["MUSEFLOW_CHECK_SESSION", "MUSEFLOW_GENERATE", "MUSEFLOW_STOP_GENERATION", "STUDIO_START", "STUDIO_POLL"]);

/* Tải lại tiện ích ở chrome://extensions thì tự F5 luôn các tab Muse, khỏi bấm tay. */
chrome.runtime.onInstalled.addListener(async () => { for (const t of await studioMuseTabs()) chrome.tabs.reload(t.id).catch(() => { }) });
/* Chia đôi sẵn có của Chrome (Split View): Studio và Muse cùng một khung chia thì cả hai đều đang hiện. */
const studioSplit = (a, b) => a?.splitViewId >= 0 && a.splitViewId === b?.splitViewId;

async function studioAssertMuse(tabId) {
  const tab = await chrome.tabs.get(tabId);
  if (!/^https:\/\/([\w-]+\.)?muse\.ai\//.test(tab.url || "")) throw new Error("Tab này không phải Muse.");
}

/* Ép tab Muse luôn ở trạng thái "đang hiển thị" trong lúc tạo (chrome.debugger + Emulation.setFocusEmulationEnabled), để bị che hay nằm nền vẫn gửi và nhận được.
   Chỉ bật trên tab Muse; nhả 15 s sau khi node xong (hoặc 3 phút không còn ai hỏi thăm). Không bật được (DevTools đang mở, bấm Cancel ở thanh vàng) thì quay về cách xếp cửa sổ bên dưới. */
const studioHeld = new Map();   // tabId -> hẹn giờ nhả
async function studioHold(tabId) {
  try {
    if (!studioHeld.has(tabId)) await chrome.debugger.attach({ tabId }, "1.3");
    await chrome.debugger.sendCommand({ tabId }, "Emulation.setFocusEmulationEnabled", { enabled: true });
  } catch (e) { studioRelease(tabId, 0); return false; }
  studioRelease(tabId, 180000);
  return true;
}
function studioRelease(tabId, ms) {
  clearTimeout(studioHeld.get(tabId));
  studioHeld.set(tabId, setTimeout(() => { studioHeld.delete(tabId); chrome.debugger.detach({ tabId }).catch(() => { }) }, ms));
}
chrome.debugger.onDetach.addListener(src => { clearTimeout(studioHeld.get(src.tabId)); studioHeld.delete(src.tabId) });

async function studioBeforeStart(tabId, sender) {
  // ép được thì không đụng cửa sổ (kể cả đang thu nhỏ); nếu Muse vẫn báo ẩn, trang sẽ gọi showMuse để bung ra
  if (!await studioHold(tabId)) return studioShowMuse(tabId, sender);
}

function studioAfterReply(tabId, type, res) {
  if (!studioHeld.has(tabId)) return res;
  if (type === "STUDIO_POLL") { studioRelease(tabId, res?.state === "running" ? 180000 : 15000); return { ...res, forced: true }; }
  if (type === "MUSEFLOW_STOP_GENERATION") studioRelease(tabId, 3000);
  return res;
}

/* Muse chỉ gửi/hiện ảnh-video khi tab của nó được nhìn thấy (tab nền = bị Chrome coi là ẩn). Trước mỗi lượt tạo: nếu tab Muse cùng cửa sổ với Studio thì tách ra cửa sổ riêng và chia đôi màn hình (Studio 62% | Muse 38%); nếu cửa sổ Muse đang thu nhỏ hoặc tab đang nằm nền thì đưa về hiển thị (không giành focus). */
async function studioShowMuse(tabId, sender) {
  const t = await chrome.tabs.get(tabId);
  let mw = await chrome.windows.get(t.windowId);
  if (mw.state === "minimized") await chrome.windows.update(mw.id, { state: "normal", focused: false });
  if (studioSplit(t, sender.tab)) return;
  const same = t.windowId === sender.tab.windowId;
  if (!same && !t.active) await chrome.tabs.update(tabId, { active: true });
  const sw = await chrome.windows.get(sender.tab.windowId);
  if (!same) {
    // Cửa sổ Studio đang phóng to / đè lên cửa sổ Muse thì Muse bị coi là ẩn: xếp lại cạnh nhau. Chỉ làm khi người dùng đang ở cửa sổ Studio, không kéo họ khỏi việc khác.
    mw = await chrome.windows.get(t.windowId);
    if (!(sw.focused && (sw.state === "maximized" || sw.state === "fullscreen" || studioCovered(sw, mw) > 0.35))) return;
  }
  // chia theo cả màn hình (không theo cỡ cửa sổ đang có, kẻo hai cửa sổ nhỏ chồng nhau bị chia thành hai dải hẹp)
  const s = await studioScreen(tabId, sw), studioW = Math.round(s.W * 0.62), muse = { left: s.L + studioW, top: s.T, width: s.W - studioW, height: s.H };
  await chrome.windows.update(sw.id, { state: "normal" });
  await chrome.windows.update(sw.id, { left: s.L, top: s.T, width: studioW, height: s.H });
  if (same) await chrome.windows.create({ tabId, ...muse, focused: sw.focused, type: "normal" });
  else {
    await chrome.windows.update(mw.id, { state: "normal" });
    await chrome.windows.update(mw.id, { ...muse, focused: true });   // nâng Muse lên trên các cửa sổ khác
  }
  if (sw.focused) await chrome.windows.update(sw.id, { focused: true });
}

function studioCovered(top, under) {
  const x = Math.max(0, Math.min(top.left + top.width, under.left + under.width) - Math.max(top.left, under.left));
  const y = Math.max(0, Math.min(top.top + top.height, under.top + under.height) - Math.max(top.top, under.top));
  return x * y / (under.width * under.height || 1);
}

async function studioScreen(tabId, fallback) {
  try {
    const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: () => ({ L: screen.availLeft, T: screen.availTop, W: screen.availWidth, H: screen.availHeight }) });
    if (r?.result?.W > 800) return r.result;
  } catch (e) { }
  return { L: Math.max(0, fallback.left), T: Math.max(0, fallback.top), W: fallback.width, H: fallback.height };
}

async function studioOp(m, sender) {
  const a = m.args || {};
  if (m.op === "ping") {
    const tabs = await studioMuseTabs();
    // Muse chỉ hiện ảnh/video khi tab của nó đang được nhìn thấy: tab nền hoặc cửa sổ thu nhỏ thì kết quả không hiện ra
    let museVisible = false;
    for (const t of tabs) { try { if ((t.active || studioSplit(t, sender.tab)) && (await chrome.windows.get(t.windowId)).state !== "minimized") museVisible = true } catch (e) { } }
    return { version: chrome.runtime.getManifest().version, museTabs: tabs.length, museVisible };
  }
  if (m.op === "keepalive") return { ok: true };
  if (m.op === "openMuse") {   // chế độ tự động mà chưa có tab Muse: mở nền rồi chờ tải xong
    if (!(await studioMuseTabs()).length) {
      const t = await chrome.tabs.create({ url: "https://muse.ai/", active: false });
      for (let i = 0; i < 60 && (await chrome.tabs.get(t.id)).status !== "complete"; i++) await new Promise(r => setTimeout(r, 1000));
      await new Promise(r => setTimeout(r, 4000));
    }
    return { museTabs: (await studioMuseTabs()).length };
  }
  if (m.op === "museWindow") {   // thu nhỏ / bung cửa sổ chứa Muse
    const state = a.state === "minimized" ? "minimized" : "normal", ids = [...new Set((await studioMuseTabs()).map(t => t.windowId))];
    for (const id of ids) await chrome.windows.update(id, { state });
    return { windows: ids.length, states: await Promise.all(ids.map(async id => (await chrome.windows.get(id)).state)) };
  }
  if (m.op === "showMuse") { await studioAssertMuse(a.tabId); await studioShowMuse(a.tabId, sender); return { ok: true }; }
  if (m.op === "tabs.query") return (await studioMuseTabs()).map(t => ({ id: t.id, active: t.active, url: t.url }));
  if (m.op === "scripting.inject") {
    await studioAssertMuse(a.tabId);
    await chrome.scripting.executeScript({ target: { tabId: a.tabId }, files: ["muse-bridge.js"] });
    return { ok: true };
  }
  if (m.op === "upload") {   // tải media (có cookie Muse) rồi gửi thẳng về Studio, không đi vòng qua trang
    const r = await fetch(a.url, { credentials: "include" });
    if (!r.ok) throw new Error("Muse trả lỗi " + r.status + " khi tải file.");
    const blob = await r.blob();
    const dest = new URL(a.endpoint, sender.origin || new URL(sender.url).origin);
    const put = await fetch(dest, { method: "POST", body: blob, headers: { "X-Filename": encodeURIComponent(a.filename || "muse.bin") } });
    const out = await put.json().catch(() => ({}));
    if (!put.ok) throw new Error(out.error || "Studio từ chối file (" + put.status + ").");
    return out;
  }
  throw new Error("Lệnh không hỗ trợ: " + m.op);
}

chrome.runtime.onMessage.addListener((m, sender, send) => {
  if (!m || !m.op || !sender?.tab) return;   // tin nhắn khác của 26Flow (không có op) bỏ qua
  if (!studioIsPage(sender)) { send({ ok: false, error: "Chỉ nhận lệnh từ Clone Studio." }); return; }
  if (m.op === "tabs.send") {   // lượt tạo ảnh/video lâu: báo nhận ngay, kết quả gửi lại sau cho đúng khung trang
    const a = m.args || {};
    if (!STUDIO_ALLOWED.has(a.message?.type)) { send({ ok: false, error: "Loại lệnh Muse không hợp lệ." }); return; }
    send({ async: true });
    const back = payload => chrome.tabs.sendMessage(sender.tab.id, { studioMuse: "res", id: m.id, ...payload }, { frameId: sender.frameId }).catch(() => { });
    studioAssertMuse(a.tabId).then(() => a.message.type === "STUDIO_START" ? studioBeforeStart(a.tabId, sender).catch(() => { }) : null).then(() => chrome.tabs.sendMessage(a.tabId, a.message)).then(res => back({ ok: true, res: studioAfterReply(a.tabId, a.message.type, res) }), e => back({ ok: false, error: String(e?.message || e) }));
    return;
  }
  studioOp(m, sender).then(r => send({ ok: true, r }), e => send({ ok: false, error: String(e?.message || e) }));
  return true;
});
