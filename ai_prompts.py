"""Prompt dán vào Claude (tab Code) hoặc Codex: app chỉ soạn lời, AI trên máy người dùng làm việc."""
import os
import re
import subprocess
import sys
import urllib.parse
from datetime import date
from pathlib import Path

import agent_kit

HERE = Path(__file__).resolve().parent
SOURCES = {"meta": "Meta Ad Library (thư viện quảng cáo Facebook / Instagram)", "tiktok": "TikTok Creative Center (Top Ads)",
           "instagram": "Instagram (hashtag và tìm kiếm)"}
COUNTRIES = {"ALL": "mọi nước", "US": "Mỹ", "VN": "Việt Nam", "MX": "Mexico", "ES": "Tây Ban Nha", "PH": "Philippines",
             "TH": "Thái Lan", "ID": "Indonesia", "GB": "Anh"}


def show_folder(path):
    if os.name == "nt":
        os.startfile(str(path))  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def skill_file(name, home=None):
    """Ưu tiên bản skill đã cài vào máy (đường dẫn điền sẵn), không có thì bản nằm trong app."""
    installed = Path(home or Path.home()) / ".claude" / "skills" / name / "SKILL.md"
    return (installed if installed.is_file() else HERE / "skills" / name / "SKILL.md").as_posix()


def start_link(source, keyword, country):
    word = urllib.parse.quote(keyword)
    if source == "meta":
        return ("https://www.facebook.com/ads/library/?active_status=active&ad_type=all&media_type=video&search_type=keyword_unordered"
                f"&country={country}&q={word}")
    if source == "tiktok":
        return "https://ads.tiktok.com/business/creativecenter/inspiration/topads/pc/en?period=180"
    return "https://www.instagram.com/explore/search/keyword/?q=" + word


def meta_download(runner):
    return ("\n   Tải video Meta bằng bộ tải có sẵn của Studio (thay <ID> bằng Library ID ghi trên thẻ quảng cáo):\n"
            f'   {runner} -m yt_dlp --write-info-json --playlist-items 1:6 -o "<thư mục>/%(id)s.%(ext)s" "https://www.facebook.com/ads/library/?id=<ID>"\n'
            "   Tải lần lượt; gặp HTTP Error 429 thì đợi vài phút.")


def search_prompt(keyword, source, country, count, workspace, data_root, port, home=None):
    keyword = " ".join(str(keyword or "").split())[:120]
    if not keyword:
        raise ValueError("Gõ từ khóa trước đã.")
    source = source if source in SOURCES else "meta"
    country = country if country in COUNTRIES else "ALL"
    try:
        count = max(1, min(50, int(count)))
    except (TypeError, ValueError):
        count = 10
    runner = agent_kit.write_runner(data_root)
    batch = Path(workspace, "SPY", "tim-bang-ai", date.today().isoformat()).as_posix()
    url = f"http://127.0.0.1:{port}/kho-sang-tao"
    return f"""Tìm thêm video quảng cáo về từ khóa "{keyword}" và bỏ vào Kho sáng tạo của HV Studio ({url}).

- Nguồn: {SOURCES[source]}
- Thị trường: {COUNTRIES[country]}
- Mở bắt đầu từ: {start_link(source, keyword, country)}
- Số video cần lấy: {count} bài đáng học nhất (hook, hình, cách trình bày hoặc cách dựng). Thử thêm từ đồng nghĩa và từ khóa bằng ngôn ngữ của thị trường nếu ít bài.

Cách làm:
1. Đọc hướng dẫn trước: {skill_file("kho-sang-tao", home)}
2. Dùng trình duyệt của bạn để tìm, mở từng bài, tải đúng video của bài đó (không lấy ảnh thu nhỏ thay video).{meta_download(runner) if source == "meta" else ""}
3. Lưu file và danh sách batch.json vào {batch}/ rồi đưa vào kho bằng lệnh:
   {runner} "{(HERE / 'spy_catalog.py').as_posix()}" publish "{batch}/batch.json"
4. Không like, comment, follow, không tải bằng cookie của tôi. Gặp đăng nhập hoặc bị chặn thì dừng bài đó và nói rõ.
5. Xong báo ngắn: thêm được bao nhiêu bài, bài nào chưa tải được và vì sao.

Nếu bạn không mở được trình duyệt hoặc không chạy được lệnh trên máy tôi, hãy trả về danh sách link bài kèm hook và lý do chọn để tôi tự thêm vào kho."""


def clone_prompt(name, product, video, study_folder, data_root, port, home=None):
    runner = agent_kit.write_runner(data_root)
    base = f"http://127.0.0.1:{port}"
    study_folder = Path(study_folder)
    tool = (HERE / "skills" / "ad-analysis" / "scripts" / "mo_video.py").as_posix()
    product_q = urllib.parse.quote(product)
    return f"""Làm cho dự án HV Studio "{name}" (sản phẩm "{product}") giống video mẫu nhất có thể.

Video mẫu: {Path(video).as_posix()}
Đọc hướng dẫn trước: {skill_file("ad-analysis", home)}
Phiếu máy đã đo: {(study_folder / "phieu-dung-lai.md").as_posix()} và ảnh trong {(study_folder / "sheets").as_posix()}/
Chưa có hai thứ đó thì chạy: {runner} "{tool}" "{Path(video).as_posix()}" --out "{study_folder.as_posix()}"

Việc cần làm:
1. Mở xem hết ảnh từng cảnh, điền ba cột còn trống trong phiếu.
2. Xem dự án: GET {base}/api/easy/view?name={name}
3. Xem kho clip của đúng sản phẩm: GET {base}/api/library?product={product_q}&limit=500 ; ảnh xem trước của mỗi clip ở {base}/thumb/<id>.jpg. Mở ảnh xem rồi mới chọn, đừng chọn theo tên.
4. Đổi clip từng cảnh cho khớp mẫu: POST {base}/api/easy/edit  {{"product":"{product}","name":"{name}","action":"clip","slot":<số cảnh từ 0>,"clip":"<id>"}}
   Chữ trên video: cùng địa chỉ, "action":"text","slot":<số cảnh>,"text":"..." (viết cho sản phẩm của tôi, không chép chữ hay claim của mẫu).
5. Cảnh nào kho không có hình phù hợp thì liệt kê cho tôi kèm cách quay hoặc tạo, đừng lấp bằng clip ngẫu nhiên.
6. Dựng xem thử: POST {base}/api/easy/render  {{"product":"{product}","name":"{name}","quality":"preview"}} ; soi lại bản dựng so với mẫu rồi báo ngắn."""
