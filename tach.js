/* HV Studio - mục TÁCH & KHỚP KHẨU HÌNH (/tach):
   1) Tách nền (RVM Pro)  2) Tách chữ  3) Khớp khẩu hình Lip-sync (LatentSync 1.5 GPU + Check cấu hình + Cài 1-click Chatterbox & Lip-sync). */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const lsGet = k => { try { return localStorage.getItem(k) || "" } catch (e) { return "" } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v) } catch (e) { } };
const TYPES = [".mp4", ".mov", ".mkv", ".m4v", ".webm", ".jpg", ".jpeg", ".png", ".webp"];
const VID_TYPES = [".mp4", ".mov", ".mkv", ".m4v", ".webm"];
const AUD_TYPES = [".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac"];
const urlKind = new URLSearchParams(location.search).get("k");
const initKind = ["bg", "text", "lipsync"].includes(urlKind) ? urlKind : (["bg", "text", "lipsync"].includes(lsGet("tachKind")) ? lsGet("tachKind") : "bg");
const st = { kind: initKind, product: "", products: [], timer: null, lsTimer: null, lsStatus: null, voicesData: null };
const NOTE = {
  bg: d => d.bg ? `✓ Tách nền studio (${d.bgEngine || "RVM"}) chạy trên máy, không cần mạng — giữ tóc/ngón tay mịn và tự khử viền ám màu.` : "Máy này chưa có bộ tách nền (thiếu mô hình RVM / u2net). Cài lại bản mới của app.",
  text: d => ({ pro: "✓ Dùng bộ xóa chữ xịn trên card đồ họa. Làm kỹ nên chậm: video 15 giây mất khoảng 10 phút. Ảnh dùng bản nhanh.", fast: "Đang dùng bản nhanh: chỗ xóa hơi mờ.", "": d.image ? "Video chưa xóa chữ được trên máy này, ảnh thì được." : "Máy này chưa xóa chữ được." })[d.mode]
};

let toastT;
function toast(msg, good) { const t = $("#toast"); t.textContent = msg; t.className = "toast" + (good ? " good" : ""); t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => t.hidden = true, 4800) }
async function api(path, body) {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ product: st.product, ...body }) } : { cache: "no-store" });
  let d = {}; try { d = await res.json() } catch (e) { }
  if (!res.ok || d.error) throw new Error(d.error || "Có lỗi, thử lại nhé.");
  return d;
}
function send(file, say) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest(); x.open("POST", "/api/easy/erase-upload");
    x.setRequestHeader("X-Filename", encodeURIComponent(file.name)); x.setRequestHeader("X-Kind", st.kind); x.setRequestHeader("X-Product", st.product);
    x.upload.onprogress = e => { if (e.lengthComputable) say(Math.round(e.loaded / e.total * 100)) };
    x.onerror = () => no(new Error("Mất kết nối khi chép file. Thử lại nhé."));
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText) } catch (e) { } x.status < 300 && !d.error ? ok(d) : no(new Error(d.error || "Không nhận được file này.")) };
    x.send(file);
  });
}
function uploadLipsyncFile(file, role, onPct) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest(); x.open("POST", "/api/lipsync/upload");
    x.setRequestHeader("X-Filename", encodeURIComponent(file.name));
    x.setRequestHeader("X-Role", role);
    x.upload.onprogress = e => { if (e.lengthComputable && onPct) onPct(Math.round(e.loaded / e.total * 100)) };
    x.onerror = () => no(new Error("Mất kết nối khi tải file lên."));
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText) } catch (e) { } x.status < 300 && d.ok ? ok(d) : no(new Error(d.error || "Không nhận được file này.")) };
    x.send(file);
  });
}

/* ---------- sản phẩm ---------- */
async function loadProducts() {
  try {
    const d = await api("/api/products");
    st.products = d.products || [];
    const saved = lsGet("studioProduct");
    st.product = st.products.some(p => p.id === saved) ? saved : d.default || (st.products[0] || {}).id || "";
  } catch (e) { }
  drawProducts();
}
function drawProducts() {
  const seg = $("#productSeg");
  seg.hidden = st.products.length < 2;
  if (st.products.length > 3) {
    seg.innerHTML = `<select class="prod-pick" aria-label="Chọn sản phẩm">${st.products.map(p => `<option value="${esc(p.id)}"${p.id === st.product ? " selected" : ""}>📦 ${esc(p.label)}</option>`).join("")}</select>`;
    return;
  }
  seg.innerHTML = st.products.map(p => `<button type="button" data-p="${esc(p.id)}" class="${p.id === st.product ? "on" : ""}">${esc(p.label)}</button>`).join("");
}
$("#productSeg").onclick = e => { const b = e.target.closest("button[data-p]"); if (!b) return; st.product = b.dataset.p; lsSet("studioProduct", st.product); drawProducts() };
$("#productSeg").onchange = e => { if (!e.target.matches("select.prod-pick")) return; st.product = e.target.value; lsSet("studioProduct", st.product); drawProducts() };

/* ---------- chuyển tab ---------- */
function drawTabs() {
  clearTimeout(st.timer); clearTimeout(st.lsTimer);
  document.querySelectorAll(".tabs button").forEach(b => { b.classList.toggle("on", b.dataset.k === st.kind); b.setAttribute("aria-selected", b.dataset.k === st.kind) });
  const isLs = st.kind === "lipsync";
  $("#eraseSection").hidden = isLs;
  $("#lipsyncSection").hidden = !isLs;
  if (isLs) {
    refreshLipsync();
  } else {
    $("#pick").textContent = st.kind === "bg" ? "➕ Chọn video hoặc ảnh có người" : "➕ Chọn video hoặc ảnh có chữ";
    $("#list").replaceChildren();
    refresh();
  }
}
document.querySelector(".tabs").onclick = e => {
  const b = e.target.closest("button[data-k]");
  if (!b || b.dataset.k === st.kind) return;
  st.kind = b.dataset.k; lsSet("tachKind", st.kind);
  history.replaceState(null, "", location.pathname + (st.kind === "bg" ? "" : "?k=" + st.kind));
  drawTabs();
};

/* ---------- thêm file Tách nền / Tách chữ ---------- */
async function add(files) {
  if (st.kind === "lipsync") {
    for (const f of files) {
      const low = f.name.toLowerCase();
      if (VID_TYPES.some(t => low.endsWith(t))) await handleLsFile(f, "video");
      else if (AUD_TYPES.some(t => low.endsWith(t))) await handleLsFile(f, "audio");
    }
    return;
  }
  const list = files.filter(f => TYPES.some(t => f.name.toLowerCase().endsWith(t))), msg = $("#upMsg");
  if (!list.length) return files.length && toast("Chỉ nhận video (MP4, MOV…) hoặc ảnh (JPG, PNG).");
  for (const [k, f] of list.entries()) {
    const say = p => { msg.textContent = `Đang chép ${k + 1}/${list.length}: ${f.name} · ${p}%` }; say(0);
    try { await send(f, say); refresh() } catch (e) { toast(`${f.name}: ${e.message}`) }
  }
  msg.textContent = "";
}
$("#pick").onclick = () => { const i = document.createElement("input"); i.type = "file"; i.accept = TYPES.join(","); i.multiple = true; i.onchange = () => add([...i.files]); i.click() };
const drop = $("#app");
drop.ondragover = e => { e.preventDefault(); $("#drop")?.classList.add("dragging") };
drop.ondragleave = e => { if (!drop.contains(e.relatedTarget)) $("#drop")?.classList.remove("dragging") };
drop.ondrop = e => { e.preventDefault(); $("#drop")?.classList.remove("dragging"); add([...e.dataTransfer.files]) };
for (const type of ["dragover", "drop"]) addEventListener(type, e => e.preventDefault());

/* ---------- danh sách việc Tách nền / Tách chữ ---------- */
async function refresh() {
  clearTimeout(st.timer);
  const kind = st.kind;
  if (kind === "lipsync") return;
  let d;
  try { d = await api("/api/easy/erase?kind=" + kind) } catch (e) { st.timer = setTimeout(refresh, 3000); return }
  if (kind !== st.kind) return;
  $("#modeNote").textContent = NOTE[kind](d);
  $("#pick").disabled = kind === "bg" ? !d.bg : !(d.mode || d.image);
  const host = $("#list"), ids = new Set(d.jobs.map(j => j.id));
  [...host.children].forEach(el => { if (!ids.has(el.dataset.id)) el.remove() });
  d.jobs.forEach((j, i) => {
    const sign = `${j.state}|${j.mode}|${j.kept ? 1 : 0}|${j.msg || ""}`;
    let el = host.querySelector(`[data-id="${j.id}"]`);
    if (!el || el.dataset.sign !== sign) {
      const fresh = document.createElement("div"); fresh.className = "er"; fresh.dataset.id = j.id; fresh.dataset.sign = sign; fresh.innerHTML = card(j);
      if (el) el.replaceWith(fresh); else host.insertBefore(fresh, host.children[i] || null);
      el = fresh;
    }
    const stage = el.querySelector("[data-f=stage]"), bar = el.querySelector(".erbar i");
    if (stage) stage.textContent = j.state === "running" ? `${j.stage} ${j.pct}%` : j.state === "queued" ? "Đang xếp hàng…" : j.state === "done" ? "" : j.msg || "";
    if (bar) bar.style.width = j.pct + "%";
  });
  if (!d.jobs.length) host.innerHTML = `<p class="note">Chưa có file nào. Kéo video hoặc ảnh vào ô phía trên.</p>`;
  if (d.jobs.some(j => j.state === "queued" || j.state === "running")) st.timer = setTimeout(refresh, 1500);
}
function card(j) {
  const button = (act, text, cls, off) => `<button class="btn sm ${cls || ""}" type="button" data-act="${act}" ${off ? "disabled" : ""}>${text}</button>`;
  const url = w => `/erase/${j.id}/${w}?v=${j.at}`;
  const head = `<div class="erhead"><b>${esc(j.name)}</b><span class="note" data-f="stage"></span></div>`;
  if (j.state === "queued" || j.state === "running") return `${head}<div class="erbar"><i></i></div><div class="row">${button("cancel", "Dừng")}</div>`;
  if (j.state === "done") {
    const bg = j.kind === "bg", media = (w, after) => j.image
      ? `<img src="${url(w)}" alt="">`
      : `<video src="${url(w)}" controls preload="metadata" playsinline ${after && bg ? "loop" : ""}></video>`;
    const where = bg ? "Người tách nền" : "Khác";
    return `${head}<div class="erpair"><figure>${media("in")}<figcaption class="note">Trước</figcaption></figure>
      <figure><div class="${bg ? "checker" : ""}">${media("out", true)}</div><figcaption class="note">Sau${bg ? " (ô cờ = phần trong suốt)" : ""}</figcaption></figure></div>
      ${j.kept ? `<p class="saved">✓ Đã lưu vào kho clip, nhóm “${where}”. Trong bản Nâng cao: Thêm lớp → chọn nhóm này.</p>` : j.msg ? `<p class="note">${esc(j.msg)}</p>` : ""}
      <div class="row"><a class="btn sm pri" href="${url("out")}" download="${esc(j.file || "")}">⬇ Tải về</a>${button("open", "📂 Mở thư mục")}${j.kept ? "" : button("keep", "➕ Thêm vào kho clip")}${button("remove", "🗑 Bỏ khỏi danh sách")}</div>`;
  }
  if (j.state === "nothing") return `${head}<div class="row">${button("remove", "🗑 Bỏ khỏi danh sách")}</div>`;
  return `${head}<div class="row">${button("retry", "Làm lại", "pri")}${j.state === "error" && j.mode === "pro" ? button("fast", "Thử bản nhanh") : ""}${button("remove", "🗑 Bỏ khỏi danh sách")}</div>`;
}
$("#list").onclick = async e => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const id = b.closest("[data-id]").dataset.id, act = b.dataset.act;
  if (act === "remove" && !confirm("Bỏ khỏi danh sách? File kết quả trong thư mục và trong kho clip vẫn còn.")) return;
  if (act === "cancel" && !confirm("Dừng xử lý file này?")) return;
  b.disabled = true;
  try {
    await api("/api/easy/erase/" + (act === "fast" ? "retry" : act), { id, kind: st.kind, mode: act === "fast" ? "fast" : "" });
    if (act === "keep") toast("Đã thêm vào kho clip của " + (st.products.find(p => p.id === st.product)?.label || "sản phẩm đang chọn"), true);
  } catch (er) { b.disabled = false; return toast(er.message) }
  if (act !== "open") refresh(); else b.disabled = false;
};

/* ---------- MỤC KHỚP KHẨU HÌNH (LIP-SYNC) + CÀI 1-CLICK + CHECK CẤU HÌNH ---------- */
async function handleLsFile(file, role) {
  const meta = $(role === "video" ? "#lsVideoMeta" : "#lsAudioMeta");
  const inp = $(role === "video" ? "#lsVideoPath" : "#lsAudioPath");
  meta.textContent = `Đang tải ${file.name}…`;
  try {
    const res = await uploadLipsyncFile(file, role, p => { meta.textContent = `Đang tải ${file.name} · ${p}%` });
    inp.value = res.path;
    meta.textContent = `✓ ${res.name}${res.duration ? ` (${res.duration}s)` : ""}`;
  } catch (e) {
    meta.textContent = "⚠ " + e.message;
    toast(e.message);
  }
}
$("#lsPickVideo").onclick = () => { const i = document.createElement("input"); i.type = "file"; i.accept = VID_TYPES.join(","); i.onchange = () => i.files[0] && handleLsFile(i.files[0], "video"); i.click() };
$("#lsPickAudio").onclick = () => { const i = document.createElement("input"); i.type = "file"; i.accept = AUD_TYPES.join(","); i.onchange = () => i.files[0] && handleLsFile(i.files[0], "audio"); i.click() };
$("#lsRefreshHw").onclick = () => refreshLipsync();

function paintLipsyncPanel() {
  const d = st.lsStatus;
  if (!d) return;
  const c = d.compat || { level: "warn", badge: "Chưa rõ", checks: [] };
  const badge = $("#lsCompatBadge");
  badge.textContent = c.badge || "";
  badge.className = "ls-badge " + (c.level || "ok");
  const warnEl = $("#lsCompatWarn");
  warnEl.hidden = !c.warning;
  warnEl.textContent = c.warning ? "⚠ " + c.warning : "";

  $("#lsHwGrid").innerHTML = (c.checks || []).map(row =>
    `<div class="ls-hw-row ${row.ok ? "ok" : "no"}"><i>${row.ok ? "✓" : "!"}</i><div><b>${esc(row.label)}</b><small>${esc(row.detail || "")}</small></div></div>`
  ).join("");

  // Thẻ 1: Lip-sync 1-click  |  Thẻ 2: Chatterbox 1-click (đồng bộ từ /api/voices)
  const inst = d.install || {};
  let lsAction = "";
  const canUpgradeV16 = d.ready && !d.has_v16 && Number(d.hardware?.vram_mb || 0) >= 9500;
  if (inst.state === "installing") {
    const pct = inst.percent || 4;
    lsAction = `<small>⏳ Đang cài ${pct}% · ${esc(inst.stage || "Đang tải…")}</small><div class="ls-pbar"><i style="width:${pct}%"></i></div>`;
  } else if (d.ready) {
    lsAction = `<div class="row"><span class="saved">✓ Đã cài (${esc(d.engine || "LatentSync")})${d.warm ? " · 🔥 GPU đang giữ ấm" : ""}</span>`
      + (canUpgradeV16 ? `<button type="button" class="btn sm pri" data-ls-act="install-v16">⬆ Nâng cấp 1.6 HD (512×512)</button>` : "")
      + (d.warm ? `<button type="button" class="btn sm" data-ls-act="unload">🧹 Nhả VRAM</button>` : "")
      + `</div>`;
  } else {
    const blocked = c.level === "block";
    lsAction = `<div class="row"><button type="button" class="btn sm pri" data-ls-act="install-ls" ${blocked ? "disabled" : ""}>${inst.state === "error" ? "↻ Thử cài lại Lip-sync" : "⬇ Cài Lip-sync 1-click (~8.2 GB)"}</button></div>`
      + (inst.error ? `<small style="color:#f87171">⚠ ${esc(inst.error)}</small>` : "");
  }

  const cbPack = (st.voicesData?.packs || []).find(p => p.id === "pack:chatterbox");
  let cbAction = `<small>Đang kiểm tra trạng thái Chatterbox…</small>`;
  if (cbPack) {
    if (cbPack.state === "ready") {
      cbAction = `<div class="row"><span class="saved">✓ Đã cài sẵn${cbPack.warm ? " · 🔥 GPU đang nóng" : ""}</span><a class="btn sm" href="/pro" target="_blank" rel="noopener">🎙 Mở Lồng tiếng / Nhái giọng ↗</a></div>`;
    } else if (cbPack.state === "downloading") {
      const pct = cbPack.percent || 4;
      cbAction = `<small>⏳ Đang cài ${pct}% · ${esc(cbPack.stage || "Đang tải…")}</small><div class="ls-pbar"><i style="width:${pct}%"></i></div>`;
    } else {
      cbAction = `<div class="row"><button type="button" class="btn sm pri" data-ls-act="install-cb" ${cbPack.warn_level === "block" ? "disabled" : ""}>${cbPack.state === "error" ? "↻ Thử cài lại" : "⬇ Cài Chatterbox 1-click (~2.1 GB)"}</button><a class="btn sm" href="/pro" target="_blank" rel="noopener">Mở Lồng tiếng ↗</a></div>`
        + (cbPack.warning ? `<small style="color:#f59e0b">⚠ ${esc(cbPack.warning)}</small>` : "")
        + (cbPack.error ? `<small style="color:#f87171">⚠ ${esc(cbPack.error)}</small>` : "");
    }
  }

  $("#lsPacks").innerHTML = `
    <div class="ls-pack">
      <b>👄 Bộ Lip-sync GPU (${esc(d.engine || "ByteDance LatentSync 1.6 HD")})</b>
      <small>Khớp khẩu hình 512×512 HD + giữ 100% ảnh gốc 1080p/4K vùng mắt/mũi/tóc, phục hồi độ nét răng/râu/môi (tự nhả VRAM khi chạy Chatterbox hoặc Tách nền GPU).</small>
      ${lsAction}
    </div>
    <div class="ls-pack">
      <b>🎙 Bộ Giọng AI Chatterbox Multilingual</b>
      <small>Tạo lời thoại Anh / Tây Ban Nha tự nhiên + nhái giọng bác sĩ/người dẫn từ 3–8s mẫu (chạy offline trên máy).</small>
      ${cbAction}
    </div>`;

  $("#lsRunBtn").disabled = !d.ready || d.busy;
  if (!d.ready) {
    $("#lsRunStatus").textContent = inst.state === "installing" ? "Đang cài đặt bộ Lip-sync… cài xong nút chạy sẽ tự mở." : "Hãy bấm «⬇ Cài Lip-sync 1-click» ở trên trước khi chạy.";
  } else if (d.busy) {
    $("#lsRunStatus").textContent = "⏳ GPU đang xử lý 1 video Lip-sync…";
  } else {
    $("#lsRunStatus").textContent = d.warm ? "✓ Sẵn sàng (GPU worker đang giữ ấm — khoảng 45–60 giây cho clip 4 giây)." : "✓ Sẵn sàng (lần đầu nạp model ~2–3 phút, các clip sau chỉ ~50 giây).";
  }

  // Render jobs list
  const host = $("#lsJobsList");
  const jobs = d.jobs || [];
  if (!jobs.length) {
    host.innerHTML = `<p class="note">Chưa có video Lip-sync nào trong phiên này. Chọn video gốc + file audio ở trên rồi bấm «Bắt đầu khớp khẩu hình».</p>`;
    return;
  }
  const ids = new Set(jobs.map(j => j.id));
  [...host.children].forEach(el => { if (!ids.has(el.dataset.id)) el.remove() });
  jobs.forEach((j, i) => {
    const sign = `${j.status}|${j.kept ? 1 : 0}|${j.stage || ""}|${j.error || ""}`;
    let el = host.querySelector(`[data-id="${j.id}"]`);
    if (!el || el.dataset.sign !== sign) {
      const fresh = document.createElement("div");
      fresh.className = "er"; fresh.dataset.id = j.id; fresh.dataset.sign = sign;
      fresh.innerHTML = lipsyncJobCard(j);
      if (el) el.replaceWith(fresh); else host.insertBefore(fresh, host.children[i] || null);
    }
  });
}

function lipsyncJobCard(j) {
  const head = `<div class="erhead"><b>👄 ${esc(j.video_name || "Video")} + 🎙 ${esc(j.audio_name || "Audio")}</b><span class="note">${esc(j.stage || j.status)}</span></div>`;
  if (j.status === "queued" || j.status === "running") {
    return `${head}<div class="erbar"><i style="width:${j.status === "running" ? 65 : 15}%"></i></div><p class="note" style="margin:6px 0 0">Đang xử lý trên RTX GPU — bạn cứ làm việc khác, xong sẽ hiện video Trước/Sau ngay tại đây.</p>`;
  }
  if (j.status === "error") {
    return `${head}<p class="note" style="color:#f87171">⚠ ${esc(j.error || "Có lỗi khi chạy Lip-sync.")}</p>`;
  }
  const r = j.result || {};
  const meta = [r.model, r.elapsed_sec ? `${r.elapsed_sec}s` : "", r.peak_vram ? `VRAM ${r.peak_vram}` : ""].filter(Boolean).join(" · ");
  const uIn = `/lipsync-file/${j.id}/in`, uOut = `/lipsync-file/${j.id}/out`;
  return `${head}
    <p class="note" style="margin:0 0 8px">✓ Hoàn tất (${esc(meta)})</p>
    <div class="erpair">
      <figure><video src="${uIn}" controls muted preload="metadata" playsinline></video><figcaption class="note">Trước (clip gốc)</figcaption></figure>
      <figure><video src="${uOut}" controls preload="metadata" playsinline></video><figcaption class="note">Sau (đã khớp khẩu hình + thoại mới)</figcaption></figure>
    </div>
    ${j.kept ? `<p class="saved">✓ Đã lưu vào kho clip (OUTPUTS/LIPSYNC).</p>` : ""}
    <div class="row">
      <a class="btn sm pri" href="${uOut}" download="${esc(j.out_file || "lipsync.mp4")}">⬇ Tải về</a>
      <button class="btn sm pri" type="button" data-ls-job="send-bg" data-jid="${esc(j.id)}">👤 Đẩy sang Tách nền luôn</button>
      ${j.kept ? "" : `<button class="btn sm" type="button" data-ls-job="keep" data-jid="${esc(j.id)}">➕ Thêm vào kho clip</button>`}
      <button class="btn sm" type="button" data-ls-job="open" data-jid="${esc(j.id)}">📂 Mở thư mục</button>
    </div>`;
}

async function refreshLipsync() {
  clearTimeout(st.lsTimer);
  if (st.kind !== "lipsync") return;
  try {
    const [ls, vo] = await Promise.all([
      api("/api/lipsync/status"),
      api("/api/voices").catch(() => null),
    ]);
    if (st.kind !== "lipsync") return;
    st.lsStatus = ls;
    if (vo) st.voicesData = vo;
    paintLipsyncPanel();
    const busy = ls.install?.state === "installing"
      || (ls.jobs || []).some(j => j.status === "queued" || j.status === "running")
      || (vo?.packs || []).some(p => p.state === "downloading");
    if (busy) st.lsTimer = setTimeout(refreshLipsync, 1800);
  } catch (e) {
    st.lsTimer = setTimeout(refreshLipsync, 3500);
  }
}

$("#lsPacks").onclick = async e => {
  const b = e.target.closest("[data-ls-act]"); if (!b || b.disabled) return;
  const act = b.dataset.lsAct;
  b.disabled = true;
  try {
    if (act === "install-ls" || act === "install-v16") {
      const c = st.lsStatus?.compat;
      if (act === "install-ls" && c?.level === "warn" && !confirm("⚠ Lưu ý cấu hình:\n\n" + c.warning + "\n\nBạn vẫn muốn cài Lip-sync 1-click?")) { b.disabled = false; return }
      await api("/api/lipsync/install", { model: act === "install-v16" ? "1.6" : "auto" });
      toast(act === "install-v16" ? "Đang tải trọng số LatentSync 1.6 (512×512 HD, ~5 GB)…" : "Đã bắt đầu cài đặt Lip-sync 1-click. Quá trình mất vài phút tùy tốc độ mạng.", true);
    } else if (act === "install-cb") {
      const pk = (st.voicesData?.packs || []).find(p => p.id === "pack:chatterbox");
      if (pk?.warning && !confirm("⚠ Lưu ý cấu hình:\n\n" + pk.warning + "\n\nBạn vẫn muốn cài Chatterbox 1-click?")) { b.disabled = false; return }
      await api("/api/voices/download", { model: "pack:chatterbox" });
      toast("Đã bắt đầu cài Chatterbox AI 1-click (~2.1 GB).", true);
    } else if (act === "unload") {
      await api("/api/lipsync/unload", {});
      toast("Đã nhả VRAM GPU của Lip-sync.", true);
    }
    refreshLipsync();
  } catch (err) {
    b.disabled = false;
    toast(err.message);
  }
};

$("#lsRunBtn").onclick = async () => {
  const video = ($("#lsVideoPath").value || "").trim();
  const audio = ($("#lsAudioPath").value || "").trim();
  if (!video) return toast("Hãy chọn hoặc dán đường dẫn file video người nói gốc.");
  if (!audio) return toast("Hãy chọn hoặc dán đường dẫn file audio lời thoại mới.");
  const startRaw = ($("#lsStart").value || "").trim();
  const durRaw = ($("#lsDur").value || "").trim();
  const btn = $("#lsRunBtn");
  btn.disabled = true;
  try {
    const qual = ($("#lsQuality")?.value || "studio");
    const fps = Number($("#lsFps")?.value || 25);
    await api("/api/lipsync", {
      async: true,
      video,
      audio,
      start_sec: startRaw ? Number(startRaw) : null,
      duration_sec: durRaw ? Number(durRaw) : null,
      model: "auto",
      quality: qual,
      guidance: 1.5,
      mouth_restore: true,
      target_fps: fps,
    });
    toast("✓ Đã đưa vào hàng đợi Lip-sync GPU!", true);
    refreshLipsync();
  } catch (e) {
    btn.disabled = false;
    toast(e.message);
  }
};

$("#lsJobsList").onclick = async e => {
  const b = e.target.closest("[data-ls-job]"); if (!b || b.disabled) return;
  const act = b.dataset.lsJob, id = b.dataset.jid;
  b.disabled = true;
  try {
    if (act === "send-bg") {
      await api("/api/lipsync/send-to-bg", { id, product: st.product });
      toast("✓ Đã đẩy video Lip-sync sang hàng đợi Tách nền RVM Pro!", true);
      st.kind = "bg"; lsSet("tachKind", "bg"); drawTabs();
      return;
    }
    if (act === "keep") {
      await api("/api/lipsync/keep", { id, product: st.product });
      toast("✓ Đã lưu video Lip-sync vào kho clip (OUTPUTS/LIPSYNC).", true);
      refreshLipsync();
      return;
    }
    if (act === "open") {
      await api("/api/lipsync/open", { id });
      b.disabled = false;
    }
  } catch (err) {
    b.disabled = false;
    toast(err.message);
  }
};

loadProducts().then(drawTabs);
