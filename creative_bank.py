"""Hook & Format Bank + Sổ Hit-Rate cho Kho sáng tạo (HV Studio).

Hoàn toàn trung tính (không chứa tên thương hiệu riêng), lưu dữ liệu người dùng ngoài Git
trong app/data/creative_bank.json và app/data/hit_rate_ledger.json.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import uuid
from datetime import date
from pathlib import Path

_LOCK = threading.Lock()

PILLARS = [
    {"id": "awareness", "label": "Dạng 1 · Kéo view / Viral", "short": "1. Kéo view", "color": "#8b5cf6"},
    {"id": "trust", "label": "Dạng 2 · Xây niềm tin / Giải tỏa nghi ngờ", "short": "2. Niềm tin", "color": "#10b981"},
    {"id": "promo", "label": "Dạng 3 · Vợt đơn / Ưu đãi", "short": "3. Vợt đơn", "color": "#f59e0b"},
]

HOOK_CATEGORIES = [
    {"id": "reaction", "label": "Phản ứng / Thử thật"},
    {"id": "question", "label": "Câu hỏi tò mò"},
    {"id": "problem_first", "label": "Đánh thẳng nỗi đau"},
    {"id": "product_reveal", "label": "Lộ diện sản phẩm"},
    {"id": "pov_organic", "label": "POV Organic"},
    {"id": "trust_proof", "label": "Giải tỏa nghi ngờ"},
    {"id": "promo_offer", "label": "Ưu đãi vợt đơn"},
]

CHANNELS = [
    {"id": "meta_ads", "label": "Meta Ads"},
    {"id": "ig_organic", "label": "IG Reels Organic"},
    {"id": "fb_reels", "label": "FB Reels Organic"},
    {"id": "tiktok", "label": "TikTok"},
    {"id": "yt_shorts", "label": "YouTube Shorts"},
]

OUTCOMES = [
    {"id": "testing", "label": "⏳ Đang test"},
    {"id": "win", "label": "🔥 Thắng (Win)"},
    {"id": "draw", "label": "🟡 Hòa vốn"},
    {"id": "loss", "label": "❌ Thua (Kill)"},
]

DEFAULT_HOOKS = [
    {
        "id": "hk_homemade_vs_real",
        "category": "reaction",
        "pillar": "awareness",
        "template": "[Phiên bản tự chế / đồ cũ] vs. [sản phẩm thật]! Phản ứng không thể ngờ tới",
        "en": "[Homemade version] vs. [real product]! Their reaction is priceless",
        "first2s": "Mở cảnh chia đôi hoặc đặt đồ tự chế cạnh sản phẩm thật dưới ánh sáng tự nhiên ban ngày; cắt sang biểu cảm thật trong 1.5s đầu.",
        "note": "Rất dễ kéo comment so sánh & share trên Reels/Shorts.",
        "builtin": True,
    },
    {
        "id": "hk_best_way",
        "category": "question",
        "pillar": "trust",
        "template": "Đây có phải là cách tốt nhất để [làm việc khó / xử lý vấn đề]?",
        "en": "Is this the best way to [do the task]?",
        "first2s": "Vào thẳng thao tác tay thật với sản phẩm (không mở đầu mặt nói suông); cận cảnh khoảnh khắc sản phẩm giải quyết vấn đề.",
        "note": "Kéo khách đang có đúng vấn đề dừng lại xem test thật.",
        "builtin": True,
    },
    {
        "id": "hk_without_struggle",
        "category": "problem_first",
        "pillar": "trust",
        "template": "[Làm việc khó / khó chịu] mà không còn cảnh [nỗi đau quen thuộc]!",
        "en": "[Do the hard task] without the struggle!",
        "first2s": "Giây 0–1.5 cho thấy nhanh cảnh lúng túng/bừa bộn cũ; giây 1.5–3 cắt dứt khoát sang cảnh dùng sản phẩm trơn tru 1 thao tác.",
        "note": "Hợp cả Paid Ads lẫn Organic giải quyết nỗi đau trực diện.",
        "builtin": True,
    },
    {
        "id": "hk_fun_gadget",
        "category": "product_reveal",
        "pillar": "awareness",
        "template": "[Sản phẩm] dành cho [đối tượng / thú cưng / người thân]! Món đồ quá cuốn",
        "en": "[Product] for [pet or person]! [Fun gadget]",
        "first2s": "Cầm sản phẩm đưa sát khung hình ở góc phòng thật (tắt đèn trần, ưu tiên nắng cửa sổ), kích hoạt chuyển động ngay giây đầu.",
        "note": "Cực mạnh cho sản phẩm có tính trình diễn trực quan / quà tặng.",
        "builtin": True,
    },
    {
        "id": "hk_viral_finds",
        "category": "product_reveal",
        "pillar": "awareness",
        "template": "[Số] món đồ hay ho thật sự đáng tiền cho [không gian / nhu cầu]",
        "en": "[Number] viral & unique finds that are seriously genius",
        "first2s": "Cut nhanh 0.6s/góc qua chi tiết đẹp nhất của sản phẩm; chữ ngắn 3–5 từ ở vùng an toàn.",
        "note": "Hợp dạng tổng hợp hoặc giới thiệu góc phòng.",
        "builtin": True,
    },
    {
        "id": "hk_from_a_to_b",
        "category": "question",
        "pillar": "awareness",
        "template": "Từ [tình trạng A] sang [tình trạng B] chỉ với đúng 1 món [sản phẩm]",
        "en": "Going from [state A] to [state B] with one simple [product]",
        "first2s": "Khung hình đầu là tình trạng A thật (không diễn quá lố); chuyển cảnh whip/snap sang trạng thái B sạch gọn.",
        "note": "Tạo tương phản thị giác rõ ràng trong 3 giây đầu.",
        "builtin": True,
    },
    {
        "id": "hk_prettiest",
        "category": "product_reveal",
        "pillar": "awareness",
        "template": "Chiếc [loại sản phẩm] đẹp nhất bạn từng thấy trong [phòng / góc nhà]",
        "en": "Prettiest [product type] you will see",
        "first2s": "Quay chậm ánh sáng tự nhiên lướt qua chất liệu thật (gỗ, bề mặt, kết cấu) — giữ phòng gọn theo thẩm mỹ Mỹ/Âu.",
        "note": "Đánh vào yếu tố thẩm mỹ & giữ chân tệp khách chi tiêu cao.",
        "builtin": True,
    },
    {
        "id": "hk_quick_look",
        "category": "product_reveal",
        "pillar": "trust",
        "template": "Cận cảnh [sản phẩm] bản thật — soi chi tiết trong 15 giây",
        "en": "Quick look at [product] — real close-up in 15 seconds",
        "first2s": "Cận cảnh tay cầm xoay nhẹ sản phẩm 360°, cho thấy kích thước thật so với bàn tay hoặc đồ vật quen thuộc.",
        "note": "Chống cảm giác hàng ảo/AI slop, tăng độ tin cậy trước khi mua.",
        "builtin": True,
    },
    {
        "id": "hk_pov_finally_found",
        "category": "pov_organic",
        "pillar": "awareness",
        "template": "POV: Cuối cùng bạn cũng tìm ra cách xử lý [vấn đề khó chịu hằng ngày]",
        "en": "POV: You finally found the fix for [daily annoyance]",
        "first2s": "Góc nhìn thứ nhất (tay người dùng thao tác thật), âm thanh tự nhiên/ASMR rõ ràng trong 2 giây đầu.",
        "note": "Cụm từ vàng để vừa đăng Organic vừa tìm đối thủ Outlier theo 5 bước.",
        "builtin": True,
    },
    {
        "id": "hk_heal_after_work",
        "category": "pov_organic",
        "pillar": "awareness",
        "template": "Cách tôi tự giải tỏa sau một ngày dài chỉ với [sản phẩm / thói quen]",
        "en": "This is how I unwind after a long day with [product]",
        "first2s": "Cảnh đời thường nhẹ nhàng, ánh sáng ấm cuối ngày; sản phẩm xuất hiện tự nhiên trong khung hình không mang cảm giác quảng cáo.",
        "note": "Kiểu nội dung sống dai nhiều năm, khách tự hỏi link trong comment.",
        "builtin": True,
    },
    {
        "id": "hk_comment_reply_test",
        "category": "trust_proof",
        "pillar": "trust",
        "template": "Rất nhiều bạn hỏi liệu [nỗi lo lớn nhất của khách] — hôm nay mình test thẳng cho xem",
        "en": "Everyone asks if [biggest buyer objection] — let's test it live",
        "first2s": "Đính thẻ bình luận thắc mắc của khách ngay giây 0.2 + tay bắt đầu bài test thực tế luôn không rào đón.",
        "note": "Vũ khí Dạng 2 mạnh nhất để chuyển người xem thành đơn hàng.",
        "builtin": True,
    },
    {
        "id": "hk_expert_why",
        "category": "trust_proof",
        "pillar": "trust",
        "template": "Là [chuyên gia / người trong nghề], đây là lý do [cách cũ] không hiệu quả và tôi khuyên dùng [cơ chế mới]",
        "en": "As a [specialist], here is why [old way] fails and what I recommend instead",
        "first2s": "Chuyên gia đứng trong bối cảnh làm việc thật, nói thẳng vào ống kính với cử chỉ tự tin; 1.5s sau chèn hình minh họa cận cảnh.",
        "note": "Cực chuẩn cho Paid Ads Whitelisting / góc nhìn chuyên gia.",
        "builtin": True,
    },
    {
        "id": "hk_stop_doing",
        "category": "problem_first",
        "pillar": "trust",
        "template": "Khoan hãy [hành động sai / tốn tiền cũ] trước khi xem thử [giải pháp mới] này",
        "en": "Stop [costly old habit] before you try this [new solution]",
        "first2s": "Cử chỉ dừng tay hoặc hình ảnh cận cảnh hậu quả của cách cũ + chuyển ngay sang giải pháp mới.",
        "note": "Tỉ lệ giữ chân 3 giây đầu rất cao trên Meta Ads.",
        "builtin": True,
    },
    {
        "id": "hk_promo_short_window",
        "category": "promo_offer",
        "pillar": "promo",
        "template": "Ai đang chờ [sản phẩm] giảm giá thì đợt [dịp lễ / cuối tuần] này chỉ mở trong [48 giờ]",
        "en": "If you've been waiting to grab [product], this [event] drop ends in [48 hours]",
        "first2s": "Cảnh đóng gói thật / cầm sản phẩm trên tay, nói ưu đãi tự nhiên bằng lời (tránh dán chữ giảm giá dày đặc che mặt hình).",
        "note": "Dùng ở Dạng 3 để vợt toàn bộ tệp đã xem Dạng 1 & Dạng 2.",
        "builtin": True,
    },
]

FORMATS = [
    {
        "id": "ugc_review",
        "name": "UGC trải nghiệm",
        "pillar": "trust",
        "duration": "20–30s",
        "formula": "Người dùng thật chia sẻ 1 vấn đề cụ thể, dùng thử sản phẩm trước ống kính và nói lý do đáng mua tuần này.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Nêu thẳng vấn đề hoặc khoảnh khắc bất ngờ khi dùng lần đầu — vào thẳng hành động, không chào hỏi."},
            {"num": "02", "title": "Bằng chứng (3–22s)", "desc": "Quay cận cảnh tay thao tác, kết cấu/kích thước thật, test độ bền hoặc hiệu quả rõ ràng trong ánh sáng tự nhiên."},
            {"num": "03", "title": "Ưu đãi (22–30s)", "desc": "Một lý do cụ thể để mua tuần này — NÓI RA bằng lời tự nhiên, hạn chế nhồi chữ sale/giá dày đặc lên hình."},
        ],
        "defaults": {
            "creator": "Người dùng thật 24–35 tuổi, ăn mặc đời thường, nói tự nhiên như kể cho bạn bè",
            "room": "Phòng ánh sáng tự nhiên ban ngày (tắt đèn trần), bối cảnh sạch kiểu Mỹ",
            "opening": "Mình từng nghĩ món này chỉ làm màu cho đến khi thử thật…",
        },
    },
    {
        "id": "before_after",
        "name": "Trước & Sau (Before / After)",
        "pillar": "trust",
        "duration": "15–25s",
        "formula": "Đặt cảnh bừa bộn / vấn đề cũ ngay 2 giây đầu rồi lật sang kết quả gọn gàng, rõ ràng ở cùng 1 góc máy.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Góc máy cố định quay tình trạng TRƯỚC chân thực (dễ đồng cảm ngay lập tức)."},
            {"num": "02", "title": "Bằng chứng (3–18s)", "desc": "Quá trình lắp / dùng sản phẩm chỉ trong vài thao tác + lật sang cảnh SAU đúng cùng khung hình."},
            {"num": "03", "title": "Ưu đãi (18–25s)", "desc": "Chốt cảm giác nhẹ đầu / tiết kiệm thời gian và nhắc cách đặt (nói ra tự nhiên)."},
        ],
        "defaults": {
            "creator": "Chủ nhà / người dùng quay góc cố định từ chân máy",
            "room": "Cùng 1 căn phòng & 1 góc camera cố định (dùng Blender 3D Stage nếu cần khóa khung)",
            "opening": "Cùng 1 cánh cửa / góc phòng nhưng nhìn khác hẳn chỉ sau 30 giây…",
        },
    },
    {
        "id": "objection_test",
        "name": "Test giải tỏa nghi ngờ (Dạng 2)",
        "pillar": "trust",
        "duration": "20–30s",
        "formula": "Lấy chính câu hỏi khiến khách chần chừ trong comment/inbox và test trực tiếp trước camera để xóa sạch nghi ngờ.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Gắn thẻ bình luận thật của khách (VD: 'Có bị xước cửa / nặng có rớt / có đau không?') + bắt đầu test ngay."},
            {"num": "02", "title": "Bằng chứng (3–22s)", "desc": "Làm bài test nặng tay thật (không cắt gian lận), cho thấy cận cảnh chi tiết bảo vệ / kết quả sau test."},
            {"num": "03", "title": "Ưu đãi (22–30s)", "desc": "Khẳng định chế độ bảo hành / đổi trả bằng lời nói chân thành để khách yên tâm chốt."},
        ],
        "defaults": {
            "creator": "Người quay tay thật (POV) hoặc chủ shop test trực diện",
            "room": "Ngay tại vị trí lắp đặt/sử dụng thật ngoài đời",
            "opening": "Nhiều bạn hỏi dùng mạnh có bị hỏng/xước không — hôm nay mình test hết cỡ cho xem!",
        },
    },
    {
        "id": "comparison",
        "name": "So sánh (Cách cũ vs Sản phẩm)",
        "pillar": "awareness",
        "duration": "18–28s",
        "formula": "Đặt giải pháp cũ (đắt / bất tiện / tự chế) cạnh sản phẩm thật để người xem tự rút ra kết luận trong 3 giây.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Khung hình so sánh trực quan 2 bên hoặc tình huống dùng cách cũ gặp rắc rối."},
            {"num": "02", "title": "Bằng chứng (3–20s)", "desc": "Chấm từng tiêu chí dễ thấy bằng mắt (thời gian, độ gọn, độ bền, chi phí) bằng cảnh quay thật."},
            {"num": "03", "title": "Ưu đãi (20–28s)", "desc": "Chốt vì sao đổi sang cách mới đáng từng đồng — nói ra tự nhiên."},
        ],
        "defaults": {
            "creator": "Góc POV 2 tay thử lần lượt 2 bên",
            "room": "Mặt bàn gọn hoặc góc phòng ánh sáng đều",
            "opening": "Cách cũ tốn thời gian vs cách mới chỉ mất đúng 5 giây…",
        },
    },
    {
        "id": "expert_doctor",
        "name": "Chuyên gia / Bác sĩ Whitelisting",
        "pillar": "trust",
        "duration": "25–40s",
        "formula": "Chuyên gia giải thích ngắn gọn nguyên nhân gốc rễ dễ hiểu, chỉ rõ vì sao giải pháp cũ kém hiệu quả rồi giới thiệu cơ chế đúng.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Chuyên gia gọi đúng tên vấn đề khách đang ngại/lo lắng — giọng bình tĩnh, không giật gân rẻ tiền."},
            {"num": "02", "title": "Bằng chứng (3–30s)", "desc": "Kết hợp cận cảnh minh họa / Loupe phóng to / thẻ số liệu ngắn giúp người xem hiểu ngay cơ chế hoạt động."},
            {"num": "03", "title": "Ưu đãi (30–40s)", "desc": "Khuyến nghị cách dùng đều đặn và nhắc ưu đãi trải nghiệm an toàn bằng lời nói (claim-safe)."},
        ],
        "defaults": {
            "creator": "Chuyên gia / bác sĩ nam hoặc nữ 35–48 tuổi, phong thái điềm đạm đáng tin",
            "room": "Phòng làm việc / phòng khám gọn sáng, ánh sáng mềm tự nhiên",
            "opening": "Nếu bạn cứ nghĩ đây là vấn đề bình thường và tự xử lý ở nhà, hãy dừng lại 20 giây…",
        },
    },
    {
        "id": "pov_organic",
        "name": "POV Organic kéo view (Dạng 1)",
        "pillar": "awareness",
        "duration": "10–18s",
        "formula": "Video siêu ngắn góc nhìn thứ nhất, 1 hành động thỏa mãn + âm thanh thật để kích thích xem lặp và bình luận hỏi link.",
        "steps": [
            {"num": "01", "title": "Hook (0–2s)", "desc": "Dòng chữ POV 1 câu đánh trúng tâm lý + khung hình chuyển động hút mắt ngay giây 0."},
            {"num": "02", "title": "Bằng chứng (2–14s)", "desc": "Chuỗi cảnh thao tác đã mắt / âm thanh ASMR rõ (không bán hàng lộ liễu, để sản phẩm tự tỏa sáng)."},
            {"num": "03", "title": "Ưu đãi / Kéo comment (14–18s)", "desc": "Kết mở tự nhiên (hoặc gợi ý comment từ khóa) để đẩy tương tác Organic và kích hoạt Auto-DM."},
        ],
        "defaults": {
            "creator": "Góc nhìn thứ nhất (chỉ thấy tay thao tác, không cần lộ mặt)",
            "room": "Phòng ngủ / phòng khách / góc làm việc ánh sáng tự nhiên cực gọn",
            "opening": "POV: Cuối cùng cũng tìm ra món giúp phòng gọn mà cả nhà đều thích dùng",
        },
    },
    {
        "id": "unboxing",
        "name": "Mở hộp & Lắp đặt 15 giây",
        "pillar": "trust",
        "duration": "15–25s",
        "formula": "Chứng minh sản phẩm ngoài đời đẹp đúng hình, đóng gói chắc chắn và ai cũng tự lắp/dùng được trong vài giây.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Rạch hộp / nhấc sản phẩm ra với tiếng ASMR giòn rõ, cận cảnh chất liệu thật."},
            {"num": "02", "title": "Bằng chứng (3–18s)", "desc": "Đếm đủ phụ kiện đi kèm + lắp/bật dùng ngay không cần khoan đục hay dụng cụ phức tạp."},
            {"num": "03", "title": "Ưu đãi (18–25s)", "desc": "Nhắc gói combo / freeship hoặc quà kèm bằng lời nói tự nhiên."},
        ],
        "defaults": {
            "creator": "Tay mở hộp thật tốc độ gọn gàng, nhịp cắt nhanh theo tiếng động",
            "room": "Bàn gỗ hoặc sàn phòng sạch có ánh nắng nhẹ",
            "opening": "Đập hộp xem hàng ngoài đời có thật sự chắc chắn như quảng cáo không…",
        },
    },
    {
        "id": "grwm",
        "name": "GRWM / Thói quen hằng ngày",
        "pillar": "trust",
        "duration": "22–32s",
        "formula": "Lồng sản phẩm tự nhiên vào chu trình sáng/tối của creator để người xem thấy nó dễ duy trì mỗi ngày.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Mở đầu bằng 1 câu tâm sự đời thường trong lúc đang chuẩn bị ra ngoài / trước khi ngủ."},
            {"num": "02", "title": "Bằng chứng (3–24s)", "desc": "Dùng sản phẩm đúng thao tác thật giữa gương/bàn trang điểm, kết hợp giọng kể chuyện gần gũi."},
            {"num": "03", "title": "Ưu đãi (24–32s)", "desc": "Gợi ý nhẹ nơi mua hoặc combo tiết kiệm bằng lời nói thân thiện."},
        ],
        "defaults": {
            "creator": "Nữ/Nam 22–34 tuổi, thần thái tự nhiên trước gương",
            "room": "Phòng tắm / bàn trang điểm sáng tự nhiên, tối giản",
            "opening": "Thói quen 30 giây buổi tối giúp mình tự tin hơn hẳn khi nói chuyện gần…",
        },
    },
    {
        "id": "founder_story",
        "name": "Chuyện nhà sáng lập",
        "pillar": "trust",
        "duration": "28–40s",
        "formula": "Kể thật lý do tạo ra sản phẩm từ chính nỗi bức xúc của bản thân — xây thiện cảm brand vượt xa hàng dropship vô danh.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Cầm bản thử nghiệm cũ hoặc ảnh vấn đề ban đầu: 'Mình từng bực đến mức phải tự làm ra món này…'"},
            {"num": "02", "title": "Bằng chứng (3–30s)", "desc": "Cho xem các chi tiết đã cải tiến nhỏ mà tinh tế (vật liệu, kích thước, sự tiện lợi)."},
            {"num": "03", "title": "Ưu đãi (30–40s)", "desc": "Lời cảm ơn + lý do đặt lô hàng tuần này bằng giọng chân thành."},
        ],
        "defaults": {
            "creator": "Founder 25–40 tuổi cầm trực tiếp sản phẩm nói chuyện",
            "room": "Góc studio / kho nhỏ gọn gàng có sản phẩm thật phía sau",
            "opening": "Chúng mình làm ra món này chỉ vì không tìm được cái nào đủ bền ngoài thị trường…",
        },
    },
    {
        "id": "solo_skit",
        "name": "Hài 1 người / Drama ngắn",
        "pillar": "awareness",
        "duration": "15–25s",
        "formula": "1 người đóng 2 vai (vợ–chồng, bạn cùng phòng, bản thân cũ–mới) để biến nỗi đau sản phẩm thành tình huống gây cười dễ share.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Lời thoại xung đột hài hước quen thuộc ai xem cũng tag người thân."},
            {"num": "02", "title": "Bằng chứng (3–18s)", "desc": "Sản phẩm xuất hiện giải quyết tình huống gọn gàng, nhịp cắt nhanh dứt khoát."},
            {"num": "03", "title": "Ưu đãi (18–25s)", "desc": "Câu chốt duyên dáng kéo về link bio / comment nhận mã."},
        ],
        "defaults": {
            "creator": "1 người đổi áo/mũ đóng 2 vai, biểu cảm linh hoạt",
            "room": "Phòng ngủ / phòng khách đời thường",
            "opening": "Khi bạn bảo chồng gom đồ bẩn nhưng ảnh chỉ chịu làm nếu nó giống trò chơi…",
        },
    },
    {
        "id": "promo_drop",
        "name": "Promo vợt đơn (Dạng 3 · 48–72h)",
        "pillar": "promo",
        "duration": "12–20s",
        "formula": "Video ngắn gọn thông báo đợt ưu đãi có thời hạn cho tệp đã xem Dạng 1 & Dạng 2 — ưu tiên rõ ràng, khan hiếm thật.",
        "steps": [
            {"num": "01", "title": "Hook (0–3s)", "desc": "Cảnh đóng đơn / tay cầm combo sản phẩm + báo thẳng đợt ưu đãi giới hạn 48–72h."},
            {"num": "02", "title": "Bằng chứng (3–13s)", "desc": "Điểm lại nhanh 2 lợi ích lớn nhất + gói combo tiết kiệm nhất (VD: mua 2 tiết kiệm sâu)."},
            {"num": "03", "title": "Ưu đãi (13–20s)", "desc": "Đọc rõ hạn kết thúc và hướng dẫn bấm link — giữ hình sạch, không nhồi chữ rác."},
        ],
        "defaults": {
            "creator": "Chủ shop hoặc cảnh quay bàn đóng gói đơn hàng thật",
            "room": "Góc bàn đóng gói / trưng bày combo sạch sáng",
            "opening": "Đợt ưu đãi cuối tuần chính thức mở trong 48 giờ — gói 2 cái đang lời nhất từ đầu tháng!",
        },
    },
]


def _read_json(path: Path, default):
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, type(default)):
                return data
    except Exception:
        pass
    return default


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    os.close(tmp_fd)
    tmp_p = Path(tmp_name)
    try:
        tmp_p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_p, path)
    finally:
        tmp_p.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Hook & Format Bank API
# ---------------------------------------------------------------------------

def _bank_file(data_root: str | Path) -> Path:
    return Path(data_root) / "creative_bank.json"


def get_bank(data_root: str | Path) -> dict:
    with _LOCK:
        saved = _read_json(_bank_file(data_root), {"custom_hooks": []})
    custom_hooks = [h for h in (saved.get("custom_hooks") or []) if isinstance(h, dict) and h.get("template")]
    return {
        "hooks": custom_hooks + DEFAULT_HOOKS,
        "formats": FORMATS,
        "categories": HOOK_CATEGORIES,
        "pillars": PILLARS,
        "channels": CHANNELS,
        "outcomes": OUTCOMES,
    }


def add_custom_hook(data_root: str | Path, body: dict) -> dict:
    template = str(body.get("template") or "").strip()
    if not template:
        raise ValueError("Vui lòng nhập công thức Hook (có thể dùng [...] cho chỗ trống).")
    valid_cats = {c["id"] for c in HOOK_CATEGORIES}
    valid_pillars = {p["id"] for p in PILLARS}
    cat = str(body.get("category") or "problem_first").strip()
    if cat not in valid_cats:
        cat = "problem_first"
    pillar = str(body.get("pillar") or "awareness").strip()
    if pillar not in valid_pillars:
        pillar = "awareness"
    entry = {
        "id": "hk_custom_" + uuid.uuid4().hex[:10],
        "category": cat,
        "pillar": pillar,
        "template": template[:400],
        "en": str(body.get("en") or "").strip()[:400],
        "first2s": str(body.get("first2s") or "").strip()[:500],
        "note": str(body.get("note") or "").strip()[:400],
        "builtin": False,
        "created_at": time.strftime("%Y-%m-%d"),
    }
    with _LOCK:
        fp = _bank_file(data_root)
        saved = _read_json(fp, {"custom_hooks": []})
        hooks = list(saved.get("custom_hooks") or [])
        hooks.insert(0, entry)
        saved["custom_hooks"] = hooks
        _write_json(fp, saved)
    return {"ok": True, "hook": entry}


def delete_custom_hook(data_root: str | Path, hook_id: str) -> dict:
    hid = str(hook_id or "").strip()
    if not hid or not hid.startswith("hk_custom_"):
        raise ValueError("Chỉ có thể xóa Hook do bạn tự thêm.")
    with _LOCK:
        fp = _bank_file(data_root)
        saved = _read_json(fp, {"custom_hooks": []})
        before = len(saved.get("custom_hooks") or [])
        saved["custom_hooks"] = [h for h in (saved.get("custom_hooks") or []) if h.get("id") != hid]
        if len(saved["custom_hooks"]) == before:
            raise ValueError("Không tìm thấy Hook cần xóa.")
        _write_json(fp, saved)
    return {"ok": True, "deleted": hid}


# ---------------------------------------------------------------------------
# Sổ Hit-Rate (Creative Performance Ledger)
# ---------------------------------------------------------------------------

def _ledger_file(data_root: str | Path) -> Path:
    return Path(data_root) / "hit_rate_ledger.json"


def _compute_summary(entries: list[dict]) -> dict:
    total = len(entries)
    wins = sum(1 for e in entries if e.get("outcome") == "win")
    draws = sum(1 for e in entries if e.get("outcome") == "draw")
    losses = sum(1 for e in entries if e.get("outcome") == "loss")
    testing = sum(1 for e in entries if e.get("outcome") == "testing")
    decided = wins + draws + losses
    hit_rate = round((wins / decided) * 100.0, 1) if decided else 0.0

    fmt_names = {f["id"]: f["name"] for f in FORMATS}
    by_fmt_map: dict[str, dict] = {}
    by_pillar = {p["id"]: {"id": p["id"], "label": p["short"], "total": 0, "wins": 0} for p in PILLARS}

    for e in entries:
        fid = str(e.get("format") or "other")
        row = by_fmt_map.setdefault(fid, {"id": fid, "name": fmt_names.get(fid, fid), "total": 0, "decided": 0, "wins": 0})
        row["total"] += 1
        if e.get("outcome") in ("win", "draw", "loss"):
            row["decided"] += 1
        if e.get("outcome") == "win":
            row["wins"] += 1
        pil = str(e.get("pillar") or "trust")
        if pil in by_pillar:
            by_pillar[pil]["total"] += 1
            if e.get("outcome") == "win":
                by_pillar[pil]["wins"] += 1

    by_format = []
    for row in by_fmt_map.values():
        row["hit_rate"] = round((row["wins"] / row["decided"]) * 100.0, 1) if row["decided"] else 0.0
        by_format.append(row)
    by_format.sort(key=lambda r: (-r["wins"], -r["hit_rate"], -r["total"]))

    return {
        "total": total,
        "decided": decided,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "testing": testing,
        "hit_rate": hit_rate,
        "by_format": by_format[:8],
        "by_pillar": list(by_pillar.values()),
    }


def list_ledger(data_root: str | Path, *, product: str = "", channel: str = "", outcome: str = "") -> dict:
    with _LOCK:
        items = _read_json(_ledger_file(data_root), [])
    filtered = []
    for it in items:
        if not isinstance(it, dict):
            continue
        if product and it.get("product") != product:
            continue
        if channel and it.get("channel") != channel:
            continue
        if outcome and it.get("outcome") != outcome:
            continue
        filtered.append(it)
    filtered.sort(key=lambda x: (x.get("date") or "", x.get("updated_at") or 0), reverse=True)
    return {"ok": True, "entries": filtered, "summary": _compute_summary(filtered), "total_all": len(items)}


def add_ledger_entry(data_root: str | Path, body: dict) -> dict:
    title = str(body.get("title") or "").strip()
    if not title:
        raise ValueError("Vui lòng nhập tên video / batch.")
    valid_outcomes = {o["id"] for o in OUTCOMES}
    valid_channels = {c["id"] for c in CHANNELS}
    valid_pillars = {p["id"] for p in PILLARS}
    outcome = str(body.get("outcome") or "testing").strip()
    if outcome not in valid_outcomes:
        outcome = "testing"
    channel = str(body.get("channel") or "ig_organic").strip()
    if channel not in valid_channels:
        channel = "ig_organic"
    pillar = str(body.get("pillar") or "trust").strip()
    if pillar not in valid_pillars:
        pillar = "trust"
    now = int(time.time())
    entry = {
        "id": "hr_" + uuid.uuid4().hex[:10],
        "title": title[:140],
        "product": str(body.get("product") or "").strip()[:60],
        "project": str(body.get("project") or "").strip()[:100],
        "channel": channel,
        "pillar": pillar,
        "format": str(body.get("format") or "ugc_review").strip()[:60],
        "hook": str(body.get("hook") or "").strip()[:300],
        "date": str(body.get("date") or date.today().isoformat()).strip()[:16],
        "outcome": outcome,
        "views": str(body.get("views") or "").strip()[:40],
        "orders": str(body.get("orders") or "").strip()[:40],
        "learning": str(body.get("learning") or "").strip()[:600],
        "created_at": now,
        "updated_at": now,
    }
    with _LOCK:
        fp = _ledger_file(data_root)
        items = _read_json(fp, [])
        items.insert(0, entry)
        _write_json(fp, items)
    return {"ok": True, "entry": entry}


def update_ledger_entry(data_root: str | Path, entry_id: str, patch: dict) -> dict:
    eid = str(entry_id or "").strip()
    if not eid:
        raise ValueError("Thiếu mã dòng trong Sổ Hit-Rate.")
    valid_outcomes = {o["id"] for o in OUTCOMES}
    valid_channels = {c["id"] for c in CHANNELS}
    valid_pillars = {p["id"] for p in PILLARS}
    with _LOCK:
        fp = _ledger_file(data_root)
        items = _read_json(fp, [])
        found = None
        for it in items:
            if it.get("id") == eid:
                found = it
                break
        if not found:
            raise ValueError("Không tìm thấy dòng cần cập nhật.")
        for key, max_len in (("title", 140), ("product", 60), ("project", 100), ("format", 60),
                             ("hook", 300), ("date", 16), ("views", 40), ("orders", 40), ("learning", 600)):
            if key in patch:
                found[key] = str(patch.get(key) or "").strip()[:max_len]
        if "outcome" in patch and str(patch["outcome"]) in valid_outcomes:
            found["outcome"] = str(patch["outcome"])
        if "channel" in patch and str(patch["channel"]) in valid_channels:
            found["channel"] = str(patch["channel"])
        if "pillar" in patch and str(patch["pillar"]) in valid_pillars:
            found["pillar"] = str(patch["pillar"])
        found["updated_at"] = int(time.time())
        _write_json(fp, items)
    return {"ok": True, "entry": found}


def delete_ledger_entry(data_root: str | Path, entry_id: str) -> dict:
    eid = str(entry_id or "").strip()
    if not eid:
        raise ValueError("Thiếu mã dòng cần xóa.")
    with _LOCK:
        fp = _ledger_file(data_root)
        items = _read_json(fp, [])
        before = len(items)
        items = [it for it in items if it.get("id") != eid]
        if len(items) == before:
            raise ValueError("Không tìm thấy dòng cần xóa.")
        _write_json(fp, items)
    return {"ok": True, "deleted": eid}
