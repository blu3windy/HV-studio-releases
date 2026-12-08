"use strict";
// Keep the existing scene/job/output actions; expose them as a production workspace.
const directorStyle=document.createElement("style");
directorStyle.textContent=`
.ws-bottom{margin-top:auto;width:100%;display:grid;gap:4px;justify-items:center}.ws-bottom .ws-history{margin-top:0;padding-top:4px;width:100%;justify-content:center}
#tools #tAI{height:64px;background:color-mix(in srgb,var(--acc) 13%,var(--p));border-color:color-mix(in srgb,var(--acc) 35%,var(--line));color:var(--acc)}#tools #tAI span{font-size:10px;line-height:1.2;max-width:48px;white-space:normal;text-align:center}#tools #tAI b{font-size:23px}
#tSettings span{font-size:10px}#aiModal{padding:24px;align-items:flex-start}#aiModal .aibox{width:min(1120px,100%);padding:0;overflow:hidden;background:linear-gradient(var(--p),var(--p)),var(--bg)}
.director-head{display:flex;gap:12px;align-items:center;padding:23px 26px;border-bottom:1px solid var(--line);background:var(--p3)}.director-head>div{flex:1}.director-head small{font-size:10px;letter-spacing:.13em;color:var(--acc)}.director-head h2{margin:4px 0;font-size:23px}.director-head p{margin:0;color:var(--mut)}.director-head #aiClose{align-self:flex-start}
.director-layout{display:grid;grid-template-columns:minmax(280px,.9fr) minmax(320px,1.1fr)}.director-layout>section{padding:23px 26px}.director-reference{border-right:1px solid var(--line);background:color-mix(in srgb,var(--p3) 50%,transparent)}.director-section-title{display:flex;justify-content:space-between;gap:10px;align-items:center;margin-bottom:18px}.director-section-title>b{font-size:14px}.director-layout label[for]{display:block;margin-bottom:8px;font-size:12px;font-weight:600}
#aiSceneSelect{width:100%;margin-bottom:14px}#aiFrames{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;min-height:80px}#aiFrames img{height:auto;width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:8px;background:var(--p3)}.director-muted{color:var(--mut);font-size:12px;line-height:1.6}.director-original{border-top:1px solid var(--line);padding-top:13px;margin-top:15px}.director-original .row{align-items:flex-start;margin-top:10px}.director-original .comp-txt{font-size:12px}
.director-scopes{display:flex;gap:6px;background:var(--p3);padding:5px;border-radius:10px;border:1px solid var(--line)}.director-scopes label{flex:1;padding:9px 8px;border-radius:7px;font-size:12px;cursor:pointer;display:flex;align-items:center;gap:6px}.director-scopes label:has(input:checked){background:var(--p2);color:var(--fg);box-shadow:0 1px 5px #0002}.director-scopes input{accent-color:var(--acc);margin:0}#aiNotes{width:100%;resize:vertical;min-height:122px;line-height:1.6;padding:12px}.director-suggestions{display:flex;flex-wrap:wrap;gap:5px;margin:8px 0 17px}.director-suggestions button{font-size:11px;padding:5px 9px;border-radius:20px}.director-primary{width:100%;padding:12px;font-weight:600}.director-job{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:12px;border:1px solid var(--line);border-radius:9px;background:var(--p3);font-size:12px;min-height:44px}.director-job:empty{display:none}
.director-results{border-top:1px solid var(--line);padding:23px 26px}.director-results>details{border-top:1px solid var(--line);margin-top:15px;padding-top:13px}.director-results #aiOut .row{gap:12px;align-items:stretch}.director-results #aiOut img{max-width:100%;object-fit:contain}.director-results #aiOut .row>div{background:var(--p3);padding:10px;border:1px solid var(--line);border-radius:10px}.director-results summary{cursor:pointer;font-size:12px;color:var(--mut)}.director-manual input[type=file]{max-width:100%}
#studioSettings{width:min(790px,94vw);max-height:88vh;padding:0;border:1px solid var(--line2);border-radius:16px;background:linear-gradient(var(--p),var(--p)),var(--bg);color:var(--fg);box-shadow:var(--shadow)}#studioSettings::backdrop{background:#0009;backdrop-filter:blur(5px)}.settings-head{padding:20px 24px;display:flex;align-items:center;gap:12px;border-bottom:1px solid var(--line)}.settings-head h2{margin:0;flex:1;font-size:20px}.settings-nav{display:flex;gap:5px;padding:12px 24px;border-bottom:1px solid var(--line);background:var(--p3)}.settings-nav button{flex:1;border-color:transparent}.settings-nav button.on{background:color-mix(in srgb,var(--acc) 17%,var(--p));border-color:var(--acc);color:var(--fg)}.settings-panel{padding:22px 24px}.settings-panel[hidden]{display:none}.settings-panel h3{margin:0 0 9px;font-size:15px}.settings-panel p{color:var(--mut);font-size:12px;line-height:1.6}.settings-panel label{font-size:12px;display:grid;gap:7px}.settings-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.settings-grid input{width:100%;min-width:0}.settings-divider{border:0;border-top:1px solid var(--line);margin:22px 0}.settings-actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:14px}.settings-checks{display:grid;gap:8px;margin-top:14px}.settings-check{padding:10px 12px;border:1px solid var(--line);border-radius:8px;display:flex;gap:9px;background:var(--p3)}.settings-check strong{font-size:12px}.settings-check small{display:block;color:var(--mut);margin-top:4px;overflow-wrap:anywhere}.settings-check .check-ok{color:var(--ok)}.settings-check .check-wait{color:var(--warn)}#museSettingsMessage{font-size:12px;margin-top:12px;min-height:18px;overflow-wrap:anywhere}.muse-endpoint{padding:10px 12px;background:var(--p3);border-radius:8px;color:var(--mut);font-size:12px;overflow-wrap:anywhere}.settings-panel details{margin-top:15px}.settings-panel summary{cursor:pointer;font-size:12px}.settings-panel #selTheme{margin-top:10px;width:100%;max-width:310px}
@media(max-width:760px){#aiModal{padding:10px}.director-layout{grid-template-columns:1fr}.director-reference{border-right:0;border-bottom:1px solid var(--line)}.director-head{padding:17px;flex-wrap:wrap}.director-head h2{font-size:20px}.director-head #museBadge{font-size:10px}.director-layout>section,.director-results{padding:18px}.settings-grid{grid-template-columns:1fr}.settings-nav{padding:10px}.settings-panel{padding:18px}#aiFrames{max-width:390px}}
`;
document.head.append(directorStyle);

const settingsDialog=document.createElement("dialog");settingsDialog.id="studioSettings";
settingsDialog.setAttribute("aria-labelledby","settingsTitle");
settingsDialog.innerHTML=`<header class="settings-head"><h2 id="settingsTitle">⚙ Cài đặt</h2><button id="settingsClose" aria-label="Đóng cài đặt">✕</button></header>
<nav class="settings-nav" aria-label="Nhóm cài đặt"><button type="button" data-settings-tab="appearance">Giao diện</button><button type="button" data-settings-tab="files">Tệp đã xuất</button><button type="button" data-settings-tab="muse">Muse</button></nav>
<section class="settings-panel" data-settings-panel="appearance"><h3>Giao diện</h3><div id="settingsThemeLabel" hidden></div></section>
<section class="settings-panel" data-settings-panel="files" hidden><h3>Video đã xuất</h3><div class="settings-actions" id="settingsExportActions"></div></section>
<section class="settings-panel" data-settings-panel="muse" hidden>
<h3>🌐 Trình duyệt Muse trực tiếp (Proxy US + IP Guard · không cần Extension)</h3>
<p>HV Studio mở 1 cửa sổ Chrome độc lập riêng (<code>data/muse_browser</code>) tách hoàn toàn khỏi các profile IP Việt Nam, bắt buộc đi qua Proxy và kiểm tra IP trước khi chạy.</p>
<form id="museBrowserForm">
  <div class="settings-grid">
    <label style="grid-column:1/-1">Proxy cho Muse (<code>host:port:user:pass</code> hoặc <code>http://user:pass@host:port</code>)
      <input id="mbProxy" placeholder="Để trống nếu giữ nguyên proxy đã lưu" autocomplete="off">
      <small id="mbProxySaved" style="color:var(--mut)"></small>
    </label>
    <label>Quốc gia IP cho phép (IP Guard)<input id="mbCountries" value="US" placeholder="US" autocomplete="off"></label>
    <label>Đường dẫn Chrome (để trống = tự tìm)<input id="mbChromePath" placeholder="Tự nhận chrome.exe trên máy" autocomplete="off"></label>
  </div>
  <div class="settings-actions" style="margin-top:10px">
    <label style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="mbRequireProxy" checked> Bắt buộc có Proxy (cấm mở trần)</label>
    <label style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="mbBlockHostIp" checked> Chặn nếu trùng IP thật của máy</label>
  </div>
  <div class="settings-actions">
    <button type="submit" class="pri">💾 Lưu cấu hình Proxy</button>
    <button type="button" id="mbCheckIp">🛡 Kiểm tra IP Proxy</button>
    <button type="button" id="mbLaunch" class="pri">🚀 Mở Chrome Muse (Proxy US)</button>
  </div>
</form>
<div id="mbStatus" class="settings-checks" role="status" aria-live="polite"></div>
<details style="margin-top:18px"><summary>Kết nối nâng cao (Tailscale / máy Muse từ xa)</summary>
<h3 style="margin-top:12px">Kết nối với Muse</h3><p>Kiểm tra máy Muse và lần kết nối được xác thực gần nhất.</p><button id="checkMuseConnection" type="button">Kiểm tra kết nối với Muse</button><div id="museChecks" class="settings-checks" role="status" aria-live="polite"></div><p id="museEndpoint" class="muse-endpoint"></p>
<hr class="settings-divider"><h3>Tài khoản &amp; thiết bị Muse</h3><p>Lưu tên/email để nhận biết tài khoản đang dùng. Đăng nhập tài khoản được thực hiện bên Muse.</p>
<form id="museAccountForm"><div class="settings-grid"><label>Tên tài khoản<input id="museAccountLabel" maxlength="160" placeholder="Muse sản xuất chính" autocomplete="off"></label><label>Email tài khoản Muse<input id="museAccountEmail" type="email" maxlength="160" placeholder="Email đang dùng trên Muse" autocomplete="off"></label><label>Tên thiết bị Tailscale<input id="museDeviceName" required pattern="[A-Za-z0-9][A-Za-z0-9-]{0,62}" placeholder="muse" autocomplete="off"></label><label>IP thiết bị Muse<input id="museDeviceIP" required placeholder="100.x.x.x" autocomplete="off"></label></div><div class="settings-actions"><button type="submit">Lưu cấu hình Muse</button><button id="museFindDevice" type="button">Tìm thiết bị Muse</button></div></form>
<details><summary>Mã ghép nối &amp; thông tin kết nối</summary><p>Đặt địa chỉ Studio và mã ghép nối này ở máy Muse để Muse nhận việc và gửi file về.</p><div class="settings-actions"><button id="museCopyAddress" type="button">Chép địa chỉ Studio</button><button id="museCopyToken" type="button">Chép mã ghép nối</button><button id="museRotateToken" type="button">Đổi mã ghép nối</button></div></details><div id="museSettingsMessage" role="status" aria-live="polite"></div><div id="museBody" hidden></div>
</details></section>`;
document.body.append(settingsDialog);
$("#settingsThemeLabel").append($("#selTheme"));
$("#settingsExportActions").append($("#btnProjectFiles"));
const settingsAllFiles=wsButton("Tất cả tệp đã xuất","Xem file xuất của mọi dự án",()=>{settingsDialog.close();showProjectFiles(null,true)});
$("#settingsExportActions").append(settingsAllFiles);
$("#btnProjectFiles").onclick=()=>{settingsDialog.close();showProjectFiles(P?.name||$("#selProj").value)};
const settingsButton=wsButton("","Cài đặt Studio",()=>openStudioSettings("appearance"));settingsButton.id="tSettings";settingsButton.className="tb";settingsButton.setAttribute("aria-label","Cài đặt Studio");settingsButton.append(wsNode("b","","⚙"),wsNode("span","","Cài đặt"));$(".ws-bottom").prepend(settingsButton);
let directorConnection=null,settingsLoaded=false,settingsReturnFocus=null;
function settingsMessage(text,error=false){const el=$("#museSettingsMessage");el.textContent=text;el.style.color=error?"var(--bad)":"var(--mut)"}
function selectSettingsTab(tab){
 document.querySelectorAll("[data-settings-tab]").forEach(b=>{const on=b.dataset.settingsTab===tab;b.classList.toggle("on",on);b.setAttribute("aria-pressed",String(on))});
 document.querySelectorAll("[data-settings-panel]").forEach(p=>p.hidden=p.dataset.settingsPanel!==tab);
 if(tab==="muse"){(window.loadMuseBrowserStatus||loadMuseBrowserStatus)().catch(()=>{});if(!settingsLoaded)loadDirectorConnection({fill:true}).catch(e=>settingsMessage(e.message,true));}
}
function openStudioSettings(tab="appearance"){
 if(tab==="files")tab="folders";
 settingsReturnFocus=document.activeElement;
 selectSettingsTab(tab);if(!settingsDialog.open)settingsDialog.showModal();
 $("[data-settings-tab='"+tab+"']").focus();
}
document.querySelectorAll("[data-settings-tab]").forEach(b=>b.onclick=()=>selectSettingsTab(b.dataset.settingsTab));
$("#settingsClose").onclick=()=>settingsDialog.close();settingsDialog.addEventListener("close",()=>{if(settingsReturnFocus?.isConnected)settingsReturnFocus.focus()});
selectSettingsTab("appearance");

async function directorRequest(route,body){const r=await fetch(route,body===undefined?{cache:"no-store"}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});const value=await r.json();if(!r.ok||value.error){const err=Error(value.error||"Không kết nối được Studio");err.status=r.status;err.code=value.code||"";err.needs_key=!!value.needs_key;throw err}return value}
function paintDirectorConnection(s){
 directorConnection=s;const peer=s.muse||{},badge=$("#museBadge");
 const label=!s.listening?"Cổng Muse chưa mở":!peer.online?"Muse offline":s.last_authenticated_request?"Muse đã kết nối":"Muse online · chưa xác thực";
 badge.textContent=label;badge.style.background="color-mix(in srgb,var("+(s.listening&&peer.online&&s.last_authenticated_request?"--ok":"--warn")+") 20%,transparent)";
 const checks=s.checks||[{label:"Cổng Studio",ok:!!s.listening,detail:s.url||s.error||"Chưa mở cổng"},{label:"Máy Muse",ok:!!peer.online,detail:peer.ip||"Chưa thấy thiết bị"},{label:"Lần xác thực gần nhất",ok:!!s.last_authenticated_request,detail:s.last_authenticated_request||"Muse chưa gửi yêu cầu đúng mã trong lần chạy này"}];
 $("#museChecks").replaceChildren(...checks.map(c=>{const row=wsNode("div","settings-check"),icon=wsNode("span",c.ok?"check-ok":"check-wait",c.ok?"✓":"○"),copy=wsNode("div");copy.append(wsNode("strong","",c.label),wsNode("small","",c.detail));row.append(icon,copy);return row}));
 $("#museEndpoint").textContent=s.url?"Studio nhận kết quả tại "+s.url:"Chưa có địa chỉ kết nối của Studio.";
}
async function loadDirectorConnection({check=false,fill=false}={}){
 const s=await directorRequest(check?"/api/agent/check":"/api/agent/status",check?{}:undefined);paintDirectorConnection(s);
 if(fill){const profile=s.profile||{};$("#museAccountLabel").value=profile.account_label||"";$("#museAccountEmail").value=profile.account_email||"";$("#museDeviceName").value=profile.device_name||"muse";$("#museDeviceIP").value=(s.allowed_ips||[]).join(", ");settingsLoaded=true}
 return s;
}
// Existing editor code calls this when opening the director.
museLoad=async()=>{try{await loadDirectorConnection()}catch(e){$("#museBadge").textContent="Không tải được kết nối Muse"}};
$("#checkMuseConnection").onclick=async()=>{const button=$("#checkMuseConnection");button.disabled=true;button.textContent="Đang kiểm tra…";try{const s=await loadDirectorConnection({check:true});settingsMessage(s.ready?"Studio đã nhận kết nối xác thực từ Muse. Có thể giao việc.":"Đã kiểm tra. Xem mục chưa hoàn tất ở trên; máy online chưa có nghĩa là Muse đã nhận việc.")}catch(e){settingsMessage(e.message,true)}finally{button.disabled=false;button.textContent="Kiểm tra kết nối với Muse"}};
$("#museAccountForm").onsubmit=async event=>{event.preventDefault();const button=event.currentTarget.querySelector("button[type=submit]");button.disabled=true;try{const s=await directorRequest("/api/agent/config",{account_label:$("#museAccountLabel").value,account_email:$("#museAccountEmail").value,device_name:$("#museDeviceName").value,allowed_ips:$("#museDeviceIP").value.split(",").map(v=>v.trim()).filter(Boolean)});paintDirectorConnection(s);settingsMessage("Đã lưu hồ sơ tài khoản và thiết bị Muse.")}catch(e){settingsMessage(e.message,true)}finally{button.disabled=false}};
$("#museFindDevice").onclick=async()=>{try{const s=await directorRequest("/api/agent/detect",{});paintDirectorConnection(s);$("#museDeviceIP").value=(s.allowed_ips||[]).join(", ");settingsMessage("Đã tìm và chọn IP của thiết bị Muse.")}catch(e){settingsMessage(e.message,true)}};
async function directorCopy(text){if(!text)throw Error("Chưa có thông tin để chép");await navigator.clipboard.writeText(text)}
$("#museCopyAddress").onclick=async()=>{try{const s=await loadDirectorConnection();await directorCopy(s.url);settingsMessage("Đã chép địa chỉ Studio.")}catch(e){settingsMessage(e.message,true)}};
$("#museCopyToken").onclick=async()=>{try{const s=await loadDirectorConnection();await directorCopy(s.token);settingsMessage("Đã chép mã ghép nối. Dán mã ở cấu hình phía Muse.")}catch(e){settingsMessage(e.message,true)}};
$("#museRotateToken").onclick=async()=>{if(!confirm("Đổi mã ghép nối? Sau đó cần nhập mã mới ở máy Muse."))return;try{paintDirectorConnection(await directorRequest("/api/agent/rotate",{}));settingsMessage("Đã đổi mã. Chép mã mới sang Muse trước khi giao việc tiếp.")}catch(e){settingsMessage(e.message,true)}};
$("#aiConnection").onclick=()=>openStudioSettings("muse");

/* ---------- Trình duyệt Muse trực tiếp (Proxy US + IP Guard) ---------- */
function paintMuseBrowser(st){
 const box=$("#mbStatus");if(!box||!st)return;
 const cfg=st.config||{},ip=st.ip||{},sess=st.session||{};
 $("#mbProxySaved").textContent=cfg.has_proxy?("Đang lưu: "+cfg.proxy_masked+" · Profile độc lập: "+cfg.profile_dir):"Chưa nhập Proxy (nút mở Chrome Muse đang khóa an toàn).";
 if($("#mbCountries")&&!$("#mbCountries").matches(":focus"))$("#mbCountries").value=(cfg.allowed_countries||["US"]).join(", ");
 if($("#mbChromePath")&&!$("#mbChromePath").matches(":focus")&&cfg.chrome_path)$("#mbChromePath").placeholder=cfg.chrome_path;
 if($("#mbRequireProxy"))$("#mbRequireProxy").checked=cfg.require_proxy!==false;
 if($("#mbBlockHostIp"))$("#mbBlockHostIp").checked=cfg.block_host_ip!==false;
 const rows=[
  {label:"Proxy & IP Guard",ok:!!ip.ok,detail:ip.ok?`✔ IP ${ip.ip} (${ip.country}${ip.country_name?" · "+ip.country_name:""}) — khác IP máy`:(ip.error||"Bấm 'Kiểm tra IP Proxy' để xác nhận trước khi mở")},
  {label:"Chrome Muse độc lập",ok:!!st.chrome_running,detail:st.chrome_running?`Đang chạy (cổng CDP ${cfg.cdp_port}, ${st.muse_tabs||0} tab muse.ai)`:"Chưa mở — bấm 'Mở Chrome Muse (Proxy US)'"},
  {label:"Phiên đăng nhập muse.ai",ok:!!sess.signedIn,detail:sess.signedIn?"Đã đăng nhập muse.ai · Sẵn sàng dựng cảnh & chạy Canvas":(st.chrome_running?"Mở tab muse.ai trong cửa sổ Chrome Muse và đăng nhập 1 lần":"Sẽ kiểm tra sau khi mở Chrome Muse")},
 ];
 box.replaceChildren(...rows.map(c=>{const row=wsNode("div","settings-check"),icon=wsNode("span",c.ok?"check-ok":"check-wait",c.ok?"✓":"○"),copy=wsNode("div");copy.append(wsNode("strong","",c.label),wsNode("small","",c.detail));row.append(icon,copy);return row}));
}
async function loadMuseBrowserStatus(checkIp=false){
 const st=await directorRequest("/api/muse/browser/status"+(checkIp?"?check_ip=1":""));
 paintMuseBrowser(st);return st;
}
$("#museBrowserForm").onsubmit=async ev=>{
 ev.preventDefault();
 const patch={allowed_countries:$("#mbCountries").value,require_proxy:$("#mbRequireProxy").checked,block_host_ip:$("#mbBlockHostIp").checked};
 const p=$("#mbProxy").value.trim();if(p)patch.proxy=p;
 const cp=$("#mbChromePath").value.trim();if(cp)patch.chrome_path=cp;
 try{
  await directorRequest("/api/muse/browser/config",patch);
  $("#mbProxy").value="";
  await loadMuseBrowserStatus(true);
 }catch(e){alert("Lỗi lưu cấu hình Proxy: "+e.message)}
};
$("#mbCheckIp").onclick=async()=>{
 const b=$("#mbCheckIp");b.disabled=true;b.textContent="⏳ Đang kiểm tra IP…";
 try{await loadMuseBrowserStatus(true)}catch(e){alert(e.message)}
 finally{b.disabled=false;b.textContent="🛡 Kiểm tra IP Proxy"}
};
$("#mbLaunch").onclick=async()=>{
 const b=$("#mbLaunch");b.disabled=true;b.textContent="⏳ Đang kiểm tra IP & mở Chrome Muse…";
 try{
  const r=await directorRequest("/api/muse/browser/launch",{});
  await loadMuseBrowserStatus(false);
  status(`✔ Đã mở Chrome Muse (IP ${r.ip?.ip||""} · ${r.ip?.country||""})`);
 }catch(e){alert("Không mở được Chrome Muse:\n"+e.message)}
 finally{b.disabled=false;b.textContent="🚀 Mở Chrome Muse (Proxy US)"}
};

const directorDrafts=new Map();
const directorNotes=a=>/^Batch \S+; scene \d+\/\d+; unit /.test(a?.notes||"")?"":a?.notes||"";
const directorKey=()=>P?P.name+":"+sel:"";
const directorWhole=()=>document.querySelector('input[name="aiScope"]:checked')?.value==="video";
function paintDirectorScene(){
 if(!P)return;const s=P.slots[sel],batch=P.museFlow;
 $("#aiSceneSelect").replaceChildren(...P.slots.map((slot,i)=>new Option("Cảnh "+(i+1)+" · "+fmt(slot.a)+"–"+fmt(slot.b)+"s",i)));
 $("#aiSceneSelect").value=sel;
 $("#aiProduct").textContent=$("#selProduct").selectedOptions[0]?.textContent||"";
 $("#aiSceneSummary").textContent=s.analysis?.visual||"Xem các khung hình để định hướng bố cục, người dẫn và chuyển động của cảnh.";
 $("#aiScopeHelp").textContent=directorWhole()?(batch?.masterJob?`Flow ${P.slots.length} cảnh đã sẵn sàng. Sao chép yêu cầu để Muse xử lý cùng bộ tham chiếu.`:"Video này chưa có flow tổng. Chuyển sang Cảnh đang chọn để giao từng cảnh."):"Giao Muse tạo lại cảnh đang chọn theo video mẫu và yêu cầu của bạn.";
 const a=s.ai,n=(a?.outputs||[]).length;
 $("#aiResultCount").textContent=n?`${n} file · cảnh ${sel+1}`:`Cảnh ${sel+1}`;
 $("#aiEmpty").hidden=!!n;
 $("#aiEmpty").textContent=a?.job?"Chưa nhận được file cho cảnh này. Muse trả kết quả xong, bạn chọn Làm cảnh nền hoặc Thêm lớp.":"Chưa có file. Tạo yêu cầu rồi dán lệnh cho Muse để bắt đầu.";
 const button=$("#aiAsk");button.disabled=directorWhole()&&!batch?.masterJob;
 const changed=a?.job&&$("#aiNotes").value.trim()!==directorNotes(a).trim();
 button.textContent=directorWhole()?"Sao chép yêu cầu quy trình cả video":changed?"Tạo yêu cầu với chỉ đạo mới":a?.job&&!a.finished?"Sao chép yêu cầu tiếp tục với Muse":"Tạo yêu cầu & chép lệnh Muse";
 $("#aiNotes").disabled=directorWhole();document.querySelectorAll("[data-ai-note]").forEach(b=>b.disabled=directorWhole());
 if(!directorWhole()&&a?.job){
  const state=$("#aiState");state.replaceChildren(wsNode("span","",a.finished?(n?`Đã có ${n} file từ Muse`:'Muse đã trả kế hoạch · chưa có file media'):(n?`Đã nhận ${n} file · Muse chưa báo hoàn tất`:"Đã tạo yêu cầu · đang chờ Muse")));
  const copy=wsButton("Sao chép yêu cầu","Sao chép yêu cầu tiếp tục job của cảnh",()=>copyDirectorJob(a.job));state.append(copy);
 }else if(directorWhole())$("#aiState").textContent=batch?.masterJob?"Quy trình đã được chuẩn bị. File của từng cảnh sẽ về đúng cảnh trong Studio.":"Chưa có flow tổng cho video này.";
}
async function copyDirectorJob(job){try{await directorCopy(`${MUSE_CMD} (job ${job})`);status("Đã chép lệnh – dán sang Muse để bắt đầu");$("#aiState").textContent="Đã chép lệnh. Dán sang Muse để bắt đầu hoặc tiếp tục yêu cầu."}catch(e){$("#aiState").textContent="Không chép được lệnh: "+e.message}}
const originalAiShow=aiShow;
aiShow=function(){if(!P)return;originalAiShow();$("#aiOut").querySelectorAll("[data-ob]").forEach(b=>{if(b.textContent!=="Đang làm nền")b.textContent="Dùng làm cảnh nền"});$("#aiOut").querySelectorAll("[data-ol]").forEach(b=>b.textContent="Thêm lớp");paintDirectorScene()};
const originalAiOpen=aiOpen;
aiOpen=function(){if(!P){status("Tạo hoặc mở dự án trước khi dùng AI Đạo diễn.");return}originalAiOpen();$("#aiNotes").value=directorDrafts.has(directorKey())?directorDrafts.get(directorKey()):directorNotes(P.slots[sel].ai);paintDirectorScene();$("#aiSceneSelect").focus()};
$("#tAI").onclick=aiOpen;
$("#aiSceneSelect").onchange=event=>{directorDrafts.set(directorKey(),$("#aiNotes").value);clearLayerSelection();sel=Number(event.target.value);seekSel();aiOpen()};
$("#aiNotes").oninput=()=>{directorDrafts.set(directorKey(),$("#aiNotes").value);const a=P?.slots[sel]?.ai;$("#aiAsk").textContent=a?.job&&$("#aiNotes").value.trim()!==directorNotes(a).trim()?"Tạo yêu cầu với chỉ đạo mới":a?.job&&!a.finished?"Sao chép yêu cầu tiếp tục với Muse":"Tạo yêu cầu & chép lệnh Muse"};
document.querySelectorAll('[name="aiScope"]').forEach(input=>input.onchange=()=>{originalAiShow();paintDirectorScene()});
document.querySelectorAll("[data-ai-note]").forEach(b=>b.onclick=()=>{const input=$("#aiNotes");input.value=[input.value.trim(),b.dataset.aiNote].filter(Boolean).join("\n");input.oninput();input.focus()});
const originalAiAsk=$("#aiAsk").onclick;
$("#aiAsk").onclick=async()=>{if(!P)return;if(directorWhole()){if(P.museFlow?.masterJob)await copyDirectorJob(P.museFlow.masterJob);return}const a=P.slots[sel].ai;if(a?.job&&!a.finished&&$("#aiNotes").value.trim()===directorNotes(a).trim()){await copyDirectorJob(a.job);return}const button=$("#aiAsk");button.disabled=true;try{await originalAiAsk();if(P.slots[sel].ai?.job)await save();paintDirectorScene()}catch(e){$("#aiState").textContent="Không tạo được yêu cầu: "+e.message}finally{button.disabled=false}};
function closeDirector(){$("#aiModal").classList.remove("on");$("#tAI").focus()}
$("#aiClose").onclick=closeDirector;$("#aiModal").addEventListener("click",e=>{if(e.target===$("#aiModal"))closeDirector()});
$("#aiModal").setAttribute("role","dialog");$("#aiModal").setAttribute("aria-modal","true");$("#aiModal").setAttribute("aria-label","AI Đạo diễn");
document.addEventListener("keydown",event=>{if(event.key==="Escape"&&!settingsDialog.open&&$("#aiModal").classList.contains("on")){event.preventDefault();closeDirector()}});
document.addEventListener("keydown",event=>{if(event.key!=="Tab"||settingsDialog.open||!$("#aiModal").classList.contains("on"))return;const controls=[...$("#aiModal").querySelectorAll('button:not(:disabled),select:not(:disabled),textarea:not(:disabled),input:not(:disabled),summary,[tabindex="0"]')].filter(el=>el.getClientRects().length);const first=controls[0],last=controls.at(-1);if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus()}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus()}});
