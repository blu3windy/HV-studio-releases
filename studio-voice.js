/* HV Studio Pro — Thư viện giọng đọc AI 3 ngôn ngữ, 1-click install, nhân bản giọng */
let studioVoices=[],studioPacks=[],voiceLangs=[],voiceSamples={},voiceActiveLang="vi",voiceRefresh=null,voicePoll=0,voiceSampleRequest=0,lipsyncState=null,lipsyncPoll=0;
function isDefaultVoiceSample(txt){
  const t=(txt||"").trim();
  return !t||Object.values(voiceSamples).some(s=>s.trim()===t)
}
function setVoiceLangTab(lang){
  voiceActiveLang=lang;
  document.querySelectorAll("#voiceLangTabs button").forEach(b=>b.classList.toggle("on",b.dataset.lang===lang));
  const box=$("#voiceSampleText");
  if(box&&lang&&voiceSamples[lang]&&isDefaultVoiceSample(box.value))box.value=voiceSamples[lang];
  renderVoiceCards()
}
function setVoiceSelection(id){
  const select=$("#voice");
  if(id&&![...select.options].some(option=>option.value===id))select.add(new Option(id,id));
  if(id)select.value=id
}
function chooseVoice(id){
  setVoiceSelection(id);
  const picked=studioVoices.find(v=>v.id===id);
  if(picked&&picked.lang&&voiceSamples[picked.lang]&&isDefaultVoiceSample($("#voiceSampleText")?.value)){
    $("#voiceSampleText").value=voiceSamples[picked.lang]
  }
  if(P){
    P.voice=id;dirty=true;
    if(lastPrev){prevStale=true;updCap()}
  }
  renderVoiceCards()
}
function voiceElement(tag,label){
  const node=document.createElement(tag);node.textContent=label;return node
}
function voiceButton(label,click,cls=""){
  const button=voiceElement("button",label);button.type="button";if(cls)button.className=cls;button.onclick=click;return button
}
function engineLabel(v){
  if(v.engine==="fal")return"☁️ Fal Cloud · máy yếu";
  if(v.engine==="vieneu")return"VieNeu v3 AI · 48kHz";
  if(v.engine==="chatterbox")return"Chatterbox AI · tự nhiên";
  if(v.engine==="piper")return"Piper · offline nhẹ";
  return"Edge · online"
}
async function triggerModelDownload(model,name){
  const pk=studioPacks.find(p=>p.id===model);
  if(pk&&pk.warn_level==="block"){$("#voiceLibraryStatus").textContent="⚠ "+pk.warning;return}
  if(pk&&pk.warning&&!confirm("⚠ Cảnh báo cấu hình máy:\n\n"+pk.warning+"\n\nBạn vẫn muốn tiếp tục cài đặt?"))return;
  const label=$("#voiceLibraryStatus");label.textContent="Đang bắt đầu cài "+name+"…";
  try{
    const result=await api("/api/voices/download",{model});
    if(result.error)throw new Error(result.error);
    await refreshVoiceLibrary()
  }catch(e){label.textContent="Không cài được "+name+": "+e.message}
}
function renderLipsyncPack(){
  const host=$("#lipsyncPackBox");if(!host)return;
  if(!lipsyncState){host.replaceChildren();return}
  const st=lipsyncState,compat=st.compat||{},inst=st.install||{};
  const box=document.createElement("div"),row=document.createElement("div");
  box.className="voice-pack";box.dataset.ready=String(!!st.ready);row.className="row";
  box.append(
    voiceElement("b",(st.ready?"✓ ":"⚡ ")+"👄 Lip-sync GPU · ByteDance LatentSync 1.5"),
    voiceElement("small","Khớp khẩu hình môi/răng người nói theo giọng Chatterbox/TTS mới (~8.2 GB cài đặt · ~3.7 GB VRAM khi chạy · cần NVIDIA CUDA)")
  );
  if(compat.badge){
    const checks=(compat.checks||[]).map(c=>`${c.ok?"✔":"!"} ${c.detail||c.label}`).join(" · ");
    const hwLine=voiceElement("small",compat.badge+(checks?" — "+checks:""));
    hwLine.style.color=compat.level==="block"?"var(--bad,#ff6b81)":(compat.level==="warn"?"var(--warn,#ffb454)":"var(--ok,#35d49a)");
    box.appendChild(hwLine)
  }
  if(compat.warning){
    const w=voiceElement("div","⚠ "+compat.warning);
    w.className="voice-warn "+(compat.level||"warn");
    box.appendChild(w)
  }
  if(st.ready){
    const stTxt=(st.warm?"🔥 GPU Worker đang giữ ấm · ":"")+"Đã cài sẵn tại "+(st.tools_dir||"TOOLS/lipsync");
    row.append(voiceElement("small",stTxt));
    const openLink=voiceElement("a","👄 Mở công cụ Lip-sync ↗");
    openLink.href="/tach?k=lipsync";openLink.target="_blank";openLink.rel="noopener";
    openLink.style.fontWeight="600";
    row.append(openLink);
    if(st.warm){
      row.append(voiceButton("🧹 Nhả VRAM",async()=>{
        try{await api("/api/lipsync/unload",{});await refreshLipsyncPack()}
        catch(e){$("#voiceLibraryStatus").textContent="Lỗi nhả VRAM: "+e.message}
      }))
    }
  }else if(inst.state==="installing"){
    const pct=inst.percent||2;
    row.append(voiceElement("small","⏳ Đang cài "+pct+"% · "+(inst.stage||"Đang chuẩn bị…")));
    const bar=document.createElement("div"),fill=document.createElement("i");
    bar.className="voice-pbar";fill.style.width=pct+"%";bar.appendChild(fill);box.appendChild(bar)
  }else{
    const btn=voiceButton(inst.state==="error"?"↻ Thử cài lại Lip-sync":"⬇ Cài Lip-sync 1-click (~8.2 GB)",()=>triggerLipsyncInstall(),"pri");
    btn.disabled=compat.level==="block";
    row.append(btn);
    const guideLink=voiceElement("a","Xem cấu hình chi tiết ↗");
    guideLink.href="/tach?k=lipsync";guideLink.target="_blank";guideLink.rel="noopener";
    row.append(guideLink);
    if(inst.error)row.append(voiceElement("small","⚠ "+inst.error))
  }
  box.appendChild(row);
  host.replaceChildren(box)
}
async function triggerLipsyncInstall(){
  const compat=lipsyncState?.compat||{};
  if(compat.level==="block"){$("#voiceLibraryStatus").textContent="⚠ "+(compat.warning||"Máy chưa đạt chuẩn GPU NVIDIA.");return}
  if(compat.level==="warn"&&compat.warning&&!confirm("⚠ Cảnh báo cấu hình máy:\n\n"+compat.warning+"\n\nBạn vẫn muốn cài đặt Lip-sync (~8.2 GB)?"))return;
  $("#voiceLibraryStatus").textContent="Đang bắt đầu cài Lip-sync GPU (LatentSync 1.5)…";
  try{
    const r=await api("/api/lipsync/install",{});
    if(r.error)throw new Error(r.error);
    await refreshLipsyncPack()
  }catch(e){$("#voiceLibraryStatus").textContent="Không cài được Lip-sync: "+e.message}
}
async function refreshLipsyncPack(){
  clearTimeout(lipsyncPoll);
  try{
    const r=await fetch("/api/lipsync/status",{cache:"no-store"});
    if(!r.ok)return;
    lipsyncState=await r.json();
    renderLipsyncPack();
    if(lipsyncState?.install?.state==="installing"){
      lipsyncPoll=setTimeout(refreshLipsyncPack,2000)
    }
  }catch{}
}
function renderVoicePacks(){
  const host=$("#voicePacks");if(!host)return;
  host.replaceChildren(...studioPacks.map(pack=>{
    const box=document.createElement("div"),row=document.createElement("div");
    box.className="voice-pack";box.dataset.ready=String(pack.state==="ready");row.className="row";
    const sizeLabel=pack.size_mb>=1000?(pack.size_mb/1000).toFixed(1)+" GB":pack.size_mb+" MB";
    box.append(voiceElement("b",(pack.state==="ready"?"✓ ":"⚡ ")+pack.name),
               voiceElement("small",pack.desc+" ("+sizeLabel+" · "+pack.license+")"));
    if(pack.warning){
      const w=voiceElement("div","⚠ "+pack.warning);
      w.className="voice-warn "+(pack.warn_level||"warn");
      box.appendChild(w)
    }
    if(pack.state==="ready"){
      const statusTxt=(pack.warm?"🔥 Đã nạp sẵn trên GPU · ":"")+(pack.warming?"⏳ Đang nạp ngầm lên GPU · ":"")+"Đã cài tại "+pack.folder+(pack.disk_type?" ("+pack.disk_type+")":"");
      row.append(voiceElement("small",statusTxt));
      if(pack.can_boost_ssd){
        row.append(voiceButton("⚡ Chuyển sang SSD (C:) · nhanh ×20",()=>triggerModelDownload(pack.boost_id,pack.name),"pri"))
      }
      const cardLink=voiceElement("a","Model card");cardLink.href=pack.card;cardLink.target="_blank";cardLink.rel="noopener";
      row.append(cardLink)
    }else if(pack.state==="downloading"){
      const pct=pack.percent||2;
      row.append(voiceElement("small","⏳ Đang cài "+pct+"% · "+(pack.stage||"Đang tải…")));
      const bar=document.createElement("div"),fill=document.createElement("i");
      bar.className="voice-pbar";fill.style.width=pct+"%";bar.appendChild(fill);box.appendChild(bar)
    }else{
      const btn=voiceButton(pack.state==="error"?"↻ Thử cài lại":"⬇ Cài model 1-click (~"+sizeLabel+")",
        ()=>triggerModelDownload(pack.id,pack.name),"pri");
      btn.disabled=pack.warn_level==="block";
      row.append(btn);
      if(pack.error)row.append(voiceElement("small","⚠ "+pack.error))
    }
    box.appendChild(row);
    return box
  }))
}
function renderVoiceCards(){
  const engine=$("#voiceEngine").value,current=$("#voice").value;
  const voices=studioVoices.filter(v=>{
    if(voiceActiveLang&&v.lang!==voiceActiveLang)return false;
    if(!engine)return true;
    if(engine==="ai")return v.tier==="ai";
    return v.engine===engine
  });
  $("#voiceGrid").replaceChildren(...voices.map(voice=>{
    const card=document.createElement("div"),row=document.createElement("div");
    card.className="voice-card";card.dataset.selected=String(voice.id===current);
    row.className="row";
    const title=(voice.recommended?"⭐ ":"")+voice.name;
    card.append(voiceElement("b",title),voiceElement("small",voice.locale+" · "+engineLabel(voice)));
    if(voice.hint)card.append(voiceElement("small",voice.hint));
    if(voice.engine==="piper"&&voice.card){
      const license=voiceElement("a","Model card · "+voice.license);
      license.href=voice.card;license.target="_blank";license.rel="noopener";
      card.append(voiceElement("small",Math.round(voice.size/1e6)+" MB"+(voice.state==="ready"?" · Đã tải":"")),license)
    }
    if(voice.state==="ready"){
      row.append(voiceButton("▶ Nghe mẫu",()=>playVoiceSample(voice.id)));
      const use=voiceButton(voice.id===current?"Đang dùng":"Dùng giọng này",()=>chooseVoice(voice.id),voice.id===current?"":"pri");
      use.disabled=voice.id===current;
      row.append(use);
      if(voice.custom_id){
        row.append(voiceButton("× Xóa",async()=>{
          if(!confirm("Xóa giọng nhân bản này?"))return;
          try{await api("/api/voices/clone-delete",{id:voice.custom_id});await refreshVoiceLibrary()}
          catch(e){$("#voiceLibraryStatus").textContent="Lỗi xóa: "+e.message}
        }))
      }
    }else if(voice.state==="downloading"){
      row.append(voiceElement("small","⏳ Đang cài "+(voice.percent||1)+"%"+(voice.stage?" · "+voice.stage:"")))
    }else{
      const mb=voice.size?Math.round(voice.size/1e6):0;
      const sz=mb>=1000?(mb/1000).toFixed(1)+" GB":(mb?mb+" MB":"");
      row.append(voiceButton(voice.state==="error"?"↻ Cài lại":"⬇ Cài model 1-click"+(sz?" (~"+sz+")":""),
        ()=>triggerModelDownload(voice.model,voice.name),"pri"));
      if(voice.error)row.append(voiceElement("small",voice.error))
    }
    card.appendChild(row);
    return card
  }));
  $("#voiceLibraryStatus").textContent=voices.length+" / "+studioVoices.length+" giọng"
}
function refreshVoiceLibrary(){
  if(voiceRefresh)return voiceRefresh;
  clearTimeout(voicePoll);
  const label=$("#voiceLibraryStatus");
  if(!studioVoices.length)label.textContent="Đang mở thư viện…";
  voiceRefresh=(async()=>{
    try{
      const result=await api("/api/voices");
      if(!Array.isArray(result.voices))throw new Error(result.error||"Không nhận được danh sách.");
      studioVoices=result.voices;
      studioPacks=result.packs||[];
      voiceLangs=result.languages||[{id:"vi",label:"🇻🇳 Tiếng Việt"},{id:"en",label:"🇺🇸 Tiếng Anh"},{id:"es",label:"🇪🇸 Tây Ban Nha"}];
      voiceSamples=result.samples||{};
      const hw=result.hardware||{};
      const hwEl=$("#voiceHwInfo");
      if(hwEl){
        const parts=[hw.gpu?`${hw.gpu}` + (hw.vram_mb?` (${Math.round(hw.vram_mb/1024)} GB VRAM)`:""):`CPU ${hw.cpu_cores||""} luồng`];
        if(hw.ram_gb)parts.push(`RAM ${hw.ram_gb} GB`);
        if(hw.free_gb)parts.push(`Trống ${hw.free_gb} GB`);
        hwEl.textContent="Máy: "+parts.join(" · ")
      }
      const falSt=$("#falVoiceStatus");
      if(falSt){
        const f=result.fal||{};
        falSt.textContent=f.configured?("✔ Đã nối Cloud ("+f.key_masked+") — nhại giọng & đọc 3 ngôn ngữ không cần GPU"):"Chưa nhập FAL_KEY (chỉ cần nếu máy yếu không cài model tại chỗ)"
      }
      const select=$("#voice"),current=P?.voice||select.value||"vieneu:Trúc Ly";
      const groups=voiceLangs.map(l=>{
        const grp=document.createElement("optgroup");grp.label=l.label;
        studioVoices.filter(v=>v.lang===l.id&&v.state==="ready").forEach(v=>{
          grp.appendChild(new Option((v.recommended?"⭐ ":"")+v.name+" · "+v.locale+" ("+engineLabel(v)+")",v.id))
        });
        return grp
      }).filter(g=>g.children.length);
      select.replaceChildren(...groups);
      setVoiceSelection(current);
      const curObj=studioVoices.find(v=>v.id===current);
      if(curObj&&curObj.lang&&!$("#p2").dataset.inited){
        $("#p2").dataset.inited="1";
        voiceActiveLang=curObj.lang;
        document.querySelectorAll("#voiceLangTabs button").forEach(b=>b.classList.toggle("on",b.dataset.lang===voiceActiveLang))
      }
      if(!$("#voiceSampleText").value){
        $("#voiceSampleText").value=voiceSamples[voiceActiveLang]||result.sample
      }
      renderVoicePacks();
      refreshLipsyncPack();
      renderVoiceCards();
      if(P?.voice)api("/api/voices/warmup",{voice:P.voice}).catch(()=>{});
      if(studioVoices.some(v=>v.state==="downloading")||studioPacks.some(p=>p.state==="downloading"||p.warming)){
        voicePoll=setTimeout(refreshVoiceLibrary,1400)
      }
    }catch(e){label.textContent="Lỗi thư viện giọng: "+e.message}
    finally{voiceRefresh=null}
  })();
  return voiceRefresh
}
async function playVoiceSample(id){
  const request=++voiceSampleRequest,player=$("#voiceAudio"),label=$("#voiceSampleStatus");
  const voiceObj=studioVoices.find(v=>v.id===id);
  const name=voiceObj?.name||id;
  if(voiceObj?.lang&&voiceSamples[voiceObj.lang]&&isDefaultVoiceSample($("#voiceSampleText").value)){
    $("#voiceSampleText").value=voiceSamples[voiceObj.lang]
  }
  const text=$("#voiceSampleText").value.trim();
  player.pause();
  label.textContent="⏳ Đang đọc mẫu "+name+" (lần đầu nạp model ~15-30s, lần sau tức thì)…";
  try{
    const result=await api("/api/voices/sample",{voice:id,text,rate:$("#rate").value});
    if(result.error||!result.url)throw new Error(result.error||"Không nhận được audio.");
    if(request!==voiceSampleRequest)return;
    player.src=result.url;player.hidden=false;
    label.textContent=name+" · "+result.duration.toFixed(1)+" s";
    player.play().catch(()=>{})
  }catch(e){if(request===voiceSampleRequest)label.textContent="Lỗi nghe thử: "+e.message}
}
document.querySelectorAll("#voiceLangTabs button").forEach(b=>b.onclick=()=>setVoiceLangTab(b.dataset.lang));
$("#voiceEngine").onchange=renderVoiceCards;
$("#voice").onchange=e=>chooseVoice(e.target.value);
$("#rate").onchange=()=>{if(P&&lastPrev){prevStale=true;updCap()}};
$("#voiceSampleSelected").onclick=()=>playVoiceSample($("#voice").value);
$("#voiceOpenFolder").onclick=()=>api("/api/voices/folder",{}).catch(e=>$("#voiceLibraryStatus").textContent=e.message);
const _falSave=$("#falKeySave"),_falInp=$("#falKeyInput");
if(_falSave&&_falInp)_falSave.onclick=async()=>{
  const k=_falInp.value.trim();
  _falSave.disabled=true;
  try{
    const r=await api("/api/voices/fal-config",{key:k});
    if(r.error)throw new Error(r.error);
    _falInp.value="";
    await refreshVoiceLibrary();
    $("#voiceLibraryStatus").textContent=k?"✔ Đã lưu FAL_KEY vào .env cục bộ & bật giọng Cloud!":"Đã xóa FAL_KEY."
  }catch(e){$("#voiceLibraryStatus").textContent="Lỗi lưu FAL_KEY: "+e.message}
  finally{_falSave.disabled=false}
};
function _cloneOpts(){
  const start=Math.max(0,parseFloat($("#cloneStart")?.value||"0")||0);
  const duration=Math.max(2,Math.min(20,parseFloat($("#cloneDur")?.value||"8")||8));
  const name=($("#cloneName")?.value||"").trim();
  return {start,duration,name}
}
const _cloneRefBtn=$("#voiceCloneRefBtn");
if(_cloneRefBtn)_cloneRefBtn.onclick=async()=>{
  const comp=(P&&P.comp)||$("#selComp")?.value||"";
  const stEl=$("#voiceLibraryStatus");
  if(!comp){stEl.textContent="⚠ Chưa chọn video đối thủ.";return}
  const {start,duration,name}=_cloneOpts();
  _cloneRefBtn.disabled=true;
  stEl.textContent=`⏳ Đang tách giọng từ video đối thủ (${start}s, dài ${duration}s)…`;
  try{
    const data=await api("/api/voices/clone-ref",{comp,name:name||("Giọng đối thủ "+comp.slice(-6)),start,duration});
    if(data.error)throw new Error(data.error);
    await refreshVoiceLibrary();
    const pick=data.voices&&data.voices[voiceActiveLang||"vi"];
    if(pick)chooseVoice(pick);
    if($("#cloneName"))$("#cloneName").value="";
    stEl.textContent=`✔ Đã tạo giọng "${data.name}" (${data.duration}s) từ video đối thủ — đã chọn sẵn!`
  }catch(e){stEl.textContent="⚠ Không tách được giọng đối thủ: "+e.message}
  finally{_cloneRefBtn.disabled=false}
};
$("#voiceCloneUpload").onclick=()=>{
  const inp=document.createElement("input");inp.type="file";inp.accept=".wav,.mp3,.m4a,.aac,.ogg,.flac,.mp4,.mov,.webm,.mkv";
  inp.onchange=async()=>{
    const file=inp.files&&inp.files[0];if(!file)return;
    const opts=_cloneOpts();
    let label=opts.name;
    if(!label){
      label=prompt("Đặt tên cho giọng nhân bản này (cần 3–10 giây nói rõ):",file.name.replace(/\.[^.]+$/,""));
      if(label===null)return;
    }
    const stEl=$("#voiceLibraryStatus");stEl.textContent=`⏳ Đang tách âm thanh & tạo giọng (${opts.start}s, dài ${opts.duration}s)…`;
    try{
      const res=await fetch("/api/voices/clone",{method:"POST",headers:{
        "X-Filename":encodeURIComponent(file.name),
        "X-Voice-Name":encodeURIComponent((label||"Giọng của tôi").trim()),
        "X-Start":String(opts.start),
        "X-Duration":String(opts.duration)
      },body:file});
      const data=await res.json();if(!res.ok||data.error)throw new Error(data.error||"Không nhân bản được giọng.");
      await refreshVoiceLibrary();
      const pick=data.voices&&data.voices[voiceActiveLang||"vi"];
      if(pick)chooseVoice(pick);
      if($("#cloneName"))$("#cloneName").value="";
      stEl.textContent=`✔ Đã thêm giọng "${data.name}" (${data.duration}s) — đã chọn sẵn!`
    }catch(e){stEl.textContent="Lỗi nhân bản giọng: "+e.message}
  };
  inp.click()
};
const _ytBtn=$("#ytMusicDownload"),_ytUrl=$("#ytMusicUrl"),_ytSt=$("#ytMusicStatus");
async function downloadYoutubeMusic(){
  if(!_ytUrl||!_ytBtn)return;
  const url=_ytUrl.value.trim();
  if(!/^https?:\/\//i.test(url)){if(_ytSt)_ytSt.textContent="⚠ Vui lòng dán link YouTube hợp lệ (https://…).";return}
  _ytBtn.disabled=true;
  if(_ytSt)_ytSt.textContent="⏳ Đang tải MP3 từ YouTube (yt-dlp)…";
  try{
    const data=await api("/api/music/youtube",{url});
    if(data.error||!data.path)throw new Error(data.error||"Không tải được nhạc.");
    const mu=await api("/api/music");
    const sel=$("#music");
    if(sel&&Array.isArray(mu)){
      sel.innerHTML='<option value="">(không nhạc)</option>'+mu.map(m=>`<option value="${m.path.replace(/"/g,"&quot;")}">${m.name}</option>`).join("");
      sel.value=data.path;
      sel.dispatchEvent(new Event("change"))
    }
    if(P){
      P.music=P.music||{};P.music.path=data.path;dirty=true;
      if(typeof lastPrev!=="undefined"&&lastPrev){prevStale=true;if(typeof updCap==="function")updCap()}
    }
    _ytUrl.value="";
    if(_ytSt)_ytSt.textContent="✔ Đã tải & chọn nhạc nền: "+(data.name||"YouTube MP3");
    if(typeof status==="function")status("Đã thêm nhạc nền từ YouTube: "+(data.name||""))
  }catch(e){if(_ytSt)_ytSt.textContent="⚠ Lỗi tải nhạc: "+e.message}
  finally{_ytBtn.disabled=false}
}
if(_ytBtn)_ytBtn.onclick=downloadYoutubeMusic;
if(_ytUrl)_ytUrl.addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();downloadYoutubeMusic()}});
$("#voiceUseLine").onclick=()=>{
  const lines=P?.lines.filter(line=>line.text?.trim())||[];
  const line=lines.find(line=>vc.currentTime>=line.a&&vc.currentTime<line.b)||lines[0];
  if(line)$("#voiceSampleText").value=line.text.trim().slice(0,260);
  else $("#voiceSampleStatus").textContent="Chưa có lời đọc trong dự án."
};
