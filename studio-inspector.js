/* HV Studio Pro — Bố cục 3 vùng với Contextual Inspector ở ô giữa (kiểu CapCut / Figma).
 * Mặc định ẩn (trống thoáng). Click vào Chữ / SFX / Lời đọc / Lớp phụ → tự mở đúng bảng chỉnh ở ô giữa.
 * Bấm ✕ hoặc Esc → đóng gọn lại. Cột phải chỉ giữ Kho tư liệu (Src) & cài đặt chung của cảnh.
 */
(function () {
  "use strict";

  const PRESETS = [
    {
      id: "editorial", label: "Editorial 2-Font ✨",
      preview: "color:#fff;font-size:11px;text-shadow:0 2px 6px #000c",
      patch: { font: "bold", size: 0.94, fg: "#ffffff", bg: "#ffffff", background: "transparent", bgOpacity: 0, plate: "editorial", stroke: "#0b0e17", strokeWidth: 0.025, edgeWidth: 0, shadow: 0.58, anim: "zoomBlur", animDur: 0.24, exit: "fade" },
    },
    {
      id: "editorialGold", label: "Editorial Vàng ✨",
      preview: "color:#ffe27a;font-family:Georgia,serif;font-style:italic;font-size:12px;text-shadow:0 2px 6px #000c",
      patch: { font: "bold", size: 0.94, fg: "#ffffff", bg: "#ffe27a", background: "transparent", bgOpacity: 0, plate: "editorial", stroke: "#0b0e17", strokeWidth: 0.025, edgeWidth: 0, shadow: 0.62, anim: "slide", animDur: 0.26, exit: "fade" },
    },
    {
      id: "glassDark", label: "Kính mờ tối",
      preview: "background:rgba(12,16,26,.72);color:#fff;border-radius:7px;padding:3px 9px;font-weight:700;box-shadow:0 2px 6px #0008",
      patch: { font: "bold", size: 0.96, fg: "#ffffff", bg: "#0c101a", background: "solid", bgOpacity: 0.62, plate: "rounded", radiusPx: 18, padX: 28, padY: 16, stroke: "#000000", strokeWidth: 0.03, edgeWidth: 0, shadow: 0.45, anim: "slide", animDur: 0.22 },
    },
    {
      id: "glassLight", label: "Kính mờ sáng",
      preview: "background:rgba(255,255,255,.82);color:#111;border-radius:7px;padding:3px 9px;font-weight:700",
      patch: { font: "bold", size: 0.94, fg: "#11131a", bg: "#ffffff", background: "solid", bgOpacity: 0.78, plate: "rounded", radiusPx: 18, padX: 26, padY: 15, stroke: "#ffffff", strokeWidth: 0, edgeWidth: 0, shadow: 0.25, anim: "pop", animDur: 0.2 },
    },
    {
      id: "thinOutline", label: "Viền mảnh",
      preview: "color:#fff;font-weight:700;text-shadow:0 0 2px #000,0 2px 6px #000c",
      patch: { font: "bold", size: 0.98, fg: "#ffffff", background: "transparent", bgOpacity: 0, stroke: "#0b0e17", strokeWidth: 0.048, edgeWidth: 0, shadow: 0.68, anim: "fade", animDur: 0.18 },
    },
    {
      id: "heavyOutline", label: "Viền to Hook",
      preview: "color:#fff;font-weight:900;-webkit-text-stroke:1.6px #000;paint-order:stroke fill;text-shadow:0 2px 6px #000c",
      patch: { font: "impact", size: 1.16, fg: "#ffffff", background: "transparent", bgOpacity: 0, stroke: "#000000", strokeWidth: 0.18, edgeWidth: 0, shadow: 0.75, anim: "bounce", animDur: 0.24 },
    },
    {
      id: "dualGlow", label: "Viền kép 2 màu",
      preview: "color:#fff;font-weight:900;-webkit-text-stroke:1.2px #0b0e17;paint-order:stroke fill;text-shadow:0 0 6px #55cbed",
      patch: { font: "impact", size: 1.08, fg: "#ffffff", background: "transparent", bgOpacity: 0, stroke: "#0b0e17", strokeWidth: 0.085, edge: "#55cbed", edgeWidth: 0.055, shadow: 0.6, anim: "pop", animDur: 0.2 },
    },
    {
      id: "hookRed", label: "Hook Đỏ",
      preview: "color:#ff2d2d;font-weight:900;-webkit-text-stroke:1.4px #fff;paint-order:stroke fill",
      patch: { font: "impact", size: 1.25, fg: "#e11b22", background: "transparent", bgOpacity: 0, stroke: "#ffffff", strokeWidth: 0.16, edgeWidth: 0, shadow: 0.4, anim: "pop", animDur: 0.2 },
    },
    {
      id: "serifTitle", label: "Tiêu đề Serif",
      preview: "color:#fff;font-family:Georgia,serif;font-weight:700;text-shadow:0 1px 4px #000",
      patch: { font: "serif", size: 1.12, fg: "#ffffff", background: "transparent", bgOpacity: 0, stroke: "#101319", strokeWidth: 0.09, edgeWidth: 0, shadow: 0.55, anim: "slide", animDur: 0.28 },
    },
    {
      id: "keywordBlock", label: "Khối vàng",
      preview: "background:#ffe22b;color:#111;border-radius:6px;padding:3px 9px;font-weight:900",
      patch: { font: "impact", size: 1.05, fg: "#111111", bg: "#ffe22b", background: "solid", bgOpacity: 1.0, plate: "rounded", radiusPx: 10, padX: 30, padY: 14, stroke: "#ffe22b", strokeWidth: 0, edgeWidth: 0, shadow: 0.3, anim: "pop", animDur: 0.16 },
    },
    {
      id: "chipWhite", label: "Chip trắng",
      preview: "background:#fff;color:#111;border-radius:8px;padding:3px 9px;font-weight:700",
      patch: { font: "narrow", size: 0.92, fg: "#111111", bg: "#ffffff", background: "solid", bgOpacity: 1.0, plate: "rounded", radiusPx: 14, padX: 22, padY: 14, stroke: "#ffffff", strokeWidth: 0, edgeWidth: 0, shadow: 0.2, anim: "pop", animDur: 0.18 },
    },
    {
      id: "viralGold", label: "Phụ đề vàng",
      preview: "color:#ffd84d;font-weight:800;-webkit-text-stroke:1.1px #000;paint-order:stroke fill",
      patch: { font: "narrow", size: 0.98, fg: "#ffd84d", background: "transparent", bgOpacity: 0, stroke: "#101921", strokeWidth: 0.095, edge: "#f9cf1f", edgeWidth: 0.04, shadow: 0.45, anim: "fade", animDur: 0.14 },
    },
  ];

  const ANIMS = [
    ["zoomBlur", "Phóng rõ nét ✨"], ["slide", "Trượt lên"], ["pop", "Bật ra"], ["bounce", "Bật nảy"],
    ["drop", "Thả xuống"], ["slideLeft", "Trượt phải→trái"], ["slideRight", "Trượt trái→phải"],
    ["fade", "Hiện dần"], ["wipe", "Quét lộ"], ["none", "Đứng im"],
  ];
  const EXITS = [
    ["none", "Tắt ngay"], ["fade", "Mờ dần"], ["slideDown", "Trượt xuống"], ["popOut", "Thu nhỏ"], ["zoomOut", "Phóng mờ ra"],
  ];

  const FONTS = [
    ["bold", "Đậm (Sans)"], ["impact", "Mạnh (Impact)"], ["narrow", "Hẹp (Phụ đề)"], ["serif", "Có chân (Serif)"],
  ];

  const SHAPES = [
    ["rect", "Vuông"], ["rounded", "Bo góc"], ["circle", "Tròn"],
    ["oval", "Oval"], ["star", "Ngôi sao"], ["heart", "Trái tim"],
  ];

  // Dựng host 2 ngăn ở cột 3: [Ô giữa Inspector (mảng trống khi chưa chọn)] + [Thanh kéo thả] + [Cột phải: Kho tư liệu / Cảnh]
  const rightEl = $("#right"), mainEl = $("#main");
  if (!rightEl || !mainEl) return;

  const host = document.createElement("div");
  host.id = "wsRightHost";
  const panel = document.createElement("aside");
  panel.id = "wsInspector";
  panel.className = "is-empty";
  panel.setAttribute("aria-label", "Bảng chỉnh đối tượng đang chọn");

  const splitInsp = document.createElement("div");
  splitInsp.id = "wsSplitInsp";
  splitInsp.title = "Kéo trái / phải để chỉnh độ rộng ô giữa · bấm đúp để về mặc định";
  splitInsp.setAttribute("role", "separator");
  splitInsp.setAttribute("aria-orientation", "vertical");

  rightEl.parentNode.insertBefore(host, rightEl);
  host.append(panel, splitInsp, rightEl);

  // Kéo thả độ rộng ô giữa (nhớ theo máy, bấm đúp về mặc định 340px)
  let inspW = 340;
  try { const sv = +localStorage.getItem("studio-insp-w"); if (sv >= 160 && sv <= 760) inspW = sv; } catch {}
  const applyInspW = (w) => {
    const maxW = Math.max(220, host.clientWidth - 230);
    inspW = Math.round(Math.max(160, Math.min(maxW, w)));
    host.style.setProperty("--ws-insp-w", inspW + "px");
  };
  host.style.setProperty("--ws-insp-w", inspW + "px");
  splitInsp.addEventListener("pointerdown", (ev) => {
    if (ev.button) return;
    ev.preventDefault();
    splitInsp.setPointerCapture(ev.pointerId);
    splitInsp.classList.add("on");
    document.body.classList.add("ws-resizing");
    document.body.style.setProperty("--ws-cursor", "col-resize");
    const x0 = ev.clientX, w0 = panel.offsetWidth;
    const onMove = (e) => applyInspW(w0 + (e.clientX - x0));
    const onEnd = () => {
      splitInsp.removeEventListener("pointermove", onMove);
      splitInsp.removeEventListener("lostpointercapture", onEnd);
      splitInsp.classList.remove("on");
      document.body.classList.remove("ws-resizing");
      try { localStorage.setItem("studio-insp-w", String(inspW)); } catch {}
    };
    splitInsp.addEventListener("pointermove", onMove);
    splitInsp.addEventListener("lostpointercapture", onEnd);
  });
  splitInsp.addEventListener("dblclick", () => {
    applyInspW(340);
    try { localStorage.removeItem("studio-insp-w"); } catch {}
  });

  // Nút Phóng to so sánh cả 2 màn hình video lớn + nút Thoát (Exit)
  const playBtn = $("#play");
  if (playBtn && !$("#btnDualZoom")) {
    const btnZoom = document.createElement("button");
    btnZoom.id = "btnDualZoom";
    btnZoom.type = "button";
    btnZoom.textContent = "⛶ Phóng to 2 màn";
    btnZoom.title = "Phóng to cả 2 màn hình so sánh (Đối thủ | Của mình)";
    const exitBtn = document.createElement("button");
    exitBtn.id = "dualZoomExit";
    exitBtn.type = "button";
    exitBtn.textContent = "✕ Thoát (Esc)";
    const setDualZoom = (on) => {
      document.body.classList.toggle("dual-zoom", !!on);
      btnZoom.textContent = on ? "✕ Thu nhỏ" : "⛶ Phóng to 2 màn";
      if (typeof renderStage === "function") requestAnimationFrame(() => { renderStage(); if (typeof wsFitVideo === "function") wsFitVideo(); });
    };
    btnZoom.onclick = () => setDualZoom(!document.body.classList.contains("dual-zoom"));
    exitBtn.onclick = () => setDualZoom(false);
    playBtn.after(btnZoom);
    document.body.appendChild(exitBtn);
  }

  let state = { kind: null, scene: -1, index: -1, uid: null, audioId: null };
  let quickVoiceAudio = null;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function commit(msg, { timeline = false } = {}) {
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

  function close() {
    state = { kind: null, scene: -1, index: -1, uid: null, audioId: null };
    panel.classList.add("is-empty");
    panel.replaceChildren();
  }

  function setShell(title, bodyNodes, footNodes) {
    panel.classList.remove("is-empty");
    const head = el("div", "insp-head");
    head.append(el("b", "", title));
    const btnX = el("button", "insp-close", "✕");
    btnX.type = "button";
    btnX.title = "Để trống ô giữa (Esc)";
    btnX.onclick = close;
    head.append(btnX);

    const body = el("div", "insp-body");
    body.append(...bodyNodes);

    panel.replaceChildren(head, body);
    if (footNodes && footNodes.length) {
      const foot = el("div", "insp-foot");
      foot.append(...footNodes);
      panel.append(foot);
    }
  }

  function section(title, ...children) {
    const s = el("div", "insp-sec");
    if (title) s.append(el("label", "tit", title));
    s.append(...children);
    return s;
  }

  function sliderField(labelText, min, max, step, val, fmtVal, onChange) {
    const wrap = el("div", "insp-field");
    const top = el("div", "row");
    top.style.cssText = "justify-content:space-between;margin:0";
    const spanL = el("span", "", labelText);
    const spanV = el("b", "", fmtVal(val));
    top.append(spanL, spanV);
    const inp = document.createElement("input");
    inp.type = "range";
    inp.min = min; inp.max = max; inp.step = step; inp.value = val;
    inp.oninput = () => {
      const v = +inp.value;
      spanV.textContent = fmtVal(v);
      onChange(v, false);
    };
    inp.onchange = () => onChange(+inp.value, true);
    wrap.append(top, inp);
    return wrap;
  }

  /* ==================== 1. INSPECTOR CHỮ (TEXT + EFFECT + NỀN MỜ + VIỀN) ==================== */
  function openText(sceneIdx, textIdx) {
    if (!P || !P.slots[sceneIdx] || !P.slots[sceneIdx].texts[textIdx]) return close();
    const slot = P.slots[sceneIdx], t = slot.texts[textIdx];
    state = { kind: "text", scene: sceneIdx, index: textIdx };
    if (sel !== sceneIdx) {
      clearLayerSelection();
      sel = sceneIdx;
      buildTL();
    }
    selText = textIdx;
    if (mode !== "text") setMode("text");
    renderSlot();
    renderStage();
    buildLanes();

    // 1) Nội dung chữ
    const ta = document.createElement("textarea");
    ta.rows = 2;
    ta.value = t.text || "";
    ta.placeholder = "Gõ chữ hiện trên video… (dùng [từ khoá] cho kiểu Spotlight)";
    ta.oninput = () => { t.text = ta.value; dirty = true; renderStage(); buildLanes(); };
    ta.onchange = () => commit("Đã cập nhật nội dung chữ");

    // 2) Bộ Preset trực quan
    const presetGrid = el("div", "insp-presets");
    PRESETS.forEach(pr => {
      const b = el("button", "insp-preset");
      b.type = "button";
      const sp = document.createElement("span");
      sp.style.cssText = pr.preview;
      sp.textContent = pr.label;
      b.append(sp);
      b.onclick = () => {
        Object.assign(t, pr.patch);
        commit("Kiểu chữ: " + pr.label);
        openText(sceneIdx, textIdx);
      };
      presetGrid.append(b);
    });

    // 3) Font + Màu chữ + Cỡ + Vị trí
    const fontSel = document.createElement("select");
    FONTS.forEach(([k, lbl]) => fontSel.append(new Option(lbl, k)));
    fontSel.value = t.font || "bold";
    fontSel.onchange = () => { t.font = fontSel.value; commit("Đã đổi font chữ"); };

    const fgColor = document.createElement("input");
    fgColor.type = "color";
    fgColor.value = (t.fg && /^#[0-9a-f]{6}$/i.test(t.fg)) ? t.fg : "#ffffff";
    fgColor.oninput = () => { t.fg = fgColor.value; dirty = true; renderStage(); };
    fgColor.onchange = () => commit("Đã đổi màu chữ");

    const rowFont = el("div", "insp-grid2");
    const f1 = el("div", "insp-field"); f1.append(el("span", "", "Font chữ"), fontSel);
    const f2 = el("div", "insp-field"); f2.append(el("span", "", "Màu chữ"), fgColor);
    rowFont.append(f1, f2);

    const sizeSl = sliderField("Cỡ chữ", 0.45, 2.0, 0.04, +(t.size || 1), v => v.toFixed(2) + "×",
      (v, done) => { t.size = v; dirty = true; renderStage(); if (done) commit(); });
    const posGrid = el("div", "insp-grid2");
    posGrid.append(
      sliderField("Ngang X", 5, 95, 1, +(t.x ?? 50), v => v + "%", (v, done) => { t.x = v; dirty = true; renderStage(); if (done) commit(); }),
      sliderField("Dọc Y", 4, 90, 1, +(t.y ?? 50), v => v + "%", (v, done) => { t.y = v; dirty = true; renderStage(); if (done) commit(); })
    );

    // 4) Nền & Độ trong suốt (0% → 100%)
    const curBgOp = t.background === "transparent" ? 0 : (t.bgOpacity == null ? 1 : +t.bgOpacity);
    const bgPills = el("div", "insp-pills");
    [[0, "Không nền"], [0.45, "Mờ 45%"], [0.65, "Kính mờ 65%"], [0.82, "Đậm 82%"], [1, "Đặc 100%"]].forEach(([op, lbl]) => {
      const b = el("button", Math.abs(curBgOp - op) < 0.06 ? "on" : "", lbl);
      b.type = "button";
      b.onclick = () => {
        t.bgOpacity = op;
        t.background = op <= 0 ? "transparent" : "solid";
        if (op > 0 && !t.bg) t.bg = "#0c101a";
        commit(op <= 0 ? "Đã tắt nền chữ" : `Độ mờ nền: ${Math.round(op * 100)}%`);
        openText(sceneIdx, textIdx);
      };
      bgPills.append(b);
    });
    const bgColor = document.createElement("input");
    bgColor.type = "color";
    bgColor.value = (t.bg && /^#[0-9a-f]{6}$/i.test(t.bg)) ? t.bg : "#0c101a";
    bgColor.oninput = () => { t.bg = bgColor.value; if (t.background === "transparent") { t.background = "solid"; t.bgOpacity = 0.65; } dirty = true; renderStage(); };
    bgColor.onchange = () => commit("Đã đổi màu nền chữ");

    const bgRow = el("div", "insp-grid2");
    const bgColWrap = el("div", "insp-field"); bgColWrap.append(el("span", "", "Màu nền"), bgColor);
    const bgOpSl = sliderField("Độ đục nền", 0, 100, 2, Math.round(curBgOp * 100), v => v + "%", (v, done) => {
      t.bgOpacity = +(v / 100).toFixed(2);
      t.background = v <= 0 ? "transparent" : "solid";
      dirty = true; renderStage(); if (done) commit();
    });
    bgRow.append(bgColWrap, bgOpSl);

    const radSl = sliderField("Bo góc nền", 0, 40, 2, +(t.radiusPx ?? 14), v => v + " px", (v, done) => {
      t.radiusPx = v; t.plate = v === 0 ? "rect" : "rounded"; dirty = true; renderStage(); if (done) commit();
    });

    // 5) Viền mảnh / vừa / to + Viền kép + Đổ bóng
    const curSw = +(t.strokeWidth || 0);
    const swPills = el("div", "insp-pills");
    [[0, "Không viền"], [0.045, "Viền mảnh"], [0.095, "Viền vừa"], [0.18, "Viền to"]].forEach(([sw, lbl]) => {
      const b = el("button", Math.abs(curSw - sw) < 0.02 ? "on" : "", lbl);
      b.type = "button";
      b.onclick = () => {
        t.strokeWidth = sw;
        if (sw > 0 && !t.stroke) t.stroke = "#000000";
        commit("Độ dày viền: " + lbl);
        openText(sceneIdx, textIdx);
      };
      swPills.append(b);
    });
    const strokeCol = document.createElement("input");
    strokeCol.type = "color";
    strokeCol.value = (t.stroke && /^#[0-9a-f]{6}$/i.test(t.stroke)) ? t.stroke : "#000000";
    strokeCol.oninput = () => { t.stroke = strokeCol.value; dirty = true; renderStage(); };
    strokeCol.onchange = () => commit("Đã đổi màu viền");

    const swRow = el("div", "insp-grid2");
    const swColWrap = el("div", "insp-field"); swColWrap.append(el("span", "", "Màu viền"), strokeCol);
    const swSl = sliderField("Độ dày viền", 0, 0.24, 0.01, curSw, v => Math.round(v * 100) + "%", (v, done) => {
      t.strokeWidth = v; dirty = true; renderStage(); if (done) commit();
    });
    swRow.append(swColWrap, swSl);

    const edgeCol = document.createElement("input");
    edgeCol.type = "color";
    edgeCol.value = (t.edge && /^#[0-9a-f]{6}$/i.test(t.edge)) ? t.edge : "#55cbed";
    edgeCol.oninput = () => { t.edge = edgeCol.value; dirty = true; renderStage(); };
    edgeCol.onchange = () => commit("Đã đổi màu viền lớp 2");

    const edgeRow = el("div", "insp-grid2");
    const edgeColWrap = el("div", "insp-field"); edgeColWrap.append(el("span", "", "Màu viền ngoài (lớp 2)"), edgeCol);
    const edgeSl = sliderField("Viền kép ngoài", 0, 0.12, 0.005, +(t.edgeWidth || 0), v => v ? Math.round(v * 100) + "%" : "Tắt", (v, done) => {
      t.edgeWidth = v; dirty = true; renderStage(); if (done) commit();
    });
    edgeRow.append(edgeColWrap, edgeSl);

    const shSl = sliderField("Đổ bóng mềm (Shadow)", 0, 100, 5, Math.round(+(t.shadow || 0) * 100), v => v ? v + "%" : "Tắt", (v, done) => {
      t.shadow = +(v / 100).toFixed(2); dirty = true; renderStage(); if (done) commit();
    });

    // 6) Hiệu ứng vào / ra
    const animPills = el("div", "insp-pills");
    ANIMS.forEach(([id, lbl]) => {
      const b = el("button", (t.anim || "none") === id ? "on" : "", lbl);
      b.type = "button";
      b.onclick = () => { t.anim = id; commit("Hiệu ứng chữ: " + lbl); openText(sceneIdx, textIdx); };
      animPills.append(b);
    });
    const exitPills = el("div", "insp-pills");
    EXITS.forEach(([id, lbl]) => {
      const b = el("button", (t.exit || "none") === id ? "on" : "", lbl);
      b.type = "button";
      b.onclick = () => { t.exit = id; commit("Hiệu ứng ẩn: " + lbl); openText(sceneIdx, textIdx); };
      exitPills.append(b);
    });
    const exitLbl = el("div", "insp-field");
    exitLbl.append(el("span", "", "Hiệu ứng khi ẩn (Exit)"), exitPills);

    // Footer actions
    const btnApplyAll = el("button", "pri", "🌐 Áp kiểu cho cả video");
    btnApplyAll.type = "button";
    btnApplyAll.onclick = () => {
      const keys = ["font", "size", "fg", "bg", "background", "bgOpacity", "plate", "radiusPx", "padX", "padY", "stroke", "strokeWidth", "edge", "edgeWidth", "shadow", "anim", "animDur", "exit"];
      let n = 0;
      P.slots.forEach(s => (s.texts || []).forEach(other => {
        if (other === t) return;
        keys.forEach(k => { if (t[k] !== undefined) other[k] = t[k]; });
        n++;
      }));
      commit(`Đã áp kiểu chữ cho ${n} khối chữ khác`);
    };
    const btnDup = el("button", "", "📑 Nhân bản");
    btnDup.type = "button";
    btnDup.onclick = () => {
      const copy = JSON.parse(JSON.stringify(t));
      copy.y = Math.min(86, Number(copy.y || 50) + 8);
      slot.texts.push(copy);
      commit("Đã nhân bản khối chữ");
      openText(sceneIdx, slot.texts.length - 1);
    };
    const btnDel = el("button", "danger", "🗑 Xóa");
    btnDel.type = "button";
    btnDel.onclick = () => {
      const i = slot.texts.indexOf(t);
      if (i >= 0) slot.texts.splice(i, 1);
      selText = -1;
      commit("Đã xóa khối chữ");
      close();
    };

    setShell(
      `✏ Chỉnh Chữ · Cảnh ${sceneIdx + 1}`,
      [
        section("Nội dung", ta),
        section("Kiểu chữ nhanh (bấm ăn ngay)", presetGrid),
        section("Font · Cỡ · Vị trí", rowFont, sizeSl, posGrid),
        section("Nền & Độ trong suốt (0% – 100%)", bgPills, bgRow, radSl),
        section("Viền mảnh / vừa / to · Viền kép · Bóng đổ", swPills, swRow, edgeRow, shSl),
        section("Hiệu ứng chuyển động", animPills, exitLbl),
      ],
      [btnApplyAll, btnDup, btnDel]
    );
  }

  /* ==================== 2. INSPECTOR LỜI ĐỌC (VOICE LINE) ==================== */
  function openVoice(lineIdx) {
    if (!P || !P.lines[lineIdx]) return close();
    const ln = P.lines[lineIdx];
    state = { kind: "voice", index: lineIdx };

    const ta = document.createElement("textarea");
    ta.rows = 3;
    ta.value = ln.text || "";
    ta.placeholder = "Nhập câu lời đọc AI…";
    ta.oninput = () => { ln.text = ta.value; dirty = true; buildLanes(); };
    ta.onchange = () => { if (typeof renderLines === "function") renderLines(); commit("Đã sửa lời đọc"); };

    const timeRow = el("div", "insp-grid2");
    const aInp = document.createElement("input"); aInp.type = "number"; aInp.step = "0.1"; aInp.value = ln.a ?? 0;
    aInp.onchange = () => { ln.a = Math.max(0, +aInp.value || 0); if (typeof renderLines === "function") renderLines(); commit("Đã chỉnh mốc bắt đầu", { timeline: true }); };
    const bInp = document.createElement("input"); bInp.type = "number"; bInp.step = "0.1"; bInp.value = ln.b ?? 3;
    bInp.onchange = () => { ln.b = Math.max(ln.a + 0.3, +bInp.value || 3); if (typeof renderLines === "function") renderLines(); commit("Đã chỉnh mốc kết thúc", { timeline: true }); };
    const fA = el("div", "insp-field"); fA.append(el("span", "", "Bắt đầu (s)"), aInp);
    const fB = el("div", "insp-field"); fB.append(el("span", "", "Kết thúc (s)"), bInp);
    timeRow.append(fA, fB);

    const rateSel = document.createElement("select");
    [["", "Theo tốc độ chung"], ["-15%", "-15% (Chậm)"], ["-10%", "-10%"], ["+0%", "+0% (Chuẩn)"], ["+10%", "+10%"], ["+15%", "+15%"], ["+20%", "+20% (Nhanh)"]].forEach(([v, l]) => rateSel.append(new Option(l, v)));
    rateSel.value = ln.voiceRate || "";
    rateSel.onchange = () => { ln.voiceRate = rateSel.value; commit("Đã chỉnh tốc độ câu đọc"); };
    const rateWrap = el("div", "insp-field"); rateWrap.append(el("span", "", "Tốc độ riêng câu này"), rateSel);

    const sampleStatus = el("small", "", `Giọng đang dùng: ${$("#voice")?.value || P.voice || ""}`);
    const player = document.createElement("audio");
    player.controls = true; player.hidden = true; player.style.width = "100%";

    const btnPlay = el("button", "pri", "▶ Nghe thử câu này");
    btnPlay.type = "button";
    btnPlay.onclick = async () => {
      const txt = (ln.text || "").trim();
      if (!txt) { sampleStatus.textContent = "Câu đang trống."; return; }
      btnPlay.disabled = true;
      sampleStatus.textContent = "⏳ Đang đọc thử…";
      try {
        const res = await api("/api/voices/sample", { voice: $("#voice")?.value || P.voice, text: txt, rate: ln.voiceRate || $("#rate")?.value || "+0%" });
        if (res.error || !res.url) throw new Error(res.error || "Không tạo được mẫu.");
        player.src = res.url; player.hidden = false; player.play().catch(() => {});
        sampleStatus.textContent = `✔ ${res.duration.toFixed(1)}s`;
      } catch (e) {
        sampleStatus.textContent = "⚠ " + e.message;
      } finally {
        btnPlay.disabled = false;
      }
    };

    const btnVoices = el("button", "", "🎙 Đổi giọng AI (3 ngôn ngữ)");
    btnVoices.type = "button";
    btnVoices.onclick = () => $("#tabs button[data-p=p2]")?.click();

    const btnDel = el("button", "danger", "🗑 Xóa câu");
    btnDel.type = "button";
    btnDel.onclick = () => {
      P.lines.splice(lineIdx, 1);
      if (typeof renderLines === "function") renderLines();
      commit("Đã xóa câu lời đọc", { timeline: true });
      close();
    };

    setShell(
      `🎙 Lời đọc #${lineIdx + 1}`,
      [
        section("Nội dung câu đọc", ta),
        section("Thời gian & Tốc độ", timeRow, rateWrap),
        section("Nghe thử", btnPlay, sampleStatus, player),
      ],
      [btnVoices, btnDel]
    );
  }

  /* ==================== 3. INSPECTOR LỚP PHỤ (LAYER) ==================== */
  function openLayer(sceneIdx, layerUid) {
    if (!P || !P.slots[sceneIdx]) return close();
    const slot = P.slots[sceneIdx];
    const L = (slot.layers || []).find(x => x.uid === layerUid);
    if (!L) return close();
    state = { kind: "layer", scene: sceneIdx, uid: layerUid };

    const lblInp = document.createElement("input");
    lblInp.value = L.label || L.clip?.name || "";
    lblInp.placeholder = "Tên lớp…";
    lblInp.onchange = () => { L.label = lblInp.value.trim(); commit("Đã đổi tên lớp", { timeline: true }); };

    const posGrid = el("div", "insp-grid2");
    posGrid.append(
      sliderField("Ngang X", 0, 100, 1, +(L.x ?? 50), v => v + "%", (v, done) => { L.x = v; dirty = true; renderStage(); if (done) commit(); }),
      sliderField("Dọc Y", 0, 100, 1, +(L.y ?? 50), v => v + "%", (v, done) => { L.y = v; dirty = true; renderStage(); if (done) commit(); })
    );
    const sizeGrid = el("div", "insp-grid2");
    sizeGrid.append(
      sliderField("Rộng khung", 8, 120, 1, +(L.w ?? 45), v => v + "%", (v, done) => { L.w = v; dirty = true; renderStage(); if (done) commit(); }),
      sliderField("Độ rõ (Opacity)", 10, 100, 2, Math.round(+(L.opacity ?? 1) * 100), v => v + "%", (v, done) => { L.opacity = +(v / 100).toFixed(2); dirty = true; renderStage(); if (done) commit(); })
    );

    const shapePills = el("div", "insp-pills");
    SHAPES.forEach(([id, lbl]) => {
      const b = el("button", (L.shape || "rect") === id ? "on" : "", lbl);
      b.type = "button";
      b.onclick = () => { L.shape = id; commit("Hình dáng lớp: " + lbl); openLayer(sceneIdx, layerUid); };
      shapePills.append(b);
    });

    const bwSl = sliderField("Viền lớp", 0, 30, 1, +(L.bw || 0), v => v ? v + " px" : "Tắt", (v, done) => {
      L.bw = v; dirty = true; renderStage(); if (done) commit();
    });
    const animPills = el("div", "insp-pills");
    [["none", "Đứng im"], ["fade", "Hiện dần"], ["slide", "Trượt lên"], ["pop", "Bật ra"]].forEach(([id, lbl]) => {
      const b = el("button", (L.anim || "none") === id ? "on" : "", lbl);
      b.type = "button";
      b.onclick = () => { L.anim = id; commit("Hiệu ứng lớp: " + lbl); openLayer(sceneIdx, layerUid); };
      animPills.append(b);
    });

    const audLbl = document.createElement("label");
    audLbl.style.cssText = "display:flex;align-items:center;gap:6px;font-size:12px;cursor:pointer";
    const audCb = document.createElement("input");
    audCb.type = "checkbox"; audCb.checked = !!L.audio;
    audCb.onchange = () => { L.audio = audCb.checked; commit("Đã cập nhật âm thanh lớp", { timeline: true }); };
    audLbl.append(audCb, "🔊 Lấy âm thanh từ video lớp này");

    const btnCenter = el("button", "", "↔ Căn giữa");
    btnCenter.type = "button";
    btnCenter.onclick = () => { L.x = 50; L.y = 50; commit("Đã căn giữa lớp"); openLayer(sceneIdx, layerUid); };

    const btnDel = el("button", "danger", "🗑 Xóa lớp");
    btnDel.type = "button";
    btnDel.onclick = () => {
      const idx = slot.layers.indexOf(L);
      if (idx >= 0) slot.layers.splice(idx, 1);
      clearLayerSelection();
      commit("Đã xóa lớp", { timeline: true });
      close();
    };

    setShell(
      `▣ Chỉnh Lớp · Cảnh ${sceneIdx + 1}`,
      [
        section("Tên lớp", lblInp),
        section("Vị trí & Kích thước", posGrid, sizeGrid),
        section("Hình dáng & Viền", shapePills, bwSl),
        section("Hiệu ứng & Âm thanh", animPills, audLbl),
      ],
      [btnCenter, btnDel]
    );
  }

  /* ==================== 4. INSPECTOR ÂM THANH / SFX (MỞ NGAY KHÔNG CẦN CUỘN) ==================== */
  function openAudio(clipId) {
    if (!P) return close();
    const clip = (P.soundClips || []).find(c => c.id === clipId);
    if (!clip) return close();
    state = { kind: "audio", audioId: clipId };

    const nameInp = document.createElement("input");
    nameInp.value = clip.name || "";
    nameInp.onchange = () => { clip.name = nameInp.value.trim() || clip.name; commit("Đã đổi tên âm thanh", { timeline: true }); };

    const g1 = el("div", "insp-grid2");
    const numField = (lbl, key, step, min, max, fallback) => {
      const f = el("div", "insp-field");
      const inp = document.createElement("input");
      inp.type = "number"; inp.step = step;
      if (min != null) inp.min = min;
      if (max != null) inp.max = max;
      inp.value = clip[key] ?? fallback;
      inp.onchange = () => { clip[key] = +inp.value; commit("Đã chỉnh âm thanh", { timeline: true }); };
      f.append(el("span", "", lbl), inp);
      return f;
    };
    g1.append(
      numField("Bắt đầu (s)", "start", "0.05", 0, null, 0),
      numField("Thời lượng (s)", "duration", "0.05", 0.05, null, 0.5),
      numField("Cắt đầu nguồn (s)", "offset", "0.05", 0, null, 0),
      numField("Tốc độ ×", "speed", "0.05", 0.25, 4, 1),
      numField("Fade vào (s)", "fadeIn", "0.01", 0, 5, 0),
      numField("Fade ra (s)", "fadeOut", "0.01", 0, 5, 0)
    );

    const volSl = sliderField("Âm lượng (dB)", -24, 12, 0.5, +(clip.volumeDb ?? 0), v => (v > 0 ? "+" : "") + v + " dB", (v, done) => {
      clip.volumeDb = v;
      if (done) commit("Đã chỉnh âm lượng SFX", { timeline: true });
    });

    const btnMute = el("button", "", clip.muted ? "🔊 Bật tiếng" : "🔇 Tắt tiếng");
    btnMute.type = "button";
    btnMute.onclick = () => { clip.muted = !clip.muted; commit(clip.muted ? "Đã tắt tiếng clip" : "Đã bật tiếng clip", { timeline: true }); openAudio(clipId); };

    const btnDup = el("button", "", "📑 Nhân bản");
    btnDup.type = "button";
    btnDup.onclick = () => {
      const copy = JSON.parse(JSON.stringify(clip));
      copy.id = (crypto && crypto.randomUUID) ? crypto.randomUUID() : ("s_" + Math.random().toString(36).slice(2, 10));
      copy.start = +(Number(clip.start || 0) + 0.5).toFixed(2);
      P.soundClips.push(copy);
      commit("Đã nhân bản hiệu ứng âm thanh", { timeline: true });
      openAudio(copy.id);
    };

    const btnDel = el("button", "danger", "🗑 Xóa");
    btnDel.type = "button";
    btnDel.onclick = () => {
      P.soundClips = P.soundClips.filter(x => x.id !== clip.id);
      commit("Đã xóa hiệu ứng âm thanh", { timeline: true });
      close();
    };

    setShell(
      `🔊 ${clip.kind === "original" ? "Âm thanh gốc" : "Hiệu ứng SFX"} · ${clip.name || ""}`,
      [
        section("Tên hiệu ứng", nameInp),
        section("Âm lượng & Thời gian", volSl, g1),
      ],
      [btnMute, btnDup, btnDel]
    );
  }

  /* ==================== TỰ ĐỘNG BẬT Ô GIỮA KHI CLICK ĐỐI TƯỢNG (bắt ở capture pointerdown trước khi buildLanes vẽ lại DOM) ==================== */
  document.addEventListener("pointerdown", function (event) {
    if (event.button !== 0 || !P || !(event.target instanceof Element)) return;
    if (event.target.closest("#wsInspector, #layerMenu, dialog, button[data-del], button[data-act='del']")) return;

    // 1) Thanh Chữ trên timeline / trên khung hình / trong danh sách
    const txBar = event.target.closest("#lanes .bar.text");
    if (txBar) {
      const i = +txBar.dataset.i, j = +txBar.dataset.j;
      setTimeout(() => openText(i, j), 0);
      return;
    }
    const stx = event.target.closest("#stage .stx");
    if (stx && stx._textState && P.slots[sel]) {
      const idx = P.slots[sel].texts.indexOf(stx._textState);
      if (idx >= 0) { setTimeout(() => openText(sel, idx), 0); return; }
    }
    const trow = event.target.closest("#texts .trow");
    if (trow) {
      const idx = +trow.dataset.i;
      if (!Number.isNaN(idx) && P.slots[sel]?.texts[idx]) { setTimeout(() => openText(sel, idx), 0); return; }
    }

    // 2) Thanh Lời đọc trên timeline / dòng trong tab Lời đọc
    const vBar = event.target.closest("#lanes .bar.voice");
    if (vBar) {
      const j = +vBar.dataset.j;
      setTimeout(() => openVoice(j), 0);
      return;
    }
    const lRow = event.target.closest("#lines .line");
    if (lRow) {
      const idx = [...document.querySelectorAll("#lines .line")].indexOf(lRow);
      if (idx >= 0) { setTimeout(() => openVoice(idx), 0); return; }
    }

    // 3) Thanh SFX / Âm thanh trên timeline
    const sBar = event.target.closest("#lanes .bar.sfx, .bar.sfx[data-clip-id]");
    if (sBar) {
      const cid = sBar.dataset.clipId || (typeof soundState !== "undefined" ? soundState.selected : null);
      if (cid) { setTimeout(() => openAudio(cid), 0); return; }
    }

    // 4) Thanh Lớp ảnh/video phụ trên timeline / trên khung hình / trong danh sách lớp
    const lBar = event.target.closest("#lanes .bar.layer");
    if (lBar) {
      const i = +lBar.dataset.i, j = +lBar.dataset.j;
      const L = P.slots[i]?.layers?.[j];
      if (L) { setTimeout(() => openLayer(i, L.uid), 0); return; }
    }
    const lay = event.target.closest("#stage .lay");
    if (lay && lay._layerState) {
      const uid = lay._layerState.uid;
      setTimeout(() => openLayer(sel, uid), 0);
      return;
    }
    const layerRow = event.target.closest("#layers .lrow, .ws-layer-row");
    if (layerRow && P.slots[sel]) {
      const uid = layerRow.dataset.uid || P.slots[sel].layers?.[+layerRow.dataset.i]?.uid;
      if (uid) { setTimeout(() => openLayer(sel, uid), 0); return; }
    }

    // 5) Click vào vùng trống trên timeline #lanes → đóng ô giữa cho thoáng
    if (event.target.id === "lanes") close();
  }, true);

  // Khi bấm nút công cụ bên trái (Chữ / Lớp) nếu cảnh đang có đối tượng thì mở luôn ô giữa
  $("#tMoveT")?.addEventListener("click", () => {
    if (P?.slots[sel]?.texts?.length) setTimeout(() => openText(sel, Math.max(0, selText)), 20);
  });
  $("#tMoveL")?.addEventListener("click", () => {
    const first = P?.slots[sel]?.layers?.[Math.max(0, selLayer)] || P?.slots[sel]?.layers?.[0];
    if (first) setTimeout(() => openLayer(sel, first.uid), 20);
  });

  // Esc: thoát phóng to 2 màn trước, nếu không phóng to thì để trống ô giữa
  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (document.body.classList.contains("dual-zoom")) {
      document.body.classList.remove("dual-zoom");
      const btn = $("#btnDualZoom"); if (btn) btn.textContent = "⛶ Phóng to 2 màn";
      if (typeof renderStage === "function") requestAnimationFrame(() => { renderStage(); if (typeof wsFitVideo === "function") wsFitVideo(); });
      return;
    }
    if (!panel.classList.contains("is-empty")) close();
  });

  window.StudioInspector = { openText, openVoice, openLayer, openAudio, close };
})();
