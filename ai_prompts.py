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
1. Mở xem hết ảnh từng cảnh, điền ba cột còn trống trong phiếu. Với MỖI cảnh ghi đủ các LỚP đang có trên hình: nền, người nói đè lên nền, chữ (kiểu nào), mũi tên / chú thích, khung khoanh đỏ, biểu tượng thành phần, ảnh trước/sau, lưới ảnh khách, ảnh trang shop, khung chốt. Chưa ghi đủ lớp thì chưa dựng.
2. Xem dự án: GET {base}/api/easy/view?name={name}   (có cả lớp và người nói đã đặt)
3. Xem kho clip của đúng sản phẩm: GET {base}/api/library?product={product_q}&limit=500 ; ảnh xem trước của mỗi clip ở {base}/thumb/<id>.jpg. Mở ảnh xem rồi mới chọn, đừng chọn theo tên.
4. Dựng ĐỦ lớp từng cảnh, không chỉ đổi một clip. Mọi lệnh là POST {base}/api/easy/edit với "product":"{product}","name":"{name}" và:
   - nền: "action":"clip","slot":<số cảnh từ 0>,"clip":"<id>"
   - chữ: "action":"text","slot":..,"text":"..." (viết cho sản phẩm của tôi, không chép chữ hay claim của mẫu). Chọn kiểu giống mẫu bằng "recipe": chipWhite (chip trắng chữ đen), hookRed (chữ đỏ viền trắng), productBlue (tiêu đề xanh), ctaGold, warningYellow, calloutRed, alertRed, serifTitle (tiêu đề serif chạy lên) / serifCard (thẻ trắng chữ serif), figmaSpotlight (chữ phụ xám dịu, từ khoá trong [ngoặc vuông] sáng trắng + khung chọn xanh kiểu Figma), newsCaption / keywordBlock, viralCyan / viralGold (phụ đề); "y" = vị trí dọc %; "add":true để thêm khối chữ thứ hai trở đi.
   - người nói đè lên nền (clip đã tách nền, nhóm cutout trong kho): "action":"talker","clip":"<id>","a":<giây bắt đầu>,"b":<giây hết>,"x":<tâm ngang %>,"y":<tâm dọc %>,"sw":<rộng %>,"audio":false. Một lớp cho cả video, máy tự chia vào từng cảnh. Cảnh nào đứng chỗ khác: "action":"talker_place","slot":..,"x","y","sw". Bỏ: "talker_remove".
   - ảnh / clip chèn (biểu tượng thành phần, trang shop, khung khoanh đỏ, ảnh nhỏ): "action":"layer","slot":..,"clip":"<id>","x":<tâm %>,"y":<tâm %>,"w":<rộng %>,"ar":<cao/rộng của ô, bỏ trống thì giữ tỉ lệ ảnh>,"t0":<giây trong cảnh>,"t1":..,"shape":"rect|rounded|circle|oval|hexagon|diamond|star|heart|triangle","anim":"none|slide|fade|pop","label":".."
   - chú thích có mũi tên / đường chỉ: "action":"callout","slot":..,"text":"... (tối đa 48 ký tự)","x","y" (đầu chỉ),"lx","ly" (chỗ nhãn chữ); thêm "style":"tech" nếu cần đường chỉ mảnh kỹ thuật trên nền tối
   - giọng đọc AI (nên thêm lời đọc tự nhiên đúng ngôn ngữ sản phẩm: Tiếng Việt dùng "vieneu:Trúc Ly" / "vieneu:Hải Đăng", Tiếng Anh dùng "chatterbox:en:expressive", Tây Ban Nha dùng "chatterbox:es:expressive"; danh sách ở GET {base}/api/voices): "action":"voice","voice":"<mã giọng>","lines":["<lời cảnh 0>","<lời cảnh 1>",...] rồi gọi "action":"voice_fit" để co cảnh khớp nhịp giọng đọc
   - ghép trước/sau (nửa trên TRƯỚC, nửa dưới SAU): "action":"compare","slot":..,"before":"<id>","after":"<id>"
   - lưới ảnh khách: "action":"grid","slot":..,"clips":["<id>",...],"cols":3,"rows":4
   - làm lại một cảnh: "action":"clear","slot":..,"what":"layers|callouts|texts|all" (không xoá người nói)
   - chọn đúng đoạn clip + tốc độ cho cử động khớp mẫu: "action":"fit","slot":..,"clips":["<id>",..] (máy đo nhịp cử động, thử tốc độ 0.5–2; "ok":false = không có đoạn khớp, đổi clip chứ đừng lấy bừa); chỉnh tay: "action":"clip","slot":..,"in":<giây>,"speed":<0.25–4>; người nói: thêm "in" hoặc "fit":true vào "talker"
   - giọng đọc AI (nên thêm lời đọc tự nhiên đúng ngôn ngữ sản phẩm: Tiếng Việt dùng "vieneu:Trúc Ly" / "vieneu:Hải Đăng", Tiếng Anh dùng "chatterbox:en:expressive", Tây Ban Nha dùng "chatterbox:es:expressive"; danh sách ở GET {base}/api/voices): "action":"voice","voice":"<mã giọng>","lines":["<lời cảnh 0>","<lời cảnh 1>",...] (hoặc từng cảnh "action":"voice","slot":..,"say":"...")
   - tiếng động: "action":"sfx","slot":..,"at":<giây trong cảnh>,"sound":"<tên hoặc mã>" (tìm: GET {base}/api/easy/sfx?q=pop), "action":"whoosh","on":true (tiếng vút ở mọi điểm cắt), "action":"sfx_clear"
   Toạ độ là % khung hình dọc 9:16 (x ngang, y dọc), lấy từ vị trí đo được trong phiếu. Chỉ dùng hình, giá, claim có thật của sản phẩm tôi.
5. Cảnh nào kho không có hình hoặc hành động phù hợp thì liệt kê cho tôi kèm cách quay hoặc tạo, đừng lấp bằng clip ngẫu nhiên. Phiếu ghi rõ hành động của mẫu và hành động của clip bạn chọn; không khớp thì chỉnh in/speed, cắt cận, đổi clip hoặc tạo cảnh mới. Thêm cột "Âm thanh / SFX" (tiếng gì, giây nào, vì sao); dò bằng sfx_probe.py trong skill ad-analysis và cho tôi duyệt danh sách trước khi đặt.
6. Qua cổng kiểm định: GET {base}/api/easy/preflight?name={name} (phải ok:true, hết blockers); dựng xem thử: POST {base}/api/easy/render  {{"product":"{product}","name":"{name}","quality":"preview"}} ; mở ảnh cạnh nhau GET {base}/api/easy/sheet?name={name} (mẫu và bản dựng, đầu/giữa/cuối từng cảnh), soi lớp còn thiếu và hành động lệch, chỉnh in/speed tới khi khớp; kiểm âm thanh GET {base}/api/easy/audio-check?name={name} (có tiếng động thật, nghe được, không quá nhỏ). Sửa rồi báo ngắn."""
