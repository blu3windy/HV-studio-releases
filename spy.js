"use strict";
const $=selector=>document.querySelector(selector);
const CUSTOM_KEY="cs_spy_custom_v1",STATE_KEY="cs_spy_state_v1";
const esc=value=>String(value??"").replace(/[&<>"']/g,char=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
let custom=[],state={},undoAction=null,toastTimer,agentAds=[],testedAds={},cloneBusy=false;
function notify(message,undo=null){
 clearTimeout(toastTimer);undoAction=undo;$("#toast span").textContent=message;$("#undoButton").hidden=!undo;$("#toast").hidden=false;
 toastTimer=setTimeout(()=>{$("#toast").hidden=true;undoAction=null},9000);
}
try{
 const stored=JSON.parse(localStorage.getItem(CUSTOM_KEY)||"[]");if(!Array.isArray(stored))throw Error();
 custom=stored.map(validateAd);
 const saved=JSON.parse(localStorage.getItem(STATE_KEY)||"{}");
 if(saved&&typeof saved==="object"&&!Array.isArray(saved))state=Object.fromEntries(Object.entries(saved).filter(([id,value])=>/^\d+$/.test(id)&&["vault","trash"].includes(value)));
}catch{notify("Không đọc được một phần dữ liệu đã lưu. Bản lưu cũ vẫn còn trong trình duyệt.")}
function allAds(){
 const ads=new Map(SPY_SEED.map(ad=>[ad.id,ad]));
 for(const ad of agentAds)ads.set(ad.id,{...ads.get(ad.id),...ad});
 for(const ad of custom)ads.set(ad.id,{...ads.get(ad.id),...ad,custom:true});
 return [...ads.values()];
}
function sourceInfo(ad){
 const parseInstagram=value=>{
  try{const url=new URL(value),match=url.pathname.match(/^\/(p|reel|reels|tv)\/([A-Za-z0-9_-]+)\/?$/);if(url.protocol==="https:"&&["instagram.com","www.instagram.com","m.instagram.com"].includes(url.hostname)&&match)return "https://www.instagram.com/"+(match[1]==="reels"?"reel":match[1])+"/"+match[2]+"/"}catch{}
  return null;
 };
 const platform=String(ad.platform||"").toLowerCase(),direct=parseInstagram(ad.sourceUrl),note=String(ad.note||""),legacy=!platform&&(/^instagram /i.test(ad.page||"")||/^\[instagram/i.test(note));
 if(platform==="instagram"||direct||legacy){
  const links=note.match(/https:\/\/(?:www\.|m\.)?instagram\.com\/(?:p|reel|reels|tv)\/[A-Za-z0-9_-]+\/?/g)||[];
  return {platform:"instagram",url:direct||links.map(parseInstagram).find(Boolean)||null};
 }
 if(platform==="youtube"||/^https?:\/\/(?:www\.|m\.)?(?:youtube\.com|youtu\.be)\//i.test(String(ad.sourceUrl||""))){
  return {platform:"youtube",url:ad.sourceUrl||null};
 }
 if(platform==="tiktok"||/^https?:\/\/(?:www\.|m\.|ads\.)?tiktok\.com\//i.test(String(ad.sourceUrl||""))){
  return {platform:"tiktok",url:ad.sourceUrl||null};
 }
 return {platform:"facebook",url:"https://www.facebook.com/ads/library/?id="+encodeURIComponent(ad.id)};
}
function validDate(value){return typeof value==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&!Number.isNaN(Date.parse(value))&&new Date(value).toISOString().slice(0,10)===value}
function validateAd(ad){
 if(!ad||typeof ad!=="object"||!/^\d+$/.test(String(ad.id||"")))throw Error("Library ID phải là một dãy số.");
 if(typeof ad.page!=="string"||!ad.page.trim()||typeof ad.hook!=="string"||!ad.hook.trim())throw Error("Mỗi quảng cáo cần tên page và nội dung hook.");
 if(!validDate(ad.start)||ad.end&&!validDate(ad.end))throw Error("Ngày bắt đầu hoặc kết thúc không hợp lệ.");
 if(ad.end&&ad.end<ad.start)throw Error("Ngày kết thúc phải sau ngày bắt đầu.");
 if(!["Active","Inactive","Unknown"].includes(ad.status))throw Error("Trạng thái quảng cáo không hợp lệ.");
 const variants=ad.variants==null||ad.variants===""?null:Number(ad.variants);
 if(variants!=null&&(!Number.isInteger(variants)||variants<1))throw Error("Số biến thể phải là số nguyên lớn hơn 0.");
 const source=sourceInfo(ad);
 return {id:String(ad.id),page:ad.page.trim(),pageId:String(ad.pageId||""),topic:String(ad.topic||"Khác"),status:ad.status,start:ad.start,end:ad.end||null,variants,hook:ad.hook.trim(),cta:String(ad.cta||""),note:String(ad.note||""),platform:source.platform,sourceUrl:source.url};
}
function persist(nextCustom,nextState){
 const previousCustom=localStorage.getItem(CUSTOM_KEY),previousState=localStorage.getItem(STATE_KEY);
 try{localStorage.setItem(CUSTOM_KEY,JSON.stringify(nextCustom));localStorage.setItem(STATE_KEY,JSON.stringify(nextState))}
 catch(error){
  try{if(previousCustom===null)localStorage.removeItem(CUSTOM_KEY);else localStorage.setItem(CUSTOM_KEY,previousCustom);if(previousState===null)localStorage.removeItem(STATE_KEY);else localStorage.setItem(STATE_KEY,previousState)}catch{}
  throw Error("Chưa lưu được vào trình duyệt. Hãy xuất dữ liệu để sao lưu và kiểm tra dung lượng trình duyệt.");
 }
 custom=nextCustom;state=nextState;
}
function formatDate(date){return date?date.split("-").reverse().join("/"):"—"}
function days(ad){const end=ad.end?Date.parse(ad.end):Date.now();return Math.max(0,Math.floor((end-Date.parse(ad.start))/86400000))}
function fillFilters(){
 const ads=allAds(),page=$("#pageFilter"),topic=$("#topicFilter"),beforePage=page.value,beforeTopic=topic.value;
 const names=[...new Set(ads.map(ad=>ad.page))].sort((a,b)=>a.localeCompare(b));
 page.replaceChildren(new Option("Tất cả page",""),...names.map(name=>new Option(name,name)));
 topic.replaceChildren(new Option("Tất cả chủ đề",""),...[...new Set(ads.map(ad=>ad.topic||"Khác"))].sort().map(name=>new Option(name,name)));
 page.value=beforePage;topic.value=beforeTopic;
 $("#pageNames").replaceChildren(...names.map(name=>new Option(name,name)));
}
let view="all";
function readQuery(){
 const query=new URLSearchParams(location.search);
 view=["all","vault","trash"].includes(query.get("view"))?query.get("view"):"all";
 for(const [key,id] of [["page","pageFilter"],["status","statusFilter"],["topic","topicFilter"],["sort","sort"]]){
  const node=$("#"+id),value=query.get(key)|| (key==="sort"?"recent":"");
  node.value=[...node.options].some(option=>option.value===value)?value:(key==="sort"?"recent":"");
 }
 $("#search").value=query.get("q")||"";
}
function writeQuery(){
 const keepTab=new URLSearchParams(location.search).get("tab");
 const url=new URL(location);url.search="";
 if(keepTab)url.searchParams.set("tab",keepTab);
 for(const [key,value] of [["view",view==="all"?"":view],["page",$("#pageFilter").value],["status",$("#statusFilter").value],["topic",$("#topicFilter").value],["sort",$("#sort").value==="recent"?"":$("#sort").value],["q",$("#search").value.trim()]])if(value)url.searchParams.set(key,value);
 history.replaceState(null,"",url);
}
function filtered(){
 const page=$("#pageFilter").value,status=$("#statusFilter").value,topic=$("#topicFilter").value,query=$("#search").value.trim().toLocaleLowerCase();
 const ads=allAds().filter(ad=>{
  const saved=state[ad.id];
  if(view==="all"&&saved||view==="vault"&&saved!=="vault"||view==="trash"&&saved!=="trash")return false;
  return (!page||ad.page===page)&&(!status||ad.status===status)&&(!topic||ad.topic===topic)&&(!query||[ad.id,ad.page,ad.hook,ad.cta,ad.note,ad.topic].join(" ").toLocaleLowerCase().includes(query));
 });
 const sort=$("#sort").value;
 return ads.sort((a,b)=>sort==="longest"?days(b)-days(a):sort==="variants"?(b.variants||0)-(a.variants||0):sort==="brand"?a.page.localeCompare(b.page):b.start.localeCompare(a.start));
}
function card(ad){
 const saved=state[ad.id]==="vault",inTrash=state[ad.id]==="trash",active=ad.status==="Active",initials=ad.page.split(/\s+/).map(word=>word[0]).slice(0,2).join("").toUpperCase();
 const id=esc(ad.id),long=ad.hook.length>180;
 return `<article class="ad-card${saved?" saved":""}" data-id="${id}">
 <div class="card-head"><span class="brand-icon" aria-hidden="true">${esc(initials)}</span><div class="brand-info"><h3>${esc(ad.page)}</h3><small>${esc(ad.topic)}${ad.custom?" · Tự thêm":""}</small></div><span class="badge ${active?"active":"inactive"}">${ad.status==="Unknown"?"Chưa xác định":active?"Đang chạy":"Đã tắt"}</span></div>
 <div class="card-facts"><span>${days(ad)} ngày chạy</span><span>${ad.variants?ad.variants+" biến thể":"Chưa rõ số biến thể"}</span>${ad.media?.length?"<span class=\"local-media-badge\">Đã lưu media · "+ad.media.length+"</span>":""}${ad.end?"<span>Kết thúc "+formatDate(ad.end)+"</span>":""}</div>
 <p class="hook${long?" clamped":""}">${esc(ad.hook)}</p>${long?'<button class="expand-hook" data-action="expand" aria-expanded="false">Xem toàn bộ hook</button>':""}
 ${ad.note?'<div class="card-note">'+esc(ad.note)+'</div>':""}
 <div class="card-footer"><div class="card-meta"><span>Bắt đầu <strong>${formatDate(ad.start)}</strong></span><span title="CTA: ${esc(ad.cta||"Chưa ghi")}">CTA <strong>${esc(ad.cta||"Chưa ghi")}</strong></span></div>
 <div class="card-actions"><button class="primary open-ad" data-action="open" title="Xem quảng cáo ngay tại đây">Xem quảng cáo</button>
 <button class="vote-ad vote-up" data-action="save" aria-pressed="${saved}" aria-label="${saved?"Bỏ lưu ý tưởng":"Lưu ý tưởng"}" title="${saved?"Bỏ lưu khỏi Kho sáng tạo":"Lưu vào Kho sáng tạo"}">👍</button>
 <button class="vote-ad vote-down" data-action="reject" aria-pressed="${inTrash}" aria-label="${inTrash?"Khôi phục quảng cáo":"Loại quảng cáo"}" title="${inTrash?"Khôi phục về bộ sưu tập":"Loại quảng cáo"}">👎</button>
 ${inTrash&&ad.custom?'<button class="delete-ad" data-action="delete" aria-label="Xóa vĩnh viễn quảng cáo" title="Xóa vĩnh viễn quảng cáo tự thêm">🗑</button>':""}</div></div></article>`;
}
function render(){
 const all=allAds(),available=all.filter(ad=>state[ad.id]!=="trash"),list=filtered();
 const counts={all:all.filter(ad=>!state[ad.id]).length,vault:all.filter(ad=>state[ad.id]==="vault").length,trash:all.filter(ad=>state[ad.id]==="trash").length};
 $("#stats").innerHTML=[[Object.keys(testedAds).length,"Ý tưởng đã test thử"],[available.filter(ad=>ad.status==="Active").length,"Đang chạy · theo dữ liệu lưu"],[counts.vault,"Ý tưởng đã lưu"],[new Set(available.map(ad=>ad.page)).size,"Thương hiệu theo dõi"]].map(([count,label])=>`<div class="stat"><span>${label}</span><strong>${count}</strong></div>`).join("");
 document.querySelectorAll("#viewTabs button").forEach(button=>{button.classList.toggle("active",button.dataset.view===view);button.setAttribute("aria-current",button.dataset.view===view?"page":"false");button.querySelector("span").textContent=counts[button.dataset.view]});
 $("#resultCount").textContent=`${list.length} / ${counts[view]} quảng cáo${view==="vault"?" đã lưu":view==="trash"?" đã loại":" chờ duyệt"}`;
 const filteredOut=!!($("#pageFilter").value||$("#statusFilter").value||$("#topicFilter").value||$("#search").value.trim());
 $("#cards").innerHTML=list.length?list.map(card).join(""):`<div class="empty"><h3>${filteredOut?"Không tìm thấy quảng cáo":view==="vault"?"Chưa lưu ý tưởng nào":view==="trash"?"Chưa loại quảng cáo nào":"Đã duyệt hết quảng cáo"}</h3><p>${filteredOut?"Thử từ khóa khác hoặc đặt lại bộ lọc.":view==="vault"?"Bấm 👍 trên quảng cáo có hook hoặc cách thể hiện bạn muốn học.":view==="trash"?"Các quảng cáo đã loại sẽ ở đây để khôi phục khi cần.":"Quảng cáo đã duyệt nằm trong mục Đã lưu hoặc Đã loại. Bạn có thể thêm quảng cáo mới để duyệt tiếp."}</p><button data-empty="${filteredOut?"reset":view==="vault"||view==="trash"?"all":"add"}">${filteredOut?"Đặt lại bộ lọc":view==="vault"||view==="trash"?"Về Chờ duyệt":"Thêm quảng cáo"}</button></div>`;
 writeQuery();updatePreviewVotes();
}
function resetFilters(){for(const id of ["pageFilter","statusFilter","topicFilter","search"])$("#"+id).value="";$("#sort").value="recent";render()}
function setState(id,value){
 const previous=state[id],next={...state};if(value)next[id]=value;else delete next[id];
 try{persist(custom,next);render();notify(value==="vault"?"Đã lưu ý tưởng.":value==="trash"?"Đã chuyển quảng cáo vào mục Đã loại.":"Đã đưa quảng cáo về Chờ duyệt.",()=>{const rollback={...state};if(previous)rollback[id]=previous;else delete rollback[id];persist(custom,rollback);render();notify("Đã hoàn tác.")});return true}catch(error){notify(error.message);return false}
}
let adWindow=null;
let previewAd=null,previewIndex=0,previewVoting=false,previewTransition=0;
const previewDialog=$("#previewDialog");
function resetPreviewTransition(){
 previewTransition++;previewVoting=false;
 for(const node of [$(".preview-layout"),$("#previewDone")])for(const animation of node.getAnimations())animation.cancel();
 for(const id of ["previewLike","previewReject","previewFacebook"])$("#"+id).disabled=false;
}
function stopPreview(){for(const video of $("#previewMedia").querySelectorAll("video")){video.pause();video.removeAttribute("src");video.load()}$("#previewMedia").replaceChildren()}
function openPreview(ad,{continuing=false}={}){
 if(!continuing){resetPreviewTransition();$("#previewFeedback").textContent="";$("#previewFeedback").className="preview-feedback"}
 $(".preview-layout").hidden=false;$("#previewDone").hidden=true;
 previewAd=ad;previewIndex=0;
 $("#previewTitle").textContent=ad.page;$("#previewHook").textContent=ad.hook;$("#previewNote").textContent=ad.note||"";
 const source=sourceInfo(ad),instagram=source.platform==="instagram";
 $("#previewMeta").textContent=(instagram?"Instagram Post ID ":"Library ID ")+ad.id+" · "+ad.topic+" · "+(instagram?"Ngày đăng ":"Bắt đầu ")+formatDate(ad.start);
 $("#previewFacebook").textContent=instagram?"Xem trên Instagram ⧉":"Xem trên Facebook ⧉";
 $("#previewFacebook").title=source.url||"Chưa có link nguồn gốc";$("#previewFacebook").disabled=!source.url;
 const copyTarget=ad.inputUrl||source.url||"";$("#previewCopyLink").disabled=!copyTarget;$("#previewCopyLink").title=copyTarget?"Chép đúng link bạn đã dán vào":"Chưa có link";
 if(!previewDialog.open)previewDialog.showModal();showPreviewMedia();updatePreviewVotes();
}
function updatePreviewVotes(){
 if(!previewAd)return;
 $("#previewLike").setAttribute("aria-pressed",String(state[previewAd.id]==="vault"));
 $("#previewReject").setAttribute("aria-pressed",String(state[previewAd.id]==="trash"));
 $("#previewLike").title=state[previewAd.id]==="vault"?"Bỏ lưu ý tưởng":"Lưu vào Kho sáng tạo";
 $("#previewReject").title=state[previewAd.id]==="trash"?"Khôi phục về Chờ duyệt":"Loại quảng cáo";
 updateCloneAction();
}
function updateCloneAction(){
 const file=previewAd?.media?.[previewIndex],ready=file?.kind==="video"&&file.url?.endsWith(".mp4");
 $("#previewFolder").disabled=!file?.url?.startsWith("/spy-media/");
 $(".clone-action").hidden=!previewAd;
 $("#previewClone").disabled=cloneBusy||previewVoting||!ready;
 $("#previewClone").textContent=cloneBusy?"Đang cắt cảnh và ghép clip…":"Dựng theo trong Studio ↗";
 $("#previewCloneHint").textContent=ready?(testedAds[previewAd.id]?"Ý tưởng này đã được đưa sang Studio.":"Tạo dự án thành công sẽ tính 1 ý tưởng đã test thử."):"Chọn video MP4 đã lưu để dựng theo.";
 $("#previewProjectLink").hidden=true;
}
$("#previewFolder").onclick=async()=>{
 const file=previewAd?.media?.[previewIndex];if(!file?.url?.startsWith("/spy-media/"))return;
 try{
  const response=await fetch("/api/spy/open-folder",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({file:decodeURIComponent(file.url.slice("/spy-media/".length))})});
  const result=await response.json();if(!response.ok||result.error)throw Error(result.error||"Không mở được thư mục.");
 }catch(error){$("#previewCloneHint").textContent=error.message}
};
$("#previewClone").onclick=async()=>{
 const ad=previewAd,file=ad?.media?.[previewIndex];if(cloneBusy||previewVoting||file?.kind!=="video"||!file.url?.endsWith(".mp4"))return;
 const studio=window.open("about:blank","_blank");
 cloneBusy=true;updateCloneAction();
 try{
  const response=await fetch("/api/spy/clone",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:ad.id,mediaFile:file.url.slice("/spy-media/".length),product:(()=>{try{return localStorage.getItem("studioProduct")||""}catch(e){return ""}})()})});
  const result=await response.json();if(!response.ok||result.error)throw Error(result.error||"Không tạo được dự án.");
  await refreshTestedAds();
  const target="/?open="+encodeURIComponent(result.project);
  if(studio&&!studio.closed){studio.location.href=target;try{studio.opener=null;studio.focus()}catch{}}
  if(previewAd?.id===ad.id){const link=$("#previewProjectLink");link.href=target;link.hidden=false;$("#previewCloneHint").textContent=result.reused?"Đã mở lại dự án hiện có; không cộng trùng.":"Đã tạo dự án và ghi nhận ý tưởng đã test thử."}
 }catch(error){if(studio&&!studio.closed)studio.close();if(previewAd?.id===ad.id)$("#previewCloneHint").textContent=error.message}
 finally{cloneBusy=false;const current=previewAd?.media?.[previewIndex];$("#previewClone").disabled=previewVoting||current?.kind!=="video"||!current?.url?.endsWith(".mp4");$("#previewClone").textContent="Dựng theo trong Studio ↗"}
};
function showPreviewMedia(){
 stopPreview();const files=previewAd.media||[],file=files[previewIndex];
 updateCloneAction();
 $(".preview-nav").hidden=files.length<2;$("#mediaPosition").textContent=files.length?(previewIndex+1)+" / "+files.length:"";
 $("#previousMedia").disabled=previewIndex===0;$("#nextMedia").disabled=previewIndex>=files.length-1;
 if(!file){const empty=document.createElement("p");empty.className="preview-empty";empty.textContent="Quảng cáo này chưa có video/ảnh được lưu. AI sẽ bổ sung khi tải được từ nguồn.";$("#previewMedia").append(empty);return}
 const node=document.createElement(file.kind==="video"?"video":"img");node.src=file.url;
 if(file.kind==="video"){node.controls=true;node.playsInline=true;node.autoplay=true;node.preload="auto"}else node.alt="Media quảng cáo của "+previewAd.page;
 node.onerror=()=>{stopPreview();const message=document.createElement("p");message.className="preview-empty";message.textContent="Không đọc được media đã lưu. Agent cần kiểm tra lại file của quảng cáo này.";$("#previewMedia").append(message)};
 $("#previewMedia").append(node);
 if(file.kind==="video")node.play().catch(error=>{
  if(error.name!=="NotAllowedError"||!node.isConnected||!previewDialog.open)return;
  const retry=document.createElement("button");retry.className="preview-play-retry";retry.textContent="▶ Phát video";retry.title="Trình duyệt cần bấm để cho phép phát âm thanh";
  retry.onclick=()=>{node.play().then(()=>retry.remove()).catch(()=>{})};node.addEventListener("playing",()=>retry.remove(),{once:true});$("#previewMedia").append(retry);
 });
}
$("#closePreview").onclick=()=>previewDialog.close();previewDialog.addEventListener("close",()=>{resetPreviewTransition();stopPreview();previewAd=null});
$("#previousMedia").onclick=()=>{if(previewIndex>0){previewIndex--;showPreviewMedia()}};
$("#nextMedia").onclick=()=>{if(previewIndex<(previewAd.media||[]).length-1){previewIndex++;showPreviewMedia()}};
async function voteAndAdvance(kind){
 if(!previewAd||previewVoting||cloneBusy)return;
 const ad=previewAd,before=filtered(),index=before.findIndex(item=>item.id===ad.id);
 const candidates=(index<0?before:[...before.slice(index+1),...before.slice(0,index)]).map(item=>item.id);
 const value=kind==="like"?(state[ad.id]==="vault"?"":"vault"):(state[ad.id]==="trash"?"":"trash");
 previewVoting=true;const token=++previewTransition;
 for(const id of ["previewLike","previewReject","previewFacebook"])$("#"+id).disabled=true;
 try{
  if(!setState(ad.id,value)){$("#previewFeedback").textContent=$("#toast span").textContent;return}
  const feedback=$("#previewFeedback");feedback.className="preview-feedback "+(kind==="like"?"is-like":"is-dislike");
  feedback.textContent=value==="vault"?"👍 Đã lưu ý tưởng":value==="trash"?"👎 Đã loại quảng cáo":"↶ Đã đưa về Chờ duyệt";
  for(const video of $("#previewMedia").querySelectorAll("video"))video.pause();
  const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches,direction=kind==="like"?1:-1,pane=$(".preview-layout");
  const exit=pane.animate([{opacity:1,transform:"translateX(0)"},{opacity:0,transform:`translateX(${direction*35}px)`}],{duration:reduced?0:160,easing:"ease-in",fill:"forwards"});
  await exit.finished.catch(()=>{});
  if(token!==previewTransition||!previewDialog.open)return;
  const remaining=filtered(),next=candidates.map(id=>remaining.find(item=>item.id===id)).find(Boolean);
  let incoming;
  if(next){
   openPreview(next,{continuing:true});incoming=pane;
   feedback.textContent+=" · Còn "+remaining.length+" quảng cáo trong danh sách";
  }else{
   stopPreview();previewAd=null;$(".clone-action").hidden=true;pane.hidden=true;$("#previewDone").hidden=false;
   $("#previewTitle").textContent="Đã duyệt xong";incoming=$("#previewDone");
  }
  exit.cancel();
  const enter=incoming.animate([{opacity:0,transform:`translateX(${-direction*24}px)`},{opacity:1,transform:"translateX(0)"}],{duration:reduced?0:180,easing:"ease-out"});
  await enter.finished.catch(()=>{});
 }finally{
  if(token===previewTransition){
   previewVoting=false;for(const id of ["previewLike","previewReject","previewFacebook"])$("#"+id).disabled=false;if(previewAd)$("#previewFacebook").disabled=!sourceInfo(previewAd).url;updateCloneAction();
   if(previewDialog.open)$(previewAd?(kind==="like"?"#previewLike":"#previewReject"):"#finishPreview").focus({preventScroll:true});
  }
 }
}
$("#previewLike").onclick=()=>voteAndAdvance("like");
$("#previewReject").onclick=()=>voteAndAdvance("dislike");
$("#finishPreview").onclick=()=>previewDialog.close();
$("#previewFacebook").onclick=()=>{if(previewAd)openAdWindow(previewAd)};
$("#previewCopyLink").onclick=async()=>{
 if(!previewAd)return;
 const link=previewAd.inputUrl||sourceInfo(previewAd).url||"";if(!link)return;
 try{await navigator.clipboard.writeText(link);notify("Đã copy link gốc.")}catch{notify("Không copy được; hãy copy thủ công: "+link)}
};
function openAdWindow(ad){
 const url=sourceInfo(ad).url;if(!url){notify("Bài này chưa có link nguồn gốc hợp lệ.");return}
 if(adWindow&&!adWindow.closed){
  try{adWindow.location.href=url;adWindow.focus();return}catch{}
 }
 const width=Math.min(1100,Math.max(360,Math.floor(screen.availWidth*.72))),height=Math.min(900,Math.max(400,screen.availHeight-70));
 const left=(screen.availLeft||0)+Math.max(0,screen.availWidth-width-15),top=(screen.availTop||0)+25;
 const popup=window.open(url,"cloneStudioSpyAd",`popup=yes,width=${width},height=${height},left=${left},top=${top},resizable=yes,scrollbars=yes`);
 if(!popup){notify("Trình duyệt đang chặn cửa sổ phụ. Cho phép pop-up cho Studio rồi bấm Xem quảng cáo lại.");return}
 adWindow=popup;try{popup.opener=null;popup.focus()}catch{}
}
$("#cards").addEventListener("click",event=>{
 const button=event.target.closest("button");if(!button)return;
 if(button.dataset.empty){if(button.dataset.empty==="reset")resetFilters();else if(button.dataset.empty==="all"){view="all";render()}else openAdd();return}
 const ad=allAds().find(item=>item.id===button.closest("[data-id]")?.dataset.id);if(!ad)return;
 if(button.dataset.action==="open")openPreview(ad);
 if(button.dataset.action==="expand"){const hook=button.closest(".ad-card").querySelector(".hook"),clamped=hook.classList.toggle("clamped");button.textContent=clamped?"Xem toàn bộ hook":"Thu gọn hook";button.setAttribute("aria-expanded",String(!clamped))}
 if(button.dataset.action==="save")setState(ad.id,state[ad.id]==="vault"?"":"vault");
 if(button.dataset.action==="reject")setState(ad.id,state[ad.id]==="trash"?"":"trash");
 if(button.dataset.action==="delete"&&ad.custom&&state[ad.id]==="trash"){
  if(!confirm("Xóa vĩnh viễn quảng cáo tự thêm này? Thao tác này không thể hoàn tác."))return;
  try{const next={...state};delete next[ad.id];persist(custom.filter(item=>item.id!==ad.id),next);fillFilters();render();notify("Đã xóa quảng cáo tự thêm.")}catch(error){notify(error.message)}
 }
});
for(const id of ["pageFilter","statusFilter","topicFilter","sort"])$("#"+id).addEventListener("change",render);
$("#toggleFilters").onclick=()=>{const open=$(".filters").classList.toggle("expanded");$("#toggleFilters").setAttribute("aria-expanded",String(open));$("#toggleFilters").textContent=open?"Thu gọn":"Hiện bộ lọc"};
$("#search").addEventListener("input",render);$("#resetFilters").onclick=resetFilters;
$("#viewTabs").addEventListener("click",event=>{const button=event.target.closest("[data-view]");if(button){view=button.dataset.view;render()}});
$("#dismissToast").onclick=()=>{$("#toast").hidden=true;undoAction=null};$("#undoButton").onclick=()=>{try{undoAction?.()}catch(error){notify(error.message)}};
const dialog=$("#addDialog"),form=$("#addForm");
function openAdd(){form.reset();$("#formError").textContent="";dialog.showModal();form.elements.id.focus()}
$("#addButton").onclick=openAdd;$("#closeDialog").onclick=()=>dialog.close();$("#cancelDialog").onclick=()=>dialog.close();
form.onsubmit=event=>{
 event.preventDefault();$("#formError").textContent="";
 try{
  const values=Object.fromEntries(new FormData(form)),raw=values.id.trim();
  if(/^https?:\/\//i.test(raw)){const link=new URL(raw);values.id=link.searchParams.get("id")||""}else values.id=raw;
  const ad=validateAd(values);if(allAds().some(item=>item.id===ad.id))throw Error("Library ID này đã có trong bộ sưu tập.");
  persist([...custom,ad],state);fillFilters();dialog.close();view="all";resetFilters();$("#search").value=ad.id;render();notify("Đã thêm quảng cáo của "+ad.page+".");
 }catch(error){$("#formError").textContent=error.message}
};
$("#exportButton").onclick=()=>{
 const blob=new Blob([JSON.stringify({ads:custom,state},null,2)],{type:"application/json"}),url=URL.createObjectURL(blob),link=document.createElement("a");link.href=url;link.download="kho_sang_tao.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notify("Đã xuất dữ liệu tự thêm và cách phân loại quảng cáo.");
};
$("#importButton").onclick=()=>$("#importFile").click();
$("#addLink").onclick=async()=>{
 const url=prompt("Dán link quảng cáo Meta Ad Library (hoặc số ID thư viện), hoặc link Reel Instagram:")?.trim();if(!url)return;
 // Quảng cáo đã có sẵn trong bộ sưu tập thì gửi kèm thông tin đang có, để lúc tải video không bị mất.
 const libraryId=/^\d+$/.test(url)?url:/facebook\.com\/ads\/library/i.test(url)?url.match(/[?&]id=(\d+)/)?.[1]:null;
 const known=libraryId?allAds().find(ad=>ad.id===libraryId):undefined;
 const button=$("#addLink");button.disabled=true;button.textContent="Đang tải video…";
 try{
  const response=await fetch("/api/spy/import-link",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url,known})});
  const result=await response.json();if(!response.ok||result.error)throw Error(result.error||"Không lưu được link.");
  persist(custom,{...state,[result.id]:"vault"});await refreshAgentCatalog();view="vault";render();
  notify(result.warning||"Đã tải video và lưu vào mục Đã lưu 👍.");
 }catch(error){notify(error.message)}finally{button.disabled=false;button.textContent="＋ Thêm từ link"}
};
$("#importFile").onchange=async event=>{
 const file=event.target.files[0];if(!file)return;
 try{
  if(file.size>5*1024*1024)throw Error("File JSON quá lớn. Chọn file dưới 5 MB.");
  const data=JSON.parse(await file.text()),entries=Array.isArray(data)?data:data?.ads;
  if(!Array.isArray(entries)||entries.length>5000)throw Error("File cần có danh sách ads, tối đa 5.000 mục.");
  const imported=entries.map(validateAd),ids=new Set(allAds().map(ad=>ad.id)),added=[];
  for(const ad of imported)if(!ids.has(ad.id)){added.push(ad);ids.add(ad.id)}
  const next={...state};if(data.state&&typeof data.state==="object"&&!Array.isArray(data.state))for(const [id,value] of Object.entries(data.state))if(ids.has(id)&&["vault","trash"].includes(value))next[id]=value;
  persist([...custom,...added],next);fillFilters();render();notify("Đã nhập "+added.length+" quảng cáo mới và cập nhật phân loại.");
 }catch(error){notify(error instanceof SyntaxError?"File JSON không hợp lệ.":error.message)}
 finally{event.target.value=""}
};
window.addEventListener("popstate",()=>{readQuery();render()});
window.addEventListener("storage",event=>{if([CUSTOM_KEY,STATE_KEY].includes(event.key))notify("Dữ liệu vừa thay đổi ở tab khác. Tải lại trang để cập nhật.")});
fillFilters();readQuery();render();
let catalogVersion="",catalogLoading=false;
async function refreshAgentCatalog(){
 if(catalogLoading||document.hidden)return;catalogLoading=true;
 try{
  const response=await fetch("/api/spy/catalog",{cache:"no-store"});if(!response.ok)throw Error();
  const entries=await response.json();if(!Array.isArray(entries))throw Error();
  const version=JSON.stringify(entries);if(version===catalogVersion)return;
  // Validate metadata without dropping local media supplied by the server.
  agentAds=entries.map(entry=>({...entry,...validateAd(entry),media:Array.isArray(entry.media)?entry.media:[]}));catalogVersion=version;
  const before={page:$("#pageFilter").value,topic:$("#topicFilter").value};fillFilters();$("#pageFilter").value=before.page;$("#topicFilter").value=before.topic;render();
  if(previewAd&&!previewVoting){const updated=allAds().find(ad=>ad.id===previewAd.id);if(updated&&JSON.stringify(updated.media)!==JSON.stringify(previewAd.media)){previewAd=updated;previewIndex=0;showPreviewMedia()}}
 }catch{if(!catalogVersion)notify("Chưa đọc được kho của agent. Bộ sưu tập trên trình duyệt vẫn dùng được.")}
 finally{catalogLoading=false}
}
refreshAgentCatalog();setInterval(refreshAgentCatalog,15000);document.addEventListener("visibilitychange",()=>{if(!document.hidden)refreshAgentCatalog()});
async function refreshTestedAds(){
 try{
  const response=await fetch("/api/spy/tests",{cache:"no-store"});if(!response.ok)return;
  const result=await response.json();if(!result.ads||typeof result.ads!=="object"||Array.isArray(result.ads))return;
  if(JSON.stringify(testedAds)!==JSON.stringify(result.ads)){testedAds=result.ads;render()}
 }catch{}
}
refreshTestedAds();setInterval(()=>{if(!document.hidden)refreshTestedAds()},15000);
window.addEventListener("focus",refreshTestedAds);

/* Tìm thêm ý tưởng bằng AI: gõ từ khóa, app soạn prompt, người dùng dán vào Claude / Codex. */
$("#aiSearchForm").onsubmit=async event=>{
 event.preventDefault();
 const query=new URLSearchParams({q:$("#aiKeyword").value,source:$("#aiSource").value,country:$("#aiCountry").value,count:$("#aiCount").value});
 try{
  const response=await fetch("/api/spy/prompt?"+query,{cache:"no-store"}),result=await response.json();
  if(!response.ok||result.error)throw Error(result.error||"Chưa tạo được prompt.");
  $("#aiPrompt").value=result.prompt;$("#aiResult").hidden=false;await copyAiPrompt();
 }catch(error){notify(error.message)}
};
async function copyAiPrompt(){
 const area=$("#aiPrompt");
 try{await navigator.clipboard.writeText(area.value)}catch{area.select();document.execCommand("copy")}
 notify("Đã chép prompt. Dán vào Claude hoặc Codex.");
}
$("#aiCopy").onclick=copyAiPrompt;
