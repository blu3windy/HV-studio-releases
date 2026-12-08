/* Hộp thoại chọn thư mục ngay trong trình duyệt — chạy mượt 100% trên cả macOS & Windows, không gọi tkinter/osascript nên không bao giờ đơ hay tụt cửa sổ. */
(function () {
  "use strict";

  let dlg = null;
  let styleInjected = false;

  function ensureStyle() {
    if (styleInjected) return;
    styleInjected = true;
    const s = document.createElement("style");
    s.textContent = `
dialog.hv-fp{
  width:min(680px,94vw);max-height:86vh;padding:0;border-radius:18px;overflow:hidden;
  border:1px solid var(--line,#33386a);background:var(--card,var(--p,#181b2e));
  color:var(--text,var(--fg,#f2f3ff));box-shadow:0 24px 64px rgba(0,0,0,.55);
  font:14px/1.45 "Segoe UI",system-ui,-apple-system,sans-serif;
}
dialog.hv-fp::backdrop{background:rgba(6,8,18,.62);backdrop-filter:blur(4px)}
.hv-fp-wrap{display:flex;flex-direction:column;max-height:86vh}
.hv-fp-head{display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid var(--line,#33386a);background:var(--bg2,var(--p2,#1f233b))}
.hv-fp-head h3{margin:0;font-size:16px;flex:1}
.hv-fp-x{width:32px;height:32px;padding:0;border-radius:9px;border:1px solid var(--line,#33386a);background:transparent;color:inherit;cursor:pointer;font-size:15px}
.hv-fp-x:hover{border-color:var(--acc,#7c6cff);color:var(--acc,#7c6cff)}
.hv-fp-roots{display:flex;gap:6px;flex-wrap:wrap;padding:10px 16px;border-bottom:1px solid var(--line,#33386a);background:var(--bg,var(--p3,#111424))}
.hv-fp-roots button{padding:5px 11px;border-radius:999px;border:1px solid var(--line,#33386a);background:var(--card,var(--p,#181b2e));color:inherit;font-size:12.5px;cursor:pointer;white-space:nowrap}
.hv-fp-roots button:hover,.hv-fp-roots button.on{border-color:var(--acc,#7c6cff);background:color-mix(in srgb,var(--acc,#7c6cff) 16%,var(--card,var(--p,#181b2e)))}
.hv-fp-nav{display:flex;gap:8px;align-items:center;padding:10px 16px;border-bottom:1px solid var(--line,#33386a)}
.hv-fp-nav input{flex:1;min-width:0;padding:7px 11px;border-radius:9px;border:1px solid var(--line,#33386a);background:var(--bg,var(--p3,#111424));color:inherit;font:13px Consolas,Menlo,monospace}
.hv-fp-nav button{padding:7px 11px;border-radius:9px;border:1px solid var(--line,#33386a);background:var(--card2,var(--p2,#222640));color:inherit;font-size:13px;cursor:pointer;white-space:nowrap}
.hv-fp-nav button:hover:not(:disabled){border-color:var(--acc,#7c6cff)}
.hv-fp-nav button:disabled{opacity:.45;cursor:default}
.hv-fp-filter{padding:8px 16px 0}
.hv-fp-filter input{width:100%;padding:7px 11px;border-radius:9px;border:1px solid var(--line,#33386a);background:var(--bg,var(--p3,#111424));color:inherit;font-size:13px}
.hv-fp-list{flex:1;overflow:auto;min-height:220px;max-height:42vh;padding:10px 16px;display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:8px;align-content:start}
.hv-fp-item{display:flex;align-items:center;gap:9px;padding:9px 11px;border-radius:11px;border:1px solid var(--line,#33386a);background:var(--card2,var(--p2,#20243d));color:inherit;text-align:left;cursor:pointer;font-size:13.5px;min-width:0}
.hv-fp-item:hover{border-color:var(--acc,#7c6cff);background:color-mix(in srgb,var(--acc,#7c6cff) 14%,var(--card2,var(--p2,#20243d)))}
.hv-fp-item span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hv-fp-empty{grid-column:1/-1;text-align:center;padding:34px 12px;color:var(--mute,var(--mut,#9aa3c7));font-size:13px}
.hv-fp-err{grid-column:1/-1;padding:12px 14px;border-radius:10px;border:1px solid var(--bad,#fb7185);background:color-mix(in srgb,var(--bad,#fb7185) 12%,transparent);color:var(--bad,#fb7185);font-size:13px}
.hv-fp-foot{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 16px;border-top:1px solid var(--line,#33386a);background:var(--bg2,var(--p2,#1f233b))}
.hv-fp-info{flex:1;min-width:180px;font-size:12px;color:var(--mute,var(--mut,#9aa3c7));overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hv-fp-info b{color:var(--text,var(--fg,#f2f3ff))}
.hv-fp-foot button{padding:8px 15px;border-radius:10px;border:1px solid var(--line,#33386a);background:var(--card,var(--p,#181b2e));color:inherit;font-weight:600;cursor:pointer;font-size:13.5px}
.hv-fp-foot button.pri{background:var(--grad,linear-gradient(135deg,#8b5cf6,#06b6d4));border-color:transparent;color:var(--acc-fg,#fff)}
.hv-fp-foot button.pri:hover{filter:brightness(1.07)}
`;
    document.head.appendChild(s);
  }

  window.openFolderPicker = function (options) {
    ensureStyle();
    const opts = options || {};
    return new Promise(resolve => {
      if (!dlg) {
        dlg = document.createElement("dialog");
        dlg.className = "hv-fp";
        dlg.innerHTML = `
          <div class="hv-fp-wrap">
            <div class="hv-fp-head">
              <h3 id="hvFpTitle">📁 Chọn thư mục</h3>
              <button type="button" class="hv-fp-x" id="hvFpClose" aria-label="Đóng">✕</button>
            </div>
            <div class="hv-fp-roots" id="hvFpRoots"></div>
            <div class="hv-fp-nav">
              <button type="button" id="hvFpUp" title="Lên thư mục cha">⬆ Lên</button>
              <input id="hvFpPath" type="text" placeholder="Đường dẫn thư mục…" aria-label="Đường dẫn hiện tại">
              <button type="button" id="hvFpGo" title="Mở đường dẫn vừa nhập">Đi tới</button>
              <button type="button" id="hvFpNew" title="Tạo thư mục mới ở đây">＋ Mới</button>
            </div>
            <div class="hv-fp-filter"><input id="hvFpFilter" type="search" placeholder="🔍 Lọc nhanh tên thư mục con…"></div>
            <div class="hv-fp-list" id="hvFpList"></div>
            <div class="hv-fp-foot">
              <div class="hv-fp-info" id="hvFpInfo">Đang tải…</div>
              <button type="button" id="hvFpCancel">Hủy</button>
              <button type="button" id="hvFpChoose" class="pri">✓ Chọn thư mục này</button>
            </div>
          </div>`;
        document.body.appendChild(dlg);
      }

      const $q = sel => dlg.querySelector(sel);
      $q("#hvFpTitle").textContent = opts.title || "📁 Chọn thư mục";
      let state = { current: "", parent: "", dirs: [], roots: [], videos: 0, images: 0, error: "" };
      let settled = false;

      function done(val) {
        if (settled) return;
        settled = true;
        if (dlg.open) dlg.close();
        resolve(val || "");
      }

      function renderList() {
        const list = $q("#hvFpList");
        const q = ($q("#hvFpFilter").value || "").trim().toLowerCase();
        list.innerHTML = "";
        if (state.error) {
          const e = document.createElement("div");
          e.className = "hv-fp-err";
          e.innerHTML = `<div style="margin-bottom:8px"></div><button type="button" id="hvFpRetry" style="padding:5px 11px;border-radius:8px;border:1px solid currentColor;background:transparent;color:inherit;cursor:pointer;font-weight:600">🔄 Thử lại</button>`;
          e.querySelector("div").textContent = state.error;
          e.querySelector("#hvFpRetry").onclick = () => loadDir(state.current || $q("#hvFpPath").value.trim());
          list.appendChild(e);
          return;
        }
        const dirs = q ? state.dirs.filter(d => d.name.toLowerCase().includes(q)) : state.dirs;
        if (!dirs.length) {
          const em = document.createElement("div");
          em.className = "hv-fp-empty";
          em.textContent = q
            ? "Không có thư mục con nào khớp từ khóa."
            : "Không có thư mục con. Bạn có thể bấm «✓ Chọn thư mục này» bên dưới.";
          list.appendChild(em);
          return;
        }
        for (const d of dirs) {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "hv-fp-item";
          b.title = d.path;
          b.innerHTML = `<b>📁</b><span></span>`;
          b.querySelector("span").textContent = d.name;
          b.onclick = () => loadDir(d.path);
          list.appendChild(b);
        }
      }

      async function loadDir(targetPath) {
        const list = $q("#hvFpList");
        list.innerHTML = '<div class="hv-fp-empty">Đang đọc danh sách thư mục…</div>';
        const ctrl = typeof AbortController === "function" ? new AbortController() : null;
        const timer = ctrl ? setTimeout(() => ctrl.abort(), 7000) : null;
        try {
          const r = await fetch("/api/fs/list?path=" + encodeURIComponent(targetPath || ""), { cache: "no-store", signal: ctrl?.signal });
          if (timer) clearTimeout(timer);
          const data = await r.json();
          if (!r.ok || !data.ok) throw new Error(data.error || "Không đọc được thư mục.");
          state = data;
          $q("#hvFpPath").value = state.current || "";
          $q("#hvFpUp").disabled = !state.parent;
          $q("#hvFpFilter").value = "";

          const rootsEl = $q("#hvFpRoots");
          rootsEl.innerHTML = "";
          for (const rt of state.roots || []) {
            const rb = document.createElement("button");
            rb.type = "button";
            rb.textContent = rt.label;
            rb.title = rt.path;
            if (rt.path === state.current) rb.className = "on";
            rb.onclick = () => loadDir(rt.path);
            rootsEl.appendChild(rb);
          }

          const info = $q("#hvFpInfo");
          const mediaParts = [];
          if (state.videos) mediaParts.push(`🎬 ${state.videos} video`);
          if (state.images) mediaParts.push(`🖼 ${state.images} ảnh`);
          info.innerHTML = "";
          const b = document.createElement("b");
          b.textContent = mediaParts.length ? mediaParts.join(" · ") : `${state.dirs.length} thư mục con`;
          const sp = document.createElement("span");
          sp.textContent = " — " + state.current;
          info.append(b, sp);
          info.title = state.current;

          renderList();
        } catch (err) {
          if (timer) clearTimeout(timer);
          state.current = targetPath || state.current;
          state.error = err.name === "AbortError"
            ? "Đọc thư mục quá lâu (trên macOS hãy bấm «Allow / Cho phép» trên hộp thoại hỏi quyền nếu có) rồi bấm «Thử lại»."
            : (err.message || "Lỗi đọc thư mục.");
          renderList();
        }
      }

      $q("#hvFpClose").onclick = () => done("");
      $q("#hvFpCancel").onclick = () => done("");
      $q("#hvFpChoose").onclick = () => done(state.current || $q("#hvFpPath").value.trim());
      $q("#hvFpUp").onclick = () => { if (state.parent) loadDir(state.parent); };
      $q("#hvFpGo").onclick = () => loadDir($q("#hvFpPath").value.trim());
      $q("#hvFpPath").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); loadDir($q("#hvFpPath").value.trim()); } };
      $q("#hvFpFilter").oninput = renderList;
      $q("#hvFpNew").onclick = async () => {
        if (!state.current) return;
        const name = prompt("Nhập tên thư mục mới muốn tạo trong:\n" + state.current);
        if (!name || !name.trim()) return;
        try {
          const r = await fetch("/api/fs/mkdir", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ parent: state.current, name: name.trim() }),
          });
          const data = await r.json();
          if (!r.ok || !data.ok) throw new Error(data.error || "Không tạo được thư mục.");
          loadDir(data.path);
        } catch (err) {
          alert(err.message || "Không tạo được thư mục.");
        }
      };
      dlg.oncancel = e => { e.preventDefault(); done(""); };

      dlg.showModal();
      loadDir(opts.initial || "");
    });
  };
})();
