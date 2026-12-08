"use strict";
// Reuse the editor's actions and selection model; only arrange their controls.
const wsNode=(tag,cls,text)=>{const node=document.createElement(tag);if(cls)node.className=cls;if(text!=null)node.textContent=text;return node};
const wsButton=(text,title,run)=>{const button=wsNode("button","",text);button.type="button";button.title=title;button.onclick=run;return button};
const wsStyle=wsNode("style");
wsStyle.textContent=`
#tools{gap:7px;padding-top:10px}#tools>hr{margin:2px 0}#tools .tb{flex-shrink:0;height:48px}
.ws-tool-group{position:relative}.ws-tool-group>.tb::after{content:"◢";position:absolute;right:3px;bottom:3px;font-size:8px;color:var(--mut)}
.ws-flyout{position:fixed;inset:auto;margin:0;padding:8px;width:248px;max-height:85vh;overflow:auto;color:var(--fg);background:linear-gradient(var(--p),var(--p)),var(--bg);border:1px solid var(--line2);border-radius:12px;box-shadow:var(--shadow)}
.ws-flyout:popover-open{display:grid;gap:3px}.ws-flyout .tb{width:100%;height:auto;min-height:38px;flex-direction:row;justify-content:flex-start;gap:12px;padding:8px 10px;text-align:left;border-radius:7px}
.ws-flyout .tb b{width:24px;text-align:center}.ws-flyout .tb span{font-size:12px;color:var(--fg)}.ws-flyout>small{padding:4px 10px 7px;color:var(--mut)}
.ws-history{display:flex;gap:2px;margin-top:auto;padding-top:12px;border-top:1px solid var(--line)}#tools .ws-history .tb{width:25px;height:34px;font-size:20px}#tools .ws-history .tb span{display:none}
#wsOptions{display:flex;flex-wrap:wrap;gap:6px;align-items:center;min-height:43px;padding:6px 12px;border-bottom:1px solid var(--line);background:var(--p)}
#wsToolName{color:var(--acc);font-weight:600;padding-right:8px;border-right:1px solid var(--line)}#wsSelection{flex:1;min-width:100px;max-width:320px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:12px;color:var(--mut)}
#wsOptions button{font-size:11px;padding:4px 8px}#wsOptions [hidden]{display:none}#wsDelete{color:var(--bad)}button:disabled{cursor:default;opacity:.45}
.ws-layer-panel{margin:10px 0 14px;border:1px solid var(--line2);border-radius:10px;overflow:hidden;background:var(--p3)}
.ws-layer-panel-head{display:flex;gap:7px;align-items:center;padding:8px 10px;border-bottom:1px solid var(--line)}.ws-layer-panel-head strong{flex:1}.ws-layer-panel-head button{font-size:12px}
.ws-layer-stack{max-height:215px;overflow:auto;padding:4px}.ws-layer-entry{display:flex;align-items:center;gap:4px;border:1px solid transparent;border-radius:6px;margin:2px 0;padding:3px 5px}
.ws-layer-entry.selected{background:color-mix(in srgb,var(--acc) 15%,var(--p3));border-color:var(--acc)}.ws-layer-entry.primary{box-shadow:inset 3px 0 var(--acc)}
.ws-layer-select{display:flex;align-items:center;gap:8px;flex:1;min-width:0;border:0;background:transparent;text-align:left;padding:3px}.ws-layer-select:hover{background:transparent;border:0}
.ws-layer-select img{width:31px;height:35px;object-fit:cover;border-radius:4px;background:var(--p2)}.ws-layer-label{min-width:0;flex:1}.ws-layer-label strong,.ws-layer-label small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ws-layer-label small{font-size:11px}
.ws-layer-entry>button{padding:4px 7px;font-size:12px;flex-shrink:0}.ws-layer-help{margin:0;padding:7px 10px;border-top:1px solid var(--line);font-size:11px;color:var(--mut)}
.ws-properties-title{font-size:12px;font-weight:600;padding:7px 2px;color:var(--mut)}
body.ws-workspace #layers>.lrow:not(.primary){display:none}body.ws-workspace #layers>.lrow.primary{border-color:var(--line);box-shadow:none;background:var(--p3);margin-top:0;padding:10px}
body.ws-workspace #layers>.lrow>.row:first-child{display:none}body.ws-workspace .layer-inspector{border:0;margin:0;padding:0}
body.ws-workspace .layer-tabs{gap:3px;padding-bottom:8px;flex-wrap:wrap}body.ws-workspace .layer-tabs button{font-size:12px;padding:6px 9px;flex:1}
.ws-property-group{border-top:1px solid var(--line);padding:7px 0}.ws-property-group>summary{cursor:pointer;font-weight:600;font-size:12px;color:var(--fg);padding:4px 0}.ws-property-group>.row{margin:8px 0}
#layerMenuItems .ws-menu-heading{display:block;color:var(--mut);font-size:10px;padding:9px 8px 3px;border-top:1px solid var(--line)}#layerMenuItems .ws-menu-heading:first-child{border:0;padding-top:3px}
#layerMenu{background:linear-gradient(var(--p),var(--p)),var(--bg)}
`;
document.head.append(wsStyle);document.body.classList.add("ws-workspace");
const wsPopovers=[];
function wsToolGroup(id,icon,label,ids,extra=[]){
 const group=wsNode("div","ws-tool-group"),trigger=wsButton("",label+" · mở nhóm công cụ",()=>{
  for(const item of wsPopovers)if(item.menu!==menu&&item.menu.matches(":popover-open"))item.menu.hidePopover();
  menu.showPopover();const r=trigger.getBoundingClientRect();
  menu.style.left=Math.min(r.right+9,innerWidth-menu.offsetWidth-8)+"px";
  menu.style.top=Math.max(8,Math.min(r.top,innerHeight-menu.offsetHeight-8))+"px";
  menu.querySelector("button:enabled")?.focus();
 });
 trigger.id=id;trigger.className="tb";trigger.append(wsNode("b","",icon),wsNode("span","",label));trigger.setAttribute("aria-haspopup","menu");trigger.setAttribute("aria-expanded","false");
 const menu=wsNode("div","ws-flyout");menu.id=id+"Menu";menu.popover="auto";menu.role="menu";menu.setAttribute("aria-label",label);trigger.setAttribute("aria-controls",menu.id);
 menu.append(wsNode("small","",label));
 for(const childId of ids){const child=$("#"+childId);child.role="menuitem";menu.append(child)}
 for(const button of extra){button.classList.add("tb");button.role="menuitem";menu.append(button)}
 menu.addEventListener("toggle",()=>trigger.setAttribute("aria-expanded",String(menu.matches(":popover-open"))));
 menu.addEventListener("click",event=>{if(event.target.closest("button:enabled"))menu.hidePopover()},true);
 menu.addEventListener("keydown",event=>{
  if(!["ArrowUp","ArrowDown","Home","End","Escape"].includes(event.key))return;
  event.preventDefault();event.stopPropagation();
  if(event.key==="Escape"){menu.hidePopover();trigger.focus();return}
  const buttons=[...menu.querySelectorAll("button:enabled")],i=buttons.indexOf(document.activeElement);
  const next=event.key==="Home"?0:event.key==="End"?buttons.length-1:(i+(event.key==="ArrowUp"?buttons.length-1:1))%buttons.length;
  buttons[next]?.focus();
 },true);
 trigger.addEventListener("keydown",event=>{if(event.key==="ArrowDown"){event.preventDefault();trigger.click()}});
 group.append(trigger);document.body.append(menu);wsPopovers.push({trigger,menu,ids});return group;
}
const wsPoint=wsButton("","Thêm chú thích chỉ điểm",()=>$("#pointOpen")?.click());wsPoint.append(wsNode("b","","⊙"),wsNode("span","","Chú thích chỉ điểm"));
const wsAdd=wsToolGroup("wsAddTool","＋","Thêm",["tAddL","tAddT","tCopy"],[wsPoint]);
const wsScene=wsToolGroup("wsSceneTool","✂","Cảnh",["tSplit","tMerge","tRestore"]);
const wsTachItem=(kind,icon,label,title)=>{const b=wsButton("",title,()=>open("/tach?k="+kind,"_blank","noopener"));b.id="tTach"+kind;b.append(wsNode("b","",icon),wsNode("span","",label));return b};
// Thêm người nói: một hộp thoại làm trọn việc — chọn video (hoặc người đã tách sẵn) → xóa nền → tự đặt lên cảnh đang chọn.
const talkStyle=wsNode("style");talkStyle.textContent=`
#talkDialog{width:min(520px,94vw);max-height:88vh;overflow:auto;border:1px solid var(--line2);border-radius:16px;background:var(--bg);color:var(--fg);padding:20px}
#talkDialog::backdrop{background:#000a}#talkDialog h3{margin:0 0 6px}#talkDialog p{margin:6px 0;color:var(--mut)}
#talkDialog label{display:flex;gap:8px;align-items:center;margin:8px 0}
#talkDrop{display:block;width:100%;padding:24px;margin:12px 0;border:2px dashed var(--acc);border-radius:12px;cursor:pointer;font-size:15px}
#talkDrop.over{background:color-mix(in srgb,var(--acc) 22%,transparent)}
#talkList{display:flex;gap:8px;flex-wrap:wrap}#talkList button{width:108px;padding:6px;display:flex;flex-direction:column;gap:4px;align-items:center;font-size:11px}
#talkList img{width:94px;height:122px;object-fit:contain;border-radius:8px;background:#2a2c40}#talkList span{max-width:94px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#talkBar{width:100%;height:12px}#talkClose{margin-top:12px}
`;
document.head.append(talkStyle);
const talkDialog=wsNode("dialog");talkDialog.id="talkDialog";
talkDialog.innerHTML=`<h3 id="talkTitle">Thêm người nói</h3>
<p>Chọn video người đang nói. Studio xóa nền rồi đặt thành lớp <b>👤 Người nói</b>: phủ cả video, nằm trên cùng. Muốn ngắn lại thì kéo hai đầu thanh ở đáy timeline.</p>
<label><input type="checkbox" id="talkSound" checked> Lấy tiếng của người này</label>
<button type="button" id="talkDrop" class="pri">📁 Chọn video người nói… (hoặc kéo thả vào đây)</button>
<input type="file" id="talkFile" accept="video/*,.mp4,.mov,.m4v,.webm,.mkv" hidden>
<div id="talkJob" hidden><p id="talkState" role="status"></p><progress id="talkBar" max="100" value="0"></progress></div>
<div id="talkReady" hidden><p>Hoặc bấm vào người đã tách sẵn:</p><div id="talkList"></div></div>
<button type="button" id="talkClose">Đóng</button>`;
document.body.append(talkDialog);
let talkBusy=false;
function talkSay(text,pct){$("#talkJob").hidden=false;$("#talkState").textContent=text;const bar=$("#talkBar");bar.hidden=pct==null;if(pct!=null)bar.value=pct}
function talkPlace(project,item){
 if(P!==project)return false;
 talkerSet(item,$("#talkSound").checked);talkDialog.close();
 status("✓ Đã thêm người nói. Thanh 👤 ở đáy timeline chỉnh độ dài; kéo người trên khung để đổi chỗ.");
 return true
}
async function talkRun(file){
 if(!file||talkBusy)return;
 if(!/\.(mp4|mov|m4v|webm|mkv|avi)$/i.test(file.name)){talkSay("File này không phải video. Chọn MP4, MOV…");return}
 const project=P;talkBusy=true;$("#talkDrop").disabled=true;$("#talkReady").hidden=true;
 try{
  const job=await new Promise((ok,no)=>{
   const x=new XMLHttpRequest();x.open("POST","/api/easy/erase-upload");
   x.setRequestHeader("X-Filename",encodeURIComponent(file.name));x.setRequestHeader("X-Kind","bg");x.setRequestHeader("X-Product",PRODUCT);
   x.upload.onprogress=e=>{if(e.lengthComputable)talkSay("Đang nạp video…",Math.round(e.loaded/e.total*100))};
   x.onerror=()=>no(Error("Mất kết nối khi nạp video."));
   x.onload=()=>{let d={};try{d=JSON.parse(x.responseText)}catch{}x.status<300&&!d.error?ok(d):no(Error(d.error||"Không nhận được video này."))};
   x.send(file)
  });
  let now=job;
  while(["queued","running"].includes(now.state)){
   talkSay(`Đang xóa nền… ${now.pct||0}% (video 10 giây mất khoảng 1 phút; đóng hộp này vẫn chạy tiếp)`,now.pct||0);
   await new Promise(r=>setTimeout(r,1500));
   now=(await api("/api/easy/erase?kind=bg")).jobs.find(j=>j.id===job.id);
   if(!now)throw Error("Việc tách nền đã bị bỏ.")
  }
  if(now.state!=="done")throw Error(now.msg||"Tách nền không thành công.");
  const item=(await api("/api/library?cat=cutout&limit=200")).items.find(x=>x.id===now.item);
  if(!item)throw Error("Đã tách xong nhưng chưa vào kho. Mở TÁCH → Tách nền để lưu vào kho.");
  $("#talkJob").hidden=true;
  if(!talkPlace(project,item)){talkSay("Đã tách xong. Dự án đã đổi, nên hãy bấm vào người bên dưới để thêm vào dự án này.");await talkList();if(!talkDialog.open)talkDialog.showModal()}
 }catch(error){talkSay("Lỗi: "+error.message);if(!talkDialog.open)talkDialog.showModal()}
 finally{talkBusy=false;$("#talkDrop").disabled=false}
}
async function talkList(){
 const items=(await api("/api/library?cat=cutout&limit=60")).items;
 $("#talkReady").hidden=!items.length;
 $("#talkList").replaceChildren(...items.map(item=>{
  const b=wsButton("",item.name,()=>talkPlace(P,item)),img=wsNode("img");img.src="/thumb/"+item.id+".jpg";img.alt="";
  b.append(img,wsNode("span","",item.name));return b
 }))
}
async function openTalker(){
 if(!P){alert("Mở dự án trước (chọn ở ô Dự án rồi bấm Mở), sau đó thêm người nói.");return}
 $("#talkTitle").textContent="Thêm người nói";
 if(!talkBusy)$("#talkJob").hidden=true;
 if(!talkDialog.open)talkDialog.showModal();
 if(!talkBusy)await talkList()
}
$("#talkDrop").onclick=()=>$("#talkFile").click();
$("#talkFile").onchange=event=>{talkRun(event.target.files[0]);event.target.value=""};
$("#talkClose").onclick=()=>talkDialog.close();
talkDialog.addEventListener("dragover",event=>{event.preventDefault();event.stopPropagation();$("#talkDrop").classList.add("over")});
talkDialog.addEventListener("dragleave",()=>$("#talkDrop").classList.remove("over"));
talkDialog.addEventListener("drop",event=>{event.preventDefault();event.stopPropagation();$("#talkDrop").classList.remove("over");talkRun(event.dataTransfer.files[0])});
talkDialog.addEventListener("keydown",event=>event.stopPropagation());
const wsTalker=wsButton("","Chọn video người nói: tự xóa nền và đặt lên cảnh đang chọn",()=>openTalker().catch(error=>alert("Lỗi: "+error.message)));
wsTalker.id="tTachAdd";wsTalker.append(wsNode("b","","➕"),wsNode("span","","Thêm người nói"));
const wsTach=wsToolGroup("tTach","◩","TÁCH",[],[wsTachItem("bg","👤","Tách nền","Mở trang Tách nền: giữ người, bỏ nền; kết quả vào kho nhóm Người tách nền"),
 wsTachItem("text","🧽","Tách chữ","Mở trang Tách chữ: xóa chữ chèn trên video/ảnh"),wsTalker]);
const wsTools=$("#tools"),wsHistory=wsNode("div","ws-history");wsHistory.append($("#tUndo"),$("#tRedo"));
const wsCore=["tMoveL","tMoveT","tCrop","tFx"].map(id=>$("#"+id));
const wsBottom=wsNode("div","ws-bottom");wsBottom.append(wsHistory);
wsTools.replaceChildren(...wsCore,wsNode("hr"),$("#tAI"),wsAdd,wsTach,wsScene,wsBottom);
$("#tMoveL span").textContent="Di chuyển";$("#tMoveT span").textContent="Chữ";$("#tFx span").textContent="Chuyển động";
for(const [id,label] of Object.entries({tAddL:"Ảnh / video phụ",tAddT:"Khối chữ mới",tCopy:"Chép chữ từ video mẫu",tSplit:"Chia đôi cảnh",tMerge:"Gộp các cảnh",tRestore:"Khôi phục điểm cắt",tAI:"Dựng bằng AI"}))$("#"+id+" span").textContent=label;
const wsOptions=wsNode("div");wsOptions.id="wsOptions";wsOptions.setAttribute("aria-label","Thao tác với thứ đang chọn");
const wsToolName=wsNode("span"),wsSelection=wsNode("span");wsToolName.id="wsToolName";wsSelection.id="wsSelection";
const wsCopy=wsButton("Nhân bản","Tạo thêm một bản giống hệt lớp đang chọn",()=>{const slot=P?.slots[sel];if(slot)duplicateLayers(slot,slot.layers.filter(layer=>selectedLayerIds.has(layer.uid)))});
const wsSplit=wsButton("Cắt đôi","Cắt lớp đang chọn thành hai đoạn tại vạch đỏ",()=>{const slot=P?.slots[sel],layer=slot?.layers[selLayer];if(layer)openLayerSplit(slot,layer)});
const wsDelete=wsButton("Xóa","Xóa khỏi cảnh · Ctrl+Z để lấy lại",()=>{
 const slot=P?.slots[sel],doomed=slot?.layers.filter(layer=>selectedLayerIds.has(layer.uid)&&!layer.locked);if(!doomed?.length)return;
 histCommit();histCur.selection=historySelection();
 for(const layer of doomed){slot.layers.splice(slot.layers.indexOf(layer),1);selectedLayerIds.delete(layer.uid)}
 if(doomed.includes(replaceTarget))clearLayerSelection();
 dirty=true;syncLayerSelection();buildTL();renderSlot();histCommit();status("Đã xóa "+doomed.length+" lớp · Ctrl+Z để hoàn tác");
});
wsDelete.id="wsDelete";
const wsAddMedia=wsButton("＋ Thêm ảnh/video","Chọn ảnh hoặc video phụ để đè lên cảnh này",()=>$("#tAddL").click());
const wsAddText=wsButton("＋ Thêm chữ","Thêm một khối chữ mới vào cảnh này",()=>$("#tAddT").click());
wsAddMedia.id="wsAddMedia";wsAddText.id="wsAddText";
const wsMore=wsButton("Tùy chọn ▾","Thay hình, cắt khung, chuyển động, đưa lên / xuống, khóa",event=>{const layer=P?.slots[sel]?.layers[selLayer];if(layer)openLayerMenu(event,sel,layer,event.currentTarget)});
wsMore.setAttribute("aria-label",wsMore.title);wsMore.setAttribute("aria-haspopup","menu");
const wsTextPresets=wsButton("✦ Mẫu chữ","Chọn hiệu ứng chữ có hình minh họa hoặc lưu kiểu chữ đang chọn",()=>$("#voiceTextEffect")?.click());
wsOptions.append(wsToolName,wsSelection,wsAddMedia,wsAddText,wsCopy,wsSplit,wsDelete,wsMore,wsTextPresets);$("#players").before(wsOptions);
const wsGroupOpen=new Map();
try{for(const [key,value] of Object.entries(JSON.parse(localStorage.getItem("studio-property-groups")||"{}")))wsGroupOpen.set(key,!!value)}catch{}
function wsPropertyGroup(section,title,keys,initial){
 const rows=[...new Set(keys.map(key=>section.querySelector(`[data-k="${key}"]`)?.closest(".row")).filter(Boolean))];if(!rows.length)return;
 const details=wsNode("details","ws-property-group"),summary=wsNode("summary","",title);details.dataset.wsGroup=keys[0];
 details.open=wsGroupOpen.get(keys[0])??initial;details.append(summary);rows[0].before(details);details.append(...rows);
 details.addEventListener("toggle",()=>{wsGroupOpen.set(keys[0],details.open);try{localStorage.setItem("studio-property-groups",JSON.stringify(Object.fromEntries(wsGroupOpen)))}catch{}});
}
function wsDecorateLayers(){
 const original=$("#layers"),slot=P?.slots[sel];if(!original||!slot)return;
 const panel=wsNode("div","ws-layer-panel"),head=wsNode("div","ws-layer-panel-head"),stack=wsNode("div","ws-layer-stack");panel.id="wsLayerPanel";stack.role="list";stack.setAttribute("aria-label","Các lớp trong cảnh, trên cùng ở trước");
 head.append(wsNode("strong","","Lớp · Cảnh "+(sel+1)),wsButton("＋ Thêm","Thêm hình hoặc video từ thư viện",()=>$("#tAddL").click()));
 panel.append(head,stack);
 for(let i=slot.layers.length-1;i>=0;i--){
  const layer=slot.layers[i],entry=wsNode("div","ws-layer-entry"),pick=wsButton("","Chọn lớp · Shift + bấm để chọn nhiều",event=>{selectLayer(sel,layer.uid,{reveal:false,extend:event.shiftKey,seek:!event.shiftKey});if(!mode)setMode("layer");else renderStage()});
  entry.dataset.uid=layer.uid;entry.role="listitem";pick.className="ws-layer-select";
  const image=wsNode("img");image.alt="";image.src="/thumb/"+layer.clip?.id+".jpg";
  const label=wsNode("span","ws-layer-label"),name=layer.label||layer.clip?.name||"Chưa chọn nguồn";
  label.append(wsNode("strong","","Lớp "+(i+1)+" · "+name),wsNode("small","",(layer.t0||0).toFixed(2)+"–"+(layer.t1??(slot.b-slot.a)).toFixed(2)+"s trong cảnh"+(layer.keys?.length?" · ◆ Chuyển động":"")));pick.title=name+" · Shift + bấm để chọn nhiều";pick.append(image,label);
  const lock=wsButton(layer.locked?"🔒":"🔓",layer.locked?"Mở khóa lớp":"Khóa lớp",()=>original.querySelector(`.lrow[data-i="${i}"] [data-act="lock"]`)?.click());lock.setAttribute("aria-label",lock.title);lock.setAttribute("aria-pressed",String(!!layer.locked));
  const more=wsButton("•••","Menu Lớp "+(i+1),event=>openLayerMenu(event,sel,layer,event.currentTarget));more.setAttribute("aria-label",more.title);more.setAttribute("aria-haspopup","menu");
  entry.append(pick,lock,more);entry.addEventListener("contextmenu",event=>{event.preventDefault();event.stopPropagation();openLayerMenu(event,sel,layer,pick)});stack.append(entry);
 }
 if(!slot.layers.length)stack.append(wsNode("p","ws-layer-help","Chưa có lớp phụ. Bấm + Thêm để chọn ảnh hoặc video."));
 panel.append(wsNode("p","ws-layer-help","Trên cùng hiển thị phía trước · Shift + bấm chọn nhiều · ••• hoặc chuột phải để thao tác"));
 const heading=wsNode("div","ws-properties-title","Thuộc tính lớp");heading.id="wsPropertiesTitle";original.before(panel,heading);
 for(const row of original.querySelectorAll(".lrow")){
  const section=row.querySelector('[data-layer-section="frame"]');
  wsPropertyGroup(section,"Vị trí & hình dạng",["x","shape","radius"],true);
  wsPropertyGroup(section,"Crop nội dung",["cx"],mode==="crop");
  wsPropertyGroup(section,"Viền & bóng",["bw","sb"],false);
  row.querySelector('[data-layer-tab="frame"]').textContent="Hình & crop";
 }
 wsSync();
}
function wsSync(){
 const slot=P?.slots[sel],layer=slot?.layers[selLayer],count=selectedLayerIds.size;
 const text=mode==="text"&&selText>=0?slot?.texts?.[selText]:null;
 // Thanh chỉ hiện nút dùng được ngay; chưa chọn gì thì nói phải bấm vào đâu. Ở công cụ Chữ thì nói về chữ.
 const textBar=mode==="text"&&(!!text||!layer),picked=!textBar&&!!layer;
 wsToolName.textContent=({layer:"Di chuyển · V",text:"Chữ · T",crop:"Crop · C",fx:"Chuyển động · E"})[mode]||"";wsToolName.hidden=!mode;
 wsSelection.textContent=!slot?"Mở một dự án để bắt đầu chỉnh"
  :textBar?(text?"Chữ: "+(text.text||"").replace(/\s+/g," "):slot.texts?.length?"Bấm vào chữ trên khung để chỉnh":"Cảnh này chưa có chữ")
  :picked?(count>1?count+" lớp đang chọn":"Lớp "+(selLayer+1)+" · "+(layer.label||layer.clip?.name||""))+(layer.locked?" · 🔒 đang khóa":"")
  :slot.layers.length?"Bấm vào ảnh/video phụ trên khung để chỉnh":"Cảnh này chưa có ảnh/video phụ";
 wsSelection.title=wsSelection.textContent;
 wsCopy.hidden=wsMore.hidden=!picked;
 wsSplit.hidden=!picked||!!layer.locked||count>1;
 wsDelete.hidden=!picked||!slot.layers.some(item=>selectedLayerIds.has(item.uid)&&!item.locked);
 wsAddMedia.hidden=!slot||textBar||picked;
 wsAddText.hidden=!textBar||!slot||!!text;
 wsTextPresets.hidden=!text;
 document.querySelectorAll("#wsLayerPanel .ws-layer-entry").forEach(entry=>{const chosen=selectedLayerIds.has(entry.dataset.uid);entry.classList.toggle("selected",chosen);entry.classList.toggle("primary",entry.dataset.uid===selectedLayerId);entry.querySelector(".ws-layer-select").setAttribute("aria-pressed",String(chosen))});
 const heading=$("#wsPropertiesTitle");if(heading)heading.textContent=layer?"Thuộc tính Lớp "+(selLayer+1)+(count>1?" (lớp chính)":""):"Chọn một lớp để chỉnh thuộc tính";
 for(const {trigger,ids} of wsPopovers)trigger.classList.toggle("on",ids.some(id=>$("#"+id).classList.contains("on")));
 wsPoint.disabled=!P;
 for(const id of [...wsCore.map(node=>node.id),...wsPopovers.flatMap(item=>item.ids)]){
  const button=$("#"+id);
  if(!P){button.dataset.wsNoProject="1";button.disabled=true}
  else if(button.dataset.wsNoProject){delete button.dataset.wsNoProject;button.disabled=false}
 }
 if(mode==="crop")$("#layers .primary details[data-ws-group=cx]")?.setAttribute("open","");
}
$("#stage").addEventListener("pointerdown",event=>{if(event.target.closest(".stx"))requestAnimationFrame(wsSync)},true);
$("#texts")?.addEventListener("click",()=>requestAnimationFrame(wsSync));
const wsOriginalRenderSlot=renderSlot;
renderSlot=function(...args){wsOriginalRenderSlot.apply(this,args);wsDecorateLayers();wsSync()};
const wsOriginalSync=syncLayerSelection;
syncLayerSelection=function(...args){wsOriginalSync.apply(this,args);wsSync()};
const wsOriginalMode=setMode;
setMode=function(...args){wsOriginalMode.apply(this,args);wsSync()};
const wsOriginalClear=clearDeletedProject;
clearDeletedProject=function(...args){wsOriginalClear.apply(this,args);wsSync()};
const wsToolObserver=new MutationObserver(()=>wsSync());
for(const {ids} of wsPopovers)for(const id of ids)wsToolObserver.observe($("#"+id),{attributes:true,attributeFilter:["class"]});
const wsOriginalMenu=showLayerMenu;
showLayerMenu=function(event,anchor,title,actions){
 wsOriginalMenu(event,anchor,title,actions);
 if(!title.startsWith("Lớp "))return;
 const buttons=[...layerMenuItems.querySelectorAll("button")];
 for(const [index,label] of [[0,"THUỘC TÍNH"],[3,"THAO TÁC LỚP"]])if(buttons[index])buttons[index].before(wsNode("span","ws-menu-heading",label));
 const bounds=layerMenu.getBoundingClientRect();layerMenu.style.top=Math.max(8,Math.min(parseFloat(layerMenu.style.top),innerHeight-bounds.height-8))+"px";
};
window.addEventListener("resize",()=>{for(const item of wsPopovers)if(item.menu.matches(":popover-open"))item.menu.hidePopover()});
wsSync();

// Bố cục kiểu CapCut: trên là video ↔ bảng chỉnh, dưới là timeline trải hết chiều ngang.
// Hai thanh kéo: ngang (phần trên ↕ timeline) và dọc (video ↔ bảng chỉnh). Nhớ theo máy, bấm đúp về mặc định.
const WS_TIMELINE_MIN=200,WS_TOP_MIN=260,WS_LEFT_MIN=360,WS_RIGHT_MIN=340,WS_VIDEO_MIN=110;
const wsSplitStyle=wsNode("style");
wsSplitStyle.textContent=`
#main{grid-template-rows:minmax(0,1fr) auto var(--ws-tl-h,38vh)}
#tools{grid-column:1;grid-row:1/-1}#left{grid-column:2;grid-row:1;min-width:0;border-right:0}#right{grid-column:3;grid-row:1}
#left #players{flex:1;min-height:0;align-items:center}
.pl video{height:var(--ws-video-h,min(44vh,430px))}
#wsTimeline{grid-column:2/-1;grid-row:3;display:flex;flex-direction:column;min-height:0;min-width:0;border-top:1px solid var(--line)}
#wsTimeline #tlwrap{flex:1;min-height:0}
#wsTimeline #tlwrap:has(#tl:empty)::before{content:"Chưa mở dự án: chọn ở ô Dự án phía trên rồi bấm Mở.";display:block;padding:18px;color:var(--mut)}
.ws-split{position:relative;touch-action:none;user-select:none;outline:none;z-index:6}
.ws-split::after{content:"";position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);border-radius:3px;background:var(--mut);opacity:.7}
.ws-split:hover::after,.ws-split:focus-visible::after,.ws-split.on::after{background:var(--acc);opacity:1}
#wsSplitH{grid-column:2/-1;grid-row:2;height:14px;cursor:row-resize;background:var(--p);border-top:1px solid var(--line)}#wsSplitH::after{width:90px;height:5px}
#wsSplitH:hover,#wsSplitH.on{background:color-mix(in srgb,var(--acc) 16%,var(--p))}
#wsSplitV{grid-column:3;grid-row:1;justify-self:start;width:11px;margin-left:-6px;cursor:col-resize;border-left:1px solid var(--line)}#wsSplitV::after{width:5px;height:90px}
#wsSplitV:hover,#wsSplitV.on{background:color-mix(in srgb,var(--acc) 16%,transparent)}
body.ws-resizing,body.ws-resizing *{cursor:var(--ws-cursor)!important;user-select:none}
`;
document.head.append(wsSplitStyle);
// timeline ra khỏi cột trái, xuống hàng dưới cùng của màn hình
const wsTimeline=wsNode("div");wsTimeline.id="wsTimeline";
wsTimeline.append($("#timelineScrollRow"),$("#mbar"),$("#tlwrap"));
wsTimeline.addEventListener("contextmenu",handleLayerContext,true);
const wsSizes={tl:null,left:null};
try{const saved=JSON.parse(localStorage.getItem("studio-layout")||"{}");for(const key in wsSizes)if(saved[key]>0)wsSizes[key]=+saved[key]}catch{}
const wsSaveSizes=()=>{try{localStorage.setItem("studio-layout",JSON.stringify(wsSizes))}catch{}};
function wsSplitter(id,vertical,label){
 const bar=wsNode("div","ws-split");bar.id=id;bar.tabIndex=0;bar.role="separator";bar.setAttribute("aria-orientation",vertical?"vertical":"horizontal");
 bar.setAttribute("aria-label",label);bar.title=label+" · bấm đúp để về mặc định";return bar;
}
const wsSplitH=wsSplitter("wsSplitH",false,"Kéo lên / xuống để timeline cao / thấp");
const wsSplitV=wsSplitter("wsSplitV",true,"Kéo sang trái / phải để chia lại khung video và bảng chỉnh");
$("#main").append(wsSplitV,wsSplitH,wsTimeline);
function wsFitVideo(){
 // video vừa khít phần trên: cao theo chỗ trống, không tràn bề ngang hai khung
 const left=$("#left"),players=$("#players"),cs=getComputedStyle(players);
 const pad=parseFloat(cs.paddingTop)+parseFloat(cs.paddingBottom),padX=parseFloat(cs.paddingLeft)+parseFloat(cs.paddingRight);
 const extra=Math.max(0,...[...players.querySelectorAll(".pl")].map(pl=>pl.offsetHeight-(pl.querySelector("video")?.offsetHeight||0)));
 const high=players.clientHeight-pad-extra,wide=(players.clientWidth-padX-parseFloat(cs.columnGap||14))/2*16/9;
 document.body.style.setProperty("--ws-video-h",Math.round(Math.max(WS_VIDEO_MIN,Math.min(high,wide)))+"px");
}
function wsApplySizes(){
 const main=$("#main"),tools=$("#tools").offsetWidth,bar=wsSplitH.offsetHeight;
 const widest=main.clientWidth-tools-WS_RIGHT_MIN;
 main.style.gridTemplateColumns=wsSizes.left&&widest>WS_LEFT_MIN?`${tools}px ${Math.round(clamp(wsSizes.left,WS_LEFT_MIN,widest))}px minmax(0,1fr)`:"";
 const tallest=Math.max(WS_TIMELINE_MIN,main.clientHeight-bar-WS_TOP_MIN);
 const tl=wsSizes.tl||Math.round(main.clientHeight*.38);
 main.style.setProperty("--ws-tl-h",Math.round(clamp(tl,WS_TIMELINE_MIN,tallest))+"px");
 document.body.style.setProperty("--ws-video-h","1px");   // co lại trước để đo đúng chỗ trống
 wsFitVideo();
}
const wsRedraw=()=>{buildTL();renderStage()};
function wsResizeTo(vertical,value){
 if(vertical)wsSizes.left=value;else wsSizes.tl=value;
 wsApplySizes();
 // giữ đúng số đang thấy, để kéo ngược lại là đổi ngay (không có đoạn kéo mà đứng yên)
 if(vertical)wsSizes.left=$("#left").offsetWidth;else wsSizes.tl=wsTimeline.offsetHeight;
}
for(const bar of [wsSplitH,wsSplitV]){
 const vertical=bar===wsSplitV,size=()=>vertical?$("#left").offsetWidth:wsTimeline.offsetHeight,sign=vertical?1:-1;
 bar.addEventListener("pointerdown",event=>{
  if(event.button)return;
  event.preventDefault();bar.setPointerCapture(event.pointerId);
  const from=vertical?event.clientX:event.clientY,start=size();let moved=false,frame=0,at=from;
  bar.classList.add("on");document.body.classList.add("ws-resizing");document.body.style.setProperty("--ws-cursor",vertical?"col-resize":"row-resize");
  const step=()=>{frame=0;wsResizeTo(vertical,start+sign*(at-from))};
  const move=ev=>{at=vertical?ev.clientX:ev.clientY;if(Math.abs(at-from)>2)moved=true;if(moved&&!frame)frame=requestAnimationFrame(step)};
  const end=()=>{
   bar.removeEventListener("pointermove",move);bar.removeEventListener("lostpointercapture",end);
   bar.classList.remove("on");document.body.classList.remove("ws-resizing");
   if(frame){cancelAnimationFrame(frame);step()}
   if(moved){wsSaveSizes();wsRedraw()}
  };
  bar.addEventListener("pointermove",move);bar.addEventListener("lostpointercapture",end);
 });
 bar.addEventListener("dblclick",()=>{if(vertical)wsSizes.left=null;else wsSizes.tl=null;wsApplySizes();wsSaveSizes();wsRedraw()});
 bar.addEventListener("keydown",event=>{
  const key=(vertical?{ArrowLeft:-1,ArrowRight:1}:{ArrowUp:1,ArrowDown:-1})[event.key];
  if(!key)return;
  event.preventDefault();event.stopPropagation();wsResizeTo(vertical,size()+key*(event.shiftKey?80:20));wsSaveSizes();wsRedraw();
 });
}
window.addEventListener("resize",()=>{wsApplySizes();wsRedraw()});
new ResizeObserver(()=>wsFitVideo()).observe($("#left"));
wsApplySizes();

// ── Lớp "Người nói": một lớp hiển thị nằm trong danh sách layer của timeline, theo quy tắc ưu tiên z-order.
// Mặc định z = "below_overlay" (trên nền, dưới chữ & icon/lớp phụ); có thể đổi nhanh sang "below_text" (dưới chữ) hoặc "top" (trên cùng).
const TALKER_Z_ORDER=["below_overlay","below_text","top"];
const TALKER_Z_LABEL={below_overlay:"↕ Dưới icon & chữ",below_text:"↕ Trên icon, dưới chữ",top:"↕ Trên cùng"};
const TALKER_Z_CSS={below_overlay:10,below_text:30,top:60};
function talkerZOf(slot){return slot?.talkerPos?.z||P?.talker?.z||"below_overlay"}
function talkerSync(){
 if(!P?.slots)return;const t=P.talker;
 for(const s of P.slots){
  const from=t?Math.max(t.a,s.a):0,to=t?Math.min(t.b,s.b):0;
  if(to-from<.034){delete s.talkerView;continue}
  const p=s.talkerPos||t;
  s.talkerView={uid:"talker",talker:true,z:talkerZOf(s),clip:{id:t.id,path:t.path,name:t.name,w:t.w,h:t.h,in:+(t.in+s.a-t.a).toFixed(3)},x:p.x,y:p.y,w:p.sw,
   t0:from-s.a<.001?0:+(from-s.a).toFixed(3),t1:s.b-to<.001?null:+(to-s.a).toFixed(3),audio:t.audio,vol:t.vol??1,
   opacity:1,anim:"none",shape:"rect",radius:0,cx:50,cy:50,cz:1,bw:0,sb:0,sdx:0,sdy:0,sop:0}
 }
}
function talkerChange(change){histCommit();change();dirty=true;buildTL();renderSlot();histCommit()}
function talkerSet(item,audio){
 talkerChange(()=>{
  for(const s of P.slots){s.layers=(s.layers||[]).filter(layer=>!layer.cutout);delete s.talkerPos}
  const end=total(),length=item.dur>0?Math.min(end,item.dur):end;
  P.talker={id:item.id,path:item.path,name:item.name,w:item.w,h:item.h,dur:item.dur||0,a:0,b:+length.toFixed(3),in:0,x:30,y:72,sw:58,audio:!!audio&&!item.img,vol:1,z:"below_overlay"}
 });
 if(mode!=="layer")setMode("layer")
}
const talkTrackStyle=wsNode("style");talkTrackStyle.textContent=`
.track-heading .talk-act{display:inline-flex;gap:5px;align-items:center;margin-left:8px}
.track-heading .talk-act button{padding:1px 7px;font-size:10.5px;border-radius:6px;background:var(--p2);border:1px solid var(--line);color:var(--fg)}
.track-heading .talk-act button:hover{border-color:var(--acc);color:var(--acc)}
#lanes .bar.talker-bar{background:var(--grad);color:var(--acc-fg);cursor:grab;touch-action:none;user-select:none;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:600;white-space:nowrap;border-radius:7px;height:24px}
#lanes .bar.talker-bar i{position:absolute;top:0;bottom:0;width:9px;cursor:ew-resize;background:#ffffff75}
#lanes .bar.talker-bar i[data-edge=a]{left:0;border-radius:7px 0 0 7px}
#lanes .bar.talker-bar i[data-edge=b]{right:0;border-radius:0 7px 7px 0}
#stage .talker{position:absolute;transform:translate(-50%,-50%);z-index:10;cursor:move;pointer-events:auto;touch-action:none}
#stage .talker>canvas,#stage .talker>img{width:100%;display:block;pointer-events:none}
#stage .talker>video{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}
#stage .talker:hover{outline:2px dashed #ffd60a}
#stage .talker .rz{display:none;position:absolute;right:-7px;top:-7px;width:16px;height:16px;background:#ffd60a;border:2px solid #000;border-radius:4px;cursor:nesw-resize}
#stage .talker:hover .rz{display:block}
body.mode-live #stage .talker{pointer-events:none}
`;
document.head.append(talkTrackStyle);
const talkSceneAt=time=>{const i=P.slots.findIndex(s=>time>=s.a-.001&&time<s.b);return i<0?sel:i};
window.talkerPriority=()=>P?.talker?.z||"below_overlay";
window.renderTalkerTrack=function(el,top,addActions){
 const t=P?.talker;if(!t)return 0;
 const zMode=t.z||"below_overlay";
 if(typeof addActions==="function"){
  const act=wsNode("span","talk-act");
  const zBtn=wsButton(TALKER_Z_LABEL[zMode]||TALKER_Z_LABEL.below_overlay,"Đổi thứ tự ưu tiên hiển thị của Người nói (so với icon/ảnh phụ và chữ)",()=>{
   const next=TALKER_Z_ORDER[(TALKER_Z_ORDER.indexOf(zMode)+1)%TALKER_Z_ORDER.length];
   talkerChange(()=>{P.talker.z=next;for(const s of P.slots)if(s.talkerPos)delete s.talkerPos.z});
   status("Thứ tự Người nói: "+(TALKER_Z_LABEL[next]||next));
  });
  const mBtn=wsButton(t.audio?"🔊 Tiếng":"🔇 Tắt tiếng","Bật/tắt tiếng gốc của clip Người nói",()=>talkerChange(()=>{P.talker.audio=!P.talker.audio}));
  const sBtn=wsButton("Cùng chỗ","Lấy chỗ đứng ở cảnh đang xem cho tất cả các cảnh",()=>{
   const p=P.slots[talkSceneAt(vc.currentTime)].talkerPos||t,place={x:p.x,y:p.y,sw:p.sw};
   talkerChange(()=>{Object.assign(t,place);for(const s of P.slots)delete s.talkerPos});
   status("Người nói đứng cùng một chỗ ở mọi cảnh.");
  });
  const rBtn=wsButton("✕","Xóa người nói khỏi video này",()=>{
   if(confirm("Xóa người nói khỏi video này? (Người vẫn còn trong kho.)"))talkerChange(()=>{delete P.talker;for(const s of P.slots){delete s.talkerPos;delete s.talkerView}});
  });
  act.append(zBtn,mBtn,sBtn,rBtn);
  addActions(act);
 }
 const item=wsNode("div","bar talker-bar");item.id="talkItem";
 item.innerHTML=`<i data-edge="a"></i><em>👤 ${fmt(t.a)} – ${fmt(t.b)}s</em><i data-edge="b"></i>`;
 item.style.cssText=`left:${10+t.a*PXS}px;width:${Math.max(28,(t.b-t.a)*PXS)}px;top:${top}px`;
 item.title=`Người nói (${t.name}) · Kéo để dời, kéo 2 đầu để chỉnh độ dài`;
 item.addEventListener("pointerdown",event=>{
  if(event.button||!P?.talker)return;event.preventDefault();event.stopPropagation();
  const edge=event.target.dataset.edge,from={a:t.a,b:t.b,in:t.in,x:event.clientX},cuts=[0,...P.slots.map(s=>s.b)];
  item.setPointerCapture(event.pointerId);
  finishDrag(item,ev=>{
   const moved=(ev.clientX-from.x)/PXS,snap=value=>{if(ev.altKey)return value;const near=cuts.find(cut=>Math.abs(cut-value)<8/PXS);return near??value};
   const round=value=>+value.toFixed(3);
   if(edge==="a"){const a=clamp(snap(from.a+moved),Math.max(0,from.a-from.in),from.b-.3);t.a=round(a);t.in=round(from.in+a-from.a)}
   else if(edge==="b")t.b=round(clamp(snap(from.b+moved),from.a+.3,Math.min(total(),t.dur>0?from.a+t.dur-from.in:total())));
   else{const length=from.b-from.a,a=clamp(snap(from.a+moved),0,Math.max(0,total()-length));t.a=round(a);t.b=round(a+length)}
   talkerSync();
   item.style.left=(10+t.a*PXS)+"px";item.style.width=Math.max(28,(t.b-t.a)*PXS)+"px";
   item.querySelector("em").textContent=`👤 ${fmt(t.a)} – ${fmt(t.b)}s`;
   status(`Người nói: giây ${fmt(t.a)} đến ${fmt(t.b)}`);
  },()=>{dirty=true;buildTL();renderSlot()});
 });
 el.append(item);
 return LANE_H+4;
};
const talkerBaseTL=buildTL;
buildTL=function(){talkerSync();return talkerBaseTL.apply(this,arguments)};
const talkerBaseSave=save;
save=function(){talkerSync();return talkerBaseSave.apply(this,arguments)};
const talkFigure=wsNode("div","talker"),talkVideo=wsNode("video"),talkImage=wsNode("img"),talkGrip=wsNode("div","rz");
const talkCanvas=wsNode("canvas"),talkScratch=wsNode("canvas"),talkRead=talkScratch.getContext("2d",{willReadFrequently:true}),talkDraw=talkCanvas.getContext("2d");
let talkPixels,lastTalkFrame=-1;
talkVideo.crossOrigin="anonymous";
talkVideo.muted=true;talkVideo.playsInline=true;talkVideo.preload="auto";talkImage.alt="";talkFigure.title="Kéo để đổi chỗ người ở cảnh này; kéo ô vàng để đổi cỡ";
talkVideo.addEventListener("error",()=>{if(P?.talker&&talkVideo.isConnected)status("Không mở được nền trong suốt của Người nói. Thử tách nền lại từ clip gốc.")});
function paintTalker(){
 if(talkVideo.readyState<2||talkVideo.seeking||talkVideo.currentTime===lastTalkFrame)return;
 const w=talkVideo.videoWidth/2,h=talkVideo.videoHeight;
 if(!w||!h)return;
 if(!talkPixels||talkCanvas.width!==w||talkCanvas.height!==h){
  talkCanvas.width=w;talkCanvas.height=h;talkScratch.width=w*2;talkScratch.height=h;
  talkPixels=talkDraw.createImageData(w,h);
 }
 // The preview has color on the left and the original opacity on the right.
 talkRead.drawImage(talkVideo,0,0);
 const packed=talkRead.getImageData(0,0,w*2,h).data,pixels=talkPixels.data;
 for(let y=0;y<h;y++){
  const left=y*w*8,right=left+w*4;
  for(let x=0;x<w*4;x+=4){
   const i=y*w*4+x,alpha=packed[right+x+1];
   pixels[i]=packed[left+x];pixels[i+1]=packed[left+x+1];pixels[i+2]=packed[left+x+2];
   pixels[i+3]=alpha<4?0:alpha>251?255:alpha;
  }
 }
 talkDraw.putImageData(talkPixels,0,0);lastTalkFrame=talkVideo.currentTime;
}
function talkerTick(){
 requestAnimationFrame(talkerTick);
 const t=P?.talker,stage=$("#stage");
 const time=vc.currentTime;
 if(!t||!stage.offsetParent||time<t.a-.001||time>=t.b){if(!talkVideo.paused)talkVideo.pause();talkFigure.remove();return}
 const picture=isImg(t.path);
 const talkKey=(t.id||"")+"|"+(t.path||"");
 if(talkFigure.dataset.id!==talkKey){
  talkFigure.dataset.id=talkKey;const id=encodeURIComponent(t.id||"talker"),pq=t.path?"?path="+encodeURIComponent(t.path):"";
  talkDraw.clearRect(0,0,talkCanvas.width,talkCanvas.height);lastTalkFrame=-1;
  if(picture){talkVideo.pause();talkVideo.removeAttribute("src");talkVideo.load();talkFigure.replaceChildren(talkImage,talkGrip);talkImage.src="/media/"+id+".png"+pq}
  else{talkFigure.replaceChildren(talkCanvas,talkVideo,talkGrip);talkVideo.src="/talker-preview/"+id+".mp4"+pq}
 }
 if(talkFigure.parentNode!==stage)stage.append(talkFigure);
 const activeSlot=P.slots[talkSceneAt(time)];
 const p=activeSlot?.talkerPos||t;
 talkFigure.style.zIndex=String(TALKER_Z_CSS[talkerZOf(activeSlot)]??10);
 talkFigure.style.left=p.x+"%";talkFigure.style.top=p.y+"%";talkFigure.style.width=p.sw+"%";
 if(picture)return;
 const want=t.in+time-t.a;talkVideo.muted=!(playing&&t.audio&&!lastPrev);talkVideo.volume=Math.min(1,t.vol??1);
 if(playing){if(Math.abs(talkVideo.currentTime-want)>.25)talkVideo.currentTime=want;if(talkVideo.paused)talkVideo.play().catch(()=>{})}
 else{if(!talkVideo.paused)talkVideo.pause();if(!talkVideo.seeking&&Math.abs(talkVideo.currentTime-want)>.05)talkVideo.currentTime=want}
 paintTalker();
}
talkFigure.addEventListener("pointerdown",event=>{
 if(event.button||!P?.talker)return;event.preventDefault();event.stopPropagation();
 const t=P.talker,index=talkSceneAt(vc.currentTime),slot=P.slots[index],now=slot.talkerPos||t,from={x:now.x,y:now.y,sw:now.sw,px:event.clientX,py:event.clientY};
 const resize=event.target===talkGrip,rect=$("#stage").getBoundingClientRect();
 talkFigure.setPointerCapture(event.pointerId);
 finishDrag(talkFigure,ev=>{
  const dx=(ev.clientX-from.px)/rect.width*100,dy=(ev.clientY-from.py)/rect.height*100,round=value=>+value.toFixed(2);
  slot.talkerPos=resize?{x:from.x,y:from.y,sw:round(clamp(from.sw+dx*2,12,200))}:{x:round(clamp(from.x+dx,-20,120)),y:round(clamp(from.y+dy,-20,120)),sw:from.sw}
 },()=>{dirty=true;buildTL();status(`Đã đổi chỗ người nói ở cảnh ${index+1}.`)})
});
talkFigure.addEventListener("click",event=>event.stopPropagation());
requestAnimationFrame(talkerTick);
if(P)buildTL();
