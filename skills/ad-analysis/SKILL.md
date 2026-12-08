---
name: ad-analysis
description: Phân tích video quảng cáo (Kho sáng tạo, video mẫu HV Studio, file người dùng đưa). Công cụ đi kèm tự mổ video thành điểm cắt, ảnh từng cảnh, chữ trên hình và lời có mốc giờ; từ đó ra phiếu dựng lại từng cảnh (dùng trước khi clone) và/hoặc hồ sơ creative tổng thể (pain point, angle, hook, cấu trúc thuyết phục, giả thuyết test). Dùng khi người dùng nói phân tích video, mổ video, xem kỹ video mẫu, trước khi clone/dựng lại. Không thay cho báo cáo KPI.
---

# Phân tích video quảng cáo

Hai đầu ra, cùng đi từ một lần mổ video:

| Người dùng cần | Làm |
|---|---|
| Clone, dựng lại, "xem kỹ video mẫu", "video clone ra còn kém" | Bước 0 + **Phiếu dựng lại** |
| Hiểu vì sao creative bán hàng, lưu catalog, lên kế hoạch test | Bước 0 + **Hồ sơ tổng thể** (schema `1.0`) |

Yêu cầu chung chung "phân tích video này" thì làm cả hai. Video từ Kho sáng tạo, video mẫu của HV Studio và file người dùng đưa đi cùng một quy trình; không tự đổi format sau mỗi lần chạy.

## Bước 0: mổ video bằng công cụ (luôn chạy trước)

```powershell
{{STUDIO_PY}} -X utf8 "{{SKILLS_DIR}}/ad-analysis/scripts/mo_video.py" "<video>" --out "{{STUDIO_DATA}}/ad_analysis/mo/<tên-video>"
```

Thêm `--lang es` (hoặc `en`, `vi`, `tl`…) khi đã biết ngôn ngữ. Video 1 phút mất vài phút trên CPU: chạy nền nếu công cụ có giới hạn thời gian, đừng chạy hai bản cùng lúc.

Ra `phieu-dung-lai.md`, `teardown.json`, `sheets/canh_*.jpg`:

- mọi điểm cắt, gồm jump cut cùng khung và chuyển mềm, không giới hạn số cảnh;
- ảnh từng cảnh kèm mã cảnh và giây;
- chữ trên hình: nội dung, lúc hiện/tắt, vị trí và cỡ theo % khung, tách phụ đề khỏi tiêu đề/nhãn;
- lời nói theo câu và theo cảnh, tốc độ nói.

Đây là **số đo của máy, phải soát**:

1. Mở xem **tất cả** ảnh trong `sheets/`. Không nhận xét về hình khi chưa mở ảnh.
2. Máy đọc chữ hay dính liền từ, sai dấu, đọc nhầm chữ trên bao bì; máy nghe hay sai tên thương hiệu. Sửa theo ảnh và lời, ghi rõ chỗ còn không chắc.
3. Thấy cảnh đổi mà công cụ gộp (hoặc tách thừa) thì sửa theo ảnh; cần chắc thì trích thêm khung đúng giây đó bằng ffmpeg.
4. Dòng "Máy chưa đo được" nghĩa là thiếu thư viện hoặc model. Tự bù bằng công cụ khác của session; không bù được thì nói rõ phần thiếu, không đoán lời hay chữ. Thiếu model nghe: thêm `--download-model` sau khi người dùng đồng ý tải.

## Phiếu dựng lại (để clone)

Điền ba cột còn trống trong `phieu-dung-lai.md` cho **từng cảnh**:

- **Hình:** ai/cái gì, cỡ cảnh và góc máy, nền, hành động, máy đứng yên hay chuyển động, zoom.
- **Đồ hoạ, hiệu ứng, kiểu chữ:** font (đậm/mảnh, hoa/thường), màu chữ, viền/nền chữ, từ được tô sáng, ảnh chèn, khung tách nền, huy hiệu, mũi tên, chuyển cảnh, tiếng động.
- **Người nói, callout, layer:** liệt kê từng LỚP chồng trên nền, từ dưới lên trên, kèm vị trí theo % khung (tâm ngang x, tâm dọc y, rộng w): nền (clip/ảnh gì); **người nói** có xuất hiện và đang mở miệng nói trực diện không — phân biệt rõ 3 trường hợp: `lớp talker tách nền` (đứng chỗ nào, to cỡ nào), `người nói toàn khung hình`, hay `không có người nói (chỉ B-roll / VO, bỏ qua Lip-sync)`; chữ thuộc kiểu nào (chip trắng chữ đen, chữ đỏ viền trắng, tiêu đề xanh, tem vàng, phụ đề); **mũi tên / chú thích** trỏ vào đâu; **khung khoanh đỏ**; **biểu tượng thành phần**; ghép **trước/sau** (nửa trên/nửa dưới); **lưới ảnh khách** (mấy cột × mấy hàng); **ảnh trang shop / giá**; **khung chốt** cuối video. Cảnh chỉ có một clip trơn thì ghi "chỉ nền".
- **Âm thanh / SFX:** từng tiếng động trong cảnh: tiếng gì (pop, whoosh, ding, swipe, pháo giấy, tiếng bôi, tiếng hộp mở…), giây nào trong cảnh, vì sao ở đó (chữ bật ra → pop; chuyển cảnh → whoosh; khoanh đỏ / mũi tên → ding hoặc swipe; chốt CTA → ding / cash). Có nhạc nền không, nhạc to cỡ nào so với tiếng động. Cảnh im lặng thì ghi "không có". Cách dò xem mục "Âm thanh và tiếng động" bên dưới.
- **Kho mình có cảnh này?** Ghi HAI vế: **hành động của mẫu** (cầm hộp, chỉ tay lên, bôi lên môi, gật đầu, mở nắp, nói thẳng vào camera…, kèm giây bắt đầu và kết thúc hành động) và **hành động của clip mình chọn** (file đã mở xem, đoạn từ giây nào). `có` chỉ khi hai hành động giống nhau và cùng nhịp. Không khớp thì ghi cách khác: chỉnh điểm vào / tốc độ, cắt cận, đổi clip, tạo cảnh bằng Muse, quay thêm. Không ghi `có` hay `gần giống` chỉ vì cùng tên hạng mục, và không lấy clip ngẫu nhiên lấp chỗ.

Thêm vào đầu phiếu mục **"5 thứ tạo nên video này"**: những đặc điểm mà thiếu thì bản clone nhìn kém hẳn (ví dụ nhịp cắt, hook hình 0–3 giây, kiểu chữ, một hiệu ứng đặc trưng, chất lượng nguồn hình), mỗi cái kèm mã cảnh.

Khi được giao dựng lại, bám phiếu: giữ số cảnh, độ dài từng cảnh, vị trí và cỡ chữ; cảnh nào kho `không` có thì báo người dùng trước, không lấy clip ngẫu nhiên cùng hạng mục lấp vào. Dựng xong chạy lại bước 0 trên bản render và so hai phiếu từng cảnh (độ dài, chữ, hình); lệch chỗ nào sửa chỗ đó rồi mới giao.

### Dựng đủ lớp (không chỉ một clip + chữ mỗi cảnh)

Bản clone chỉ gắn một clip và một dòng chữ cho mỗi cảnh luôn trông kém mẫu. Mỗi cảnh phải có đúng các lớp ghi ở cột "Người nói, callout, layer". Studio có sẵn lệnh dựng từng lớp, **không tự tính số vị trí bằng tay**: `POST {{STUDIO_URL}}/api/easy/edit` với `"product"` và `"name"` (tên dự án) cộng:

| Lớp | Lệnh |
|---|---|
| nền | `"action":"clip","slot":<cảnh từ 0>,"clip":"<id>"` |
| chữ | `"action":"text","slot":..,"text":"..","recipe":"glassDark\|glassLight\|thinOutline\|heavyOutline\|dualGlow\|chipWhite\|hookRed\|productBlue\|ctaGold\|warningYellow\|calloutRed\|alertRed\|serifTitle\|serifCard\|newsCaption\|keywordBlock\|figmaSpotlight\|viralCyan\|viralGold","y":<% dọc>`; tuỳ chọn `"bgOpacity":0..1,"strokeWidth":0..0.24,"shadow":0..1,"anim":"slide\|pop\|bounce\|drop\|fade\|wipe"`; thêm `"add":true` cho khối chữ thứ hai |
| người nói | `"action":"talker","clip":"<id cutout>","a":<giây đầu>,"b":<giây cuối>,"x":50,"y":80,"sw":60,"audio":false` (một lệnh cho cả video, máy tự chia vào cảnh); cảnh đứng chỗ khác: `talker_place` (`slot`,`x`,`y`,`sw`); bỏ: `talker_remove` |
| ảnh/clip chèn (biểu tượng thành phần, trang shop, khoanh đỏ) | `"action":"layer","slot":..,"clip":"<id>","x":..,"y":..,"w":..,"t0":..,"anim":"slide\|fade\|pop","shape":"rect\|rounded\|oval\|circle..."` |
| chú thích mũi tên | `"action":"callout","slot":..,"text":"<=48 ký tự","x":..,"y":..(đầu mũi tên),"lx":..,"ly":..(chỗ nhãn)` |
| trước/sau | `"action":"compare","slot":..,"before":"<id>","after":"<id>"` |
| lưới ảnh khách | `"action":"grid","slot":..,"clips":["<id>",..],"cols":3,"rows":4` |
| làm lại một cảnh | `"action":"clear","slot":..,"what":"layers\|callouts\|texts\|all"` (không xoá người nói) |
| chọn đoạn + tốc độ | `"action":"fit","slot":..,"clips":["<id>",..]` (tối đa 12 ứng viên, bỏ trống thì dùng clip đang đặt): máy trượt từng clip, thử tốc độ 0.5 → 2 và đặt `in`/`speed` có nhịp cử động giống mẫu nhất; điểm thấp thì trả `ok:false` kèm lý do, không đổi gì |
| chỉnh tay | `"action":"clip","slot":..,"in":<giây của clip nguồn>,"speed":<0.25–4>` (bỏ `clip` thì giữ clip đang đặt; thêm `clip` để đổi clip). Người nói: `"action":"talker",..,"in":<giây của clip nguồn bắt đầu chạy tại giây a>` hoặc `"fit":true` |
| tiếng động | `"action":"sfx","slot":..,"at":<giây trong cảnh>,"sound":"<tên hoặc mã>","why":".."`; tìm tiếng: `GET {{STUDIO_URL}}/api/easy/sfx?q=pop`; bật tiếng vút ở mọi điểm cắt: `"action":"whoosh","on":true`; xoá: `"action":"sfx_clear"` (thêm `slot` để chỉ xoá một cảnh) |
| giọng đọc AI | `"action":"voice","voice":"<mã giọng>","lines":["<lời cảnh 0>","<lời cảnh 1>",...]` (hoặc từng cảnh `"action":"voice","slot":..,"say":"..."`); co giãn độ dài cảnh khớp nhịp lời đọc thật (Voice-First): `"action":"voice_fit"` — kiểm 100% câu trong dải tốc độ `0.95×–1.15×` (2 cảnh chốt giá/CTA cuối `1.00×–1.08×`, viết câu cầu nối mượt thay vì nhảy cộc lốc); danh sách giọng 3 ngôn ngữ (VI: `vieneu:Trúc Ly` / `vieneu:Hải Đăng`; EN: `chatterbox:en:expressive`; ES: `chatterbox:es:expressive`) tại `GET {{STUDIO_URL}}/api/voices`; cài model 1-click: `POST {{STUDIO_URL}}/api/voices/download` |
| khớp khẩu hình (Lip-sync) | **CHỈ dùng cho cảnh/đoạn CÓ người mở miệng nói trực diện** (`talker` hoặc người nói toàn khung) khi thay thoại AI mới — video/cảnh không có người nói thì **BỎ QUA**. Kiểm `GET {{STUDIO_URL}}/api/lipsync/status` (`ready:true`, cần GPU NVIDIA) → soát Whisper ASR từng câu → cắt sát & ép im lặng số `0.0` (fade-out `25 ms`) sau `speech_end + 0.06 s`, chỉ dư `0.15–0.35 s` cuối cảnh → chạy `POST {{STUDIO_URL}}/api/lipsync` trên **clip MP4 gốc còn nền TRƯỚC** → unload VRAM → nếu làm lớp `talker` mới gọi `POST {{STUDIO_URL}}/api/lipsync/send-to-bg` tách nền **SAU CÙNG**; chuyển cảnh giữa 2 cảnh talker dùng `slideleft` `0.16 s` (tránh `zoomwhip`) |
| kiểm cổng trước render | `GET {{STUDIO_URL}}/api/easy/preflight?name=<tên>` — kiểm 6 nhóm luật (clip, hook 3s đầu, chữ/vùng an toàn, giọng đọc, nhạc nền, SFX không trùng liên tiếp); bản `final` tự động chặn 422 nếu còn `blockers` |

Toạ độ là % khung dọc 9:16, lấy từ số đo trong phiếu. `GET {{STUDIO_URL}}/api/easy/view?name=<tên>` trả lại từng cảnh với số lớp, chú thích và người nói đã đặt: dùng để kiểm đủ lớp trước khi render. Người nói phải là clip đã **tách nền** (nhóm cutout trong kho; mục "Tách nền" của Studio, xem thêm studio-rules). Chữ, giá, claim chỉ lấy từ sản phẩm của người dùng, không chép của mẫu.

### Chọn đúng đoạn clip và tốc độ

Điểm vào (`in`) mặc định của clip là ngẫu nhiên, nên cử động hay lệch mẫu (mẫu chỉ tay lên mà bản dựng bắt đầu giữa lúc đang nói; mẫu bôi 2 giây mà clip chỉ có 1,3 giây phải kéo dài). Với MỖI cảnh có người hoặc hành động:

1. Chọn 3–6 clip ứng viên đúng hành động ghi ở cột "Kho có cảnh này?" (đã mở xem ảnh, không chọn theo tên).
2. `fit` các ứng viên: máy đo nhịp cử động của cảnh mẫu rồi trượt từng clip, thử tốc độ 0.5 / 0.75 / 1 / 1.25 / 1.5 / 2, đặt `in` + `speed` tốt nhất. Kết quả `ok:false` nghĩa là không clip nào có nhịp khớp: đổi ứng viên, cắt cận, hoặc báo người dùng cần quay / tạo cảnh mới, **không lấy bừa**. Cảnh mẫu dưới ~0,7 giây hoặc gần như đứng yên thì máy đo không đáng tin: chọn tay.
3. **Máy chỉ đo nhịp, không biết hành động.** Luôn mở ảnh cạnh nhau: `GET {{STUDIO_URL}}/api/easy/sheet?name=<tên>` (cần đã dựng xem thử) ra ảnh từng cảnh: ba khung mẫu (đầu / giữa / cuối) bên trái, ba khung bản dựng bên phải. So từng cảnh: hành động có bắt đầu và kết thúc cùng lúc không, người có cùng tư thế không. Lệch thì sửa tay `in` (dời sớm / muộn) hoặc `speed` (×0.5 khi clip gốc quá nhanh, ×2 khi quá chậm; clip ngắn hơn cảnh thì chậm lại thay vì lặp) rồi dựng lại, soi lại tới khi khớp. Không giao bản chỉ chạy `fit` tự động.
4. Người nói: `"action":"talker",...,"fit":true` chọn điểm vào cho cử chỉ (chỉ tay, gật) trùng nhịp người trong mẫu, rồi soi ảnh cạnh nhau như trên.

### Âm thanh và tiếng động (SFX)

Bản dựng chỉ có nhạc nền thì nghe "câm" so với mẫu. Quy trình:

1. **Dò mẫu:** `{{STUDIO_PY}} -X utf8 "{{SKILLS_DIR}}/ad-analysis/scripts/sfx_probe.py" "<video mẫu>" --teardown "<thư mục mổ>/teardown.json"` liệt kê mốc âm thanh tăng đột ngột, gắn với điểm cắt / chữ bật ra gần nhất. Nhạc nền có nhịp sẽ lẫn vào nên mốc không tách được bằng phổ; chỉ tin mốc trùng điểm cắt, chữ bật ra, khoanh đỏ hoặc có cú nổ cao tần rõ (pháo giấy). Nghe lại đoạn nghi ngờ (`ffmpeg -ss <giây-0.3> -t 1`), điền cột "Âm thanh / SFX" của phiếu.
2. **Người dùng duyệt:** đưa danh sách (giây, tiếng, lý do) cho người dùng xem một lần trước khi đặt; mốc không chắc thì ghi "không chắc", đừng tự đặt hết.
3. **Đặt:** tìm tiếng bằng `GET {{STUDIO_URL}}/api/easy/sfx?q=<pop|whoosh|ding|swipe|party popper...>`; đặt từng tiếng bằng `sfx` (với `whoosh` chuyển cảnh nên đặt sớm `0.14–0.16 s` trước điểm cắt — pre-lap); muốn tiếng vút ở mọi điểm cắt thì `whoosh`. Cân âm lượng theo RMS gốc từng file (file nhẹ ~`-22 dB` nâng `1.35–1.45`, file mạnh ~`-10 dB` hạ `~0.85`), tránh file chói tần cao (`hi > 4 kHz`) và không đặt trùng 2 file liên tiếp.
4. **Nhạc nền:** video không có lời đọc thì nhạc là âm thanh chính; Studio tự đưa nhạc về mức nghe được, âm lượng mặc định 1.0 (mẫu thường khoảng −15 đến −20 dB). Chọn gu nhạc khớp thị trường (ads Skincare/Bác sĩ US-EU ưu tiên Lo-Fi Beauty/Chill êm đều từ giây 0, tránh nhạc review phim dồn dập hoặc bản có intro `< -28 dB` gây hố im lặng giữa 2 câu thoại).
5. **Kiểm có thật sự nghe được:** sau khi dựng xem thử (và sau bản cuối), `GET {{STUDIO_URL}}/api/easy/audio-check?name=<tên>` (thêm `&quality=final` cho bản cuối) đo bằng ffmpeg đúng tại giây từng tiếng động so với đoạn ngay trước đó. `ok:false` hoặc có `problems` thì sửa (tiếng không đặt được, quá nhỏ, không nổi hơn nhạc) rồi dựng lại; báo người dùng "có / không có tiếng động" kèm kết quả đo.

## Hồ sơ tổng thể

Phân tích cả quảng cáo thành **một hồ sơ** theo schema `1.0`. Mốc giờ, lời, chữ lấy từ `teardown.json` đã soát.

## Đầu vào và phạm vi

- Bám creative và sản phẩm/mục tiêu người dùng đã cung cấp. Không tự tìm hoặc đổi sản phẩm. Chưa biết sản phẩm muốn áp dụng thì `adaptation.target_product=null`, `fit=unknown`; không đoán công dụng để điền chỗ trống.
- Kho sáng tạo: đọc metadata/media của đúng Library ID từ `{{STUDIO_URL}}/api/spy/catalog` hoặc `{{STUDIO_DATA}}/spy_catalog.json`. Dùng file media đã tải, không lấy thumbnail hay copy quảng cáo làm bằng chứng rằng đã xem video.
- HV Studio: lấy video mẫu của dự án (`comp`), không nhầm với bản render của mình. Metadata và ghi chú cảnh có thể hỗ trợ định vị, nhưng kiểm tra lại với video gốc. Người dùng yêu cầu phân tích bản dựng thì dùng đúng file bản dựng.
- Dùng các công cụ xem video/ảnh, nghe hoặc transcribe đang có trong session. Đọc đầy đủ phần hình và tiếng khi có khả năng. Trích frame/chữ/lời theo mốc phù hợp với nhận xét; không bắt buộc một số frame cố định cho mọi video. Nếu chỉ xem được một phần hoặc chỉ có text, ghi đúng `coverage` và `audio_reviewed`, liệt kê phần thiếu. Không gọi đó là phân tích đầy đủ.
- Giữ nguyên lời thoại/chữ/CTA trong bằng chứng. Bản dịch hoặc diễn giải phải được nhận diện là diễn giải. Không sửa file video, project, phân loại 👍/👎 hay lịch sử test trong công việc phân tích.

## Quy tắc phân tích

1. Đọc [analysis-schema.json](references/analysis-schema.json) và [taxonomy.json](references/taxonomy.json). Dùng đúng trường và enum, giữ trường chưa biết bằng `null`/`unknown`; không bỏ trường hoặc tự thêm loại báo cáo mới.
2. Thu thập bằng chứng có ID và mốc thời gian. Sau đó tổng hợp một pain point chính, một angle chính và format chính. Đối tượng được gợi ý trong creative không đồng nghĩa với targeting thật của chiến dịch.
3. Phân biệt: **pain point** = vấn đề/mong muốn của khách; **angle** = lập luận bán hàng xuyên suốt; **hook** = câu/hình/tiếng mở đầu khiến người xem muốn xem tiếp; **format** = cách trình bày. Không lấy "UGC" làm angle hoặc lấy mọi quảng cáo về môi làm cùng nhóm.
4. `structure` mô tả các chặng thuyết phục có nghĩa (hook → vấn đề → giải pháp/bằng chứng → offer/CTA tùy video), không phải bảng liệt kê mọi cú cắt. Chỉ gắn vai trò có thật trong creative; không ép video vào công thức đủ bước.
5. Với mỗi nhận xét: `basis=observed` khi nội dung thể hiện trực tiếp, `inferred` khi là diễn giải, `unknown` khi chưa đủ căn cứ. Nhận xét observed/inferred phải trỏ đến bằng chứng. Lời quảng cáo/chuyên gia nêu không tự trở thành sự thật đã được xác minh.
6. Phần lý giải hiệu quả luôn là **giả thuyết**, không kết luận "camp win" từ video đẹp, ngày chạy hay số biến thể. Skill này không xác thực hiệu quả chiến dịch; nếu cần CPA/ROAS thì chuyển sang công việc phân tích kết quả thật.
7. Đánh giá khả năng áp dụng theo sản phẩm của người dùng: gì có thể học, gì cần thay, claim/bằng chứng nào chưa có. Không mặc định các sản phẩm khác nhau có cùng pain point hay cùng công dụng.
8. Đề xuất một giả thuyết test chính. Chỉ rõ một biến muốn so sánh, các biến giữ nguyên và ít nhất hai phiên bản nếu đã đủ đầu vào. Thiếu sản phẩm/bằng chứng/tư liệu thì `test_plan.status=needs_input`. Không tự đặt ngân sách hoặc ngưỡng CPA, không tự triển khai quảng cáo.
9. Catalog theo bộ **pain_point.key / angle.key / execution.format** trong taxonomy. Giữ nguyên key cho các từ đồng nghĩa; nếu không khớp, chọn `other` và mô tả cụ thể, không tự mở rộng taxonomy trong mỗi phiên.

## Đầu ra của hồ sơ tổng thể

Tạo JSON theo schema. Sau đó dùng helper đi kèm để kiểm tra và sinh bản Markdown cố định từ chính JSON đó:

```powershell
{{STUDIO_PY}} -X utf8 "{{SKILLS_DIR}}/ad-analysis/scripts/save_analysis.py" "<file-analysis.json>" --out-dir "{{STUDIO_DATA}}/ad_analysis"
```

Helper kiểm tra cấu trúc, key nhóm, tham chiếu bằng chứng, mốc thời gian và điều kiện sẵn sàng test. Kết quả là một cặp `.json` + `.md` cùng ID nguồn. Chạy lại cùng nguồn cập nhật hồ sơ đó, có bản `.previous` để tránh mất phân tích trước. Không viết thêm một bản báo cáo thủ công khác lệch khỏi JSON.

Bản Markdown luôn có 8 phần:

1. Tổng quan creative và phạm vi đã xem.
2. Khách hàng & pain point.
3. Angle & hook.
4. Cấu trúc thuyết phục, lời hứa, cơ chế, bằng chứng, phản đối, offer/CTA.
5. Cách thể hiện: hình, dựng, chữ, giọng/âm thanh.
6. Khả năng áp dụng vào sản phẩm của mình.
7. Giả thuyết hiệu quả & kế hoạch test.
8. Nhóm catalog, điều chưa biết và bằng chứng đối chiếu.

Trong chat báo ngắn điều đáng học, phần còn thiếu và link phiếu/hồ sơ. Phiếu dựng lại không phải phân tích chiến lược; đừng gọi nó là hồ sơ tổng thể. Không phân tích thêm cả kho nếu người dùng chỉ chọn một video.
