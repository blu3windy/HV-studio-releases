/* HV Studio Pro — Camera Zoom Động (Punch-In / Giữ / Zoom-Out) + 14 Thẻ Motion Graphic Viral dựng sẵn + Live Stage Preview */
(function () {
  "use strict";

  const CAM_PRESETS = [
    ["", "Tắt"],
    ["punch_hold", "🎯 Zoom vào → giữ → nhả"],
    ["punch_in", "⚡ Punch-In"],
    ["punch_out", "🔍 Zoom Out"],
    ["breathe", "🌊 Nhịp thở"],
    ["smooth_in", "🎥 Zoom vào êm"],
    ["smooth_out", "🎥 Zoom ra êm"],
  ];

  const GFX_TABS = [
    ["money", "💸 Tiền & Giá"],
    ["social", "💬 Mạng XH"],
    ["hook", "🚨 Hook & Tiến độ"],
    ["proof", "⭐ Social Proof"],
  ];

  const GFX_KINDS = {
    money_loss: { group: "money", label: "💸 Mất tiền / Trừ TK", def: () => ({ uid: crypto.randomUUID(), kind: "money_loss", title: "Card Charged", text: "Laser Clinic · 1 Session", amount: 450, currency: "$", theme: "dark", x: 50, y: 68, w: 84, t0: 0.35, t1: null, anim: "slide", exit: "slideDown", sfx: "auto" }) },
    money_gain: { group: "money", label: "💰 Tiền về / Tiết kiệm", def: () => ({ uid: crypto.randomUUID(), kind: "money_gain", title: "Money Saved", text: "At-Home Care vs Clinic", amount: 420, currency: "$", theme: "dark", x: 50, y: 68, w: 84, t0: 0.35, t1: null, anim: "pop", exit: "slideDown", sfx: "auto" }) },
    price_compare: { group: "money", label: "⚖️ So sánh giá (VS)", def: () => ({ uid: crypto.randomUUID(), kind: "price_compare", leftTitle: "Clinic Laser", leftPrice: "$500+", leftSub: "Painful & risky", rightTitle: "At-Home Care", rightPrice: "$27.90", rightSub: "Gentle · 60-Day", x: 50, y: 66, w: 86, t0: 0.35, t1: null, anim: "pop", exit: "popOut", sfx: "auto" }) },
    receipt: { group: "money", label: "🧾 Hóa đơn / Đã trả", def: () => ({ uid: crypto.randomUUID(), kind: "receipt", title: "CLINIC RECEIPT", items: ["Consult Fee | $150", "Laser Treatment | $350", "Aftercare Gel | $45"], totalLabel: "TOTAL", total: "$545.00", stamp: "OVERPAID", stampStyle: "red", x: 50, y: 62, w: 74, t0: 0.35, t1: null, anim: "slide", exit: "slideDown", sfx: "auto" }) },
    notif: { group: "social", label: "🔔 Thông báo (IG/iOS)", def: () => ({ uid: crypto.randomUUID(), kind: "notif", title: "Instagram", text: "Your reel has been shared.", time: "now", badge: "ig", theme: "light", x: 50, y: 68, w: 80, t0: 0.35, t1: null, anim: "slide", exit: "slideDown", sfx: "auto" }) },
    comment: { group: "social", label: "💬 Trả lời bình luận", def: () => ({ uid: crypto.randomUUID(), kind: "comment", user: "sarah.m", text: "Wait does this actually work on lips?", theme: "light", accent: "#fe2c55", x: 50, y: 24, w: 82, t0: 0.25, t1: null, anim: "pop", exit: "popOut", sfx: "auto" }) },
    imessage: { group: "social", label: "📱 Tin nhắn iMessage", def: () => ({ uid: crypto.randomUUID(), kind: "imessage", incoming: "How did you clear those spots?", reply: "Used this $27 cream for 2 weeks!", replyDelay: 0.42, x: 50, y: 66, w: 84, t0: 0.30, t1: null, anim: "slide", exit: "fade", sfx: "auto" }) },
    search_bar: { group: "social", label: "🔍 Thanh tìm kiếm gõ chữ", def: () => ({ uid: crypto.randomUUID(), kind: "search_bar", text: "how to fade white spots on lips", theme: "light", typeDur: 1.15, x: 50, y: 22, w: 86, t0: 0.20, t1: null, anim: "drop", exit: "fade", sfx: "auto" }) },
    warning: { group: "hook", label: "🚨 Cảnh báo đỏ / STOP", def: () => ({ uid: crypto.randomUUID(), kind: "warning", title: "WARNING", text: "STOP popping white spots on lips!", theme: "red", x: 50, y: 24, w: 84, t0: 0.15, t1: null, anim: "bounce", exit: "popOut", sfx: "auto" }) },
    checklist: { group: "hook", label: "☑️ Bảng công tắc (Toggle)", def: () => ({ uid: crypto.randomUUID(), kind: "checklist", items: ["Upload at highest quality", "Auto-generated captions", "Clean audio mix"], accent: "#f9cf1f", theme: "dark", stagger: 0.24, x: 50, y: 66, w: 82, t0: 0.35, t1: null, anim: "slide", exit: "slideDown", sfx: "auto" }) },
    pros_cons: { group: "hook", label: "✅❌ Tránh làm vs Nên làm", def: () => ({ uid: crypto.randomUUID(), kind: "pros_cons", dont: "Squeezing or harsh scrubs", do: "Gentle targeted daily care", x: 50, y: 68, w: 84, t0: 0.30, t1: null, anim: "slide", exit: "fade", sfx: "auto" }) },
    progress: { group: "hook", label: "⏳ Lộ trình (Day 1→14)", def: () => ({ uid: crypto.randomUUID(), kind: "progress", title: "Visible Results Timeline", steps: ["Day 1", "Day 7", "Day 14"], accent: "#55cbed", fillDur: 1.4, x: 50, y: 76, w: 84, t0: 0.25, t1: null, anim: "slide", exit: "fade", sfx: "auto" }) },
    stat: { group: "proof", label: "📊 Thẻ số liệu (%)", def: () => ({ uid: crypto.randomUUID(), kind: "stat", fromVal: 0, toVal: 94, prefix: "", suffix: "%", label: "noticed smoother results", accent: "#55cbed", theme: "dark", countDur: 0.78, x: 50, y: 66, w: 68, t0: 0.35, t1: null, anim: "pop", exit: "popOut", sfx: "auto" }) },
    review: { group: "proof", label: "⭐ Đánh giá 5 sao", def: () => ({ uid: crypto.randomUUID(), kind: "review", stars: 5, quote: "So smooth and natural — zero irritation!", author: "Verified Buyer", theme: "light", x: 50, y: 68, w: 80, t0: 0.35, t1: null, anim: "pop", exit: "fade", sfx: "auto" }) },
  };

  let activeGfxTab = "money";

  const style = document.createElement("style");
  style.textContent = `
    .mo-box{margin-top:8px;padding:10px 11px;border-radius:10px;border:1px solid var(--line);background:rgba(139,92,246,.05)}
    .mo-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap}
    .mo-tabs{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:7px;padding-bottom:6px;border-bottom:1px solid rgba(255,255,255,.07)}
    .mo-tabs button{font-size:11px;padding:3px 8px;border-radius:7px;border:1px solid transparent;background:transparent;color:var(--mut);cursor:pointer}
    .mo-tabs button.on{border-color:rgba(139,92,246,.55);background:rgba(139,92,246,.18);color:#fff;font-weight:700}
    .mo-pills{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px}
    .mo-pills button{font-size:11.5px;padding:4px 9px;border-radius:999px;border:1px solid var(--line);background:var(--p3);color:var(--fg);cursor:pointer}
    .mo-pills button.on{border-color:var(--acc);background:rgba(139,92,246,.22);color:#fff;font-weight:700}
    .mo-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(122px,1fr));gap:7px;margin-top:6px}
    .mo-f{display:flex;flex-direction:column;gap:3px;font-size:11px;color:var(--mut)}
    .mo-f input[type=number],.mo-f input[type=text],.mo-f select,.mo-f textarea{background:var(--p);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:4px 6px;font-size:12px}
    .mo-card{margin-top:7px;padding:8px 9px;border-radius:8px;border:1px solid var(--line);background:var(--p2)}
    .mo-card-h{display:flex;align-items:center;gap:6px;justify-content:space-between;margin-bottom:6px}
    .sgfx{position:absolute;transform:translate(-50%,-50%);cursor:move;user-select:none;pointer-events:auto;z-index:18}
    .sgfx img{display:block;width:100%;height:auto;pointer-events:none}
    .sgfx:hover{outline:1.5px dashed rgba(139,92,246,.85);border-radius:10px}
  `;
  document.head.append(style);

  const gfxPreviewCache = new Map();

  function easeCurve(u, kind) {
    u = Math.max(0, Math.min(1, +u || 0));
    if (kind === "linear") return u;
    if (kind === "in") return u * u * u;
    if (kind === "out") return 1 - Math.pow(1 - u, 3);
    if (kind === "inout") return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
    if (kind === "back") { const c1 = 1.25, c3 = c1 + 1; return 1 + c3 * Math.pow(u - 1, 3) + c1 * Math.pow(u - 1, 2); }
    return u >= 1 ? 1 : (1 - Math.pow(2, -10 * u)) / (1 - Math.pow(2, -10));
  }

  function resolveCameraMoves(cam, dur) {
    dur = Math.max(0.15, +dur || 1);
    if (!cam || typeof cam !== "object") return [];
    if (Array.isArray(cam.moves) && cam.moves.length >= 2) return [...cam.moves].sort((a, b) => a.t - b.t);
    const preset = String(cam.preset || "");
    if (!preset) return [];
    const scale = Math.max(1.04, Math.min(1.85, +(cam.scale || (preset.startsWith("punch") ? 1.22 : 1.14))));
    const cx = +(cam.cx ?? 50), cy = +(cam.cy ?? 38), ez = cam.ease || "expo";
    if (preset === "punch_hold") {
      const inAt = cam.inAt != null && cam.inAt !== "" ? +cam.inAt : Math.min(0.45, dur * 0.14);
      const inDur = cam.inDur != null && cam.inDur !== "" ? +cam.inDur : Math.min(0.36, dur * 0.22);
      const outDur = cam.outDur != null && cam.outDur !== "" ? +cam.outDur : Math.min(0.42, dur * 0.24);
      const defOut = Math.max(inAt + inDur + 0.15, dur - Math.max(outDur + 0.12, dur * 0.18));
      const outAt = cam.outAt != null && cam.outAt !== "" ? +cam.outAt : defOut;
      const inEnd = Math.min(dur - 0.12, inAt + Math.max(0.10, inDur));
      const oAt = Math.max(inEnd + 0.05, Math.min(dur - 0.10, outAt));
      const oEnd = Math.min(dur, oAt + Math.max(0.10, outDur));
      return [
        { t: 0, scale: 1, cx, cy, ease: "linear" },
        { t: inAt, scale: 1, cx, cy, ease: "linear" },
        { t: inEnd, scale, cx, cy, ease: ez },
        { t: oAt, scale, cx, cy, ease: "linear" },
        { t: oEnd, scale: 1, cx, cy, ease: "inout" },
        { t: dur, scale: 1, cx, cy, ease: "linear" },
      ];
    }
    if (preset === "punch_in") {
      const inAt = cam.inAt != null && cam.inAt !== "" ? +cam.inAt : Math.min(0.35, dur * 0.12);
      const inEnd = Math.min(dur, inAt + Math.max(0.10, +(cam.inDur || 0.38)));
      return [{ t: 0, scale: 1, cx, cy, ease: "linear" }, { t: inAt, scale: 1, cx, cy, ease: "linear" }, { t: inEnd, scale, cx, cy, ease: ez }, { t: dur, scale, cx, cy, ease: "linear" }];
    }
    if (preset === "punch_out") {
      const outAt = cam.outAt != null && cam.outAt !== "" ? +cam.outAt : Math.min(0.25, dur * 0.10);
      const outEnd = Math.min(dur, outAt + Math.max(0.12, +(cam.outDur || 0.45)));
      return [{ t: 0, scale, cx, cy, ease: "linear" }, { t: outAt, scale, cx, cy, ease: "linear" }, { t: outEnd, scale: 1, cx, cy, ease: ez }, { t: dur, scale: 1, cx, cy, ease: "linear" }];
    }
    if (preset === "breathe") {
      const mid = 1 + (scale - 1) * 0.72;
      return [{ t: 0, scale: 1, cx, cy, ease: "linear" }, { t: dur * 0.22, scale: mid, cx, cy, ease: "expo" }, { t: dur * 0.48, scale: 1.03, cx, cy, ease: "inout" }, { t: dur * 0.72, scale, cx, cy, ease: "expo" }, { t: dur, scale: 1, cx, cy, ease: "inout" }];
    }
    if (preset === "smooth_in") return [{ t: 0, scale: 1, cx, cy, ease: "linear" }, { t: dur, scale, cx, cy, ease: "inout" }];
    if (preset === "smooth_out") return [{ t: 0, scale, cx, cy, ease: "linear" }, { t: dur, scale: 1, cx, cy, ease: "inout" }];
    return [];
  }

  function evalCamera(moves, t) {
    if (!moves.length) return { scale: 1, cx: 50, cy: 50 };
    if (t <= moves[0].t) return moves[0];
    const last = moves[moves.length - 1];
    if (t >= last.t) return last;
    for (let i = 0; i < moves.length - 1; i++) {
      const a = moves[i], b = moves[i + 1];
      if (t >= a.t && t <= b.t) {
        const span = b.t - a.t;
        if (span <= 1e-6) return b;
        const u = easeCurve((t - a.t) / span, b.ease || "expo");
        return { scale: a.scale + (b.scale - a.scale) * u, cx: a.cx + (b.cx - a.cx) * u, cy: a.cy + (b.cy - a.cy) * u };
      }
    }
    return last;
  }

  function markDirty(msg, rerender = true) {
    if (typeof dirty !== "undefined") dirty = true;
    if (typeof prevStale !== "undefined") prevStale = true;
    if (typeof updCap === "function") updCap();
    if (rerender && typeof renderSlot === "function") renderSlot();
    else if (typeof renderStage === "function") renderStage();
    if (msg && typeof status === "function") status(msg);
  }

  function buildCameraBox(s) {
    const dur = Math.max(0.2, (s.b || 0) - (s.a || 0));
    const cam = s.camera || null;
    const preset = cam?.preset || "";
    const box = document.createElement("div");
    box.className = "mo-box";
    box.id = "cameraMotionBox";

    const head = document.createElement("div");
    head.className = "mo-head";
    head.innerHTML = `<b>🎥 Camera Zoom động (mượt Ease-Expo + Motion Blur)</b><small>Zoom vào giữ vài giây rồi zoom ra ngay trong 1 cảnh</small>`;
    box.append(head);

    const pills = document.createElement("div");
    pills.className = "mo-pills";
    CAM_PRESETS.forEach(([id, label]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = preset === id ? "on" : "";
      b.textContent = label;
      b.onclick = () => {
        if (!id) { delete s.camera; markDirty("Đã tắt Camera Zoom động"); return; }
        s.fx = (s.fx || []).filter(x => x !== "zoomin" && x !== "zoomout");
        s.camera = {
          preset: id,
          scale: cam?.scale || (id.startsWith("punch") ? 1.22 : 1.14),
          cx: cam?.cx ?? 50, cy: cam?.cy ?? 38,
          inAt: id === "punch_hold" || id === "punch_in" ? +(Math.min(0.45, dur * 0.14)).toFixed(2) : undefined,
          inDur: 0.36,
          outAt: id === "punch_hold" ? +(Math.max(0.9, dur - Math.max(0.55, dur * 0.20))).toFixed(2) : (id === "punch_out" ? 0.2 : undefined),
          outDur: 0.42, ease: "expo", motionBlur: cam?.motionBlur !== false,
        };
        markDirty("Camera cảnh " + (sel + 1) + ": " + label);
      };
      pills.append(b);
    });
    box.append(pills);

    if (preset) {
      const grid = document.createElement("div");
      grid.className = "mo-grid";
      const addNum = (lbl, val, min, max, step, onSet) => {
        const f = document.createElement("label"); f.className = "mo-f";
        const sp = document.createElement("span"); sp.textContent = lbl;
        const inp = document.createElement("input"); inp.type = "number"; inp.min = min; inp.max = max; inp.step = step; inp.value = val ?? "";
        inp.onchange = () => { const v = parseFloat(inp.value); if (Number.isFinite(v)) { onSet(v); markDirty("", false); window.studioMotionSyncStage?.(); } };
        f.append(sp, inp); grid.append(f);
      };
      addNum("Độ phóng (×)", +(cam.scale || 1.22).toFixed(2), 1.05, 1.75, 0.02, v => cam.scale = v);
      addNum("Tâm X (%)", Math.round(cam.cx ?? 50), 0, 100, 1, v => cam.cx = v);
      addNum("Tâm Y (%)", Math.round(cam.cy ?? 38), 0, 100, 1, v => cam.cy = v);
      if (preset === "punch_hold" || preset === "punch_in") {
        addNum("Zoom vào tại (s)", +(cam.inAt ?? Math.min(0.45, dur * 0.14)).toFixed(2), 0, +(dur - 0.15).toFixed(2), 0.05, v => cam.inAt = v);
        addNum("Tốc độ vào (s)", +(cam.inDur ?? 0.36).toFixed(2), 0.1, 1.5, 0.05, v => cam.inDur = v);
      }
      if (preset === "punch_hold" || preset === "punch_out") {
        addNum("Zoom ra tại (s)", +(cam.outAt ?? Math.max(0.7, dur - 0.55)).toFixed(2), 0, +(dur - 0.1).toFixed(2), 0.05, v => cam.outAt = v);
        addNum("Tốc độ ra (s)", +(cam.outDur ?? 0.42).toFixed(2), 0.1, 1.5, 0.05, v => cam.outDur = v);
      }
      box.append(grid);

      const foot = document.createElement("div");
      foot.className = "row";
      foot.style.marginTop = "8px";
      const btnFace = document.createElement("button"); btnFace.type = "button"; btnFace.textContent = "👤 Ngắm mặt (50%, 36%)";
      btnFace.onclick = () => { cam.cx = 50; cam.cy = 36; markDirty("Đã đặt tâm ngắm vào mặt"); };
      const lblBlur = document.createElement("label"); lblBlur.style.cssText = "display:inline-flex;align-items:center;gap:5px;font-size:12px";
      const cbBlur = document.createElement("input"); cbBlur.type = "checkbox"; cbBlur.checked = cam.motionBlur !== false;
      cbBlur.onchange = () => { cam.motionBlur = cbBlur.checked; markDirty("", false); };
      lblBlur.append(cbBlur, "Motion Blur khi phóng/thu");
      foot.append(btnFace, lblBlur);
      box.append(foot);
    }
    return box;
  }

  function buildGraphicsBox(s) {
    s.graphics = Array.isArray(s.graphics) ? s.graphics : [];
    const box = document.createElement("div");
    box.className = "mo-box";
    box.id = "motionGraphicsBox";

    const head = document.createElement("div");
    head.className = "mo-head";
    head.innerHTML = `<b>✨ Thẻ Motion Graphic Viral (14 mẫu dựng sẵn)</b><small>Bấm 1 chạm · Kéo thả trên khung · Tự khớp SFX</small>`;
    box.append(head);

    // 4 category tabs
    const tabs = document.createElement("div");
    tabs.className = "mo-tabs";
    GFX_TABS.forEach(([gid, lbl]) => {
      const tb = document.createElement("button");
      tb.type = "button";
      tb.className = activeGfxTab === gid ? "on" : "";
      tb.textContent = lbl;
      tb.onclick = () => { activeGfxTab = gid; renderSlot(); };
      tabs.append(tb);
    });
    box.append(tabs);

    const pills = document.createElement("div");
    pills.className = "mo-pills";
    Object.entries(GFX_KINDS).filter(([, meta]) => meta.group === activeGfxTab).forEach(([kind, meta]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = "+ " + meta.label;
      b.onclick = () => {
        const card = meta.def();
        const dur = Math.max(0.5, (s.b || 0) - (s.a || 0));
        card.t0 = +(Math.min(card.t0 ?? 0.35, dur * 0.20)).toFixed(2);
        s.graphics.push(card);
        markDirty("Đã thêm " + meta.label);
      };
      pills.append(b);
    });
    box.append(pills);

    s.graphics.forEach((card, gi) => {
      const wrap = document.createElement("div");
      wrap.className = "mo-card";
      const kindLbl = GFX_KINDS[card.kind]?.label || card.kind;
      const top = document.createElement("div");
      top.className = "mo-card-h";
      const tit = document.createElement("b"); tit.textContent = `#${gi + 1} · ${kindLbl}`;
      const del = document.createElement("button"); del.type = "button"; del.textContent = "Xóa"; del.style.fontSize = "11px";
      del.onclick = () => { s.graphics.splice(gi, 1); markDirty("Đã xóa thẻ Graphic"); };
      top.append(tit, del);
      wrap.append(top);

      const grid = document.createElement("div");
      grid.className = "mo-grid";
      const addTxt = (lbl, val, onSet, multiline = false) => {
        const f = document.createElement("label"); f.className = "mo-f";
        if (multiline) f.style.gridColumn = "1 / -1";
        const sp = document.createElement("span"); sp.textContent = lbl;
        const inp = document.createElement(multiline ? "textarea" : "input");
        if (!multiline) inp.type = "text"; else inp.rows = 3;
        inp.value = val ?? "";
        inp.onchange = () => { onSet(inp.value); markDirty("", false); };
        f.append(sp, inp); grid.append(f);
      };
      const addNum = (lbl, val, min, max, step, onSet) => {
        const f = document.createElement("label"); f.className = "mo-f";
        const sp = document.createElement("span"); sp.textContent = lbl;
        const inp = document.createElement("input"); inp.type = "number"; inp.min = min; inp.max = max; inp.step = step; inp.value = val ?? "";
        inp.onchange = () => { const v = parseFloat(inp.value); if (Number.isFinite(v)) { onSet(v); markDirty("", false); } };
        f.append(sp, inp); grid.append(f);
      };
      const addSel = (lbl, val, opts, onSet) => {
        const f = document.createElement("label"); f.className = "mo-f";
        const sp = document.createElement("span"); sp.textContent = lbl;
        const selEl = document.createElement("select");
        opts.forEach(([k, v]) => selEl.append(new Option(v, k)));
        selEl.value = val || opts[0][0];
        selEl.onchange = () => { onSet(selEl.value); markDirty("", false); };
        f.append(sp, selEl); grid.append(f);
      };

      if (card.kind === "money_loss" || card.kind === "money_gain") {
        addTxt("Tiêu đề (VD: Card Charged)", card.title, v => card.title = v);
        addTxt("Mô tả phụ", card.text, v => card.text = v);
        addNum("Số tiền", card.amount ?? 450, 0, 9999999, 1, v => card.amount = v);
        addTxt("Đơn vị ($, ₫…)", card.currency ?? "$", v => card.currency = v);
        addSel("Nền", card.theme, [["dark", "Kính tối"], ["light", "Kính sáng"]], v => card.theme = v);
      } else if (card.kind === "price_compare") {
        addTxt("Bên trái (Đắt)", card.leftTitle, v => card.leftTitle = v);
        addTxt("Giá trái", card.leftPrice, v => card.leftPrice = v);
        addTxt("Ghi chú trái", card.leftSub, v => card.leftSub = v);
        addTxt("Bên phải (Của mình)", card.rightTitle, v => card.rightTitle = v);
        addTxt("Giá phải", card.rightPrice, v => card.rightPrice = v);
        addTxt("Ghi chú phải", card.rightSub, v => card.rightSub = v);
      } else if (card.kind === "receipt") {
        addTxt("Tiêu đề hóa đơn", card.title, v => card.title = v);
        addTxt("Các mục (Tên | Giá, mỗi dòng 1 mục)", Array.isArray(card.items) ? card.items.join("\n") : (card.items || ""), v => card.items = v.split("\n").map(x => x.trim()).filter(Boolean), true);
        addTxt("Tổng tiền", card.total, v => card.total = v);
        addTxt("Con dấu (OVERPAID / PAID ✓)", card.stamp, v => card.stamp = v);
        addSel("Màu dấu", card.stampStyle, [["red", "Đỏ (Tốn tiền)"], ["green", "Xanh (Đã trả)"]], v => card.stampStyle = v);
      } else if (card.kind === "notif") {
        addTxt("Tiêu đề (App)", card.title, v => card.title = v);
        addTxt("Nội dung thông báo", card.text, v => card.text = v);
        addSel("Icon", card.badge, [["ig", "Instagram"], ["bell", "Chuông"], ["check", "Tích xanh"], ["star", "Ngôi sao"]], v => card.badge = v);
        addSel("Nền kính", card.theme, [["light", "Sáng (iOS)"], ["dark", "Tối"]], v => card.theme = v);
        addTxt("Ảnh avatar/thumb phải (đường dẫn, tùy chọn)", card.avatar || card.avatar_path || "", v => { card.avatar = v.trim(); delete card.avatar_path; }, true);
      } else if (card.kind === "comment") {
        addTxt("Tên tài khoản (@user)", card.user, v => card.user = v);
        addSel("Nền", card.theme, [["light", "Trắng (TikTok)"], ["dark", "Tối"]], v => card.theme = v);
        addTxt("Ảnh avatar mặt thật (đường dẫn PNG/JPG, tùy chọn)", card.avatar || card.avatar_path || "", v => { card.avatar = v.trim(); delete card.avatar_path; }, true);
        addTxt("Nội dung bình luận", card.text, v => card.text = v, true);
      } else if (card.kind === "imessage") {
        addTxt("Tin nhắn đến (xám)", card.incoming, v => card.incoming = v, true);
        addTxt("Tin nhắn trả lời (xanh)", card.reply, v => card.reply = v, true);
      } else if (card.kind === "search_bar") {
        addTxt("Từ khóa gõ tìm kiếm", card.text, v => card.text = v, true);
        addSel("Nền", card.theme, [["light", "Trắng"], ["dark", "Tối"]], v => card.theme = v);
      } else if (card.kind === "warning") {
        addTxt("Tiêu đề cảnh báo", card.title, v => card.title = v);
        addTxt("Nội dung cảnh báo", card.text, v => card.text = v, true);
        addSel("Màu", card.theme, [["red", "Đỏ khẩn cấp"], ["amber", "Vàng cảnh báo"]], v => card.theme = v);
      } else if (card.kind === "checklist") {
        addTxt("Các dòng công tắc (mỗi dòng 1 mục)", Array.isArray(card.items) ? card.items.join("\n") : (card.items || ""), v => card.items = v.split("\n").map(x => x.trim()).filter(Boolean), true);
        addSel("Màu viền bật", card.accent, [["#f9cf1f", "Vàng Gold"], ["#55cbed", "Xanh Cyan"], ["#22c55e", "Xanh Lá"], ["#a78bfa", "Tím"]], v => card.accent = v);
        addSel("Nền", card.theme, [["dark", "Kính tối"], ["light", "Kính sáng"]], v => card.theme = v);
      } else if (card.kind === "pros_cons") {
        addTxt("❌ Tránh làm", card.dont, v => card.dont = v, true);
        addTxt("✅ Nên làm", card.do, v => card.do = v, true);
      } else if (card.kind === "progress") {
        addTxt("Tiêu đề lộ trình", card.title, v => card.title = v);
        addTxt("3 mốc (phẩy ngăn cách)", Array.isArray(card.steps) ? card.steps.join(", ") : (card.steps || "Day 1, Day 7, Day 14"), v => card.steps = v.split(",").map(x => x.trim()).filter(Boolean));
        addSel("Màu thanh", card.accent, [["#55cbed", "Xanh Cyan"], ["#22c55e", "Xanh Lá"], ["#f9cf1f", "Vàng Gold"], ["#a78bfa", "Tím"]], v => card.accent = v);
      } else if (card.kind === "stat") {
        addNum("Số đích", card.toVal ?? 94, 0, 999999, 1, v => card.toVal = v);
        addTxt("Đơn vị (%, +, K…)", card.suffix, v => card.suffix = v);
        addTxt("Mô tả dưới số", card.label, v => card.label = v);
        addSel("Nền", card.theme, [["dark", "Kính tối"], ["light", "Kính sáng"]], v => card.theme = v);
      } else if (card.kind === "review") {
        addTxt("Nhận xét khách", card.quote, v => card.quote = v, true);
        addTxt("Tên / Xác thực", card.author, v => card.author = v);
        addNum("Số sao", card.stars ?? 5, 1, 5, 1, v => card.stars = v);
        addSel("Nền", card.theme, [["light", "Kính sáng"], ["dark", "Kính tối"]], v => card.theme = v);
      }

      addNum("Vị trí Y (%)", Math.round(card.y ?? 68), 10, 90, 1, v => card.y = v);
      addNum("Rộng (%)", Math.round(card.w ?? 80), 30, 95, 1, v => card.w = v);
      addNum("Hiện lúc (s)", +(card.t0 ?? 0.35), 0, 60, 0.05, v => card.t0 = v);
      addNum("Ẩn lúc (s, trống=hết)", card.t1 ?? "", 0, 60, 0.05, v => card.t1 = v);
      wrap.append(grid);
      box.append(wrap);
    });

    return box;
  }

  function buildLoupeBox(s) {
    const lp = s.loupe && s.loupe.enabled !== false ? s.loupe : null;
    const box = document.createElement("div");
    box.className = "mo-box";
    box.id = "loupeMotionBox";

    const head = document.createElement("div");
    head.className = "mo-head";
    head.innerHTML = `<b>🔍 Kính Lúp phóng đại + làm tối/mờ nền (Loupe)</b><small>Soi thật chi tiết da/môi/sản phẩm, không cần vẽ dot giả</small>`;
    box.append(head);

    const pills = document.createElement("div");
    pills.className = "mo-pills";
    const btnOff = document.createElement("button"); btnOff.type = "button"; btnOff.textContent = "Tắt"; btnOff.className = !lp ? "on" : "";
    btnOff.onclick = () => { delete s.loupe; markDirty("Đã tắt Kính Lúp"); };
    const btnBlack = document.createElement("button"); btnBlack.type = "button"; btnBlack.textContent = "🔍 Kính lúp viền đen (Mặc định)"; btnBlack.className = lp && lp.ringColor !== "#ffffff" ? "on" : "";
    btnBlack.onclick = () => {
      s.loupe = { enabled: true, x: lp?.x ?? 50, y: lp?.y ?? 52, lx: lp?.lx ?? 50, ly: lp?.ly ?? 52, radius: lp?.radius ?? 24, zoom: lp?.zoom ?? 2.2, dim: lp?.dim ?? 0.50, blur: lp?.blur ?? 9, ringColor: "#111318", ringWidth: 11, handle: true, t0: lp?.t0 ?? 0.2, t1: lp?.t1 ?? null, animDur: 0.34 };
      markDirty("Đã bật Kính Lúp viền đen");
    };
    const btnWhite = document.createElement("button"); btnWhite.type = "button"; btnWhite.textContent = "⚪ Kính lúp viền trắng"; btnWhite.className = lp && lp.ringColor === "#ffffff" ? "on" : "";
    btnWhite.onclick = () => {
      s.loupe = { enabled: true, x: lp?.x ?? 50, y: lp?.y ?? 52, lx: lp?.lx ?? 50, ly: lp?.ly ?? 52, radius: lp?.radius ?? 24, zoom: lp?.zoom ?? 2.2, dim: lp?.dim ?? 0.48, blur: lp?.blur ?? 9, ringColor: "#ffffff", ringWidth: 10, handle: true, t0: lp?.t0 ?? 0.2, t1: lp?.t1 ?? null, animDur: 0.34 };
      markDirty("Đã bật Kính Lúp viền trắng");
    };
    pills.append(btnOff, btnBlack, btnWhite);
    box.append(pills);

    if (lp) {
      const grid = document.createElement("div");
      grid.className = "mo-grid";
      const addN = (lbl, val, min, max, step, onSet) => {
        const f = document.createElement("label"); f.className = "mo-f";
        const sp = document.createElement("span"); sp.textContent = lbl;
        const inp = document.createElement("input"); inp.type = "number"; inp.min = min; inp.max = max; inp.step = step; inp.value = val ?? "";
        inp.onchange = () => { const v = parseFloat(inp.value); if (Number.isFinite(v)) { onSet(v); markDirty("", false); } };
        f.append(sp, inp); grid.append(f);
      };
      addN("Điểm soi X (%)", Math.round(lp.x ?? 50), 8, 92, 1, v => { lp.x = v; lp.lx = v; });
      addN("Điểm soi Y (%)", Math.round(lp.y ?? 52), 8, 92, 1, v => { lp.y = v; lp.ly = v; });
      addN("Độ phóng (×)", +(lp.zoom ?? 2.2).toFixed(1), 1.3, 4.0, 0.1, v => lp.zoom = v);
      addN("Bán kính (%)", Math.round(lp.radius ?? 24), 12, 42, 1, v => lp.radius = v);
      addN("Làm tối nền (%)", Math.round((lp.dim ?? 0.5) * 100), 0, 80, 5, v => lp.dim = +(v / 100).toFixed(2));
      addN("Làm mờ nền", Math.round(lp.blur ?? 9), 0, 22, 1, v => lp.blur = v);
      addN("Hiện từ (s)", +(lp.t0 ?? 0.2), 0, 30, 0.05, v => lp.t0 = v);
      addN("Ẩn lúc (s, trống=hết)", lp.t1 ?? "", 0, 60, 0.05, v => lp.t1 = v);
      box.append(grid);

      const foot = document.createElement("div");
      foot.className = "row";
      foot.style.marginTop = "7px";
      const btnPrev = document.createElement("button"); btnPrev.type = "button"; btnPrev.className = "pri"; btnPrev.textContent = "👁 Xem thử khung Kính Lúp";
      const imgWrap = document.createElement("div"); imgWrap.style.marginTop = "7px";
      btnPrev.onclick = async () => {
        btnPrev.textContent = "Đang vẽ thử…";
        try {
          const r = await fetch("/api/loupe/preview", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ clipId: s.clip?.id, path: s.clip?.path, t: (s.clip?.in || 0) + 0.3, loupe: lp }),
          });
          if (!r.ok) throw new Error("Không vẽ thử được");
          const url = URL.createObjectURL(await r.blob());
          imgWrap.innerHTML = `<img src="${url}" style="width:180px;border-radius:10px;border:1px solid var(--line);display:block">`;
        } catch (e) { imgWrap.textContent = e.message; }
        btnPrev.textContent = "👁 Xem thử khung Kính Lúp";
      };
      const lblH = document.createElement("label"); lblH.style.cssText = "display:inline-flex;align-items:center;gap:5px;font-size:12px";
      const cbH = document.createElement("input"); cbH.type = "checkbox"; cbH.checked = lp.handle !== false;
      cbH.onchange = () => { lp.handle = cbH.checked; markDirty("", false); };
      lblH.append(cbH, "Tay cầm kính");
      foot.append(btnPrev, lblH);
      box.append(foot, imgWrap);
    }
    return box;
  }

  window.studioMotionMount = function (s) {
    if (!s) return;
    const fxRow = document.querySelector("#slotEd #fxAll")?.closest(".row");
    const host = fxRow?.parentElement;
    if (!host) return;
    host.querySelector("#cameraMotionBox")?.remove();
    host.querySelector("#loupeMotionBox")?.remove();
    host.querySelector("#motionGraphicsBox")?.remove();
    fxRow.after(buildCameraBox(s), buildLoupeBox(s), buildGraphicsBox(s));
  };

  /* ==================== TRÌNH XUẤT ẢNH BÌA THUMBNAIL 3:4 (IG PROFILE SAFE ZONE) ==================== */
  function openCoverDialog() {
    if (typeof P === "undefined" || !P) { if (typeof status === "function") status("Mở một dự án trước khi xuất ảnh bìa."); return; }
    let dlg = document.querySelector("#coverStudioDialog");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.id = "coverStudioDialog";
      dlg.style.cssText = "width:min(840px,95vw);background:#141928;color:#eef2ff;border:1px solid #2b3556;border-radius:14px;padding:18px;box-shadow:0 24px 70px rgba(0,0,0,.65)";
      document.body.append(dlg);
    }
    const defTitle = ((P.slots || []).flatMap(s => s.texts || []).find(t => (t.text || "").trim())?.text || P.name || "Watch This").slice(0, 60);
    const slotOpts = (P.slots || []).map((s, i) => `<option value="${i}">Cảnh ${i + 1} (${(s.a || 0).toFixed(1)}–${(s.b || 0).toFixed(1)}s)</option>`).join("");
    dlg.innerHTML = `
      <div class="row" style="justify-content:space-between;margin-bottom:12px">
        <div><b>🖼️ Xuất Ảnh Bìa Thumbnail 3:4 (Chuẩn lưới IG Profile)</b><br><small style="color:var(--mut)">Xuất file riêng <code>_COVER.jpg</code> cạnh video — không nhét vào đầu MP4 để giữ trọn hook 3s!</small></div>
        <button type="button" id="covClose">Đóng</button>
      </div>
      <div style="display:grid;grid-template-columns:260px 1fr;gap:16px;align-items:start">
        <div style="text-align:center">
          <div style="width:245px;aspect-ratio:9/16;margin:0 auto;border-radius:12px;border:1px solid #2b3556;background:#0d111d;overflow:hidden;display:flex;align-items:center;justify-content:center">
            <img id="covPreview" alt="" style="width:100%;height:100%;object-fit:cover;display:none">
            <span id="covWait" style="font-size:12px;color:#93a0c2">Đang tạo xem thử…</span>
          </div>
          <div style="margin-top:6px"><label style="font-size:11px;cursor:pointer"><input type="checkbox" id="covGuide" checked> Hiện khung an toàn 3:4</label></div>
        </div>
        <div style="display:grid;gap:9px">
          <label class="mo-f"><span>Tiêu đề bìa (3–5 chữ · đặt <code>[từ khóa]</code> để nhấn Italic Serif)</span><input type="text" id="covTitle" value="${esc(defTitle)}"></label>
          <label class="mo-f"><span>Nhãn nhỏ phía trên (tùy chọn · VD: DERMATOLOGIST TIP)</span><input type="text" id="covBadge" value="" placeholder="Để trống nếu không cần"></label>
          <div class="mo-grid">
            <label class="mo-f"><span>Kiểu chữ bìa</span><select id="covStyle"><option value="editorial">Editorial 2-Font ✨</option><option value="bold">Tiêu đề Đậm Hook</option><option value="card">Thẻ Kính Mờ</option></select></label>
            <label class="mo-f"><span>Vị trí trong khung 3:4</span><select id="covPos"><option value="bottom">Phần dưới 3:4</option><option value="center">Chính giữa 3:4</option><option value="top">Phần trên 3:4</option></select></label>
            <label class="mo-f"><span>Lấy hình từ cảnh</span><select id="covSlot">${slotOpts}</select></label>
            <label class="mo-f"><span>Giây trích hình (s)</span><input type="number" id="covTime" value="0.4" min="0" max="60" step="0.1"></label>
            <label class="mo-f"><span>Màu nhấn từ khóa</span><input type="color" id="covAccent" value="#ffe27a" style="height:30px;padding:2px"></label>
          </div>
          <div class="row" style="margin-top:6px">
            <button type="button" id="covRefresh">↻ Cập nhật xem thử</button>
            <button type="button" id="covExport" class="pri">⬇ Xuất ảnh bìa 1080×1920 (_COVER.jpg)</button>
          </div>
          <div id="covStatus" style="font-size:12px;color:var(--mut)"></div>
        </div>
      </div>`;
    const payload = () => ({
      project: P,
      title: dlg.querySelector("#covTitle").value,
      badge: dlg.querySelector("#covBadge").value,
      style: dlg.querySelector("#covStyle").value,
      pos: dlg.querySelector("#covPos").value,
      slot: +dlg.querySelector("#covSlot").value || 0,
      t: parseFloat(dlg.querySelector("#covTime").value) || 0.4,
      accent: dlg.querySelector("#covAccent").value || "#ffe27a",
      guide: dlg.querySelector("#covGuide").checked,
    });
    const refresh = async () => {
      const stEl = dlg.querySelector("#covStatus");
      stEl.textContent = "Đang tạo xem thử…";
      try {
        const r = await fetch("/api/project/cover/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload()) });
        if (!r.ok) throw new Error("Lỗi tạo xem thử");
        const imEl = dlg.querySelector("#covPreview");
        imEl.src = URL.createObjectURL(await r.blob());
        imEl.style.display = "block";
        const wt = dlg.querySelector("#covWait");
        if (wt) wt.style.display = "none";
        stEl.textContent = "Khung nét đứt xanh là vùng hiển thị 3:4 trên lưới Profile Instagram.";
      } catch (e) { stEl.textContent = "Lỗi: " + e.message; }
    };
    dlg.querySelector("#covClose").onclick = () => dlg.close();
    dlg.querySelector("#covRefresh").onclick = refresh;
    ["#covStyle", "#covPos", "#covSlot", "#covGuide", "#covAccent"].forEach(id => dlg.querySelector(id).onchange = refresh);
    dlg.querySelector("#covExport").onclick = async () => {
      const stEl = dlg.querySelector("#covStatus");
      stEl.textContent = "Đang xuất ảnh bìa 1080×1920…";
      try {
        const res = await fetch("/api/project/cover", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload()) }).then(r => r.json());
        if (res.error) throw new Error(res.error);
        stEl.innerHTML = `✅ Đã xuất <b>${esc(res.name)}</b> cạnh file video! <a href="${esc(res.url)}" download="${esc(res.name)}" style="color:var(--acc);margin-left:6px">⬇ Tải ảnh bìa</a>`;
        if (typeof status === "function") status("Đã xuất ảnh bìa: " + res.name);
      } catch (e) { stEl.textContent = "Lỗi xuất ảnh bìa: " + e.message; }
    };
    dlg.showModal();
    refresh();
  }

  // Mount "🖼️ Ảnh bìa 3:4" button right next to "⬇ Xuất 1080p" in top toolbar
  const btnFinal = document.querySelector("#btnFinal");
  if (btnFinal && !document.querySelector("#btnCover34")) {
    const btnCov = document.createElement("button");
    btnCov.id = "btnCover34";
    btnCov.type = "button";
    btnCov.textContent = "🖼️ Ảnh bìa 3:4";
    btnCov.title = "Xuất ảnh bìa Thumbnail 1080×1920 chuẩn khung an toàn 3:4 cho lưới Profile IG";
    btnCov.onclick = openCoverDialog;
    btnFinal.before(btnCov);
  }

  async function fetchCardPreview(card) {
    const key = JSON.stringify(card);
    if (gfxPreviewCache.has(key)) return gfxPreviewCache.get(key);
    const p = fetch("/api/graphics/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ card, w: 540, t: 1.8 }),
    }).then(r => r.ok ? r.blob() : null).then(b => b ? URL.createObjectURL(b) : "").catch(() => "");
    gfxPreviewCache.set(key, p);
    if (gfxPreviewCache.size > 50) {
      const first = gfxPreviewCache.keys().next().value;
      gfxPreviewCache.delete(first);
    }
    return p;
  }

  window.studioMotionRenderStage = function (s, ovl) {
    if (!s || !ovl) return;
    ovl.querySelectorAll(".sgfx").forEach(n => n.remove());
    (s.graphics || []).forEach((card) => {
      const wrap = document.createElement("div");
      wrap.className = "sgfx";
      wrap._card = card;
      wrap.style.left = (card.x ?? 50) + "%";
      wrap.style.top = (card.y ?? 68) + "%";
      wrap.style.width = (card.w ?? 80) + "%";
      const img = document.createElement("img");
      img.alt = card.kind || "graphic";
      wrap.append(img);
      fetchCardPreview(card).then(url => { if (url && img.isConnected) img.src = url; });
      wrap.addEventListener("pointerdown", e => {
        if (e.button !== 0) return;
        e.preventDefault(); e.stopPropagation();
        const r = $("#stage").getBoundingClientRect();
        const x0 = card.x ?? 50, y0 = card.y ?? 68, px0 = e.clientX, py0 = e.clientY;
        wrap.setPointerCapture(e.pointerId);
        const mv = ev => {
          card.x = Math.round(Math.max(10, Math.min(90, x0 + (ev.clientX - px0) / r.width * 100)));
          card.y = Math.round(Math.max(10, Math.min(90, y0 + (ev.clientY - py0) / r.height * 100)));
          wrap.style.left = card.x + "%";
          wrap.style.top = card.y + "%";
        };
        const up = () => {
          wrap.removeEventListener("pointermove", mv);
          wrap.removeEventListener("pointerup", up);
          markDirty("Đã dời thẻ Graphic", false);
        };
        wrap.addEventListener("pointermove", mv);
        wrap.addEventListener("pointerup", up);
      });
      ovl.append(wrap);
    });
    window.studioMotionSyncStage?.();
  };

  window.studioMotionSyncStage = function (time) {
    if (typeof P === "undefined" || !P || typeof sel === "undefined" || !P.slots?.[sel]) return;
    const s = P.slots[sel];
    const st = $("#stage");
    if (!st) return;
    const now = time != null ? time : (typeof vc !== "undefined" ? vc.currentTime : s.a);
    const localT = Math.max(0, now - (s.a || 0));
    const dur = Math.max(0.2, (s.b || 0) - (s.a || 0));

    const baseMedia = st.firstElementChild;
    if (baseMedia && (baseMedia.tagName === "VIDEO" || baseMedia.tagName === "IMG")) {
      const moves = resolveCameraMoves(s.camera, dur);
      if (moves.length >= 2) {
        const pose = evalCamera(moves, localT);
        baseMedia.style.transformOrigin = `${pose.cx}% ${pose.cy}%`;
        baseMedia.style.transform = `scale(${pose.scale.toFixed(4)})`;
      } else {
        baseMedia.style.transform = "";
      }
    }

    st.querySelectorAll(".sgfx").forEach(node => {
      const c = node._card;
      if (!c) return;
      const from = +(c.t0 || 0), to = c.t1 != null && c.t1 !== "" ? +c.t1 : dur;
      node.style.visibility = (localT >= from && localT < to) ? "visible" : "hidden";
    });
  };
})();
