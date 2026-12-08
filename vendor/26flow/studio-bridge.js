/* Clone Studio adapter for the bundled GPL-2.0 26Flow source. */
window.STUDIO_EMBEDDED=true;
const studioParams=new URLSearchParams(location.search);
window.STUDIO_FLOW_NAMESPACE=['studio',studioParams.get('product'),studioParams.get('project'),studioParams.get('scope'),studioParams.get('context')].join('_');
const studioFlowSeed=fetch('/api/ai/flow?project='+encodeURIComponent(studioParams.get('project'))+'&scope='+encodeURIComponent(studioParams.get('scope')||'all')).then(async r=>{const j=await r.json();if(!r.ok||j.error)throw Error(j.error||'Cannot open flow');window.STUDIO_FLOW_CONTEXT=j.workflow.settings.studioContext;return j.workflow});
/* Cầu nối Muse: ưu tiên chạy thẳng qua Chrome Muse nội bộ có Proxy + IP Guard (/api/muse/bridge, KHÔNG cần Extension),
   chỉ dùng tiện ích Chrome (studio-page.js) làm dự phòng nếu chưa cấu hình Proxy trực tiếp. */
const studioExtPending=new Map();let studioExtSeq=0;
let studioUseDirect=null;
async function studioCheckDirect(){
  if(studioUseDirect!==null)return studioUseDirect;
  try{
    const r=await fetch('/api/muse/browser/status',{cache:'no-store'});
    const j=await r.json();
    studioUseDirect=Boolean(j&&j.ok&&j.config&&j.config.enabled&&j.config.has_proxy);
  }catch{studioUseDirect=false}
  return studioUseDirect;
}
window.addEventListener('message',event=>{const m=event.data;if(event.source!==window||!m||m.studioMuse!=='res')return;const p=studioExtPending.get(m.id);if(!p)return;studioExtPending.delete(m.id);m.ok?p.ok(m.res):p.err(Error(m.error||'Tiện ích Chrome báo lỗi.'))});
window.studioExt=async(op,args={},timeout=15000)=>{
  const hasExt=Boolean(document.documentElement.dataset.studioMuse);
  if(await studioCheckDirect()||!hasExt){
    const ctrl=typeof AbortController!=='undefined'&&timeout?new AbortController():null;
    const timer=ctrl?setTimeout(()=>ctrl.abort(),Math.max(timeout,35000)):null;
    try{
      const r=await fetch('/api/muse/bridge',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args}),signal:ctrl?.signal});
      const j=await r.json().catch(()=>({}));
      if(!r.ok||!j.ok)throw Error(j.error||'Lỗi kết nối trực tiếp Chrome Muse.');
      return j.r;
    }finally{if(timer)clearTimeout(timer)}
  }
  return new Promise((ok,err)=>{const id=++studioExtSeq;studioExtPending.set(id,{ok,err});window.postMessage({studioMuse:'req',id,op,args},location.origin);if(timeout)setTimeout(()=>{if(studioExtPending.delete(id))err(Error('Chưa nối được với Muse. Mở Cài đặt → Muse để cấu hình Proxy US và bấm Mở Chrome Muse.'))},timeout)});
};
window.chrome=window.chrome||{};
chrome.runtime={getManifest:()=>({version:'0.5.2'}),getURL:path=>'/26flow/'+path};
/* Bản flow lưu trong trình duyệt chỉ được giữ khi cùng "phiên bản" (settings.studioRev) với flow trên Studio; AI viết lại flow thì phiên bản đổi và canvas nạp flow mới. */
chrome.storage={local:{get:async key=>{const seed=await studioFlowSeed;const k=window.STUDIO_FLOW_NAMESPACE+':'+key;try{let value=localStorage.getItem(k);value=value?JSON.parse(value):undefined;if(key==='museflow'&&value&&(value.settings||{}).studioRev!==(seed.settings||{}).studioRev)value=undefined;return {[key]:value||(key==='museflow'?seed:undefined)}}catch{return {[key]:key==='museflow'?seed:undefined}}},set:async value=>{for(const [key,item] of Object.entries(value))localStorage.setItem(window.STUDIO_FLOW_NAMESPACE+':'+key,JSON.stringify(item))}}};
chrome.tabs={query:async()=>{try{return await window.studioExt('tabs.query')}catch(e){if(/chưa nối/.test(e.message))throw e;return[]}},sendMessage:async(tabId,message)=>{
 if(!message||message.type!=='MUSEFLOW_GENERATE')return window.studioExt('tabs.send',{tabId,message},30000);
 /* Tạo ảnh/video có thể mất vài phút: tab Muse tự chạy (STUDIO_START), trang này hỏi thăm từng 2,5 giây (STUDIO_POLL) nên service worker của Chrome có bị tắt giữa chừng cũng không mất kết quả. */
 const st=await window.studioExt('tabs.send',{tabId,message:{type:'STUDIO_START',message}},30000);
 if(!st||!st.started)throw Error('Tab Muse chưa sẵn sàng nhận lệnh. Kiểm tra cửa sổ Chrome Muse đã mở đúng khung chat muse.ai và đã đăng nhập chưa, rồi bấm Thử lại.');
 let bad=0;
 for(;;){
  await new Promise(r=>setTimeout(r,2500));
  let r;try{r=await window.studioExt('tabs.send',{tabId,message:{type:'STUDIO_POLL',requestId:message.requestId}},30000);bad=0}catch(e){if(++bad>=6)throw e;continue}
  if(r&&r.visible!==undefined){window.studioMuseHidden=!r.visible;if(!r.visible&&Date.now()-(window.studioShowAt||0)>20000){window.studioShowAt=Date.now();window.studioExt('showMuse',{tabId}).catch(()=>{})}}
  if(r&&r.state==='done'){window.studioMuseHidden=false;return r.value}
  if(!r||r.state==='unknown')throw Error('Cửa sổ Chrome Muse vừa tải lại hoặc bị đóng giữa chừng. Mở lại Chrome Muse (giữ mở trong lúc tạo) rồi bấm Thử lại.');
 }
},onUpdated:{addListener(){}},onCreated:{addListener(){}}};
chrome.scripting={executeScript:async options=>window.studioExt('scripting.inject',{tabId:options.target.tabId})};
window.studioFlowSend=async(action,targetId=null)=>{
 const flow=await window.studioFlowSnapshot();
 parent.postMessage({type:'studio26flow',action,flow,targetId,project:studioParams.get('project'),scope:studioParams.get('scope')||'all'},studioParams.get('parent_origin')||location.origin);
};
window.studioFlowReady=()=>{parent.postMessage({type:'studio26flow',action:'ready'},studioParams.get('parent_origin')||location.origin)};
window.addEventListener('message',event=>{if(event.source!==parent||event.origin!==(studioParams.get('parent_origin')||location.origin))return;if(event.data?.type==='studio26flow-request')window.studioFlowSend(event.data.action).catch(error=>parent.postMessage({type:'studio26flow',action:'error',message:error.message},event.origin))});
