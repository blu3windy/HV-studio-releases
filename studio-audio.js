"use strict";
const soundState={catalog:[], selected:null, collapsed:new Set(), group:"studio-pro", family:"", includeLegacy:false};
const soundGroups=[
  ["studio-pro","✨ Studio Pro","28 tiếng 48kHz Stereo Lossless (1.536 kbps) do Studio tối ưu sẵn: vuốt lụa Whip Pan, Swoosh Zoom In/Out, Pop CapCut, tiền về Cha-Ching, trừ tiền Bank Drop, cảnh báo đỏ, iMessage, công tắc gạt, màn trập DSLR và Bass ấm."],
  ["starter","Dễ chọn","Các tiếng ngắn để bắt đầu: Studio Pro + camera flash, boom, bell, thông báo."],
  ["youtube","YouTube · Mondal Screen","File lấy từ ZIP tác giả chia sẻ ở video bạn gửi, chuyển sang MP3 để nghe trong Studio. Khi đăng video, ghi credit Mondal Screen."],
  ["hugo","Instagram · Hugo","8 tiếng trích trực tiếp từ clip Hugo. Đây là các đoạn trong bản demo, giữ thời lượng theo video."],
  ["foley","Camera / đồ vật","Camera flash, kính vỡ, gãy xương và tiếng vật thể. Đặt vào đúng lúc hành động xảy ra."],
  ["tension","Hồi hộp / tăng kịch tính","Tiếng dồn, báo hiệu hoặc tạo khoảng chờ trước khi có thay đổi."],
  ["music","Nhạc meme / đoạn dài","Các đoạn nhạc đi kèm pack. Nghe trước rồi chỉnh cắt đầu nguồn và thời lượng của đoạn hiệu ứng âm thanh."],
  ["meme","Meme / phản ứng","Rizz, Ahhh, Huh, tiếng Minecraft và phản ứng hài. Đặt vào đúng khoảnh khắc cần tạo phản ứng."],
  ["transition","Chuyển cảnh / vuốt","Đặt ở lúc bắt đầu vuốt hoặc đổi cảnh. Whoosh mạnh hợp cú chuyển nhanh, tiếng nhẹ hợp chuyển mềm."],
  ["impact","Nhấn mạnh / bass","Đặt đúng khoảnh khắc hook, sản phẩm bật lên hoặc từ quan trọng xuất hiện. Hạ âm lượng nếu che lời đọc."],
  ["reveal","Lấp lánh / hiện sản phẩm","Đặt khi sản phẩm, kết quả hoặc chi tiết nổi bật vừa hiện rõ."],
  ["text","Chữ / icon bật lên","Đặt đúng lúc chữ hoặc icon xuất hiện. Một tiếng ngắn ở đầu mỗi cụm chữ thường dễ nghe hơn."],
  ["click","Click / chọn điểm","Đặt khi đánh dấu một điểm, bấm nút hoặc chọn một thành phần."],
  ["motion","Mở / đóng / cuộn / đổi","Dùng khi thẻ mở ra, khung thu/phóng hoặc nội dung cuộn qua."],
  ["alert","Thông báo / câu hỏi / lỗi","Dùng lúc xác nhận, đặt câu hỏi hoặc nhấn một cảnh báo."],
  ["other","Khác / đã nhập","Nghe thử để chọn tiếng hợp với chuyển động đang dựng."],
  ["all","Tất cả","Tìm bằng tên tiếng, nhóm hoặc cách dùng."]
];
function soundGroup(sound){
  if(sound.group)return sound.group;
  const name=sound.name.toLowerCase();
  if(/whoosh|riser/.test(name))return "transition";
  if(/sub_|bass|impact/.test(name))return "impact";
  if(/sparkle|shimmer/.test(name))return "reveal";
  if(/confirmation|question|error|bong/.test(name))return "alert";
  if(/drop|pluck|rollover/.test(name))return "text";
  if(/click|select|tick|toggle/.test(name))return "click";
  if(/back|close|glass|glitch|maximize|minimize|open|scratch|scroll|switch/.test(name))return "motion";
  return "other";
}
function soundTitle(sound){
  if(sound.title)return sound.title;
  const titles={
    whoosh_air_riser:"Gió tăng dần",whoosh_cinematic_swoosh:"Vuốt điện ảnh",
    whoosh_deep_transition:"Chuyển cảnh trầm",whoosh_fast_swipe:"Vuốt nhanh",
    whoosh_soft_whip:"Vuốt nhẹ",whoosh_sub_pass:"Gió trầm lướt qua",
    sub_bass_drop_50hz:"Bass hạ 50 Hz",sub_boom_impact:"Bass nhấn mạnh",
    sub_cinematic_hit:"Cú nhấn điện ảnh",sub_deep_drop_35hz:"Bass sâu 35 Hz",
    sub_thud_punch:"Cú đập trầm",sparkle_crystal_bell:"Chuông pha lê",
    sparkle_magic_ding:"Ding lấp lánh",sparkle_radiance_clean:"Ánh sáng trong",
    sparkle_shimmer_glow:"Lấp lánh nhẹ",sparkle_twinkle_gleam:"Lấp lánh ngắn"
  };
  if(titles[sound.name])return titles[sound.name];
  const match=sound.name.match(/^(?:if_|ui_)?(mouseclick|mouserelease|confirmation|rollover|maximize|minimize|question|select|switch|toggle|scroll|scratch|glitch|glass|click|close|open|back|drop|pluck|error|bong|tick)_?(\d+)$/);
  const words={mouseclick:"Bấm chuột",mouserelease:"Thả chuột",confirmation:"Xác nhận",
    rollover:"Lướt qua",maximize:"Phóng khung",minimize:"Thu khung",question:"Câu hỏi",
    select:"Chọn",switch:"Đổi",toggle:"Bật / tắt",scroll:"Cuộn",scratch:"Cào nhẹ",
    glitch:"Nhiễu",glass:"Tiếng kính",click:"Click",close:"Đóng",open:"Mở",back:"Quay lại",
    drop:"Pop rơi",pluck:"Bật nhẹ",error:"Báo lỗi",bong:"Chuông trầm",tick:"Tích"};
  return match?words[match[1]]+" · mẫu "+Number(match[2]):sound.name;
}
const audioStyle=document.createElement("style");
audioStyle.textContent=`
#soundLibrary{max-height:300px;overflow:auto;display:grid;gap:6px}
.sound-row{display:flex;align-items:center;gap:8px;padding:7px;background:var(--p3);border-radius:8px}
.sound-row small{display:block;color:var(--mut);font-size:10px}
#soundGroups{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
#soundGroups button.on{border-color:var(--acc);background:var(--p3);color:var(--acc)}
#soundGroupHint{font-size:12px;line-height:1.5;color:var(--mut)}
.sound-row span{flex:1;overflow:hidden;text-overflow:ellipsis}
.track-heading{position:absolute;left:0;right:0;height:25px;border-bottom:1px solid var(--line);background:var(--p)}
.track-heading button{position:sticky;left:0;border:0;border-radius:0;background:var(--p);font-size:11px;min-width:155px;text-align:left;z-index:3}
.bar[hidden]{display:none}
.bar.original-audio{background:#137d73!important}
.bar.sfx{background:#a33f83;isolation:isolate}
.bar.sfx svg{position:absolute;width:100%;height:100%;opacity:.35;z-index:-1}
#soundEditor label{display:inline-flex;flex-direction:column;font-size:12px;gap:4px;margin:5px}
#soundEditor input[type=number]{width:90px}
#soundEditor input[type=text]{width:240px}
`;
document.head.append(audioStyle);
const soundBox=document.createElement("section");
soundBox.id="sfxLibraryPanel";
soundBox.className="box";
soundBox.innerHTML=`<div class="row"><b>Hiệu ứng âm thanh</b><button type="button" id="autoSfxBtn" class="pri" title="Tự đặt tiếng Studio Pro đúng nhịp Camera Zoom, Thẻ Graphic và Chuyển cảnh">🔊 Tự gắn SFX khớp hiệu ứng</button><label>Nhập âm thanh <input id="soundImport" type="file" accept=".wav,.mp3,.ogg,.m4a,.flac,.aac"></label></div>
<div class="row"><label><input type="checkbox" id="mixPolishToggle" checked> 🎚️ Trộn âm chuẩn phim (nhạc tự hạ dưới giọng, EQ sạch, chuẩn -14 LUFS)</label><label><input type="checkbox" id="soundLegacy"> Hiện kho cũ</label></div>
<input id="soundSearch" placeholder="Tìm âm thanh hoặc nhóm…" aria-label="Tìm hiệu ứng âm thanh">
<div id="soundGroups" role="group" aria-label="Nhóm hiệu ứng âm thanh"></div><label id="soundFamilyLabel" hidden>Loại tiếng <select id="soundFamily"></select></label><p id="soundGroupHint"></p><p id="soundStatus" role="status"></p><div id="soundLibrary"></div>
<div id="soundEditor"></div><audio id="soundListen" controls hidden></audio>`;
$("#p3").prepend(soundBox);
const originalAudioPanel=document.createElement("section");
originalAudioPanel.id="audioSourcePanel";originalAudioPanel.className="box";
originalAudioPanel.innerHTML='<div class="row"><label><input type="checkbox" id="useOriginalAudio"> Lấy âm thanh video gốc thành lớp</label><button id="editOriginalAudio">Sửa lớp âm thanh</button><a id="downloadOriginalAudio" hidden>Tải tệp âm thanh đã tách</a></div><div class="row"><label><input type="checkbox" id="enableStudioVoice"> Giọng đọc tự động</label><label><input type="checkbox" id="enableStudioMusic"> Nhạc nền bổ sung</label></div><p id="audioSourceStatus" role="status"></p>';
soundBox.before(originalAudioPanel);
const quickOriginalAudio=document.createElement("label");
quickOriginalAudio.style.cssText="display:none";
quickOriginalAudio.hidden=true;
quickOriginalAudio.innerHTML='<input id="useOriginalAudioQuick" type="checkbox"> Lấy âm thanh video gốc';
$("#play").after(quickOriginalAudio);
let originalAudioBusy=false;
// Âm thanh gốc có thể bị Chia/Nhân bản thành nhiều đoạn (cùng kind "original"): công tắc luôn tác động lên TẤT CẢ các đoạn.
function originalAudioClips(){return P?.soundClips?.filter(clip=>clip.kind==="original")||[]}
function originalAudioClip(){
 return P?.soundClips?.find(clip=>clip.id===P.originalAudioClipId)||originalAudioClips()[0];
}
function updateAudioSourceMode(){
 if(!P)return;
 const clip=originalAudioClip(),enabled=originalAudioClips().some(c=>!c.muted);
 $("#useOriginalAudio").checked=$("#useOriginalAudioQuick").checked=enabled;
 $("#useOriginalAudio").disabled=$("#useOriginalAudioQuick").disabled=originalAudioBusy;
 $("#enableStudioVoice").checked=P.voiceEnabled!==false;
 $("#enableStudioMusic").checked=!P.musicMuted;
 if($("#mixPolishToggle"))$("#mixPolishToggle").checked=P.mix?.polish!==false;
 $("#editOriginalAudio").disabled=!clip;
 const download=$("#downloadOriginalAudio");
 download.hidden=!clip;
 if(clip){download.href="/sound/"+clip.soundId;download.download="audio-video-goc.m4a"}
 $("#audioSourceStatus").textContent=originalAudioBusy?"Đang tách âm thanh từ video…"
  :enabled?"Âm thanh gốc là một lớp riêng. Chọn trên timeline để cắt, dời, chỉnh âm lượng; Hiệu ứng âm thanh mới sẽ trộn cùng lớp này."
  :"Bật Lấy âm thanh video gốc để thêm track đã phối vào timeline.";
 for(const id of ["voice","rate","analyzeVoiceRhythm"]){
  const node=$("#"+id);if(node)node.disabled=P.voiceEnabled===false;
 }
}
async function toggleOriginalAudio(enabled){
 if(!P||originalAudioBusy)return;
 const project=P;let failure="";originalAudioBusy=true;updateAudioSourceMode();
 try{
  let clip=originalAudioClip();
  if(enabled&&!clip){
   const result=await api("/api/audio/original",{project:JSON.parse(JSON.stringify(project))});
   if(result.error)throw Error(result.error);
   if(P!==project)return;
   project.soundClips??=[];project.soundClips.push(result);
   project.originalAudioClipId=result.id;clip=result;
  }
  if(P!==project)return;
  originalAudioClips().forEach(c=>{c.muted=!enabled});
  project.audioLayersVersion=1;project.originalAudio=false;
  if(enabled){
   project.voiceEnabled=false;project.muteReference=true;
   vc.muted=true;vm.muted=false;setSnd();soundState.collapsed.delete("original");
  }
  dirty=true;prevStale=true;histCommit();buildLanes();syncSpeechSubtitles();updCap();
  if(clip&&enabled){soundState.selected=clip.id;showSoundEditor()}
  await save();
 }catch(error){failure=error.message}
 finally{originalAudioBusy=false;updateAudioSourceMode();if(failure)$("#audioSourceStatus").textContent=failure}
}
$("#useOriginalAudio").onchange=e=>toggleOriginalAudio(e.target.checked);
$("#useOriginalAudioQuick").onchange=e=>toggleOriginalAudio(e.target.checked);
$("#enableStudioVoice").onchange=e=>{
 if(!P)return;P.voiceEnabled=e.target.checked;P.audioLayersVersion=1;
 dirty=true;prevStale=true;histCommit();updateAudioSourceMode();buildLanes();syncSpeechSubtitles();updCap();
};
$("#enableStudioMusic").onchange=e=>{
 if(!P)return;P.musicMuted=!e.target.checked;dirty=true;prevStale=true;histCommit();buildLanes();
};
$("#music").addEventListener("change",()=>{if(P){P.musicMuted=false;updateAudioSourceMode()}});
$("#editOriginalAudio").onclick=()=>{
 const clip=originalAudioClip();if(!clip)return;
 soundState.selected=clip.id;showSoundEditor();$("#soundEditor").scrollIntoView({block:"nearest"});
};

function openSoundLibrary(){
  document.querySelector('#tabs button[data-p="p3"]').click();
  soundBox.scrollIntoView({block:"start",behavior:"smooth"});
  $("#soundSearch").focus({preventScroll:true});
}
$("#openSfxLibrary").onclick=openSoundLibrary;
const audioControl=document.querySelector("#soundListen");
async function loadSounds(){
  soundState.catalog=await api("/api/sounds");
  if(!Array.isArray(soundState.catalog))soundState.catalog=[];
  showSounds();
}
function showSounds(){
  const query=$("#soundSearch").value.toLowerCase().trim();
  const hasReferences=soundState.catalog.some(sound=>!!sound.pack);
  const available=soundState.catalog.filter(sound=>sound.kind!=="original-source"&&(soundState.includeLegacy||!!sound.pack||sound.category==="sounds"));
  const matchesGroup=(sound,key)=>key==="all"||(key==="studio-pro"?sound.pack==="studio-pro":key==="starter"?(sound.recommended===true || sound.pack==="studio-pro" || sound.pack==="instagram-hugo")
    :key==="youtube"?sound.pack==="youtube-mondal":key==="hugo"?sound.pack==="instagram-hugo":soundGroup(sound)===key);
  const familyKey=sound=>sound.name.replace(/^(if_|ui_)/,"").replace(/_?\d+$/,"");
  const groupSounds=available.filter(sound=>matchesGroup(sound,soundState.group));
  const families=[...new Set(groupSounds.map(familyKey))];
  const familySelect=$("#soundFamily");
  familySelect.replaceChildren(new Option("Tất cả loại tiếng",""));
  for(const family of families){
    const example=groupSounds.find(sound=>familyKey(sound)===family);
    const title=soundTitle(example).replace(/ · mẫu \d+$/,"");
    familySelect.add(new Option(title+" ("+groupSounds.filter(sound=>familyKey(sound)===family).length+")",family));
  }
  familySelect.value=soundState.family;
  $("#soundFamilyLabel").hidden= !["motion","click","alert","text"].includes(soundState.group);
  const list=available.filter(sound=>{
    const group=soundGroups.find(g=>g[0]===soundGroup(sound));
    const searchable=[sound.name,sound.category,soundTitle(sound),group[1]].join(" ").toLowerCase();
    return matchesGroup(sound,soundState.group)&&(!soundState.family||familyKey(sound)===soundState.family)&&searchable.includes(query);
  });
  $("#soundGroups").replaceChildren();
  for(const [key,title] of soundGroups){
    const count=available.filter(sound=>matchesGroup(sound,key)).length;
    if(!count && key!=="starter" && key!=="all")continue;
    const button=document.createElement("button");button.type="button";
    button.textContent=title+" ("+count+")";
    button.classList.toggle("on",soundState.group===key);
    button.setAttribute("aria-pressed",String(soundState.group===key));
    button.onclick=()=>{soundState.group=key;soundState.family="";$("#soundSearch").value="";showSounds()};
    $("#soundGroups").append(button);
  }
  $("#soundGroupHint").textContent=soundState.group==="starter"&&!hasReferences
    ?"Bộ âm thanh tham khảo chưa được cài trên máy này. Có thể nhập file của bạn hoặc mở kho cũ."
    :soundGroups.find(g=>g[0]===soundState.group)[2];
  $("#soundLibrary").replaceChildren();
  $("#soundStatus").textContent=list.length+" âm thanh trong nhóm · Nghe thử rồi thêm tại kim đỏ";
  if(!list.length){
    const empty=document.createElement("small");
    empty.textContent=query?"Không có kết quả trong nhóm này. Chọn Tất cả để tìm ở nhóm khác.":"Nhóm này chưa có âm thanh. Có thể dùng Nhập âm thanh ở trên.";
    $("#soundLibrary").append(empty);
  }
  for(const sound of list){
    const row=document.createElement("div");row.className="sound-row";
    const label=document.createElement("span");label.textContent=soundTitle(sound);
    const original=document.createElement("small");original.textContent=sound.pack==="studio-pro"?"✨ Studio Pro · 48kHz Stereo":sound.pack==="instagram-hugo"?"Trích từ clip Hugo":sound.pack==="youtube-mondal"?"Pack tác giả · Mondal Screen · "+(sound.duration||0)+"s":sound.name;
    if(sound.sourceUrl){
      const source=document.createElement("a");source.textContent=" · Nguồn";
      source.href=sound.sourceUrl;source.target="_blank";source.rel="noopener";original.append(source);
    }
    label.append(original);
    const listen=document.createElement("button");listen.textContent="▶ Nghe";
    listen.onclick=()=>{audioControl.src=sound.url;audioControl.hidden=false;audioControl.play().catch(()=>{})};
    const add=document.createElement("button");add.textContent="+ Tại kim";add.title="Đặt tiếng này tại vị trí kim đỏ trên timeline";
    add.onclick=async()=>{
      if(!P)return;
      try{
        const info=await api("/api/sound-info?id="+sound.id);if(info.error)throw Error(info.error);
        const start=clamp(vc.currentTime,0,Math.max(0,total()-.02));
        const clip={id:crypto.randomUUID(),soundId:sound.id,name:soundTitle(sound),start,
          duration:Math.min(info.duration,total()-start),sourceDuration:info.duration,
          offset:0,speed:1,volume:.5,fadeIn:.005,fadeOut:.02,muted:false,peaks:info.peaks};
        P.soundClips??=[];P.soundClips.push(clip);soundState.selected=clip.id;
        soundChanged();showSoundEditor();
      }catch(error){$("#soundStatus").textContent=error.message}
    };
    row.append(label,listen,add);$("#soundLibrary").append(row);
  }
}
$("#soundSearch").oninput=showSounds;
$("#soundLegacy").onchange=e=>{soundState.includeLegacy=e.target.checked;soundState.family="";showSounds()};
$("#mixPolishToggle").onchange=e=>{if(!P)return;P.mix=P.mix||{};P.mix.polish=e.target.checked;soundChanged();};
$("#autoSfxBtn").onclick=async()=>{
  if(!P)return;
  $("#soundStatus").textContent="Đang đồng bộ SFX theo Zoom / Graphic / Chuyển cảnh…";
  try{
    const res=await api("/api/audio/auto-sfx",{project:P});
    if(res.error)throw Error(res.error);
    P.soundClips=res.soundClips||[];
    P.audioLayersVersion=1;
    P.mix=P.mix||{};P.mix.polish=true;
    soundChanged();
    $("#soundStatus").textContent=res.added?`Đã tự gắn ${res.added} tiếng Studio Pro đúng nhịp hiệu ứng!`:"Chưa có Camera Zoom / Graphic / Chuyển cảnh nào trong video để gắn SFX tự động.";
  }catch(err){$("#soundStatus").textContent=err.message}
};
$("#soundFamily").onchange=e=>{soundState.family=e.target.value;showSounds()};
$("#soundImport").onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  try{
    if(file.size>30*1024*1024)throw Error("Tối đa 30 MB");
    const response=await fetch("/api/sounds/import",{method:"POST",headers:{"X-Filename":encodeURIComponent(file.name)},body:file});
    const result=await response.json();if(!response.ok)throw Error(result.error);
    await loadSounds();
  }catch(error){$("#soundStatus").textContent=error.message}
  e.target.value="";
};
function soundChanged(){updateAudioSourceMode();dirty=true;prevStale=true;buildLanes();histCommit()}
function selectedSound(){return P?.soundClips?.find(c=>c.id===soundState.selected)}
function showSoundEditor(){
  const panel=$("#soundEditor");panel.replaceChildren();
  const clip=selectedSound();if(!clip)return;
  const heading=document.createElement("h4");heading.textContent=(clip.kind==="original"?"Chỉnh âm thanh gốc · ":"Chỉnh hiệu ứng âm thanh · ")+clip.name;panel.append(heading);
  const fields=[["name","Tên","text"],["start","Bắt đầu (s)","number"],["duration","Thời lượng (s)","number"],
    ["offset","Cắt đầu nguồn (s)","number"],["speed","Tốc độ ×","number"],["volumeDb","Âm lượng (dB)","number"],
    ["fadeIn","Fade vào (s)","number"],["fadeOut","Fade ra (s)","number"]];
  for(const [key,title,type] of fields){
    const label=document.createElement("label");label.textContent=title;
    const input=document.createElement("input");input.type=type;input.value=key==="volumeDb"?Math.round(20*Math.log10(Math.max(.001,clip.volume))*10)/10:clip[key]??0;
    if(type==="number"){input.step=".01";input.min=key==="speed"?".25":"0"}
    if(key==="volumeDb"){input.min="-60";input.max="6";}if(key==="speed")input.max="4";
    input.onchange=()=>{
      const next=type==="number"?input.valueAsNumber:input.value;
      if(type==="number"&&!Number.isFinite(next))return;
      if(key==="volumeDb")clip.volume=10**(clamp(next,-60,6)/20);else clip[key]=next;normalizeSound(clip);soundChanged();showSoundEditor();
    };
    label.append(input);panel.append(label);
  }
  const actions=document.createElement("div");actions.className="row";
  for(const [title,fn] of [
    [clip.muted?"Bật tiếng":"Tắt tiếng",()=>{clip.muted=!clip.muted}],
    ["Nhân bản",()=>{const copy=structuredClone(clip);copy.id=crypto.randomUUID();P.soundClips.push(copy);soundState.selected=copy.id}],
    ["Chia tại kim",()=>{const cut=vc.currentTime-clip.start;if(cut<=.01||cut>=clip.duration-.01)return;
      const copy=structuredClone(clip);copy.id=crypto.randomUUID();copy.start+=cut;copy.offset+=cut*clip.speed;copy.duration-=cut;
      clip.duration=cut;clip.fadeOut=0;copy.fadeIn=0;P.soundClips.push(copy);soundState.selected=copy.id}],
    ["Xóa",()=>{P.soundClips=P.soundClips.filter(x=>x.id!==clip.id);soundState.selected=null}]
  ]){
    const button=document.createElement("button");button.textContent=title;
    button.onclick=()=>{fn();soundChanged();showSoundEditor()};actions.append(button);
  }
  const listen=document.createElement("button");listen.textContent="▶ Nghe sau chỉnh";
  listen.onclick=async()=>{
    listen.disabled=true;
    try{
      const result=await api("/api/sound-preview",clip);if(result.error)throw Error(result.error);
      audioControl.src=result.url;audioControl.hidden=false;await audioControl.play();
    }catch(error){$("#soundStatus").textContent=error.message}
    finally{listen.disabled=false}
  };
  actions.prepend(listen);panel.append(actions);
  const note=document.createElement("small");note.textContent="Kéo thân clip để dời, kéo hai mép để cắt. Xuất bản xem thử để nghe bản phối.";panel.append(note);
}
function normalizeSound(clip){
  clip.speed=clamp(clip.speed,.25,4);clip.volume=clamp(clip.volume,0,2);
  clip.start=clamp(clip.start,0,Math.max(0,total()-.02));
  clip.offset=clamp(clip.offset,0,Math.max(0,clip.sourceDuration-.02*clip.speed));
  clip.duration=clamp(clip.duration,.02,Math.max(.02,Math.min(total()-clip.start,(clip.sourceDuration-clip.offset)/clip.speed)));
  clip.fadeIn=clamp(clip.fadeIn,0,clip.duration);
  clip.fadeOut=clamp(clip.fadeOut,0,clip.duration-clip.fadeIn);
}
function sound_library_slice(clips,start,end){
  return clips.flatMap(clip=>{
    const a=Math.max(start,clip.start),b=Math.min(end,clip.start+clip.duration);
    return b>a?[{...clip,start:a-start,_head:a-clip.start,_fullDuration:clip.duration,duration:b-a}]:[];
  });
}
const legacyLanes=buildLanes;
buildLanes=function(){
  legacyLanes();if(!P)return;
  const el=$("#lanes");
  el.querySelectorAll(".lanelabel").forEach(x=>x.remove());
  const bars=[...el.querySelectorAll(".bar")];
  let top=0;
  function group(key,title,n,place,extraEl){
    const header=document.createElement("div");header.className="track-heading";header.style.top=top+"px";
    const button=document.createElement("button");
    const collapsed=soundState.collapsed.has(key);button.textContent=(collapsed?"▸ ":"▾ ")+title+" · "+n;
    button.onclick=()=>{collapsed?soundState.collapsed.delete(key):soundState.collapsed.add(key);buildLanes()};
    header.append(button);
    if(extraEl)header.append(extraEl);
    el.append(header);top+=27;
    if(!collapsed)place();
  }
  const renderTalkerGroup=()=>{
    if(!P.talker||typeof window.renderTalkerTrack!=="function")return;
    let actionNode=null;
    const collapsed=soundState.collapsed.has("talker");
    // Render track inside normal visual layer stack (with inline controls on header)
    const header=document.createElement("div");header.className="track-heading";header.style.top=top+"px";
    const button=document.createElement("button");
    button.textContent=(collapsed?"▸ ":"▾ ")+"👤 Người nói · 1";
    button.onclick=()=>{collapsed?soundState.collapsed.delete("talker"):soundState.collapsed.add("talker");buildLanes()};
    header.append(button);
    el.append(header);top+=27;
    if(!collapsed){
      top+=window.renderTalkerTrack(el,top,act=>{actionNode=act;header.append(act)});
    }else{
      window.renderTalkerTrack(document.createElement("div"),0,act=>{actionNode=act;header.append(act)});
    }
  };
  const tz=typeof window.talkerPriority==="function"?window.talkerPriority():"below_overlay";
  const visualOrder=tz==="top"
    ?[["talker","👤 Người nói"],["point","Chú thích"],["text","Chữ"],["layer","Video / ảnh phụ"],["voice","Lời đọc"]]
    :tz==="below_text"
    ?[["point","Chú thích"],["text","Chữ"],["talker","👤 Người nói"],["layer","Video / ảnh phụ"],["voice","Lời đọc"]]
    :[["point","Chú thích"],["text","Chữ"],["layer","Video / ảnh phụ"],["talker","👤 Người nói"],["voice","Lời đọc"]];
  for(const [key,title] of visualOrder){
    if(key==="talker"){renderTalkerGroup();continue}
    const list=bars.filter(b=>b.dataset.k===key);
    if(key==="voice"&&P.voiceEnabled===false){list.forEach(b=>b.hidden=true);continue}
    const visible=list;
    list.forEach(b=>b.hidden=true);
    group(key,title,visible.length,()=>{
      const ends=[];let count=0;
      for(const b of visible){
        const scene=P.slots[+b.dataset.i],j=+b.dataset.j;
        // Visual rows follow stacking order, even when their times do not overlap.
        let lane=j;
        if(key==="voice"){
          const line=P.lines[j];lane=ends.findIndex(end=>end<=line.a);
          if(lane<0)lane=ends.length;ends[lane]=line.b;
        }
        b.hidden=false;b.style.top=(top+lane*LANE_H)+"px";count=Math.max(count,lane+1);
      }
      top+=count*LANE_H+4;
    });
  }
  const sounds=P.soundClips||[];
  for(const [trackKey,trackTitle,trackSounds] of [
    ["original","Audio video gốc",sounds.filter(clip=>clip.kind==="original")],
    ["sfx","Hiệu ứng âm thanh",sounds.filter(clip=>clip.kind!=="original")]
  ]){
  if(trackKey==="original"&&!trackSounds.length)continue;
  group(trackKey,trackTitle,trackSounds.length,()=>{
    const ends=[];
    for(const clip of [...trackSounds].sort((a,b)=>a.start-b.start)){
      let lane=ends.findIndex(end=>end<=clip.start);if(lane<0)lane=ends.length;ends[lane]=clip.start+clip.duration;
      const b=document.createElement("div");b.className="bar sfx"+(clip.kind==="original"?" original-audio":"")+(soundState.selected===clip.id?" sel":"");
      b.dataset.clipId=clip.id;
      b.style.cssText=`left:${10+clip.start*PXS}px;width:${Math.max(8,clip.duration*PXS)}px;top:${top+lane*LANE_H}px;opacity:${clip.muted?.45:1}`;
      b.title=clip.name+" · "+clip.start.toFixed(2)+"s";b.tabIndex=0;
      const allPeaks=clip.peaks||[];
      const first=Math.floor(clip.offset/clip.sourceDuration*allPeaks.length);
      const last=Math.ceil((clip.offset+clip.duration*clip.speed)/clip.sourceDuration*allPeaks.length);
      const cropped=allPeaks.slice(first,last);
      const peaks=Array.from({length:96},(_,i)=>{
        const value=cropped[Math.min(cropped.length-1,Math.floor(i/96*cropped.length))]||0;
        const t=i/96*clip.duration;
        const fade=Math.min(1,clip.fadeIn?t/clip.fadeIn:1,clip.fadeOut?(clip.duration-t)/clip.fadeOut:1);
        return Math.min(1,value*clip.volume*fade);
      });
      const svg='<svg viewBox="0 0 96 24" preserveAspectRatio="none">'+peaks.map((v,i)=>`<path d="M${i},${12-v*11}v${v*22}" stroke="white"/>`).join("")+'</svg>';
      b.innerHTML='<i class="hl"></i><span>'+esc(clip.name)+'</span><i class="hr"></i>'+svg;
      const edit=()=>{soundState.selected=clip.id;if(window.StudioInspector){window.StudioInspector.openAudio(clip.id);return}openSoundLibrary();showSoundEditor();$("#soundEditor").scrollIntoView({block:"nearest"})};
      b.oncontextmenu=e=>{e.preventDefault();e.stopPropagation();edit()};
      b.onkeydown=e=>{if(e.key==="Enter")edit()};
      b.onpointerdown=e=>{
        if(e.button!==0)return;e.preventDefault();e.stopPropagation();edit();
        b.setPointerCapture(e.pointerId);
        const original={...clip},x=e.clientX;
        const part=e.target.classList.contains("hl")?"left":e.target.classList.contains("hr")?"right":"move";
        b.onpointermove=ev=>{
          const delta=(ev.clientX-x)/PXS;
          if(part==="move")clip.start=clamp(original.start+delta,0,Math.max(0,total()-original.duration));
          if(part==="right")clip.duration=original.duration+delta;
          if(part==="left"){
            const d=clamp(delta,-Math.min(original.start,original.offset/original.speed),original.duration-.02);
            clip.start=original.start+d;clip.offset=original.offset+d*original.speed;clip.duration=original.duration-d;
          }
          normalizeSound(clip);b.style.left=(10+clip.start*PXS)+"px";b.style.width=Math.max(8,clip.duration*PXS)+"px";
        };
        const finish=()=>{b.onpointermove=null;b.onpointerup=null;b.onpointercancel=null;soundChanged();showSoundEditor()};
        b.onpointerup=finish;b.onpointercancel=finish;
      };
      el.append(b);
    }
    top+=ends.length*LANE_H+4;
  });
  }
  if(P.music?.path&&!P.musicMuted){
    group("music","Nhạc nền",1,()=>{
      const b=document.createElement("button");b.className="bar voice";
      b.style.cssText=`left:10px;top:${top}px;width:${Math.max(8,total()*PXS)}px`;
      b.textContent="♫ "+P.music.path.split(/[\\/]/).pop()+" · "+Math.round(P.music.vol*100)+"%";
      b.onclick=()=>{document.querySelector('#tabs button[data-p="p3"]').click();$("#mvol").focus()};
      el.append(b);top+=LANE_H+4;
    });
  }
  el.style.height=top+"px";
};
const originalSourceAfterLoad=afterLoad;
afterLoad=function(){originalSourceAfterLoad();P.audioLayersVersion=1;updateAudioSourceMode()};
loadSounds().catch(error=>{$("#soundStatus").textContent=error.message});
