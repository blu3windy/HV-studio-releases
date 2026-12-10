/* HV Studio - chế độ đơn giản. Chỉ gọi /api/easy/* và /api/library; bản đầy đủ nằm ở /pro. */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const app = $("#app");
const st = { product: "", products: [], info: null, refs: null, topic: "", project: null, voices: null, rendering: false, again: false, timer: null, job: null, finalFile: null };

const lsGet = k => { try { return localStorage.getItem(k) || "" } catch (e) { return "" } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v) } catch (e) { } };

async function api(path, body) {
  const url = path + (path.includes("?") ? "&" : "?") + "product=" + encodeURIComponent(st.product);
  const res = await fetch(body ? path : url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ product: st.product, ...body }) } : {});
  let data = {};
  try { data = await res.json() } catch (e) { }
  if (!res.ok || data.error) { const err = new Error(data.error || "Có lỗi, thử lại nhé."); err.status = res.status; err.code = data.code || ""; err.needs_key = !!data.needs_key; throw err }
  return data;
}

let toastTimer;
function toast(msg, good) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast" + (good ? " good" : ""); t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidden = true, 4500);
}
const fail = e => toast(e.message || "Có lỗi, thử lại nhé.");
const mmss = s => { s = Math.round(s); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") };
const niceName = n => {
  let m = /^(?:mau|spy)_(\d+)_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})/.exec(n); if (m) return `Làm theo mẫu ${m[1].slice(-4)} · ${m[4]}/${m[3]} ${m[5]}:${m[6]}`;
  m = /^easy_clips_(\d{2})(\d{2})_(\d{2})(\d{2})/.exec(n); if (m) return `Từ clip của tôi · ${m[2]}/${m[1]} ${m[3]}:${m[4]}`;
  m = /^easy_\w+?_(\d{2})(\d{2})_(\d{2})(\d{2})/.exec(n); if (m) return `Làm theo mẫu · ${m[2]}/${m[1]} ${m[3]}:${m[4]}`;
  return n;
};

/* ---------- thêm file từ máy: bấm nút hoặc kéo thả ---------- */
const CLIP_TYPES = [".mp4", ".mov", ".mkv", ".m4v", ".webm", ".jpg", ".jpeg", ".png", ".webp"], VIDEO_TYPES = CLIP_TYPES.slice(0, 5);
function chooseFiles(types, many, then) {
  const i = document.createElement("input"); i.type = "file"; i.accept = types.join(","); i.multiple = many;
  i.onchange = () => then([...i.files]); i.click();
}
function sendFile(path, file, headers, onPercent) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest(); x.open("POST", path);
    x.setRequestHeader("X-Filename", encodeURIComponent(file.name));
    for (const [k, v] of Object.entries(headers || {})) x.setRequestHeader(k, v);
    x.upload.onprogress = e => { if (e.lengthComputable) onPercent(Math.round(e.loaded / e.total * 100)) };
    x.onerror = () => no(new Error("Mất kết nối khi thêm file. Thử lại nhé."));
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText) } catch (e) { } x.status < 300 && !d.error ? ok(d) : no(new Error(d.error || "Không thêm được file này.")) };
    x.send(file);
  });
}
function dropZone(el, then) {
  el.ondragover = e => { e.preventDefault(); el.classList.add("dragging") };
  el.ondragleave = e => { if (!el.contains(e.relatedTarget)) el.classList.remove("dragging") };
  el.ondrop = e => { e.preventDefault(); el.classList.remove("dragging"); then([...e.dataTransfer.files]) };
}
for (const type of ["dragover", "drop"]) addEventListener(type, e => e.preventDefault());   // thả lệch ra ngoài không làm trang mở file
addEventListener("drop", e => {
  const pkg = [...(e.dataTransfer?.files || [])].find(f => /\.hvproj$/i.test(f.name || ""));
  if (pkg) { e.stopPropagation(); importHvprojEasy(pkg); }
});
async function importHvprojEasy(file) {
  if (!file) return;
  if (!/\.hvproj$/i.test(file.name || "")) return toast("Hãy chọn file nguồn có đuôi .hvproj.");
  working("Đang mở file nguồn .hvproj (giữ đủ mọi layer)…");
  const note = $(".empty .note");
  try {
    const res = await sendFile("/api/project/package/import", file, {}, p => {
      if (note) note.textContent = p < 100 ? `Đang giải nén file nguồn… ${p}%` : "Đang dựng lại toàn bộ layer…";
    });
    toast(`✔ Đã mở “${res.name}” — đang chuyển sang trình dựng đủ layer…`, true);
    location.href = res.url || ("/pro?project=" + encodeURIComponent(res.name));
  } catch (e) {
    fail(e);
    home();
  }
}
function pickHvprojEasy() {
  chooseFiles([".hvproj"], false, files => { if (files[0]) importHvprojEasy(files[0]); });
}
async function exportHvprojEasy(name, btn) {
  if (btn) btn.disabled = true;
  toast("⏳ Đang đóng gói file nguồn .hvproj (đủ mọi layer & media)…");
  try {
    const res = await api("/api/project/package/export", { name });
    const mb = (Number(res.size || 0) / 1024 / 1024).toFixed(1);
    toast(`✔ Đã xuất ${res.filename} (${mb} MB) — đang tải xuống…`, true);
    const a = document.createElement("a"); a.href = res.url; a.download = res.filename; a.click();
  } catch (e) {
    fail(e);
  } finally {
    if (btn) btn.disabled = false;
  }
}
const usable = (files, types) => files.filter(f => types.some(t => f.name.toLowerCase().endsWith(t)));
async function addClips(host, single, files) {
  const list = usable(files, CLIP_TYPES), msg = host.querySelector("#addMsg"), button = host.querySelector("#addMine");
  if (!list.length) return files.length && toast("Chỉ thêm được video (MP4, MOV…) hoặc ảnh (JPG, PNG).");
  const added = []; button.disabled = true;
  for (const [k, file] of list.entries()) {
    const say = p => msg.textContent = `Đang thêm ${k + 1}/${list.length}: ${file.name} · ${p}%`; say(0);
    try { added.push(await sendFile("/api/library/import", file, { "X-Media-Meta": encodeURIComponent(JSON.stringify({ product: st.product, cat: "other" })) }, say)) }
    catch (e) { toast(`${file.name}: ${e.message}`) }
  }
  button.disabled = false; msg.textContent = added.length ? `✔ Đã thêm ${added.length} file.` : "";
  if (!added.length) return;
  if (single) { closeModal(); return single(added[0]) }
  added.forEach(it => { if (!cp.sel.some(x => x.id === it.id)) cp.sel.push(it) });
  cp.q = ""; cp.cat = ""; cp.kind = ""; cp.loading = false; await loadClips(host, single, true);
  cp.items = added.concat(cp.items.filter(i => !added.some(a => a.id === i.id))); drawClipGrid(single); cp.onPick && cp.onPick();   // file vừa thêm lên đầu
}
function addSample(files) {
  const file = usable(files, VIDEO_TYPES)[0];
  if (!file) return files.length && toast("Hãy chọn một file video (MP4, MOV…).");
  working("Đang thêm video mẫu của bạn…");
  const note = $(".empty .note");
  sendFile("/api/easy/ref-import", file, {}, p => { if (note) note.textContent = p < 100 ? `Đang chép video… ${p}%` : "Đang chia cảnh… Đừng đóng trang." })
    .then(async r => { st.refs = await api("/api/easy/refs"); drawRefs(); previewRef("comp", r.id) })
    .catch(e => { fail(e); pickRef() });
}

/* ---------- product switch ---------- */
function drawProducts() {
  const seg = $("#productSeg");
  seg.hidden = !!st.setupNeeded;
  if (st.products.length > 3) {
    seg.innerHTML = `<select class="prod-pick" aria-label="Chọn sản phẩm">${st.products.map(p => `<option value="${esc(p.id)}"${p.id === st.product ? " selected" : ""}>📦 ${esc(p.label)}</option>`).join("")}</select>`;
    return;
  }
  seg.innerHTML = st.products.map(p => `<button type="button" data-p="${esc(p.id)}" class="${p.id === st.product ? "on" : ""}">${esc(p.label)}</button>`).join("");
}
function switchProduct(pid) {
  if (!pid || pid === st.product) return;
  st.product = pid; lsSet("studioProduct", st.product); st.refs = null; st.project = null; st.videoFolder = "__all__"; drawProducts(); home();
}
$("#productSeg").onclick = e => {
  const b = e.target.closest("button[data-p]"); if (b) switchProduct(b.dataset.p);
};
$("#productSeg").onchange = e => {
  if (e.target.matches("select.prod-pick")) switchProduct(e.target.value);
};
$("#goHome").onclick = () => home();

/* ---------- home ---------- */
async function home() {
  stopPolling(); st.project = null; app.onclick = null; app.onchange = null;
  app.innerHTML = `<h1>Bạn muốn làm gì?</h1><p class="sub">Làm lần đầu? Cứ đi theo 3 bước này, tool tự lo phần còn lại.</p>
  <ol class="how"><li><b>1</b><span>Chọn sản phẩm ở góc trên bên phải</span></li><li><b>2</b><span>Bấm ô <em>“Làm theo video mẫu”</em> bên dưới</span></li><li><b>3</b><span>Chọn 1 video mẫu → chỉnh → <em>Xuất &amp; tải về</em></span></li></ol>
  <div class="cards">
   <button class="big rec" id="c1" type="button"><span class="tagrec">Bắt đầu từ đây</span><span class="ico">🎬</span><b>Làm theo video mẫu</b><span>Chọn 1 video quảng cáo mẫu. Tool tự ghép clip của mình vào đúng nhịp.</span><span class="n" id="n1"></span></button>
   <button class="big" id="c2" type="button"><span class="ico">🎞️</span><b>Làm từ clip của mình</b><span>Chọn vài clip hoặc ảnh. Tool nối lại thành 1 video dọc.</span><span class="n" id="n2"></span></button>
   <button class="big" id="c3" type="button"><span class="ico">📁</span><b>Video đã làm</b><span>Xem lại, sửa tiếp hoặc tải về.</span><span class="n" id="n3"></span></button>
   <button class="big" id="c4" type="button"><span class="ico">◩</span><b>Tách nền · Chữ · Lip&#8209;sync</b><span>Giữ người bỏ nền, xóa chữ chèn, hoặc khớp khẩu hình môi theo giọng AI (Chatterbox / TTS).</span></button>
  </div>
  <div class="row" style="margin-top:16px;justify-content:center;gap:10px;flex-wrap:wrap">
   <button class="btn" id="openHvprojHome" type="button" title="Nhập file nguồn .hvproj (như .psd) nhận từ đồng đội — giữ nguyên 100% layer">📦 Mở file nguồn (.hvproj)</button>
   <span class="note">hoặc kéo thả file <b>.hvproj</b> vào đây / bấm đúp trực tiếp trên Windows</span>
  </div>`;
  $("#c1").onclick = pickRef; $("#c2").onclick = pickClips; $("#c3").onclick = () => myVideos(); $("#c4").onclick = () => location.href = "/tach";
  $("#openHvprojHome").onclick = pickHvprojEasy;
  homeInfo($("#c1")).catch(fail);
}
async function homeInfo(mark) {
  const info = await api("/api/easy/info");
  if (!mark.isConnected) return;   // the user already left the home screen
  st.info = info; showWs(info.workspace);
  const banner = (id, html) => $("h1").insertAdjacentHTML("afterend", `<div class="empty" id="${id}" style="margin:0 0 16px">${html}</div>`);
  if (st.setupNeeded && !$("#noWs")) {
    banner("noWs", `Chưa thiết lập thư mục làm việc. <button class="btn sm pri" type="button" id="noWsBtn">Thiết lập ngay</button>`);
    $("#noWsBtn").onclick = () => setupScreen();
  }
  if (info.indexing) {   // vừa chọn thư mục: clip hiện dần, đừng báo là "chưa có"
    if (!$("#scanNote")) banner("scanNote", "⏳ Đang quét thư mục, clip sẽ hiện dần…");
    setTimeout(() => { if (mark.isConnected) homeInfo(mark).catch(() => { }) }, 3000);
  } else {
    $("#scanNote")?.remove();
    if (info.clips + info.images === 0 && !$("#noWs")) {
      banner("noWs", `Chưa có clip nào của sản phẩm này. <button class="btn sm pri" type="button" id="noWsAdd">➕ Thêm clip của bạn</button> <button class="btn sm" type="button" id="noWsBtn">Đã có sẵn thư mục? Chọn ở đây</button>`);
      $("#noWsAdd").onclick = pickClips; $("#noWsBtn").onclick = () => setupScreen();
    }
  }
  const put = (id, t) => { $(id).textContent = t };
  put("#n1", `${info.refs} video mẫu`); put("#n2", `${info.clips} clip · ${info.images} ảnh`); put("#n3", `${info.projects} video`);
}

/* ---------- pick a reference ---------- */
async function pickRef() {
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Chọn video mẫu</h1><p class="sub">Bấm vào 1 video để xem, rồi bấm “Dùng mẫu này”.</p><div class="empty">Đang tải danh sách…</div>`;
  $("#bk").onclick = home;
  try { if (!st.refs) st.refs = await api("/api/easy/refs") } catch (e) { fail(e); return }
  drawRefs();
}
function drawRefs() {
  const wireAdd = () => { $("#addSample").onclick = () => chooseFiles(VIDEO_TYPES, false, addSample); dropZone(app, files => { if ($("#addSample")) addSample(files) }) };
  if (!st.refs.refs.length && !st.refs.comps.length) {
    app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Chưa có video mẫu</h1>
     <div class="empty"><p>Chọn một video quảng cáo bạn thích, tool sẽ làm video của bạn theo đúng nhịp của nó.</p><button class="btn pri" type="button" id="addSample">➕ Thêm video mẫu từ máy</button><p class="note">hoặc kéo thả video vào đây</p></div>`;
    $("#bk").onclick = home; wireAdd(); return;
  }
  const all = st.refs.refs, topics = [...new Set(all.map(r => r.topic).filter(Boolean))].sort();
  const list = all.filter(r => !st.topic || r.topic === st.topic);
  const comps = st.refs.comps.map(c => `<button class="tile" type="button" data-kind="comp" data-id="${esc(c.id)}"><img class="pic" loading="lazy" src="${esc(c.thumb)}" alt=""><span class="badge">${c.scenes} cảnh</span><div class="cap"><b>${mmss(c.dur)}</b> · ${c.mine ? esc(c.title) : "mẫu chia cảnh sẵn"}</div></button>`).join("");
  const tiles = list.map(r => `<button class="tile" type="button" data-kind="spy" data-id="${esc(r.id)}"><video class="pic" muted preload="none" playsinline data-src="${esc(r.url)}#t=0.3"></video>${r.used ? '<span class="badge used">Đã dùng</span>' : ""}${r.ai ? '<span class="badge ai">AI</span>' : ""}<div class="cap"><b>${mmss(r.dur)}</b> · ${esc(r.title)}</div></button>`).join("");
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Chọn video mẫu</h1><p class="sub">Bấm vào 1 video để xem, rồi bấm “Dùng mẫu này”.</p>
   <div class="row" style="margin-bottom:14px"><button class="btn pri sm" type="button" id="addSample">➕ Thêm video mẫu từ máy</button><span class="note">hoặc kéo thả video vào đây</span></div>
   <div class="chips"><button class="chip ${st.topic ? "" : "on"}" data-t="" type="button">Tất cả</button>${topics.map(t => `<button class="chip ${st.topic === t ? "on" : ""}" data-t="${esc(t)}" type="button">${esc(t)}</button>`).join("")}</div>
   ${comps && !st.topic ? `<h2>Mẫu đã chia cảnh sẵn</h2><div class="grid">${comps}</div>` : ""}
   <h2>Video quảng cáo mẫu (${list.length})</h2>${list.length ? `<div class="grid">${tiles}</div>` : '<div class="empty">Chưa có mẫu nào.</div>'}`;
  $("#bk").onclick = home;
  app.querySelector(".chips").onclick = e => { const b = e.target.closest("[data-t]"); if (b) { st.topic = b.dataset.t; drawRefs() } };
  app.querySelectorAll(".tile").forEach(t => t.onclick = () => previewRef(t.dataset.kind, t.dataset.id));
  wireAdd(); lazyVideos();
}
let io;
function lazyVideos() {
  if (io) io.disconnect();
  io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { const v = e.target; v.src = v.dataset.src; v.load(); io.unobserve(v) } }), { rootMargin: "300px" });
  app.querySelectorAll("video[data-src]").forEach(v => io.observe(v));
}
function previewRef(kind, id) {
  const r = kind === "comp" ? st.refs.comps.find(c => c.id === id) : st.refs.refs.find(c => c.id === id);
  if (!r) return;
  modal(`<h3>${kind === "comp" && !r.mine ? "Mẫu chia cảnh sẵn" : esc(r.title)}</h3>
    <video src="${esc(r.url)}" controls autoplay playsinline></video>
    ${r.hook ? `<p class="note">${esc(r.hook)}</p>` : ""}${r.used ? `<p class="note">Mẫu này đã từng dùng. Bấm dùng sẽ mở lại video đã làm.</p>` : ""}
    ${kind === "spy" ? `<label class="chk" style="margin:8px 0 12px"><input type="checkbox" id="refAi" ${r.ai ? "checked" : ""}> Video mẫu này là <b>video AI</b> (không phải người thật quay) → tool sẽ gợi ý tạo cảnh bằng AI</label>` : ""}
    <div class="row"><button class="btn pri" id="use" type="button">Dùng mẫu này</button><button class="btn" id="cl" type="button">Đóng</button></div>`);
  const fl = $("#refAi"); if (fl) fl.onchange = () => { r.ai = fl.checked; api("/api/easy/ref-flag", { id: r.id, ai: fl.checked }).then(() => drawRefs()).catch(e => { fl.checked = !fl.checked; r.ai = fl.checked; fail(e) }) };
  $("#cl").onclick = closeModal; $("#use").onclick = () => { closeModal(); makeFromRef(r) };
}

/* ---------- make ---------- */
function working(msg) {
  app.innerHTML = `<div class="empty" style="margin-top:60px"><div class="spin"></div><b>${esc(msg)}</b><p class="note">Khoảng 10–30 giây. Đừng đóng trang.</p></div>`;
}
async function makeFromRef(r) {
  working("Đang chia cảnh và ghép clip của mình…");
  try {
    const have = await api("/api/easy/info");
    if (!have.clips && !have.images) { await pickClips(); return toast("Thêm vài clip hoặc ảnh sản phẩm trước, rồi quay lại chọn video mẫu.") }
    const res = await api("/api/easy/make", { kind: r.kind, id: r.id, file: r.file });
    await openProject(res.project, !res.reused);
  } catch (e) { fail(e); pickRef() }
}

/* ---------- pick own clips ---------- */
const cp = { sel: [], q: "", cat: "", kind: "", off: 0, total: 0, items: [], loading: false, mode: "multi", onPick: null };
async function pickClips() {
  cp.sel = []; cp.q = ""; cp.cat = ""; cp.kind = "";
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Chọn clip của bạn</h1><p class="sub">Bấm để chọn, bấm lần nữa để bỏ chọn. Clip được nối theo thứ tự bạn chọn.</p><div id="pk"></div>
   <div class="row" style="margin-top:16px;position:sticky;bottom:0;padding:12px 0;background:linear-gradient(transparent,var(--bg) 40%)"><span class="note" id="cnt">Chưa chọn clip nào</span>
   <span class="pills" style="margin:0" id="secs"></span><button class="btn pri" id="go" type="button" disabled>Tạo video</button></div>`;
  $("#bk").onclick = home;
  let secs = 3;
  const drawSecs = () => $("#secs").innerHTML = [2, 3, 4].map(s => `<button type="button" class="pill ${s === secs ? "on" : ""}" data-s="${s}">${s} giây / cảnh</button>`).join("");
  drawSecs(); $("#secs").onclick = e => { const b = e.target.closest("[data-s]"); if (b) { secs = +b.dataset.s; drawSecs() } };
  cp.mode = "multi"; cp.onPick = () => { $("#cnt").textContent = cp.sel.length ? `Đã chọn ${cp.sel.length} clip` : "Chưa chọn clip nào"; $("#go").disabled = !cp.sel.length };
  $("#go").onclick = async () => {
    working("Đang nối clip lại…");
    try { const r = await api("/api/easy/make", { kind: "clips", clips: cp.sel.map(x => x.id), seconds: secs }); await openProject(r.project, true) }
    catch (e) { fail(e); pickClips() }
  };
  await clipPanel($("#pk"));
}
async function clipPanel(host, single) {
  const cats = await api("/api/cats").catch(() => ({}));
  host.innerHTML = `<div class="row" style="margin-bottom:12px"><button class="btn pri sm" type="button" id="addMine">➕ Thêm clip / ảnh từ máy</button><span class="note" id="addMsg">hoặc kéo thả file vào đây</span></div>
   <input class="search" id="q" placeholder="Tìm theo tên…" value="${esc(cp.q)}">
   <div class="chips" id="kc"><button class="chip on" data-k="" type="button">Tất cả</button><button class="chip" data-k="vid" type="button">Video</button><button class="chip" data-k="img" type="button">Ảnh</button>
   ${Object.keys(cats).filter(k => cats[k] && typeof CATS !== "undefined" && CATS[k]).map(k => `<button class="chip" data-c="${esc(k)}" type="button">${esc(CATS[k])} (${cats[k]})</button>`).join("")}</div>
   <div class="grid" id="cg"></div><div class="row" style="margin-top:14px"><button class="btn sm" id="more" type="button" hidden>Xem thêm</button></div>`;
  let t; $("#q").oninput = e => { clearTimeout(t); t = setTimeout(() => { cp.q = e.target.value.trim(); loadClips(host, single, true) }, 300) };
  $("#kc").onclick = e => {
    const b = e.target.closest(".chip"); if (!b) return;
    host.querySelectorAll("#kc .chip").forEach(x => x.classList.remove("on")); b.classList.add("on");
    cp.kind = b.dataset.k || ""; cp.cat = b.dataset.c || ""; loadClips(host, single, true);
  };
  $("#more").onclick = () => loadClips(host, single, false);
  const add = files => addClips(host, single, files);
  host.querySelector("#addMine").onclick = () => chooseFiles(CLIP_TYPES, true, add);
  dropZone(host, add);
  loadClips(host, single, true);
}
async function loadClips(host, single, reset) {
  if (cp.loading) return; cp.loading = true;
  if (reset) { cp.off = 0; cp.items = []; $("#cg").innerHTML = '<div class="empty" style="grid-column:1/-1">Đang tải…</div>' }
  try {
    const qs = `/api/library?limit=48&off=${cp.off}&q=${encodeURIComponent(cp.q)}${cp.kind ? "&kind=" + cp.kind : ""}${cp.cat ? "&cat=" + cp.cat : ""}`;
    const d = await api(qs); cp.total = d.total; cp.off += d.items.length; cp.items = reset ? d.items : cp.items.concat(d.items);
    drawClipGrid(single);
    $("#more").hidden = cp.items.length >= cp.total;
  } catch (e) { fail(e) } finally { cp.loading = false }
}
function drawClipGrid(single) {
  const g = $("#cg");
  if (!cp.items.length) { g.innerHTML = `<div class="empty" style="grid-column:1/-1">${cp.q || cp.cat || cp.kind ? "Không có clip nào khớp." : "Chưa có clip nào. Bấm “➕ Thêm clip / ảnh từ máy” ở trên."}</div>`; return }
  g.innerHTML = cp.items.map(i => { const k = cp.sel.findIndex(x => x.id === i.id); return `<button class="tile ${k >= 0 ? "sel" : ""}" type="button" data-id="${esc(i.id)}"><img class="pic" loading="lazy" src="/thumb/${esc(i.id)}.jpg" alt="">${k >= 0 ? `<span class="tick">${k + 1}</span>` : ""}${i.img ? '<span class="badge">Ảnh</span>' : `<span class="badge">${mmss(i.dur)}</span>`}<div class="cap">${esc(i.name)}</div></button>` }).join("");
  g.onclick = e => {
    const b = e.target.closest(".tile"); if (!b) return;
    const it = cp.items.find(x => x.id === b.dataset.id); if (!it) return;
    if (single) { closeModal(); single(it); return }
    const k = cp.sel.findIndex(x => x.id === it.id); if (k >= 0) cp.sel.splice(k, 1); else cp.sel.push(it);
    drawClipGrid(single); cp.onPick && cp.onPick();
  };
}

/* ---------- mở dự án: đi thẳng vào 1 màn hình Editor Pro duy nhất ---------- */
async function openProject(name, fresh) {
  stopPolling(); st.finalFile = null;
  const qs = "project=" + encodeURIComponent(name) + (st.product ? "&product=" + encodeURIComponent(st.product) : "") + (fresh ? "&fresh=1" : "");
  location.href = "/pro?" + qs;
}
function drawResult() {
  const p = st.project;
  app.innerHTML = `<button class="back" type="button" id="bk">← Về trang chính</button><h1>Video của bạn</h1>
   <div class="res"><div><div class="player"><video id="pv" controls playsinline loop></video><div class="ov" id="ov" hidden></div></div></div>
   <div><div class="row"><button class="btn" id="again" type="button">🔀 Ghép lại clip khác</button><button class="btn pri" id="fin" type="button">⬇ Xuất video đẹp (1080p)</button></div>
    <div id="finBox" class="note" style="margin-top:10px"></div>
    <h2 style="margin-top:20px">Âm thanh &amp; Giọng đọc AI</h2><div class="pills" id="aud">
      <button class="pill ${p.audio === "voice" ? "on" : ""}" data-a="voice" type="button">🎙 Giọng đọc AI</button>
      <button class="pill ${p.audio === "original" ? "on" : ""}" data-a="original" type="button" ${p.hasReference ? "" : "disabled"}>Tiếng gốc của mẫu</button>
      <button class="pill ${p.audio === "music" ? "on" : ""}" data-a="music" type="button">Nhạc nền</button>
      <button class="pill ${p.audio === "none" ? "on" : ""}" data-a="none" type="button">Không tiếng</button></div>
    <div id="voiceBox">${p.audio === "voice" ? easyVoiceHtml() : ""}</div>
    ${p.hasReference ? `<details class="aibox ${p.aiMode ? "rec" : ""}" ${p.aiMode ? "open" : ""}><summary>✨ Tạo cảnh bằng AI <span class="note">(không bắt buộc · cần tài khoản Muse)</span></summary>
      <p class="note" style="margin:8px 0">${p.aiMode ? "Video mẫu này là video AI — clip thật bên dưới chỉ là tạm. Hãy để Muse tạo lại các cảnh." : "Nếu video mẫu là video AI (không phải người thật quay), đừng dùng clip thật: để Muse tạo lại từng cảnh."}</p>
      <div class="row"><button class="btn sm pri" id="aiAll" type="button">✨ Dựng lại cả video bằng AI</button><label class="chk"><input type="checkbox" id="aiModeCb" ${p.aiMode ? "checked" : ""}> Mẫu này là video AI</label></div></details>` : ""}
    ${p.study ? `<div id="study">${studyBox(p.study)}</div>` : ""}
    <h2>Từng cảnh (${p.scenes.length})</h2><p class="note" style="margin-top:-6px">Không ưng cảnh nào thì bấm “Đổi clip”${p.hasReference ? " hoặc “Dựng lại bằng AI”" : ""}. Gõ chữ trên hình hoặc lời đọc AI cho từng cảnh.</p>
    <div class="scenes">${p.scenes.map(s => sceneRow(s)).join("")}</div></div></div>`;
  $("#bk").onclick = home;
  $("#again").onclick = () => edit({ action: "shuffle", slot: null });
  $("#fin").onclick = renderFinal;
  $("#aud").onclick = e => { const b = e.target.closest("[data-a]"); if (b && !b.disabled) edit({ action: "audio", mode: b.dataset.a }) };
  wireEasyVoice();
  const sc = app.querySelector(".scenes");
  sc.onclick = e => {
    const b = e.target.closest("button[data-act]"); if (!b) return; const i = +b.dataset.i;
    if (b.dataset.act === "swap") edit({ action: "shuffle", slot: i });
    else if (b.dataset.act === "ai") aiDirector([i]);
    else if (b.dataset.act === "split") splitScene(i);
    else pickOne(i);
  };
  const all = $("#aiAll"); if (all) all.onclick = () => aiDirector(p.scenes.map(s => s.i));
  const cb = $("#aiModeCb"); if (cb) cb.onchange = async () => {
    try { const v = await api("/api/easy/ai-mode", { name: p.name, on: cb.checked }); st.project.aiMode = v.aiMode; toast(v.aiMode ? "Đã đánh dấu: mẫu này là video AI." : "Đã bỏ đánh dấu.", true); const bx = $(".aibox"); if (bx) bx.classList.toggle("rec", !!v.aiMode) } catch (e) { cb.checked = !cb.checked; fail(e) }
  };
  startAiPoll();
  wireStudy(); startStudyPoll();
  sc.onchange = e => {
    const inp = e.target.closest("input[data-i]"); if (inp) return edit({ action: "text", slot: +inp.dataset.i, text: inp.value });
    const say = e.target.closest("input[data-say]"); if (say) return edit({ action: "voice", slot: +say.dataset.say, say: say.value });
  };
}

/* ---------- giọng đọc AI 3 ngôn ngữ + 1-click install ---------- */
let voicePollT;
const VOICE_RATES = ["-15%", "-10%", "+0%", "+10%", "+15%", "+20%"];
const VOICE_TYPES = [".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mov", ".webm"];
function easyVoiceHtml() {
  const p = st.project; if (!p || p.audio !== "voice") return "";
  if (!st.voices) return `<div class="vbox on"><span class="note">⏳ Đang mở thư viện giọng đọc AI…</span></div>`;
  const cat = st.voices, lang = p.voiceLang || "vi";
  const langs = (cat.languages || []).map(l => `<button type="button" class="chip ${l.id === lang ? "on" : ""}" data-vlang="${esc(l.id)}">${esc(l.label)}</button>`).join("");
  const pack = (cat.packs || []).find(pk => (pk.langs || []).includes(lang));
  const hwObj = cat.hardware || {};
  const hw = (hwObj.gpu ? `GPU: ${hwObj.gpu}` : `CPU ${hwObj.cpu_cores || ""} luồng`) + (hwObj.ram_gb ? ` · RAM ${hwObj.ram_gb} GB` : "");
  let packHtml = "";
  if (pack) {
    const warnBanner = pack.warning ? `<div class="vwarn ${esc(pack.warn_level || "warn")}">⚠ ${esc(pack.warning)}</div>` : "";
    const ssdBanner = pack.can_boost_ssd ? `<div class="vwarn">⚡ Bộ giọng này đang nằm trên <b>ổ cứng cơ HDD (${esc(pack.folder.slice(0, 2))})</b> nên lần mở đầu mất 2–3 phút. Chuyển sang <b>ổ SSD (C:)</b> để mở chỉ trong ~6 giây: <button class="btn sm pri" type="button" data-vdl="${esc(pack.boost_id)}" style="margin-left:6px">⚡ Chuyển sang ổ SSD 1-click</button></div>` : "";
    const warmTag = pack.warm ? " · 🔥 Đã nạp sẵn trên GPU (đọc tức thì)" : (pack.warming ? " · ⏳ Đang nạp ngầm lên GPU…" : (pack.disk_type ? ` · ổ ${pack.disk_type}` : ""));
    if (pack.state === "ready") {
      packHtml = `<div class="vpack ok"><div><b>✓ ${esc(pack.name)}</b> <span class="note">· Đã cài (${esc(hw)}${esc(warmTag)})</span></div>
        <div class="row"><button class="btn sm" type="button" id="evClone">➕ Nhại giọng mẫu (3–10s)</button><button class="btn sm" type="button" id="evFolder" title="${esc(pack.folder || "")}">📂 Thư mục model</button></div>${ssdBanner}${warnBanner}</div>`;
    } else if (pack.state === "downloading") {
      const pct = pack.percent || 2;
      packHtml = `<div class="vpack"><div style="width:100%"><b>⏳ ${esc(pack.stage || "Đang cài…")} · ${pct}%</b> <span class="note">(${esc(pack.name)})</span><div class="erbar"><i style="width:${pct}%"></i></div></div>${warnBanner}</div>`;
    } else {
      const mb = pack.size_mb >= 1000 ? (pack.size_mb / 1000).toFixed(1) + " GB" : pack.size_mb + " MB";
      packHtml = `<div class="vpack"><div><b>⚡ ${esc(pack.name)}</b> <span class="note">(${esc(hw)})</span><div class="note">${esc(pack.desc || "")}${pack.error ? " · ⚠ " + esc(pack.error) : ""}</div></div>
        <div class="row"><button class="btn sm pri" type="button" data-vdl="${esc(pack.id)}" ${pack.warn_level === "block" ? "disabled" : ""}>⬇ Cài model 1-click (~${mb})</button><button class="btn sm" type="button" id="evFolder">📂 Thư mục model</button></div>${warnBanner}</div>`;
    }
  }
  const readyVoices = (cat.voices || []).filter(v => v.lang === lang && v.state === "ready");
  const curVoice = readyVoices.some(v => v.id === p.voice) ? p.voice : (readyVoices[0]?.id || p.voice);
  const selObj = readyVoices.find(v => v.id === curVoice);
  const opts = readyVoices.map(v => `<option value="${esc(v.id)}" ${v.id === curVoice ? "selected" : ""}>${v.recommended ? "⭐ " : ""}${esc(v.name)} · ${esc(v.locale)}</option>`).join("");
  const curRate = VOICE_RATES.includes(p.rate) ? p.rate : "+0%";
  const rateOpts = VOICE_RATES.map(r => `<option value="${r}" ${r === curRate ? "selected" : ""}>Tốc độ ${r === "+0%" ? "chuẩn (+0%)" : r}</option>`).join("");
  const hasText = p.scenes.some(s => (s.text || "").trim());
  const hasSay = p.scenes.some(s => (s.say || "").trim());
  const hasStudy = p.study && p.study.state === "done" && (p.study.notes || []).some(n => n.speech || n.text);
  return `<div class="vbox on">
    <div class="row"><b style="margin-right:4px">Ngôn ngữ đọc:</b><div class="chips" style="margin:0">${langs}</div></div>
    ${packHtml}
    <div class="row">
      <select id="evVoice" style="flex:1;min-width:220px">${opts}</select>
      <select id="evRate">${rateOpts}</select>
      <button class="btn sm" type="button" id="evSample">▶ Nghe thử</button>
      ${selObj && selObj.custom_id ? `<button class="btn sm" type="button" id="evDelClone" data-cid="${esc(selObj.custom_id)}">🗑 Xóa giọng nhại</button>` : ""}
      <label class="chk"><input type="checkbox" id="evBgm" ${p.music && !p.music.muted ? "checked" : ""}> Nhạc nền nhỏ dưới giọng</label>
    </div>
    <audio id="evAudio" controls preload="none" hidden style="width:100%;max-width:420px;height:36px"></audio>
    <div class="row">
      <span class="note" id="evNote">Gõ lời đọc vào ô <b>🎙 Lời đọc AI</b> ở từng cảnh bên dưới.</span>
      ${hasSay ? `<button class="btn sm pri" type="button" id="evVoiceFit" title="Đo thời lượng giọng thật từng câu rồi co giãn độ dài cảnh cho khớp nhịp thở">⏱ Co cảnh khớp nhịp lời</button>` : ""}
      ${hasText ? `<button class="btn sm" type="button" id="evFillText">🪄 Lấy chữ trên các cảnh làm lời đọc</button>` : ""}
      ${hasStudy ? `<button class="btn sm" type="button" id="evFillStudy">📋 Lấy lời từ video mẫu</button>` : ""}
    </div>
  </div>`;
}
async function loadEasyVoices(force) {
  if (st.voices && !force) return st.voices;
  st.voices = await api("/api/voices");
  const box = $("#voiceBox");
  if (box && st.project && st.project.audio === "voice") { box.innerHTML = easyVoiceHtml(); bindEasyVoiceEvents() }
  clearTimeout(voicePollT);
  if (st.voices && ((st.voices.packs || []).some(p => p.state === "downloading" || p.warming) || (st.voices.voices || []).some(v => v.state === "downloading"))) {
    voicePollT = setTimeout(() => loadEasyVoices(true).catch(() => { }), 1500);
  }
  return st.voices;
}
function wireEasyVoice() {
  if (!st.project || st.project.audio !== "voice") return;
  api("/api/voices/warmup", { voice: st.project.voice }).catch(() => { });
  if (!st.voices) { loadEasyVoices(true).catch(fail); return }
  bindEasyVoiceEvents();
  if ((st.voices.packs || []).some(p => p.state === "downloading" || p.warming)) {
    clearTimeout(voicePollT); voicePollT = setTimeout(() => loadEasyVoices(true).catch(() => { }), 1500);
  }
}
function bindEasyVoiceEvents() {
  const box = $("#voiceBox"); if (!box || !st.project) return;
  box.querySelectorAll("[data-vlang]").forEach(b => b.onclick = () => edit({ action: "voice", lang: b.dataset.vlang }));
  box.querySelectorAll("[data-vdl]").forEach(b => b.onclick = async () => {
    const pk = (st.voices?.packs || []).find(x => x.id === b.dataset.vdl);
    if (pk && pk.warn_level === "block") return toast(pk.warning);
    if (pk && pk.warning && !confirm("⚠ Cảnh báo cấu hình máy:\n\n" + pk.warning + "\n\nBạn vẫn muốn tiếp tục cài đặt?")) return;
    b.disabled = true;
    try { await api("/api/voices/download", { model: b.dataset.vdl }); toast("Đang cài bộ giọng AI tự động, bạn chờ thanh % chạy xong nhé!", true); await loadEasyVoices(true) }
    catch (e) { b.disabled = false; fail(e) }
  });
  const fld = $("#evFolder"); if (fld) fld.onclick = () => api("/api/voices/folder", {}).catch(fail);
  const cln = $("#evClone"); if (cln) cln.onclick = () => chooseFiles(VOICE_TYPES, false, files => uploadCloneVoice(files[0]));
  const del = $("#evDelClone"); if (del) del.onclick = async () => {
    if (!confirm("Xóa giọng nhân bản này?")) return;
    try { await api("/api/voices/clone-delete", { id: del.dataset.cid }); await loadEasyVoices(true); await edit({ action: "voice", lang: st.project.voiceLang || "vi" }) }
    catch (e) { fail(e) }
  };
  const vs = $("#evVoice"); if (vs) vs.onchange = () => edit({ action: "voice", voice: vs.value });
  const vr = $("#evRate"); if (vr) vr.onchange = () => edit({ action: "voice", rate: vr.value });
  const bgm = $("#evBgm"); if (bgm) bgm.onchange = () => edit({ action: "voice", music: bgm.checked });
  const ft = $("#evFillText"); if (ft) ft.onclick = () => edit({ action: "voice", fill: "text" });
  const fs = $("#evFillStudy"); if (fs) fs.onclick = () => edit({ action: "voice", fill: "study" });
  const vf = $("#evVoiceFit"); if (vf) vf.onclick = () => { vf.disabled = true; toast("⏳ Đang đo giọng đọc từng câu để co giãn nhịp cảnh…", true); edit({ action: "voice_fit" }) };
  const smp = $("#evSample"); if (smp) smp.onclick = async () => {
    const vid = $("#evVoice")?.value || st.project.voice, note = $("#evNote"), player = $("#evAudio");
    const firstSay = st.project.scenes.map(s => (s.say || "").trim()).find(Boolean) || (st.voices?.samples || {})[st.project.voiceLang || "vi"] || "";
    smp.disabled = true; if (note) note.textContent = "⏳ Đang đọc thử (lần đầu nạp model mất khoảng 15–30s, lần sau tức thì)…";
    try {
      const r = await api("/api/voices/sample", { voice: vid, text: firstSay, rate: $("#evRate")?.value || "+0%" });
      if (player) { player.src = r.url; player.hidden = false; player.play().catch(() => { }) }
      if (note) note.textContent = `✔ Mẫu giọng (${r.duration.toFixed(1)}s)`;
    } catch (e) { if (note) note.textContent = "⚠ " + e.message; fail(e) }
    finally { smp.disabled = false }
  };
}
async function uploadCloneVoice(file) {
  if (!file) return;
  const label = prompt("Đặt tên cho giọng nhân bản này (từ đoạn mẫu 3–10 giây):", file.name.replace(/\.[^.]+$/, ""));
  if (label === null) return;
  toast("⏳ Đang tách và đăng ký giọng nhân bản…", true);
  try {
    const res = await sendFile("/api/voices/clone", file, { "X-Voice-Name": encodeURIComponent(label.trim() || "Giọng của tôi") }, () => { });
    await loadEasyVoices(true);
    const lang = st.project?.voiceLang || "vi";
    const pick = res.voices && res.voices[lang];
    toast(`✔ Đã thêm giọng “${res.name}” (${res.duration}s)!`, true);
    if (pick && st.project) await edit({ action: "voice", voice: pick });
  } catch (e) { fail(e) }
}

/* ---------- xem kỹ video mẫu: lời + chữ của mẫu dưới từng cảnh ---------- */
let studyT;
const studyBusy = s => !!s && (s.state === "waiting" || s.state === "running");
function studyBox(s) {
  const btn = (act, label, extra = "") => `<button class="btn sm ${extra}" type="button" data-study="${act}">${label}</button>`;
  const prompt = btn("prompt", "📋 Chép prompt cho Claude / ChatGPT");
  if (studyBusy(s)) return `<div class="study"><b>⏳ Đang xem kỹ video mẫu…</b><p class="note">Đang nghe lời và đọc chữ, mất vài phút. Bạn cứ chỉnh video bình thường.</p></div>`;
  if (s.state === "done") {
    const typed = s.notes.filter(n => n.type).length;
    return `<div class="study"><b>✔ Đã xem kỹ video mẫu</b><p class="note">Dưới mỗi cảnh có lời và chữ của mẫu.${s.missing.length ? " Máy chưa đo được: " + esc(s.missing.join("; ")) + "." : ""}</p>
     <div class="row">${typed ? btn("match", `🪄 Ghép lại clip theo mẫu (${typed} cảnh)`, "pri") : ""}${prompt}${btn("folder", "📁 Phiếu và ảnh từng cảnh")}${s.needModel ? btn("download", "⬇ Tải bộ nghe lời (khoảng 500 MB)") : ""}</div></div>`;
  }
  return `<div class="study"><b>${s.state === "error" ? "⚠ Chưa xem được video mẫu" : "🔍 Muốn giống mẫu hơn?"}</b><p class="note">${s.state === "error" ? esc(s.msg) : "Cho app nghe lời và đọc chữ của mẫu, hoặc nhờ AI làm tiếp."}</p>
   <div class="row">${btn("start", s.state === "error" ? "Thử lại" : "🔍 Xem kỹ video mẫu", "pri")}${prompt}</div></div>`;
}
function refLine(i) {
  const n = st.project.study && st.project.study.notes[i];
  if (!n || (!n.speech && !n.text)) return "";
  return `<div class="ref"><b>Mẫu${n.label ? " · " + esc(n.label) : ""}:</b> ${n.speech ? "“" + esc(n.speech) + "”" : ""}${n.text ? ` <span>Chữ: ${esc(n.text)}</span>` : ""}</div>`;
}
function redrawStudy() {
  const box = $("#study"); if (!box || !st.project.study) return;
  box.innerHTML = studyBox(st.project.study);
  st.project.scenes.forEach(s => { const el = $("#ref" + s.i); if (el) el.innerHTML = refLine(s.i) });
}
function wireStudy() {
  const box = $("#study"); if (!box) return;
  box.onclick = async e => {
    const b = e.target.closest("[data-study]"); if (!b) return;
    const action = b.dataset.study, name = st.project.name;
    if (action === "match") { await edit({ action: "match" }); return }
    b.disabled = true;
    try {
      const r = await api("/api/easy/study", { name, action });
      if (action === "prompt") showPrompt(r.prompt, "Nhờ AI làm cho giống mẫu");
      else if (action !== "folder") { st.project.study = r; redrawStudy(); startStudyPoll() }
    } catch (er) { fail(er) } finally { b.disabled = false }
  };
}
function startStudyPoll() {
  clearTimeout(studyT);
  if (!st.project || !studyBusy(st.project.study)) return;
  const name = st.project.name;
  studyT = setTimeout(async () => {
    try {
      const r = await api("/api/easy/study?name=" + encodeURIComponent(name));
      if (!st.project || st.project.name !== name) return;
      st.project.study = r; redrawStudy();
      if (r.state === "done") toast("Đã xem xong video mẫu.", true);
    } catch (e) { }
    startStudyPoll();
  }, 5000);
}
function showPrompt(text, title) {
  modal(`<h3>${esc(title)}</h3><textarea class="prompt" id="promptText" readonly rows="12">${esc(text)}</textarea>
   <p class="note">Bấm “Chép”, rồi dán vào Claude (tab Code trong app Claude) hoặc Codex trên chính máy này. <a href="/huong-dan#ai" target="_blank" rel="noopener">Xem hướng dẫn</a></p>
   <div class="row"><button class="btn pri" id="copyPrompt" type="button">📋 Chép</button><button class="btn" id="cl" type="button">Đóng</button></div>`);
  $("#cl").onclick = closeModal;
  $("#copyPrompt").onclick = async () => {
    const area = $("#promptText");
    try { await navigator.clipboard.writeText(area.value) } catch (e) { area.select(); document.execCommand("copy") }
    toast("Đã chép. Dán vào Claude hoặc Codex.", true);
  };
}
function aiTag(s) {
  const a = s.ai; if (!a) return "";
  if (a.outputs.some(o => o.using)) return `<span class="aitag on">✔ Đang dùng cảnh AI</span>`;
  if (a.outputs.length) return `<span class="aitag got">✨ Có ${a.outputs.length} kết quả AI — bấm “Dựng lại bằng AI” để chọn</span>`;
  if (a.problem) return `<span class="aitag" style="background:var(--bad);color:#fff">⚠ Muse chưa tạo được — bấm “Dựng lại bằng AI” để thử lại</span>`;
  return `<span class="aitag wait">⏳ Đã gửi Muse, đang chờ…</span>`;
}
function sceneRow(s) {
  const ai = st.project.hasReference ? `<button class="btn sm ai" data-act="ai" data-i="${s.i}" type="button">✨ Dựng lại bằng AI</button>` : "";
  return `<div class="scene"><img src="${esc(s.thumb)}" alt=""><div><div class="t">Cảnh ${s.i + 1} · ${(s.b - s.a).toFixed(1)} giây <span id="at${s.i}">${aiTag(s)}</span></div><div id="ref${s.i}">${st.project.study ? refLine(s.i) : ""}</div>
   <input data-i="${s.i}" maxlength="140" placeholder="Chữ hiện trên video (có thể để trống)" value="${esc(s.text)}">
   <input class="sayinp" data-say="${s.i}" maxlength="320" placeholder="🎙 Lời đọc AI cảnh này (gõ để tự bật giọng đọc)" value="${esc(s.say || "")}">
   <div class="row"><button class="btn sm" data-act="swap" data-i="${s.i}" type="button">🔀 Đổi clip</button><button class="btn sm" data-act="pick" data-i="${s.i}" type="button">Chọn clip…</button>${s.b - s.a >= 1 ? `<button class="btn sm" data-act="split" data-i="${s.i}" type="button">✂ Tách cảnh</button>` : ""}${ai}</div></div></div>`;
}
/* Mẫu chuyển cảnh mềm (mờ dần, đổi cỡ cảnh) máy không tự thấy: người dùng tách tay để mỗi nhịp có 1 ảnh + 1 video riêng. */
function splitScene(i) {
  const s = st.project.scenes[i], t = $("#pv") ? $("#pv").currentTime : 0;
  const at = t > s.a + 0.5 && t < s.b - 0.5 ? t : (s.a + s.b) / 2;
  modal(`<h3>✂ Tách cảnh ${i + 1} (${s.a.toFixed(2)} → ${s.b.toFixed(2)} giây)</h3>
   <p class="note">Gõ giây muốn tách (tính theo video). Mẹo: dừng trình phát đúng chỗ đổi hình rồi bấm lại “Tách cảnh”, số sẽ tự điền.</p>
   <input id="splitAt" class="search" type="number" step="0.1" min="${(s.a + 0.5).toFixed(2)}" max="${(s.b - 0.5).toFixed(2)}" value="${at.toFixed(2)}">
   <p class="note">Flow AI đã viết theo số cảnh cũ sẽ được cất đi, cần tạo lại.</p>
   <div class="row"><button class="btn pri" id="splitGo" type="button">✂ Tách</button><button class="btn" id="cl" type="button">Đóng</button></div>`);
  $("#cl").onclick = closeModal;
  $("#splitGo").onclick = () => { const v = +$("#splitAt").value; closeModal(); edit({ action: "split", slot: i, at: v }) };
}

/* ---------- AI Đạo diễn: tạo lại cảnh bằng AI (Muse) ---------- */
let aiT = null;
function stopAi() { clearInterval(aiT); aiT = null }
function aiPending() { return st.project && st.project.scenes.some(s => s.ai && !s.ai.finished) }
function startAiPoll() {   // every 5 s while some scene waits for Muse; only the small status tags are redrawn (the player keeps playing)
  stopAi(); if (!aiPending()) return;
  aiT = setInterval(async () => {
    if (!st.project) return stopAi();
    try {
      const v = await api("/api/easy/ai?name=" + encodeURIComponent(st.project.name));
      if (!st.project || v.name !== st.project.name) return;
      st.project.scenes = v.scenes; st.project.aiMode = v.aiMode;
      st.project.scenes.forEach(s => { const el = $("#at" + s.i); if (el) el.innerHTML = aiTag(s) });
      if (!aiPending()) stopAi();
    } catch (e) { }
  }, 5000);
}
/* Cả hộp thoại nằm ở studio-ai-scene.js; ở đây chỉ nối dự án đang mở vào. */
function aiDirector(idxs) {
  const name = st.project.name, product = st.product, mine = () => st.project && st.project.name === name;
  StudioAI.open({
    project: name, product, scenes: idxs,
    async onJobs() {
      if (!mine()) return;
      const v = await api("/api/easy/ai?name=" + encodeURIComponent(name));
      if (!mine()) return;
      st.project.scenes = v.scenes; v.scenes.forEach(s => { const el = $("#at" + s.i); if (el) el.innerHTML = aiTag(s) }); startAiPoll();
    },
    async apply(scene, output) { const v = await api("/api/easy/ai-use", { product, name, slot: scene.i, output }); if (mine()) st.project = v },
    applied() {
      if (!mine()) return toast("Đã gắn video AI vào dự án.", true);
      st.finalFile = null; stopAi(); drawResult(); drawFinal(); renderSoon(); toast("Đã dùng video AI. Đang dựng lại bản xem thử…", true);
    },
    setup() { location.href = "/pro#muse" }
  });
}
function pickOne(i) {
  cp.sel = []; cp.q = ""; cp.cat = ""; cp.kind = "";
  modal(`<h3>Chọn clip cho cảnh ${i + 1}</h3><div id="pk1"></div><div class="row" style="margin-top:14px"><button class="btn" id="cl" type="button">Đóng</button></div>`);
  $("#cl").onclick = closeModal;
  clipPanel($("#pk1"), it => edit({ action: "clip", slot: i, clip: it.id }));
}
async function edit(body) {
  if (!st.project) return;
  try {
    st.project = await api("/api/easy/edit", { name: st.project.name, ...body });
    st.finalFile = null; drawResult(); drawFinal(); renderSoon();
  } catch (e) { fail(e) }
}

/* ---------- player + rendering ---------- */
function setPlayer(url) { const v = $("#pv"); if (v) { v.src = url; v.load() } }
function overlay(html) { const o = $("#ov"); if (!o) return; o.hidden = !html; o.innerHTML = html || "" }
let soonT;
function renderSoon() { overlay(`<div><div class="spin"></div>Đang dựng lại…</div>`); clearTimeout(soonT); soonT = setTimeout(renderPreview, 1200) }
async function runJob(quality, label) {
  const r = await api("/api/easy/render", { name: st.project.name, quality, ui: true });
  st.job = r.job;
  for (; ;) {
    await new Promise(ok => setTimeout(ok, 1000));
    if (!st.project || st.job !== r.job) return null;
    const j = await fetch("/api/job?id=" + r.job).then(x => x.json());
    if (label) label(j);
    if (j.status === "done") return j;
    if (j.status === "error") throw new Error("Dựng không được: " + (j.msg || "lỗi không rõ"));
  }
}
async function renderPreview() {
  if (st.rendering) { st.again = true; return }
  st.rendering = true;
  try {
    do {
      st.again = false; overlay(`<div><div class="spin"></div>Đang dựng bản xem thử…<div class="bar"><i id="pb"></i></div></div>`);
      let j;
      for (let tries = 0; tries < 20; tries++) {
        try { j = await runJob("preview", j2 => { const b = $("#pb"); if (b) b.style.width = (j2.pct || 5) + "%" }); break }
        catch (e) { if (e.status === 409 && /đang làm|đang render/i.test(e.message)) { await new Promise(ok => setTimeout(ok, 2500)); continue } throw e }
      }
      if (j && !st.again) { setPlayer(j.url); overlay(""); $("#pv") && $("#pv").play().catch(() => { }) }
    } while (st.again);
  } catch (e) { overlay(`<div>Dựng không được.<br><span class="note">${esc(e.message)}</span></div>`); fail(e) }
  finally { st.rendering = false }
}
async function renderFinal() {
  const btn = $("#fin"); btn.disabled = true; const box = $("#finBox");
  box.innerHTML = `Đang xuất video 1080p… <span id="fp">0%</span>`;
  try {
    let j;
    for (let tries = 0; tries < 60; tries++) {
      try { j = await runJob("final", j2 => { const f = $("#fp"); if (f) f.textContent = (j2.pct || 0) + "%" }); break }
      catch (e) { if (e.status === 409 && /đang làm|đang render/i.test(e.message)) { await new Promise(ok => setTimeout(ok, 2500)); continue } throw e }
    }
    if (j) { st.finalFile = { url: j.url, name: j.url.split("/").pop(), check: j.textCheck }; drawFinal(); toast("Xuất xong! Bấm Tải về.", true) }
  } catch (e) { box.textContent = ""; fail(e) }
  finally { const b = $("#fin"); if (b) b.disabled = false }
}
function drawFinal() {
  const box = $("#finBox"); if (!box) return;
  const f = st.finalFile;
  box.innerHTML = f ? `<div class="row"><a class="btn ok" href="${esc(f.url)}" download="${esc(f.name)}">⬇ Tải về (1080p)</a><button class="btn sm" id="of" type="button">Mở thư mục</button></div>${checkBox(f.check)}` : `<span class="note">Ưng rồi thì bấm “Xuất video đẹp”. Bản xem thử ở trên chỉ để xem nhanh.</span>`;
  const of = $("#of"); if (of) of.onclick = () => api("/api/easy/folder", {}).catch(fail);
}
function checkBox(c) {
  if (!c || !c.blocks || !c.blocks.length) return "";
  const bad = c.issues.filter(i => i.level === "lỗi").length, rows = [...c.issues, ...c.fixed.map(i => ({ ...i, level: "đã sửa" }))];
  return `<div class="note" style="margin-top:10px;text-align:left">${bad ? "⚠" : "✔"} <b>${esc(c.summary)}</b>${c.sheet ? ` · <a href="${esc(c.sheet)}" target="_blank" rel="noopener">Xem phiếu soi chữ</a>` : ""}` +
    (rows.length ? `<details${bad ? " open" : ""}><summary>Chi tiết</summary>${rows.map(i => `<div>${esc(i.level)} · cảnh ${i.scene}${i.text ? " «" + esc(i.text) + "»" : ""}: ${esc(i.note)}</div>`).join("")}</details>` : "") + `</div>`;
}
function stopPolling() { clearTimeout(soonT); clearTimeout(studyT); clearTimeout(voicePollT); st.job = null; st.again = false; stopAi() }

/* ---------- my videos ---------- */
const fIcon = f => !f ? "📁" : f.toLowerCase() === "organic" ? "🌱" : "📁";
async function myVideos(activeFolder) {
  if (typeof activeFolder !== "string") activeFolder = st.videoFolder ?? "__all__";
  st.videoFolder = activeFolder;
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Video đã làm</h1><div class="empty">Đang tải…</div>`;
  $("#bk").onclick = home;
  let list, fres;
  try {
    [list, fres] = await Promise.all([
      api("/api/easy/projects"),
      fetch("/api/project-folders?product=" + encodeURIComponent(st.product), { cache: "no-store" }).then(r => r.json()).catch(() => ({ folders: [] })),
    ]);
  } catch (e) { fail(e); return }
  const folders = Array.isArray(fres?.folders) ? fres.folders : [];
  if (activeFolder !== "__all__" && activeFolder !== "" && !folders.some(f => f.toLowerCase() === activeFolder.toLowerCase())) {
    activeFolder = st.videoFolder = "__all__";
  }
  const rootCount = list.filter(p => !p.folder).length;
  const countOf = f => list.filter(p => (p.folder || "").toLowerCase() === f.toLowerCase()).length;
  const shown = list.filter(p => {
    if (activeFolder === "__all__") return true;
    const pf = (p.folder || "").toLowerCase();
    return activeFolder === "" ? pf === "" : pf === activeFolder.toLowerCase();
  });
  const folderBar = `<div class="chips" id="vidFolders" aria-label="Thư mục video">
    <button type="button" class="chip ${activeFolder === "__all__" ? "on" : ""}" data-vf="__all__">📂 Tất cả (${list.length})</button>
    <button type="button" class="chip ${activeFolder === "" ? "on" : ""}" data-vf="">📁 Chung / Ads (${rootCount})</button>
    ${folders.map(f => `<button type="button" class="chip ${activeFolder.toLowerCase() === f.toLowerCase() ? "on" : ""}" data-vf="${esc(f)}">${fIcon(f)} ${esc(f)} (${countOf(f)})</button>`).join("")}
    <button type="button" class="chip fadd" id="vidNewFolder">➕ Thư mục mới</button>
  </div>`;
  const folderOpts = cur => `<option value="">📁 Chung / Ads</option>` +
    folders.map(f => `<option value="${esc(f)}"${(cur || "").toLowerCase() === f.toLowerCase() ? " selected" : ""}>${fIcon(f)} ${esc(f)}</option>`).join("") +
    `<option value="__new__">➕ Thư mục mới…</option>`;
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Video đã làm</h1><p class="sub">${list.length ? "Chọn thư mục hoặc bấm “Mở” để xem và sửa tiếp." : ""}</p>${folderBar}` +
    (shown.length ? `<div class="list">${shown.map(p => `<div class="item">${p.latest ? `<video muted preload="metadata" src="${esc(p.latest.url)}#t=0.3"></video>` : '<div class="ph"></div>'}
      <div><b>${esc(niceName(p.name))}${p.folder ? ` <span class="ftag">${fIcon(p.folder)} ${esc(p.folder)}</span>` : ""}</b><span class="note">${p.scenes} cảnh · ${p.duration} giây${p.latest && p.latest.kind === "final" ? " · đã xuất 1080p" : ""}</span></div>
      <div class="row"><select class="fpick" data-fp="${esc(p.name)}" aria-label="Thư mục">${folderOpts(p.folder)}</select><button class="btn sm pri" data-o="${esc(p.name)}" type="button">Mở</button><button class="btn sm" data-pkg="${esc(p.name)}" type="button" title="Xuất file nguồn .hvproj giữ đủ layer để gửi máy khác">📦 .hvproj</button>${p.latest ? `<a class="btn sm" href="${esc(p.latest.url)}" download="${esc(p.latest.name)}">Tải về</a>` : ""}<button class="btn sm" data-d="${esc(p.name)}" type="button">Xóa</button></div></div>`).join("")}</div>` : '<div class="empty">Chưa có video nào trong thư mục này.</div>');
  $("#bk").onclick = home;
  app.onclick = async e => {
    const vf = e.target.closest("[data-vf]");
    if (vf) return myVideos(vf.dataset.vf);
    if (e.target.closest("#vidNewFolder")) {
      const raw = prompt("Tên thư mục mới (ví dụ: Organic, TikTok, Test):", "Organic");
      if (!raw || !raw.trim()) return;
      try {
        const r = await api("/api/project-manager/folder/create", { product: st.product, folder: raw.trim() });
        toast(`Đã tạo thư mục “${r.folder}”.`, true);
        return myVideos(r.folder);
      } catch (er) { return fail(er) }
    }
    const o = e.target.closest("[data-o]"), d = e.target.closest("[data-d]"), pkgBtn = e.target.closest("[data-pkg]");
    if (o) openProject(o.dataset.o, false);
    if (pkgBtn) exportHvprojEasy(pkgBtn.dataset.pkg, pkgBtn);
    if (d && confirm("Xóa video này? (có thể khôi phục trong bản Nâng cao)")) { try { await api("/api/easy/delete", { name: d.dataset.d }); myVideos(activeFolder) } catch (er) { fail(er) } }
  };
  app.onchange = async e => {
    const sel = e.target.closest("select[data-fp]");
    if (!sel) return;
    const name = sel.dataset.fp;
    let dest = sel.value;
    if (dest === "__new__") {
      const raw = prompt("Tên thư mục mới (ví dụ: Organic, TikTok, Test):", "Organic");
      if (!raw || !raw.trim()) return myVideos(activeFolder);
      dest = raw.trim();
    }
    try {
      const r = await api("/api/project-manager/folder", { name, folder: dest });
      toast(r.folder ? `Đã chuyển vào thư mục ${r.folder}.` : "Đã chuyển về Chung / Ads.", true);
      myVideos(activeFolder);
    } catch (er) { fail(er); myVideos(activeFolder) }
  };
}

/* ---------- modal ---------- */
function modal(html) { const m = $("#modal"); m.innerHTML = `<div class="sheet">${html}</div>`; m.hidden = false; m.onclick = e => { if (e.target === m) closeModal() } }
function closeModal() { const m = $("#modal"); m.hidden = true; m.innerHTML = ""; if (st.project) startAiPoll(); else stopAi() }
document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal() });

/* ---------- thư mục làm việc ---------- */
function showWs(path) { if (path) $("#wsBtn").title = "Đổi thư mục chứa video/ảnh. Đang dùng: " + path }
async function wsOpen() {
  modal(`<h3>Thư mục làm việc</h3><div class="row" style="margin-bottom:14px"><button class="btn pri" type="button" id="wsNew">✨ Thiết lập thư mục mới</button><span id="wsUndoBox"></span></div>
  <p class="note">Hoặc đổi sang thư mục đã sắp sẵn trên máy:</p><div id="wsList"><div class="empty">Đang tìm các kho trên máy…</div></div>
  <div class="row" style="margin-top:14px"><button class="btn sm" type="button" id="wsScan">↻ Quét lại</button><button class="btn sm" type="button" id="wsClose">Đóng</button></div>`);
  $("#wsClose").onclick = closeModal; $("#wsScan").onclick = wsOpen; $("#wsNew").onclick = () => setupScreen();
  api("/api/easy/setup").then(s => {
    const box = $("#wsUndoBox"); if (!box || !s.undo) return;
    box.innerHTML = `<button class="btn sm" type="button" id="wsUndo">↩ Hoàn tác lần chuyển file</button>`;
    $("#wsUndo").onclick = () => { if (confirm("Trả các file vừa chuyển về chỗ cũ?")) restartAfter("/api/easy/setup/undo", {}, "Đang trả file về chỗ cũ…") };
  }).catch(() => { });
  try {
    const d = await api("/api/easy/workspaces"); showWs(d.current);
    const host = $("#wsList"); if (!host) return;
    host.innerHTML = d.items.length ? d.items.map((w, i) => {
      const prods = w.products.filter(p => p.videos + p.images > 0).map(p => `<span class="tag ok">${esc(p.label)} ✓ ${p.approx ? "có tư liệu" : p.videos + " video" + (p.images ? " · " + p.images + " ảnh" : "")}</span>`).join("");
      return `<div class="ws ${w.current ? "cur" : ""} ${w.best ? "best" : ""}"><div><b>${esc(w.path)}</b>${w.best ? '<span class="tag rec">⭐ Nên dùng (nhiều tư liệu nhất)</span>' : ""}${w.current ? '<span class="tag ok">Đang dùng</span>' : ""}${w.small ? '<span class="tag warn">ít dữ liệu</span>' : ""}${prods}</div>
      ${w.current ? "" : `<button class="btn sm ok" type="button" data-i="${i}">Dùng kho này</button>`}</div>`;
    }).join("") : `<div class="empty">Chưa thấy thư mục nào đã sắp sẵn. Bấm “Thiết lập thư mục mới”.</div>`;
    host.onclick = e => { const b = e.target.closest("button[data-i]"); if (b) wsUse(d.items[+b.dataset.i].path) };
  } catch (e) { const h = $("#wsList"); if (h) h.innerHTML = `<div class="empty">${esc(e.message)}</div>` }
}
const wsUse = path => restartAfter("/api/easy/workspace", { path }, "Đang chuyển thư mục…");
async function restartAfter(url, body, title) {
  modal(`<h3>${esc(title)}</h3><div class="empty"><div class="spin"></div>Studio khởi động lại, đợi vài giây.</div>`);
  try { await api(url, body) } catch (e) { closeModal(); return fail(e) }
  lsSet("setupLater", ""); lsSet("studioProduct", "");
  const t0 = Date.now(); let down = false;
  const wait = async () => {   // the server goes away and comes back: reload as soon as it answers again
    try {
      const r = await fetch("/api/agent", { cache: "no-store" });
      if (r.ok && (down || Date.now() - t0 > 6000)) return location.reload();
    } catch (e) { down = true }
    if (Date.now() - t0 > 60000) { closeModal(); return toast("Studio chưa mở lại. Hãy mở lại ứng dụng.") }
    setTimeout(wait, 700);
  };
  setTimeout(wait, 900);
}
$("#wsBtn").onclick = wsOpen;

/* ---------- đổi giao diện (đủ 10 mẫu chung khóa cs_theme với bản Nâng cao) ---------- */
const EASY_THEMES = [
  { group: "Studio / Pro" },
  { id: "midnight", name: "🌌 Obsidian Violet", sw: "linear-gradient(135deg,#8b5cf6,#06b6d4)" },
  { id: "graphite", name: "🍃 Emerald Carbon",  sw: "linear-gradient(135deg,#10b981,#06b6d4)" },
  { id: "light",    name: "☀️ Studio Pearl",    sw: "linear-gradient(135deg,#f4f6fc,#7c3aed)" },
  { id: "ember",    name: "🔥 Sunset Gold",     sw: "linear-gradient(135deg,#ff5e2b,#f59e0b)" },
  { id: "aurora",   name: "✨ Aurora Glass",    sw: "linear-gradient(135deg,#a855f7,#22d3ee)" },
  { id: "nord",     name: "❄️ Arctic Cyber",    sw: "linear-gradient(135deg,#38bdf8,#6366f1)" },
  { id: "rosepine", name: "🍷 Velvet Noir",     sw: "linear-gradient(135deg,#f43f5e,#f59e0b)" },
  { group: "Dành riêng cho nữ" },
  { id: "lavender", name: "🦋 Oải Hương Mơ",    sw: "linear-gradient(135deg,#c4b5fd,#ec4899)" },
  { id: "candy",    name: "🎀 Hồng Kẹo",        sw: "linear-gradient(135deg,#ff9ec2,#d8397c)" },
  { id: "lotus",    name: "🌸 Bông Sen",        sw: "linear-gradient(135deg,#f7a9c4,#2f7f5d)" },
];
const themePop = document.createElement("div");
themePop.className = "theme-pop";
themePop.hidden = true;
document.body.appendChild(themePop);
function currentEasyTheme() {
  const t = document.documentElement.dataset.theme || "aurora";
  return t === "latte" ? "lavender" : t;
}
function applyEasyTheme(id, label) {
  document.documentElement.dataset.theme = id;
  try { localStorage.setItem("cs_theme", id); } catch (e) {}
  themePop.hidden = true;
  toast("Giao diện: " + label, true);
}
function renderThemePop() {
  const cur = currentEasyTheme();
  themePop.innerHTML = "";
  for (const item of EASY_THEMES) {
    if (item.group) {
      const g = document.createElement("div");
      g.className = "tp-grp";
      g.textContent = item.group;
      themePop.appendChild(g);
      continue;
    }
    const b = document.createElement("button");
    b.type = "button";
    if (item.id === cur) b.className = "on";
    b.innerHTML = `<i class="tp-sw" style="background:${item.sw}"></i><span>${item.name}</span>${item.id === cur ? '<span class="tp-chk">✓</span>' : ""}`;
    b.onclick = () => applyEasyTheme(item.id, item.name);
    themePop.appendChild(b);
  }
}
$("#lookBtn").onclick = e => {
  e.stopPropagation();
  if (!themePop.hidden) { themePop.hidden = true; return; }
  renderThemePop();
  themePop.hidden = false;
  const r = $("#lookBtn").getBoundingClientRect();
  const pw = themePop.offsetWidth || 256;
  themePop.style.top = Math.min(window.innerHeight - themePop.offsetHeight - 12, r.bottom + 8) + "px";
  themePop.style.left = Math.max(10, Math.min(window.innerWidth - pw - 10, r.right - pw)) + "px";
};
document.addEventListener("click", e => {
  if (!themePop.hidden && !themePop.contains(e.target) && e.target !== $("#lookBtn")) themePop.hidden = true;
});
document.addEventListener("keydown", e => { if (e.key === "Escape") themePop.hidden = true; });

/* ---------- thiết lập: kết nối AI -> chọn thư mục -> AI sắp xếp (app tự chạy hoặc dán prompt) -> xem lại -> áp dụng ---------- */
const cleanPath = p => String(p || "").trim().replace(/^"|"$/g, "");
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
let agentList = [];
const chosenAgent = () => { const ready = agentList.filter(a => a.state === "ready"), saved = lsGet("studioAiAgent"); return ready.find(a => a.id === saved) || ready[0] };
async function loadAgents(fresh) {
  try { agentList = (await api("/api/easy/setup?agents=1" + (fresh ? "&fresh=1" : ""))).agents } catch (e) { const h = $("#swAgents"); if (h) h.textContent = "Không kiểm tra được AI trên máy."; return }
  drawAgents();
}
function drawAgents() {
  const host = $("#swAgents"); if (!host) return;
  const pick = chosenAgent()?.id;
  host.innerHTML = agentList.map(a => {
    const on = a.id === pick;
    const buttons = a.state === "ready" ? (on ? "" : `<button class="btn sm" type="button" data-use="${a.id}">Dùng AI này</button>`) + (a.id === "antigravity" ? `<button class="btn sm" type="button" data-connect="${a.id}">Đăng nhập</button>` : "")
      : a.state === "login" ? `<button class="btn sm pri" type="button" data-connect="${a.id}">Kết nối</button>`
        : (a.app_get ? `<a class="btn sm pri" href="${esc(a.app_get)}" target="_blank" rel="noopener" data-getapp="${a.id}">Cài app ${esc(a.app_name)}</a>` : "")
          + (a.install ? `<button class="btn sm pri" type="button" data-connect="${a.id}" data-install="1">Cài tự động</button>` : "");
    const ready = "✓ Đã kết nối" + (a.app ? " qua app" : "") + (on ? ", đang dùng" : "");
    return `<div class="agentcard ${a.state} ${on ? "on" : ""}"><b>${esc(a.label)}</b><span class="note">${a.state === "ready" ? ready : esc(a.hint)}</span><div class="row">${buttons}</div></div>`;
  }).join("");
  host.onclick = async e => {
    const use = e.target.closest("[data-use]"), con = e.target.closest("[data-connect]"), get = e.target.closest("[data-getapp]");
    if (get) watchApp(get.dataset.getapp, () => host.isConnected, drawAgents);
    if (use) { lsSet("studioAiAgent", use.dataset.use); drawAgents() }
    if (con) connectAgent(con.dataset.connect, () => host.isConnected, drawAgents, !!con.dataset.install);
  };
  drawWays();
}
/* Mở cửa sổ đăng nhập (hoặc cài rồi đăng nhập) của AI đó, rồi tự hỏi lại tới khi nhận. */
async function connectAgent(id, alive, changed, install) {
  try { await api("/api/easy/setup/connect", { agent: id, install: !!install }) } catch (e) { return fail(e) }
  toast(install ? "Đang cài trong cửa sổ vừa mở. Cài xong thì đăng nhập, tool tự nhận." : "Đăng nhập trong cửa sổ vừa mở. Xong tool tự nhận.", true);
  for (let k = 0; k < 200 && alive(); k++) {
    await sleep(3000);
    let list; try { list = (await api("/api/easy/setup?agents=1&fresh=1")).agents } catch (e) { continue }
    if (list.some(a => a.id === id && a.state === "ready")) { agentList = list; lsSet("studioAiAgent", id); if (alive()) changed(); return }
  }
}
/* Người dùng đang tự cài app: hỏi lại, thấy AI đó đổi trạng thái thì vẽ lại. */
async function watchApp(id, alive, changed) {
  toast("Đang tải bộ cài. Mở file vừa tải để cài, rồi đăng nhập trong app.", true);
  const look = list => { const a = list.find(x => x.id === id) || {}; return a.state + a.hint };
  let last = look(agentList);
  for (let k = 0; k < 120 && alive(); k++) {
    await sleep(5000);
    let list; try { list = (await api("/api/easy/setup?agents=1&fresh=1")).agents } catch (e) { continue }
    if (look(list) === last || !alive()) continue;
    last = look(list); agentList = list; changed();
    if (list.some(a => a.id === id && a.state === "ready")) { lsSet("studioAiAgent", id); return changed() }
  }
}
function drawWays() {
  const b = $("#swAi"); if (!b) return;
  const a = chosenAgent();
  b.disabled = !a; $("#swAutoNote").textContent = a ? `Studio tự gọi ${a.label}, bạn chỉ đợi.` : "Cần kết nối 1 AI ở bước 1.";
}
function setupScreen(path) {
  stopPolling(); closeModal(); st.project = null; app.onclick = null;
  app.innerHTML = `<button class="back" type="button" id="bk">← ${st.setupNeeded ? "Để sau" : "Quay lại"}</button><h1>Thiết lập thư mục làm việc</h1>
   <h2>1. Kết nối AI</h2><p class="note" style="margin-bottom:8px">AI dùng tài khoản của bạn để xem và sắp xếp tư liệu. Máy đã có app ChatGPT (có Codex) hoặc app Claude thì Studio tự nhận.</p>
   <div class="agents" id="swAgents"><span class="note">Đang kiểm tra AI trên máy…</span></div>
   <div class="row" style="margin-top:8px"><button class="btn sm" type="button" id="swCheck">↻ Kiểm tra lại</button></div>
   <h2>2. Chọn thư mục chứa video / ảnh</h2><p class="note" style="margin-bottom:8px">Thư mục (hoặc ổ đĩa) này cũng là nơi làm việc của tool.</p>
   <div class="row"><button class="btn pri" type="button" id="swPick">📂 Chọn thư mục…</button><input class="search" id="swPath" placeholder="Hoặc dán đường dẫn vào đây" style="flex:1"><button class="btn" type="button" id="swSee">Xem</button></div>
   <div id="swBody">${st.setupNeeded && st.root ? `<p class="note" style="margin-top:14px">Chưa có file nào? <button class="btn sm" type="button" id="swDefault">Dùng thư mục mặc định của app</button></p>` : ""}</div>`;
  $("#bk").onclick = () => { if (st.setupNeeded) lsSet("setupLater", "1"); home() };
  const see = p => { p = cleanPath(p); if (!p) return toast("Hãy chọn hoặc dán đường dẫn thư mục."); $("#swPath").value = p; setupInspect(p) };
  $("#swSee").onclick = () => see($("#swPath").value);
  $("#swPath").onkeydown = e => { if (e.key === "Enter") see(e.target.value) };
  $("#swPick").onclick = async () => {
    const b = $("#swPick"); b.disabled = true; b.textContent = "Đang mở chọn thư mục…";
    try {
      const picked = typeof window.openFolderPicker === "function"
        ? await window.openFolderPicker({ initial: $("#swPath").value || "", title: "📁 Chọn thư mục chứa video / ảnh" })
        : (await api("/api/easy/pick-folder", { initial: "" })).path;
      if (picked) see(picked);
    } catch (e) { fail(e) }
    b.disabled = false; b.textContent = "📂 Chọn thư mục…";
  };
  const d = $("#swDefault"); if (d) d.onclick = () => see(st.root);
  $("#swCheck").onclick = () => { $("#swAgents").innerHTML = '<span class="note">Đang kiểm tra…</span>'; loadAgents(true) };
  loadAgents(true);
  if (path) see(path);
}
async function setupInspect(path) {
  const host = $("#swBody");
  host.innerHTML = `<div class="empty" style="margin-top:16px"><div class="spin"></div>Đang xem thư mục…</div>`;
  let r;
  try { r = await api("/api/easy/setup/inspect", { path }) }
  catch (e) { host.innerHTML = ""; return fail(e) }
  if (!host.isConnected) return;
  const media = r.videos + r.images;
  const names = label => `<p class="note" style="margin:14px 0 6px">${label}</p><textarea class="search" id="swNames" rows="2" placeholder="Mỗi dòng 1 tên sản phẩm"></textarea>`;
  let html = "";
  if (r.pending) html += `<div class="aibox rec"><b>${r.pending === "answered" ? "✔ AI đã trả lời cho thư mục này." : "Thư mục này đang đợi AI trả lời."}</b><div class="row" style="margin-top:10px"><button class="btn ok" type="button" id="swResume">${r.pending === "answered" ? "Xem kết quả" : "Mở lại prompt"}</button></div></div>`;
  if (r.ready.length) html += `<div class="aibox rec"><b>✔ Thư mục này đã sắp sẵn:</b> ${r.ready.map(esc).join(", ")}<div class="row" style="margin-top:10px"><button class="btn ok" type="button" id="swUse">Dùng luôn</button></div></div>`;
  if (media) html += `<div class="aibox"><b>${r.ready.length ? "Hoặc chia lại từ đầu. " : ""}Thấy ${r.truncated ? "hơn " : ""}${r.videos} video, ${r.images} ảnh trong ${r.folders} thư mục.</b>
     ${names("Tên sản phẩm (để trống thì AI tự đoán)")}
     <h2>3. Cho AI phân tích và sắp xếp</h2>
     <div class="ways"><div class="way"><b>📋 Dán prompt vào AI</b><span class="note">Dán vào cửa sổ Claude / Codex / Antigravity bạn đang mở. Xong là kết quả tự hiện ở đây.</span><button class="btn pri" type="button" id="swPrompt">Lấy prompt</button></div>
     <div class="way"><b>✨ App tự làm</b><span class="note" id="swAutoNote"></span><button class="btn pri" type="button" id="swAi">Chạy ngay</button></div></div>
     <p class="note" style="margin:10px 0">AI xem tên file và vài khung hình. File chưa bị đụng tới: bạn xem lại rồi mới áp dụng.</p>
     <button class="btn sm" type="button" id="swPlain">Không dùng AI: chia theo tên thư mục</button></div>`;
  else if (!r.ready.length) html += `<div class="aibox"><b>Thư mục này chưa có video hay ảnh.</b>${names("Gõ tên sản phẩm, tool tạo sẵn các ngăn để bạn thả file vào")}
     <div class="row" style="margin-top:12px"><button class="btn pri" type="button" id="swMake">Tạo ngăn cho sản phẩm</button></div></div>`;
  host.innerHTML = html;
  drawWays();
  const typed = () => ($("#swNames")?.value || "").split(/[\n,;]+/).map(x => x.trim()).filter(Boolean);
  const on = (id, fn) => { const el = $(id); if (el) el.onclick = fn };
  const start = (url, body) => followTask(url, { path: r.path, names: typed(), ...body }, r.path);
  on("#swUse", () => wsUse(r.path));
  on("#swResume", () => start("/api/easy/setup/pack", { resume: true }));
  on("#swPrompt", () => start("/api/easy/setup/pack", {}));
  on("#swAi", () => start("/api/easy/setup/analyze", { agent: chosenAgent()?.id || "" }));
  on("#swPlain", () => start("/api/easy/setup/analyze", { agent: "" }));
  on("#swMake", () => { const n = typed(); if (!n.length) return toast("Gõ ít nhất một tên sản phẩm."); restartAfter("/api/easy/setup/create", { path: r.path, names: n }, "Đang tạo thư mục…") });
}
async function copyText(el) {
  try { await navigator.clipboard.writeText(el.value) }
  catch (e) { el.select(); if (!document.execCommand("copy")) return toast("Bôi đen ô prompt rồi nhấn Ctrl+C.") }
  toast("Đã copy. Dán vào AI của bạn.", true);
}
async function followTask(url, body, path) {
  const host = $("#swBody");
  let task;
  try { task = (await api(url, body)).task } catch (e) { return fail(e) }
  host.innerHTML = `<div class="empty" id="swProg" style="margin-top:16px"><div class="spin"></div><b id="swMsg">Đang bắt đầu…</b><p class="note" id="swSec">Ổ nhiều file thì vài phút. Đừng đóng trang.</p></div>`;
  let box = $("#swProg"), waiting = false;
  while (box.isConnected) {
    await sleep(waiting ? 2500 : 1200);
    let s;
    try { s = await api("/api/easy/setup/status?task=" + task) } catch (e) { if (e.status) { host.innerHTML = ""; return fail(e) } continue }
    if (!box.isConnected) return;
    if (s.state === "done") return setupReview(s.result, task);
    if (s.state === "error") { host.innerHTML = `<div class="empty" style="margin-top:16px">${esc(s.message)}<div class="row" style="justify-content:center;margin-top:12px"><button class="btn sm pri" type="button" id="swAgain">Thử lại</button></div></div>`; $("#swAgain").onclick = () => setupInspect(path); return }
    if (s.state === "waiting" && !waiting) {
      waiting = true;
      host.innerHTML = `<div class="aibox rec" id="swWait"><b>3. Dán prompt này vào AI của bạn</b>
        <textarea class="search swprompt" id="swText" readonly rows="9"></textarea>
        <div class="row" style="margin-top:10px"><button class="btn pri" type="button" id="swCopy">📋 Copy prompt</button><button class="btn sm" type="button" id="swOther">← Cách khác</button></div>
        <p class="note" style="margin-top:12px"><span class="spin small"></span> <span id="swMsg"></span></p></div>`;
      box = $("#swWait");
      $("#swText").value = s.prompt;
      $("#swCopy").onclick = () => copyText($("#swText"));
      $("#swOther").onclick = () => setupInspect(path);
    }
    $("#swMsg").textContent = s.message;
    const sec = $("#swSec"); if (sec) sec.textContent = `${mmss(s.seconds)} · Ổ nhiều file thì vài phút. Đừng đóng trang.`;
  }
}
function setupReview(r, task) {
  const opt = (value, label, chosen) => `<option value="${esc(value)}" ${value === chosen ? "selected" : ""}>${esc(label)}</option>`;
  const productOptions = chosen => opt("", "— chưa chọn sản phẩm —", chosen) + r.products.map(p => opt(p.key, p.name, chosen)).join("");
  const categoryOptions = chosen => Object.entries(r.categories).map(([k, v]) => opt(k, v, chosen)).join("");
  app.innerHTML = `<button class="back" type="button" id="bk">← Chọn lại</button><h1>Xem lại cách chia</h1><p class="sub">${esc(r.summary || "")}</p>
   ${r.truncated ? '<p class="note">⚠ Thư mục quá nhiều file nên mới xem một phần.</p>' : ""}
   <h2>Sản phẩm</h2><div class="row" id="swProducts">${r.products.map(p => `<input class="search" style="max-width:280px" data-key="${p.key}" value="${esc(p.name)}" maxlength="60">`).join("")}</div>
   <h2>Từng mục (${r.rows.length})</h2><p class="note" id="swLeft"></p>
   <div class="swrows">${r.rows.map(x => `<div class="swrow" data-n="${x.n}">${x.thumb ? `<img src="${x.thumb}" alt="">` : '<div class="ph"></div>'}<div><b>${esc(x.path)}</b><span class="note">${x.kind === "dir" ? `cả thư mục · ${x.count} file` : "1 file"}</span></div>
     <select data-f="product">${productOptions(x.product)}</select><select data-f="category">${categoryOptions(x.category)}</select></div>`).join("")}</div>
   <div class="swbar"><label class="chk"><input type="checkbox" id="swMove" ${r.keep_ok ? "" : "checked"}> Chuyển file vào thư mục gọn (hoàn tác được)</label>
     <span class="note" style="flex:1">${r.keep_ok ? "Không đánh dấu: file nằm nguyên chỗ cũ." : esc(r.why) + " Nên đánh dấu ô này."}</span><button class="btn pri" type="button" id="swApply">Áp dụng</button></div>`;
  $("#bk").onclick = () => setupScreen(r.root);
  const left = () => {
    const rows = [...app.querySelectorAll(".swrow")], loose = rows.filter(el => !el.querySelector('[data-f="product"]').value && el.querySelector('[data-f="category"]').value !== "skip");
    rows.forEach(el => el.classList.toggle("loose", loose.includes(el)));
    $("#swLeft").textContent = loose.length ? `⚠ ${loose.length} mục chưa biết của sản phẩm nào (viền vàng). Để trống thì không dùng.` : "";
  };
  app.querySelector(".swrows").onchange = left; left();
  $("#swProducts").oninput = e => { const key = e.target.dataset.key; app.querySelectorAll(`.swrow option[value="${key}"]`).forEach(o => o.textContent = e.target.value) };
  $("#swApply").onclick = () => {
    const move = $("#swMove").checked;
    if (move && !confirm("Chuyển file thật trên ổ vào các thư mục gọn? Có thể hoàn tác ở nút 📂 Thư mục.")) return;
    const products = [...app.querySelectorAll("#swProducts input")].map(i => ({ key: i.dataset.key, name: i.value }));
    const rows = [...app.querySelectorAll(".swrow")].map(el => ({ n: +el.dataset.n, product: el.querySelector('[data-f="product"]').value, category: el.querySelector('[data-f="category"]').value }));
    restartAfter("/api/easy/setup/apply", { task, products, rows, move }, "Đang áp dụng…");
  };
  scrollTo(0, 0);
}

/* ---------- start ---------- */
(async function init() {
  try {
    const d = await fetch("/api/products").then(r => r.json());
    st.products = d.products; const saved = lsGet("studioProduct");
    st.product = st.products.some(p => p.id === saved) ? saved : d.default;
    st.setupNeeded = !!d.setup; st.root = d.root || "";
  } catch (e) { st.products = []; toast("Không kết nối được Studio. Hãy mở lại ứng dụng.") }
  drawProducts();
  const wanted = new URLSearchParams(location.search).get("open");   // mở thẳng 1 video (từ Kho sáng tạo)
  if (wanted) {
    history.replaceState(null, "", "/");
    try { const v = await api("/api/easy/view?name=" + encodeURIComponent(wanted)); st.product = v.product; drawProducts(); await openProject(wanted, !(v.preview && v.preview.preview)) }
    catch (e) { fail(e); home() }
  } else if (st.setupNeeded && !lsGet("setupLater")) setupScreen(); else home();
  offerUpdate();
  offerAutostart();
})();

/* ---------- bản cài sẵn: mời bật "tự mở khi bật máy" một lần, để link localhost không báo lỗi sau khi khởi động lại máy ---------- */
async function offerAutostart() {
  const bar = $("#startBar");
  try {
    const s = await api("/api/app/autostart");
    if (!s.available || s.enabled || s.asked) return;
    bar.innerHTML = `<span>Bật "Tự mở khi bật máy" để HV Studio luôn chạy sẵn, khỏi bị lỗi "không truy cập được trang web" sau khi khởi động lại máy.</span><button class="btn pri sm" type="button" id="startOn">Bật</button><button class="btn sm" type="button" id="startLater">Để sau</button>`;
    bar.hidden = false;
    $("#startOn").onclick = async () => { try { await api("/api/app/autostart", { enabled: true }); bar.hidden = true; toast("✓ Đã bật. HV Studio tự chạy khi bạn đăng nhập máy.", true) } catch (e) { fail(e) } };
    $("#startLater").onclick = () => { bar.hidden = true; api("/api/app/autostart", { asked: true }).catch(() => { }) };
  } catch (e) { /* bản chạy từ mã nguồn hoặc mất kết nối: bỏ qua */ }
}

/* ---------- bản cài sẵn: có bản mới thì mời bấm 1 nút (như app thường) ---------- */
async function offerUpdate() {
  const bar = $("#updateBar");
  try {
    const v = await api("/api/app/version");
    $("#appVer").textContent = "v" + v.version;
    const justUpdated = lsGet("hvUpdatedTo");
    if (justUpdated) { lsSet("hvUpdatedTo", ""); if (justUpdated === v.version) toast("✓ HV Studio vừa tự cập nhật lên bản " + justUpdated + ".", true) }
    if (v.git_available || !v.feed) return;
    const auto = v.auto_update !== false && !(v.edited > 0) && !v.dirty;   // đã sửa mã trong app thì không tự ghép, để người dùng bấm
    if (auto && !lsGet("hvAutoNote")) {
      lsSet("hvAutoNote", "1");
      bar.innerHTML = `<span>HV Studio tự cập nhật khi có bản mới và báo cho bạn. Muốn tắt: bản Nâng cao › ⚙ Cài đặt › Cập nhật.</span><button class="btn sm" type="button" id="autoNoteOk">Đã hiểu</button>`;
      bar.hidden = false; $("#autoNoteOk").onclick = () => { bar.hidden = true };
    }
    const next = await api("/api/app/update/check", {});
    if (!next.available) return;
    if (next.needs_installer) { bar.textContent = `Có bản mới ${next.latest_version}: tải bộ cài mới rồi cài đè (dự án vẫn giữ).`; bar.hidden = false; return }
    bar.innerHTML = `<span>Có bản mới ${esc(next.latest_version)}${next.notes ? " · " + esc(next.notes) : ""}</span><button class="btn pri sm" type="button" id="updateNow">Cập nhật</button>`;
    bar.hidden = false;
    if (auto && next.can_update !== false && lsGet("hvAutoTried") !== next.latest_version) {   // mỗi bản chỉ tự thử một lần; lỗi thì để nút "Thử lại"
      lsSet("hvAutoTried", next.latest_version); lsSet("hvUpdatedTo", next.latest_version);
      bar.querySelector("span").textContent = `HV Studio đang tự cập nhật lên bản ${next.latest_version}… đừng đóng app, vài phút là xong.`;
      setTimeout(() => $("#updateNow")?.click(), 400);
    }
    $("#updateNow").onclick = async () => {
      const button = $("#updateNow"); button.disabled = true; button.textContent = "Đang cập nhật…";
      try {
        await api("/api/app/update/apply", {});
        for (let i = 0; i < 180; i++) {   // app tải bản mới rồi tự mở lại; đợi tới khi nó trả lời bằng số bản mới
          await new Promise(r => setTimeout(r, 1000));
          let now;
          try { now = await api("/api/app/version") } catch (e) { continue }
          if (now.version === next.latest_version) {
            const state = await api("/api/app/update/status").catch(() => ({}));
            if (state.phase === "done") return location.reload();
          }
          const state = await api("/api/app/update/status").catch(() => ({}));
          if (state.phase === "error") throw Object.assign(new Error(state.message), { prompt: state.prompt });
        }
        throw new Error("App chưa mở lại. Đóng rồi mở HV Studio.");
      } catch (e) { fail(e); if (e.prompt) showPrompt(e.prompt, "Nhờ AI ghép bản mới"); button.disabled = false; button.textContent = "Thử lại" }
    };
  } catch (e) {
    if (e && e.needs_key && !sessionStorage.getItem("hvKeyDismissed")) {
      bar.innerHTML = `<span>🔑 ${esc(e.message || "Nhập mã License công ty 1 lần để cập nhật HV Studio")}</span><input id="hvKeyInput" type="text" placeholder="VD: HV-CTY-2026" style="padding:5px 9px;border-radius:8px;border:1px solid var(--line2);background:var(--p);color:var(--fg);font-family:ui-monospace,monospace;text-transform:uppercase;width:170px"><button class="btn pri sm" type="button" id="hvKeySave">Lưu key</button><button class="btn sm" type="button" id="hvKeyHide">Để sau</button>`;
      bar.hidden = false;
      $("#hvKeyHide").onclick = () => { sessionStorage.setItem("hvKeyDismissed", "1"); bar.hidden = true };
      const submitKey = async () => {
        const input = $("#hvKeyInput"), btn = $("#hvKeySave");
        const key = (input.value || "").trim();
        if (!key) { input.focus(); return }
        btn.disabled = true; btn.textContent = "Đang kiểm…";
        try {
          await api("/api/app/license", { key });
          toast("✓ Đã lưu License Key! Đang kiểm tra bản mới…", true);
          bar.hidden = true;
          offerUpdate();
        } catch (err) {
          fail(err); btn.disabled = false; btn.textContent = "Lưu key"; input.focus();
        }
      };
      $("#hvKeySave").onclick = submitKey;
      $("#hvKeyInput").onkeydown = ev => { if (ev.key === "Enter") { ev.preventDefault(); submitKey() } };
    }
    /* mất mạng hoặc chưa có key: app vẫn hoạt động bình thường */
  }
}
