/* "Dựng lại cảnh bằng AI": một hộp, một nút. Dùng chung cho trang đơn giản (easy.js) và trang Nâng cao.
   Bên dưới vẫn là đường cũ: AI trên máy viết prompt vào flow → canvas 26Flow (chạy ẩn) đẩy sang Muse → file về Studio.
   Người dùng chỉ: bấm Bắt đầu → duyệt ảnh 1 lần → bấm "Dùng cho cảnh này".
   StudioAI.open({project, product, scenes:[chỉ số], beforeStart(), onJobs(), apply(scene{a,b}, outputId), applied(), setup(), advanced()}) */
window.StudioAI = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const sleep = ms => new Promise(ok => setTimeout(ok, ms));
  const STEPS = ["AI xem cảnh mẫu và viết yêu cầu", "Muse vẽ ảnh", "Bạn duyệt ảnh", "Muse tạo video", "Chọn video cho cảnh"];
  const css = document.createElement("style");
  css.textContent = `
#saiRoot{position:fixed;inset:0;z-index:9000;background:#05060ccc;display:flex;align-items:center;justify-content:center;padding:16px;color:#eef0fa;font:14px/1.45 system-ui,"Segoe UI",sans-serif}
#saiRoot.sai-off{left:-300vw;right:300vw;pointer-events:none}
#saiRoot .sai-box{width:min(640px,100%);max-height:100%;display:flex;flex-direction:column;background:#161826;border:1px solid #33364d;border-radius:16px;box-shadow:0 24px 70px #000a;overflow:hidden;outline:0}
#saiRoot.sai-detail .sai-box{width:min(1500px,100%);height:100%}
#saiRoot header{display:flex;gap:12px;align-items:center;padding:14px 18px;border-bottom:1px solid #2a2d42}
#saiRoot header h3{margin:0;font-size:18px;flex:1;color:inherit}
#saiRoot .sai-body{padding:16px 18px;overflow:auto;flex:0 1 auto}
#saiRoot.sai-detail .sai-body{flex:none;max-height:34%}
#saiRoot button,#saiRoot select,#saiRoot textarea{font:inherit;color:#eef0fa;background:#232639;border:1px solid #3a3e58;border-radius:9px}
#saiRoot button{padding:8px 13px;cursor:pointer}
#saiRoot button:disabled{opacity:.45;cursor:default}
#saiRoot button.sai-main{display:block;width:100%;padding:13px;border:0;font-weight:700;font-size:16px;background:linear-gradient(90deg,#7c5cff,#22b8e8);color:#fff}
#saiRoot button.sai-link{background:none;border:0;padding:4px 0;color:#9fb4ff;text-decoration:underline}
#saiRoot textarea{width:100%;box-sizing:border-box;padding:10px;resize:vertical}
#saiRoot select{padding:5px 8px}
#saiRoot .sai-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px}
#saiRoot .sai-note{color:#a9adc6;font-size:13px;margin:8px 0}
#saiRoot .sai-warn{border:1px solid #b9812f;background:#3a2c14;border-radius:10px;padding:11px 13px;margin:0 0 12px}
#saiRoot .sai-frames{display:flex;gap:8px;margin-bottom:12px}
#saiRoot .sai-frames img{height:150px;border-radius:9px;background:#000}
#saiRoot ol{list-style:none;margin:0 0 6px;padding:0}
#saiRoot li{display:flex;gap:10px;align-items:center;padding:6px 0;color:#8489a6}
#saiRoot li i{font-style:normal;width:24px;height:24px;border-radius:50%;display:grid;place-items:center;border:1px solid #454a68;flex:none}
#saiRoot li.on{color:#fff;font-weight:650}#saiRoot li.on i{border-color:#7c5cff;background:#7c5cff}
#saiRoot li.done{color:#c9cde2}#saiRoot li.done i{background:#1f7a4d;border-color:#1f7a4d}
#saiRoot [hidden]{display:none}
#saiOld figure video,#saiOld figure img{aspect-ratio:auto;height:210px}
#saiRoot .sai-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin:0 0 12px}
#saiRoot figure{margin:0;display:flex;flex-direction:column;gap:6px}
#saiRoot figure img,#saiRoot figure video{width:100%;aspect-ratio:9/16;object-fit:contain;background:#000;border-radius:10px}
#saiRoot figure img{cursor:zoom-in}
#saiZoom{position:fixed;inset:0;z-index:9100;background:#000e;display:grid;place-items:center;cursor:zoom-out}#saiZoom img{max-width:96vw;max-height:96vh}
#saiCanvas{flex:1;min-height:0;position:relative}
#saiCanvas iframe{position:absolute;left:-300vw;top:0;width:1200px;height:800px;border:0;background:#0c0d12}
#saiRoot.sai-detail #saiCanvas iframe{left:0;width:100%;height:100%}
#saiRoot:not(.sai-detail) #saiCanvas{flex:none;height:0;overflow:hidden}
#saiChip{position:fixed;right:16px;bottom:16px;z-index:8999;padding:11px 16px;border-radius:999px;border:0;background:#7c5cff;color:#fff;font:600 14px system-ui;box-shadow:0 8px 26px #0008;cursor:pointer}`;
  document.head.append(css);

  let run = null, root, body, chip, timer;

  async function request(path, data) {
    const url = data ? path : path + (path.includes("?") ? "&" : "?") + "product=" + encodeURIComponent(run.o.product);
    const r = await fetch(url, data ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ product: run.o.product, ...data }) } : { cache: "no-store" });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.error) throw Error(j.error || "Studio không trả lời.");
    return j;
  }
  const view = () => request("/api/easy/ai?name=" + encodeURIComponent(run.o.project));
  const sameScene = (a, b) => Math.abs(a.a - b.a) < .01 && Math.abs(a.b - b.b) < .01;
  const myScenes = v => run.times.map(t => v.scenes.find(s => sameScene(s, t))).filter(Boolean);
  const title = () => run.o.scenes.length === 1 ? "cảnh " + (run.o.scenes[0] + 1) : run.o.scenes.length + " cảnh";
  const busy = () => run && ["writing", "images", "videos", "redo"].includes(run.phase);
  const stepOf = () => ({ writing: 0, images: 1, redo: 1, review: 2, videos: 3, done: 4 })[run.phase] ?? run.step ?? 0;

  function mount() {
    root = document.createElement("div"); root.id = "saiRoot";
    root.innerHTML = `<div class="sai-box" role="dialog" aria-modal="true" aria-label="Dựng lại cảnh bằng AI" tabindex="-1"><header><h3></h3><button type="button" data-sai="hide" aria-label="Đóng">✕</button></header><div class="sai-body"></div><div id="saiCanvas"></div></div>`;
    document.body.append(root); body = root.querySelector(".sai-body");
    root.addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Escape") hide() });
    root.addEventListener("click", e => { const b = e.target.closest("[data-sai]"); if (b && !b.disabled) act(b.dataset.sai, b) });
    chip = document.createElement("button"); chip.type = "button"; chip.id = "saiChip"; chip.hidden = true; chip.onclick = show;
    document.body.append(chip);
  }
  function show() { root.classList.remove("sai-off"); chip.hidden = true; paint(); root.querySelector(".sai-box").focus() }
  function hide() {
    if (run && (busy() || run.phase === "review")) { root.classList.add("sai-off"); root.classList.remove("sai-detail"); paintChip() }
    else close();
  }
  function close() { clearInterval(timer); root?.remove(); chip?.remove(); document.getElementById("saiZoom")?.remove(); root = null; run = null }
  function paintChip() {
    if (!root || !root.classList.contains("sai-off")) return;
    chip.hidden = false;
    chip.textContent = run.phase === "review" ? `✨ ${title()}: ảnh xong, bấm để duyệt` : run.phase === "done" ? `✔ ${title()}: video xong, bấm để xem` : run.phase === "error" ? `⚠ ${title()}: bị dừng, bấm để xem` : `✨ Đang dựng ${title()} · bước ${stepOf() + 1}/5`;
  }
  function phase(name, extra = {}) {
    if (!run) return;
    run.step = stepOf(); Object.assign(run, { phase: name, since: Date.now(), msg: "" }, extra);
    if (name === "done" || name === "error") clearInterval(timer);
    paint(); paintChip();
  }

  function steps() {
    const now = stepOf();
    return `<ol>${STEPS.map((s, i) => `<li class="${run.phase !== "error" && i === now ? "on" : i < now ? "done" : ""}"><i>${i < now ? "✓" : i + 1}</i>${s}</li>`).join("")}</ol>`;
  }
  const detailLink = () => run.frame ? `<button type="button" class="sai-link" data-sai="detail">${root.classList.contains("sai-detail") ? "Ẩn chi tiết kỹ thuật" : "Xem chi tiết kỹ thuật (flow)"}</button>` : "";
  function outputsHtml(scenes, label, pickOne) {   // pickOne=false: cảnh chỉ có 1 kết quả thì không cần nút riêng (đã có nút lớn bên dưới)
    const rows = scenes.filter(s => s.ai?.outputs?.length);
    return rows.map(s => `${scenes.length > 1 ? `<p><b>Cảnh ${s.i + 1}</b></p>` : label}<div class="sai-grid">${s.ai.outputs.map(o => `<figure>${o.img ? `<img src="${esc(o.thumb)}" alt="Ảnh AI">` : `<video src="/media/${esc(o.id)}.mp4" poster="${esc(o.thumb)}" controls muted loop playsinline preload="metadata"></video>`}
      ${pickOne || s.ai.outputs.length > 1 ? `<button type="button" data-sai="use" data-scene="${s.i}" data-id="${esc(o.id)}" ${o.using ? "disabled" : ""}>${o.using ? "✔ Đang dùng" : o.img ? "Dùng ảnh này" : "Dùng video này"}</button>` : ""}</figure>`).join("")}</div>`).join("");
  }
  const best = s => [...(s.ai?.outputs || [])].reverse().find(o => !o.img) || (s.ai?.outputs || []).at(-1);

  function paint() {
    if (!root || !run) return;
    root.querySelector("h3").textContent = "✨ Dựng lại " + title() + " bằng AI";
    root.querySelector("header button").textContent = busy() || run.phase === "review" ? "Ẩn (vẫn chạy)" : "✕";
    const p = run.phase;
    if (p === "setup") return paintSetup();
    if (p === "review") {
      body.innerHTML = `${steps()}<p class="sai-note">Bấm vào ảnh để phóng to. Ảnh lỗi (thừa tay/miệng, sai bao bì, sai người) thì bấm “Vẽ lại”.</p>
        <div class="sai-grid">${run.images.map(i => `<figure>${i.url ? `<img src="${esc(i.url)}" data-sai="zoom" alt="${esc(i.label)}">` : `<div class="sai-warn">${esc(i.error || "Chưa có ảnh")}</div>`}<button type="button" data-sai="redo" data-id="${esc(i.id)}">↻ Vẽ lại</button></figure>`).join("")}</div>
        <button type="button" class="sai-main" data-sai="ok" ${run.images.some(i => !i.url || i.error) ? "disabled" : ""}>✓ Ảnh ổn, tạo video</button>
        <div class="sai-row">${detailLink()}<span style="flex:1"></span><button type="button" data-sai="quit">Bỏ lượt này</button></div>`;
    } else if (p === "done") {
      body.innerHTML = `${outputsHtml(run.results, "")}
        <button type="button" class="sai-main" data-sai="useall">✓ Dùng cho ${title()}</button>
        <div class="sai-row"><button type="button" data-sai="again">↻ Tạo video khác từ ảnh này</button><button type="button" data-sai="restart">Viết lại từ đầu</button><span style="flex:1"></span>${detailLink()}</div>`;
    } else if (p === "error") {
      body.innerHTML = `${steps()}<div class="sai-warn">⚠ ${esc(run.error)}</div><button type="button" class="sai-main" data-sai="retry">↻ Thử lại từ chỗ đang dở</button>
        <div class="sai-row"><button type="button" data-sai="restart">Làm lại từ đầu</button><span style="flex:1"></span>${detailLink()}</div>`;
    } else {
      body.innerHTML = `${steps()}<p class="sai-note" id="saiMsg"></p><div class="sai-row"><button type="button" data-sai="stop">■ Dừng</button><span style="flex:1"></span>${detailLink()}</div>
        <p class="sai-note">Bạn làm việc khác được. Giữ tab này và cửa sổ muse.ai mở, đừng thu nhỏ cửa sổ Muse.</p>`;
      tick();
    }
    // nút vừa bấm bị vẽ lại thì đưa tiêu điểm về hộp, để phím Esc vẫn ăn
    if (!root.classList.contains("sai-off") && !root.contains(document.activeElement)) root.querySelector(".sai-box").focus();
  }

  function tick() {
    const el = root?.querySelector("#saiMsg"); if (!el || !busy()) return;
    const secs = Math.round((Date.now() - run.since) / 1000), clock = Math.floor(secs / 60) + ":" + String(secs % 60).padStart(2, "0");
    let text = run.msg, win = run.frame?.contentWindow;
    if (run.phase !== "writing" && win?.studioNodeStates) {
      const kind = run.phase === "videos" ? "video" : "image", all = win.studioNodeStates().filter(n => n.id.includes("_" + kind));
      text = `Đã xong ${all.filter(n => n.ready && n.status !== "error").length}/${all.length} ${kind === "video" ? "video (mỗi video khoảng 3–5 phút)" : "ảnh (khoảng 1 phút)"}`;
      if (win.studioMuseHidden) text = "⚠ Cửa sổ Muse đang bị che hoặc thu nhỏ. Đưa tab muse.ai ra trước để chạy tiếp.";
    }
    el.textContent = `${text} · ${clock}`;
  }

  async function paintSetup() {
    const mine = run;
    if (body.dataset.run === String(mine.id) && body.querySelector("#saiNotes")) return;
    body.dataset.run = mine.id;
    body.innerHTML = `<div id="saiWarn"></div><div class="sai-frames" id="saiFrames"></div><div id="saiOld"></div>
      <label for="saiNotes">Muốn khác video mẫu chỗ nào? <span class="sai-note">(để trống cũng được)</span></label>
      <textarea id="saiNotes" rows="3" placeholder="Ví dụ: người dẫn là nữ bác sĩ, cầm tuýp kem gần máy quay"></textarea>
      <div class="sai-row"><span class="sai-note">Cách soạn prompt:</span><select id="saiAgent"><option value="template">Mẫu có sẵn của Studio</option></select><button type="button" data-sai="refresh-agents">Dò lại AI</button></div>
      <div id="saiAgentStatus" class="sai-note" role="status"></div>
      <div class="sai-row"><button type="button" class="sai-main" data-sai="start" disabled>✨ Bắt đầu</button></div>
      <p class="sai-note">Mất khoảng 5 phút mỗi cảnh. Bạn chỉ cần duyệt ảnh 1 lần rồi chọn video.</p>
      <div class="sai-row">${mine.o.switchScope ? `<button type="button" class="sai-link" data-sai="scope">${esc(mine.o.switchLabel)}</button>` : ""}<span style="flex:1"></span>${mine.o.advanced ? '<button type="button" class="sai-link" data-sai="advanced">Cách thủ công (tự dán lệnh cho Muse)</button>' : ""}</div>`;
    body.querySelector("#saiNotes").value = mine.notes || "";
    const warn = (html) => { if (run === mine) body.querySelector("#saiWarn")?.insertAdjacentHTML("beforeend", `<div class="sai-warn">${html}</div>`) };
    let ok = true;
    let directMuse = null;
    try { directMuse = await fetch("/api/muse/browser/status", { cache: "no-store" }).then(r => r.json()); } catch (e) { }
    const directReady = Boolean(directMuse?.ok && directMuse.config?.enabled && directMuse.config?.has_proxy);
    if (directReady) {
      const ipTxt = directMuse.ip?.ok ? `IP ${directMuse.ip.ip} (${directMuse.ip.country})` : "IP Guard sẽ kiểm tra trước khi gửi";
      if (directMuse.chrome_running && directMuse.muse_tabs > 0) {
        body.querySelector("#saiWarn")?.insertAdjacentHTML("beforeend", `<div style="border:1px solid #1f7a4d;background:#102b1e;border-radius:10px;padding:9px 12px;margin:0 0 12px;font-size:12px">✔ <b>Kết nối thẳng Chrome Muse (không cần Extension)</b> · ${esc(ipTxt)} · ${directMuse.muse_tabs} tab muse.ai đang mở.</div>`);
      } else {
        body.querySelector("#saiWarn")?.insertAdjacentHTML("beforeend", `<div style="border:1px solid #35588a;background:#132136;border-radius:10px;padding:10px 12px;margin:0 0 12px;font-size:12px"><b>🌐 Chrome Muse (Proxy US · không cần Extension)</b> đã cấu hình sẵn (${esc(directMuse.config.proxy_masked)}).<br>Nếu lần đầu chưa đăng nhập muse.ai, bấm mở cửa sổ Chrome Muse để đăng nhập 1 lần:<div class="sai-row"><button type="button" data-sai="launch-muse">🚀 Mở Chrome Muse (Proxy US)</button><button type="button" data-sai="open-muse-settings">⚙ Cài đặt Proxy</button></div></div>`);
      }
    } else if (!document.documentElement.dataset.studioMuse) {
      ok = false;
      warn(`<b>Chưa cấu hình trình duyệt Muse (Proxy US).</b><br>Vào <b>Cài đặt → Muse</b> để dán Proxy US rồi bấm mở Chrome Muse (không cần cài Extension).<div class="sai-row"><button type="button" data-sai="open-muse-settings">⚙ Cài đặt Muse &amp; Proxy</button></div>`);
    }
    try {
      const v = await view(); if (run !== mine || mine.phase !== "setup") return;
      mine.times = mine.o.scenes.map(i => ({ a: v.scenes[i].a, b: v.scenes[i].b }));
      const old = myScenes(v);
      body.querySelector("#saiOld").innerHTML = outputsHtml(old, '<p><b>Kết quả đã tạo trước đó</b> — dùng luôn, hoặc bấm Bắt đầu để tạo mới.</p>', true);
      if (old.some(s => s.ai?.outputs?.length)) body.querySelector("#saiFrames").hidden = true;
      if (mine.o.scenes.length === 1) request(`/api/easy/ai-frames?name=${encodeURIComponent(mine.o.project)}&slot=${mine.o.scenes[0]}`).then(r => { if (run === mine) body.querySelector("#saiFrames")?.replaceChildren(...r.frames.map(u => Object.assign(new Image(), { src: u, alt: "Khung hình cảnh mẫu" }))) }).catch(() => { });
      const ready = await request("/api/easy/ai-ready");
      if (!ready.ready) { ok = false; warn(`<b>Chưa khai báo sản phẩm cho AI.</b><br>${esc(ready.why)}${mine.o.setup ? '<div class="sai-row"><button type="button" data-sai="setup">Khai báo sản phẩm</button></div>' : ""}`) }
      body.querySelector('[data-sai="start"]').disabled = !ok;
      await refreshAgents(mine);
    } catch (e) { warn(esc(e.message)) }
  }

  async function refreshAgents(mine, force = false) {
    const button = body.querySelector('[data-sai="refresh-agents"]'), info = body.querySelector("#saiAgentStatus");
    if (!button || button.disabled || !info) return;
    button.disabled = true;
    info.textContent = "Đang kiểm tra AI trên máy…";
    try {
      const {agents} = await request("/api/easy/ai-agents" + (force ? "?refresh=1" : ""));
      if (run !== mine || mine.phase !== "setup" || !info.isConnected) return;
      const pick = body.querySelector("#saiAgent");
      let saved = pick.value;
      if (!force) try { saved = localStorage.getItem("studioAiAgent") || saved } catch (e) { }
      pick.replaceChildren(new Option("Mẫu có sẵn của Studio", "template"), ...agents.filter(a => a.state === "ready").map(a => new Option(a.label, a.id)));
      if ([...pick.options].some(o => o.value === saved)) pick.value = saved;
      info.replaceChildren();
      for (const a of agents.filter(a => a.state !== "ready" && (a.id !== "antigravity" || a.state !== "missing"))) {
        const row = document.createElement("div");
        row.textContent = a.label + " · " + a.hint + " ";
        if (a.state === "login" || a.install) {
          const link = document.createElement("button");
          link.type = "button"; link.dataset.sai = "connect"; link.dataset.agent = a.id;
          link.textContent = a.state === "login" ? "Kết nối" : "Cài tự động";
          if (a.install) link.dataset.install = "1";
          row.append(link);
        }
        if (a.app_get) {   // người dùng tự cài app như mọi app thường; cài xong bấm "Dò lại AI"
          const app = document.createElement("a");
          app.href = a.app_get; app.target = "_blank"; app.rel = "noopener"; app.textContent = "Cài app " + a.app_name;
          row.append(app);
        }
        info.append(row);
      }
    } catch (e) {
      info.textContent = "Không kiểm tra được AI trên máy. Thử bấm Dò lại.";
    } finally { button.disabled = false; }
  }

  // Mở cửa sổ đăng nhập (hoặc cài rồi đăng nhập), hỏi lại tới khi AI đó sẵn sàng thì chọn luôn.
  async function connectAgent(mine, id, install) {
    const here = () => !!root && run === mine && mine.phase === "setup";
    const say = text => { const info = here() && body.querySelector("#saiAgentStatus"); if (info) info.insertAdjacentHTML("afterbegin", `<div class="sai-warn">${esc(text)}</div>`) };
    try { await request("/api/easy/setup/connect", { agent: id, install }) } catch (e) { return say(e.message) }
    say(install ? "Đang cài trong cửa sổ vừa mở. Cài xong thì đăng nhập, Studio tự nhận." : "Đăng nhập trong cửa sổ vừa mở. Xong Studio tự nhận.");
    for (let k = 0; k < 200 && here(); k++) {
      await sleep(3000);
      let list; try { list = (await request("/api/easy/ai-agents?refresh=1")).agents } catch (e) { continue }
      if (here() && list.some(a => a.id === id && a.state === "ready")) {
        try { localStorage.setItem("studioAiAgent", id) } catch (e) { }
        return refreshAgents(mine);
      }
    }
  }

  function friendly(message) {
    const m = String(message || "");
    if (/chưa nối|26Flow/i.test(m)) return "Trang này mất kết nối với tiện ích 26Flow. Tải lại trang (F5) bằng Chrome đã cài tiện ích rồi thử lại.";
    if (/did not confirm|not ready|not visible|upload control/i.test(m)) return "Muse không nhận được lệnh. Mở cửa sổ muse.ai cho hiện trên màn hình (không thu nhỏ) rồi bấm Thử lại.";
    if (/log ?in|sign ?in/i.test(m)) return "muse.ai đang chưa đăng nhập trong Chrome này. Đăng nhập rồi bấm Thử lại.";
    return m || "Muse dừng giữa chừng.";
  }

  async function canvas() {
    if (run.frame?.contentWindow?.studioLoaded) return run.frame.contentWindow;
    const mine = run, c = await request("/api/muse/product");
    const url = new URL("/26flow/app.html", document.baseURI);
    for (const [k, v] of Object.entries({ project: mine.o.project, scope: mine.scope, product: c.product_id, context: c.context_hash, scene: mine.o.scenes[0], parent_origin: location.origin })) url.searchParams.set(k, v);
    mine.frame?.remove();
    const frame = document.createElement("iframe"); frame.title = "Flow 26Flow"; frame.allow = "clipboard-write"; frame.src = url.href;
    root.querySelector("#saiCanvas").append(frame); mine.frame = frame;
    for (let i = 0; i < 600; i++) {
      await sleep(100); if (run !== mine) throw Error("Đã bỏ lượt này.");
      const win = frame.contentWindow;
      if (win?.studioLoaded) {
        const prepare = win.studioPrepareRun;
        // mỗi lần canvas tạo việc mới, trang đang mở phải nhận lại mã việc kẻo lần lưu sau ghi đè mất
        win.studioPrepareRun = async (...args) => { try { await mine.o.beforeJobs?.() } catch (e) { } const done = await prepare(...args); if (done) { try { await mine.o.onJobs?.() } catch (e) { } } else mine.prepareError = win.document.getElementById("runStatus")?.textContent; return done };
        return win;
      }
    }
    throw Error("Không mở được flow. Tải lại trang rồi thử lại.");
  }

  // mỗi lượt chạy có số riêng: bấm Dừng/Thử lại thì lượt cũ tự thoát, không chạy chồng
  function begin() {
    const mine = run, turn = mine.turn = (mine.turn || 0) + 1;
    mine.prepareError = ""; clearInterval(timer); timer = setInterval(tick, 1000);
    return () => run === mine && mine.turn === turn;
  }
  const resumePoint = () => !run.planned ? "writing" : run.phase === "videos" ? "videos" : "images";

  async function pipeline(from) {
    const mine = run, alive = begin();
    try {
      if (from === "writing") {
        phase("writing", { msg: "Đang lưu dự án…" });
        await mine.o.beforeStart?.();
        const r = await request("/api/easy/ai-plan", { name: mine.o.project, slots: mine.o.scenes, notes: mine.notes, agent: mine.agent });
        mine.scope = r.scope; mine.frame?.remove(); mine.frame = null;
        while (!r.ready) {
          const s = await request("/api/easy/ai-plan-status?task=" + r.task); if (!alive()) return;
          if (s.state === "error") throw Error(s.message);
          if (s.state !== "running") break;
          mine.msg = s.message; await sleep(2000);
        }
        mine.planned = true; from = "images";
      }
      if (from === "images") {
        phase("images", { msg: "Đang mở Muse…" });
        const win = await canvas(); if (!alive()) return;
        if (win.studioVideosMissing()) {
          const r = await win.studioAutoRun("generateImage"); if (!alive()) return;
          if (!r.ok) throw Error(friendly(mine.prepareError || r.message));
          const images = await win.studioImageList(); if (!alive()) return;
          clearInterval(timer);
          return phase("review", { images });
        }
        from = "videos";
      }
      if (from === "videos") {
        phase("videos", { msg: "Đang gửi sang Muse…" });
        const win = await canvas(); if (!alive()) return;
        const r = await win.studioAutoRun(); if (!alive()) return;
        if (!r.ok) throw Error(friendly(mine.prepareError || r.message));
        let scenes = [];
        for (let i = 0; i < 30; i++) {
          scenes = myScenes(await view()); if (!alive()) return;
          if (scenes.length && scenes.every(s => s.ai?.outputs?.some(o => !o.img))) break;
          await sleep(2000);
        }
        if (!scenes.some(s => s.ai?.outputs?.some(o => !o.img))) throw Error("Muse làm xong nhưng Studio chưa nhận được video. Bấm Thử lại.");
        await mine.o.onJobs?.();
        phase("done", { results: scenes });
      }
    } catch (e) {
      if (alive()) phase("error", { error: e.message, resume: resumePoint() });
    }
  }

  function stop() {
    const win = run.frame?.contentWindow, button = win?.document?.getElementById("runBtn"), resume = run.phase === "redo" ? "images" : resumePoint();
    run.turn++;
    if (button && /dừng/i.test(button.textContent)) button.click();       // đang tạo: báo canvas ngắt
    else if (run.phase !== "writing") { run.frame?.remove(); run.frame = null }   // chưa kịp chạy: bỏ canvas để nó không tự chạy tiếp
    phase("error", { error: "Bạn đã dừng.", resume });
  }

  async function use(list) {
    const mine = run;
    for (const [scene, id] of list) await mine.o.apply(scene, id);
    await mine.o.applied?.();
    close();
  }

  async function act(what, button) {
    if (what === "hide") return hide();
    if (what === "zoom") { const z = document.createElement("div"); z.id = "saiZoom"; z.innerHTML = `<img src="${esc(button.src)}" alt="">`; z.onclick = () => z.remove(); return document.body.append(z) }
    if (what === "detail") { root.classList.toggle("sai-detail"); return paint() }
    if (what === "copyurl") { navigator.clipboard.writeText(location.href).catch(() => { }); button.textContent = "✔ Đã chép"; return }
    if (what === "open-muse-settings") { close(); if (typeof openStudioSettings === "function") openStudioSettings("muse"); return }
    if (what === "launch-muse") {
      button.disabled = true; button.textContent = "⏳ Đang kiểm tra IP & mở Chrome Muse…";
      try {
        const res = await fetch("/api/muse/browser/launch", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).then(r => r.json());
        if (!res.ok) throw Error(res.error || "Không mở được Chrome Muse.");
        button.textContent = `✔ Đã mở (IP ${res.ip?.ip || ""} · ${res.ip?.country || ""})`;
      } catch (e) {
        button.disabled = false; button.textContent = "🚀 Mở Chrome Muse (Proxy US)";
        body.querySelector("#saiWarn")?.insertAdjacentHTML("beforeend", `<div class="sai-warn">⚠ ${esc(e.message)}</div>`);
      }
      return;
    }
    if (what === "setup") { const o = run.o; close(); return o.setup() }
    if (what === "advanced") { const o = run.o; close(); return o.advanced() }
    if (what === "quit") return close();
    if (what === "scope") { const o = run.o; close(); return o.switchScope() }
    if (what === "refresh-agents") return refreshAgents(run, true);
    if (what === "connect") { button.disabled = true; return connectAgent(run, button.dataset.agent, !!button.dataset.install) }
    if (what === "start") {
      run.notes = body.querySelector("#saiNotes").value.trim(); run.agent = body.querySelector("#saiAgent").value;
      try { localStorage.setItem("studioAiAgent", run.agent) } catch (e) { }
      return pipeline("writing");
    }
    if (what === "stop") return stop();
    if (what === "retry") return pipeline(run.resume || "writing");
    if (what === "restart") { run.frame?.remove(); Object.assign(run, { frame: null, planned: false, phase: "setup", id: run.id + 1 }); root.classList.remove("sai-detail"); return paint() }
    if (what === "ok") return pipeline("videos");
    if (what === "redo") {
      const mine = run, id = button.dataset.id, alive = begin(); phase("redo");
      try {
        const win = await canvas(); if (!alive()) return;
        await win.studioRedoImage(id); if (!alive()) return;
        const images = await win.studioImageList(); if (!alive()) return;
        clearInterval(timer); mine.images = images; phase("review");
      } catch (e) { if (alive()) phase("error", { error: friendly(e.message), resume: "images" }) }
      return;
    }
    if (what === "again") {
      try { const win = await canvas(); win.studioDropVideos(); return pipeline("videos") }
      catch (e) { return phase("error", { error: e.message, resume: "images" }) }
    }
    if (what === "use" || what === "useall") {
      button.disabled = true;
      try {
        const scenes = myScenes(await view());
        const list = what === "use" ? [[scenes.find(s => s.i === +button.dataset.scene), button.dataset.id]] : scenes.filter(best).map(s => [s, best(s).id]);
        await use(list);
      } catch (e) { button.disabled = false; alert("Chưa gắn được vào cảnh: " + e.message) }
    }
  }

  window.addEventListener("beforeunload", e => { if (busy()) { e.preventDefault(); e.returnValue = "" } });
  window.addEventListener("message", async e => {   // nút "Lưu flow" trong phần chi tiết
    if (!run?.frame || e.source !== run.frame.contentWindow || e.data?.type !== "studio26flow" || e.data.action !== "save") return;
    try { await request("/api/ai/flow/save", { project: e.data.project, scope: e.data.scope, flow: e.data.flow }) } catch (er) { alert(er.message) }
  });

  let seq = 0;
  return {
    open(o) {
      if (run && (busy() || run.phase === "review")) {
        const same = run.o.project === o.project && run.o.scenes.join() === o.scenes.join();
        show(); if (!same) alert("Đang dựng " + title() + ". Xong lượt này (hoặc bấm Dừng) rồi làm cảnh khác.");
        return;
      }
      if (run) close();
      mount(); run = { o, phase: "setup", id: ++seq * 100, times: [], notes: "", since: Date.now() }; show();
    }
  };
})();
