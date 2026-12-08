"use strict";
const projectUi={items:[],trash:[],tab:"projects",filter:"all",filesProject:"",undo:null};
const pmStyle=document.createElement("style");
pmStyle.textContent=
".project-group{display:flex;gap:5px;align-items:center;flex-wrap:nowrap}.project-group+.project-group{padding-left:8px;border-left:1px solid var(--line)}"+
"#selComp{max-width:175px}#selProj{max-width:255px}#pname{max-width:140px}#btnLoad{display:none}"+
".pm-dialog{width:min(1000px,94vw);max-height:86vh;overflow:auto;background:linear-gradient(var(--p),var(--p)),var(--bg);color:var(--fg);border:1px solid var(--line2);border-radius:15px;padding:20px}"+
".pm-dialog::backdrop{background:#0009}.pm-head{display:flex;align-items:center;gap:9px;margin-bottom:12px;flex-wrap:wrap}.pm-head h3{margin:0;flex:1}"+
".pm-list{display:grid;gap:8px;max-height:56vh;overflow:auto}.pm-card{display:flex;gap:10px;align-items:center;background:var(--p3);border:1px solid var(--line);border-radius:10px;padding:12px;flex-wrap:wrap;transition:border-color .15s}"+
".pm-card:hover{border-color:color-mix(in srgb,var(--acc) 55%,var(--line))}.pm-card.current{border-color:var(--acc);box-shadow:0 0 0 1px color-mix(in srgb,var(--acc) 35%,transparent)}"+
".pm-card-info{flex:1;min-width:240px;overflow-wrap:anywhere;cursor:pointer}.pm-card-info strong{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.pm-card-info small{display:block;color:var(--mut);margin-top:4px}"+
".pm-badge{font-size:10.5px;font-weight:600;padding:2px 7px;border-radius:999px;background:color-mix(in srgb,var(--acc) 16%,var(--p));color:var(--acc)}"+
".pm-badge.ok{background:color-mix(in srgb,var(--ok,#22c55e) 18%,var(--p));color:var(--ok,#22c55e)}"+
".pm-filters{display:flex;gap:5px;flex-wrap:wrap;margin:6px 0 4px}.pm-filters button{font-size:11.5px;padding:4px 10px;border-radius:999px}.pm-filters button.on{background:var(--acc);color:#fff;border-color:var(--acc)}"+
".pm-delete{color:var(--bad)}.pm-render-result{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 14px;border-bottom:1px solid var(--line);background:var(--p2);font-size:12px}.pm-render-result[hidden]{display:none}"+
".pm-render-result span{flex:1;min-width:180px;overflow-wrap:anywhere}.pm-sort{display:flex;gap:8px;margin:8px 0;flex-wrap:wrap}.pm-sort input{flex:1;min-width:200px}"+
"@media(max-width:900px){.project-group+.project-group{border:0;padding-left:0}.pm-card-info{min-width:160px}}";
document.head.append(pmStyle);
function pmNode(tag,text){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;return node}
function pmButton(text,action,cls=""){
 const button=pmNode("button",text);button.type="button";button.className=cls;
 button.onclick=async()=>{
  button.disabled=true;
  try{await action()}catch(error){pmMessage(error.message)}
  finally{button.disabled=false}
 };return button;
}
function pmMessage(message){$(filesDialog.open?"#pmFilesMessage":"#pmMessage").textContent=message;status(message)}
async function pmRequest(route,body){
 const response=await fetch(route,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const result=await response.json();if(!response.ok||result.error)throw Error(result.error||"Không thực hiện được thao tác");
 return result;
}
const projectDialog=pmNode("dialog");projectDialog.id="projectManager";projectDialog.className="pm-dialog";
projectDialog.innerHTML='<div class="pm-head"><h3>📂 Quản lý &amp; Mở dự án</h3><small style="color:var(--mut)">Phím tắt: Ctrl+O · Bấm đúp vào dự án để mở nhanh</small><button id="pmClose">Đóng</button></div><div class="row"><button id="pmProjectsTab" class="on">Dự án</button><button id="pmTrashTab">Thùng rác</button><button id="pmNewFromComp" class="pri">+ Tạo từ video đối thủ</button><button id="pmProjectFolder">Mở thư mục dự án</button></div><div class="pm-filters" id="pmFilters"><button type="button" class="on" data-f="all">Tất cả</button><button type="button" data-f="today">Hôm nay</button><button type="button" data-f="week">7 ngày qua</button><button type="button" data-f="rendered">Đã xuất video</button></div><div class="pm-sort"><input id="pmSearch" placeholder="Tìm theo tên dự án hoặc mã đối thủ… (Enter để mở kết quả đầu)" aria-label="Tìm dự án"><select id="pmSort" aria-label="Sắp xếp dự án"><option value="recent">Mở / sửa gần nhất</option><option value="name">Tên A → Z</option><option value="oldest">Cũ nhất trước</option></select><button id="pmRefresh">↻ Làm mới</button></div><div id="pmList" class="pm-list"></div><p id="pmMessage" role="status"></p><button id="pmUndo" hidden>Hoàn tác xóa</button>';
document.body.append(projectDialog);
const filesDialog=pmNode("dialog");filesDialog.id="projectFiles";filesDialog.className="pm-dialog";
filesDialog.innerHTML='<div class="pm-head"><h3 id="pmFilesTitle">Tệp đã xuất</h3><button id="pmFilesClose">Đóng</button></div><div class="row"><button id="pmCurrentFiles">Dự án đang mở</button><button id="pmAllFiles">Tất cả tệp đã xuất</button><button id="pmOutputFolder">Mở thư mục xuất video</button></div><div id="pmFilesList" class="pm-list" style="margin-top:12px"></div><p id="pmFilesMessage" role="status"></p>';
document.body.append(filesDialog);
$("#pmClose").onclick=()=>projectDialog.close();$("#pmFilesClose").onclick=()=>filesDialog.close();
const manageButton=pmButton("📂 Quản lý & Tìm dự án (Ctrl+O)",async()=>{window.closeTopMenus?.();projectDialog.showModal();await refreshProjectManager();$("#pmSearch")?.focus()});
manageButton.title="Tìm, lọc theo thời gian, nhân bản (clone), xóa & khôi phục dự án (Ctrl+O)";
manageButton.id="btnManageProjects";
if($("#psManageSlot"))$("#psManageSlot").append(manageButton); else $("#selProj").before(manageButton);
// Tinh gọn nhãn các nút trên thanh topbar để gọn 1 hàng, dễ nhìn hơn
if($("#btnNew"))$("#btnNew").textContent="+ Mới";
if($("#btnSave"))$("#btnSave").textContent="💾 Lưu";
if($("#btnPrev"))$("#btnPrev").textContent="▶ Xem thử";
if($("#btnFinal"))$("#btnFinal").textContent="⬇ Xuất 1080p";
const filesButton=pmButton("🎞 Lịch sử tệp đã xuất",()=>{window.closeTopMenus?.();showProjectFiles(P?.name||$("#selProj").value)});
filesButton.title="Lịch sử xuất video và mở nhanh thư mục chứa video";
filesButton.id="btnProjectFiles";
if($("#psFilesSlot"))$("#psFilesSlot").append(filesButton); else $("#btnFinal").after(filesButton);
// Nếu đang dùng layout Photoshop mới (#projMenu) thì không gom đè lại #top; chỉ fallback cho layout cũ
if(!$("#projMenu")){
 for(const ids of [["selComp","btnNew"],["btnManageProjects","selProj","btnLoad"],["pname","btnSave"],["btnPrev","btnFinal","btnProjectFiles"]]){
  const group=pmNode("div");group.className="project-group";
  $("#"+ids[0]).before(group);for(const id of ids)group.append($("#"+id));
 }
}
$("#btnNew")?.addEventListener("click",()=>window.closeTopMenus?.());
$("#selProj")?.addEventListener("change",()=>window.closeTopMenus?.());
const resultBar=pmNode("div");resultBar.id="projectRenderResult";resultBar.className="pm-render-result";resultBar.hidden=true;
$("#top").after(resultBar);
function pmDate(value){return new Date(value*1000).toLocaleString("vi-VN",{dateStyle:"short",timeStyle:"short"})}
function pmAgo(value){
 if(!value)return "";
 const diff=Math.max(0,Math.floor(Date.now()/1000-value));
 if(diff<60)return "vừa xong";
 if(diff<3600)return Math.floor(diff/60)+"p trước";
 if(diff<86400)return Math.floor(diff/3600)+"g trước";
 if(diff<7*86400)return Math.floor(diff/86400)+" ngày trước";
 return new Date(value*1000).toLocaleDateString("vi-VN",{day:"2-digit",month:"2-digit"});
}
function enrichProjectSelect(items){
 const selEl=$("#selProj");if(!selEl||!Array.isArray(items))return;
 const cur=P?.name||selEl.value;
 const byName=new Map(items.map(x=>[x.name,x]));
 if(manageButton)manageButton.textContent="📂 Dự án"+(items.length?` (${items.length})`:"");
 const opts=[...items].sort((a,b)=>(b.modified||0)-(a.modified||0)).map(it=>{
  const ago=pmAgo(it.modified);
  const label=`${it.name} · ${ago} (${it.scenes} cảnh${it.renderCount?` · ${it.renderCount} bản`:""})`;
  return new Option(label,it.name);
 });
 if(opts.length){
  selEl.replaceChildren(...opts);
  if(byName.has(cur))selEl.value=cur;
 }
}
function pmSize(value){return (value/1024/1024).toFixed(1)+" MB"}
function fileActions(file){
 const actions=pmNode("div");actions.className="row";
 if(window.__HV_ADS__ && (file.kind==="final"||/_final\.mp4$/i.test(file.name||""))){
  const approve=pmButton("✔ Chốt bản cuối (Lên Ads)",async()=>{
   const r=await pmRequest("/api/render-manifests/approve",{output_file:file.name,project_name:P?.name||""});
   const code=r.manifest?.hvr_code?` · ${r.manifest.hvr_code}`:"";
   approve.textContent="✔ Đã chốt cuối"+code;
   approve.className="ok";
   status(`Đã chốt bản cuối${code} — các bản render nháp cũ của dự án đã được ẩn khỏi Ads Ranking`);
  },"ok");
  approve.title="Đánh dấu đây là bản edit hoàn chỉnh cuối cùng để chấm điểm Ranking src (tự bỏ qua các bản render nháp trước đó)";
  actions.append(approve);
 }
 const view=pmNode("a","Xem video");view.href=file.url;view.target="_blank";view.rel="noopener";
 const download=pmNode("a","Tải file");download.href=file.url;download.download=file.name;
 const open=pmButton("Mở file",()=>pmRequest("/api/project-manager/open",{kind:"render",file:file.name}));
 const folder=pmButton("Mở thư mục",()=>pmRequest("/api/project-manager/open",{kind:"render-folder",file:file.name}));
 actions.append(view,open,folder,download);return actions;
}
function showRenderResult(file,prefix="Tệp xuất gần nhất"){
 resultBar.replaceChildren();
 const label=pmNode("span",prefix+" · "+file.name);label.title=file.name;
 const close=pmButton("Ẩn",()=>{resultBar.hidden=true});
 resultBar.append(label,fileActions(file),close);resultBar.hidden=false;
}
window.addEventListener("studio-render-complete",event=>{
 const {job}=event.detail;
 const name=decodeURIComponent(new URL(job.url,location.href).pathname.split("/").pop());
 showRenderResult({name,url:job.url},"Đã xuất");
 if(projectDialog.open)refreshProjectManager().catch(error=>pmMessage(error.message));
});
async function showProjectFiles(name,all=false){
 if(!name&&!all){pmMessage("Chọn dự án để xem file đã xuất.");return}
 const key=all?"*":name;projectUi.filesProject=key;
 $("#pmFilesTitle").textContent=all?"Tất cả tệp đã xuất":"Tệp đã xuất · "+name;
 $("#pmFilesList").replaceChildren();$("#pmFilesMessage").textContent="Đang tải…";
 if(!filesDialog.open)filesDialog.showModal();
 try{
  const files=await api("/api/project-renders?"+(all?"all=1":"name="+encodeURIComponent(name)));
  if(projectUi.filesProject!==key)return;
  for(const file of files){
   const card=pmNode("div");card.className="pm-card";
   const info=pmNode("div");info.className="pm-card-info";
   info.append(pmNode("strong",file.kind==="final"?"Video hoàn thiện 1080p":"Xem thử"),pmNode("small",file.name),pmNode("small",pmDate(file.modified)+" · "+pmSize(file.size)));
   card.append(info,fileActions(file));$("#pmFilesList").append(card);
  }
  $("#pmFilesMessage").textContent=files.length?files.length+" file, mới nhất ở trên.":"Dự án này chưa có video đã xuất.";
 }catch(error){$("#pmFilesMessage").textContent=error.message}
}
$("#pmAllFiles").onclick=()=>showProjectFiles(null,true);
$("#pmCurrentFiles").onclick=()=>showProjectFiles(P?.name||$("#selProj").value);
$("#pmProjectFolder").onclick=()=>pmRequest("/api/project-manager/open",{kind:"project-folder"}).catch(error=>pmMessage(error.message));
$("#pmOutputFolder").onclick=()=>pmRequest("/api/project-manager/open",{kind:"output-folder"}).catch(error=>{$("#pmFilesMessage").textContent=error.message});
async function refreshProjectManager(){
 [projectUi.items,projectUi.trash]=await Promise.all([api("/api/project-list"),api("/api/project-trash")]);
 projectUi.items=projectUi.items.filter(item=>item.product===curProduct());   // chỉ hiện dự án của sản phẩm đang chọn
 await refreshProjList(P?.name);enrichProjectSelect(projectUi.items);drawProjectList();
}
function drawProjectList(){
 const panel=$("#pmList");panel.replaceChildren();
 const query=$("#pmSearch").value.trim().toLowerCase();
 const source=projectUi.tab==="trash"?projectUi.trash:projectUi.items;
 const now=Date.now()/1000;
 const list=source.filter(item=>{
  if(query&&!item.name.toLowerCase().includes(query)&&!(item.comp||"").toLowerCase().includes(query))return false;
  if(projectUi.tab==="projects"){
   if(projectUi.filter==="today"&&(now-(item.modified||0))>86400)return false;
   if(projectUi.filter==="week"&&(now-(item.modified||0))>7*86400)return false;
   if(projectUi.filter==="rendered"&&!(item.renderCount>0))return false;
  }
  return true;
 });
 const sort=$("#pmSort").value;
 list.sort((a,b)=>sort==="name"?a.name.localeCompare(b.name):sort==="oldest"?(a.modified||a.deleted)-(b.modified||b.deleted):(b.modified||b.deleted)-(a.modified||a.deleted));
 $("#pmProjectsTab").classList.toggle("on",projectUi.tab==="projects");
 $("#pmTrashTab").classList.toggle("on",projectUi.tab==="trash");
 $("#pmFilters").style.display=projectUi.tab==="projects"?"flex":"none";
 for(const item of list){
  const card=pmNode("div");card.className="pm-card"+(P?.name===item.name?" current":"");card.dataset.project=item.name;
  const info=pmNode("div");info.className="pm-card-info";
  const titleEl=pmNode("strong");
  titleEl.append(pmNode("span",item.name));
  if(projectUi.tab==="projects"){
   if(P?.name===item.name)titleEl.append(Object.assign(pmNode("span","Đang mở"),{className:"pm-badge"}));
   if(item.renderCount>0)titleEl.append(Object.assign(pmNode("span",`✔ ${item.renderCount} bản xuất`),{className:"pm-badge ok"}));
  }
  info.append(titleEl);
  if(projectUi.tab==="trash"){
   info.append(pmNode("small","Đã xóa "+pmAgo(item.deleted)+" · "+pmDate(item.deleted)));
   card.append(info,pmButton("Khôi phục",()=>restoreProject(item.token)));
  }else{
   const meta=`🕒 ${pmAgo(item.modified)} (${pmDate(item.modified)}) · ${item.scenes} cảnh · ${Number(item.duration).toFixed(1)}s`+(item.comp?` · mẫu …${item.comp.slice(-6)}`:"");
   info.append(pmNode("small",meta));
   if(!item.valid)info.append(pmNode("small","File dự án không đọc được"));
   info.ondblclick=()=>{if(item.valid)openManagedProject(item.name).catch(e=>pmMessage(e.message))};
   const open=pmButton(P?.name===item.name?"Mở lại":"Mở",()=>openManagedProject(item.name),P?.name===item.name?"":"pri");
   open.disabled=!item.valid;
   const cloneBtn=pmButton("📋 Nhân bản",()=>cloneManagedProject(item));
   cloneBtn.disabled=!item.valid;
   card.append(info,open,cloneBtn,pmButton("Tệp ("+item.renderCount+")",()=>showProjectFiles(item.name)),
      pmButton("Xóa",()=>deleteManagedProject(item),"pm-delete"));
  }
  panel.append(card);
 }
 if(!list.length)panel.append(pmNode("p",projectUi.tab==="trash"?"Thùng rác trống.":"Không có dự án phù hợp."));
}
async function cloneManagedProject(item){
 const suggest=item.name.replace(/_v(\d+)$/,"")+"_v"+((+((item.name.match(/_v(\d+)$/)||[])[1]||1))+1);
 const newName=prompt(`Nhân bản dự án “${item.name}” sang tên mới:`,suggest);
 if(!newName||!newName.trim())return;
 const res=await pmRequest("/api/project-manager/clone",{source:item.name,target:newName.trim()});
 await refreshProjectManager();
 pmMessage(`✔ Đã nhân bản sang “${res.name}” — đang mở…`);
 await openManagedProject(res.name);
}
async function openManagedProject(name){
 if(P&&dirty)await save();
 const project=await api("/api/project?name="+encodeURIComponent(name));
 if(project.error||!project.slots)throw Error(project.error||"Không đọc được dự án");
 setPlaying(false);P=project;afterLoad();
 const url=new URL(location);url.searchParams.set("project",name);history.replaceState(null,"",url);
 projectDialog.close();
}
function clearDeletedProject(){
 ++projectLoadToken;resultBar.hidden=true;
 setPlaying(false);P=null;dirty=false;fullPrev=lastPrev=null;scenePrev=null;
 selectedLayerIds.clear();selectedLayerId=null;selLayer=-1;selText=-1;mode="";
 document.body.classList.remove("mode-layer","mode-text","mode-crop","mode-fx");
 for(const id of ["tl","lanes","slotEd","lines","stage","info"])$("#"+id).replaceChildren();
 $("#pname").value="";vm.removeAttribute("src");vm.load();$("#capm").textContent="Tạo hoặc mở dự án";
 histReset();
 const url=new URL(location);url.searchParams.delete("project");history.replaceState(null,"",url);
}
async function deleteManagedProject(item){
 if(!confirm("Chuyển dự án “"+item.name+"” vào thùng rác? Bạn có thể khôi phục sau."))return;
 const result=await pmRequest("/api/project-manager/delete",{name:item.name,revision:item.revision});
 if(P?.name===item.name)clearDeletedProject();
 projectUi.undo=result;$("#pmUndo").hidden=false;
 await refreshProjectManager();pmMessage("Đã chuyển "+item.name+" vào thùng rác.");
}
async function restoreProject(token){
 const result=await pmRequest("/api/project-manager/restore",{token});
 projectUi.tab="projects";projectUi.undo=null;$("#pmUndo").hidden=true;
 await refreshProjectManager();await refreshProjList(result.name);pmMessage("Đã khôi phục "+result.name+".");
}
$("#pmUndo").onclick=()=>{if(projectUi.undo)restoreProject(projectUi.undo.token).catch(error=>pmMessage(error.message))};
$("#pmProjectsTab").onclick=()=>{projectUi.tab="projects";drawProjectList()};
$("#pmTrashTab").onclick=()=>{projectUi.tab="trash";drawProjectList()};
$("#pmSearch").oninput=drawProjectList;$("#pmSort").onchange=drawProjectList;
$("#pmSearch").addEventListener("keydown",e=>{if(e.key==="Enter"){const first=$("#pmList .pm-card[data-project]");if(first)openManagedProject(first.dataset.project).catch(err=>pmMessage(err.message))}});
$("#pmFilters").addEventListener("click",e=>{const b=e.target.closest("button[data-f]");if(!b)return;projectUi.filter=b.dataset.f;document.querySelectorAll("#pmFilters button").forEach(x=>x.classList.toggle("on",x===b));drawProjectList()});
$("#pmNewFromComp").onclick=()=>{projectDialog.close();$("#btnNew")?.click()};
$("#pmRefresh").onclick=()=>refreshProjectManager().catch(error=>pmMessage(error.message));
// Chọn dự án trên dropdown #selProj là mở luôn (không cần bấm thêm nút Mở)
$("#selProj").onchange=()=>{const name=$("#selProj").value;if(name&&name!==P?.name)openManagedProject(name).catch(error=>pmMessage(error.message))};
// Phím tắt Ctrl+O mở nhanh hộp quản lý & tìm dự án
document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&e.key.toLowerCase()==="o"){e.preventDefault();manageButton.click()}});
const previousProjectAfterLoad=afterLoad;
let projectLoadToken=0;
afterLoad=function(){
 previousProjectAfterLoad();
 const token=++projectLoadToken;
 resultBar.hidden=true;
 api("/api/project-list").then(items=>{
  if(token!==projectLoadToken||!P)return;
  projectUi.items=items.filter(item=>item.product===curProduct());
  enrichProjectSelect(projectUi.items);
  const current=items.find(item=>item.name===P.name);
  if(current?.latestRender)showRenderResult(current.latestRender);
 }).catch(()=>{});
};
// Tự tải danh sách có thời gian ngay cả khi chưa mở dự án nào
setTimeout(()=>{api("/api/project-list").then(items=>{projectUi.items=items.filter(item=>item.product===curProduct());enrichProjectSelect(projectUi.items)}).catch(()=>{})},700);
$("#btnLoad").onclick=()=>{const name=$("#selProj").value;if(name)openManagedProject(name).catch(error=>pmMessage(error.message))};
