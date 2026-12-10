/* "Dựng lại cảnh bằng AI": một hộp, bảng 3 đèn xanh tự kiểm tra, một nút chạy.
   Dùng chung cho trang đơn giản (easy.js) và trang Nâng cao (/pro).
   Người dùng chỉ cần: đủ 3 đèn xanh (Proxy US -> Mở Chrome Muse đăng nhập -> Hồ sơ sản phẩm) -> Bắt đầu -> Duyệt ảnh -> Dùng video.
   StudioAI.open({project, product, scenes:[chỉ số], beforeStart(), onJobs(), apply(scene{a,b}, outputId), applied(), setup(), advanced()}) */
window.StudioAI = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const sleep = ms => new Promise(ok => setTimeout(ok, ms));
  const STEPS = ["Chuẩn bị yêu cầu từ cảnh mẫu", "Muse vẽ ảnh", "Bạn duyệt ảnh", "Muse tạo video", "Chọn video cho cảnh"];
  const css = document.createElement("style");
  css.textContent = `
#saiRoot{position:fixed;inset:0;z-index:9000;background:#05060ccc;display:flex;align-items:center;justify-content:center;padding:16px;color:#eef0fa;font:14px/1.45 system-ui,"Segoe UI",sans-serif}
#saiRoot.sai-off{left:-300vw;right:300vw;pointer-events:none}
#saiRoot .sai-box{width:min(660px,100%);max-height:100%;display:flex;flex-direction:column;background:#161826;border:1px solid #33364d;border-radius:16px;box-shadow:0 24px 70px #000a;overflow:hidden;outline:0}
#saiRoot.sai-detail .sai-box{width:min(1500px,100%);height:100%}
#saiRoot header{display:flex;gap:12px;align-items:center;padding:14px 18px;border-bottom:1px solid #2a2d42}
#saiRoot header h3{margin:0;font-size:18px;flex:1;color:inherit}
#saiRoot .sai-body{padding:16px 18px;overflow:auto;flex:0 1 auto}
#saiRoot.sai-detail .sai-body{flex:none;max-height:34%}
#saiRoot button,#saiRoot select,#saiRoot textarea,#saiRoot input{font:inherit;color:#eef0fa;background:#232639;border:1px solid #3a3e58;border-radius:9px}
#saiRoot input{padding:7px 10px}
#saiRoot button{padding:7px 12px;cursor:pointer}
#saiRoot button:hover:not(:disabled){border-color:#7c5cff}
#saiRoot button:disabled{opacity:.45;cursor:default}
#saiRoot button.sai-main{display:block;width:100%;padding:13px;border:0;font-weight:700;font-size:16px;background:linear-gradient(90deg,#7c5cff,#22b8e8);color:#fff}
#saiRoot button.sai-pri{background:#5d46e8;border-color:#7c5cff;color:#fff;font-weight:600}
#saiRoot button.sai-link{background:none;border:0;padding:4px 0;color:#9fb4ff;text-decoration:underline;font-size:13px}
#saiRoot textarea{width:100%;box-sizing:border-box;padding:10px;resize:vertical}
#saiRoot select{padding:5px 8px}
#saiRoot .sai-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:8px}
#saiRoot .sai-note{color:#a9adc6;font-size:13px;margin:7px 0}
#saiRoot .sai-warn{border:1px solid #b9812f;background:#3a2c14;border-radius:10px;padding:11px 13px;margin:0 0 12px;font-size:13px;line-height:1.5}
#saiRoot .sai-checks{display:grid;gap:8px;margin:0 0 14px}
#saiRoot .sai-chk{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border-radius:11px;border:1px solid #2e324a;background:#1c1f31;font-size:13px}
#saiRoot .sai-chk.ok{border-color:#1f7a4d;background:#10291d}
#saiRoot .sai-chk.wait{border-color:#8a6220;background:#2a2212}
#saiRoot .sai-chk-dot{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;flex:none;font-size:12px;font-weight:700;margin-top:1px}
#saiRoot .sai-chk.ok .sai-chk-dot{background:#1f7a4d;color:#fff}
#saiRoot .sai-chk.wait .sai-chk-dot{background:#8a6220;color:#fff}
#saiRoot .sai-chk-body{flex:1;min-width:0}
#saiRoot .sai-chk-title{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
#saiRoot .sai-chk-title b{font-size:13px}
#saiRoot .sai-chk-desc{color:#c0c4dc;font-size:12px;margin-top:3px;line-height:1.45;overflow-wrap:anywhere}
#saiRoot .sai-proxy-inline{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}
#saiRoot .sai-proxy-inline input{flex:1;min-width:200px;font-size:12px;font-family:ui-monospace,monospace}
#saiRoot .sai-adv{margin-top:10px;border:1px solid #2a2d42;border-radius:10px;padding:8px 11px;background:#1a1c2b;font-size:13px}
#saiRoot .sai-adv summary{cursor:pointer;color:#a9adc6;font-size:12px}
#saiRoot .sai-mode{border:1px solid #2f3b5e;background:#162038;border-radius:10px;padding:9px 12px;margin:0 0 10px;font-size:12.5px;line-height:1.45;color:#d6e4ff}
#saiRoot .sai-mode.ai{border-color:#1f7a4d;background:#10291d;color:#d6f5e5}
#saiRoot .sai-mode b{color:#fff}
#saiRoot .sai-cont{border:1px solid #2e3350;background:#181b2c;border-radius:11px;padding:10px 12px;margin:0 0 11px;display:grid;gap:9px;font-size:12.5px}
#saiRoot .sai-cont-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
#saiRoot .sai-cont-head b{font-size:12.5px;color:#eef0fa}
#saiRoot .sai-cont-chips{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
#saiRoot .sai-sref{display:inline-flex;align-items:center;gap:7px;padding:4px 7px 4px 4px;border-radius:9px;border:1px solid #3c4368;background:#22263d}
#saiRoot .sai-sref img{width:34px;height:46px;object-fit:cover;border-radius:6px;background:#000;cursor:zoom-in}
#saiRoot .sai-sref span{max-width:130px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px}
#saiRoot .sai-sref button{padding:2px 6px;font-size:11px;border-radius:6px}
#saiRoot .sai-chain-box{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding-top:8px;border-top:1px solid #282c44}
#saiRoot .sai-chain-prev{display:inline-flex;align-items:center;gap:8px;padding:4px 8px 4px 4px;border-radius:9px;border:1px solid #1f7a4d;background:#10291d}
#saiRoot .sai-chain-prev img{width:36px;height:52px;object-fit:cover;border-radius:6px;cursor:zoom-in}
#saiRoot .sai-frames{display:flex;gap:8px;margin-bottom:12px;overflow-x:auto}
#saiRoot .sai-frames img{height:132px;border-radius:9px;background:#000}
#saiRoot ol{list-style:none;margin:0 0 6px;padding:0}
#saiRoot li{display:flex;gap:10px;align-items:center;padding:6px 0;color:#8489a6}
#saiRoot li i{font-style:normal;width:24px;height:24px;border-radius:50%;display:grid;place-items:center;border:1px solid #454a68;flex:none}
#saiRoot li.on{color:#fff;font-weight:650}#saiRoot li.on i{border-color:#7c5cff;background:#7c5cff}
#saiRoot li.done{color:#c9cde2}#saiRoot li.done i{background:#1f7a4d;border-color:#1f7a4d}
#saiRoot [hidden]{display:none}
#saiOld figure video,#saiOld figure img{aspect-ratio:auto;height:190px}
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

  let run = null, root, body, chip, timer, setupPoll;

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

  function stopSetupPoll() { clearInterval(setupPoll); setupPoll = null; }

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
  function close() { stopSetupPoll(); clearInterval(timer); root?.remove(); chip?.remove(); document.getElementById("saiZoom")?.remove(); root = null; run = null }
  function paintChip() {
    if (!root || !root.classList.contains("sai-off")) return;
    chip.hidden = false;
    chip.textContent = run.phase === "review" ? `✨ ${title()}: ảnh xong, bấm để duyệt` : run.phase === "done" ? `✔ ${title()}: video xong, bấm để xem` : run.phase === "error" ? `⚠ ${title()}: bị dừng, bấm để xem` : `✨ Đang dựng ${title()} · bước ${stepOf() + 1}/5`;
  }
  function phase(name, extra = {}) {
    if (!run) return;
    if (name !== "setup") stopSetupPoll();
    run.step = stepOf(); Object.assign(run, { phase: name, since: Date.now(), msg: "" }, extra);
    if (name === "done" || name === "error") clearInterval(timer);
    paint(); paintChip();
  }

  function steps() {
    const now = stepOf();
    return `<ol>${STEPS.map((s, i) => `<li class="${run.phase !== "error" && i === now ? "on" : i < now ? "done" : ""}"><i>${i < now ? "✓" : i + 1}</i>${s}</li>`).join("")}</ol>`;
  }
  const detailLink = () => run.frame ? `<button type="button" class="sai-link" data-sai="detail">${root.classList.contains("sai-detail") ? "Ẩn chi tiết kỹ thuật" : "Xem chi tiết kỹ thuật (flow)"}</button>` : "";
  function outputsHtml(scenes, label, pickOne) {
    const rows = scenes.filter(s => s.ai?.outputs?.length);
    return rows.map(s => `${scenes.length > 1 ? `<p><b>Cảnh ${s.i + 1}</b></p>` : label}<div class="sai-grid">${s.ai.outputs.map(o => `<figure>${o.img ? `<img src="${esc(o.thumb)}" alt="Ảnh AI">` : `<video src="/media/${esc(o.id)}.mp4" poster="${esc(o.thumb)}" controls muted loop playsinline preload="metadata"></video>`}
      ${pickOne || s.ai.outputs.length > 1 ? `<button type="button" data-sai="use" data-scene="${s.i}" data-id="${esc(o.id)}" ${o.using ? "disabled" : ""}>${o.using ? "✔ Đang dùng" : o.img ? "Dùng ảnh này" : "Dùng video này"}</button>` : ""}</figure>`).join("")}</div>`).join("");
  }
  const best = s => [...(s.ai?.outputs || [])].reverse().find(o => !o.img) || (s.ai?.outputs || []).at(-1);

  function paint() {
    if (!root || !run) return;
    root.querySelector("h3").textContent = "✨ Dựng lại " + title() + " bằng AI (Muse)";
    root.querySelector("header button").textContent = busy() || run.phase === "review" ? "Ẩn (vẫn chạy)" : "✕";
    const p = run.phase;
    if (p === "setup") return paintSetup();
    if (p === "review") {
      const chainBanner = run.chainDirect
        ? `<div class="sai-mode ai">🔗 <b>Đã nối khung cuối cảnh trước làm Start Frame</b> (0 lượt vẽ ảnh Muse · khớp ánh sáng &amp; bối cảnh 100%). Bấm «✓ Ảnh ổn, tạo video» để chạy video ngay, hoặc «↻ Vẽ lại» nếu muốn Muse vẽ khung mới.</div>`
        : "";
      body.innerHTML = `${steps()}${chainBanner}<p class="sai-note">Bấm vào ảnh để phóng to. Ảnh lỗi (thừa tay/miệng, sai bao bì, sai người) thì bấm “Vẽ lại”.</p>
        <div class="sai-grid">${run.images.map(i => `<figure>${i.url ? `<img src="${esc(i.url)}" data-sai="zoom" alt="${esc(i.label)}">` : `<div class="sai-warn">${esc(i.error || "Chưa có ảnh")}</div>`}<button type="button" data-sai="redo" data-id="${esc(i.id)}">↻ Vẽ lại</button></figure>`).join("")}</div>
        <button type="button" class="sai-main" data-sai="ok" ${run.images.some(i => !i.url || i.error) ? "disabled" : ""}>✓ Ảnh ổn, tạo video</button>
        <div class="sai-row">${detailLink()}<span style="flex:1"></span><button type="button" data-sai="quit">Bỏ lượt này</button></div>`;
    } else if (p === "done") {
      body.innerHTML = `${outputsHtml(run.results, "")}
        <button type="button" class="sai-main" data-sai="useall">✓ Dùng cho ${title()}</button>
        <div class="sai-row"><button type="button" data-sai="again">↻ Tạo video khác từ ảnh này</button><button type="button" data-sai="restart">Viết lại từ đầu</button><span style="flex:1"></span>${detailLink()}</div>`;
    } else if (p === "error") {
      body.innerHTML = `${steps()}<div class="sai-warn">⚠ ${esc(run.error)}</div><button type="button" class="sai-main" data-sai="retry">↻ Thử lại từ chỗ đang dở</button>
        <div class="sai-row"><button type="button" data-sai="launch-muse">🚀 Mở / kiểm tra cửa sổ Muse</button><button type="button" data-sai="restart">Làm lại từ đầu</button><span style="flex:1"></span>${detailLink()}</div>`;
    } else {
      body.innerHTML = `${steps()}<p class="sai-note" id="saiMsg"></p><div class="sai-row"><button type="button" data-sai="show-muse">🪟 Xem cửa sổ Muse</button><button type="button" data-sai="stop">■ Dừng</button><span style="flex:1"></span>${detailLink()}</div>
        <p class="sai-note">Bạn làm việc khác được. Giữ tab này và cửa sổ Chrome Muse mở (đừng đóng hay thu nhỏ cửa sổ Muse).</p>`;
      tick();
    }
    if (!root.classList.contains("sai-off") && !root.contains(document.activeElement)) root.querySelector(".sai-box").focus();
  }

  function tick() {
    const el = root?.querySelector("#saiMsg"); if (!el || !busy()) return;
    const secs = Math.round((Date.now() - run.since) / 1000), clock = Math.floor(secs / 60) + ":" + String(secs % 60).padStart(2, "0");
    let text = run.msg, win = run.frame?.contentWindow;
    if (run.phase !== "writing" && win?.studioNodeStates) {
      const kind = run.phase === "videos" ? "video" : "image", all = win.studioNodeStates().filter(n => n.id.includes("_" + kind));
      text = `Đã xong ${all.filter(n => n.ready && n.status !== "error").length}/${all.length} ${kind === "video" ? "video (mỗi video khoảng 3–5 phút)" : "ảnh (khoảng 1 phút)"}`;
      if (win.studioMuseHidden) text = "⚠ Cửa sổ Muse đang bị che hoặc thu nhỏ. Bấm «Xem cửa sổ Muse» để chạy tiếp.";
    }
    el.textContent = `${text} · ${clock}`;
  }

  function renderChecklist(mine) {
    if (run !== mine || mine.phase !== "setup") return;
    const box = body.querySelector("#saiChecks");
    if (!box) return;
    const m = mine.museStatus || {};
    const cfg = m.config || {}, ip = m.ip || {}, sess = m.session || {};
    const hasExt = Boolean(document.documentElement.dataset.studioMuse);
    const useExtFallback = !cfg.has_proxy && hasExt;

    // Đèn 1: Proxy US & IP Guard
    const step1Ok = useExtFallback || Boolean(cfg.has_proxy && (ip.ok || (m.chrome_running && sess.signedIn)));
    const showProxyEdit = mine.editProxy || !cfg.has_proxy || (cfg.has_proxy && ip.error && !ip.ok);
    const step1Desc = useExtFallback
      ? "Đang dùng tiện ích Chrome 26Flow (cách cũ)."
      : ip.ok
        ? `IP ${ip.ip} (${ip.country}${ip.country_name ? " · " + ip.country_name : ""}) · Proxy ${cfg.proxy_masked}`
        : ip.error
          ? `Lỗi Proxy: ${ip.error}`
          : cfg.has_proxy
            ? `Đã lưu ${cfg.proxy_masked}${mine.checkingIp ? " · Đang kiểm tra IP…" : " · Bấm «Kiểm tra IP» để xác nhận"}`
            : "Dán Proxy HTTP/HTTPS US (dạng host:port:user:pass) để mở Chrome Muse riêng, không dính IP Việt Nam.";

    // Đèn 2: Chrome Muse & Đăng nhập muse.ai
    const step2Ok = useExtFallback || Boolean(m.chrome_running && m.muse_tabs > 0 && sess.signedIn);
    let step2Desc = "";
    if (useExtFallback) {
      step2Desc = "Đảm bảo tab muse.ai đã đăng nhập trong cùng Chrome này.";
    } else if (step2Ok) {
      step2Desc = "Đã mở Chrome Muse & đã đăng nhập muse.ai — sẵn sàng tạo ảnh và video.";
    } else if (m.chrome_running && m.muse_tabs > 0) {
      step2Desc = sess.needsChatPage
        ? "Đã thấy tab muse.ai nhưng chưa ở giao diện chat. Hãy bấm vào khung chat (nơi có ô gõ tin nhắn) — Studio sẽ tự nhận sau 2 giây."
        : "Đã mở Chrome Muse — hãy đăng nhập tài khoản muse.ai trong cửa sổ vừa mở. Đăng nhập xong đèn này sẽ tự chuyển xanh!";
    } else if (cfg.has_proxy) {
      step2Desc = m.browser_found === false
        ? "Chưa tìm thấy Google Chrome / Edge trên máy. Vào Cài đặt → Muse để chỉ đường dẫn trình duyệt."
        : "Bấm nút bên dưới để mở cửa sổ Chrome Muse riêng rồi đăng nhập muse.ai (chỉ cần đăng nhập 1 lần).";
    } else {
      step2Desc = "Hoàn tất Bước 1 (lưu Proxy US) trước để mở Chrome Muse an toàn.";
    }

    // Đèn 3: Hồ sơ sản phẩm & ảnh bao bì
    const prod = mine.prodReady || { loading: true };
    const step3Ok = Boolean(prod.ready);
    const step3Desc = prod.loading
      ? "Đang kiểm tra hồ sơ sản phẩm…"
      : step3Ok
        ? "Đã có mô tả sản phẩm và ảnh bao bì thật cho Muse tham chiếu."
        : (prod.why || "Cần điền mô tả ngắn + chọn ít nhất 1 ảnh bao bì sản phẩm để Muse vẽ đúng hàng.");

    box.innerHTML = `
      <div class="sai-chk ${step1Ok ? "ok" : "wait"}">
        <span class="sai-chk-dot">${step1Ok ? "✓" : "1"}</span>
        <div class="sai-chk-body">
          <div class="sai-chk-title"><b>1. Proxy US &amp; bảo vệ IP</b>${cfg.has_proxy && !showProxyEdit ? `<button type="button" class="sai-link" data-sai="toggle-proxy" style="margin-left:auto">Đổi proxy</button>` : ""}</div>
          <div class="sai-chk-desc">${esc(step1Desc)}</div>
          ${showProxyEdit ? `<div class="sai-proxy-inline"><input id="saiProxyInput" type="text" placeholder="host:port:user:pass hoặc http://user:pass@host:port" autocomplete="off" spellcheck="false"><button type="button" class="sai-pri" data-sai="save-proxy">Lưu &amp; kiểm tra</button>${cfg.has_proxy ? `<button type="button" data-sai="toggle-proxy">Hủy</button>` : ""}</div><div id="saiProxyErr" class="sai-chk-desc" style="color:#ff8a8a"></div>` : (!ip.ok && cfg.has_proxy && !mine.checkingIp ? `<div class="sai-row"><button type="button" data-sai="check-ip">🛡 Kiểm tra IP Proxy</button></div>` : "")}
        </div>
      </div>
      <div class="sai-chk ${step2Ok ? "ok" : "wait"}">
        <span class="sai-chk-dot">${step2Ok ? "✓" : "2"}</span>
        <div class="sai-chk-body">
          <div class="sai-chk-title"><b>2. Cửa sổ Chrome Muse &amp; đăng nhập muse.ai</b></div>
          <div class="sai-chk-desc">${esc(step2Desc)}</div>
          ${!step2Ok && !useExtFallback ? `<div class="sai-row">${cfg.has_proxy ? `<button type="button" class="sai-pri" data-sai="launch-muse">${m.chrome_running ? "🪟 Đưa cửa sổ Muse ra trước" : "🚀 Mở Chrome Muse để đăng nhập"}</button><button type="button" data-sai="recheck-muse">🔄 Kiểm tra lại</button>` : ""}<button type="button" data-sai="open-muse-settings">⚙ Cài đặt Muse</button></div>` : ""}
        </div>
      </div>
      <div class="sai-chk ${step3Ok ? "ok" : "wait"}">
        <span class="sai-chk-dot">${step3Ok ? "✓" : "3"}</span>
        <div class="sai-chk-body">
          <div class="sai-chk-title"><b>3. Hồ sơ &amp; ảnh bao bì sản phẩm</b></div>
          <div class="sai-chk-desc">${esc(step3Desc)}</div>
          ${!step3Ok && !prod.loading && mine.o.setup ? `<div class="sai-row"><button type="button" class="sai-pri" data-sai="setup">📦 Khai báo sản phẩm &amp; ảnh bao bì</button></div>` : ""}
        </div>
      </div>`;

    const allOk = step1Ok && step2Ok && step3Ok;
    const startBtn = body.querySelector('[data-sai="start"]');
    if (startBtn) startBtn.disabled = !allOk;
    const hint = body.querySelector("#saiReadyHint");
    if (hint) {
      if (allOk) {
        hint.textContent = "Đủ 3 đèn xanh — bấm «Bắt đầu»! Mất khoảng 3–5 phút mỗi cảnh, bạn chỉ cần duyệt ảnh 1 lần.";
      } else {
        const missing = [];
        if (!step1Ok) missing.push("Bước 1 (Proxy US)");
        if (!step2Ok) missing.push("Bước 2 (đăng nhập muse.ai)");
        if (!step3Ok) missing.push("Bước 3 (hồ sơ sản phẩm)");
        hint.textContent = "Hoàn tất " + missing.join(" + ") + " ở trên là nút «Bắt đầu» sẽ sáng ngay.";
      }
    }

    // Tự động dò lại trạng thái đăng nhập muse.ai mỗi 3 giây khi Chrome Muse đã mở mà chưa xanh đèn 2
    if (!step2Ok && cfg.has_proxy && !setupPoll) {
      setupPoll = setInterval(() => {
        if (run !== mine || mine.phase !== "setup" || root.classList.contains("sai-off")) return stopSetupPoll();
        refreshMuseStatus(mine, false);
      }, 3000);
    } else if (step2Ok) {
      stopSetupPoll();
    }
  }

  async function refreshMuseStatus(mine, checkIp = false) {
    if (checkIp) { mine.checkingIp = true; renderChecklist(mine); }
    try {
      const st = await fetch("/api/muse/browser/status" + (checkIp ? "?check_ip=1" : ""), { cache: "no-store" }).then(r => r.json());
      if (run !== mine || mine.phase !== "setup") return;
      mine.museStatus = st;
      mine.checkingIp = false;
      renderChecklist(mine);
      // Nếu đã lưu proxy nhưng server mới khởi động lại chưa kiểm tra IP lần nào -> tự kiểm tra 1 lần
      if (!checkIp && !mine.autoIpChecked && st?.config?.has_proxy && !st?.ip?.ok && !st?.ip?.ts) {
        mine.autoIpChecked = true;
        refreshMuseStatus(mine, true);
      }
    } catch (e) {
      mine.checkingIp = false;
    }
  }

  function renderContinuity(mine) {
    if (run !== mine || mine.phase !== "setup") return;
    const host = body.querySelector("#saiCont");
    if (!host) return;
    const sr = mine.settingRefsData || { refs: [], candidates: [] };
    const refs = sr.refs || [];
    const cands = (sr.candidates || []).filter(c => !refs.some(r => r.id && r.id === c.id));
    const singleSlot = mine.o.scenes.length === 1 ? mine.o.scenes[0] : -1;
    const canChain = singleSlot > 0;
    const cf = mine.chainFrame;
    const chipsHtml = refs.length
      ? refs.map((r, idx) => `<span class="sai-sref"><img src="${esc(r.url)}" data-sai="zoom" alt="${esc(r.name)}"><span title="${esc(r.name)}">${esc(r.name)}</span><button type="button" data-sai="rm-sref" data-idx="${idx}" title="Bỏ ảnh khóa này">✕</button></span>`).join("")
      : `<span class="sai-note" style="margin:0">Chưa khóa bối cảnh (chọn 1–2 ảnh phòng/góc 3D để các cảnh đồng nhất ánh sáng &amp; tường).</span>`;
    const pickerHtml = refs.length < 2 && cands.length
      ? `<div class="sai-row" style="margin-top:0"><select id="saiSrefSelect" style="flex:1;min-width:170px;font-size:12px"><option value="">+ Chọn ảnh khóa phòng từ thư viện (${cands.length} ảnh)…</option>${cands.map(c => `<option value="${esc(c.id)}">${esc(c.name)}${c.cat ? " · " + esc(c.cat) : ""}</option>`).join("")}</select><button type="button" data-sai="add-sref">🔒 Khóa ảnh này</button></div>`
      : "";
    const chainHtml = canChain
      ? `<div class="sai-chain-box">
          ${cf
            ? `<span class="sai-chain-prev"><img src="${esc(cf.url)}" data-sai="zoom" alt="Khung cuối cảnh ${singleSlot}"><span><b>🔗 Nối Cảnh ${singleSlot}</b><br><small style="color:#a9dfc2">${esc(cf.source_name || "")} · ${cf.source_time ?? 0}s</small></span><button type="button" data-sai="clear-chain" title="Bỏ nối khung cuối">✕</button></span>
               <select id="saiChainMode" style="font-size:12px"><option value="direct" ${mine.chainMode !== "ref" ? "selected" : ""}>Nối thẳng vào Video (0 lượt ảnh Muse)</option><option value="ref" ${mine.chainMode === "ref" ? "selected" : ""}>Làm ảnh Ref để vẽ góc mới</option></select>`
            : `<button type="button" data-sai="extract-chain">🔗 Nối khung cuối Cảnh ${singleSlot} (0 lượt ảnh)</button><span class="sai-note" style="margin:0">Tự rút frame nét nhất cuối clip Cảnh ${singleSlot} làm Start Frame liền mạch.</span>`}
          ${mine.chainError ? `<div class="sai-chk-desc" style="width:100%;color:#ff9b9b">⚠ ${esc(mine.chainError)}</div>` : ""}
        </div>`
      : "";
    host.innerHTML = `
      <div class="sai-cont-head"><b>🔒 Khóa bối cảnh (Scene Lock · ${refs.length}/2 ảnh)</b><span class="sai-note" style="margin:0">Lưu theo dự án</span></div>
      <div class="sai-cont-chips">${chipsHtml}</div>
      ${pickerHtml}
      ${chainHtml}`;
    const cm = host.querySelector("#saiChainMode");
    if (cm) cm.onchange = () => { mine.chainMode = cm.value; };
  }

  async function loadSettingRefs(mine) {
    try {
      const d = await request("/api/ai/setting-refs?project=" + encodeURIComponent(mine.o.project));
      if (run !== mine || mine.phase !== "setup") return;
      mine.settingRefsData = d;
      renderContinuity(mine);
    } catch (e) { }
  }

  async function paintSetup() {
    const mine = run;
    if (body.dataset.run === String(mine.id) && body.querySelector("#saiNotes")) return;
    body.dataset.run = mine.id;
    const batchWarn = mine.o.scenes.length > 3
      ? `<div class="sai-warn">⚠ Đang chọn <b>${mine.o.scenes.length} cảnh cùng lúc</b> (tốn ít nhất ${mine.o.scenes.length} lượt ảnh + ${mine.o.scenes.length} lượt video trên Muse). Khuyên chỉ tạo <b>từng 1–2 cảnh thiếu</b> để tránh đụng giới hạn 24 giờ của Muse.</div>`
      : "";
    body.innerHTML = `<div id="saiChecks" class="sai-checks"></div>${batchWarn}<div id="saiWarn"></div><div class="sai-frames" id="saiFrames"></div><div id="saiOld"></div>
      <div id="saiModeBar" class="sai-mode">⚡ <b>Chế độ bám khung hình mẫu:</b> Studio tự gửi ảnh khung hình cảnh mẫu + ảnh sản phẩm sang Muse. Gõ thêm 1–2 câu mô tả hành động bên dưới (hoặc nối Claude/Codex) để ra sát mẫu nhất.</div>
      <div id="saiCont" class="sai-cont"></div>
      <label for="saiNotes">Mô tả cảnh &amp; hành động muốn Muse làm <span class="sai-note">(khuyên gõ 1–2 câu góc quay + động tác tay/người; bỏ trống sẽ bám khung hình mẫu)</span></label>
      <textarea id="saiNotes" rows="2" placeholder="Ví dụ: nữ 28 tuổi ngồi trước gương phòng tắm sáng tự nhiên, tay phải cầm sản phẩm đưa gần máy quay, mỉm cười nhẹ"></textarea>
      <div class="sai-row"><button type="button" class="sai-main" data-sai="start" disabled>✨ Bắt đầu dựng cảnh</button></div>
      <p id="saiReadyHint" class="sai-note">Đang kiểm tra kết nối Muse…</p>
      <details class="sai-adv" id="saiAdvBox"><summary id="saiAdvSummary">AI soạn prompt: Chế độ bám khung hình mẫu (bấm để đổi / nối Claude, Codex)</summary>
        <div class="sai-row"><span class="sai-note">AI soạn prompt:</span><select id="saiAgent"><option value="template">Tự động bám khung hình mẫu (không cần cài thêm)</option></select><button type="button" data-sai="refresh-agents">Dò lại AI</button></div>
        <div id="saiAgentStatus" class="sai-note" role="status"></div>
        <div class="sai-row">${mine.o.switchScope ? `<button type="button" class="sai-link" data-sai="scope">${esc(mine.o.switchLabel)}</button>` : ""}<span style="flex:1"></span><a href="/huong-dan#muse" target="_blank" rel="noopener" style="color:#9fb4ff;font-size:12px">📖 Hướng dẫn Muse</a>${mine.o.advanced ? ' · <button type="button" class="sai-link" data-sai="advanced">Cách thủ công (tự dán lệnh)</button>' : ""}</div>
      </details>`;
    body.querySelector("#saiNotes").value = mine.notes || "";
    const warn = (html) => { if (run === mine) body.querySelector("#saiWarn")?.insertAdjacentHTML("beforeend", `<div class="sai-warn">${html}</div>`) };

    renderChecklist(mine);
    renderContinuity(mine);
    refreshMuseStatus(mine, false);
    loadSettingRefs(mine);

    try {
      const v = await view(); if (run !== mine || mine.phase !== "setup") return;
      mine.times = mine.o.scenes.map(i => ({ a: v.scenes[i].a, b: v.scenes[i].b }));
      const old = myScenes(v);
      body.querySelector("#saiOld").innerHTML = outputsHtml(old, '<p><b>Kết quả đã tạo trước đó</b> — dùng luôn, hoặc bấm Bắt đầu để tạo mới.</p>', true);
      if (old.some(s => s.ai?.outputs?.length)) body.querySelector("#saiFrames").hidden = true;
      if (mine.o.scenes.length === 1) request(`/api/easy/ai-frames?name=${encodeURIComponent(mine.o.project)}&slot=${mine.o.scenes[0]}`).then(r => { if (run === mine) body.querySelector("#saiFrames")?.replaceChildren(...r.frames.map(u => Object.assign(new Image(), { src: u, alt: "Khung hình cảnh mẫu" }))) }).catch(() => { });
      mine.prodReady = await request("/api/easy/ai-ready");
      renderChecklist(mine);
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
      const readyAgents = agents.filter(a => a.state === "ready");
      let saved = "";
      if (!force) try { saved = localStorage.getItem("studioAiAgent") || "" } catch (e) { }
      pick.replaceChildren(
        ...readyAgents.map(a => new Option(a.label + " (khuyên dùng · tự xem 3 khung hình mẫu)", a.id)),
        new Option("Tự động bám khung hình mẫu (không cần cài thêm)", "template")
      );
      if (saved && [...pick.options].some(o => o.value === saved)) pick.value = saved;
      else if (readyAgents.length) pick.value = readyAgents[0].id;
      else pick.value = "template";
      const updateModeUi = () => {
        const label = pick.selectedOptions[0]?.textContent.split(" (")[0] || "Tự động bám khung hình mẫu";
        const sum = body.querySelector("#saiAdvSummary");
        if (sum) sum.textContent = "AI soạn prompt: " + label + " (bấm để đổi)";
        const bar = body.querySelector("#saiModeBar");
        if (bar) {
          if (pick.value !== "template") {
            bar.className = "sai-mode ai";
            bar.innerHTML = `🧠 <b>AI soạn prompt: ${esc(label)}</b> — tự xem 3 khung hình cảnh mẫu để viết đúng góc quay, hành động &amp; giữ chuẩn sản phẩm trước khi gửi Muse.`;
          } else {
            bar.className = "sai-mode";
            bar.innerHTML = `⚡ <b>Chế độ bám khung hình mẫu:</b> Studio tự gửi <b>ảnh khung hình cảnh mẫu + ảnh sản phẩm</b> sang Muse. Mẹo ra đẹp: làm <b>từng cảnh 1</b>, gõ thêm 1–2 câu hành động bên dưới và <b>duyệt kỹ ảnh đầu</b> trước khi tạo video.`;
          }
        }
      };
      updateModeUi();
      pick.onchange = () => {
        try { localStorage.setItem("studioAiAgent", pick.value) } catch (e) { }
        updateModeUi();
      };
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
        if (a.app_get) {
          const app = document.createElement("a");
          app.href = a.app_get; app.target = "_blank"; app.rel = "noopener"; app.textContent = "Cài app " + a.app_name;
          row.append(app);
        }
        info.append(row);
      }
    } catch (e) {
      info.textContent = "Không kiểm tra được AI ngoài. Cứ dùng Mẫu có sẵn của Studio là chạy được ngay.";
    } finally { button.disabled = false; }
  }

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
    if (/QUOTA_LIMIT|24[- ]?hour|generation\s+limit|daily\s+limit|rate\s+limit|quota|too many requests|insufficient.*credit|out of credit|额度不足|积分不足/i.test(m)) {
      return "Tài khoản muse.ai đã chạm giới hạn tạo ảnh/video (hết limit 24 giờ hoặc hết credit). Studio đã DỪNG NGAY (không tự chạy lại). Đợi hết 24 giờ hoặc đổi sang tài khoản Muse khác trong cửa sổ Chrome Muse rồi thử lại.";
    }
    if (/TEXT_ONLY_REPLY:/i.test(m)) {
      return "Muse chỉ trả lời bằng chữ mà chưa tạo file (đã dừng sớm, không chờ treo). Nội dung Muse nhắn: " + m.replace(/^.*TEXT_ONLY_REPLY:\s*/i, "").slice(0, 260);
    }
    if (/log ?in|sign ?in|đăng nhập/i.test(m)) return "Tài khoản muse.ai đang chưa đăng nhập. Bấm «Mở / kiểm tra cửa sổ Muse» để đăng nhập rồi bấm «Thử lại».";
    if (/chat is not ready|message box is not visible|not visible|upload control/i.test(m)) return "Chưa thấy khung chat trên tab muse.ai. Bấm «Mở / kiểm tra cửa sổ Muse», mở đúng giao diện chat (có ô nhập tin nhắn, không thu nhỏ cửa sổ) rồi bấm «Thử lại».";
    if (/did not confirm|did not accept/i.test(m)) return "Muse chưa xác nhận nhận lệnh hoặc ảnh đính kèm. Đưa cửa sổ Chrome Muse ra trước màn hình rồi bấm «Thử lại».";
    if (/returned a (video|image)|MEDIA_TYPE_MISMATCH/i.test(m)) return "Muse vừa trả nhầm loại ảnh/video. Đưa khung chat Muse về chế độ mặc định rồi bấm «Thử lại».";
    if (/could not generate|SCENE_REFUSED/i.test(m)) return "Muse từ chối tạo cảnh này do chính sách nội dung (Studio đã dừng ngay, không tự retry). Bấm «Làm lại từ đầu» và sửa nhẹ mô tả rồi chạy lại.";
    if (/chưa nối|26Flow/i.test(m)) return "Mất kết nối với cửa sổ Chrome Muse. Bấm «Mở / kiểm tra cửa sổ Muse» để kết nối lại rồi bấm «Thử lại».";
    return m || "Muse dừng giữa chừng. Kiểm tra cửa sổ Chrome Muse rồi bấm «Thử lại».";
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
        win.studioPrepareRun = async (...args) => { try { await mine.o.beforeJobs?.() } catch (e) { } const done = await prepare(...args); if (done) { try { await mine.o.onJobs?.() } catch (e) { } } else mine.prepareError = win.document.getElementById("runStatus")?.textContent; return done };
        return win;
      }
    }
    throw Error("Không mở được quy trình tạo cảnh. Tải lại trang rồi thử lại.");
  }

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
        phase("writing", { msg: "Đang chuẩn bị yêu cầu từ cảnh mẫu…" });
        await mine.o.beforeStart?.();
        const r = await request("/api/easy/ai-plan", {
          name: mine.o.project,
          slots: mine.o.scenes,
          notes: mine.notes,
          agent: mine.agent,
          chain_last_frame: mine.chainFrame?.filename || false,
          chain_mode: mine.chainMode || "direct",
        });
        mine.scope = r.scope; mine.chainDirect = Boolean(r.chain_direct); mine.frame?.remove(); mine.frame = null;
        while (!r.ready) {
          const s = await request("/api/easy/ai-plan-status?task=" + r.task); if (!alive()) return;
          if (s.state === "error") throw Error(s.message);
          if (s.state !== "running") break;
          mine.msg = s.message; await sleep(2000);
        }
        mine.planned = true; from = "images";
      }
      if (from === "images") {
        phase("images", { msg: "Đang gửi yêu cầu vẽ ảnh sang Muse…" });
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
        phase("videos", { msg: "Đang gửi yêu cầu tạo video sang Muse…" });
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
      if (alive()) phase("error", { error: friendly(e.message), resume: resumePoint() });
    }
  }

  function stop() {
    const win = run.frame?.contentWindow, button = win?.document?.getElementById("runBtn"), resume = run.phase === "redo" ? "images" : resumePoint();
    run.turn++;
    if (button && /dừng/i.test(button.textContent)) button.click();
    else if (run.phase !== "writing") { run.frame?.remove(); run.frame = null }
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
    if (what === "open-muse-settings") {
      close();
      if (typeof openStudioSettings === "function") openStudioSettings("muse");
      else location.href = "/pro#muse";
      return;
    }
    if (what === "toggle-proxy") { run.editProxy = !run.editProxy; return renderChecklist(run); }
    if (what === "save-proxy") {
      const inp = body.querySelector("#saiProxyInput"), errEl = body.querySelector("#saiProxyErr");
      const val = (inp?.value || "").trim();
      if (!val) { if (errEl) errEl.textContent = "Hãy dán địa chỉ Proxy US (VD: 12.34.56.78:8080:user:pass)."; inp?.focus(); return; }
      button.disabled = true; button.textContent = "⏳ Đang kiểm tra IP…";
      if (errEl) errEl.textContent = "";
      try {
        const res = await fetch("/api/muse/browser/config", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ proxy: val }) }).then(r => r.json());
        if (!res.ok) throw Error(res.error || "Không lưu được Proxy.");
        run.editProxy = false;
        await refreshMuseStatus(run, true);
      } catch (e) {
        if (errEl) errEl.textContent = "⚠ " + e.message;
        button.disabled = false; button.textContent = "Lưu & kiểm tra";
      }
      return;
    }
    if (what === "check-ip") {
      button.disabled = true; button.textContent = "⏳ Đang kiểm tra IP…";
      await refreshMuseStatus(run, true);
      return;
    }
    if (what === "recheck-muse") {
      button.disabled = true; button.textContent = "⏳ Đang kiểm tra…";
      await refreshMuseStatus(run, false);
      return;
    }
    if (what === "show-muse") {
      fetch("/api/muse/bridge", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ op: "showMuse", args: {} }) }).catch(() => { });
      return;
    }
    if (what === "launch-muse") {
      const oldLabel = button.textContent;
      button.disabled = true; button.textContent = "⏳ Đang kiểm tra IP & mở Chrome Muse…";
      try {
        const res = await fetch("/api/muse/browser/launch", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).then(r => r.json());
        if (!res.ok) throw Error(res.error || "Không mở được Chrome Muse.");
        if (run.phase === "setup") {
          await refreshMuseStatus(run, false);
        } else {
          button.textContent = `✔ Đã mở (IP ${res.ip?.ip || ""} · ${res.ip?.country || ""})`;
          setTimeout(() => { button.disabled = false; button.textContent = oldLabel; }, 2000);
        }
      } catch (e) {
        button.disabled = false; button.textContent = oldLabel;
        body.querySelector("#saiWarn")?.insertAdjacentHTML("beforeend", `<div class="sai-warn">⚠ ${esc(e.message)}</div>`);
      }
      return;
    }
    if (what === "add-sref") {
      const mine = run;
      const sel = body.querySelector("#saiSrefSelect");
      const id = (sel?.value || "").trim();
      if (!id) return;
      button.disabled = true;
      try {
        const cur = (mine.settingRefsData?.refs || []).map(r => r.id || r.filename || r.path);
        const d = await request("/api/ai/setting-refs", { project: mine.o.project, refs: [...cur, id].slice(0, 2) });
        if (run !== mine) return;
        mine.settingRefsData = d;
        renderContinuity(mine);
      } catch (e) {
        if (run !== mine) return;
        button.disabled = false;
        body.querySelector("#saiWarn")?.insertAdjacentHTML("beforeend", `<div class="sai-warn">⚠ ${esc(e.message)}</div>`);
      }
      return;
    }
    if (what === "rm-sref") {
      const mine = run;
      const idx = +button.dataset.idx;
      const cur = (mine.settingRefsData?.refs || []).filter((_, k) => k !== idx).map(r => r.id || r.filename || r.path);
      try {
        const d = await request("/api/ai/setting-refs", { project: mine.o.project, refs: cur });
        if (run !== mine) return;
        mine.settingRefsData = d;
        renderContinuity(mine);
      } catch (e) { }
      return;
    }
    if (what === "extract-chain") {
      const mine = run;
      button.disabled = true; button.textContent = "⏳ Đang rút khung cuối…";
      mine.chainError = "";
      try {
        const d = await request("/api/ai/last-frame", { project: mine.o.project, slot: mine.o.scenes[0], from_prev: true });
        if (run !== mine) return;
        mine.chainFrame = d;
        renderContinuity(mine);
      } catch (e) {
        if (run !== mine) return;
        mine.chainError = e.message;
        renderContinuity(mine);
      }
      return;
    }
    if (what === "clear-chain") {
      run.chainFrame = null; run.chainError = ""; run.chainDirect = false;
      renderContinuity(run);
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
      catch (e) { return phase("error", { error: friendly(e.message), resume: "images" }) }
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
  window.addEventListener("message", async e => {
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
      mount(); run = { o, phase: "setup", id: ++seq * 100, times: [], notes: "", since: Date.now(), editProxy: false, autoIpChecked: false, chainFrame: null, chainMode: "direct", chainDirect: false, chainError: "" }; show();
    }
  };
})();
