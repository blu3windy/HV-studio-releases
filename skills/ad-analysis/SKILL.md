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
- **Kho mình có cảnh này?** `có` kèm file cụ thể đã mở xem; `gần giống` kèm khác ở đâu; `không` kèm cách có được (quay, tạo bằng AI, xin khách). Không ghi `có` chỉ vì cùng tên hạng mục.

Thêm vào đầu phiếu mục **"5 thứ tạo nên video này"**: những đặc điểm mà thiếu thì bản clone nhìn kém hẳn (ví dụ nhịp cắt, hook hình 0–3 giây, kiểu chữ, một hiệu ứng đặc trưng, chất lượng nguồn hình), mỗi cái kèm mã cảnh.

Khi được giao dựng lại, bám phiếu: giữ số cảnh, độ dài từng cảnh, vị trí và cỡ chữ; cảnh nào kho `không` có thì báo người dùng trước, không lấy clip ngẫu nhiên cùng hạng mục lấp vào. Dựng xong chạy lại bước 0 trên bản render và so hai phiếu từng cảnh (độ dài, chữ, hình); lệch chỗ nào sửa chỗ đó rồi mới giao.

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
