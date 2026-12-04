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
#wsOptions button{font-size:11px;padding:4px 8px}button:disabled{cursor:default;opacity:.45}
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
const wsPreview=wsToolGroup("wsPreviewTool","▷","Xem thử",["tPrevScene","tFrame"]);
const wsScene=wsToolGroup("wsSceneTool","✂","Cảnh",["tSplit","tMerge","tRestore"]);
const wsTools=$("#tools"),wsHistory=wsNode("div","ws-history");wsHistory.append($("#tUndo"),$("#tRedo"));
const wsCore=["tMoveL","tMoveT","tCrop","tFx"].map(id=>$("#"+id));
const wsBottom=wsNode("div","ws-bottom");wsBottom.append(wsHistory);
wsTools.replaceChildren(...wsCore,wsNode("hr"),$("#tAI"),wsAdd,wsPreview,wsScene,wsBottom);
$("#tMoveL span").textContent="Di chuyển";$("#tMoveT span").textContent="Chữ";$("#tFx span").textContent="Chuyển động";
$("#tPrevScene span").textContent="Xem trước cảnh (P)";$("#tFrame span").textContent="Xem khung hình (F)";
for(const [id,label] of Object.entries({tAddL:"Ảnh / video phụ",tAddT:"Khối chữ mới",tCopy:"Chép chữ từ video mẫu",tSplit:"Chia đôi cảnh",tMerge:"Gộp các cảnh",tRestore:"Khôi phục điểm cắt",tAI:"AI Đạo diễn"}))$("#"+id+" span").textContent=label;
const wsOptions=wsNode("div");wsOptions.id="wsOptions";wsOptions.setAttribute("aria-label","Thao tác lớp đang chọn");
const wsToolName=wsNode("span"),wsSelection=wsNode("span");wsToolName.id="wsToolName";wsSelection.id="wsSelection";
const wsCopy=wsButton("Nhân bản","Nhân bản các lớp đang chọn",()=>{const slot=P?.slots[sel];if(slot)duplicateLayers(slot,slot.layers.filter(layer=>selectedLayerIds.has(layer.uid)))});
const wsSplit=wsButton("Chia lớp","Chia lớp đang chọn tại kim đỏ",()=>{const slot=P?.slots[sel],layer=slot?.layers[selLayer];if(layer)openLayerSplit(slot,layer)});
const wsMore=wsButton("•••","Thuộc tính và thao tác khác của lớp",event=>{const layer=P?.slots[sel]?.layers[selLayer];if(layer)openLayerMenu(event,sel,layer,event.currentTarget)});
wsMore.setAttribute("aria-label",wsMore.title);wsMore.setAttribute("aria-haspopup","menu");
const wsTextPresets=wsButton("✦ Mẫu chữ","Chọn hiệu ứng chữ có hình minh họa hoặc lưu kiểu chữ đang chọn",()=>$("#voiceTextEffect")?.click());
wsOptions.append(wsToolName,wsSelection,wsCopy,wsSplit,wsMore,wsTextPresets);$("#players").before(wsOptions);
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
 wsToolName.textContent=({layer:"Di chuyển · V",text:"Chữ · T",crop:"Crop · C",fx:"Chuyển động · E"})[mode]||"Chọn lớp";
 wsSelection.textContent=layer?(count>1?count+" lớp đang chọn":"Lớp "+(selLayer+1)+" · "+(layer.label||layer.clip?.name||"")):"Chọn lớp trên khung hoặc trong bảng Lớp";wsSelection.title=wsSelection.textContent;
 wsCopy.disabled=!layer;wsSplit.disabled=!layer||layer.locked||count>1;wsMore.disabled=!layer;
 wsTextPresets.hidden=mode!=="text";wsTextPresets.disabled=mode!=="text"||selText<0||!slot?.texts?.[selText];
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
