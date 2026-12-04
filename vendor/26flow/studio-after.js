/* Embedded canvas: nút Chạy đẩy từng node sang Muse qua tiện ích 26Flow trong Chrome Profile 13; Studio nhận file về từng việc (xem studioPrepareRun/studioNodeDone trong app.js). */
document.documentElement.lang='vi';
document.getElementById('runBtn').textContent='▶ Chạy bằng Muse';
document.getElementById('saveBtn').textContent='Lưu flow';
document.getElementById('saveBtn').onclick=()=>window.studioFlowSend('save');
document.getElementById('workflowExportBtn').textContent='Tải JSON 26Flow';
document.getElementById('workflowImportBtn').textContent='Nhập JSON';
document.getElementById('resetBtn').hidden=true;
const setStatus=async()=>{
 const el=document.getElementById('museStatus');
 document.getElementById('backendStatus').textContent='Vai trò: AI viết prompt → flow này · Muse tạo ảnh/video · Studio nhận file';
 try{
  const p=await window.studioExt('ping',{},2500);
  if(!p.museTabs){el.textContent='○ Chưa có tab Muse: bấm Chạy là Studio tự mở';el.className='warn'}
  else if(window.studioMuseHidden){el.textContent='⚠ Muse đang bị coi là ẩn (DevTools đang mở trên tab Muse, hoặc đã bấm Cancel ở thanh “debugging”): để tab muse.ai ở cửa sổ riêng, đừng che.';el.className='warn'}
  else{el.textContent='● Tab Muse sẵn sàng (qua 26Flow trong Chrome)';el.className='ok'}
 }catch(e){el.textContent='⚠ Trang này chưa nối được với 26Flow: mở Studio bằng Chrome đã cài tiện ích 26Flow rồi tải lại trang';el.className='error'}
};
setStatus();setInterval(setStatus,6000);
/* Chốt duyệt ảnh: Muse vẽ hỏng (hai miệng, sai bao bì…) thì loại ở đây, trước khi tốn lượt tạo video. */
window.studioReviewImages=()=>new Promise(done=>{
 const box=document.createElement('div');box.id='studioGate';
 box.style.cssText='position:fixed;inset:0;z-index:99999;background:#0c0d12f7;color:#fff;overflow:auto;padding:16px;font:14px system-ui';
 document.body.append(box);
 const close=ok=>{box.remove();done(ok)};
 const draw=async(busy)=>{
  const list=await window.studioImageList(),bad=list.some(i=>!i.url||i.error);
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  box.innerHTML=`<h2 style="margin:0 0 4px">Duyệt ảnh trước khi tạo video</h2>
   <p style="margin:0 0 12px;opacity:.8">Bấm vào ảnh để phóng to. Ảnh lỗi (thừa miệng/mặt, sai bao bì, sai nhân vật) thì bấm “Làm lại”. ${busy?'<b>'+esc(busy)+'</b>':''}</p>
   <div style="display:flex;gap:10px;margin-bottom:12px;position:sticky;top:0;background:#0c0d12;padding:6px 0">
    <button id="gateOk" ${busy||bad?'disabled':''} style="padding:10px 18px;border:0;border-radius:8px;background:#6d4aff;color:#fff;font-weight:700;cursor:pointer;opacity:${busy||bad?.5:1}">✓ Ảnh ổn, tạo video</button>
    <button id="gateNo" ${busy?'disabled':''} style="padding:10px 18px;border:1px solid #555;border-radius:8px;background:transparent;color:#fff;cursor:pointer">Dừng, tôi sửa prompt</button></div>
   <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px">${list.map(i=>`<figure style="margin:0">
    ${i.url?`<img src="${esc(i.url)}" data-zoom style="width:100%;aspect-ratio:9/16;object-fit:contain;background:#000;border-radius:8px;cursor:zoom-in">`:`<div style="aspect-ratio:9/16;display:grid;place-items:center;border:1px dashed #a55;border-radius:8px;padding:8px;text-align:center">${esc(i.error||'Chưa có ảnh')}</div>`}
    <figcaption style="display:flex;justify-content:space-between;gap:8px;align-items:center;margin-top:6px"><span>${esc(i.label)}</span><button data-redo="${esc(i.id)}" ${busy?'disabled':''} style="padding:5px 10px;border-radius:6px;border:1px solid #666;background:#1b1d26;color:#fff;cursor:pointer">↻ Làm lại</button></figcaption></figure>`).join('')}</div>`;
  box.querySelector('#gateOk').onclick=()=>close(true);
  box.querySelector('#gateNo').onclick=()=>close(false);
  box.querySelectorAll('[data-zoom]').forEach(im=>im.onclick=()=>{const z=document.createElement('div');z.style.cssText='position:fixed;inset:0;z-index:100000;background:#000e;display:grid;place-items:center;cursor:zoom-out';z.innerHTML=`<img src="${im.src}" style="max-width:96vw;max-height:96vh">`;z.onclick=()=>z.remove();document.body.append(z)});
  box.querySelectorAll('[data-redo]').forEach(b=>b.onclick=async()=>{await draw('Đang làm lại 1 ảnh…');try{await window.studioRedoImage(b.dataset.redo)}finally{await draw()}});
 };
 draw();
});
/* ?auto=1 (nút "⚡ Tự làm cả video"): nạp flow xong thì tự tạo ảnh, dừng 1 lần cho người dùng duyệt ảnh, rồi tạo video và báo trang Studio gắn clip + xuất video. */
if(new URLSearchParams(location.search).get('auto')==='1'){
 const q=new URLSearchParams(location.search),back=q.get('parent_origin')||location.origin;
 q.delete('auto');history.replaceState(null,'','?'+q);   // tải lại khung không tự chạy lần nữa
 const tell=m=>parent.postMessage({type:'studio26flow',action:'auto',...m},back);
 (async()=>{
  for(let i=0;i<300&&!window.studioLoaded;i++)await new Promise(r=>setTimeout(r,100));
  if(!window.studioLoaded)throw Error('Canvas chưa nạp xong flow.');
  if(window.studioVideosMissing()){
   const images=await window.studioAutoRun('generateImage');   // mỗi lượt chạy tự mở lại tab Muse nếu đang tắt (studioPrepareRun)
   if(!images.ok)return tell(images);
   if(!await window.studioReviewImages())return tell({ok:false,done:images.done,total:images.total,message:'Bạn đã dừng ở bước duyệt ảnh. Sửa prompt trong flow rồi bấm “Chạy tiếp phần còn thiếu”.'});
  }
  tell(await window.studioAutoRun());
 })().catch(e=>tell({ok:false,done:0,total:0,message:String(e?.message||e).slice(0,300)}));
}
