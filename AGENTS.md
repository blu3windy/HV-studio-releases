# HV Studio — hướng dẫn cho AI khi người dùng muốn sửa / thêm tính năng

Thư mục này là bản HV Studio đã cài trên máy người dùng, đồng thời là một **repo Git**. Người dùng nói tiếng Việt,
thường không biết code: làm hộ trọn gói, trả lời ngắn, không thuật ngữ.

## Cách sửa
1. Git đi kèm app: `../runtime/git/*/bin/git.exe` (máy có Git riêng thì dùng cũng được). Python của app: `../runtime/python/python.exe`.
2. Mỗi tính năng một nhánh: `git switch -c ten-tinh-nang` (đã ở đúng nhánh thì làm tiếp). App chạy code của **nhánh đang mở**.
3. Sửa xong, kiểm `python -c "import server"` trong thư mục này không lỗi, rồi **commit**.
4. File `.py` đổi thì phải mở lại app: `POST http://127.0.0.1:8780/api/app/restart` (hoặc người dùng đóng rồi mở lại).
   File `.js/.html/.css` chỉ cần tải lại trang.
5. Không đụng, không commit: `data/`, `out/`, `build/`, `studio_paths.json` (dữ liệu của người dùng).
6. Tính năng mới nên nằm trong **file mới**, chỉ thêm vài dòng nối vào file có sẵn: sau này ghép bản mới ít đụng nhau.

## Cập nhật
Nút "Cập nhật" trong app tự lưu chỗ đang sửa, rồi ghép nhánh phát hành `origin/app` vào nhánh đang mở.
Đụng nhau thì app giữ nguyên bản cũ và đưa prompt. Khi đó: `git merge origin/app`, giải quyết sao cho giữ tính năng của
người dùng và nhận đủ phần mới, kiểm `import server`, commit, mở lại app.
Không dùng `git reset --hard`, không xoá nhánh của người dùng.

## Gửi tính năng cho người làm app để ghép vào bản chung
`git bundle create ../ten-tinh-nang.bundle origin/app..ten-tinh-nang` rồi người dùng gửi file `.bundle` đó.

## Bản đồ file
| Cần sửa | File |
|---|---|
| Giao diện đơn giản (trang chủ, kết quả, Kho tư liệu) | `easy.html`, `easy.css`, `easy.js`; API: `easy.py` |
| Bản đầy đủ `/pro` | `index.html`, `studio-*.js` |
| Server, route, dựng video | `server.py` (xuống dòng CRLF) |
| Kho sáng tạo `/kho-sang-tao` | `spy.html`, `spy.js`, `spy_catalog.py`, `spy_clone.py`, `clone_study.py` |
| Trang hướng dẫn | `huong-dan.html` |
| Cập nhật app | `app_manager.py`, `user_repo.py` |
| Skill cho AI đi kèm | `skills/`, `agent_kit.py` |

## Video
Chữ trên video chỉ dựng qua Studio (`text_styles.py`); trước khi giao chạy `text_check.py <tên dự án>`.
