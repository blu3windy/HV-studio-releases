"use strict";
const rhythmBox=document.createElement("section");
rhythmBox.className="box";rhythmBox.id="voiceRhythmBox";
rhythmBox.innerHTML='<b>Nhịp đọc từng câu</b><p>Đo lời đọc ở tốc độ tự nhiên, rồi gợi ý tốc độ riêng để giảm khoảng chờ cuối câu. Nghe mẫu trước khi áp dụng.</p><div class="row"><button id="analyzeVoiceRhythm" class="pri">Phân tích nhịp đọc</button><button id="applyVoiceRhythm" disabled>Áp dụng nhịp gợi ý</button></div><p id="voiceRhythmStatus" role="status"></p><div id="voiceRhythmReport" style="max-height:260px;overflow:auto"></div><audio id="voiceRhythmAudio" controls hidden></audio>';
$("#voiceAudio").closest(".box").after(rhythmBox);
let rhythmProposal=null;
function renderRhythmReport(report){
 const panel=$("#voiceRhythmReport");panel.replaceChildren();
 for(const row of report){
  const container=document.createElement("div");container.className="row";
  const label=document.createElement("span");
  label.textContent="Câu "+(row.index+1)+" · "+row.rate+" · đọc "+row.speech+"s / ô "+row.window+"s · chờ cuối "+row.gap+"s";
  const play=document.createElement("button");play.textContent="▶ Nghe câu";
  play.onclick=()=>{
   const audio=$("#voiceRhythmAudio");audio.src=row.sample;audio.hidden=false;audio.play().catch(error=>{$("#voiceRhythmStatus").textContent=error.message});
  };
  container.append(label,play);panel.append(container);
 }
}
$("#analyzeVoiceRhythm").onclick=async()=>{
 if(!P)return;
 const button=$("#analyzeVoiceRhythm");button.disabled=true;
 $("#applyVoiceRhythm").disabled=true;rhythmProposal=null;
 $("#voiceRhythmStatus").textContent="Đang tạo và đo từng câu…";
 try{
  await save();
  const project=P,snapshot=JSON.stringify(P);
  const result=await api("/api/voices/rhythm",{project:JSON.parse(snapshot)});
  if(result.error)throw Error(result.error);
  if(P!==project||JSON.stringify(P)!==snapshot)throw Error("Dự án đã đổi trong lúc phân tích. Bấm phân tích lại.");
  rhythmProposal={project,snapshot,result};
  renderRhythmReport(result.report);
  $("#applyVoiceRhythm").disabled=false;
  $("#voiceRhythmStatus").textContent="Đã đo xong. Nghe thử rồi áp dụng; tốc độ riêng từng câu sẽ hiện trong tab Lời đọc.";
 }catch(error){$("#voiceRhythmStatus").textContent=error.message}
 finally{button.disabled=false}
};
$("#applyVoiceRhythm").onclick=()=>{
 if(P?.voiceEnabled===false){$("#voiceRhythmStatus").textContent="Bật Giọng đọc tự động để áp dụng nhịp gợi ý.";return}
 const proposal=rhythmProposal;
 if(!proposal||P!==proposal.project||JSON.stringify(P)!==proposal.snapshot){
  $("#voiceRhythmStatus").textContent="Dự án đã đổi. Phân tích lại để cập nhật các câu.";return;
 }
 P.lines=proposal.result.lines;P.rate=proposal.result.rate;$("#rate").value=P.rate;
 P.voiceRhythmReport=proposal.result.report;
 dirty=true;prevStale=true;histCommit();renderLines();buildLanes();updCap();
 $("#applyVoiceRhythm").disabled=true;rhythmProposal=null;
 $("#voiceRhythmStatus").textContent="Đã áp dụng tốc độ riêng. Xuất bản xem thử để kiểm tra cùng hình.";
};
const rhythmShortcut=document.createElement("button");
rhythmShortcut.textContent="Căn nhịp giọng";
rhythmShortcut.onclick=()=>{
 document.querySelector('#tabs button[data-p="p3"]').click();
 rhythmBox.scrollIntoView({block:"start",behavior:"smooth"});
};
$("#addLine").after(rhythmShortcut);
const originalAfterLoad=afterLoad;
afterLoad=function(){
 originalAfterLoad();rhythmProposal=null;$("#applyVoiceRhythm").disabled=true;
 renderRhythmReport(P.voiceRhythmReport||[]);$("#voiceRhythmStatus").textContent="";
};