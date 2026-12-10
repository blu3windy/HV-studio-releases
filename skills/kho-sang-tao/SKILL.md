---
name: kho-sang-tao
description: Tìm quảng cáo tham khảo, chọn bài phù hợp, tải video/ảnh đang xem được và bổ sung vào Kho sáng tạo của HV Studio. Dùng khi người dùng nói kho sáng tạo, tìm thêm ý tưởng, tìm ads đối thủ hoặc lưu quảng cáo tham khảo; không dùng để kiểm tra KPI hay quản lý chiến dịch quảng cáo đang chạy.
---

# Kho sáng tạo: tìm quảng cáo → lưu media → bổ sung kho

Người dùng làm research qua session Claude. Agent tìm và lưu quảng cáo trong phiên đó; trang Kho sáng tạo chỉ là nơi người dùng xem và duyệt kết quả. Không tạo thêm app nghiên cứu, crawler nền hoặc công cụ bắt người dùng tự đi tìm.

Khi người dùng yêu cầu **phân tích** quảng cáo đã chọn, đọc skill `ad-analysis` (`{{SKILLS_DIR}}/ad-analysis/SKILL.md`) và dùng chuẩn đó cho cả Kho sáng tạo lẫn video trong HV Studio. Không tự tạo một format phân tích khác. Việc tìm/tải/lưu creative vẫn theo skill này; không tự phân tích toàn bộ kho khi chỉ được yêu cầu tìm hoặc tải media.

Sản phẩm, thị trường, ngôn ngữ và từ khóa lấy theo yêu cầu của người dùng và hồ sơ máy `{{STUDIO_DATA}}/ho-so-may.md`.

## Workflow

- Bám sản phẩm, thị trường và tiêu chí người dùng đang yêu cầu. Chọn quảng cáo có góc hook, hình ảnh, cách trình bày hoặc cách dựng đáng học; ghi lý do ngắn trong `note`. Không suy đoán doanh thu/ROAS từ số ngày chạy hoặc biến thể.
- Dùng các công cụ đọc web hoặc browser sẵn có trong session. Nếu cần công cụ nền tảng, đọc skill `agent-reach` đang cài để biết khả năng thực tế. Không tự cài extension, mở computer use hoặc đổi cấu hình browser khi người dùng đã cấm. Không giả định session có quyền đọc network hay tải file khi công cụ chưa hỗ trợ.
- Bài đã mở và phát được: dùng chức năng tải hiện có hoặc lấy URL media thật từ DOM/network mà công cụ được phép đọc. Tải video/ảnh của chính creative đó trong khi session còn xem được, giống cách bắt media đang phát. `blob:` không phải URL tải trực tiếp; nếu có HLS/DASH, dùng downloader/FFmpeg đã có và ghép đầy đủ video + âm thanh. Không lưu riêng segment, thumbnail hoặc HTML rồi gọi đó là video đã tải.
- Giữ nguyên URL CDN đầy đủ khi tải, gồm các query có chữ ký và thời hạn. Không cắt URL cho ngắn để gõ lại: URL rút gọn có thể trả 403 dù video đang phát được. Dùng công cụ chuyển giá trị trực tiếp hoặc file trung gian khi có; không tự đoán phần URL bị rút gọn trong kết quả tool. URL hết hạn thì lấy lại từ chính bài đang xem. Các URL tạm này không lưu vào catalog lâu dài.
- Dùng phiên đăng nhập sẵn có khi session đã được phép. Nếu gặp đăng nhập/xác minh/giới hạn, dừng lấy media của bài đó và báo nguyên nhân; không đổi backend hoặc browser để vượt chặn. Có thể giữ metadata của bài đó, ghi rõ chưa có media. Không kết luận mọi bài đều không tải được vì một request HTTP độc lập bị chặn.
- Không tải toàn bộ feed vô điều kiện. Trong một yêu cầu tìm, tự tải những creative đã chọn là phù hợp. Người dùng không cần duyệt thêm từng lần tải. Không like/comment/follow trên Facebook; 👍/👎 trong Kho sáng tạo là phân loại nội bộ do người dùng quyết định.

## Meta Ad Library: tải video bằng một lệnh

Có Library ID (ghi trên mỗi thẻ quảng cáo) là tải được bằng bộ tải đi kèm Studio, không cần cài extension, không cần đăng nhập:

```powershell
{{STUDIO_PY}} -m yt_dlp --write-info-json --playlist-items 1:6 -o "<thư mục>\%(id)s.%(ext)s" "https://www.facebook.com/ads/library/?id=<ID>"
```

- Quảng cáo nhiều video ra nhiều file `<ID>_1.mp4`, `<ID>_2.mp4`; đưa đủ vào `media`. File `.info.json` có tên page và nội dung, không có ngày chạy hay trạng thái: hai thứ đó vẫn phải đọc trên trang.
- Tải lần lượt, nghỉ vài giây giữa các bài. Gặp `HTTP Error 429` thì dừng vài phút rồi thử lại, không dồn thêm.
- Lệnh báo `Unable to extract ad data` hoặc quảng cáo chỉ có ảnh: lấy media từ chính bài đang mở theo Workflow ở trên; vẫn không được thì `media: []` và ghi lý do. Không dùng cookie của người dùng.
- Người dùng chỉ muốn thêm vài bài đã chọn sẵn: bảo họ bấm **＋ Thêm từ link** trong Kho sáng tạo và dán link hoặc ID, app tự tải.

## TikTok Creative Center (nguồn bổ sung, cần đăng nhập)

- URL: `https://ads.tiktok.com/business/creativecenter/inspiration/topads/pc/en?period=180`. Chọn Industry và Region theo sản phẩm, thị trường trong hồ sơ máy; Period = Last 180 days. Không tự bật thêm filter khác khi chưa được yêu cầu.
- Các filter khác: Sort (For You / Reach / CTR / 2s-6s Views Rate / CVR / Likes), Top percentile, Duration, Ad Format.

Quy trình khi đọc:
- Phải đăng nhập trong Browser pane của app. Nếu thấy nút Log in, dừng và báo người dùng đăng nhập; không tự đăng nhập.
- Đóng popup "Dreamina Seedance" (nút × góc phải) trước khi click thẻ.
- Click từng thẻ, đợi 2 giây, rồi đọc `document.querySelectorAll('video')` lấy `currentSrc` (URL tiktokcdn đầy đủ). Các video đã phát vẫn còn trong DOM của trang hiện tại; navigate sang trang khác là mất.
- ID thẻ lấy từ `a[href*="topads/"]` (dạng `/topads/<số>/pad/en`). Dùng số này làm `id` trong batch, vì helper chỉ nhận ID dạng số. Không mở link ID khi đã đổi region: trang sẽ chuyển sang VN.
- TikTok không cho ngày bắt đầu chạy: ghi ngày quét và nói rõ trong `note`. Không suy ra thời gian chạy từ dữ liệu này.
- Nếu ít thẻ bất thường, kiểm tra lại period và filter trước khi kết luận. period=30 thường cho rất ít thẻ; period=180 cho nhiều hơn.

## Instagram (nguồn bổ sung, dùng Chrome thật + yt-dlp)

- Dùng Chrome thật của chủ kênh qua extension Claude in Chrome (`mcp__claude-in-chrome__*`), vì Instagram đã đăng nhập sẵn ở đó; browser pane trong app thường bị đưa về trang đăng nhập. Mở tab riêng, không đụng tab Ads Manager, xong thì đóng tab. Chỉ đọc: không like/comment/follow/đăng.
- Tìm bằng hashtag `instagram.com/explore/tags/<tag>/` (nhiều bài hơn) hoặc `explore/search/keyword/?q=<từ khóa>` (ít bài). Đọc từng bài bằng `javascript_tool`, không để chữ `=` trong chuỗi trả về vì kết quả có `=` hoặc chuỗi query bị chặn. Số trên bài lần lượt là lượt thích, bình luận, đăng lại, chia sẻ; trang bài không hiện lượt xem.
- Chrome extension chặn đọc URL video có chữ ký, nên không lấy được link tải trực tiếp. Tải bằng `{{STUDIO_PY}} -m yt_dlp -f "bv*+ba/b" --merge-output-format mp4 -o "<thư mục>\<ID>.%(ext)s" <link bài>`. Bài bị giới hạn đối tượng hoặc cần đăng nhập thì ghi `media: []` và nói rõ; không dùng `--cookies-from-browser` hay cookie của người dùng. yt-dlp có thể hỏng khi Instagram đổi cách phục vụ: cập nhật bằng `{{STUDIO_PY}} -m pip install -U yt-dlp`.
- `id` trong batch là số: đổi shortcode Instagram sang ID số (bảng chữ A-Z a-z 0-9 - _ là cơ số 64, đọc từ trái sang phải). `page` ghi dạng `Instagram @tên`, `note` ghi link bài và nhóm (pain point / hook và bán hàng / dựng và âm thanh / hoạt hình AI). Không lấy claim hay pain point của sản phẩm khác gán cho sản phẩm của mình.
- Video tải về thường là VP9 trong MP4 (một số bản FFmpeg không có libx264). Chrome phát được; nếu Kho sáng tạo không phát thì chuyển sang H.264 khi có encoder.
- Từ khóa: tên vấn đề / công dụng của sản phẩm bằng ngôn ngữ thị trường, thêm tên dạng nội dung muốn học (ví dụ `animatedad`). Hoạt hình/drama quảng cáo trên Instagram phần lớn là video AI.

## Lưu và xác minh

Studio ở `{{STUDIO_APP}}`; helper `spy_catalog.py` chỉ kiểm tra, chép media đã có và cập nhật kho, không scrape website.

1. Đặt batch và file tải về trong `{{STUDIO_WORKSPACE}}/SPY/tim-bang-ai/YYYY-MM-DD/`. Giữ Library ID trong tên file. Giữ nguyên download nguồn; helper sẽ chép vào kho ổn định của Studio, không để playback phụ thuộc thư mục Downloads.
2. Đối chiếu creative đang xem với file: hình/thumbnail đúng bài, độ dài hợp lý, có âm thanh nếu nguồn có. Video ưu tiên MP4 H.264/AAC; thumbnail không thay thế video. Với carousel, lưu các ảnh/video riêng của creative, không lấy ảnh gợi ý của bài khác.
3. Tạo batch JSON theo mẫu bên dưới. `id` là Library ID; giữ nguyên hook/CTA, không tự dịch hoặc sửa claim. `status/start/end` là dữ liệu đã đọc được; không tự bịa ngày hay trạng thái. Nếu chưa đủ trường bắt buộc thì ghi vào ghi chú phiên để bổ sung, chưa publish bản đoán. `variants: null` nếu chưa biết. `media: []` nếu chưa tải được; `note` ghi rõ lý do.
4. Chạy helper và kiểm tra kết quả:

```powershell
{{STUDIO_PY}} "{{STUDIO_APP}}/spy_catalog.py" publish "{{STUDIO_WORKSPACE}}/SPY/tim-bang-ai/YYYY-MM-DD/batch.json"
{{STUDIO_PY}} "{{STUDIO_APP}}/spy_catalog.py" list
```

Helper kiểm tra ảnh/video thật, lưu theo Library ID + SHA-256 và gộp trùng ID/media. Chạy lại không tạo bản sao. Không sửa `spy-data.js`, không ghi đè catalog bằng một mảng mới, không sửa localStorage 👍/👎. Quảng cáo mới hiện ở Chờ duyệt; bài đã được người dùng phân loại giữ nguyên trạng thái.

```json
[
  {
    "id": "1234567890123456",
    "page": "Tên page đã đọc",
    "topic": "Chủ đề",
    "status": "Active",
    "start": "2026-11-25",
    "end": null,
    "variants": null,
    "hook": "Nguyên văn hook đã đọc",
    "cta": "Shop now",
    "note": "Lý do chọn: mở đầu cận cảnh rồi chuyển sang minh họa sản phẩm.",
    "media": [{"path": "1234567890123456.mp4"}]
  }
]
```

`path` có thể là đường dẫn tuyệt đối hoặc tương đối với file batch. Không ghi cookie, token, header đăng nhập hay URL CDN có chữ ký vào batch; kho giữ permalink Ad Library và file local. Mẫu trên chỉ mô tả schema, không publish thành quảng cáo thực.

Nếu nhập nội dung Instagram, giữ `id` bài và thêm `"platform": "instagram"`, `"sourceUrl": "https://www.instagram.com/p/<shortcode>/"` (hoặc `/reel/<shortcode>/`). Không dựng URL Facebook từ ID Instagram. Với bài hữu cơ, ghi rõ đó là bài hữu cơ trong `note`; link gốc phải nằm ở `sourceUrl`, không chỉ trong ghi chú. Khi cập nhật bài cũ giữ nguyên các thông tin nguồn này.

Mở `{{STUDIO_URL}}/kho-sang-tao` để kiểm tra bài mới. Bấm Xem quảng cáo: bài có media local phát trong bảng ngay trên trang đó. Nếu không có media, bảng phải báo thiếu rõ ràng; không báo đã tải nếu chỉ lưu metadata. Studio đang mở sẽ cập nhật catalog định kỳ; có thể tải lại trang để thấy ngay.

Kết thúc session báo ngắn: bao nhiêu bài thêm/cập nhật, bao nhiêu video/ảnh tải và xác minh được, những bài chưa có media và lý do. Không tuyên bố đã tải hết khi chỉ có metadata hoặc thumbnail.

Khi được yêu cầu phân tích quảng cáo, dùng chung `{{SKILLS_DIR}}/ad-analysis/SKILL.md` cho cả Kho sáng tạo và HV Studio; không tạo format riêng và không tự phân tích cả kho khi chỉ được yêu cầu tìm/tải media.

## Quy trình 5 bước săn kênh Organic Outlier hàng tuần

Khi tìm mẫu nội dung Organic (Instagram Reels, Facebook Reels, TikTok, YouTube Shorts), ưu tiên chọn bài thực sự thắng theo đúng 5 bước sau thay vì lưu bừa video ít view:

1. **Cụm từ hook:** Tìm theo các câu mở đầu quen thuộc như `"POV: you finally found"`, `"Homemade vs real"`, `"Stop doing..."` kèm 1 từ khóa ngách.
2. **Hashtag ngách:** Lần theo hashtag cộng đồng/sở thích trong caption để ra các trang cùng định dạng.
3. **Link cửa hàng trong caption / bio:** Mở trang đích để nắm cấu trúc sản phẩm, mức giá, gói combo và cách giữ chân khách.
4. **Mọi page cùng cửa hàng:** Tìm các trang vệ tinh hoặc quảng cáo khác đang trỏ về cùng cửa hàng đó để thấy đủ các biến thể nội dung.
5. **Vượt mức của page (Outlier):** Chỉ giữ những bài có lượt xem/tương tác **vượt rõ rệt** so với mặt bằng các bài thường của chính page đó; ghi chú rõ trong `note`.

## Chiến lược nội dung Organic 1–2–3 & Hook/Format Bank

Khi chọn mẫu hoặc lên ý tưởng dựng video từ Kho sáng tạo, phân bổ đều 3 dạng để vừa có view vừa ra đơn thật:
- **Dạng 1 (Kéo view / Viral):** POV, so sánh `tự chế vs hàng thật`, hài 1 người, góc nhìn lạ dễ share.
- **Dạng 2 (Xây niềm tin / Giải tỏa nghi ngờ — cốt lõi để ra đơn):** Trả lời câu hỏi từ comment bằng bài test thật, cận cảnh chi tiết, trước & sau cùng góc máy, góc nhìn chuyên gia.
- **Dạng 3 (Vợt đơn / Promo 48–72h):** Đợt ưu đãi ngắn nói tự nhiên bằng lời (tránh dán chữ giảm giá dày đặc che hình).

Người dùng có thể xem sẵn **11 định dạng video 3 bước** (`01 Hook → 02 Bằng chứng → 03 Ưu đãi nói ra không chèn chữ`), **kho công thức Hook `[...]` kèm hướng dẫn 2 giây đầu**, và theo dõi tỉ lệ thắng tại **Sổ Hit-Rate** ngay trong `{{STUDIO_URL}}/kho-sang-tao` (tab `Hook & Format Bank` và `Sổ Hit-Rate`).

## Tích hợp MCP & Skill bổ trợ (khi máy có cài)

- **Apify MCP (`apify`):** Dùng khi cần cào số lượng lớn để săn **Outlier Organic** (Instagram Reels lấy view thật, TikTok, Meta Ads Library, Amazon Reviews) mà tránh bị chặn login/DOM → lọc bài vượt mức trung bình của page rồi tải video thật nạp qua `spy_catalog.py`.
- **Firecrawl MCP (`firecrawl`):** Ở Bước 3 (đọc link cửa hàng / PDP đối thủ), gọi `firecrawl_scrape` để kéo sạch bảng giá, gói Bundle, thời gian ship & FAQ dạng Markdown.
- **Marketing Skills:** Khi cần mổ sâu đối thủ/offer từ bài tìm được, phối hợp thêm `competitor-profiling`, `reverse-engineer-marketing`, `customer-research`.
