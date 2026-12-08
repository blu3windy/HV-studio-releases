---
name: studio-rules
description: Luật làm video quảng cáo với HV Studio trên máy này. Dùng mỗi khi làm, sửa, dựng hoặc giao video, viết hook / lời thoại / chữ trên video, tạo cảnh bằng Muse, hoặc sửa tool HV Studio (tên cũ: Clone Studio).
---

# Luật làm video với HV Studio

Studio ở `{{STUDIO_APP}}`, kho ở `{{STUDIO_WORKSPACE}}`, mở tại `{{STUDIO_URL}}`.
Sản phẩm, ngôn ngữ, giọng đọc, link và tài khoản của máy này nằm ở `{{STUDIO_DATA}}/ho-so-may.md`: đọc trước khi làm. Ô nào cần mà còn trống thì hỏi người dùng một lần rồi điền vào.

## Trước khi giao BẤT KỲ video nào (bắt buộc — có cổng code tự chặn)

0. **Qua cổng kiểm định tổng hợp (`preflight`):** gọi `GET {{STUDIO_URL}}/api/easy/preflight?name=<tên dự án>` (hoặc chạy `{{STUDIO_PY}} "{{STUDIO_APP}}/preflight_check.py" "<tên dự án>"`), phải đạt `"ok": true` (0 `blockers`). Nếu còn `blockers` thì `POST .../api/easy/render` với `"quality":"final"` sẽ tự chặn mã 422 và trả danh sách lỗi bắt sửa.
1. Chữ dựng qua Studio với kiểu trong `text_styles.py`. Không tự viết `drawtext` hay chip chữ trắng trơn.
2. Chạy lớp soi chữ, phải thoát mã 0; mỗi dòng "lưu ý" thì sửa hoặc nói rõ vì sao để nguyên:

```powershell
{{STUDIO_PY}} "{{STUDIO_APP}}/text_check.py" "<tên dự án>"
```

3. Mở phiếu `*_soi-chu.jpg`, soi từng ô: chữ có che mặt, môi, sản phẩm không; chính tả; đẹp chưa.
4. Soi khung quanh mỗi điểm cắt: khung ma, lỗi AI, hình đứng hoặc giật.
5. Giao video kèm một dòng kết quả soi.

## Dựng

- Hai sản phẩm không trộn tư liệu: mỗi dự án chỉ dùng kho của đúng sản phẩm.
- Nhịp khung hình và zoom để `smooth.py` lo: không ép 30 hình/giây, không zoom bằng `scale eval=frame`; clip AI đã tự đẩy máy thì không thêm zoom.
- Video ngắn: hook mạnh, mỗi câu thoại một khối hình, cắt đúng ranh giới câu, theo AIDA (Attention, Interest, Desire, Action). Chưa lộ sản phẩm trước khi giới thiệu.
- Học cấu trúc của mẫu, không chép câu chữ: chọn nguồn khác và viết lại lời.

## Dựng đủ lớp (dựng lại video mẫu)

Video mẫu hay có nhiều lớp chồng nhau. Mỗi cảnh phải có đủ lớp mẫu có, không chỉ một clip và một dòng chữ: nền; **người nói** đè lên nền; chữ đúng kiểu; mũi tên / chú thích; khung khoanh đỏ; biểu tượng thành phần; ghép trước/sau; lưới ảnh khách; ảnh trang shop; khung chốt. Bảng lệnh từng lớp nằm trong skill `ad-analysis` (mục "Dựng đủ lớp"): gọi `{{STUDIO_URL}}/api/easy/edit` với `talker`, `layer`, `callout`, `compare`, `grid`, `text` + `recipe`. Đừng tự tính `talkerView` hay toạ độ từng lớp trong file dự án.

- **Người nói:** cần clip đã tách nền (nhóm cutout trong kho). Chưa có thì tách bằng mục "Tách nền" của Studio, hoặc qua API: `POST {{STUDIO_URL}}/api/easy/erase-upload` (thân là file; header `X-Filename`, `X-Kind: bg`, `X-Product`, `Origin: {{STUDIO_URL}}`), rồi hỏi `GET {{STUDIO_URL}}/api/easy/erase?kind=bg` tới khi xong; kết quả tự vào kho. Mở xem bản tách trước khi dùng: lá cây hay vật nền còn sót, ngón tay hoặc áo xanh lá bị mất. Quay trước tường trơn thì tách sạch hơn; bản còn bẩn thì chọn clip khác hoặc nói rõ với người dùng, đừng giao.
- **Tách nền không được làm mất sản phẩm (vùng giữ nguyên):** mô hình tách nền chỉ học "người", vật cầm tay (tuýp, hộp) hay bị thủng một mảng, nhất là phần xanh nhạt. Tách nền của Studio đã tự giữ tuýp kem xanh dương-lục nằm lọt trong người. Khi gọi API tách nền thêm header `X-Keep` (JSON, cùng `POST {{STUDIO_URL}}/api/easy/erase-upload` với `X-Kind: bg`):
  - `{"leaf": true}` bỏ lá cây còn sót quanh người (phòng khám có chậu cây) mà không xoá tuýp; nên dùng cho clip quay ở phòng khám.
  - `{"zones": [{"rect": [trái, trên, phải, dưới], "t0": 4, "t1": 8}]}` khung chữ nhật (tỉ lệ 0..1) luôn giữ, giới hạn theo giây; dùng khi vật không phải màu xanh của tuýp.
  - `{"zones": [{"color": [r, g, b], "tol": 28, "near": 30}]}` chọn vùng cùng màu như cây đũa thần: giữ mọi điểm có màu gần màu đó nằm gần người. Lấy `[r, g, b]` từ một khung của clip đúng chỗ vật bị thủng.
  - `{"auto": false}` tắt tự giữ tuýp (chỉ khi nó giữ nhầm thứ khác). Các khoá gộp được trong một đối tượng.
  Tách xong bắt buộc mở xem bản tách đặt trên nền màu (hồng) ở các giây có vật cầm tay, đặc biệt mấy giây cuối: vật còn nguyên, không còn lá, không còn mảng nền. Bản cũ đã tách mà vật bị thủng thì tách lại bằng API này, không vá bằng tay.
- **Ảnh trang shop:** chụp bằng Chrome ẩn, hồ sơ TẠM, **không bao giờ dùng hồ sơ Chrome của Muse hay hồ sơ đã đăng nhập**: `chrome --headless=new --user-data-dir="<thư mục tạm>" --window-size=540,960 --force-device-scale-factor=2 --virtual-time-budget=15000 --screenshot="<file.png>" "<link trang sản phẩm>"`. Chỉ đưa vào video chi tiết có thật trên trang (giá, claim của shop); không vẽ thêm % giảm giá hay khuyến mãi không có.
- **Chọn đúng đoạn clip:** điểm vào `in` mặc định là ngẫu nhiên nên cử động lệch mẫu. Mỗi cảnh có người hoặc hành động: `fit` (máy đo nhịp cử động, thử tốc độ ×0.5 … ×2, `ok:false` = không có đoạn khớp thì đổi clip chứ không lấy bừa), rồi mở ảnh cạnh nhau `GET {{STUDIO_URL}}/api/easy/sheet?name=<tên>` (mẫu và bản dựng, đầu / giữa / cuối cảnh) và chỉnh tay `in` / `speed` (`"action":"clip","slot":..,"in":..,"speed":..`) tới khi hành động khớp. Máy không biết hành động, chỉ đo nhịp: không giao bản chỉ chạy `fit` mà chưa xem ảnh cạnh nhau. Cột "Kho có cảnh này?" của phiếu phải ghi hành động của mẫu và hành động của clip chọn.
- **Giọng đọc AI & Nhịp Voice-First (Tiếng Việt · Tiếng Anh · Tây Ban Nha):** các video đều nên thêm lời đọc tự nhiên bằng model AI tại chỗ thay cho giọng Edge cứng, đúng ngôn ngữ thị trường của sản phẩm: Tiếng Việt (`vieneu:Trúc Ly`, `vieneu:Hải Đăng`, `vieneu:Thục Đoan`…), Tiếng Anh (`chatterbox:en:expressive`, `chatterbox:en:natural`), Tây Ban Nha (`chatterbox:es:expressive`, `chatterbox:es:natural`), hoặc giọng nhân bản từ mẫu 3–10 giây (`vieneu:clone:<id>`, `chatterbox:<lang>:clone:<id>`). Xem danh sách giọng sẵn sàng ở `GET {{STUDIO_URL}}/api/voices`; đặt lời đọc qua `POST {{STUDIO_URL}}/api/easy/edit` với `"action":"voice","voice":"<mã giọng>","lines":["Lời cảnh 0","Lời cảnh 1",...]` (hoặc từng cảnh `"action":"voice","slot":0,"say":"..."`). Sau khi đặt lời thoại, gọi `"action":"voice_fit"` để Studio đọc trước, đo độ dài thật từng câu và tự co giãn thời lượng từng cảnh khớp nhịp thở (không làm méo tốc độ giọng). Studio tự bật nén hạ nhạc nền dưới giọng (`sidechain`). Máy chưa cài bộ model giọng đó thì bấm **⬇ Cài model 1-click** trong mục Giọng đọc hoặc gọi `POST {{STUDIO_URL}}/api/voices/download` (`"model":"pack:vieneu"` hoặc `"pack:chatterbox"`).
- **Tiếng động (SFX):** bản dựng chỉ có nhạc là thiếu. Phiếu có cột "Âm thanh / SFX"; dò mẫu bằng `sfx_probe.py` của skill `ad-analysis`, cho người dùng duyệt danh sách, đặt bằng `sfx` / `whoosh` (kho `SOUND_COLLECTION\SFX`, tìm ở `GET {{STUDIO_URL}}/api/easy/sfx?q=`). Tiếng động nổi hơn nhạc nền.
- **Trộn âm kiểu dựng phim (`mix.polish`):** dự án Easy mới đã bật sẵn (`"mix": {"polish": true}` trong file dự án; dự án cũ thì thêm vào rồi lưu qua `/api/project/save`). Bật thì nhạc bớt trầm và bớt chói, tự hạ khi có giọng đọc (sidechain), SFX cắt tần số rít và âm lượng cuối chuẩn −14 LUFS, đỉnh không chạm 0 dB. SFX nằm dưới giọng thì `audio-check` có thể báo "chưa nghe rõ": đó là chủ ý (nghe mà không nhận ra), chỉ nâng khi cảnh không có lời mà SFX vẫn không nổi. Kiểm bằng số đo (LUFS, đỉnh) vì agent không nghe được; nói thẳng với người dùng là chưa nghe bằng tai.
- **Nhạc nền:** khi không có lời đọc, Studio đưa nhạc về mức nghe được, âm lượng mặc định 1.0; nhỏ hơn thì bản xuất rơi dưới −26 dB trung bình, nghe như câm. Có lời thì giữ nhạc nhỏ dưới giọng.
- **Quy trình bắt buộc:** dựng đủ lớp → đặt lời đọc AI + `voice_fit` → `fit` + chỉnh `in`/`speed` → đặt SFX → `GET .../api/easy/preflight` (`ok:true`) → `GET .../api/easy/view` kiểm số lớp từng cảnh so với phiếu → render bản xem thử (`POST {{STUDIO_URL}}/api/easy/render` với `"quality":"preview"`) → `GET .../api/easy/sheet` so cạnh mẫu từng cảnh → `GET .../api/easy/audio-check` (có tiếng động thật, nghe được, không quá nhỏ) → `text_check.py` (mã 0) → mở phiếu soi chữ → xem khung quanh mỗi điểm cắt → sửa chỗ thiếu rồi mới render bản cuối; bản cuối cũng chạy lại `audio-check&quality=final`.

## Giữ người xem lại (rule từ video của Ruiz, 12/2026)

Ba việc làm cho video không bị lướt qua. Kiểu chữ đã duyệt của chủ kênh vẫn ưu tiên; ba việc này áp vào chỗ mẫu không bắt buộc kiểu khác, và đo bằng CTR / giữ chân.

- **Font có chân cho tiêu đề:** hook và tiêu đề dùng font serif (`serif` = Georgia đậm, `times`) thay cho Arial / Calibri trơn nhìn cứng như tài liệu công ty. Có sẵn hai kiểu: `serifTitle` (chữ serif viền tối, trượt lên) và `serifCard` (thẻ trắng chữ serif, bật ra). Phụ đề lời nói vẫn là kiểu hẹp có viền đã duyệt.
- **Tiêu đề chuyển động ở 2-3 giây đầu:** chữ hook xuất hiện bằng chuyển động (`slide`, `pop`, `drop`), không để một khối chữ đứng im ngay từ khung đầu. Ba giây đầu phải có thứ gì đó đổi trên hình.
- **Tiếng động mỗi lần lộ:** mỗi lần lộ hình, lộ chữ, lộ sản phẩm hoặc chuyển cảnh có một tiếng: tiếng đập (`SubBass_Impacts`) cho điểm nhấn, tiếng vút (`Whooshes_Transitions`) cho chuyển cảnh. Cảnh dẫn tới điểm lộ lớn thì thêm riser (`whoosh_air_riser`) chạy lên ngay trước điểm đó. Không đặt cùng một file hai lần liên tiếp. Vẫn phải qua `audio-check` (tiếng động nổi hơn nhạc nền).

## Chữ không che mặt (dò mặt tự động, học từ ghost-editor, MIT)

Khi dựng bản xem thử hoặc bản cuối, Studio tự dựng từng cảnh không chữ, dò mặt bằng YuNet (`face_guard.py`) rồi dời chữ xuống dưới cằm, hoặc lên trên đầu, hoặc thu nhỏ; tránh cả ảnh nhỏ chèn và sản phẩm màu xanh khi có người. Việc của agent:

- Dựng qua API `/api/easy/render` hoặc nút dựng của Studio (đã có dò mặt). `text_check.py` chạy tay trên tên dự án thì dùng khung thật (đã đổi `@product/...` thành đường dẫn), phiếu soi chữ không còn tối đen.
- Dòng "lưu ý" kiểu "che mặt" còn lại sau khi tự dời nghĩa là không có chỗ trống (lưới ảnh, cảnh cận mặt): đổi cỡ chữ, rút ngắn câu hoặc đặt chữ ở cảnh khác, rồi mới nói rõ nếu để nguyên.
- **Kiểu chữ & Hiệu ứng chuẩn CapCut (nền mờ · viền mảnh/to · bóng đổ):** ngoài các kiểu cũ, ưu tiên chọn đúng sắc thái video từ 5 kiểu mới: `glassDark` (nền kính mờ tối `bgOpacity=0.62` + bóng mềm, hợp TikTok/UGC), `glassLight` (nền kính mờ sáng `bgOpacity=0.78`, hợp mỹ phẩm/review), `thinOutline` (viền mảnh `0.048` + bóng mềm không nền, sang và thoáng mặt), `heavyOutline` (viền đen dày `0.18` + bóng đổ + `bounce` cho Hook), `dualGlow` (viền kép 2 màu + bóng mềm). Có thể tinh chỉnh trực tiếp qua `POST {{STUDIO_URL}}/api/easy/edit` với `"action":"text","slot":..,"recipe":"...","bgOpacity":0..1,"strokeWidth":0..0.24,"shadow":0..1,"anim":"slide|pop|bounce|drop|fade|wipe"`.
- Kiểu chữ lớn kiểu tin tức & Spotlight khung chọn: `newsCaption` (chữ trắng đậm viền đen dày, không hộp), `keywordBlock` (từ khoá chữ đen trên khối vàng), và `figmaSpotlight` (chữ phụ xám dịu, từ khoá đặt trong `[ngoặc vuông]` sáng trắng kèm khung viền xanh + 2 chấm góc kiểu Figma, ví dụ `"Chỉ sau [2 tuần] da sáng hẳn"`). Chú thích đường chỉ kỹ thuật mảnh trên nền tối: `"action":"callout",...,"style":"tech"`. Mỗi video chỉ một cách nhấn; chữ ≥ 48px, tương phản ≥ 3:1, không gạch ngang dài (—) trong chữ; khối chữ nằm trong vùng an toàn của nền tảng (trên khoảng 4% khung, dưới khoảng 10% khung). Tắt dò mặt cho một dự án khi thật sự cần: `faceGuard: "off"` trong file dự án.
- Gói kỹ năng Motion Skills (iart-ai) và ghost-editor chỉ được đọc lấy ý tưởng, không cài và không chạy mã của họ.

## Nội dung chữ

- Viết hook và lời thoại mạnh, đánh đúng nỗi đau, CTA rõ; đo bằng số (CTR, giữ chân).
- Chỉ dùng công dụng, giá, số liệu có trong hồ sơ máy hoặc người dùng đưa; không bịa đánh giá, tỷ lệ phần trăm hay cam kết chữa khỏi.

## Muse (tạo cảnh AI)

- Chỉ mở Muse trong hồ sơ Chrome ghi ở hồ sơ máy. Không đăng nhập Muse ở nơi khác.
- Muse chỉ ra video 5 giây hoặc 10 giây (đo 12/2026). `clip_marks.py` chọn mốc không ngắn hơn cảnh, thừa thì cắt cuối, cảnh dài hơn 10 giây nối đoạn.
- Mỗi đoạn chat Muse mới cần prompt đầy đủ, không gửi lệnh tắt. Muse báo không tạo được thì ghi đúng như vậy.

## Cách làm việc

- Tự kiểm tới cùng: kết quả chưa rõ thì tự tái hiện, mở tab mới chạy lại, gắn log; đừng nhờ người dùng bấm hay xem hộ khi còn cách tự làm.
- Soi từng ảnh tĩnh, từng clip trước khi ghép; không chỉ nhìn ảnh thu nhỏ.
- Sửa mã Studio: làm trong `{{STUDIO_APP}}`, chạy test liên quan. Không sửa tay `{{STUDIO_DATA}}`.
- Trả lời người dùng ngắn, bằng tiếng Việt.
- Khi chọn tư liệu (`src`) từ `/api/library`, ưu tiên đọc trường `perf` (`score`, `grade`, `avg_drop_per_sec`, `zone_scores`, `blacklist`): bỏ qua mọi clip `blacklist=true`, ưu tiên hạng `S/A` đúng vùng thời gian (`hook`/`early`/`mid`/`late`), tránh clip hạng `D` đã đủ mẫu, và xen 1–2 clip `NEW` ở cảnh phụ để mở rộng dữ liệu.
- Trên máy yếu không có GPU rời, nếu đã cấu hình `FAL_KEY` trong `.env` (hoặc tab Lồng tiếng), có thể dùng giọng Cloud `fal:vi:default`, `fal:en:default`, `fal:es:default` hoặc `fal:custom:<lang>:<id>` thay cho model chạy tại chỗ.
