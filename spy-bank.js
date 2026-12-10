"use strict";
/* HV Studio — Hook & Format Bank + Sổ Hit-Rate (mở rộng cho trang Kho sáng tạo) */
(function () {
  const q = (s, r = document) => r.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const ws = q("main.workspace");
  if (!ws) return;

  const adsBlocks = [q(".ai-search"), q("#stats"), q(".collection-layout")].filter(Boolean);
  const state = {
    mode: new URLSearchParams(location.search).get("tab") || "ads",
    bank: null,
    ledger: null,
    pillar: "",
    hookCat: "",
    product: "",
    quickFill: "",
    hrProduct: "",
    hrChannel: "",
    hrOutcome: "",
  };
  if (!["ads", "hooks", "hitrate"].includes(state.mode)) state.mode = "ads";

  function toast(msg) {
    if (typeof window.notify === "function") return window.notify(msg);
    const t = q("#toast");
    if (!t) return;
    t.querySelector("span").textContent = msg;
    t.hidden = false;
    setTimeout(() => { t.hidden = true; }, 3500);
  }

  async function req(url, body) {
    const res = await fetch(url, body ? {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    } : { cache: "no-store" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) throw new Error(data.error || "Không thực hiện được thao tác.");
    return data;
  }

  function copyText(text, label) {
    const ok = () => toast(`✔ Đã chép ${label || "nội dung"} vào clipboard!`);
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).then(ok).catch(() => fallbackCopy(text, ok));
    } else {
      fallbackCopy(text, ok);
    }
  }
  function fallbackCopy(text, cb) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.append(ta);
    ta.select();
    try { document.execCommand("copy"); cb(); } catch { toast("Không tự chép được, hãy bôi đen Ctrl+C."); }
    ta.remove();
  }

  // Top mode tabs bar
  const modeBar = document.createElement("nav");
  modeBar.className = "bank-mode-bar";
  modeBar.setAttribute("aria-label", "Chế độ Kho sáng tạo");
  modeBar.innerHTML =
    '<button type="button" data-mode="ads">📚 Kho Quảng cáo &amp; Mẫu</button>' +
    '<button type="button" data-mode="hooks">🎣 Hook &amp; Format Bank</button>' +
    '<button type="button" data-mode="hitrate">📒 Sổ Hit-Rate</button>';
  const intro = q(".intro");
  if (intro) intro.after(modeBar);
  else ws.prepend(modeBar);

  const hooksPane = document.createElement("section");
  hooksPane.id = "hooksBankPane";
  hooksPane.className = "bank-pane";
  hooksPane.hidden = true;

  const hitPane = document.createElement("section");
  hitPane.id = "hitRatePane";
  hitPane.className = "bank-pane";
  hitPane.hidden = true;

  ws.append(hooksPane, hitPane);

  // Format Drawer dialog
  const fmtDlg = document.createElement("dialog");
  fmtDlg.id = "formatDrawer";
  fmtDlg.className = "bank-dialog";
  document.body.append(fmtDlg);

  // Custom Hook dialog
  const hookDlg = document.createElement("dialog");
  hookDlg.id = "addHookDialog";
  hookDlg.className = "bank-dialog";
  document.body.append(hookDlg);

  // Add/Edit Hit-Rate dialog
  const hrDlg = document.createElement("dialog");
  hrDlg.id = "hitRateDialog";
  hrDlg.className = "bank-dialog";
  document.body.append(hrDlg);

  function setMode(mode) {
    state.mode = mode;
    const url = new URL(location.href);
    if (mode === "ads") url.searchParams.delete("tab");
    else url.searchParams.set("tab", mode);
    history.replaceState(null, "", url);

    modeBar.querySelectorAll("button").forEach(b => b.classList.toggle("active", b.dataset.mode === mode));
    adsBlocks.forEach(el => { el.hidden = mode !== "ads"; });
    hooksPane.hidden = mode !== "hooks";
    hitPane.hidden = mode !== "hitrate";
    if (mode === "hooks") loadBank();
    if (mode === "hitrate") loadHitRate();
  }

  modeBar.onclick = e => {
    const b = e.target.closest("button[data-mode]");
    if (b) setMode(b.dataset.mode);
  };

  function pillarMeta(id) {
    return (state.bank?.pillars || []).find(p => p.id === id) || { id, label: id, short: id, color: "#9d9aff" };
  }
  function catLabel(id) {
    return (state.bank?.categories || []).find(c => c.id === id)?.label || id;
  }
  function channelLabel(id) {
    return (state.bank?.channels || []).find(c => c.id === id)?.label || id;
  }
  function outcomeLabel(id) {
    return (state.bank?.outcomes || []).find(o => o.id === id)?.label || id;
  }
  function formatName(id) {
    return (state.bank?.formats || []).find(f => f.id === id)?.name || id;
  }
  function productLabel(id) {
    const list = state.bank?.products || state.ledger?.products || [];
    return list.find(p => p.id === id)?.label || id || "Chung";
  }

  function highlightBrackets(text) {
    return esc(text).replace(/\[([^\]]+)\]/g, '<mark class="hk-slot">[$1]</mark>');
  }

  function applyQuickFill(text) {
    const fill = state.quickFill.trim();
    if (!fill) return text;
    return text.replace(/\[[^\]]+\]/, fill);
  }

  /* ======================== HOOK & FORMAT BANK ======================== */

  async function loadBank() {
    if (!state.bank) {
      hooksPane.innerHTML = '<div class="empty"><h3>Đang tải Hook &amp; Format Bank…</h3></div>';
      try {
        state.bank = await req("/api/creative-bank");
        if (!state.product) state.product = state.bank.defaultProduct || (state.bank.products?.[0]?.id || "");
      } catch (e) {
        hooksPane.innerHTML = `<div class="empty"><h3>Không tải được dữ liệu</h3><p>${esc(e.message)}</p></div>`;
        return;
      }
    }
    renderBank();
  }

  function renderBank() {
    const b = state.bank;
    if (!b) return;
    const prodOpts = (b.products || []).map(p => `<option value="${esc(p.id)}"${p.id === state.product ? " selected" : ""}>${esc(p.label)}</option>`).join("");
    const formats = (b.formats || []).filter(f => !state.pillar || f.pillar === state.pillar);
    const hooks = (b.hooks || []).filter(h => (!state.pillar || h.pillar === state.pillar) && (!state.hookCat || h.category === state.hookCat));

    hooksPane.innerHTML = `
      <div class="bank-toolbar">
        <label>Sản phẩm đang lên ý tưởng
          <select id="bkProduct">${prodOpts || '<option value="">Sản phẩm của bạn</option>'}</select>
        </label>
        <label class="grow"><span>Thay thử nhanh vào ô <code>[...]</code> đầu tiên (tùy chọn)</span>
          <input id="bkQuickFill" placeholder="VD: rổ bóng rổ treo cửa / kem bôi môi / nỗi đau khách…" value="${esc(state.quickFill)}">
        </label>
        <button type="button" class="primary" id="bkAddHook">＋ Thêm Hook mới</button>
      </div>

      <div class="bank-chips" id="bkPillars" aria-label="Chiến lược 1-2-3">
        <button type="button" class="bank-chip${!state.pillar ? " on" : ""}" data-p="">Tất cả 3 dạng nội dung</button>
        ${(b.pillars || []).map(p => `<button type="button" class="bank-chip${state.pillar === p.id ? " on" : ""}" data-p="${esc(p.id)}">${esc(p.label)}</button>`).join("")}
      </div>

      <div class="bank-section-head">
        <div>
          <h2>🎬 11 Định dạng Video thực chiến (${formats.length})</h2>
          <p>Mỗi mẫu gồm đúng 3 bước: <b>01 Hook → 02 Bằng chứng → 03 Ưu đãi (nói ra không chèn chữ)</b>. Bấm “Làm mẫu này” để đổi biến số và chép prompt dựng luôn.</p>
        </div>
      </div>
      <div class="fmt-grid">
        ${formats.map(f => {
          const pm = pillarMeta(f.pillar);
          return `<article class="fmt-card">
            <div class="fmt-top">
              <span class="pillar-pill" style="--pc:${pm.color}">${esc(pm.short)}</span>
              <span class="dur-pill">⏱ ${esc(f.duration)}</span>
            </div>
            <h3>${esc(f.name)}</h3>
            <p class="fmt-formula">${esc(f.formula)}</p>
            <div class="fmt-steps-mini">${f.steps.map(s => `<span><b>${esc(s.num)}</b> ${esc(s.title)}</span>`).join("")}</div>
            <div class="fmt-actions">
              <button type="button" class="primary" data-fmt="${esc(f.id)}">✨ Làm mẫu này</button>
            </div>
          </article>`;
        }).join("")}
      </div>

      <div class="bank-section-head" style="margin-top:34px">
        <div>
          <h2>🎣 Kho Công thức Hook điền chỗ trống <code>[...]</code> (${hooks.length})</h2>
          <p>Mỗi Hook kèm sẵn hướng dẫn <b>2 giây đầu</b> để tránh AI slop và giữ chân người xem ngay khung hình đầu tiên.</p>
        </div>
      </div>
      <div class="bank-chips" id="bkCats">
        <button type="button" class="bank-chip${!state.hookCat ? " on" : ""}" data-c="">Mọi nhóm Hook</button>
        ${(b.categories || []).map(c => `<button type="button" class="bank-chip${state.hookCat === c.id ? " on" : ""}" data-c="${esc(c.id)}">${esc(c.label)}</button>`).join("")}
      </div>
      <div class="hook-grid">
        ${hooks.map(h => {
          const pm = pillarMeta(h.pillar);
          const shown = applyQuickFill(h.template);
          return `<article class="hook-card">
            <div class="fmt-top">
              <span class="pillar-pill" style="--pc:${pm.color}">${esc(pm.short)}</span>
              <span class="dur-pill">${esc(catLabel(h.category))}</span>
              ${!h.builtin ? `<button type="button" class="quiet hk-del" data-del-hook="${esc(h.id)}" title="Xóa Hook tự thêm">🗑</button>` : ""}
            </div>
            <p class="hk-tpl">${highlightBrackets(shown)}</p>
            ${h.en ? `<p class="hk-en">EN: ${highlightBrackets(h.en)}</p>` : ""}
            ${h.first2s ? `<details class="hk-2s"><summary>🎬 2 giây đầu &amp; cách quay</summary><p>${esc(h.first2s)}</p>${h.note ? `<small>${esc(h.note)}</small>` : ""}</details>` : ""}
            <div class="hook-actions">
              <button type="button" data-copy-hook="${esc(h.id)}">📋 Chép Hook</button>
              <button type="button" class="primary" data-prompt-hook="${esc(h.id)}">✨ Chép Prompt kịch bản</button>
            </div>
          </article>`;
        }).join("") || '<div class="empty"><h3>Không có Hook nào khớp bộ lọc</h3></div>'}
      </div>
    `;

    q("#bkProduct").onchange = e => { state.product = e.target.value; };
    q("#bkQuickFill").oninput = e => {
      state.quickFill = e.target.value;
      // Live update displayed templates without losing input focus
      renderHooksOnly();
    };
    q("#bkAddHook").onclick = openAddHookDialog;
    q("#bkPillars").onclick = e => {
      const btn = e.target.closest("[data-p]");
      if (btn) { state.pillar = btn.dataset.p; renderBank(); }
    };
    q("#bkCats").onclick = e => {
      const btn = e.target.closest("[data-c]");
      if (btn) { state.hookCat = btn.dataset.c; renderBank(); }
    };
    hooksPane.onclick = async e => {
      const fBtn = e.target.closest("[data-fmt]");
      if (fBtn) return openFormatDrawer(fBtn.dataset.fmt);
      const cpBtn = e.target.closest("[data-copy-hook]");
      if (cpBtn) {
        const h = (state.bank?.hooks || []).find(x => x.id === cpBtn.dataset.copyHook);
        if (h) copyText(applyQuickFill(h.template) + (h.en ? `\n(EN: ${h.en})` : ""), "công thức Hook");
        return;
      }
      const prBtn = e.target.closest("[data-prompt-hook]");
      if (prBtn) {
        const h = (state.bank?.hooks || []).find(x => x.id === prBtn.dataset.promptHook);
        if (h) copyText(buildHookPrompt(h), "Prompt kịch bản từ Hook");
        return;
      }
      const delBtn = e.target.closest("[data-del-hook]");
      if (delBtn && confirm("Xóa công thức Hook tự thêm này?")) {
        try {
          await req("/api/creative-bank/hook/delete", { id: delBtn.dataset.delHook });
          state.bank = await req("/api/creative-bank");
          renderBank();
          toast("Đã xóa Hook.");
        } catch (err) { toast(err.message); }
      }
    };
  }

  function renderHooksOnly() {
    const b = state.bank;
    if (!b) return;
    const hooks = (b.hooks || []).filter(h => (!state.pillar || h.pillar === state.pillar) && (!state.hookCat || h.category === state.hookCat));
    hooksPane.querySelectorAll(".hook-card").forEach((card, idx) => {
      const h = hooks[idx];
      if (!h) return;
      const el = card.querySelector(".hk-tpl");
      if (el) el.innerHTML = highlightBrackets(applyQuickFill(h.template));
    });
  }

  function buildHookPrompt(h) {
    const prod = productLabel(state.product);
    const filled = applyQuickFill(h.template);
    return [
      `Viết kịch bản video dọc 9:16 (20–28s) để dựng trên HV Studio cho sản phẩm: ${prod}`,
      `Nhóm chiến lược: ${pillarMeta(h.pillar).label}`,
      `Công thức Hook mở đầu: "${filled}"${h.en ? ` (Tiếng Anh tham khảo: "${h.en}")` : ""}`,
      `Hướng dẫn 2 giây đầu (BẮT BUỘC bám theo): ${h.first2s || "Vào thẳng hành động thật trong ánh sáng tự nhiên, không chào hỏi."}`,
      ``,
      `Cấu trúc 3 bước cố định:`,
      `01. HOOK (0–3s): Đánh trúng 2 giây đầu ở trên, chữ ngắn ≤ 6 từ ở vùng an toàn.`,
      `02. BẰNG CHỨNG (3–20s): Chứng minh bằng hình ảnh/test thật (không nói chung chung, không claim cấm).`,
      `03. ƯU ĐÃI / CTA (20–28s): Một lý do mua/comment tự nhiên — NÓI RA bằng giọng đọc, hạn chế dán chữ sale che khung hình.`,
      ``,
      `Xuất dạng bảng cảnh: [Cảnh | Giây | Hình ảnh / Góc quay | Lời đọc | Chữ trên hình | SFX].`,
    ].join("\n");
  }

  function openFormatDrawer(fmtId) {
    const f = (state.bank?.formats || []).find(x => x.id === fmtId);
    if (!f) return;
    const pm = pillarMeta(f.pillar);
    const prodName = productLabel(state.product);
    fmtDlg.innerHTML = `
      <div class="dialog-head">
        <div>
          <p class="eyebrow">${esc(pm.label)} · ⏱ ${esc(f.duration)}</p>
          <h2>${esc(f.name)}</h2>
        </div>
        <button type="button" id="fdClose" aria-label="Đóng">✕</button>
      </div>
      <p class="fmt-formula" style="margin-top:0">${esc(f.formula)}</p>
      <div class="fd-steps">
        ${f.steps.map(s => `<div class="fd-step"><span>${esc(s.num)}</span><div><strong>${esc(s.title)}</strong><p>${esc(s.desc)}</p></div></div>`).join("")}
      </div>
      <div class="fd-vars">
        <h3>3 biến số cần thay cho video này</h3>
        <div class="form-row">
          <label>Sản phẩm<input id="fdProd" value="${esc(prodName)}"></label>
          <label>Creator / Góc quay<input id="fdCreator" value="${esc(f.defaults?.creator || "")}"></label>
        </div>
        <label>Căn phòng / Bối cảnh<input id="fdRoom" value="${esc(f.defaults?.room || "")}"></label>
        <label>Câu mở đầu (Hook 0–3s)<textarea id="fdOpening" rows="2">${esc(applyQuickFill(f.defaults?.opening || ""))}</textarea></label>
        <label>Prompt sẵn dùng cho AI / HV Studio<textarea id="fdPrompt" rows="8" readonly></textarea></label>
      </div>
      <div class="dialog-actions">
        <button type="button" id="fdLogHit">📒 Ghi vào Sổ Hit-Rate</button>
        <button type="button" class="primary" id="fdCopy">📋 Chép Prompt</button>
      </div>
    `;

    const buildPrompt = () => {
      const prod = q("#fdProd", fmtDlg).value.trim() || prodName;
      const creator = q("#fdCreator", fmtDlg).value.trim();
      const room = q("#fdRoom", fmtDlg).value.trim();
      const opening = q("#fdOpening", fmtDlg).value.trim();
      q("#fdPrompt", fmtDlg).value = [
        `Lên kịch bản + bảng cảnh HV Studio (${f.duration}) theo định dạng: ${f.name}`,
        `Chiến lược nội dung: ${pm.label}`,
        `Sản phẩm: ${prod}`,
        `Creator / Góc quay: ${creator}`,
        `Bối cảnh (ánh sáng tự nhiên, tắt đèn trần): ${room}`,
        `Câu mở đầu (0–3s): "${opening}"`,
        ``,
        `Đi đúng 3 bước cố định:`,
        ...f.steps.map(s => `${s.num}. ${s.title}: ${s.desc}`),
        ``,
        `Yêu cầu xuất: Bảng từng cảnh (thời lượng, mô tả quay/ref 3D, lời thoại claim-safe, chữ trên hình gọn, gợi ý SFX & nhịp cắt).`,
      ].join("\n");
    };
    buildPrompt();
    ["#fdProd", "#fdCreator", "#fdRoom", "#fdOpening"].forEach(sel => q(sel, fmtDlg).oninput = buildPrompt);
    q("#fdClose", fmtDlg).onclick = () => fmtDlg.close();
    q("#fdCopy", fmtDlg).onclick = () => copyText(q("#fdPrompt", fmtDlg).value, `Prompt mẫu “${f.name}”`);
    q("#fdLogHit", fmtDlg).onclick = () => {
      const opening = q("#fdOpening", fmtDlg).value.trim();
      fmtDlg.close();
      setMode("hitrate");
      setTimeout(() => openHitRateDialog({
        product: state.product,
        format: f.id,
        pillar: f.pillar,
        hook: opening,
        title: `${f.name} — ${new Date().toLocaleDateString("vi-VN")}`,
      }), 150);
    };
    fmtDlg.showModal();
  }

  function openAddHookDialog() {
    const b = state.bank;
    hookDlg.innerHTML = `
      <form id="addHookForm">
        <div class="dialog-head">
          <div><p class="eyebrow">HOOK BANK</p><h2>Thêm công thức Hook mới</h2></div>
          <button type="button" id="ahClose" aria-label="Đóng">✕</button>
        </div>
        <label>Công thức Hook (dùng <code>[...]</code> cho chỗ trống)
          <textarea name="template" rows="3" required placeholder="VD: POV: Khi [đối tượng] cuối cùng cũng xử lý được [vấn đề]…"></textarea>
        </label>
        <label>Bản tiếng Anh (tùy chọn)
          <input name="en" placeholder="VD: POV: When [person] finally fixes [problem]…">
        </label>
        <div class="form-row">
          <label>Nhóm Hook<select name="category">${(b.categories || []).map(c => `<option value="${esc(c.id)}">${esc(c.label)}</option>`).join("")}</select></label>
          <label>Dạng chiến lược (1–2–3)<select name="pillar">${(b.pillars || []).map(p => `<option value="${esc(p.id)}">${esc(p.label)}</option>`).join("")}</select></label>
        </div>
        <label>Hướng dẫn 2 giây đầu &amp; góc quay
          <textarea name="first2s" rows="2" placeholder="VD: Quay cận tay thao tác thật trong nắng tự nhiên, cắt sang biểu cảm trong 1.5s đầu."></textarea>
        </label>
        <label>Ghi chú thêm (tùy chọn)<input name="note" placeholder="VD: Rất hợp IG Reels & TikTok…"></label>
        <div class="dialog-actions">
          <button type="button" id="ahCancel">Hủy</button>
          <button type="submit" class="primary">Lưu vào Hook Bank</button>
        </div>
      </form>
    `;
    q("#ahClose", hookDlg).onclick = q("#ahCancel", hookDlg).onclick = () => hookDlg.close();
    q("#addHookForm", hookDlg).onsubmit = async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await req("/api/creative-bank/hook", Object.fromEntries(fd.entries()));
        state.bank = await req("/api/creative-bank");
        hookDlg.close();
        renderBank();
        toast("✔ Đã lưu công thức Hook mới!");
      } catch (err) { toast(err.message); }
    };
    hookDlg.showModal();
  }

  /* ======================== SỔ HIT-RATE ======================== */

  async function loadHitRate() {
    if (!state.bank) {
      try { state.bank = await req("/api/creative-bank"); } catch {}
    }
    const qs = new URLSearchParams();
    if (state.hrProduct) qs.set("product", state.hrProduct);
    if (state.hrChannel) qs.set("channel", state.hrChannel);
    if (state.hrOutcome) qs.set("outcome", state.hrOutcome);
    try {
      state.ledger = await req("/api/hit-rate" + (qs.toString() ? "?" + qs.toString() : ""));
    } catch (e) {
      hitPane.innerHTML = `<div class="empty"><h3>Không tải được Sổ Hit-Rate</h3><p>${esc(e.message)}</p></div>`;
      return;
    }
    renderHitRate();
  }

  function renderHitRate() {
    const data = state.ledger;
    const b = state.bank || {};
    if (!data) return;
    const s = data.summary || {};
    const prods = data.products || b.products || [];
    const topFmt = s.by_format?.[0];
    const pil = s.by_pillar || [];
    const p1 = pil.find(x => x.id === "awareness")?.total || 0;
    const p2 = pil.find(x => x.id === "trust")?.total || 0;
    const p3 = pil.find(x => x.id === "promo")?.total || 0;
    const trustWarn = s.total >= 3 && p2 === 0 ? '<small style="color:#f59e0b;display:block;margin-top:4px">⚠ Chưa có video Dạng 2 (giải tỏa nghi ngờ)!</small>' : "";

    hitPane.innerHTML = `
      <div class="bank-toolbar">
        <label>Sản phẩm
          <select id="hrProd"><option value="">Tất cả sản phẩm</option>${prods.map(p => `<option value="${esc(p.id)}"${p.id === state.hrProduct ? " selected" : ""}>${esc(p.label)}</option>`).join("")}</select>
        </label>
        <label>Kênh đăng
          <select id="hrChan"><option value="">Tất cả kênh</option>${(b.channels || []).map(c => `<option value="${esc(c.id)}"${c.id === state.hrChannel ? " selected" : ""}>${esc(c.label)}</option>`).join("")}</select>
        </label>
        <label>Kết quả
          <select id="hrOut"><option value="">Tất cả kết quả</option>${(b.outcomes || []).map(o => `<option value="${esc(o.id)}"${o.id === state.hrOutcome ? " selected" : ""}>${esc(o.label)}</option>`).join("")}</select>
        </label>
        <button type="button" class="primary" id="hrAddBtn">＋ Ghi video / batch mới</button>
      </div>

      <section class="stats" style="margin-bottom:20px">
        <div class="stat"><span>Tổng video theo dõi</span><strong>${s.total || 0}</strong><small style="color:var(--mut)">${s.testing || 0} đang test · ${s.decided || 0} đã chốt</small></div>
        <div class="stat"><span>Hit-Rate (Tỉ lệ thắng)</span><strong>${s.hit_rate || 0}%</strong><small style="color:var(--mut)">🔥 ${s.wins || 0} thắng · 🟡 ${s.draws || 0} hòa · ❌ ${s.losses || 0} thua</small></div>
        <div class="stat"><span>Cân bằng 1–2–3 (View / Tin / Vợt)</span><strong>${p1} / ${p2} / ${p3}</strong>${trustWarn || '<small style="color:var(--mut)">Xoay vòng đều 3 dạng để ra đơn thật</small>'}</div>
        <div class="stat"><span>Format thắng nhiều nhất</span><strong style="font-size:18px;margin-top:8px">${topFmt ? esc(topFmt.name) : "Chưa có"}</strong><small style="color:var(--mut)">${topFmt ? `${topFmt.wins}/${topFmt.decided} thắng (${topFmt.hit_rate}%)` : "Cập nhật kết quả Win/Loss để tự tính"}</small></div>
      </section>

      ${s.by_format?.length ? `
        <div class="hr-breakdown">
          <h3>📊 Hit-Rate theo từng Định dạng (Format)</h3>
          <div class="hr-fmt-chips">
            ${s.by_format.map(r => `<div class="hr-fmt-pill"><b>${esc(r.name)}</b><span>${r.wins} thắng / ${r.total} bài</span><em>${r.hit_rate}%</em></div>`).join("")}
          </div>
        </div>` : ""}

      <div class="hr-list">
        ${(data.entries || []).map(e => {
          const pm = pillarMeta(e.pillar);
          return `<article class="hr-card outcome-${esc(e.outcome)}" data-id="${esc(e.id)}">
            <div class="hr-main">
              <div class="fmt-top">
                <span class="pillar-pill" style="--pc:${pm.color}">${esc(pm.short)}</span>
                <span class="dur-pill">${esc(channelLabel(e.channel))}</span>
                <span class="dur-pill">${esc(formatName(e.format))}</span>
                ${e.product ? `<span class="dur-pill">📦 ${esc(productLabel(e.product))}</span>` : ""}
                <span class="dur-pill">📅 ${esc(e.date)}</span>
              </div>
              <h3>${esc(e.title)}</h3>
              ${e.hook ? `<p class="hr-hook">🎣 ${esc(e.hook)}</p>` : ""}
              ${(e.views || e.orders) ? `<p class="hr-metrics">${e.views ? `👁 ${esc(e.views)}` : ""}${e.views && e.orders ? " · " : ""}${e.orders ? `🛒 ${esc(e.orders)}` : ""}</p>` : ""}
              ${e.learning ? `<p class="card-note" style="margin:6px 0 0">💡 Bài học: ${esc(e.learning)}</p>` : ""}
            </div>
            <div class="hr-side">
              <label>Trạng thái nhanh
                <select class="hr-quick-out" data-qid="${esc(e.id)}">
                  ${(b.outcomes || []).map(o => `<option value="${esc(o.id)}"${o.id === e.outcome ? " selected" : ""}>${esc(o.label)}</option>`).join("")}
                </select>
              </label>
              <div class="hr-btns">
                ${e.project ? `<a class="primary" href="/pro?project=${encodeURIComponent(e.project)}" target="_blank" rel="noopener">🎬 Mở trong Studio ↗</a>` : ""}
                <button type="button" data-hr-edit="${esc(e.id)}">✏️ Sửa</button>
                <button type="button" data-hr-del="${esc(e.id)}" style="color:var(--red)">Xóa</button>
              </div>
            </div>
          </article>`;
        }).join("") || `<div class="empty"><h3>Sổ Hit-Rate đang trống</h3><p>Mỗi lần đăng video Ads hoặc Organic, bấm “＋ Ghi video / batch mới” để lưu lại Format, Hook, kết quả Thắng/Thua và bài học. Sau vài chục bài bạn sẽ thấy ngay Format nào kiếm tiền thật.</p><button type="button" class="primary" id="hrEmptyAdd">＋ Ghi bài đầu tiên</button></div>`}
      </div>
    `;

    q("#hrProd").onchange = e => { state.hrProduct = e.target.value; loadHitRate(); };
    q("#hrChan").onchange = e => { state.hrChannel = e.target.value; loadHitRate(); };
    q("#hrOut").onchange = e => { state.hrOutcome = e.target.value; loadHitRate(); };
    q("#hrAddBtn").onclick = () => openHitRateDialog();
    q("#hrEmptyAdd")?.addEventListener("click", () => openHitRateDialog());

    hitPane.onchange = async e => {
      const sel = e.target.closest(".hr-quick-out");
      if (!sel) return;
      try {
        await req("/api/hit-rate/update", { id: sel.dataset.qid, outcome: sel.value });
        await loadHitRate();
        toast("✔ Đã cập nhật kết quả Hit-Rate.");
      } catch (err) { toast(err.message); }
    };
    hitPane.onclick = async e => {
      const ed = e.target.closest("[data-hr-edit]");
      if (ed) {
        const entry = (state.ledger?.entries || []).find(x => x.id === ed.dataset.hrEdit);
        if (entry) openHitRateDialog(entry);
        return;
      }
      const dl = e.target.closest("[data-hr-del]");
      if (dl && confirm("Xóa dòng này khỏi Sổ Hit-Rate?")) {
        try {
          await req("/api/hit-rate/delete", { id: dl.dataset.hrDel });
          await loadHitRate();
          toast("Đã xóa khỏi Sổ Hit-Rate.");
        } catch (err) { toast(err.message); }
      }
    };
  }

  function openHitRateDialog(existing = null) {
    const b = state.bank || {};
    const prods = state.ledger?.products || b.products || [];
    const projs = state.ledger?.projects || [];
    const isEdit = !!(existing && existing.id);
    const val = existing || {
      product: state.hrProduct || b.defaultProduct || (prods[0]?.id || ""),
      channel: state.hrChannel || "ig_organic",
      pillar: "trust",
      format: "ugc_review",
      outcome: "testing",
      date: new Date().toISOString().slice(0, 10),
    };
    hrDlg.innerHTML = `
      <form id="hrForm">
        <div class="dialog-head">
          <div><p class="eyebrow">SỔ HIT-RATE</p><h2>${isEdit ? "Cập nhật kết quả video" : "Ghi video / batch mới"}</h2></div>
          <button type="button" id="hrClose" aria-label="Đóng">✕</button>
        </div>
        <label>Tên video / batch<input name="title" required value="${esc(val.title || "")}" placeholder="VD: Batch 01 — Test treo cửa ném hoodie nặng"></label>
        <div class="form-row">
          <label>Sản phẩm<select name="product"><option value="">(Chung)</option>${prods.map(p => `<option value="${esc(p.id)}"${p.id === val.product ? " selected" : ""}>${esc(p.label)}</option>`).join("")}</select></label>
          <label>Liên kết dự án HV Studio (tùy chọn)
            <input name="project" list="hrProjList" value="${esc(val.project || "")}" placeholder="Chọn tên dự án để mở nhanh…">
            <datalist id="hrProjList">${projs.map(n => `<option value="${esc(n)}">`).join("")}</datalist>
          </label>
        </div>
        <div class="form-row">
          <label>Kênh đăng<select name="channel">${(b.channels || []).map(c => `<option value="${esc(c.id)}"${c.id === val.channel ? " selected" : ""}>${esc(c.label)}</option>`).join("")}</select></label>
          <label>Chiến lược 1–2–3<select name="pillar">${(b.pillars || []).map(p => `<option value="${esc(p.id)}"${p.id === val.pillar ? " selected" : ""}>${esc(p.label)}</option>`).join("")}</select></label>
        </div>
        <div class="form-row">
          <label>Định dạng (Format)<select name="format">${(b.formats || []).map(f => `<option value="${esc(f.id)}"${f.id === val.format ? " selected" : ""}>${esc(f.name)}</option>`).join("")}</select></label>
          <label>Ngày đăng<input type="date" name="date" value="${esc(val.date || new Date().toISOString().slice(0, 10))}"></label>
        </div>
        <label>Hook đã dùng<input name="hook" value="${esc(val.hook || "")}" placeholder="Câu hook 3 giây đầu…"></label>
        <div class="form-row">
          <label>Kết quả<select name="outcome">${(b.outcomes || []).map(o => `<option value="${esc(o.id)}"${o.id === val.outcome ? " selected" : ""}>${esc(o.label)}</option>`).join("")}</select></label>
          <label>Lượt xem / CTR / Hook 3s<input name="views" value="${esc(val.views || "")}" placeholder="VD: 145K views · Hook 34%"></label>
        </div>
        <label>Đơn hàng / ROAS / Comment hỏi link<input name="orders" value="${esc(val.orders || "")}" placeholder="VD: 12 đơn · 48 comment hỏi link"></label>
        <label>Bài học rút ra (Learning)<textarea name="learning" rows="2" placeholder="VD: Cảnh test kéo khóa 2 giây giữ xem tới giây 18 → nhân bản làm v2 đổi hook!">${esc(val.learning || "")}</textarea></label>
        <div class="dialog-actions">
          <button type="button" id="hrCancel">Hủy</button>
          <button type="submit" class="primary">${isEdit ? "Lưu cập nhật" : "Lưu vào Sổ Hit-Rate"}</button>
        </div>
      </form>
    `;
    q("#hrClose", hrDlg).onclick = q("#hrCancel", hrDlg).onclick = () => hrDlg.close();
    q("#hrForm", hrDlg).onsubmit = async e => {
      e.preventDefault();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      try {
        if (isEdit) {
          payload.id = existing.id;
          await req("/api/hit-rate/update", payload);
        } else {
          await req("/api/hit-rate/add", payload);
        }
        hrDlg.close();
        await loadHitRate();
        toast(isEdit ? "✔ Đã cập nhật dòng Hit-Rate!" : "✔ Đã ghi vào Sổ Hit-Rate!");
      } catch (err) { toast(err.message); }
    };
    hrDlg.showModal();
  }

  setMode(state.mode);
})();
