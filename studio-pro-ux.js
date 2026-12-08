/* HV Studio Pro UX — Menu chuột phải chuẩn CapCut, sửa trực tiếp trên khung hình & phím tắt. */
(function () {
  "use strict";

  const QUICK_TEXT_RECIPES = [
    { id: "chipWhite", label: "Chip trắng", patch: { style: "chip-white", fg: "#111111", bg: "#ffffff", stroke: "", font: "sans", weight: "bold", radius: 18, pad: 14, anim: "pop" } },
    { id: "hookRed", label: "Hook đỏ", patch: { style: "outline", fg: "#ff3b30", bg: "", stroke: "#ffffff", sw: 6, font: "sans", weight: "black", anim: "pop" } },
    { id: "serifTitle", label: "Tiêu đề Serif", patch: { style: "outline", fg: "#ffffff", bg: "", stroke: "#111111", sw: 5, font: "serif", weight: "bold", anim: "slide" } },
    { id: "serifCard", label: "Thẻ Serif", patch: { style: "chip-white", fg: "#1a1a1a", bg: "#ffffff", stroke: "", font: "serif", weight: "bold", radius: 14, pad: 16, anim: "pop" } },
    { id: "viralGold", label: "Phụ đề vàng", patch: { style: "outline", fg: "#ffd84d", bg: "", stroke: "#000000", sw: 6, font: "sans", weight: "black", anim: "pop" } },
    { id: "keywordBlock", label: "Khối vàng", patch: { style: "chip-white", fg: "#111111", bg: "#ffd84d", stroke: "", font: "sans", weight: "black", radius: 10, pad: 12, anim: "pop" } },
    { id: "newsCaption", label: "Tin tức", patch: { style: "outline", fg: "#ffffff", bg: "", stroke: "#000000", sw: 8, font: "sans", weight: "black", anim: "slide" } },
  ];

  const QUICK_ANIMS = [
    { id: "slide", label: "Trượt lên" },
    { id: "pop", label: "Bật ra" },
    { id: "drop", label: "Thả xuống" },
    { id: "fade", label: "Hiện dần" },
    { id: "none", label: "Đứng im" },
  ];

  let proClipboard = null; // { kind: "text"|"layers", data: ... }
  let voiceQuickAudio = null;

  function cloneJson(v) {
    return JSON.parse(JSON.stringify(v));
  }

  function markDirtyAndRefresh(msg, { timeline = false } = {}) {
    dirty = true;
    if (typeof lastPrev !== "undefined" && lastPrev) {
      prevStale = true;
      if (typeof updCap === "function") updCap();
    }
    if (timeline && typeof buildTL === "function") buildTL();
    else if (typeof buildLanes === "function") buildLanes();
    if (typeof renderSlot === "function") renderSlot();
    if (typeof renderStage === "function") renderStage();
    if (typeof histPush === "function") histPush();
    if (msg && typeof status === "function") status(msg);
  }

  /* ---------- Menu chuột phải nâng cao (hỗ trợ phân cách, phím tắt, hàng chip nhanh) ---------- */
  function showProMenu(event, anchor, title, items) {
    const menu = $("#layerMenu"), titleEl = $("#layerMenuTitle"), listEl = $("#layerMenuItems");
    if (!menu || !listEl) return;
    if (titleEl) titleEl.textContent = title || "Thao tác nhanh";
    const nodes = [];
    for (const item of items) {
      if (!item) continue;
      if (item === "---") {
        nodes.push(document.createElement("hr"));
        continue;
      }
      if (item.chips) {
        const wrap = document.createElement("div");
        wrap.className = "ctx-sub";
        for (const ch of item.chips) {
          const b = document.createElement("button");
          b.type = "button";
          b.textContent = ch.label;
          b.onclick = () => {
            if (typeof closeLayerMenu === "function") closeLayerMenu();
            ch.click();
          };
          wrap.appendChild(b);
        }
        nodes.push(wrap);
        continue;
      }
      const btn = document.createElement("button");
      btn.type = "button";
      if (item.danger) btn.className = "danger";
      const lbl = document.createElement("span");
      lbl.textContent = item.label;
      btn.appendChild(lbl);
      if (item.hk) {
        const hk = document.createElement("span");
        hk.className = "hk";
        hk.textContent = item.hk;
        btn.appendChild(hk);
      }
      btn.onclick = () => {
        if (typeof closeLayerMenu === "function") closeLayerMenu();
        item.click();
      };
      nodes.push(btn);
    }
    listEl.replaceChildren(...nodes);
    menu.hidden = false;
    const rect = menu.getBoundingClientRect();
    let x = event.clientX || (anchor?.getBoundingClientRect?.().left ?? 100);
    let y = event.clientY || (anchor?.getBoundingClientRect?.().bottom ?? 100);
    if (x + rect.width > window.innerWidth - 10) x = Math.max(8, window.innerWidth - rect.width - 10);
    if (y + rect.height > window.innerHeight - 10) y = Math.max(8, window.innerHeight - rect.height - 10);
    menu.style.left = x + "px";
    menu.style.top = y + "px";
  }

  /* ---------- 1. Menu chuột phải cho CẢNH (clip nền trên timeline #tl .sl) ---------- */
  function openSceneContextMenu(event, sceneIndex, anchor) {
    if (!P || !P.slots[sceneIndex]) return;
    if (playing) setPlaying(false);
    const slot = P.slots[sceneIndex];
    if (sel !== sceneIndex) {
      clearLayerSelection();
      sel = sceneIndex;
      seekBoth(slot.a);
      buildTLStripOnly();
      renderSlot();
    }
    const hasClip = !!(slot.clip && slot.clip.path);
    const speedChips = [0.5, 0.75, 1, 1.25, 1.5, 2].map(sp => ({
      label: (Number(slot.clip?.speed || 1) === sp ? "✓ " : "") + "×" + sp,
      click: () => {
        if (!slot.clip) return;
        slot.clip.speed = sp;
        markDirtyAndRefresh(`Tốc độ cảnh ${sceneIndex + 1}: ×${sp}`, { timeline: true });
      },
    }));

    const items = [
      { label: "✂ Cắt đôi cảnh tại kim đỏ", hk: "Ctrl+B", click: () => { if (typeof splitSlot === "function") splitSlot(); } },
      {
        label: "🔀 Đổi clip nguồn cho cảnh này…",
        click: () => {
          $("#tabs button[data-p=p1]")?.click();
          pickTarget = "base";
          $("#tAddL")?.classList.remove("on");
          $("#q")?.focus();
          status(`Chọn 1 clip trong thư viện để thay cho Cảnh ${sceneIndex + 1}`);
        },
      },
      hasClip ? { chips: speedChips } : null,
      hasClip ? {
        label: slot.clip.audio ? "🔇 Tắt tiếng gốc của clip" : "🔊 Lấy tiếng gốc của clip",
        click: () => {
          slot.clip.audio = !slot.clip.audio;
          markDirtyAndRefresh(slot.clip.audio ? `Đã bật tiếng gốc cảnh ${sceneIndex + 1}` : `Đã tắt tiếng gốc cảnh ${sceneIndex + 1}`, { timeline: true });
        },
      } : null,
      sceneIndex < P.slots.length - 1 ? {
        label: "⇄ Chỉnh hiệu ứng chuyển cảnh…",
        click: () => { if (typeof openTransition === "function") openTransition(sceneIndex); },
      } : null,
      { label: "✨ Dựng lại cảnh bằng AI (Muse)", click: () => $("#tAI")?.click() },
      "---",
      { label: "T+ Thêm chữ vào cảnh này", click: () => $("#tAddT")?.click() },
      { label: "▣+ Thêm lớp ảnh / video", click: () => $("#tAddL")?.click() },
      { label: "🔊 Thêm tiếng động (SFX)", click: () => $("#openSfxLibrary")?.click() },
      proClipboard ? { label: "📋 Dán " + (proClipboard.kind === "text" ? "chữ" : "lớp") + " vào cảnh này", hk: "Ctrl+V", click: pasteToCurrentScene } : null,
      hasClip ? "---" : null,
      hasClip ? {
        label: "🗑 Gỡ clip khỏi cảnh này",
        danger: true,
        click: () => {
          slot.clip = null;
          markDirtyAndRefresh(`Đã gỡ clip cảnh ${sceneIndex + 1}`, { timeline: true });
        },
      } : null,
    ];
    showProMenu(event, anchor, `Cảnh ${sceneIndex + 1} (${fmt(slot.b - slot.a)}s)`, items);
  }

  /* ---------- 2. Menu chuột phải đầy đủ cho CHỮ ---------- */
  function openCapCutTextMenu(event, sceneIndex, text, anchor) {
    if (!P || !P.slots[sceneIndex]) return;
    if (playing) setPlaying(false);
    const slot = P.slots[sceneIndex];
    const idx = slot.texts.indexOf(text);
    if (idx < 0) return;
    if (sel !== sceneIndex) {
      clearLayerSelection();
      sel = sceneIndex;
      buildTL();
    }
    selText = idx;
    renderSlot();
    renderStage();
    buildLanes();

    const styleChips = QUICK_TEXT_RECIPES.map(r => ({
      label: r.label,
      click: () => {
        Object.assign(text, r.patch);
        markDirtyAndRefresh(`Đã đổi chữ sang kiểu ${r.label}`);
      },
    }));
    const animChips = QUICK_ANIMS.map(a => ({
      label: (text.anim === a.id ? "✓ " : "") + a.label,
      click: () => {
        text.anim = a.id;
        markDirtyAndRefresh(`Hiệu ứng chữ: ${a.label}`);
      },
    }));

    const items = [
      { label: "✏ Sửa chữ trực tiếp trên khung hình", hk: "Double-click", click: () => startInlineTextEdit(sceneIndex, text) },
      {
        label: "🎨 Bảng hiệu ứng & kiểu chữ chi tiết…",
        click: () => {
          $("#tabs button[data-p=p1]")?.click();
          if (typeof openTextEditor === "function") openTextEditor();
        },
      },
      { chips: styleChips },
      { chips: animChips },
      "---",
      {
        label: "↔ Căn giữa ngang (50%)",
        click: () => {
          text.x = 50;
          markDirtyAndRefresh("Đã căn giữa ngang khối chữ");
        },
      },
      {
        label: "📑 Nhân bản chữ trong cảnh này",
        click: () => {
          const copy = cloneJson(text);
          copy.y = Math.min(86, Number(copy.y || 50) + 8);
          slot.texts.push(copy);
          selText = slot.texts.length - 1;
          markDirtyAndRefresh("Đã nhân bản khối chữ");
        },
      },
      {
        label: "📋 Sao chép chữ",
        hk: "Ctrl+C",
        click: () => {
          proClipboard = { kind: "text", data: cloneJson(text) };
          status("Đã sao chép chữ — sang cảnh khác bấm Ctrl+V để dán");
        },
      },
      {
        label: "🌐 Áp kiểu chữ này cho toàn bộ video",
        click: () => {
          const keys = ["style", "fg", "bg", "stroke", "sw", "font", "weight", "radius", "pad", "anim", "size"];
          let n = 0;
          P.slots.forEach(s => (s.texts || []).forEach(t => {
            if (t === text) return;
            keys.forEach(k => { if (text[k] !== undefined) t[k] = text[k]; });
            n++;
          }));
          markDirtyAndRefresh(`Đã áp kiểu chữ cho ${n} khối chữ khác trong video`);
        },
      },
      "---",
      {
        label: "🗑 Xóa khối chữ này",
        hk: "Del",
        danger: true,
        click: () => {
          const curIdx = slot.texts.indexOf(text);
          if (curIdx >= 0) slot.texts.splice(curIdx, 1);
          selText = -1;
          markDirtyAndRefresh("Đã xóa khối chữ");
        },
      },
    ];
    showProMenu(event, anchor, `Chữ · ${(text.text || "").replace(/\s+/g, " ").slice(0, 32)}`, items);
  }

  /* ---------- 3. Menu chuột phải cho LỜI ĐỌC (Voice bar trên timeline) ---------- */
  function openVoiceLineMenu(event, lineIndex, anchor) {
    if (!P || !P.lines[lineIndex]) return;
    if (playing) setPlaying(false);
    const line = P.lines[lineIndex];
    const items = [
      {
        label: "▶ Nghe thử câu này",
        click: async () => {
          const txt = (line.text || "").trim();
          if (!txt) return status("Câu này đang trống.");
          status("⏳ Đang đọc thử câu " + (lineIndex + 1) + "…");
          try {
            const res = await api("/api/voices/sample", { voice: $("#voice")?.value || P.voice, text: txt, rate: line.voiceRate || $("#rate")?.value || "+0%" });
            if (res.error || !res.url) throw new Error(res.error || "Không tạo được mẫu.");
            if (!voiceQuickAudio) voiceQuickAudio = new Audio();
            voiceQuickAudio.src = res.url;
            voiceQuickAudio.play().catch(() => {});
            status(`▶ Câu ${lineIndex + 1} (${res.duration.toFixed(1)}s)`);
          } catch (e) {
            status("Lỗi nghe thử: " + e.message);
          }
        },
      },
      {
        label: "✏ Sửa lời đọc câu này",
        click: () => {
          $("#tabs button[data-p=p2]")?.click();
          renderLines();
          const row = document.querySelectorAll("#lines .line")[lineIndex];
          row?.scrollIntoView({ block: "nearest" });
          row?.querySelector("textarea")?.focus();
        },
      },
      { label: "🎙 Mở thư viện giọng AI (3 ngôn ngữ)", click: () => $("#tabs button[data-p=p2]")?.click() },
      { label: "➕ Thêm câu lời đọc mới tại kim đỏ", click: addVoiceLineAtPlayhead },
      "---",
      {
        label: "🗑 Xóa câu lời đọc này",
        danger: true,
        click: () => {
          P.lines.splice(lineIndex, 1);
          if (typeof renderLines === "function") renderLines();
          markDirtyAndRefresh("Đã xóa câu lời đọc", { timeline: true });
        },
      },
    ];
    showProMenu(event, anchor, `Lời đọc #${lineIndex + 1} (${fmt(line.a)}–${fmt(line.b)}s)`, items);
  }

  /* ---------- 4. Menu chuột phải cho VÙNG TRỐNG trên Preview / Timeline ---------- */
  function openEmptyContextMenu(event, anchor) {
    if (!P) return;
    const items = [
      { label: "T+ Thêm chữ vào cảnh hiện tại", click: () => $("#tAddT")?.click() },
      { label: "▣+ Thêm lớp ảnh / video", click: () => $("#tAddL")?.click() },
      { label: "🔊 Thêm hiệu ứng âm thanh (SFX)", click: () => $("#openSfxLibrary")?.click() },
      { label: "🎙 Thêm câu lời đọc tại kim đỏ", click: addVoiceLineAtPlayhead },
      { label: "✂ Cắt đôi cảnh tại kim đỏ", hk: "Ctrl+B", click: () => { if (typeof splitSlot === "function") splitSlot(); } },
      proClipboard ? "---" : null,
      proClipboard ? { label: "📋 Dán " + (proClipboard.kind === "text" ? "chữ" : "lớp") + " vào cảnh hiện tại", hk: "Ctrl+V", click: pasteToCurrentScene } : null,
    ];
    showProMenu(event, anchor, `Cảnh ${sel + 1} · Thêm nhanh`, items);
  }

  function addVoiceLineAtPlayhead() {
    if (!P) return;
    const s = P.slots[sel] || { a: 0, b: 3 };
    const t = Math.max(0, Number((vc?.currentTime ?? s.a).toFixed(2)));
    const a = t >= s.a && t < s.b - 0.4 ? t : s.a;
    const b = Math.max(a + 1.5, s.b);
    P.lines.push({ a: +a.toFixed(2), b: +b.toFixed(2), text: "" });
    P.lines.sort((x, y) => x.a - y.a);
    P.voiceEnabled = true;
    $("#tabs button[data-p=p2]")?.click();
    if (typeof renderLines === "function") renderLines();
    markDirtyAndRefresh("Đã thêm dòng lời đọc mới", { timeline: true });
    const rows = document.querySelectorAll("#lines .line");
    const last = rows[rows.length - 1];
    last?.scrollIntoView({ block: "nearest" });
    last?.querySelector("textarea")?.focus();
  }

  /* ---------- Copy / Paste chữ & lớp giữa các cảnh ---------- */
  function copySelection() {
    if (!P || !P.slots[sel]) return false;
    const slot = P.slots[sel];
    if (typeof selText === "number" && selText >= 0 && slot.texts[selText]) {
      proClipboard = { kind: "text", data: cloneJson(slot.texts[selText]) };
      status("Đã sao chép khối chữ (Ctrl+V để dán)");
      return true;
    }
    if (typeof selectedLayerIds !== "undefined" && selectedLayerIds.size > 0) {
      const picked = (slot.layers || []).filter(l => selectedLayerIds.has(l.uid));
      if (picked.length) {
        proClipboard = { kind: "layers", data: cloneJson(picked) };
        status(`Đã sao chép ${picked.length} lớp (Ctrl+V để dán)`);
        return true;
      }
    }
    return false;
  }

  function pasteToCurrentScene() {
    if (!P || !P.slots[sel] || !proClipboard) return false;
    const slot = P.slots[sel];
    if (proClipboard.kind === "text") {
      const copy = cloneJson(proClipboard.data);
      copy.t0 = 0;
      copy.t1 = null;
      slot.texts.push(copy);
      selText = slot.texts.length - 1;
      markDirtyAndRefresh(`Đã dán chữ vào Cảnh ${sel + 1}`);
      return true;
    }
    if (proClipboard.kind === "layers") {
      const added = proClipboard.data.map(item => {
        const copy = cloneJson(item);
        copy.uid = "l_" + Math.random().toString(36).slice(2, 10);
        copy.t0 = 0;
        copy.t1 = null;
        slot.layers.push(copy);
        return copy;
      });
      if (added.length) {
        selectLayer(sel, added[added.length - 1].uid, { reveal: true, seek: false });
        markDirtyAndRefresh(`Đã dán ${added.length} lớp vào Cảnh ${sel + 1}`, { timeline: true });
        return true;
      }
    }
    return false;
  }

  /* ---------- Sửa chữ trực tiếp trên khung hình Preview (Double-click kiểu CapCut) ---------- */
  function startInlineTextEdit(sceneIndex, text) {
    if (!P || !P.slots[sceneIndex]) return;
    if (sel !== sceneIndex) {
      clearLayerSelection();
      sel = sceneIndex;
      buildTL();
    }
    if (mode !== "text") setMode("text");
    selText = P.slots[sceneIndex].texts.indexOf(text);
    renderSlot();
    renderStage();
    const stage = $("#stage");
    if (!stage) return;
    stage.querySelector(".inline-tx-edit")?.remove();
    const box = document.createElement("textarea");
    box.className = "inline-tx-edit";
    box.rows = Math.max(2, (text.text || "").split("\n").length);
    box.value = text.text || "";
    box.style.left = (text.x ?? 50) + "%";
    box.style.top = (text.y ?? 50) + "%";
    let closed = false;
    const commit = (saveIt) => {
      if (closed) return;
      closed = true;
      const val = box.value.trim();
      box.remove();
      if (saveIt && val !== (text.text || "").trim()) {
        text.text = val;
        markDirtyAndRefresh("Đã cập nhật chữ trực tiếp");
      }
    };
    box.onkeydown = (e) => {
      e.stopPropagation();
      if (e.key === "Escape") { e.preventDefault(); commit(false); }
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); commit(true); }
    };
    box.onblur = () => commit(true);
    stage.appendChild(box);
    box.focus();
    box.select();
  }

  /* ---------- Bắt sự kiện chuột phải nâng cao (chạy capture trước listener cũ) ---------- */
  document.addEventListener("contextmenu", function (event) {
    if (!P || !(event.target instanceof Element)) return;
    if (event.target.closest("input,textarea,select,dialog,a[href]") || String(getSelection()).trim()) return;

    // 1) Chuột phải vào Cảnh trên timeline (#tl .sl)
    const sceneBar = event.target.closest("#tl .sl[data-scene]");
    if (sceneBar) {
      event.preventDefault();
      event.stopImmediatePropagation();
      openSceneContextMenu(event, +sceneBar.dataset.scene, sceneBar);
      return;
    }

    // 2) Chuột phải vào thanh Lời đọc (#lanes .bar.voice hoặc dòng #lines .line)
    const voiceBar = event.target.closest("#lanes .bar.voice");
    if (voiceBar) {
      event.preventDefault();
      event.stopImmediatePropagation();
      openVoiceLineMenu(event, +voiceBar.dataset.j, voiceBar);
      return;
    }

    // 3) Chuột phải vào Chữ (nâng cấp thay menu 2 nút cũ)
    if (typeof textAtContext === "function") {
      const found = textAtContext(event);
      if (found && found.text) {
        event.preventDefault();
        event.stopImmediatePropagation();
        openCapCutTextMenu(event, found.scene, found.text, found.anchor);
        return;
      }
    }

    // 4) Chuột phải vào vùng trống của #lanes hoặc #tlwrap (không trúng layer/point)
    if (event.target.closest("#lanes") && !event.target.closest(".bar")) {
      event.preventDefault();
      event.stopImmediatePropagation();
      openEmptyContextMenu(event, event.target);
    }
  }, true);

  /* ---------- Double-click vào chữ trên khung hình = gõ sửa trực tiếp ---------- */
  document.addEventListener("dblclick", function (event) {
    if (!P || !(event.target instanceof Element)) return;
    const stx = event.target.closest("#stage .stx");
    if (stx && stx._textState) {
      event.preventDefault();
      event.stopPropagation();
      startInlineTextEdit(sel, stx._textState);
    }
  });

  /* ---------- Phím tắt chuẩn CapCut (Space, Ctrl+B, Ctrl+C/V, Ctrl+S, Delete) ---------- */
  document.addEventListener("keydown", function (event) {
    if (!P) return;
    if (document.querySelector("dialog[open]")) return;
    const tag = (event.target && event.target.tagName) || "";
    if (/INPUT|TEXTAREA|SELECT/.test(tag) || event.target?.isContentEditable) return;

    const mod = event.ctrlKey || event.metaKey;
    if (event.code === "Space" && !mod && !event.altKey) {
      event.preventDefault();
      if (typeof setPlaying === "function") setPlaying(!playing);
      return;
    }
    if (mod && event.key.toLowerCase() === "b") {
      event.preventDefault();
      if (typeof splitSlot === "function") splitSlot();
      return;
    }
    if (mod && event.key.toLowerCase() === "s") {
      event.preventDefault();
      if (typeof save === "function") save().then(() => status("Đã lưu dự án")).catch(e => status("Lỗi lưu: " + e.message));
      return;
    }
    if (mod && event.key.toLowerCase() === "c") {
      if (copySelection()) event.preventDefault();
      return;
    }
    if (mod && event.key.toLowerCase() === "v") {
      if (pasteToCurrentScene()) event.preventDefault();
      return;
    }
    if ((event.key === "Delete" || event.key === "Backspace") && !mod) {
      const slot = P.slots[sel];
      if (!slot) return;
      if (typeof selText === "number" && selText >= 0 && slot.texts[selText]) {
        event.preventDefault();
        slot.texts.splice(selText, 1);
        selText = -1;
        markDirtyAndRefresh("Đã xóa khối chữ (Ctrl+Z để hoàn tác)");
        return;
      }
      if (typeof selectedLayerIds !== "undefined" && selectedLayerIds.size > 0) {
        const before = slot.layers.length;
        slot.layers = slot.layers.filter(l => !selectedLayerIds.has(l.uid) || l.locked);
        if (slot.layers.length < before) {
          event.preventDefault();
          clearLayerSelection();
          markDirtyAndRefresh("Đã xóa lớp đã chọn (Ctrl+Z để hoàn tác)", { timeline: true });
        }
      }
    }
  });
})();
