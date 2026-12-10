import * as THREE from "/assets/vendor/three/three.module.min.js";
import { OrbitControls } from "/assets/vendor/three/OrbitControls.js";
import { GLTFLoader } from "/assets/vendor/three/GLTFLoader.js";

const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, m => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));

const st = {
  product: localStorage.getItem("s3d_product") || "basketballhamper",
  products: [],
  status: null,
  assets: null,
  props: [
    { uid: "p_init_1", kind: "laundry_basket", label: "🧺 Giỏ đựng đồ dây thừng trắng", pos: [0.0, 0.34, 0.0], rot: [0, 0, 0], scale: 1.0 },
    { uid: "p_init_2", kind: "mini_basketball", label: "🏀 Bóng rổ mini cam", pos: [0.34, 0.38, 0.08], rot: [0, 0, 18], scale: 1.0 },
  ],
  pollTimer: null,
};

function toast(msg, ok = false) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = msg;
  el.style.borderColor = ok ? "var(--ok)" : "var(--acc)";
  el.hidden = false;
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.hidden = true; }, 3800);
}

async function api(url, body) {
  const opt = body !== undefined
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  const r = await fetch(url, opt);
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.error) throw new Error(d.error || ("HTTP " + r.status));
  return d;
}

/* ==================== THREE.JS INTERACTIVE 9:16 3D VIEWPORT ==================== */
const vpHost = $("#s3dViewport");
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x131726);

const camera = new THREE.PerspectiveCamera(44, 9 / 16, 0.05, 40);
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.15;
vpHost.insertBefore(renderer.domElement, vpHost.firstChild);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 0.45;
controls.maxDistance = 6.5;

// Clean room lighting for Three.js preview
scene.add(new THREE.HemisphereLight(0xf6f8ff, 0x3b342b, 1.35));
const keyL = new THREE.DirectionalLight(0xfff3de, 1.5);
keyL.position.set(2.2, 2.6, 2.8);
scene.add(keyL);
const fillL = new THREE.DirectionalLight(0xcfe0ff, 0.65);
fillL.position.set(-2.4, 1.8, 2.0);
scene.add(fillL);

// Architectural reference guide (white door silhouette + hardwood floor grid — matches Blender Z-up -> Three Y-up!)
const roomGroup = new THREE.Group();
const grid = new THREE.GridHelper(4.0, 16, 0x3f4c73, 0x242c44);
roomGroup.add(grid);
const doorMesh = new THREE.Mesh(
  new THREE.BoxGeometry(0.82, 2.03, 0.045),
  new THREE.MeshStandardMaterial({ color: 0xd9d7d2, roughness: 0.65, transparent: true, opacity: 0.72 }),
);
doorMesh.position.set(0, 1.015, -0.023);
roomGroup.add(doorMesh);
scene.add(roomGroup);

const productGroup = new THREE.Group();
const propsGroup = new THREE.Group();
scene.add(productGroup, propsGroup);

const loader = new GLTFLoader();
const glbCache = new Map();

function resizeViewport() {
  const w = vpHost.clientWidth || 380;
  const h = vpHost.clientHeight || Math.round(w * 16 / 9);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
}
new ResizeObserver(resizeViewport).observe(vpHost);
resizeViewport();

// Convert Blender (X, Y_front, Z_up) -> Three.js (X, Y_up=Z, Z_front=Y)
// Note: Blender glTF export with export_yup=True maps Blender (x, y, z) -> Three (x, z, -y)
// So rotating exported GLB by +180° around Y aligns Blender +Y front -> Three +Z front!
function setCameraBlender(azDeg, elDeg, dist, tz = 1.25, tx = 0, ty = 0.14) {
  const az = THREE.MathUtils.degToRad(azDeg);
  const el = THREE.MathUtils.degToRad(elDeg);
  // Target in Three.js coords: (-tx, tz, ty) so viewer's left/right matches Blender!
  controls.target.set(-tx, tz, ty);
  const cx = -tx - dist * Math.cos(el) * Math.sin(az);
  const cz = ty + dist * Math.cos(el) * Math.cos(az);
  const cy = Math.max(0.08, tz + dist * Math.sin(el));
  camera.position.set(cx, cy, cz);
  controls.update();
  updateCamHud();
}

function getCameraBlender() {
  const off = new THREE.Vector3().subVectors(camera.position, controls.target);
  const dist = Math.max(0.4, off.length());
  const el = THREE.MathUtils.radToDeg(Math.asin(THREE.MathUtils.clamp(off.y / dist, -0.99, 0.99)));
  const az = THREE.MathUtils.radToDeg(Math.atan2(-off.x, off.z));
  return {
    tx: +(-controls.target.x).toFixed(3),
    ty: +(controls.target.z).toFixed(3),
    tz: +(controls.target.y).toFixed(3),
    azimuth: +az.toFixed(1),
    elevation: +el.toFixed(1),
    distance: +dist.toFixed(2),
    fov: Math.round(camera.fov),
  };
}

function updateCamHud() {
  const c = getCameraBlender();
  const hud = $("#s3dCamHud");
  if (hud) hud.textContent = `Az ${c.azimuth}° · El ${c.elevation}° · ${c.distance}m · Z ${c.tz}m`;
}
controls.addEventListener("change", updateCamHud);

function animate() {
  requestAnimationFrame(animate);
  controls.update();
  renderer.render(scene, camera);
}
animate();

async function loadGlbCached(url) {
  if (glbCache.has(url)) return glbCache.get(url).clone(true);
  const gltf = await new Promise((res, rej) => loader.load(url, res, undefined, rej));
  glbCache.set(url, gltf.scene);
  return gltf.scene.clone(true);
}

async function refreshViewportModel() {
  const loading = $("#s3dLoading");
  if (!st.status?.ready) {
    loading.hidden = false;
    loading.textContent = "Cài Blender 1-click ở trên để xem mô hình 3D";
    return;
  }
  loading.hidden = false;
  loading.textContent = "Đang nạp mô hình 3D…";
  productGroup.clear();
  const val = $("#s3dModel")?.value || "tpl:basketballhamper_oak";
  const state = $("#s3dState")?.value || "loaded";
  const env = $("#s3dEnv")?.value || "bedroom_door";
  doorMesh.visible = (env === "bedroom_door" || env === "dorm_room");
  let url = "";
  if (val.startsWith("custom:")) {
    url = `/api/3d/glb?asset_id=${encodeURIComponent(val.slice(7))}&product=${encodeURIComponent(st.product)}`;
  } else {
    url = `/api/3d/glb?kind=${encodeURIComponent(val.replace(/^tpl:/, ""))}&state=${encodeURIComponent(state)}`;
  }
  try {
    const obj = await loadGlbCached(url);
    obj.rotation.y = Math.PI; // align Blender +Y front -> Three +Z front
    productGroup.add(obj);
    loading.hidden = true;
  } catch (e) {
    loading.textContent = "Không tải được GLB: " + e.message;
  }
  refreshViewportProps();
}

async function refreshViewportProps() {
  propsGroup.clear();
  if (!st.status?.ready) return;
  for (const p of st.props) {
    const url = p.kind === "custom" && p.asset_id
      ? `/api/3d/glb?asset_id=${encodeURIComponent(p.asset_id)}&product=${encodeURIComponent(st.product)}`
      : `/api/3d/glb?kind=${encodeURIComponent(p.kind)}&prop=1`;
    try {
      const obj = await loadGlbCached(url);
      // Place in Three.js space matching Blender coords (x, y, z) -> Three (-x, z, y)
      const [bx, by, bz] = p.pos || [0, 0.34, 0];
      obj.position.set(-bx, bz, by);
      obj.rotation.set(
        THREE.MathUtils.degToRad((p.rot || [0, 0, 0])[0] || 0),
        Math.PI + THREE.MathUtils.degToRad((p.rot || [0, 0, 0])[2] || 0),
        THREE.MathUtils.degToRad((p.rot || [0, 0, 0])[1] || 0),
      );
      const sc = Number(p.scale || 1);
      obj.scale.set(sc, sc, sc);
      propsGroup.add(obj);
    } catch (_) { /* ignore missing preview */ }
  }
}

/* ==================== UI RENDERING & STATE SYNC ==================== */
async function loadProducts() {
  const d = await api("/api/products");
  st.products = d.products || [];
  if (!st.products.some(p => p.id === st.product)) {
    const savedProd = (() => { try { return localStorage.getItem("studioProduct") || ""; } catch { return ""; } })();
    st.product = st.products.find(p => p.id === savedProd)?.id || d.default || st.products[0]?.id || "";
  }
  const seg = $("#productSeg");
  seg.innerHTML = st.products.map(p =>
    `<button type="button" role="tab" class="${p.id === st.product ? "on" : ""}" data-pid="${esc(p.id)}">${esc(p.label)}</button>`
  ).join("");
  seg.onclick = e => {
    const b = e.target.closest("[data-pid]");
    if (!b) return;
    st.product = b.dataset.pid;
    localStorage.setItem("s3d_product", st.product);
    [...seg.children].forEach(c => c.classList.toggle("on", c.dataset.pid === st.product));
    refreshStatus(true);
  };
}

function populateSelectors() {
  const a = st.assets;
  if (!a) return;
  const mSel = $("#s3dModel");
  const prevM = mSel.value;
  const prodTpls = [...a.templates].sort((x, y) => ((y.products || []).includes(st.product) ? 1 : 0) - ((x.products || []).includes(st.product) ? 1 : 0));
  const customProds = (a.custom_assets || []).filter(c => c.role === "product");
  mSel.innerHTML = [
    `<optgroup label="Mẫu 3D chuẩn dựng sẵn (Parametric 1:1)">${prodTpls.map(t => `<option value="tpl:${esc(t.id)}">${esc(t.label)}</option>`).join("")}</optgroup>`,
    customProds.length ? `<optgroup label="Sản phẩm 3D bạn đã tải lên">${customProds.map(c => `<option value="custom:${esc(c.id)}">📦 ${esc(c.label)} (${esc(c.filename)})</option>`).join("")}</optgroup>` : "",
  ].join("");
  if (prevM && [...mSel.options].some(o => o.value === prevM)) mSel.value = prevM;

  const eSel = $("#s3dEnv");
  if (!eSel.options.length) {
    eSel.innerHTML = (a.environments || []).map(e => `<option value="${esc(e.id)}">${esc(e.label)}</option>`).join("");
  }
  syncStatesForModel();

  // Prop quick-add buttons (built-in + custom uploaded props!)
  const customProps = (a.custom_assets || []).filter(c => c.role !== "product");
  $("#s3dAddPropBtns").innerHTML = [
    ...(a.builtin_props || []).map(p => `<button type="button" data-add-prop="${esc(p.kind)}">+ ${esc(p.label)}</button>`),
    ...customProps.map(c => `<button type="button" data-add-custom="${esc(c.id)}">+ 📦 ${esc(c.label)}</button>`),
  ].join("");

  // Custom assets manager chips
  const caHost = $("#s3dCustomAssetsList");
  const allCustom = a.custom_assets || [];
  caHost.innerHTML = allCustom.length
    ? allCustom.map(c => `<span class="s3d-chip"><span>${c.role === "product" ? "🎯" : "📦"} ${esc(c.label)}</span><button type="button" data-del-asset="${esc(c.id)}" title="Xóa file 3D này">✕</button></span>`).join("")
    : `<span class="note">Chưa có file 3D tải lên cho sản phẩm này.</span>`;
}

function syncStatesForModel() {
  const val = $("#s3dModel").value || "";
  const sSel = $("#s3dState");
  if (val.startsWith("tpl:")) {
    const t = (st.assets?.templates || []).find(x => x.id === val.slice(4));
    const states = t?.states || [{ id: "loaded", label: "Mặc định" }];
    sSel.innerHTML = states.map(s => `<option value="${esc(s.id)}">${esc(s.label)}</option>`).join("");
    if (t?.default_camera) {
      const dc = t.default_camera;
      setCameraBlender(dc.azimuth, dc.elevation, dc.distance, dc.tz, dc.tx, dc.ty);
    }
  } else {
    sSel.innerHTML = `<option value="loaded">Mặc định (File 3D tùy chỉnh)</option>`;
    setCameraBlender(-26, 12, 1.55, 0.35, 0, 0.25);
  }
}

function renderPropsEditor() {
  const host = $("#s3dPropsList");
  if (!st.props.length) {
    host.innerHTML = `<p class="note" style="margin:8px 0 0">Chưa có vật phẩm phụ nào trong cảnh. Bấm các nút <b>+</b> ở trên để thả thêm!</p>`;
    return;
  }
  host.innerHTML = st.props.map((p, idx) => `
    <div class="s3d-prop-row" data-pidx="${idx}">
      <div class="s3d-prop-top">
        <b>${esc(p.label || p.kind)}</b>
        <button type="button" class="btn sm" data-rm-prop="${idx}">🗑 Bỏ</button>
      </div>
      <div class="s3d-prop-xyz">
        <label>Ngang X (m)<input type="number" step="0.05" data-pk="x" value="${p.pos[0]}"></label>
        <label>Sâu Y (m)<input type="number" step="0.05" data-pk="y" value="${p.pos[1]}"></label>
        <label>Cao Z (m)<input type="number" step="0.05" data-pk="z" value="${p.pos[2]}"></label>
        <label>Xoay (°)<input type="number" step="10" data-pk="rz" value="${(p.rot || [0, 0, 0])[2] || 0}"></label>
        <label>Tỉ lệ<input type="number" step="0.1" min="0.2" max="3" data-pk="scale" value="${p.scale ?? 1}"></label>
      </div>
    </div>`).join("");
}

function renderJobs() {
  const host = $("#s3dJobsHost");
  const jobs = st.status?.jobs || [];
  if (!jobs.length) {
    host.innerHTML = `<p class="note">Chưa có ảnh/video 3D nào trong phiên này. Xoay góc trên khung ngắm rồi bấm «Chụp góc đang xem» hoặc «Chụp bộ 6 góc chuẩn Ref».</p>`;
    return;
  }
  host.innerHTML = jobs.map(j => {
    const modeLabel = j.mode === "render_storyboard"
      ? "🎞 Storyboard 4 góc duyệt nhanh (0đ Muse)"
      : j.mode === "render_ecom_pack"
        ? "Bộ 6 ảnh Store + Thước căn QA"
        : j.mode === "render_pack6"
          ? "Bộ 6 góc chuẩn Ref"
          : j.mode === "render_video"
            ? "Video 3D 30fps"
            : "Ảnh góc tùy chỉnh";
    const head = `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
      <b>🧊 ${esc(modeLabel)} · ${esc(j.product)}</b>
      <span class="note">${esc(j.stage || j.status)}${j.device ? ` · ${esc(j.device)}` : ""}${j.elapsed_sec ? ` · ${j.elapsed_sec}s` : ""}</span>
    </div>`;
    if (j.status === "queued" || j.status === "running") {
      return `<div class="s3d-prop-row">${head}<div class="s3d-pbar"><i style="width:${j.percent || 10}%"></i></div></div>`;
    }
    if (j.status === "error") {
      return `<div class="s3d-prop-row">${head}<p class="note" style="color:#f87171;margin:0">⚠ ${esc(j.error || "Render thất bại")}</p></div>`;
    }
    const items = (j.files || []).map(f => {
      const cam = f.camera && Object.keys(f.camera).length ? f.camera : null;
      const camBtn = cam
        ? `<button type="button" class="btn sm" data-jump-cam="${esc(JSON.stringify(cam))}" style="margin-top:4px">🎯 Đưa góc này lên khung ngắm</button>`
        : "";
      return `
      <div class="s3d-shot">
        ${f.video
          ? `<video src="${esc(f.url)}" controls muted loop playsinline></video>`
          : `<a href="${esc(f.url)}" target="_blank" rel="noopener"><img src="${esc(f.url)}" alt="${esc(f.label)}"></a>`}
        <div class="cap"><b>${esc(f.label)}</b><a href="${esc(f.url)}" download="${esc(f.name)}" style="color:var(--acc);text-decoration:none">⬇ Tải ${esc(f.name)}</a>${camBtn}</div>
      </div>`;
    }).join("");
    const qa = j.result?.storyboard_sheet || j.result?.contact_sheet;
    const qaCaption = j.mode === "render_storyboard"
      ? `🎞 <b>Storyboard Preview 4 góc (0đ Muse)</b> — duyệt bố cục &amp; góc quay xong bấm «🎯 Đưa góc này lên khung ngắm» rồi chụp HD 1080p!`
      : `📏 <b>Contact Sheet QA có thước căn ngang</b> (Mép cửa · Đáy bảng · Tay nắm · Đáy túi) — bấm ảnh để soi lớn.${j.result?.blend_file ? " · Đã lưu sẵn file <code>_master.blend</code>." : ""}`;
    const qaHtml = qa
      ? `<div style="margin:8px 0 6px"><a href="${esc(qa.url)}" target="_blank" rel="noopener" title="Mở phóng to bảng duyệt góc"><img src="${esc(qa.url)}" alt="Contact Sheet" style="width:100%;border-radius:10px;border:1px solid var(--acc);display:block"></a><div class="note" style="margin-top:4px">${qaCaption}</div></div>`
      : "";
    return `<div class="s3d-prop-row">${head}
      ${qaHtml}
      <div class="s3d-gallery">${items}</div>
      ${j.muse_attached ? `<p class="saved" style="margin:6px 0 0">✓ Đã lưu vào kho &amp; khóa làm Ảnh Ref cho Muse!</p>` : j.kept ? `<p class="saved" style="margin:6px 0 0">✓ Đã lưu vào kho clip sản phẩm (01_product/3d_stage).</p>` : ""}
      <div class="row" style="margin-top:6px;flex-wrap:wrap">
        <button type="button" class="btn sm pri" data-jact="muse" data-jid="${esc(j.id)}">✨ Lưu kho &amp; Gắn làm Ref cho Muse</button>
        <button type="button" class="btn sm" data-jact="keep" data-jid="${esc(j.id)}">➕ Lưu vào kho clip</button>
        <button type="button" class="btn sm" data-jact="open" data-jid="${esc(j.id)}">📂 Mở thư mục</button>
      </div>
    </div>`;
  }).join("");
}

async function refreshStatus(reloadModel = false) {
  clearTimeout(st.pollTimer);
  try {
    const d = await api(`/api/3d/status?product=${encodeURIComponent(st.product)}`);
    st.status = d;
    st.assets = d.assets;
    const badge = $("#s3dStatusBadge");
    const instBtn = $("#s3dInstallBtn");
    const instBar = $("#s3dInstallBar");

    if (d.ready) {
      badge.className = "s3d-badge ok";
      badge.textContent = `✓ ${d.blender_version || "Blender 4.2"} · GPU sẵn sàng`;
      instBtn.hidden = true;
      instBar.hidden = true;
    } else if (d.install?.state === "installing") {
      badge.className = "s3d-badge warn";
      badge.textContent = `⏳ Đang cài Blender (${d.install.percent || 5}%)`;
      instBtn.hidden = true;
      instBar.hidden = false;
      $("#s3dInstallStage").textContent = d.install.stage || "Đang tải Blender…";
      $("#s3dInstallFill").style.width = `${d.install.percent || 5}%`;
    } else {
      badge.className = "s3d-badge warn";
      badge.textContent = "⚠ Chưa cài Blender";
      instBtn.hidden = false;
      instBar.hidden = true;
    }

    populateSelectors();
    renderPropsEditor();
    renderJobs();
    if (reloadModel && d.ready) refreshViewportModel();

    const busy = d.install?.state === "installing" || (d.jobs || []).some(j => j.status === "queued" || j.status === "running");
    if ($("#s3dBtnStoryboard")) $("#s3dBtnStoryboard").disabled = !d.ready || d.busy;
    $("#s3dBtnSingle").disabled = !d.ready || d.busy;
    $("#s3dBtnPack6").disabled = !d.ready || d.busy;
    $("#s3dBtnEcomPack").disabled = !d.ready || d.busy;
    $("#s3dBtnVideo").disabled = !d.ready || d.busy;
    $("#s3dRunNote").textContent = !d.ready
      ? "Bấm nút «⬇ Cài Blender 4.2 LTS 1-click» ở góc trên bên phải trước khi render."
      : d.busy ? "⏳ Blender GPU đang render — tự động cập nhật tiến độ…" : "✓ Sẵn sàng render 1080×1920 trên GPU RTX OptiX/CUDA.";

    if (busy) st.pollTimer = setTimeout(() => refreshStatus(false), 1600);
  } catch (e) {
    st.pollTimer = setTimeout(() => refreshStatus(false), 3500);
  }
}

/* ==================== EVENT WIRING ==================== */
$("#s3dPresets").onclick = e => {
  const b = e.target.closest("[data-cam]");
  if (!b) return;
  const [az, el, dist, tz] = b.dataset.cam.split(",").map(Number);
  setCameraBlender(az, el, dist, tz);
};

$("#s3dModel").onchange = () => { syncStatesForModel(); refreshViewportModel(); };
$("#s3dState").onchange = () => refreshViewportModel();
$("#s3dEnv").onchange = () => refreshViewportModel();
$("#s3dAspect").onchange = () => {
  const ar = $("#s3dAspect").value || "9:16";
  vpHost.style.aspectRatio = ar === "1:1" ? "1/1" : ar === "4:5" ? "4/5" : "9/16";
  const lbl = $("#s3dAspectHud");
  if (lbl) lbl.textContent = ar === "1:1" ? "1:1 Store Square" : ar === "4:5" ? "4:5 Store Portrait" : "9:16 Reels Safe";
  resizeViewport();
};

$("#s3dAddPropBtns").onclick = e => {
  const bp = e.target.closest("[data-add-prop]");
  const cp = e.target.closest("[data-add-custom]");
  if (bp) {
    const meta = (st.assets?.builtin_props || []).find(x => x.kind === bp.dataset.addProp);
    if (!meta) return;
    st.props.push({
      uid: "p_" + Date.now(),
      kind: meta.kind,
      label: meta.label,
      pos: [...meta.default_pos],
      rot: [...meta.default_rot],
      scale: meta.default_scale ?? 1.0,
    });
  } else if (cp) {
    const meta = (st.assets?.custom_assets || []).find(x => x.id === cp.dataset.addCustom);
    if (!meta) return;
    st.props.push({
      uid: "p_" + Date.now(),
      kind: "custom",
      asset_id: meta.id,
      label: "📦 " + meta.label,
      pos: [0.28, 0.36, 0.0],
      rot: [0, 0, 0],
      scale: 1.0,
      height_m: meta.height_m || 0.35,
      mount: meta.mount || "floor",
    });
  } else return;
  renderPropsEditor();
  refreshViewportProps();
  toast("✓ Đã thả vật phẩm vào cảnh 3D!", true);
};

$("#s3dPropsList").onclick = e => {
  const rm = e.target.closest("[data-rm-prop]");
  if (!rm) return;
  st.props.splice(+rm.dataset.rmProp, 1);
  renderPropsEditor();
  refreshViewportProps();
};

$("#s3dPropsList").onchange = e => {
  const inp = e.target.closest("[data-pk]");
  const row = e.target.closest("[data-pidx]");
  if (!inp || !row) return;
  const p = st.props[+row.dataset.pidx];
  if (!p) return;
  const v = parseFloat(inp.value);
  if (!Number.isFinite(v)) return;
  const k = inp.dataset.pk;
  if (k === "x") p.pos[0] = v;
  else if (k === "y") p.pos[1] = v;
  else if (k === "z") p.pos[2] = v;
  else if (k === "rz") p.rot = [p.rot?.[0] || 0, p.rot?.[1] || 0, v];
  else if (k === "scale") p.scale = Math.max(0.1, Math.min(4.0, v));
  refreshViewportProps();
};

$("#s3dPickUpload").onclick = () => {
  const inp = document.createElement("input");
  inp.type = "file";
  inp.accept = ".glb,.gltf,.obj,.fbx,.stl";
  inp.onchange = async () => {
    const file = inp.files?.[0];
    if (!file) return;
    const stEl = $("#s3dUpStatus");
    stEl.textContent = `⏳ Đang tải ${file.name} lên và chuẩn hóa 3D…`;
    try {
      const r = await fetch("/api/3d/upload", {
        method: "POST",
        headers: {
          "X-Filename": encodeURIComponent(file.name),
          "X-Product": encodeURIComponent(st.product),
          "X-Role": $("#s3dUpRole").value || "prop",
          "X-Label": encodeURIComponent($("#s3dUpLabel").value || ""),
          "X-Height": String($("#s3dUpHeight").value || "0.35"),
          "X-Mount": $("#s3dUpMount").value || "floor",
        },
        body: file,
      });
      const d = await r.json();
      if (!r.ok || d.error) throw new Error(d.error || "Upload lỗi");
      stEl.textContent = `✓ Đã nạp thành công "${d.asset.label}"!`;
      $("#s3dUpLabel").value = "";
      toast(`✓ Đã thêm vật phẩm 3D "${d.asset.label}"!`, true);
      await refreshStatus(false);
    } catch (err) {
      stEl.textContent = "⚠ " + err.message;
      toast(err.message);
    }
  };
  inp.click();
};

$("#s3dCustomAssetsList").onclick = async e => {
  const b = e.target.closest("[data-del-asset]");
  if (!b) return;
  if (!confirm("Xóa file 3D này khỏi kho?")) return;
  try {
    await api("/api/3d/assets/delete", { product: st.product, id: b.dataset.delAsset });
    toast("Đã xóa file 3D.");
    refreshStatus(false);
  } catch (err) { toast(err.message); }
};

$("#s3dInstallBtn").onclick = async () => {
  try {
    await api("/api/3d/install", {});
    toast("Đã bắt đầu tải Blender 4.2 LTS (~385 MB)…", true);
    refreshStatus(false);
  } catch (err) { toast(err.message); }
};

function buildRenderPayload(mode) {
  const val = $("#s3dModel").value || "tpl:basketballhamper_oak";
  const [engine, samplesStr] = ($("#s3dQuality").value || "cycles:48").split(":");
  const aspect = $("#s3dAspect")?.value || (mode === "render_ecom_pack" ? "1:1" : "9:16");
  const body = {
    async: true,
    mode,
    product: st.product,
    aspect,
    env: $("#s3dEnv").value || "bedroom_door",
    variant_state: $("#s3dState").value || "loaded",
    engine,
    samples: mode === "render_storyboard" ? 14 : (Number(samplesStr) || 48),
    camera: getCameraBlender(),
    motion: $("#s3dMotion").value || "orbit_arc",
    duration: $("#s3dMotion").value === "turntable" ? 4.0 : 3.0,
    fps: 30,
    save_blend: mode === "render_ecom_pack",
    save_src_master: mode === "render_ecom_pack",
    props: st.props.map(({ kind, asset_id, pos, rot, scale, height_m, mount }) => ({ kind, asset_id, pos, rot, scale, height_m, mount })),
  };
  if (val.startsWith("custom:")) body.custom_asset_id = val.slice(7);
  else body.template = val.replace(/^tpl:/, "");
  return body;
}

async function triggerRender(mode) {
  try {
    await api("/api/3d/render", buildRenderPayload(mode));
    toast("✓ Đã đưa tác vụ render 3D lên GPU Blender!", true);
    refreshStatus(false);
  } catch (err) { toast(err.message); }
}

if ($("#s3dBtnStoryboard")) $("#s3dBtnStoryboard").onclick = () => triggerRender("render_storyboard");
$("#s3dBtnSingle").onclick = () => triggerRender("render_single");
$("#s3dBtnPack6").onclick = () => triggerRender("render_pack6");
$("#s3dBtnEcomPack").onclick = () => triggerRender("render_ecom_pack");
$("#s3dBtnVideo").onclick = () => triggerRender("render_video");

$("#s3dJobsHost").onclick = async e => {
  const jc = e.target.closest("[data-jump-cam]");
  if (jc) {
    try {
      const c = JSON.parse(jc.dataset.jumpCam);
      setCameraBlender(c.azimuth ?? 0, c.elevation ?? 4, c.distance ?? 2.3, c.tz ?? 1.22, c.tx ?? 0, c.ty ?? 0.14);
      toast("✓ Đã nhảy khung ngắm 3D tới góc Storyboard vừa chọn — bấm «📸 Chụp góc đang xem» để render HD!", true);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (_) { }
    return;
  }
  const b = e.target.closest("[data-jact]");
  if (!b || b.disabled) return;
  const act = b.dataset.jact, id = b.dataset.jid;
  b.disabled = true;
  try {
    if (act === "muse" || act === "keep") {
      const res = await api("/api/3d/keep", { id, attach_muse: act === "muse" });
      toast(act === "muse"
        ? `✓ Đã lưu ${res.saved_files?.length || 0} file vào kho & gắn làm Ref cho Muse!`
        : `✓ Đã lưu ${res.saved_files?.length || 0} file vào kho clip sản phẩm!`, true);
      refreshStatus(false);
    } else if (act === "open") {
      await api("/api/3d/open", { id });
      b.disabled = false;
    }
  } catch (err) {
    b.disabled = false;
    toast(err.message);
  }
};

loadProducts().then(() => refreshStatus(true));
