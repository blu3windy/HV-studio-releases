"use strict";
// The owner signs in at Muse; this wizard transfers a scoped setup prompt, not account credentials.
settingsLoaded=true;
const museWizardStyle=document.createElement('style');museWizardStyle.textContent=`
.muse-steps{display:flex;gap:7px;margin:16px 0;flex-wrap:wrap}.muse-steps span{background:var(--p3);border:1px solid var(--line);padding:7px 9px;border-radius:8px;font-size:11px}.muse-step{border-top:1px solid var(--line);padding:17px 0}.muse-step:first-of-type{border:0}.muse-step h4{margin:0 0 9px;font-size:13px}.muse-step textarea{width:100%;padding:10px;line-height:1.5;resize:vertical}.muse-step label{margin:10px 0 6px}.muse-step select{width:100%}.muse-reference-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(100px,1fr));gap:8px;max-height:240px;overflow:auto;padding:3px}.muse-reference-choice{border:1px solid var(--line);border-radius:8px;padding:6px!important;display:flex!important;flex-direction:column;gap:5px!important;margin:0!important;cursor:pointer;min-width:0}.muse-reference-choice:has(input:checked){border-color:var(--acc);background:color-mix(in srgb,var(--acc) 12%,var(--p3))}.muse-reference-choice img{width:100%;height:90px;object-fit:contain;background:var(--p3);border-radius:5px}.muse-reference-choice span{font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}.muse-reference-choice input{accent-color:var(--acc);align-self:flex-start}.muse-prompt{font-family:monospace;font-size:11px;max-height:220px}.muse-check-progress{display:flex;gap:8px;align-items:center;padding:12px;border:1px solid var(--line);border-radius:9px;margin-top:12px;font-size:12px;line-height:1.5}.muse-spinner{width:15px;height:15px;flex:none;border:2px solid var(--line2);border-top-color:var(--acc);border-radius:50%;animation:muse-spin 1s linear infinite}@keyframes muse-spin{to{transform:rotate(360deg)}}.muse-good{color:var(--ok)}.muse-bad{color:var(--warn)}.studio-help{display:grid;place-items:center;text-decoration:none;width:42px;height:42px;padding:0;border:1px solid var(--line2);border-radius:11px;overflow:hidden;flex:none}.studio-help img{display:block;width:100%;height:100%;object-fit:cover;border-radius:10px}.studio-help:hover{border-color:var(--acc);box-shadow:0 0 0 3px color-mix(in srgb,var(--acc) 18%,transparent)}.studio-help:focus-visible{outline:2px solid var(--acc);outline-offset:3px}.studio-flow-dialog{width:96vw;max-width:1550px;height:91vh;max-height:960px;padding:0;background:var(--bg);color:var(--fg);border:1px solid var(--line2);border-radius:13px}.studio-flow-dialog::backdrop{background:#000b}.studio-flow-head{display:flex;align-items:center;gap:9px;padding:12px 16px;border-bottom:1px solid var(--line);background:var(--p);flex-wrap:wrap}.studio-flow-head strong{flex:1}.studio-flow-head small{color:var(--mut)}#studioFlowFrame{border:0;width:100%;height:calc(100% - 95px);background:var(--bg)}#studioFlowMessage{padding:9px 16px;min-height:35px;font-size:12px;background:var(--p);color:var(--mut)}#directorOpenFlow{width:100%;margin:3px 0 12px;padding:10px;border-color:var(--acc)}.muse-wizard-message{font-size:12px;line-height:1.6;white-space:pre-line;color:var(--mut)}
`;document.head.append(museWizardStyle);
const support=wsNode('a','studio-help','?');support.href='https://www.larksuite.com/invitation/page/add_contact/?token=c26re201-ac55-4f7e-a9ca-042cf5p228l0&unique_id=oO8ZO1NLJ2T9iLadahS-JA==';support.target='_blank';support.rel='noopener noreferrer';support.title='Cần hỗ trợ? Liên hệ Trần Anh Tài qua Lark';support.setAttribute('aria-label',support.title);const supportImage=wsNode('img');supportImage.src='/ui-assets/support-avatar.png';supportImage.alt='Liên hệ hỗ trợ';supportImage.width=40;supportImage.height=40;support.replaceChildren(supportImage);$('.settings-head').insertBefore(support,$('#settingsClose'));
const musePanel=$('[data-settings-panel="muse"]');musePanel.innerHTML=`
<h3>Hồ sơ sản phẩm cho Muse</h3>
<p>Chỉ cần điền mô tả ngắn và chọn 1–8 ảnh bao bì thật rồi bấm <b>Lưu hồ sơ sản phẩm</b>. Sau đó quay ra video và bấm <b>✨ Dựng lại cảnh bằng AI</b>.</p>
<div class="muse-steps"><span>1 · Chọn sản phẩm</span><span>2 · Mô tả &amp; ảnh bao bì</span><span>3 · Lưu là xong</span></div>
<section class="muse-step"><h4>1. Chọn kho sản phẩm</h4><label for="museSetupProduct">Sản phẩm đang thiết lập</label><select id="museSetupProduct"></select><p id="museSetupFolder"></p><button id="museSetupFolders" type="button">Cấu hình thư mục sản phẩm</button></section>
<section class="muse-step"><h4>2. Cho Muse biết đúng sản phẩm</h4><label for="museProductBrief">Mô tả sản phẩm, công dụng và giới hạn cần giữ</label><textarea id="museProductBrief" rows="4" maxlength="8000" placeholder="Tên đầy đủ, sản phẩm dùng ở đâu, thông tin đã xác nhận, điều không được tự suy diễn…"></textarea><label for="musePackageLock">Đặc điểm bao bì phải khớp</label><textarea id="musePackageLock" rows="2" maxlength="3000" placeholder="Màu tuýp/nắp, tên nhãn, kích thước, chi tiết không được thay…"></textarea><label for="museProductLanguage">Ngôn ngữ nội dung mới</label><select id="museProductLanguage"><option value="es">Tiếng Tây Ban Nha</option><option value="en">Tiếng Anh</option><option value="vi">Tiếng Việt</option></select><p>Chọn 1–8 ảnh bao bì thật. Muse phải xem những ảnh này trước khi tạo cảnh.</p><div id="museReferenceGrid" class="muse-reference-grid"></div><div class="settings-actions"><label style="display:block;margin:0"><input id="museReferenceUpload" type="file" accept="image/png,image/jpeg,image/webp" multiple hidden><button id="museReferenceUploadButton" type="button">＋ Thêm ảnh bao bì</button></label><button id="saveMuseProduct" type="button" class="pri">💾 Lưu hồ sơ sản phẩm</button></div><p id="museProfileStatus" class="muse-wizard-message" role="status"></p></section>
<details class="muse-step"><summary>Nâng cao: giao việc thủ công (dán prompt) &amp; kết nối Tailscale</summary>
<section class="muse-step"><h4>3. Sao chép yêu cầu đầy đủ và dán sang Muse (chế độ thủ công)</h4><p>Chỉ dùng khi bạn tự dán lệnh sang Muse mà không chạy tự động qua Chrome Muse.</p><button id="copyMuseSetupPrompt" type="button">Sao chép yêu cầu thiết lập Muse</button><details><summary>Xem yêu cầu sẽ gửi, gồm mã kết nối</summary><textarea id="museSetupPrompt" class="muse-prompt" rows="9" readonly aria-label="Yêu cầu đầy đủ cho Muse"></textarea></details></section>
<section class="muse-step"><h4>4. Kiểm tra kết nối thủ công (Tailscale)</h4><button id="checkMuseSetup" type="button">Kiểm tra kết nối với Muse</button><div id="museSetupProgress" class="muse-check-progress" role="status" aria-live="polite">Sao chép yêu cầu ở bước 3, dán sang Muse rồi bấm kiểm tra.</div></section>
<div class="muse-step"><p>Dùng khi nối máy Muse từ xa qua Tailscale.</p><p id="museSetupEndpoint"></p><label for="museAdvancedDevice">Tên thiết bị Tailscale của Muse</label><input id="museAdvancedDevice" value="muse"><label for="museAdvancedIP">IP máy Muse</label><input id="museAdvancedIP" placeholder="100.x.x.x"><div class="settings-actions"><button id="museAdvancedSave" type="button">Lưu thiết bị</button><button id="museAdvancedDetect" type="button">Tìm thiết bị Muse</button></div><p id="museAdvancedStatus" role="status"></p></div>
</details>`;
// Keep the product editor out of the everyday settings view.
const museProductEditor=wsNode('div','settings-panel muse-product-editor');museProductEditor.id='museProductEditor';museProductEditor.hidden=true;
museProductEditor.append(...musePanel.childNodes);
const museSetupDialog=wsNode('dialog','muse-products-dialog');museSetupDialog.id='museProductsDialog';museSetupDialog.setAttribute('aria-labelledby','museProductsTitle');
museSetupDialog.innerHTML='<header class="muse-popup-head"><div><small>MUSE · SẢN PHẨM</small><h2 id="museProductsTitle">Chọn sản phẩm để thiết lập</h2></div><button id="closeMuseProducts" type="button" aria-label="Đóng thiết lập sản phẩm Muse">✕</button></header><div class="muse-popup-intro"><div id="museProductsList" class="muse-products-list" role="group" aria-label="Sản phẩm dùng với Muse"></div><button id="museAllProducts" type="button">＋ Quản lý thư mục sản phẩm</button></div>';
museSetupDialog.append(museProductEditor);document.body.append(museSetupDialog);
musePanel.innerHTML='<div class="muse-overview-head"><span class="muse-overview-icon" aria-hidden="true">✦</span><div><h3>Kết nối &amp; dựng cảnh với Muse (3 bước gọn)</h3><p style="margin:3px 0 0;font-size:12px">Không cần cài Extension. Chỉ cần làm 1 lần là dùng lâu dài. <a href="/huong-dan#muse" target="_blank" rel="noopener">📖 Xem hướng dẫn chi tiết</a></p></div></div><button type="button" id="openMuseProducts" class="muse-products-launch"><span><strong>Bước 3 · Hồ sơ &amp; ảnh bao bì sản phẩm</strong><small id="museProductsCount">Đang đọc danh sách sản phẩm…</small></span><b aria-hidden="true">›</b></button><p id="museOverviewState" class="muse-wizard-message" role="status"></p><aside class="muse-visual-example"><strong>Tóm tắt quy trình 3 bước để dựng lại cảnh</strong><div class="muse-example-steps"><div><span class="muse-example-art" aria-hidden="true">🛡 <b>Bước 1</b></span><b>Nhập Proxy US</b><small>Dán proxy HTTP/HTTPS, kiểm tra IP xanh</small></div><div><span class="muse-example-art muse-example-chat" aria-hidden="true">🚀 <b>Bước 2</b></span><b>Mở Chrome Muse</b><small>Đăng nhập muse.ai 1 lần, giữ cửa sổ mở</small></div><div><span class="muse-example-art muse-example-check" aria-hidden="true">✨ <b>Bước 3</b></span><b>Lưu bao bì &amp; chạy</b><small>Chọn ảnh sản phẩm → bấm Dựng lại cảnh</small></div></div></aside>';
const packageExample=wsNode('aside','muse-inline-example');packageExample.innerHTML='<b>Ví dụ điền hồ sơ</b><p><strong>Mô tả:</strong> Kem dưỡng môi, tuýp 15 g, dùng hằng ngày.</p><p><strong>Bao bì:</strong> Tuýp xanh nhạt, nắp bạc; giữ đúng hình dáng và tên trên ảnh thật.</p>';
$('#museProductBrief').before(packageExample);
const museOnboarding=wsNode("section","muse-step");
museOnboarding.innerHTML=`
  <h4>🌐 Bước 1 &amp; 2 · Proxy US và mở Chrome Muse (không cần Extension)</h4>
  <p>HV Studio tự mở 1 cửa sổ Chrome/Edge riêng (<code>data/muse_browser</code>) đi qua Proxy US, tách hoàn toàn khỏi trình duyệt IP Việt Nam của bạn.</p>
  <form id="museBrowserForm">
    <div class="settings-grid">
      <label style="grid-column:1/-1"><span>Proxy HTTP/HTTPS cho Muse (<code>host:port:user:pass</code> hoặc <code>http://user:pass@host:port</code> — không dùng SOCKS5)</span>
        <input id="mbProxy" placeholder="Để trống nếu giữ nguyên proxy đã lưu" autocomplete="off" spellcheck="false">
        <small id="mbProxySaved" style="color:var(--mut)"></small>
      </label>
    </div>
    <details style="margin:8px 0 4px"><summary>Tùy chọn bảo vệ IP &amp; đường dẫn trình duyệt (mặc định đã chuẩn)</summary>
      <div class="settings-grid" style="margin-top:8px">
        <label>Quốc gia IP cho phép (IP Guard)<input id="mbCountries" value="US" placeholder="US" autocomplete="off"></label>
        <label>Đường dẫn Chrome/Edge (để trống = tự tìm)<input id="mbChromePath" placeholder="Tự nhận Chrome hoặc Microsoft Edge" autocomplete="off"></label>
      </div>
      <div class="settings-actions" style="margin-top:8px">
        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;margin:0"><input type="checkbox" id="mbRequireProxy" checked> Bắt buộc có Proxy (cấm mở trần)</label>
        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;margin:0"><input type="checkbox" id="mbBlockHostIp" checked> Chặn nếu trùng IP thật</label>
      </div>
    </details>
    <div class="settings-actions">
      <button type="submit" class="pri">💾 1. Lưu &amp; Kiểm tra IP</button>
      <button type="button" id="mbLaunch" class="pri">🚀 2. Mở Chrome Muse (Proxy US)</button>
      <button type="button" id="mbCheckIp">🔄 Kiểm tra lại</button>
    </div>
  </form>
  <div id="mbStatus" class="settings-checks" role="status" aria-live="polite"></div>
  <details style="margin-top:12px"><summary>Cách cũ (không khuyến nghị): dùng Chrome Extension 26Flow</summary>
    <p style="margin-top:8px">Chỉ dùng nếu máy không mở được Chrome Muse trực tiếp ở trên.</p>
    <div class="settings-actions">
      <a href="https://muse.ai/join" target="_blank" rel="noopener noreferrer">Đăng ký Muse</a>
      <a href="/huong-dan#muse" target="_blank" rel="noopener">Hướng dẫn</a>
      <button type="button" id="museOpenExtension">Mở thư mục tiện ích</button>
      <button type="button" id="museCopyExtension">Chép đường dẫn tiện ích</button>
      <button type="button" id="museCheckBridge">Kiểm tra cầu nối</button>
    </div>
    <p id="museBridgeStatus" class="muse-wizard-message" role="status"></p>
  </details>`;
musePanel.querySelector(".muse-overview-head").after(museOnboarding);
let mbPollTimer=null;
function stopMbPoll(){clearInterval(mbPollTimer);mbPollTimer=null;}
function paintMuseBrowserBox(st){
  const box=$("#mbStatus");if(!box||!st)return;
  const cfg=st.config||{},ip=st.ip||{},sess=st.session||{};
  if($("#mbProxySaved"))$("#mbProxySaved").textContent=cfg.has_proxy?("Đang lưu: "+cfg.proxy_masked):"Chưa nhập Proxy (dán proxy US vào ô trên rồi bấm Lưu & Kiểm tra IP).";
  if($("#mbCountries")&&!$("#mbCountries").matches(":focus"))$("#mbCountries").value=(cfg.allowed_countries||["US"]).join(", ");
  if($("#mbChromePath")&&!$("#mbChromePath").matches(":focus")&&cfg.chrome_path)$("#mbChromePath").placeholder=cfg.chrome_path;
  if($("#mbRequireProxy"))$("#mbRequireProxy").checked=cfg.require_proxy!==false;
  if($("#mbBlockHostIp"))$("#mbBlockHostIp").checked=cfg.block_host_ip!==false;
  const sessDetail=sess.signedIn
    ?"Đã đăng nhập muse.ai · Sẵn sàng dựng cảnh!"
    :(st.chrome_running&&st.muse_tabs>0
      ?(sess.needsChatPage?"Đã thấy tab muse.ai nhưng chưa ở giao diện chat — bấm vào khung chat (có ô gõ chữ), đèn sẽ tự xanh!":"Đăng nhập muse.ai trong cửa sổ vừa mở — đăng nhập xong đèn này sẽ tự chuyển xanh!")
      :"Bấm «2. Mở Chrome Muse» rồi đăng nhập muse.ai 1 lần");
  const rows=[
    {label:"1. Proxy & IP Guard",ok:!!ip.ok,detail:ip.ok?`✔ IP ${ip.ip} (${ip.country}${ip.country_name?" · "+ip.country_name:""}) — an toàn, khác IP máy`:(ip.error||(cfg.has_proxy?"Đã lưu proxy — bấm «Kiểm tra lại» để xác nhận IP":"Chưa nhập Proxy US"))},
    {label:"2. Cửa sổ Chrome Muse",ok:!!(st.chrome_running&&st.muse_tabs>0),detail:st.chrome_running?`Đang chạy (${st.muse_tabs||0} tab muse.ai)`:(st.browser_found===false?"Chưa tìm thấy Chrome/Edge — mở Tùy chọn để chỉ đường dẫn":"Chưa mở — bấm «2. Mở Chrome Muse (Proxy US)»")},
    {label:"3. Phiên đăng nhập muse.ai",ok:!!sess.signedIn,detail:sessDetail},
  ];
  box.replaceChildren(...rows.map(c=>{const row=wsNode("div","settings-check"),icon=wsNode("span",c.ok?"check-ok":"check-wait",c.ok?"✓":"○"),copy=wsNode("div");copy.append(wsNode("strong","",c.label),wsNode("small","",c.detail));row.append(icon,copy);return row}));
  // Tự kiểm tra lại mỗi 3 giây khi hộp Cài đặt -> Muse đang mở mà chưa đăng nhập xong
  const museTabOpen=settingsDialog.open&&!$('[data-settings-panel="muse"]')?.hidden;
  if(museTabOpen&&st.chrome_running&&!sess.signedIn&&!mbPollTimer){
    mbPollTimer=setInterval(()=>{
      if(!settingsDialog.open||$('[data-settings-panel="muse"]')?.hidden)return stopMbPoll();
      window.loadMuseBrowserStatus(false).catch(()=>{});
    },3000);
  }else if(!museTabOpen||sess.signedIn){
    stopMbPoll();
  }
}
settingsDialog.addEventListener("close",stopMbPoll);
let mbAutoChecked=false;
window.loadMuseBrowserStatus=async(checkIp=false)=>{
  const st=await directorRequest("/api/muse/browser/status"+(checkIp?"?check_ip=1":""));
  paintMuseBrowserBox(st);
  if(!checkIp&&!mbAutoChecked&&st?.config?.has_proxy&&!st?.ip?.ok&&!st?.ip?.ts){
    mbAutoChecked=true;
    window.loadMuseBrowserStatus(true).catch(()=>{});
  }
  return st;
};
$("#museBrowserForm").onsubmit=async ev=>{
  ev.preventDefault();
  const subBtn=ev.currentTarget.querySelector('button[type="submit"]');
  if(subBtn){subBtn.disabled=true;subBtn.textContent="⏳ Đang lưu & kiểm tra IP…";}
  const patch={allowed_countries:$("#mbCountries").value,require_proxy:$("#mbRequireProxy").checked,block_host_ip:$("#mbBlockHostIp").checked};
  const p=$("#mbProxy").value.trim();if(p)patch.proxy=p;
  const cp=$("#mbChromePath").value.trim();if(cp)patch.chrome_path=cp;
  try{await directorRequest("/api/muse/browser/config",patch);$("#mbProxy").value="";await window.loadMuseBrowserStatus(true)}
  catch(e){alert("Lỗi lưu cấu hình Proxy:\n"+e.message)}
  finally{if(subBtn){subBtn.disabled=false;subBtn.textContent="💾 1. Lưu & Kiểm tra IP";}}
};
$("#mbCheckIp").onclick=async()=>{
  const b=$("#mbCheckIp");b.disabled=true;b.textContent="⏳ Đang kiểm tra…";
  try{await window.loadMuseBrowserStatus(true)}catch(e){alert(e.message)}
  finally{b.disabled=false;b.textContent="🔄 Kiểm tra lại"}
};
$("#mbLaunch").onclick=async()=>{
  const b=$("#mbLaunch");b.disabled=true;b.textContent="⏳ Đang kiểm tra IP & mở Chrome Muse…";
  try{
    const r=await directorRequest("/api/muse/browser/launch",{});
    await window.loadMuseBrowserStatus(false);
    if(typeof status==="function")status(`✔ Đã mở Chrome Muse (IP ${r.ip?.ip||""} · ${r.ip?.country||""})`);
  }catch(e){alert("Không mở được Chrome Muse:\n"+e.message)}
  finally{b.disabled=false;b.textContent="🚀 2. Mở Chrome Muse (Proxy US)"}
};
setTimeout(()=>{window.loadMuseBrowserStatus(false).catch(()=>{})},300);
async function museExtensionFolder(open) {
  const status=$("#museBridgeStatus");
  try {
    const {path}=await directorRequest("/api/muse/extension-folder",{open});
    if (!open) await directorCopy(path);
    status.textContent=(open?"Chọn thư mục này khi Chrome hỏi: ":"Đã chép đường dẫn: ")+path;
  } catch (error) { status.textContent=error.message }
}
$("#museOpenExtension").onclick=()=>museExtensionFolder(true);
$("#museCopyExtension").onclick=()=>museExtensionFolder(false);
$("#museCheckBridge").onclick=event=>{
  const button=event.currentTarget,status=$("#museBridgeStatus");
  if (!["localhost","127.0.0.1"].includes(location.hostname)) {
    status.textContent="Mở bản Studio chạy trên máy bằng Chrome để kiểm tra tiện ích.";
    return;
  }
  if (!document.documentElement.dataset.studioMuse) {
    status.textContent="Chrome này chưa thấy tiện ích HV Studio · Muse. Cài tiện ích trong cùng hồ sơ Chrome rồi tải lại Studio.";
    return;
  }
  button.disabled=true;
  status.textContent="Đang kiểm tra tiện ích và tab Muse…";
  const id="muse-setup-"+crypto.randomUUID();
  const complete=msg=>{
    clearTimeout(timer);
    window.removeEventListener("message",onReply);
    button.disabled=false;
    status.textContent=msg;
  };
  const onReply=({source,origin,data})=>{
    if (source!==window||origin!==location.origin||data?.studioMuse!=="res"||data.id!==id) return;
    complete(!data.ok?"Tiện ích chưa phản hồi đúng. Tải lại hai tab rồi kiểm tra lại.":
      data.res?.museTabs?"Đã thấy tiện ích và tab Muse. Đăng nhập trong tab Muse, sau đó mở dự án và bấm Dựng lại bằng AI.":
      "Đã thấy tiện ích. Mở muse.ai trong cùng hồ sơ Chrome, đăng nhập rồi kiểm tra lại.");
  };
  const timer=setTimeout(()=>complete("Tiện ích không phản hồi. Tải lại hai tab rồi kiểm tra lại."),4000);
  window.addEventListener("message",onReply);
  window.postMessage({studioMuse:"req",id,op:"ping",args:{}},location.origin);
};
const selectedRefs=wsNode('div','muse-selected-refs');selectedRefs.id='museSelectedReferences';selectedRefs.setAttribute('aria-label','Ảnh bao bì đã chọn');
const referencePicker=wsNode('details','muse-reference-picker');referencePicker.innerHTML='<summary>Chọn / đổi ảnh bao bì từ kho</summary>';
$('#museReferenceGrid').before(selectedRefs,referencePicker);referencePicker.append($('#museReferenceGrid'));
const compactMuseStyle=wsNode('style');compactMuseStyle.textContent=`
.settings-head{position:sticky;top:0;z-index:4;background:var(--p)}.muse-overview-head{display:flex;gap:13px;align-items:flex-start;margin-bottom:20px}.muse-overview-head p{margin:0}.muse-overview-icon{display:grid;place-items:center;width:43px;height:43px;flex:none;border-radius:12px;background:color-mix(in srgb,var(--acc) 15%,var(--p));color:var(--acc);font-size:24px}.muse-products-launch{display:flex;width:100%;align-items:center;gap:15px;text-align:left;padding:17px 18px;border:1px solid var(--line2);background:var(--p3);border-radius:12px}.muse-products-launch>span{flex:1;display:grid;gap:5px}.muse-products-launch strong{font-size:14px}.muse-products-launch small{font-size:12px}.muse-products-launch>b{font-size:26px;color:var(--acc)}.muse-visual-example{border:1px solid var(--line);border-radius:12px;background:var(--p3);padding:17px;margin-top:25px;font-size:12px}.muse-visual-example>strong{font-size:13px}.muse-example-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:15px}.muse-example-steps>div{display:grid;gap:7px;align-content:start}.muse-example-steps small{font-size:11px;line-height:1.5}.muse-example-art{height:66px;display:flex;align-items:center;justify-content:center;gap:7px;border:1px solid var(--line2);background:var(--p);border-radius:9px;font-size:23px}.muse-example-art b{font-size:11px}.muse-example-chat{color:var(--acc)}.muse-example-check{color:var(--ok)}.muse-visual-example>p{margin-bottom:0;font-size:11px}.muse-products-dialog{width:min(860px,95vw);max-height:90vh;padding:0;border:1px solid var(--line2);border-radius:15px;background:var(--bg);color:var(--fg);box-shadow:var(--shadow)}.muse-products-dialog::backdrop{background:#000a;backdrop-filter:blur(5px)}.muse-popup-head{position:sticky;top:0;z-index:3;display:flex;gap:12px;align-items:center;padding:18px 23px;border-bottom:1px solid var(--line);background:var(--p)}.muse-popup-head>div{flex:1}.muse-popup-head h2{font-size:18px;margin:3px 0 0}.muse-popup-head small{font-size:10px;letter-spacing:.12em;color:var(--acc)}.muse-popup-intro{padding:17px 23px}.muse-popup-intro>p{margin:0 0 15px;font-size:12px;color:var(--mut);line-height:1.6}.muse-products-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-bottom:12px}.muse-product-card{display:flex;gap:12px;align-items:center;min-width:0;padding:13px;text-align:left;background:var(--p);border:1px solid var(--line);border-radius:10px}.muse-product-card[aria-expanded=true]{border-color:var(--acc);background:color-mix(in srgb,var(--acc) 9%,var(--p))}.muse-product-card img,.muse-product-placeholder{width:48px;height:64px;object-fit:contain;background:var(--p3);border-radius:6px;flex:none}.muse-product-placeholder{display:grid;place-items:center;font-size:22px;color:var(--mut)}.muse-product-card>span:last-child{display:grid;gap:5px;min-width:0}.muse-product-card strong{font-size:12px;overflow-wrap:anywhere}.muse-product-card small{font-size:11px}.muse-product-card em{font-size:10px;color:var(--acc);font-style:normal}.muse-product-editor{border-top:1px solid var(--line);background:var(--p)}.muse-product-editor>h3{font-size:17px}.muse-inline-example{margin:10px 0 13px;padding:12px;border-left:3px solid var(--acc);background:var(--p3);border-radius:0 8px 8px 0;font-size:11px}.muse-inline-example p{margin:5px 0;font-size:11px}.muse-inline-example small{font-size:10px}.muse-selected-refs{display:flex;gap:8px;flex-wrap:wrap}.muse-selected-refs>figure{margin:0;display:grid;gap:5px;max-width:115px}.muse-selected-refs img{width:92px;height:104px;object-fit:contain;border:1px solid var(--line);border-radius:8px;background:var(--p3)}.muse-selected-refs figcaption{font-size:10px;color:var(--mut);overflow-wrap:anywhere}.muse-reference-picker{border:1px solid var(--line);padding:10px;border-radius:9px}.muse-reference-picker summary{font-size:12px;color:var(--acc)}.muse-reference-picker[open] summary{margin-bottom:12px}@media(max-width:560px){.muse-products-list{grid-template-columns:1fr}.muse-example-steps{grid-template-columns:1fr}.muse-example-steps>div{grid-template-columns:90px 1fr;align-items:center}.muse-example-art{grid-row:span 2}.muse-popup-head,.muse-popup-intro{padding:16px}}
`;document.head.append(compactMuseStyle);
let wizardProducts=[],wizardCardsGeneration=0;
async function paintMuseProductCards(){const generation=++wizardCardsGeneration;const contexts=await Promise.allSettled(wizardProducts.map(p=>directorRequest('/api/muse/product?product='+encodeURIComponent(p.id))));if(generation!==wizardCardsGeneration)return;$('#museProductsList').replaceChildren(...wizardProducts.map((p,i)=>{const c=contexts[i].status==='fulfilled'?contexts[i].value:null;const card=wsButton('','Thiết lập Muse cho '+p.label,()=>openMuseProduct(p.id));card.className='muse-product-card';card.dataset.museProduct=p.id;card.setAttribute('aria-expanded',String(!museProductEditor.hidden&&$('#museSetupProduct').value===p.id));card.setAttribute('aria-controls','museProductEditor');card.setAttribute('aria-label','Thiết lập Muse cho '+p.label);if(c?.references?.length){const image=wsNode('img');image.src='/thumb/'+c.references[0].id+'.jpg';image.alt='Bao bì '+p.label;card.append(image)}else card.append(wsNode('span','muse-product-placeholder','□'));const label=wsNode('span');label.append(wsNode('strong','',p.label),wsNode('small','',c?.ready?'Hồ sơ sẵn sàng':'Chưa đủ hồ sơ'),wsNode('em','','Thiết lập ›'));card.append(label);return card}));$('#museProductsCount').textContent=wizardProducts.length+' sản phẩm'}
async function openMuseProducts(){if(!wizardLoaded)await loadMuseWizard();if(!museSetupDialog.open){museProductEditor.hidden=true;await paintMuseProductCards();museSetupDialog.showModal()}$('#closeMuseProducts').focus()}
async function openMuseProduct(pid){await openMuseProducts();$('#museSetupProduct').value=pid;museProductEditor.hidden=true;$('#museProductsTitle').textContent='Thiết lập · '+(wizardProducts.find(p=>p.id===pid)?.label||pid);if(wizardContext?.product_id!==pid||$('#saveMuseProduct').disabled){if(!await loadWizardProduct())return}museProductEditor.hidden=false;document.querySelectorAll('[data-muse-product]').forEach(b=>b.setAttribute('aria-expanded',String(b.dataset.museProduct===pid)));$('#museProductBrief').focus()}
$('#openMuseProducts').onclick=()=>openMuseProducts().catch(e=>$('#museOverviewState').textContent=e.message);
$('#closeMuseProducts').onclick=()=>museSetupDialog.close();
museSetupDialog.addEventListener('close',()=>{$('#museProductsTitle').textContent='Chọn sản phẩm để thiết lập';$('#openMuseProducts').focus()});
function openMuseFolders(){museSetupDialog.close();selectSettingsTab('folders')}
$('#museAllProducts').onclick=openMuseFolders;
let wizardLoaded=false,wizardContext=null,wizardSelection=new Set(),wizardSession=null,wizardCheckGeneration=0,wizardProductGeneration=0;
const originalTabWithFolders=selectSettingsTab;selectSettingsTab=function(tab){originalTabWithFolders(tab);if(tab==='muse'&&!wizardLoaded)loadMuseWizard()};
function profileMessage(text,error=false){$('#museProfileStatus').textContent=text;$('#museProfileStatus').style.color=error?'var(--bad)':'var(--mut)'}
function setupProgress(text,state='waiting'){$('#museSetupProgress').replaceChildren(...(state==='loading'?[wsNode('i','muse-spinner')]:[]),wsNode('span',state==='ready'?'muse-good':state==='error'?'muse-bad':'',text))}
function resetWizardSession(){wizardSession=null;wizardCheckGeneration++;$('#checkMuseSetup').textContent='Kiểm tra kết nối với Muse';$('#museSetupPrompt').value='';setupProgress('Sao chép yêu cầu cho sản phẩm này, dán sang Muse rồi bấm kiểm tra.')}
async function loadMuseWizard(){try{const data=await directorRequest('/api/products');wizardProducts=data.products;const select=$('#museSetupProduct');select.replaceChildren(...data.products.map(p=>new Option(p.label,p.id)));const preferred=P?.product||curProduct();if(data.products.some(p=>p.id===preferred))select.value=preferred;wizardLoaded=true;await loadWizardProduct();await paintMuseProductCards();const s=await directorRequest('/api/agent/status');$('#museSetupEndpoint').textContent=s.url?'Studio nhận kết quả: '+s.url:s.error;$('#museAdvancedDevice').value=s.profile?.device_name||'muse';$('#museAdvancedIP').value=(s.allowed_ips||[]).join(', ')}catch(e){profileMessage(e.message,true)}}
async function loadWizardProduct(){resetWizardSession();museProductEditor.querySelectorAll('details').forEach(d=>d.open=false);$('#museSelectedReferences').replaceChildren();const generation=++wizardProductGeneration,pid=$('#museSetupProduct').value;$('#saveMuseProduct').disabled=true;$('#copyMuseSetupPrompt').disabled=true;try{const c=await directorRequest('/api/muse/product?product='+encodeURIComponent(pid));if(generation!==wizardProductGeneration)return false;wizardContext=c;$('#museSetupFolder').textContent=c.source_root;$('#museProductBrief').value=c.brief;$('#musePackageLock').value=c.package_lock;$('#museProductLanguage').value=c.language;wizardSelection=new Set(c.references.map(r=>r.id));await paintWizardAssets(pid,generation);if(generation!==wizardProductGeneration)return false;profileMessage(c.ready?'Hồ sơ đã sẵn sàng. Có thể sao chép yêu cầu thiết lập.':c.missing.join('\n'));$('#copyMuseSetupPrompt').disabled=!c.ready;$('#saveMuseProduct').disabled=false;return true}catch(e){if(generation===wizardProductGeneration)profileMessage(e.message,true);return false}}
let wizardAssets=[];
function paintSelectedMuseReferences(){$('#museSelectedReferences').replaceChildren(...wizardAssets.filter(a=>wizardSelection.has(a.id)).map(a=>{const figure=wsNode('figure'),image=wsNode('img');image.src=a.thumb;image.alt='Bao bì đã chọn: '+a.name;figure.append(image,wsNode('figcaption','',a.name));return figure}));if(!wizardSelection.size)$('#museSelectedReferences').append(wsNode('p','','Chưa chọn ảnh. Ví dụ: ảnh mặt trước tuýp, thấy rõ nắp và tên sản phẩm.'))}
async function paintWizardAssets(pid=$('#museSetupProduct').value,generation=wizardProductGeneration){const assets=await directorRequest('/api/muse/assets?product='+encodeURIComponent(pid));if(generation!==wizardProductGeneration||pid!==$('#museSetupProduct').value)return;wizardAssets=assets;paintSelectedMuseReferences();$('#museReferenceGrid').replaceChildren(...assets.sort((a,b)=>Number(wizardSelection.has(b.id))-Number(wizardSelection.has(a.id))).map(item=>{const label=wsNode('label','muse-reference-choice'),check=wsNode('input');check.type='checkbox';check.checked=wizardSelection.has(item.id);check.setAttribute('aria-label','Chọn '+item.name);check.onchange=()=>{if(check.checked&&wizardSelection.size>=8){check.checked=false;profileMessage('Tối đa 8 ảnh bao bì.',true);return}check.checked?wizardSelection.add(item.id):wizardSelection.delete(item.id);paintSelectedMuseReferences();$('#copyMuseSetupPrompt').disabled=true;resetWizardSession();profileMessage('Đã đổi ảnh. Bấm Lưu hồ sơ sản phẩm trước khi sao chép yêu cầu.')};const img=wsNode('img');img.src=item.thumb;img.alt=item.name;img.loading='lazy';label.append(check,img,wsNode('span','',item.name));return label}));if(!assets.length)$('#museReferenceGrid').append(wsNode('p','','Chưa có ảnh trong kho. Thêm ảnh bao bì thật bằng nút bên dưới.'))}
$('#museSetupProduct').onchange=()=>openMuseProduct($('#museSetupProduct').value);$('#museSetupFolders').onclick=openMuseFolders;
for(const id of ['museProductBrief','musePackageLock','museProductLanguage'])$('#'+id).addEventListener('input',()=>{$('#copyMuseSetupPrompt').disabled=true;resetWizardSession();profileMessage('Bấm Lưu hồ sơ sản phẩm trước khi sao chép yêu cầu.')});
$('#saveMuseProduct').onclick=async()=>{const button=$('#saveMuseProduct');button.disabled=true;try{const c=await directorRequest('/api/muse/product',{product_id:$('#museSetupProduct').value,brief:$('#museProductBrief').value,package_lock:$('#musePackageLock').value,language:$('#museProductLanguage').value,reference_ids:[...wizardSelection]});wizardContext=c;resetWizardSession();$('#copyMuseSetupPrompt').disabled=!c.ready;profileMessage('Đã khóa hồ sơ cho '+c.name+'. Flow và kết quả sẽ gắn với mã '+c.product_id+'.');await paintMuseProductCards()}catch(e){profileMessage(e.message,true)}finally{button.disabled=false}};
$('#museReferenceUploadButton').onclick=()=>$('#museReferenceUpload').click();
$('#museReferenceUpload').onchange=async event=>{const files=[...event.target.files];if(!files.length)return;try{for(const f of files){const metadata={product:$('#museSetupProduct').value,cat:'product',tags:['muse-reference']};const response=await fetch('/api/library/import',{method:'POST',headers:{'X-Filename':encodeURIComponent(f.name),'X-Media-Meta':encodeURIComponent(JSON.stringify(metadata))},body:f});const item=await response.json();if(!response.ok||item.error)throw Error(item.error||'Không nhập được ảnh');if(wizardSelection.size<8)wizardSelection.add(item.id)}await paintWizardAssets();$('#copyMuseSetupPrompt').disabled=true;profileMessage('Đã thêm ảnh. Chọn ảnh đúng bao bì rồi Lưu hồ sơ sản phẩm.')}catch(e){profileMessage(e.message,true)}event.target.value=''};
async function makeMusePrompt(pid,project,job){if(!wizardLoaded)await loadMuseWizard();if($('#museSetupProduct').value!==pid){$('#museSetupProduct').value=pid;await loadWizardProduct()}const r=await directorRequest('/api/muse/setup/prompt',{product_id:pid,project:project||null,job_id:job||null});wizardSession=r;if($('#museSetupProduct').value===pid)$('#museSetupPrompt').value=r.prompt;await directorCopy(r.prompt);setupProgress('Đã chép yêu cầu đầy đủ. Dán sang Muse rồi bấm Kiểm tra kết nối.');return r}
$('#copyMuseSetupPrompt').onclick=async()=>{try{const pid=$('#museSetupProduct').value;await makeMusePrompt(pid,P?.product===pid?P.name:null);profileMessage('Đã sao chép toàn bộ yêu cầu, gồm mã kết nối và hồ sơ đúng sản phẩm.')}catch(e){profileMessage(e.message,true)}};
$('#checkMuseSetup').onclick=async()=>{if(!wizardSession){setupProgress('Sao chép yêu cầu ở bước 3 và dán sang Muse trước khi kiểm tra.','error');return}if($('#checkMuseSetup').textContent==='Dừng kiểm tra'){wizardCheckGeneration++;$('#checkMuseSetup').textContent='Kiểm tra kết nối với Muse';setupProgress('Đã dừng kiểm tra. Bạn có thể bấm để kiểm tra tiếp.');return}const generation=++wizardCheckGeneration,session=wizardSession;$('#checkMuseSetup').textContent='Dừng kiểm tra';setupProgress('Đang chờ Muse xác nhận đúng sản phẩm và mã kết nối…','loading');for(let i=0;i<300&&generation===wizardCheckGeneration;i++){try{const s=await directorRequest('/api/muse/setup/status?id='+session.setup_id);if(generation!==wizardCheckGeneration)return;if(s.ready){setupProgress('✓ '+s.message,'ready');$('#museOverviewState').textContent='✓ Muse đã xác nhận cho '+(wizardContext?.name||session.product_id)+'.';$('#museBadge').textContent='Muse · đúng sản phẩm';$('#checkMuseSetup').textContent='Kiểm tra kết nối với Muse';return}if(['expired','stale'].includes(s.state)){setupProgress(s.message,'error');$('#checkMuseSetup').textContent='Kiểm tra kết nối với Muse';return}}catch(e){setupProgress('Chưa nhận được xác nhận. Đang thử lại…','loading')}await new Promise(r=>setTimeout(r,2000))}if(generation===wizardCheckGeneration){$('#checkMuseSetup').textContent='Kiểm tra kết nối với Muse';setupProgress('Chưa có xác nhận. Kiểm tra Muse đã thực hiện yêu cầu chưa; có thể bấm kiểm tra lại.','error')}};
$('#museAdvancedSave').onclick=async()=>{try{await directorRequest('/api/agent/config',{device_name:$('#museAdvancedDevice').value,allowed_ips:$('#museAdvancedIP').value.split(',').map(v=>v.trim()).filter(Boolean)});$('#museAdvancedStatus').textContent='Đã lưu thiết bị. Sao chép lại yêu cầu thiết lập.';resetWizardSession()}catch(e){$('#museAdvancedStatus').textContent=e.message}};
$('#museAdvancedDetect').onclick=async()=>{try{const s=await directorRequest('/api/agent/detect',{});$('#museAdvancedIP').value=(s.allowed_ips||[]).join(', ');$('#museAdvancedStatus').textContent='Đã tìm thiết bị Muse.'}catch(e){$('#museAdvancedStatus').textContent=e.message}};
museLoad=async()=>{try{const s=await directorRequest('/api/agent/status');$('#museBadge').textContent=s.muse?.online?'Muse online · thiết lập theo sản phẩm':'Thiết lập Muse'}catch{$('#museBadge').textContent='Thiết lập Muse'}};
copyDirectorJob=async job=>{try{await makeMusePrompt(P.product||curProduct(),P.name,job);$('#aiState').textContent='Đã chép yêu cầu đầy đủ, gồm mã kết nối + đúng sản phẩm + job + hướng dẫn thực hiện. Dán toàn bộ sang Muse.';return true}catch(e){$('#aiState').textContent=e.message;openStudioSettings('muse');return false}};

const flowDialog=wsNode('dialog','studio-flow-dialog');flowDialog.id='studioFlowDialog';flowDialog.innerHTML='<header class="studio-flow-head"><strong id="studioFlowTitle">26Flow · AI Đạo diễn</strong><small>Chỉnh từng bước → lưu → giao Muse</small><button id="saveStudioFlow" type="button">Lưu quy trình</button><button id="runStudioFlow" type="button" class="pri">Giao Muse & sao chép yêu cầu</button><button id="closeStudioFlow" type="button" aria-label="Đóng flow">✕</button></header><iframe id="studioFlowFrame" title="Canvas 26Flow cho AI Đạo diễn" allow="clipboard-write"></iframe><div id="studioFlowMessage" role="status">Đang mở canvas…</div>';document.body.append(flowDialog);
let activeFlow=null,flowActionBusy=false;
async function openStudioFlow(){if(!P)return;try{const c=await directorRequest('/api/muse/product?product='+encodeURIComponent(P.product||curProduct()));if(!c.ready){openStudioSettings('muse');await openMuseProduct(c.product_id);profileMessage('Hoàn tất hồ sơ sản phẩm trước khi tạo quy trình: '+c.missing.join(' '),true);return}if(dirty)await save();$('#aiState').textContent='Flow được dựng theo hồ sơ sản phẩm đang chọn.';const scope=directorWhole()?'all':String(sel);activeFlow={project:P.name,scope,context:c};const url=new URL('/26flow/app.html',document.baseURI);for(const [k,v] of Object.entries({project:P.name,scope,product:c.product_id,context:c.context_hash,scene:sel,parent_origin:location.origin}))url.searchParams.set(k,v);$('#studioFlowTitle').textContent='26Flow · '+c.name+' · '+(scope==='all'?'Cả video':'Cảnh '+(sel+1));$('#studioFlowFrame').src=url.href;$('#studioFlowMessage').textContent='Đang mở canvas đúng hồ sơ sản phẩm…';flowDialog.showModal()}catch(e){$('#aiState').textContent=e.message;openStudioSettings('muse')}}
const openFlowButton=wsButton('✦ Mở quy trình 26Flow','Chỉnh sửa các bước và ảnh tham chiếu trước khi giao Muse',openStudioFlow);openFlowButton.id='directorOpenFlow';$('#aiAsk').before(openFlowButton);
const oldPaintDirector=paintDirectorScene;paintDirectorScene=function(){oldPaintDirector();if(P){$('#aiAsk').disabled=false;$('#aiAsk').textContent=directorWhole()?'Mở quy trình cả video để giao Muse':'Mở quy trình cảnh này để giao Muse'}};
const reviewNote=wsNode('p','director-muted','Kết quả mới sẽ chờ duyệt. Kiểm tra đúng bao bì và sản phẩm trong hình trước khi chọn Dùng làm cảnh nền.');$('#aiOut').before(reviewNote);
$('#aiAsk').onclick=openStudioFlow;
const wizardOldNotesInput=$('#aiNotes').oninput;$('#aiNotes').oninput=()=>{wizardOldNotesInput?.();$('#aiAsk').textContent=directorWhole()?'Mở quy trình cả video để giao Muse':'Mở quy trình cảnh này để giao Muse'};
$('#closeStudioFlow').onclick=()=>flowDialog.close();
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&flowDialog.open){event.preventDefault();event.stopImmediatePropagation();flowDialog.close()}},true);
function requestFlowAction(action){const frame=$('#studioFlowFrame');frame.contentWindow.postMessage({type:'studio26flow-request',action},new URL(frame.src).origin)}
$('#saveStudioFlow').onclick=()=>requestFlowAction('save');$('#runStudioFlow').onclick=()=>requestFlowAction('run');
window.addEventListener('message',async event=>{const frame=$('#studioFlowFrame');if(event.source!==frame.contentWindow||!frame.src||event.origin!==new URL(frame.src).origin||event.data?.type!=='studio26flow')return;const m=event.data;if(m.action==='ready'){$('#studioFlowMessage').textContent='Quy trình đã mở. Có thể kéo, nối, sửa yêu cầu và ảnh tham chiếu. Mỗi quy trình gắn với sản phẩm đang hiển thị.';return}if(m.action==='error'){$('#studioFlowMessage').textContent=m.message;return}if(!activeFlow||m.project!==activeFlow.project||String(m.scope)!==activeFlow.scope)return;if(!['save','run'].includes(m.action)||flowActionBusy)return;flowActionBusy=true;$('#saveStudioFlow').disabled=$('#runStudioFlow').disabled=true;$('#studioFlowMessage').textContent=m.action==='run'?'Đang đóng gói quy trình và chuẩn bị yêu cầu cho Muse…':'Đang lưu quy trình…';try{const body={project:m.project,scope:m.scope,flow:m.flow,target_node:m.targetId||null,notes:$('#aiNotes').value};if(m.action==='save'){await directorRequest('/api/ai/flow/save',body);$('#studioFlowMessage').textContent='Đã lưu quy trình và kiểm tra hồ sơ/ảnh bao bì đúng sản phẩm.'}else if(m.action==='run'){if(dirty)await save();const r=await directorRequest('/api/ai/flow/publish',body);P=r.project;dirty=false;if(!await copyDirectorJob(r.master_job))throw Error('Đã tạo job nhưng chưa chép được prompt. Mở lại AI Đạo diễn để chép lệnh hoặc kiểm tra hồ sơ sản phẩm.');$('#studioFlowMessage').textContent='Đã tạo tác vụ theo quy trình và chép yêu cầu đầy đủ. Dán sang Muse để bắt đầu. Kết quả sẽ chờ bạn duyệt trước khi dùng.';buildTL();renderSlot()}}catch(e){$('#studioFlowMessage').textContent=e.message}finally{flowActionBusy=false;$('#saveStudioFlow').disabled=$('#runStudioFlow').disabled=false}});
/* Dựng lại cảnh bằng AI: một hộp, một nút (studio-ai-scene.js). Hộp AI Đạo diễn cũ chỉ còn là "cách thủ công". */
const aiManual=()=>aiOpen();
const aiSameScene=(x,y)=>Math.abs(x.a-y.a)<.01&&Math.abs(x.b-y.b)<.01;
async function aiMergeJobs(name){   // mã việc mới nằm ở bản dự án trên đĩa: chỉ lấy phần AI, giữ nguyên chỉnh sửa đang mở
  const remote=await directorRequest('/api/project?name='+encodeURIComponent(name));
  if(!P||P.name!==name)return;
  for(const slot of P.slots){const found=remote.slots.find(x=>aiSameScene(x,slot));if(found?.ai)slot.ai=found.ai}
  if(remote.museFlow)P.museFlow=remote.museFlow;
}
function aiWizard(index=sel,whole=false){
  if(!P){status('Tạo hoặc mở dự án trước.');return}
  if(!window.StudioAI||new URL(document.baseURI).origin!==location.origin){aiManual();return}   // bản web đặt ở tên miền khác không điều khiển được canvas: giữ cách cũ
  const name=P.name,here=()=>P&&P.name===name;
  const need=()=>{if(!here())throw Error('Bạn đang mở dự án khác. Mở lại dự án “'+name+'” rồi thử lại.')};
  StudioAI.open({project:name,product:P.product||curProduct(),scenes:whole?P.slots.map((s,i)=>i):[index],
    switchLabel:whole?'Chỉ dựng cảnh đang chọn':'Dựng cả video ('+P.slots.length+' cảnh) thay vì 1 cảnh',
    switchScope:P.slots.length>1?()=>aiWizard(index,!whole):null,
    async beforeStart(){need();if(dirty)await save()},
    async beforeJobs(){if(here()&&dirty)await save()},
    async onJobs(){if(!here())return;await aiMergeJobs(name);buildTL();renderSlot()},
    async apply(scene,output){
      need();await aiMergeJobs(name);
      const i=P.slots.findIndex(s=>aiSameScene(s,scene)),slot=P.slots[i];if(!slot?.ai?.job)throw Error('Không tìm thấy cảnh này trong dự án.');
      const job=await directorRequest('/api/ai/job?id='+slot.ai.job),item=[...(job.outputs||[]),...(slot.ai.outputs||[])].find(o=>o.id===output);
      if(!item?.path)throw Error('Không tìm thấy file trong thư viện.');
      assignSceneSource(slot,item);clearLayerSelection();sel=i},
    async applied(){need();dirty=true;buildTL();renderSlot();seekSel();await save();status('Đã gắn video AI vào cảnh. Bấm Xem thử để dựng lại.')},
    setup(){openStudioSettings('muse')},
    advanced:aiManual});
}
$('#tAI').onclick=()=>aiWizard(sel);
$('#tAI').title='Dựng lại cảnh đang chọn bằng AI (Muse)';
$('#slotEd').addEventListener('click',event=>{if(event.target.closest('#sceneAi'))aiWizard(sel)});
if(location.hash==='#muse'){history.replaceState(null,'',location.pathname+location.search);setTimeout(()=>openStudioSettings('muse'),800)}
