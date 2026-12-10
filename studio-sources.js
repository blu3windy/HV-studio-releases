"use strict";
let sourceTagFilter="",libSort="";
let libraryView='all',libraryFiltersOpen=false;
const recentMediaMemory=new Map();
function recentMediaIds(pid=curProduct()){
 try{const value=JSON.parse(localStorage.getItem('cs_recent_media_v1:'+pid)||'[]');return Array.isArray(value)?[...new Set(value.filter(id=>typeof id==='string'&&/^[\w-]{1,128}$/.test(id)))].slice(0,30):[]}
 catch{return recentMediaMemory.get(pid)||[]}
}
function rememberRecentMedia(item){
 const pid=curProduct();if(!pid||!item?.id||(item.product&&![pid,'shared'].includes(item.product)))return;
 const ids=[item.id,...recentMediaIds(pid).filter(id=>id!==item.id)].slice(0,30);
 recentMediaMemory.set(pid,ids);try{localStorage.setItem('cs_recent_media_v1:'+pid,JSON.stringify(ids))}catch{}
}
function libraryFilterCount(){return Number(!!libCat)+Number(!!libKind)+Number(!!libTag)+Number(!!sourceTagFilter)}
function libraryToolbarHtml(){return `
 <div class="library-head"><strong>Tư liệu</strong><small id="ltot" aria-live="polite"></small><button id="copyToLibrary" class="pri">＋ Thêm tệp</button></div>
 ${pickTarget!=='base'?`<div class="library-pick"><span>${pickTarget==='replace'?'Thay tư liệu':'Thêm lớp'}</span><button id="cancelLibraryPick" type="button" aria-label="Hủy chọn tư liệu">✕</button></div>`:''}
 <div class="library-tabs" role="group" aria-label="Danh sách tư liệu"><button data-library-view="all" class="${libraryView==='all'?'on':''}" aria-pressed="${libraryView==='all'}">Tất cả</button><button data-library-view="recent" class="${libraryView==='recent'?'on':''}" aria-pressed="${libraryView==='recent'}">◷ Dùng gần đây</button></div>
 <div class="library-search"><input id="lq" type="search" aria-label="Tìm tư liệu" placeholder="Tìm tư liệu…" value="${esc(libQ)}">${window.__HV_ADS__?`<select id="libSort" aria-label="Sắp xếp theo hiệu suất Ads" style="max-width:130px;font-size:11px"><option value="" ${libSort===''?'selected':''}>Mặc định</option><option value="score" ${libSort==='score'?'selected':''}>⭐ Điểm Ads cao</option><option value="drop" ${libSort==='drop'?'selected':''}>📉 Ít drop nhất</option><option value="new" ${libSort==='new'?'selected':''}>🆕 Chưa test</option><option value="used" ${libSort==='used'?'selected':''}>🔥 Dùng nhiều</option></select>`:''}<button id="libraryFilterToggle" type="button" aria-controls="libraryAdvanced" aria-expanded="${libraryFiltersOpen}">☷ Lọc${libraryFilterCount()?' · '+libraryFilterCount():''}</button></div>
 <div id="libraryAdvanced" class="library-advanced" ${libraryFiltersOpen?'':'hidden'}>
 <label>Nhóm<select id="libraryCategory"><option value="">Tất cả nhóm</option>${libCat&&!CATS[libCat]?`<option value="${esc(libCat)}" selected>Theo cảnh</option>`:''}${Object.entries(CATS).map(([k,v])=>`<option value="${k}" ${libCat===k?'selected':''}>${v}</option>`).join('')}</select></label>
 <label>Định dạng<select id="libraryKind"><option value="">Ảnh & video</option><option value="video" ${libKind==='video'?'selected':''}>Video</option><option value="img" ${libKind==='img'?'selected':''}>Ảnh</option></select></label>
 <label>Nhãn<select id="sourceTagFilter"><option value="">Tất cả nhãn</option></select></label>
 <div class="library-filter-actions"><button id="useType" type="button">Theo cảnh</button><button id="tagMuse" type="button" class="${libTag==='Muse'?'on':''}" aria-pressed="${libTag==='Muse'}">Muse</button><button id="clearLibraryFilters" type="button">Bỏ lọc</button></div></div>`}
function syncLibraryFilterButton(){const b=$('#libraryFilterToggle');if(b)b.textContent='☷ Lọc'+(libraryFilterCount()?' · '+libraryFilterCount():'')}
function bindLibraryControls(){
 document.querySelectorAll('[data-library-view]').forEach(b=>b.onclick=()=>{libraryView=b.dataset.libraryView;renderSlot()});
 $('#libraryFilterToggle').onclick=()=>{libraryFiltersOpen=!libraryFiltersOpen;$('#libraryAdvanced').hidden=!libraryFiltersOpen;$('#libraryFilterToggle').setAttribute('aria-expanded',String(libraryFiltersOpen))};
 const category=cat=>{libCat=cat;libTag='';renderSlot()};
 $('#libraryCategory').onchange=e=>category(e.target.value);$('#useType').onclick=()=>category(TYPE_CATS[P.slots[sel].type]||'');
 $('#libraryKind').onchange=e=>{libKind=e.target.value;syncLibraryFilterButton();loadGrid(true)};
 if($('#libSort'))$('#libSort').onchange=e=>{libSort=e.target.value;loadGrid(true)};
 $('#tagMuse').onclick=()=>{libTag=libTag==='Muse'?'':'Muse';if(libTag)libCat='';renderSlot()};
 $('#clearLibraryFilters').onclick=()=>{libCat=libKind=libTag=sourceTagFilter='';renderSlot()};
 let searchTimer;const input=$('#lq');input.oninput=()=>{libQ=input.value;clearTimeout(searchTimer);searchTimer=setTimeout(()=>{if(input.isConnected)loadGrid(true)},180)};
 if($('#cancelLibraryPick'))$('#cancelLibraryPick').onclick=()=>pickTarget==='replace'?cancelLayerReplacement():startAddLayer();
}
const libraryStyle=document.createElement('style');libraryStyle.textContent=`
.library-head{display:flex;align-items:center;gap:9px;margin-bottom:13px}.library-head strong{font-size:14px}.library-head #ltot{flex:1;font-size:10px}.library-head button{font-size:11px;padding:6px 10px}.library-tabs{display:flex;gap:15px;border-bottom:1px solid var(--line);margin-bottom:12px}.library-tabs button{border:0;border-radius:0;background:transparent;color:var(--mut);padding:0 0 9px;font-size:12px;box-shadow:inset 0 -2px transparent}.library-tabs button.on{color:var(--acc);box-shadow:inset 0 -2px var(--acc)}.library-search{display:flex;gap:7px;margin-bottom:12px}.library-search input{flex:1;min-width:0;padding:8px 10px}.library-search button{flex:none;font-size:11px}.library-advanced{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:12px;margin-bottom:12px;background:var(--p3);border:1px solid var(--line);border-radius:9px}.library-advanced[hidden]{display:none}.library-advanced label{display:grid;gap:5px;font-size:10px;color:var(--mut);min-width:0}.library-advanced select{width:100%;min-width:0;font-size:11px;color:var(--fg)}.library-filter-actions{display:flex;gap:5px;flex-wrap:wrap;align-items:end}.library-filter-actions button{font-size:10px;padding:5px 7px}.library-filter-actions button.on{color:var(--acc);border-color:var(--acc)}.library-pick{display:flex;align-items:center;justify-content:space-between;font-size:11px;color:var(--acc);padding:7px 10px;background:color-mix(in srgb,var(--acc) 10%,var(--p));border-radius:8px;margin-bottom:12px}.library-pick button{padding:1px 5px;background:transparent;border:0}.library-empty{grid-column:1/-1;text-align:center;padding:30px 10px;color:var(--mut);font-size:12px}#grid .it{position:relative;border-radius:9px;overflow:hidden;border:1px solid var(--line)}#grid .it:hover{border-color:var(--acc)}#grid .it .nm{font-size:10px;padding:5px 7px}#sentinel:empty{height:4px!important}
.rk-badge{position:absolute;top:5px;left:5px;z-index:2;padding:2px 6px;border-radius:6px;font-size:10px;font-weight:800;letter-spacing:.2px;backdrop-filter:blur(4px);box-shadow:0 2px 6px #0008}
.rk-S{background:#0d9488ee;color:#fff}.rk-A{background:#16a34aee;color:#fff}.rk-B{background:#2563ebee;color:#fff}.rk-C{background:#d97706ee;color:#fff}.rk-D{background:#dc2626ee;color:#fff}.rk-NEW{background:#334155cc;color:#cbd5e1}.rk-BL{background:#111827ee;color:#f87171;border:1px solid #ef4444}
.rk-used{position:absolute;bottom:26px;right:5px;z-index:2;padding:1px 5px;border-radius:5px;font-size:9.5px;font-weight:700;background:#0f172ad9;color:#e2e8f0}
.rk-box{margin-top:10px;padding:10px 11px;border:1px solid var(--line);border-radius:10px;background:var(--p3);font-size:12px;display:grid;gap:7px}
.rk-bar{height:7px;background:var(--line);border-radius:999px;overflow:hidden}.rk-bar>i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,#ef4444,#f59e0b 45%,#22c55e 75%,#14b8a6)}
.rk-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}.rk-stats div{background:var(--p2);border:1px solid var(--line);border-radius:7px;padding:5px 7px}.rk-stats small{display:block;font-size:10px;color:var(--mut)}.rk-stats b{font-size:12px}
.rk-zones{display:flex;gap:5px;flex-wrap:wrap}.rk-zones span{font-size:11px;padding:2px 7px;border-radius:6px;background:var(--p2);border:1px solid var(--line)}
`;document.head.append(libraryStyle);

window.srcRankBadgeHtml=function(perf,item){
 if(item?.blocked||perf?.blacklist)return '<span class="rk-badge rk-BL" title="Đã đánh dấu né (AI và tự ghép bỏ qua)">🚫 Đã né</span>';
 if(!window.__HV_ADS__||!perf)return '';
 const g=perf.grade||'NEW';
 const lbl=g==='NEW'?'NEW':`${g} ${Math.round(perf.score||0)}`;
 const used=perf.used_count>0?`<span class="rk-used" title="Đã dùng trong ${perf.used_count} ad">×${perf.used_count}</span>`:'';
 return `<span class="rk-badge rk-${g}" title="Hạng ${g} · Điểm ${perf.score||55}/100 · Drop TB ${perf.avg_drop_per_sec||0}%/s">${lbl}</span>${used}`;
};

window.renderSrcRankBox=async function(clipId,mount){
 if(!clipId||!mount)return;
 let blEntry=null;
 try{
  const bl=await fetch('/api/src-blacklist',{cache:'no-store'}).then(r=>r.json());
  blEntry=bl?.items?.[clipId]||null;
 }catch{}
 if(!window.__HV_ADS__){
  const isBl=!!blEntry;
  mount.innerHTML=`<div class="rk-box">
   <div class="row" style="justify-content:space-between;gap:6px">
    <label style="display:flex;align-items:center;gap:6px;cursor:pointer;margin:0;font-weight:600"><input type="checkbox" id="srcBlToggle" ${isBl?'checked':''}> 🚫 Né tư liệu này (không tự ghép / AI bỏ qua)</label>
   </div>
   <div class="row" style="gap:6px">
    <input id="srcBlReason" placeholder="Lý do né (VD: dính chữ chìm, ngoại hình chưa hợp…)" value="${esc(blEntry?.reason||'')}" style="flex:1;min-width:120px;font-size:11px;padding:4px 8px">
    <button type="button" id="srcBlSave" style="font-size:11px;padding:4px 9px">Lưu</button>
   </div>
  </div>`;
  const saveBl=async()=>{
   const blocked=$('#srcBlToggle')?.checked, reason=$('#srcBlReason')?.value||'';
   try{
    await fetch('/api/src-blacklist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:clipId,blocked,reason})});
    if(typeof status==='function')status(blocked?'Đã đưa clip vào danh sách né (AI bỏ qua)':'Đã bỏ né clip này');
    if(typeof loadGrid==='function')loadGrid(true);
    window.renderSrcRankBox(clipId,mount);
   }catch(e){if(typeof status==='function')status('Lỗi lưu danh sách né: '+e.message)}
  };
  if($('#srcBlToggle'))$('#srcBlToggle').onchange=saveBl;
  if($('#srcBlSave'))$('#srcBlSave').onclick=saveBl;
  return;
 }
 let p=(typeof gridCache!=='undefined'&&gridCache[clipId]?.perf)||null;
 try{
  const all=await fetch('/api/src-rankings',{cache:'no-store'}).then(r=>r.json());
  if(all?.items?.[clipId])p=all.items[clipId];
 }catch{}
 p=p||{score:55,grade:'NEW',used_count:0,avg_drop_per_sec:0,hook_3s_avg:null,ctr_avg:0,zone_scores:{},blacklist:false,note:'',history:[]};
 if(blEntry)p.blacklist=true;
 const g=p.grade||'NEW',sc=Math.round(p.score||55);
 const zLabels={hook:'Hook (0–3s)',early:'3–10s',mid:'10–25s',late:'Cuối'};
 const zHtml=Object.entries(zLabels).map(([k,lbl])=>{
  const z=p.zone_scores?.[k];
  return `<span>${lbl}: <b>${z?z.score+'đ ('+z.drop_per_sec+'%/s)':'—'}</b></span>`;
 }).join('');
 mount.innerHTML=`<div class="rk-box">
  <div class="row" style="justify-content:space-between">
   <b>📊 Ranking &amp; Hiệu suất Ads</b>
   <span class="rk-badge rk-${p.blacklist?'BL':g}" style="position:static">${p.blacklist?'🚫 Đã né':(g==='NEW'?'NEW · Chưa đủ mẫu':`Hạng ${g} · ${sc}/100`)}</span>
  </div>
  <div class="rk-bar"><i style="width:${Math.max(4,Math.min(100,sc))}%"></i></div>
  <div class="rk-stats">
   <div><small>Đã chạy</small><b>${p.used_count||0} ad</b></div>
   <div><small>Drop TB</small><b>${p.used_count?'-'+p.avg_drop_per_sec+'%/s':'—'}</b></div>
   <div><small>Hook 3s</small><b>${p.hook_3s_avg!=null?p.hook_3s_avg+'%':'—'}</b></div>
   <div><small>CTR TB</small><b>${p.used_count?p.ctr_avg+'%':'—'}</b></div>
  </div>
  <div class="rk-zones">${zHtml}</div>
  <div class="row" style="margin-top:2px">
   <label style="display:flex;align-items:center;gap:6px;cursor:pointer;margin:0"><input type="checkbox" id="rkBlacklist" ${p.blacklist?'checked':''}> 🚫 Né clip này (cấm AI)</label>
   <input id="rkNote" placeholder="Ghi chú / lý do né (dính chữ chìm…)" value="${esc(p.note||blEntry?.reason||'')}" style="flex:1;min-width:120px;font-size:11px;padding:4px 8px">
   <button type="button" id="rkSaveFlag" style="font-size:11px;padding:4px 9px">Lưu</button>
  </div>
 </div>`;
 const saveFlag=async()=>{
  const bl=$('#rkBlacklist')?.checked, note=$('#rkNote')?.value||'';
  try{
   await fetch('/api/src-blacklist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:clipId,blocked:bl,reason:note})});
   const res=await fetch(`/api/src-rankings/${encodeURIComponent(clipId)}/flag`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({blacklist:bl,note})}).then(r=>r.json());
   if(res.ok&&typeof gridCache!=='undefined'&&gridCache[clipId]){gridCache[clipId].perf=res.item;gridCache[clipId].blocked=!!bl}
   if(typeof status==='function')status(bl?'Đã cấm AI & tự ghép chọn clip này':'Đã lưu ghi chú cho clip');
   if(typeof loadGrid==='function')loadGrid(true);
   window.renderSrcRankBox(clipId,mount);
  }catch(e){if(typeof status==='function')status('Lỗi lưu: '+e.message)}
 };
 if($('#rkBlacklist'))$('#rkBlacklist').onchange=saveFlag;
 if($('#rkSaveFlag'))$('#rkSaveFlag').onclick=saveFlag;
};
const sourceDialog=document.createElement("dialog");
sourceDialog.style.cssText="width:min(1000px,94vw);max-height:85vh;background:var(--p);color:var(--fg);border:1px solid var(--line);border-radius:14px;padding:20px";
sourceDialog.innerHTML='<h3>Thêm tệp vào thư viện</h3><p>Chọn tệp hoặc thư mục, phân nhóm và gắn nhãn. Studio lưu bản sao vào thư mục tư liệu của sản phẩm đang chọn.</p><div class="row"><button id="chooseSourceFiles">Chọn tệp</button><button id="chooseSourceFolder">Chọn thư mục</button><input id="sourceFiles" type="file" multiple accept=".mp4,.mov,.mkv,.m4v,.webm,.jpg,.jpeg,.png,.webp" hidden><input id="sourceFolder" type="file" webkitdirectory multiple hidden></div><div class="row" id="sourceBulk"></div><div id="sourceQueue" style="max-height:48vh;overflow:auto"></div><p id="sourceImportStatus" role="status"></p><div class="row"><button id="copySources" class="pri">Thêm tệp</button><button id="closeSources">Đóng</button></div>';
document.body.append(sourceDialog);
let sourceQueue=[];
let sourceBusy=false;
function sourceElement(tag,text){const node=document.createElement(tag);if(text)node.textContent=text;return node}
function sourceCategories(){
 const select=sourceElement("select");for(const [key,title] of Object.entries(CATS))select.add(new Option(title,key));
 select.value=libCat in CATS?libCat:"other";return select;
}
$("#chooseSourceFiles").onclick=()=>$("#sourceFiles").click();
$("#chooseSourceFolder").onclick=()=>$("#sourceFolder").click();
$("#closeSources").onclick=()=>sourceDialog.close();
sourceDialog.addEventListener("cancel",event=>{if(sourceBusy)event.preventDefault()});
for(const id of ["sourceFiles","sourceFolder"]){
 $("#"+id).onchange=e=>{
   for(const file of e.target.files){
     if(!/\.(mp4|mov|mkv|m4v|webm|jpe?g|png|webp)$/i.test(file.name))continue;
     sourceQueue.push({file,name:file.name,category:libCat in CATS?libCat:"other",tags:"",state:"pending"});
   }
   e.target.value="";renderSourceQueue();
 };
}
const bulkCategory=sourceCategories(),bulkTags=sourceElement("input");
bulkTags.placeholder="Nhãn chung, cách nhau bằng dấu phẩy";
const bulkApply=sourceElement("button","Áp dụng cho các tệp chưa thêm");
bulkApply.onclick=()=>{
 for(const entry of sourceQueue.filter(e=>e.state!=="done")){
   entry.category=bulkCategory.value;entry.tags=bulkTags.value;
 }
 renderSourceQueue();
};
$("#sourceBulk").append(bulkCategory,bulkTags,bulkApply);
function renderSourceQueue(){
 const panel=$("#sourceQueue");panel.replaceChildren();
 for(const entry of sourceQueue){
   const row=sourceElement("div");row.className="box";
   const title=sourceElement("small",entry.file.webkitRelativePath||entry.file.name);
   const controls=sourceElement("div");controls.className="row";
   const name=sourceElement("input");name.value=entry.name;name.title="Tên tệp trong thư viện";name.setAttribute("aria-label","Tên tệp trong thư viện");
   name.oninput=()=>entry.name=name.value;
   const category=sourceCategories();category.value=entry.category;category.onchange=()=>entry.category=category.value;
   const tags=sourceElement("input");tags.placeholder="Nhãn, cách nhau bằng dấu phẩy";tags.value=entry.tags;tags.oninput=()=>entry.tags=tags.value;
   const remove=sourceElement("button","Bỏ");remove.onclick=()=>{sourceQueue=sourceQueue.filter(x=>x!==entry);renderSourceQueue()};
   for(const node of [name,category,tags,remove])node.disabled=sourceBusy||entry.state==="done";
   controls.append(name,category,tags,remove);
   row.append(title,controls,sourceElement("small",entry.message||"Chưa nhập"));
   if(entry.item){
     const path=sourceElement("p",entry.item.path);path.style.cssText="overflow-wrap:anywhere;font-size:11px";
     const open=sourceElement("button","Mở thư mục chứa");
     open.onclick=async()=>{const result=await api("/api/library/open-folder",{id:entry.item.id});if(result.error)$("#sourceImportStatus").textContent=result.error};
     row.append(path,open);
   }
   panel.append(row);
 }
 $("#copySources").disabled=sourceBusy||!sourceQueue.some(e=>e.state!=="done");
 for(const id of ["chooseSourceFiles","chooseSourceFolder","closeSources"])$("#"+id).disabled=sourceBusy;
 bulkApply.disabled=sourceBusy;
}
$("#copySources").onclick=async()=>{
 sourceBusy=true;renderSourceQueue();
 for(const entry of sourceQueue.filter(e=>e.state!=="done")){
   try{
     if(entry.file.size>500*1024*1024)throw Error("Tối đa 500 MB mỗi tệp");
     entry.message="Đang thêm tệp…";renderSourceQueue();
     const meta={name:entry.name,cat:entry.category,product:curProduct(),tags:entry.tags.split(",").map(x=>x.trim()).filter(Boolean)};
     const result=await new Promise((resolve,reject)=>{
       const xhr=new XMLHttpRequest();xhr.open("POST","/api/library/import");
       xhr.setRequestHeader("X-Filename",encodeURIComponent(entry.file.name));
       xhr.setRequestHeader("X-Media-Meta",encodeURIComponent(JSON.stringify(meta)));
       xhr.upload.onprogress=e=>{if(e.lengthComputable)$("#sourceImportStatus").textContent=entry.file.name+" · "+Math.round(e.loaded/e.total*100)+"%";};
       xhr.onerror=()=>reject(Error("Mất kết nối, bấm Thêm tệp để thử lại"));
       xhr.onload=()=>{try{const data=JSON.parse(xhr.responseText);xhr.status>=200&&xhr.status<300?resolve(data):reject(Error(data.error||"Nhập thất bại"))}catch{reject(Error("Không đọc được kết quả nhập"))}};
       xhr.send(entry.file);
     });
     entry.state="done";entry.item=result;entry.message=result.reused?"Đã có trong thư viện · đã bổ sung nhãn":"Đã thêm vào thư viện";
   }catch(error){entry.state="error";entry.message=error.message}
   renderSourceQueue();
 }
 sourceBusy=false;renderSourceQueue();
 const done=sourceQueue.filter(e=>e.state==="done").length;
 $("#sourceImportStatus").textContent="Hoàn tất "+done+"/"+sourceQueue.length+" file. Tệp lỗi có thể thử lại. Các tệp đã thêm thành công có thể dọn khỏi thư mục Tải xuống.";
 await refreshLibraryTags();
 if($("#grid"))await loadGrid(true);
};
async function refreshLibraryTags(){
 const select=$("#sourceTagFilter");if(!select)return;
 try{
   const tags=await api("/api/library/tags");
   if(!Array.isArray(tags))return;
   select.replaceChildren(new Option("Tất cả nhãn",""));
   for(const tag of tags)select.add(new Option(tag,tag));
   select.value=sourceTagFilter;
 }catch{}
}
function bindSourceImport(){
 $("#copyToLibrary").onclick=()=>{renderSourceQueue();sourceDialog.showModal()};
 $("#sourceTagFilter").onchange=e=>{sourceTagFilter=e.target.value;syncLibraryFilterButton();loadGrid(true)};
 refreshLibraryTags();
}
