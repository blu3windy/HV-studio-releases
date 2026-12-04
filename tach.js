/* HV Studio - mục TÁCH (/tach): tách nền (giữ người, nền trong suốt) và tách chữ (xóa chữ chèn) cho video/ảnh.
   Dùng chung hàng đợi của text_erase.py qua /api/easy/erase*. Kết quả tự vào kho clip của sản phẩm đang chọn. */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const lsGet = k => { try { return localStorage.getItem(k) || "" } catch (e) { return "" } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v) } catch (e) { } };
const TYPES = [".mp4", ".mov", ".mkv", ".m4v", ".webm", ".jpg", ".jpeg", ".png", ".webp"];
const IMAGE = /\.(jpe?g|png|webp)$/i;
const st = { kind: new URLSearchParams(location.search).get("k") === "text" ? "text" : lsGet("tachKind") || "bg", product: "", products: [], timer: null };
const NOTE = {
  bg: d => d.bg ? "Tách nền chạy trên máy này, không cần mạng. Video 10 giây mất khoảng 1 phút. Người đứng rõ trên nền gọn thì tách sạch nhất." : "Máy này chưa có bộ tách nền (thiếu mô hình u2net_human_seg). Cài lại bản mới của app.",
  text: d => ({ pro: "✓ Dùng bộ xóa chữ xịn trên card đồ họa. Làm kỹ nên chậm: video 15 giây mất khoảng 10 phút. Ảnh dùng bản nhanh.", fast: "Đang dùng bản nhanh: chỗ xóa hơi mờ.", "": d.image ? "Video chưa xóa chữ được trên máy này, ảnh thì được." : "Máy này chưa xóa chữ được." })[d.mode]
};

let toastT;
function toast(msg, good) { const t = $("#toast"); t.textContent = msg; t.className = "toast" + (good ? " good" : ""); t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => t.hidden = true, 4500) }
async function api(path, body) {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ product: st.product, ...body }) } : {});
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

/* ---------- sản phẩm: kết quả lưu vào kho của sản phẩm này ---------- */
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
  $("#productSeg").hidden = st.products.length < 2;
  $("#productSeg").innerHTML = st.products.map(p => `<button type="button" data-p="${esc(p.id)}" class="${p.id === st.product ? "on" : ""}">${esc(p.label)}</button>`).join("");
}
$("#productSeg").onclick = e => { const b = e.target.closest("button[data-p]"); if (!b) return; st.product = b.dataset.p; lsSet("studioProduct", st.product); drawProducts() };

/* ---------- chọn loại việc ---------- */
function drawTabs() {
  document.querySelectorAll(".tabs button").forEach(b => { b.classList.toggle("on", b.dataset.k === st.kind); b.setAttribute("aria-selected", b.dataset.k === st.kind) });
  $("#pick").textContent = st.kind === "bg" ? "➕ Chọn video hoặc ảnh có người" : "➕ Chọn video hoặc ảnh có chữ";
  $("#list").replaceChildren();
  refresh();
}
document.querySelector(".tabs").onclick = e => { const b = e.target.closest("button[data-k]"); if (!b || b.dataset.k === st.kind) return; st.kind = b.dataset.k; lsSet("tachKind", st.kind); drawTabs() };

/* ---------- thêm file ---------- */
async function add(files) {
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
drop.ondragover = e => { e.preventDefault(); $("#drop").classList.add("dragging") };
drop.ondragleave = e => { if (!drop.contains(e.relatedTarget)) $("#drop").classList.remove("dragging") };
drop.ondrop = e => { e.preventDefault(); $("#drop").classList.remove("dragging"); add([...e.dataTransfer.files]) };
for (const type of ["dragover", "drop"]) addEventListener(type, e => e.preventDefault());

/* ---------- danh sách việc ---------- */
async function refresh() {
  clearTimeout(st.timer);
  const kind = st.kind;
  let d;
  try { d = await api("/api/easy/erase?kind=" + kind) } catch (e) { st.timer = setTimeout(refresh, 3000); return }
  if (kind !== st.kind) return;
  $("#modeNote").textContent = NOTE[kind](d);
  $("#pick").disabled = kind === "bg" ? !d.bg : !(d.mode || d.image);
  const host = $("#list"), ids = new Set(d.jobs.map(j => j.id));
  [...host.children].forEach(el => { if (!ids.has(el.dataset.id)) el.remove() });
  d.jobs.forEach((j, i) => {   // chỉ vẽ lại thẻ đổi trạng thái: video đang xem không bị giật về đầu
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

loadProducts().then(drawTabs);
