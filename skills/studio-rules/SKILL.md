---
name: studio-rules
description: Luật làm video quảng cáo với HV Studio trên máy này. Dùng mỗi khi làm, sửa, dựng hoặc giao video, viết hook / lời thoại / chữ trên video, tạo cảnh bằng Muse, hoặc sửa tool HV Studio (tên cũ: Clone Studio).
---

# Luật làm video với HV Studio

Studio ở `{{STUDIO_APP}}`, kho ở `{{STUDIO_WORKSPACE}}`, mở tại `{{STUDIO_URL}}`.
Sản phẩm, ngôn ngữ, giọng đọc, link và tài khoản của máy này nằm ở `{{STUDIO_DATA}}/ho-so-may.md`: đọc trước khi làm. Ô nào cần mà còn trống thì hỏi người dùng một lần rồi điền vào.

## Trước khi giao BẤT KỲ video nào (bắt buộc)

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
