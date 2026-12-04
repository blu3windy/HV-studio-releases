/* Clone Studio - chế độ đơn giản. Chỉ gọi /api/easy/* và /api/library; bản đầy đủ nằm ở /pro. */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const app = $("#app");
const st = { product: "", products: [], info: null, refs: null, topic: "", project: null, rendering: false, again: false, timer: null, job: null, finalFile: null };

const lsGet = k => { try { return localStorage.getItem(k) || "" } catch (e) { return "" } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v) } catch (e) { } };

async function api(path, body) {
  const url = path + (path.includes("?") ? "&" : "?") + "product=" + encodeURIComponent(st.product);
  const res = await fetch(body ? path : url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ product: st.product, ...body }) } : {});
  let data = {};
  try { data = await res.json() } catch (e) { }
  if (!res.ok || data.error) { const err = new Error(data.error || "Có lỗi, thử lại nhé."); err.status = res.status; throw err }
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
  let m = /^spy_(\d+)_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})/.exec(n); if (m) return `Làm theo mẫu ${m[1].slice(-4)} · ${m[4]}/${m[3]} ${m[5]}:${m[6]}`;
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
  $("#productSeg").hidden = !!st.setupNeeded;
  $("#productSeg").innerHTML = st.products.map(p => `<button type="button" data-p="${esc(p.id)}" class="${p.id === st.product ? "on" : ""}">${esc(p.label)}</button>`).join("");
}
$("#productSeg").onclick = e => {
  const b = e.target.closest("button[data-p]"); if (!b || b.dataset.p === st.product) return;
  st.product = b.dataset.p; lsSet("studioProduct", st.product); st.refs = null; st.project = null; drawProducts(); home();
};
$("#goHome").onclick = () => home();

/* ---------- home ---------- */
async function home() {
  stopPolling(); st.project = null;
  app.innerHTML = `<h1>Bạn muốn làm gì?</h1><p class="sub">Làm lần đầu? Cứ đi theo 3 bước này, tool tự lo phần còn lại.</p>
  <ol class="how"><li><b>1</b><span>Chọn sản phẩm ở góc trên bên phải</span></li><li><b>2</b><span>Bấm ô <em>“Làm theo video mẫu”</em> bên dưới</span></li><li><b>3</b><span>Chọn 1 video mẫu → chỉnh → <em>Xuất &amp; tải về</em></span></li></ol>
  <div class="cards">
   <button class="big rec" id="c1" type="button"><span class="tagrec">Bắt đầu từ đây</span><span class="ico">🎬</span><b>Làm theo video mẫu</b><span>Chọn 1 video quảng cáo mẫu. Tool tự ghép clip của mình vào đúng nhịp.</span><span class="n" id="n1"></span></button>
   <button class="big" id="c2" type="button"><span class="ico">🎞️</span><b>Làm từ clip của mình</b><span>Chọn vài clip hoặc ảnh. Tool nối lại thành 1 video dọc.</span><span class="n" id="n2"></span></button>
   <button class="big" id="c3" type="button"><span class="ico">📁</span><b>Video đã làm</b><span>Xem lại, sửa tiếp hoặc tải về.</span><span class="n" id="n3"></span></button>
   <button class="big" id="c4" type="button"><span class="ico">🧽</span><b>Xóa chữ trên video</b><span>Kéo video từ máy vào, tool tìm chữ chèn và xóa. File gốc giữ nguyên.</span></button>
  </div>`;
  $("#c1").onclick = pickRef; $("#c2").onclick = pickClips; $("#c3").onclick = myVideos; $("#c4").onclick = () => eraseScreen();
  dropZone(app, files => { if ($("#c4") && usable(files, VIDEO_TYPES).length) eraseScreen(files) });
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

/* ---------- result ---------- */
async function openProject(name, fresh) {
  stopPolling(); st.finalFile = null;
  try { st.project = await api("/api/easy/view?name=" + encodeURIComponent(name)) } catch (e) { fail(e); return home() }
  drawResult();
  const pv = st.project.preview && st.project.preview.preview;
  if (fresh || !pv) renderPreview(); else setPlayer(pv.url);
  if (st.project.preview && st.project.preview.final) st.finalFile = st.project.preview.final;
  drawFinal();
  if (st.project.aiMode && !st.project.scenes.some(s => s.ai)) toast("Mẫu này là video AI. Bấm “⚡ Tự làm cả video” để Muse tạo lại.", true);
}
function drawResult() {
  const p = st.project;
  app.innerHTML = `<button class="back" type="button" id="bk">← Về trang chính</button><h1>Video của bạn</h1>
   <div class="res"><div><div class="player"><video id="pv" controls playsinline loop></video><div class="ov" id="ov" hidden></div></div></div>
   <div><div class="row"><button class="btn" id="again" type="button">🔀 Ghép lại clip khác</button><button class="btn pri" id="fin" type="button">⬇ Xuất video đẹp (1080p)</button></div>
    <div id="finBox" class="note" style="margin-top:10px"></div>
    <h2 style="margin-top:20px">Âm thanh</h2><div class="pills" id="aud">
      <button class="pill ${p.audio === "original" ? "on" : ""}" data-a="original" type="button" ${p.hasReference ? "" : "disabled"}>Tiếng gốc của mẫu</button>
      <button class="pill ${p.audio === "music" ? "on" : ""}" data-a="music" type="button">Nhạc nền</button>
      <button class="pill ${p.audio === "none" ? "on" : ""}" data-a="none" type="button">Không tiếng</button></div>
    ${p.hasReference ? `<details class="aibox ${p.aiMode ? "rec" : ""}" ${p.aiMode ? "open" : ""}><summary>✨ Tạo cảnh bằng AI <span class="note">(không bắt buộc · cần tài khoản Muse)</span></summary>
      <p class="note" style="margin:8px 0">${p.aiMode ? "Video mẫu này là video AI — clip thật bên dưới chỉ là tạm. Hãy để Muse tạo lại các cảnh." : "Nếu video mẫu là video AI (không phải người thật quay), đừng dùng clip thật: để Muse tạo lại từng cảnh."}</p>
      <div class="row"><button class="btn sm pri" id="aiAuto" type="button">⚡ Tự làm cả video</button><button class="btn sm" id="aiAll" type="button">✨ Xem kịch bản AI trước</button><label class="chk"><input type="checkbox" id="aiModeCb" ${p.aiMode ? "checked" : ""}> Mẫu này là video AI</label></div></details>` : ""}
    ${p.study ? `<div id="study">${studyBox(p.study)}</div>` : ""}
    <h2>Từng cảnh (${p.scenes.length})</h2><p class="note" style="margin-top:-6px">Không ưng cảnh nào thì bấm “Đổi clip”${p.hasReference ? " hoặc “Tạo bằng AI”" : ""}. Có thể gõ chữ hiện trên video.</p>
    <div class="scenes">${p.scenes.map(s => sceneRow(s)).join("")}</div></div></div>`;
  $("#bk").onclick = home;
  $("#again").onclick = () => edit({ action: "shuffle", slot: null });
  $("#fin").onclick = renderFinal;
  $("#aud").onclick = e => { const b = e.target.closest("[data-a]"); if (b && !b.disabled) edit({ action: "audio", mode: b.dataset.a }) };
  const sc = app.querySelector(".scenes");
  sc.onclick = e => {
    const b = e.target.closest("button[data-act]"); if (!b) return; const i = +b.dataset.i;
    if (b.dataset.act === "swap") edit({ action: "shuffle", slot: i });
    else if (b.dataset.act === "ai") aiDirector([i]);
    else if (b.dataset.act === "split") splitScene(i);
    else pickOne(i);
  };
  const all = $("#aiAll"); if (all) all.onclick = () => aiDirector(p.scenes.map(s => s.i));
  const auto = $("#aiAuto"); if (auto) auto.onclick = () => autoVideo();
  const cb = $("#aiModeCb"); if (cb) cb.onchange = async () => {
    try { const v = await api("/api/easy/ai-mode", { name: p.name, on: cb.checked }); st.project.aiMode = v.aiMode; toast(v.aiMode ? "Đã đánh dấu: mẫu này là video AI." : "Đã bỏ đánh dấu.", true); const bx = $(".aibox"); if (bx) bx.classList.toggle("rec", !!v.aiMode) } catch (e) { cb.checked = !cb.checked; fail(e) }
  };
  startAiPoll();
  wireStudy(); startStudyPoll();
  sc.onchange = e => { const inp = e.target.closest("input[data-i]"); if (inp) edit({ action: "text", slot: +inp.dataset.i, text: inp.value }) };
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
  if (a.outputs.length) return `<span class="aitag got">✨ Có ${a.outputs.length} kết quả AI — bấm “AI” để chọn</span>`;
  if (a.problem) return `<span class="aitag" style="background:var(--bad);color:#fff">⚠ Muse chưa tạo được — bấm “Tạo bằng AI” để thử lại</span>`;
  return `<span class="aitag wait">⏳ Đã gửi Muse, đang chờ…</span>`;
}
function sceneRow(s) {
  const ai = st.project.hasReference ? `<button class="btn sm ai" data-act="ai" data-i="${s.i}" type="button">✨ Tạo bằng AI</button>` : "";
  return `<div class="scene"><img src="${esc(s.thumb)}" alt=""><div><div class="t">Cảnh ${s.i + 1} · ${(s.b - s.a).toFixed(1)} giây <span id="at${s.i}">${aiTag(s)}</span></div><div id="ref${s.i}">${st.project.study ? refLine(s.i) : ""}</div>
   <input data-i="${s.i}" maxlength="140" placeholder="Chữ hiện trên video (có thể để trống)" value="${esc(s.text)}">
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
function startAiPoll(onTick) {   // every 5 s while some scene waits for Muse; only the small status tags are redrawn (the player keeps playing)
  stopAi(); if (!aiPending() && !onTick) return;
  aiT = setInterval(async () => {
    if (!st.project) return stopAi();
    try {
      const v = await api("/api/easy/ai?name=" + encodeURIComponent(st.project.name));
      if (!st.project || v.name !== st.project.name) return;
      st.project.scenes = v.scenes; st.project.aiMode = v.aiMode;
      st.project.scenes.forEach(s => { const el = $("#at" + s.i); if (el) el.innerHTML = aiTag(s) });
      if (onTick) onTick();
      if (!aiPending() && !onTick) stopAi();
    } catch (e) { }
  }, 5000);
}
async function aiDirector(idxs) {
  const p = st.project, single = idxs.length === 1, i0 = idxs[0];
  modal(`<h3>✨ Dựng lại ${single ? "cảnh " + (i0 + 1) : "tất cả " + idxs.length + " cảnh"} bằng AI</h3>
   <ol class="how" style="margin:0 0 12px"><li><b>1</b><span><em>AI bạn chọn</em> viết prompt vào flow</span></li><li><b>2</b><span><em>Flow 26Flow</em> — bạn xem/sửa rồi bấm Chạy</span></li><li><b>3</b><span><em>Muse</em> tạo ảnh → video, Studio tự nhận file về</span></li></ol>
   <div id="aiPre"></div><div class="aiframes" id="aiFr"></div>
   <p class="note" style="margin:12px 0 6px">Muốn làm khác đi thế nào? (không bắt buộc — để trống thì AI tự quyết theo cảnh mẫu)</p>
   <textarea class="search" id="aiNotes" rows="3" style="max-width:none;width:100%" placeholder="Ví dụ: người dẫn là bác sĩ nữ, ánh sáng ấm, cầm tuýp thuốc gần camera"></textarea>
   <div class="chips" id="aiChips">${["Giữ đúng bố cục mẫu", "Ánh sáng sáng, sạch", "Cận cảnh hơn", "Chuyển động chậm, êm", "Người dẫn khác"].map(t => `<button class="chip" type="button">${t}</button>`).join("")}</div>
   <p class="note" style="margin:14px 0 6px">Chọn AI viết prompt (chạy ngay trên máy này):</p>
   <div class="agents" id="aiAgents"><span class="note">Đang kiểm tra AI trên máy…</span></div>
   <div class="row"><button class="btn pri" id="aiGo" type="button" disabled>✨ Tạo flow</button><button class="btn" id="cl" type="button">Đóng</button></div>
   <div id="aiAfter"></div>`);
  $("#cl").onclick = closeModal;
  $("#aiChips").onclick = e => { const b = e.target.closest(".chip"); if (!b) return; const t = $("#aiNotes"); t.value = (t.value.trim() ? t.value.trim() + ". " : "") + b.textContent };
  if (single) api("/api/easy/ai-frames?name=" + encodeURIComponent(p.name) + "&slot=" + i0).then(r => { const f = $("#aiFr"); if (f) f.innerHTML = r.frames.map(u => `<img src="${esc(u)}" alt="">`).join("") }).catch(() => { });
  api("/api/easy/ai-ready").then(r => {
    const pre = $("#aiPre"); if (!pre) return;
    if (!r.ready) { pre.innerHTML = `<div class="empty" style="margin-bottom:12px">Sản phẩm này chưa được thiết lập cho AI.<br><span class="note">${esc(r.why)}</span><br><span class="note">Thiết lập một lần ở <b>Nâng cao → ⚙ Cài đặt → Muse</b>. Không dùng AI vẫn làm video bình thường.</span></div>`; $("#aiGo").disabled = true }
  }).catch(() => { });
  const showAgents = () => {
    const host = $("#aiAgents"); if (!host) return;
    const saved = lsGet("studioAiAgent"), ready = agentList.filter(a => a.state === "ready"), pick = (ready.find(a => a.id === saved) || ready[0] || {}).id;
    host.innerHTML = agentList.map(a => `<label class="agent ${a.state}"><input type="radio" name="aiAgent" value="${a.id}" ${a.state === "ready" ? "" : "disabled"} ${a.id === pick ? "checked" : ""}><b>${esc(a.label)}</b><span class="note">${a.state === "ready" ? "sẵn sàng" : esc(a.hint)}</span>${a.state === "login" ? `<button class="btn sm" type="button" data-connect="${a.id}">Kết nối</button>` : ""}</label>`).join("");
    host.onclick = e => { const c = e.target.closest("[data-connect]"); if (c) { e.preventDefault(); connectAgent(c.dataset.connect, () => host.isConnected, showAgents) } };
    if (!ready.length) host.insertAdjacentHTML("beforeend", `<p class="note" style="grid-column:1/-1">Máy này chưa có AI nào dùng được. Cài và kết nối ít nhất 1 trong 3.</p>`);
    else $("#aiGo").disabled = !!$("#aiPre .empty");
  };
  api("/api/easy/ai-agents").then(r => { agentList = r.agents; showAgents() }).catch(() => { const h = $("#aiAgents"); if (h) h.textContent = "Không kiểm tra được AI trên máy." });
  $("#aiGo").onclick = async () => {
    const pickEl = document.querySelector('input[name="aiAgent"]:checked'); if (!pickEl) return toast("Chọn 1 AI trước.");
    const b = $("#aiGo"); b.disabled = true; b.textContent = "Đang giao cho AI…"; lsSet("studioAiAgent", pickEl.value);
    try {
      const r = await api("/api/easy/ai-plan", { name: p.name, slots: idxs, notes: $("#aiNotes").value, agent: pickEl.value });
      const label = pickEl.parentElement.querySelector("b").textContent;
      const after = $("#aiAfter"); after.innerHTML = `<p class="note" id="aiPlanMsg" style="margin-top:14px"><span class="spin" style="width:14px;height:14px;display:inline-block;vertical-align:-2px"></span> ${esc(label)} đang xem cảnh và viết prompt… (thường 20–90 giây)</p><div id="aiRes"></div>`;
      for (; ;) {
        await new Promise(ok => setTimeout(ok, 2000));
        if (!$("#aiPlanMsg")) return;   // đóng hộp thì thôi theo dõi (AI vẫn chạy nền)
        const s = await api("/api/easy/ai-plan-status?task=" + r.task);
        if (s.state === "running") { $("#aiPlanMsg").lastChild.textContent = ` ${s.message} (${s.seconds}s)`; continue }
        if (s.state === "error") { b.disabled = false; b.textContent = "✨ Tạo lại flow"; $("#aiPlanMsg").innerHTML = `⚠ ${esc(s.message)}`; return }
        b.textContent = "✔ Flow đã sẵn sàng";
        $("#aiPlanMsg").outerHTML = `<div class="empty" style="margin-top:14px;text-align:left">✔ ${esc(s.message)}${s.summary ? `<br><span class="note">${esc(s.summary)}</span>` : ""}</div>
          <div class="empty" style="margin-top:10px;text-align:left">ℹ Dùng Chrome đã cài tiện ích 26Flow, mở sẵn một tab muse.ai đã đăng nhập (Muse chỉ chạy với mạng Mỹ). Bấm Chạy là Studio tự gửi từng cảnh sang Muse.</div>
          <div class="row" style="margin-top:12px"><button class="btn pri" id="aiOpenFlow" type="button">▶ Mở flow &amp; chạy bằng Muse</button></div>
          <p class="note">Trong flow: xem/sửa prompt từng node, rồi bấm <b>Chạy bằng Muse</b>. Ảnh/video tự về đây để bạn duyệt.</p><div id="aiRes"></div>`;
        $("#aiOpenFlow").onclick = () => openFlow(i0, s.scope);
        const draw = () => aiResults(idxs); draw(); startAiPoll(draw);
        return;
      }
    } catch (e) { b.disabled = false; b.textContent = "✨ Tạo flow"; fail(e) }
  };
}
/* ⚡ Một nút ra video: AI viết flow → canvas tự chạy Muse → gắn clip vào từng cảnh → xuất 1080p. */
let auto = null;   // lượt đang chạy: { name, scope, idxs }
function autoBox(html) { if (!$("#autoMsg")) modal(`<h3>⚡ Tự làm cả video</h3><div id="autoMsg"></div><div class="row" style="margin-top:14px"><button class="btn" id="cl" type="button">Ẩn</button></div>`); $("#autoMsg").innerHTML = html; $("#cl").onclick = () => { if (auto) auto.hidden = true; closeModal() } }
const autoWait = t => { if (auto && auto.hidden) return; autoBox(`<p><span class="spin" style="width:14px;height:14px;display:inline-block;vertical-align:-2px"></span> ${esc(t)}</p>`) };
function autoFail(why) {
  const a = auto; auto = null; $("#studioFlowDlg")?.close();
  autoBox(`<div class="empty" style="text-align:left;border-color:var(--warn)">⚠ ${esc(why)}</div>${a && a.scope ? `<div class="row" style="margin-top:12px"><button class="btn pri" id="autoMore" type="button">⚡ Chạy tiếp phần còn thiếu</button></div>` : ""}`);
  const m = $("#autoMore"); if (m) m.onclick = () => { auto = a; closeModal(); openFlow(a.idxs[0], a.scope, true) };
}
async function autoVideo() {
  if (auto) { auto.hidden = false; const d = $("#studioFlowDlg"); if (auto.scope && d && !d.open) d.showModal(); return toast("Đang có 1 lượt tự động chạy.") }
  const p = st.project, idxs = p.scenes.map(s => s.i);
  auto = { name: p.name, idxs, scope: null };
  try {
    autoWait("Kiểm tra hồ sơ sản phẩm và AI…");
    const ready = await api("/api/easy/ai-ready"); if (!ready.ready) return autoFail("Hồ sơ sản phẩm chưa sẵn sàng: " + ready.why);
    const agents = (await api("/api/easy/ai-agents")).agents.filter(a => a.state === "ready"), saved = lsGet("studioAiAgent");
    const agent = agents.find(a => a.id === saved) || agents[0]; if (!agent) return autoFail("Máy này chưa có AI nào đăng nhập (Claude / Codex / Antigravity).");
    const r = await api("/api/easy/ai-plan", { name: p.name, slots: idxs, notes: "", agent: agent.id });
    for (; ;) {
      const s = await api("/api/easy/ai-plan-status?task=" + r.task);
      if (s.state === "error") return autoFail(s.message);
      if (s.state !== "running") { auto.scope = s.scope; break }
      autoWait(`1/3 · ${agent.label} đang viết flow… (${s.seconds}s)`);
      await new Promise(ok => setTimeout(ok, 2000));
    }
    closeModal(); openFlow(idxs[0], auto.scope, true);
  } catch (e) { autoFail(e.message) }
}
async function autoFinish(m) {
  const a = auto; if (!a) return;
  if (!m.ok) return autoFail(`Muse mới xong ${m.done}/${m.total} node. ${m.message}`);
  try {
    $("#studioFlowDlg")?.close();
    if (!st.project || st.project.name !== a.name) await openProject(a.name);
    autoWait("3/3 · Gắn clip vào từng cảnh…");
    let v;
    for (let t = 0; t < 30; t++) {
      v = await api("/api/easy/ai?name=" + encodeURIComponent(a.name));
      if (a.idxs.every(i => v.scenes[i].ai && v.scenes[i].ai.outputs.some(o => !o.img))) break;
      await new Promise(ok => setTimeout(ok, 2000));
    }
    for (const i of a.idxs) {
      const out = v.scenes[i].ai?.outputs.find(o => !o.img);
      if (!out) return autoFail(`Cảnh ${i + 1} chưa thấy video trong thư viện.`);
      st.project = await api("/api/easy/ai-use", { name: a.name, slot: i, output: out.id });
    }
    st.finalFile = null; stopAi(); drawResult(); drawFinal();
    autoWait("3/3 · Đang xuất video 1080p…");
    let j;
    for (let tries = 0; tries < 60; tries++) {
      try { j = await runJob("final", x => autoWait(`3/3 · Đang xuất video 1080p… ${x.pct || 0}%`)); break }
      catch (e) { if (e.status === 409 && /đang làm|đang render/i.test(e.message)) { await new Promise(ok => setTimeout(ok, 2500)); continue } throw e }
    }
    if (!j) return autoFail("Việc xuất video bị ngắt. Bấm “Xuất video đẹp”.");
    auto = null; st.finalFile = { url: j.url, name: j.url.split("/").pop(), check: j.textCheck }; closeModal(); drawFinal(); setPlayer(j.url); overlay(""); toast("⚡ Xong! Video đã xuất, bấm Tải về.", true);
  } catch (e) { autoFail(e.message) }
}

/* Canvas 26Flow (nhúng) — Chạy ở đây = Studio đẩy từng node sang Muse qua tiện ích 26Flow trong Chrome Profile 13, file về lại Studio. */
async function openFlow(scene, scope, autoRun) {
  try {
    const c = await api("/api/muse/product");
    let d = $("#studioFlowDlg");
    if (!d) {
      d = document.createElement("dialog"); d.id = "studioFlowDlg"; d.className = "flowdlg";
      d.innerHTML = `<header><strong id="sfTitle">26Flow</strong><small>AI viết prompt → bạn chỉnh → Muse tạo ảnh/video</small><span id="sfMsg" class="note"></span><button class="btn" id="sfClose" type="button">✕ Đóng</button></header><iframe id="sfFrame" title="Canvas 26Flow" allow="clipboard-write"></iframe>`;
      document.body.append(d);
      $("#sfClose").onclick = () => d.close();
      window.addEventListener("message", async ev => {
        const f = $("#sfFrame"); if (!f || ev.source !== f.contentWindow || !ev.data || ev.data.type !== "studio26flow") return;
        const m = ev.data;
        if (m.action === "auto") autoFinish(m);
        else if (m.action === "error") $("#sfMsg").textContent = m.message;
        else if (m.action === "save") { try { await api("/api/ai/flow/save", { project: m.project, scope: m.scope, flow: m.flow }); $("#sfMsg").textContent = "Đã lưu flow." } catch (e) { $("#sfMsg").textContent = e.message } }
      });
    }
    const url = new URL("/26flow/app.html", location.href);
    for (const [k, v] of Object.entries({ project: st.project.name, scope, product: c.product_id, context: c.context_hash, scene, parent_origin: location.origin })) url.searchParams.set(k, v);
    $("#sfTitle").textContent = "26Flow · " + c.name + " · " + (scope === "all" ? "Cả video" : "Cảnh " + (scene + 1));
    if (autoRun) url.searchParams.set("auto", "1");
    $("#sfMsg").textContent = autoRun ? "2/3 · Muse tạo ảnh trước, bạn duyệt 1 lần, rồi tự tạo video và xuất." : ""; $("#sfFrame").src = url.href; d.showModal();
  } catch (e) { if (autoRun) autoFail(e.message); else fail(e) }
}
function aiResults(idxs) {
  const host = $("#aiRes"); if (!host) return stopAi();
  const rows = idxs.map(i => st.project.scenes[i]).filter(s => s && s.ai);
  const stuck = rows.filter(s => !s.ai.outputs.length && s.ai.problem);
  const waiting = rows.filter(s => !s.ai.outputs.length).length;
  host.innerHTML = stuck.map(s => `<div class="empty" style="margin:10px 0;border-color:var(--warn);text-align:left">⚠ <b>Cảnh ${s.i + 1}:</b> ${esc(s.ai.problem)}<br><span class="note">Đóng hộp này, bấm “✨ Tạo bằng AI” ở cảnh đó và ghi hướng khác (ví dụ: “tay cầm tuýp trên nền trơn”).</span></div>`).join("") + (waiting ? `<p class="note">⏳ Đang chờ Muse… (${rows.length - waiting}/${rows.length} cảnh đã có kết quả)</p>` : `<p class="note">✔ Muse đã gửi kết quả cho cả ${rows.length} cảnh. Xem rồi bấm “Dùng cho cảnh này”.</p>`) +
    rows.filter(s => s.ai.outputs.length).map(s => `<h2 style="font-size:17px;margin:14px 0 6px">Cảnh ${s.i + 1}</h2><div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(120px,1fr))">${s.ai.outputs.map(o => `<div><img class="pic" style="width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:10px" src="${esc(o.thumb)}" alt=""><div class="note">${o.img ? "Ảnh" : "Video " + (o.dur ? o.dur.toFixed(1) + " giây" : "")}</div>
      <button class="btn sm ${o.using ? "ok" : "pri"}" data-use="${s.i}|${esc(o.id)}" type="button" ${o.using ? "disabled" : ""}>${o.using ? "✔ Đang dùng" : "Dùng cho cảnh này"}</button></div>`).join("")}</div>`).join("");
  host.onclick = async e => {
    const b = e.target.closest("button[data-use]"); if (!b) return; const [slot, output] = b.dataset.use.split("|"); b.disabled = true;
    try { const v = await api("/api/easy/ai-use", { name: st.project.name, slot: +slot, output }); st.project = v; st.finalFile = null; stopAi(); closeModal(); drawResult(); drawFinal(); renderSoon(); toast("Đã dùng cảnh AI. Đang dựng lại…", true) }
    catch (err) { b.disabled = false; fail(err) }
  };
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
  const r = await api("/api/easy/render", { name: st.project.name, quality });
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
function stopPolling() { clearTimeout(soonT); clearTimeout(studyT); st.job = null; st.again = false; stopAi() }

/* ---------- my videos ---------- */
async function myVideos() {
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Video đã làm</h1><div class="empty">Đang tải…</div>`;
  $("#bk").onclick = home;
  let list; try { list = await api("/api/easy/projects") } catch (e) { fail(e); return }
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Video đã làm</h1><p class="sub">${list.length ? "Bấm “Mở” để xem và sửa tiếp." : ""}</p>` +
    (list.length ? `<div class="list">${list.map(p => `<div class="item">${p.latest ? `<video muted preload="metadata" src="${esc(p.latest.url)}#t=0.3"></video>` : '<div class="ph"></div>'}
      <div><b>${esc(niceName(p.name))}</b><span class="note">${p.scenes} cảnh · ${p.duration} giây${p.latest && p.latest.kind === "final" ? " · đã xuất 1080p" : ""}</span></div>
      <div class="row"><button class="btn sm pri" data-o="${esc(p.name)}" type="button">Mở</button>${p.latest ? `<a class="btn sm" href="${esc(p.latest.url)}" download="${esc(p.latest.name)}">Tải về</a>` : ""}<button class="btn sm" data-d="${esc(p.name)}" type="button">Xóa</button></div></div>`).join("")}</div>` : '<div class="empty">Chưa có video nào. Quay lại và chọn “Làm theo video mẫu”.</div>');
  $("#bk").onclick = home;
  app.onclick = async e => {
    const o = e.target.closest("[data-o]"), d = e.target.closest("[data-d]");
    if (o) openProject(o.dataset.o, false);
    if (d && confirm("Xóa video này? (có thể khôi phục trong bản Nâng cao)")) { try { await api("/api/easy/delete", { name: d.dataset.d }); myVideos() } catch (er) { fail(er) } }
  };
}

/* ---------- xóa chữ trên video ---------- */
const ERASE_NOTE = { pro: "✓ Dùng bộ xóa chữ xịn trên card đồ họa. Làm kỹ nên chậm: video 15 giây mất khoảng 10 phút.", fast: "Máy này chưa có bộ xóa chữ xịn: đang dùng bản nhanh, chỗ xóa hơi mờ.", "": "Máy này chưa xóa chữ được." };
let eraseT = null;
function eraseScreen(files) {
  stopPolling(); closeModal(); st.project = null; app.onclick = null;
  app.innerHTML = `<button class="back" type="button" id="bk">← Quay lại</button><h1>Xóa chữ trên video</h1><p class="sub">Tool tự tìm chữ chèn trên video và xóa. File gốc trên máy bạn giữ nguyên.</p>
   <div class="drop" id="erDrop"><button class="btn pri" type="button" id="erAdd">➕ Chọn video</button><p class="note">hoặc kéo thả video vào đây, thả nhiều cái cũng được</p><p class="note" id="erUp"></p></div>
   <p class="note" id="erMode" style="margin:0 0 12px"></p><div class="list" id="erList"></div>`;
  $("#bk").onclick = home;
  $("#erAdd").onclick = () => chooseFiles(VIDEO_TYPES, true, eraseAdd);
  dropZone(app, list => { if ($("#erDrop")) eraseAdd(list) });
  $("#erList").onclick = eraseClick;
  eraseRefresh();
  if (files && files.length) eraseAdd(files);
}
async function eraseAdd(files) {
  const list = usable(files, VIDEO_TYPES), msg = $("#erUp");
  if (!list.length) return files.length && toast("Hãy chọn file video (MP4, MOV…).");
  for (const [k, f] of list.entries()) {
    const say = p => { msg.textContent = `Đang chép ${k + 1}/${list.length}: ${f.name} · ${p}%` }; say(0);
    try { await sendFile("/api/easy/erase-upload", f, {}, say); eraseRefresh() } catch (e) { toast(`${f.name}: ${e.message}`) }
  }
  msg.textContent = "";
}
async function eraseRefresh() {
  const host = $("#erList"); if (!host) return;
  clearTimeout(eraseT);
  let d;
  try { d = await api("/api/easy/erase") } catch (e) { if (host.isConnected) eraseT = setTimeout(eraseRefresh, 3000); return }
  if (!host.isConnected) return;
  clearTimeout(eraseT);
  $("#erMode").textContent = ERASE_NOTE[d.mode]; $("#erAdd").disabled = !d.mode;
  const ids = new Set(d.jobs.map(j => j.id));
  [...host.children].forEach(el => { if (!ids.has(el.dataset.id)) el.remove() });
  d.jobs.forEach((j, i) => {   // chỉ vẽ lại thẻ đổi trạng thái: video đang xem không bị giật về đầu
    const sign = `${j.state}|${j.mode}|${j.kept ? 1 : 0}`;
    let el = host.querySelector(`[data-id="${j.id}"]`);
    if (!el || el.dataset.sign !== sign) {
      const fresh = document.createElement("div"); fresh.className = "er"; fresh.dataset.id = j.id; fresh.dataset.sign = sign; fresh.innerHTML = eraseCard(j);
      if (el) el.replaceWith(fresh); else host.insertBefore(fresh, host.children[i] || null);
      el = fresh;
    }
    const stage = el.querySelector("[data-f=stage]"), bar = el.querySelector(".erbar i");
    if (stage) stage.textContent = j.state === "running" ? `${j.stage} ${j.pct}%` : j.state === "queued" ? "Đang xếp hàng…" : j.msg || "";
    if (bar) bar.style.width = j.pct + "%";
  });
  if (d.jobs.some(j => j.state === "queued" || j.state === "running")) eraseT = setTimeout(eraseRefresh, 1500);
}
function eraseCard(j) {
  const button = (act, text, kind, off) => `<button class="btn sm ${kind || ""}" type="button" data-act="${act}" ${off ? "disabled" : ""}>${text}</button>`;
  const name = j.name.replace(/\.\w+$/, "") + "_xoa_chu.mp4", url = w => `/erase/${j.id}/${w}`;
  const head = `<div class="erhead"><b>${esc(j.name)}</b><span class="note" data-f="stage"></span></div>`;
  if (j.state === "queued" || j.state === "running") return `${head}<div class="erbar"><i></i></div><div class="row">${button("cancel", "Dừng")}</div>`;
  if (j.state === "done") return `${head}<div class="erpair">${[["in", "Trước"], ["out", "Sau"]].map(([w, t]) => `<figure><video src="${url(w)}" controls preload="metadata" playsinline></video><figcaption class="note">${t}</figcaption></figure>`).join("")}</div>
    <div class="row"><a class="btn sm pri" href="${url("out")}" download="${esc(name)}">⬇ Tải về</a>${button("open", "📂 Mở thư mục")}${button("keep", j.kept ? "✓ Đã vào kho clip" : "➕ Thêm vào kho clip", "", j.kept)}${button("remove", "🗑 Bỏ khỏi danh sách")}</div>`;
  if (j.state === "nothing") return `${head}<div class="row">${button("remove", "🗑 Bỏ khỏi danh sách")}</div>`;
  return `${head}<div class="row">${button("retry", "Làm lại", "pri")}${j.state === "error" && j.mode === "pro" ? button("fast", "Thử bản nhanh") : ""}${button("remove", "🗑 Bỏ khỏi danh sách")}</div>`;
}
async function eraseClick(e) {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const id = b.closest("[data-id]").dataset.id, act = b.dataset.act;
  if (act === "remove" && !confirm("Bỏ video này khỏi danh sách? Kết quả đã lưu trong thư mục vẫn còn.")) return;
  if (act === "cancel" && !confirm("Dừng xử lý video này?")) return;
  b.disabled = true;
  try {
    await api("/api/easy/erase/" + (act === "fast" ? "retry" : act), { id, product: st.product, mode: act === "fast" ? "fast" : "" });
    if (act === "keep") toast("Đã thêm vào kho clip của " + (st.products.find(p => p.id === st.product)?.label || "sản phẩm đang chọn"), true);
  } catch (er) { b.disabled = false; return fail(er) }
  if (act !== "open") eraseRefresh(); else b.disabled = false;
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
        : `<a class="btn sm" href="${esc(a.get)}" target="_blank" rel="noopener">Tải về</a>`;
    return `<div class="agentcard ${a.state} ${on ? "on" : ""}"><b>${esc(a.label)}</b><span class="note">${a.state === "ready" ? (on ? "✓ Đã kết nối, đang dùng" : "✓ Đã kết nối") : esc(a.hint)}</span><div class="row">${buttons}</div></div>`;
  }).join("");
  host.onclick = async e => {
    const use = e.target.closest("[data-use]"), con = e.target.closest("[data-connect]");
    if (use) { lsSet("studioAiAgent", use.dataset.use); drawAgents() }
    if (con) connectAgent(con.dataset.connect, () => host.isConnected, drawAgents);
  };
  drawWays();
}
/* Mở cửa sổ đăng nhập của AI đó rồi tự hỏi lại tới khi nhận. */
async function connectAgent(id, alive, changed) {
  try { await api("/api/easy/setup/connect", { agent: id }) } catch (e) { return fail(e) }
  toast("Đăng nhập trong cửa sổ vừa mở. Xong tool tự nhận.", true);
  for (let k = 0; k < 100 && alive(); k++) {
    await sleep(3000);
    let list; try { list = (await api("/api/easy/setup?agents=1&fresh=1")).agents } catch (e) { continue }
    if (list.some(a => a.id === id && a.state === "ready")) { agentList = list; lsSet("studioAiAgent", id); if (alive()) changed(); return }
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
   <h2>1. Kết nối AI</h2><p class="note" style="margin-bottom:8px">AI dùng tài khoản của bạn để xem và sắp xếp tư liệu.</p>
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
    const b = $("#swPick"); b.disabled = true; b.textContent = "Đang mở cửa sổ chọn…";
    try { const r = await api("/api/easy/pick-folder", { initial: "" }); if (r.path) see(r.path) } catch (e) { fail(e) }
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
  const wanted = new URLSearchParams(location.search).get("open");   // mở thẳng 1 video (từ Kho ý tưởng)
  if (wanted) {
    history.replaceState(null, "", "/");
    try { const v = await api("/api/easy/view?name=" + encodeURIComponent(wanted)); st.product = v.product; drawProducts(); await openProject(wanted, !(v.preview && v.preview.preview)) }
    catch (e) { fail(e); home() }
  } else if (st.setupNeeded && !lsGet("setupLater")) setupScreen(); else home();
  offerUpdate();
})();

/* ---------- bản cài sẵn: có bản mới thì mời bấm 1 nút (như app thường) ---------- */
async function offerUpdate() {
  const bar = $("#updateBar");
  try {
    const v = await api("/api/app/version");
    $("#appVer").textContent = "v" + v.version;
    if (v.git_available || !v.feed) return;
    const next = await api("/api/app/update/check", {});
    if (!next.available) return;
    if (next.needs_installer) { bar.textContent = `Có bản mới ${next.latest_version}: tải bộ cài mới rồi cài đè (dự án vẫn giữ).`; bar.hidden = false; return }
    bar.innerHTML = `<span>Có bản mới ${esc(next.latest_version)}${next.notes ? " · " + esc(next.notes) : ""}</span><button class="btn pri sm" type="button" id="updateNow">Cập nhật</button>`;
    bar.hidden = false;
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
        throw new Error("App chưa mở lại. Đóng rồi mở Clone Studio.");
      } catch (e) { fail(e); if (e.prompt) showPrompt(e.prompt, "Nhờ AI ghép bản mới"); button.disabled = false; button.textContent = "Thử lại" }
    };
  } catch (e) { /* mất mạng: bỏ qua, vẫn dùng bản đang có */ }
}
