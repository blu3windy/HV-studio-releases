"use strict";
const projectUi={items:[],trash:[],tab:"projects",filesProject:"",undo:null};
const pmStyle=document.createElement("style");
pmStyle.textContent=
".project-group{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.project-group+.project-group{padding-left:10px;border-left:1px solid var(--line)}"+
"#selComp{max-width:210px}#selProj{max-width:220px}#pname{max-width:165px}"+
".pm-dialog{width:min(1000px,94vw);max-height:86vh;overflow:auto;background:linear-gradient(var(--p),var(--p)),var(--bg);color:var(--fg);border:1px solid var(--line2);border-radius:15px;padding:20px}"+
".pm-dialog::backdrop{background:#0009}.pm-head{display:flex;align-items:center;gap:9px;margin-bottom:12px;flex-wrap:wrap}.pm-head h3{margin:0;flex:1}"+
".pm-list{display:grid;gap:8px;max-height:56vh;overflow:auto}.pm-card{display:flex;gap:10px;align-items:center;background:var(--p3);border:1px solid var(--line);border-radius:10px;padding:12px;flex-wrap:wrap}"+
".pm-card.current{border-color:var(--acc)}.pm-card-info{flex:1;min-width:220px;overflow-wrap:anywhere}.pm-card-info strong{display:block}.pm-card-info small{display:block;color:var(--mut);margin-top:5px}"+
".pm-delete{color:var(--bad)}.pm-render-result{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 14px;border-bottom:1px solid var(--line);background:var(--p2);font-size:12px}.pm-render-result[hidden]{display:none}"+
".pm-render-result span{flex:1;min-width:180px;overflow-wrap:anywhere}.pm-sort{display:flex;gap:8px;margin:10px 0;flex-wrap:wrap}"+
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
projectDialog.innerHTML='<div class="pm-head"><h3>Dự án</h3><button id="pmClose">Đóng</button></div><div class="row"><button id="pmProjectsTab" class="on">Dự án</button><button id="pmTrashTab">Thùng rác</button><button id="pmProjectFolder">Mở thư mục dự án</button></div><div class="pm-sort"><input id="pmSearch" placeholder="Tìm dự án…" aria-label="Tìm dự án"><select id="pmSort" aria-label="Sắp xếp dự án"><option value="recent">Chỉnh sửa gần nhất</option><option value="name">Tên A → Z</option><option value="oldest">Chỉnh sửa cũ nhất</option></select><button id="pmRefresh">Làm mới</button></div><div id="pmList" class="pm-list"></div><p id="pmMessage" role="status"></p><button id="pmUndo" hidden>Hoàn tác xóa</button>';
document.body.append(projectDialog);
const filesDialog=pmNode("dialog");filesDialog.id="projectFiles";filesDialog.className="pm-dialog";
filesDialog.innerHTML='<div class="pm-head"><h3 id="pmFilesTitle">Tệp đã xuất</h3><button id="pmFilesClose">Đóng</button></div><div class="row"><button id="pmCurrentFiles">Dự án đang mở</button><button id="pmAllFiles">Tất cả tệp đã xuất</button><button id="pmOutputFolder">Mở thư mục xuất video</button></div><div id="pmFilesList" class="pm-list" style="margin-top:12px"></div><p id="pmFilesMessage" role="status"></p>';
document.body.append(filesDialog);
$("#pmClose").onclick=()=>projectDialog.close();$("#pmFilesClose").onclick=()=>filesDialog.close();
const manageButton=pmButton("Dự án",async()=>{projectDialog.showModal();await refreshProjectManager()});
manageButton.title="Tìm, sắp xếp, xóa và khôi phục dự án";
manageButton.id="btnManageProjects";$("#selProj").before(manageButton);
const filesButton=pmButton("Tệp đã xuất",()=>showProjectFiles(P?.name||$("#selProj").value));
filesButton.title="Lịch sử xuất video và mở nhanh thư mục chứa video";
filesButton.id="btnProjectFiles";$("#btnFinal").after(filesButton);
// Keep existing controls and their listeners, but put related actions together.
for(const ids of [["selComp","btnNew"],["btnManageProjects","selProj","btnLoad"],["pname","btnSave"],["btnPrev","btnFinal","btnProjectFiles"]]){
 const group=pmNode("div");group.className="project-group";
 $("#"+ids[0]).before(group);for(const id of ids)group.append($("#"+id));
}
const resultBar=pmNode("div");resultBar.id="projectRenderResult";resultBar.className="pm-render-result";resultBar.hidden=true;
$("#top").after(resultBar);
function pmDate(value){return new Date(value*1000).toLocaleString("vi-VN",{dateStyle:"short",timeStyle:"short"})}
function pmSize(value){return (value/1024/1024).toFixed(1)+" MB"}
function fileActions(file){
 const actions=pmNode("div");actions.className="row";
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
 await refreshProjList(P?.name);drawProjectList();
}
function drawProjectList(){
 const panel=$("#pmList");panel.replaceChildren();
 const query=$("#pmSearch").value.trim().toLowerCase();
 const source=projectUi.tab==="trash"?projectUi.trash:projectUi.items;
 const list=source.filter(item=>item.name.toLowerCase().includes(query));
 const sort=$("#pmSort").value;
 list.sort((a,b)=>sort==="name"?a.name.localeCompare(b.name):sort==="oldest"?(a.modified||a.deleted)-(b.modified||b.deleted):(b.modified||b.deleted)-(a.modified||a.deleted));
 $("#pmProjectsTab").classList.toggle("on",projectUi.tab==="projects");
 $("#pmTrashTab").classList.toggle("on",projectUi.tab==="trash");
 for(const item of list){
  const card=pmNode("div");card.className="pm-card"+(P?.name===item.name?" current":"");card.dataset.project=item.name;
  const info=pmNode("div");info.className="pm-card-info";
  info.append(pmNode("strong",item.name));
  if(projectUi.tab==="trash"){
   info.append(pmNode("small","Đã xóa · "+pmDate(item.deleted)));
   card.append(info,pmButton("Khôi phục",()=>restoreProject(item.token)));
  }else{
   info.append(pmNode("small",pmDate(item.modified)+" · "+item.scenes+" cảnh · "+Number(item.duration).toFixed(1)+"s"+(P?.name===item.name?" · Đang mở":"")));
   if(!item.valid)info.append(pmNode("small","File dự án không đọc được"));
   const open=pmButton(P?.name===item.name?"Mở lại":"Mở",()=>openManagedProject(item.name));
   open.disabled=!item.valid;
   card.append(info,open,pmButton("Tệp đã xuất ("+item.renderCount+")",()=>showProjectFiles(item.name)),
      pmButton("Xóa",()=>deleteManagedProject(item),"pm-delete"));
  }
  panel.append(card);
 }
 if(!list.length)panel.append(pmNode("p",projectUi.tab==="trash"?"Thùng rác trống.":"Không có dự án phù hợp."));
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
$("#pmRefresh").onclick=()=>refreshProjectManager().catch(error=>pmMessage(error.message));
const previousProjectAfterLoad=afterLoad;
let projectLoadToken=0;
afterLoad=function(){
 previousProjectAfterLoad();
 const token=++projectLoadToken;
 resultBar.hidden=true;
 api("/api/project-list").then(items=>{
  if(token!==projectLoadToken||!P)return;
  projectUi.items=items.filter(item=>item.product===curProduct());
  const current=items.find(item=>item.name===P.name);
  if(current?.latestRender)showRenderResult(current.latestRender);
 }).catch(()=>{});
};
$("#btnLoad").onclick=()=>{const name=$("#selProj").value;if(name)openManagedProject(name).catch(error=>pmMessage(error.message))};
