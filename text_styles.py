"""Bộ kiểu chữ của chủ kênh (lấy từ các video đã dựng/duyệt). Dựa trên TEXT_RECIPES trong index.html,
cỡ chữ lớn hơn một chút cho dễ đọc trên điện thoại; tem vàng dùng viền trắng để chữ đỏ đỡ bết.

dress(text, kiểu)      → gắn một kiểu vào khối chữ
auto(text, cảnh, tổng) → chế độ đơn giản tự chọn kiểu: tiêu đề mở đầu, phụ đề viền màu, bong bóng CTA cuối
"""

_BASE = dict(style="chip-white", pos="top", x=50, maxWidth=90, minWidth=0, lh=1.1, padX=26, padY=16, radiusPx=14,
             fg="#ffffff", bg="#ffffff", background="transparent", bgOpacity=1.0, plate="rounded", stroke="#101319",
             strokeWidth=0, edge="#65dfff", edgeWidth=0, shadow=0.0, anim="none", animDur=.25, exit="none")

_SUB = dict(font="narrow", size=.98, y=73, stroke="#101921", strokeWidth=.09, edgeWidth=.045, anim="fade", animDur=.14)
_CHIP = dict(background="solid", padY=18, anim="pop", animDur=.18)

RECIPES = {
    # phụ đề lời nói: chữ trắng hẹp đậm, viền tối + viền màu mảnh
    "viralCyan": dict(_SUB, edge="#55cbed"),
    "viralGold": dict(_SUB, edge="#f9cf1f"),
    # tiêu đề / tem nhấn: chữ Impact trên thanh màu, bật ra
    "productBlue": dict(_CHIP, font="impact", size=1.12, y=9, bg="#047ac1", stroke="#07528b", strokeWidth=.05, edge="#55cbed", edgeWidth=.04),
    "warningYellow": dict(_CHIP, font="impact", size=1.12, y=9, fg="#c21a19", bg="#ffe22b", stroke="#ffffff", strokeWidth=.05),
    "calloutRed": dict(_CHIP, font="impact", size=1.08, y=9, bg="#d71e28", radiusPx=18, stroke="#101921", strokeWidth=.06, edge="#f9cf1f", edgeWidth=.04),
    "alertRed": dict(_CHIP, font="impact", size=1.08, y=11, bg="#d71e28", plate="burst", padX=80, padY=62, stroke="#101921", strokeWidth=.06, edge="#f9cf1f", edgeWidth=.035),
    "ctaGold": dict(_CHIP, font="impact", size=1.35, y=62, maxWidth=86, fg="#c21a19", bg="#ffe22b", plate="burst", padX=96, padY=64, stroke="#ffffff", strokeWidth=.06, animDur=.2),
    # chip trắng chữ đen (câu hỏi, lời nhấn) và chữ đỏ viền trắng không nền (hook trên hình): hai kiểu hay gặp ở video mẫu
    "chipWhite": dict(_CHIP, font="narrow", size=.92, y=20, fg="#111111", bg="#ffffff", stroke="#ffffff", strokeWidth=0, edgeWidth=0,
                      padX=22, padY=14, radiusPx=14),
    "hookRed": dict(_CHIP, font="impact", size=1.25, y=21, background="transparent", fg="#e11b22", stroke="#ffffff", strokeWidth=.16,
                    edgeWidth=0, animDur=.2),
    # tiêu đề chuyển động ở đầu video (rule giữ người xem): chữ serif trượt lên, hoặc thẻ trắng bật ra
    "serifTitle": dict(_CHIP, font="serif", size=1.12, y=14, background="transparent", fg="#ffffff", stroke="#101319", strokeWidth=.1,
                       edgeWidth=0, anim="slide", animDur=.3),
    "serifCard": dict(_CHIP, font="serif", size=1.0, y=14, fg="#111111", bg="#ffffff", stroke="#ffffff", strokeWidth=0, edgeWidth=0,
                      padX=28, padY=16, radiusPx=14, anim="pop", animDur=.22),
    # chữ lớn kiểu tin tức (học từ ghost-editor "Caption News"): đậm, viền đen dày, không hộp; từ khoá nằm trên khối vàng chữ đen.
    # Quy tắc: chữ ≥ 48px, tương phản ≥ 3:1, mỗi video chỉ một cách nhấn (hoặc viền, hoặc khối vàng), chữ sáng màu thì khối phải tối.
    "newsCaption": dict(_CHIP, font="impact", size=1.1, y=64, background="transparent", fg="#ffffff", stroke="#000000", strokeWidth=.2,
                        edgeWidth=0, anim="pop", animDur=.16),
    "keywordBlock": dict(_CHIP, font="impact", size=1.05, y=64, fg="#111111", bg="#ffe22b", stroke="#ffe22b", strokeWidth=0, edgeWidth=0,
                         padX=30, padY=14, radiusPx=10, anim="pop", animDur=.16),
    # chữ Spotlight khung chọn kiểu Figma / Keyframes: chữ phụ xám dịu, từ khoá trong [ngoặc vuông] sáng trắng + khung chọn xanh có 2 nút góc
    "figmaSpotlight": dict(_CHIP, font="bold", size=1.04, y=66, background="transparent", plate="figma",
                           fg="#ffffff", stroke="#0b0e17", strokeWidth=.07, edgeWidth=0, padX=34, padY=22, lh=1.28, anim="pop", animDur=.18),
    "ingredientGreen": dict(_CHIP, font="narrow", size=.84, y=18, x=28, padX=24, padY=14, bg="#007d68", stroke="#064c45", strokeWidth=.04, edge="#f9cf1f", edgeWidth=.035),
    # bộ kiểu chữ mới kiểu CapCut: nền bán trong suốt (glass), viền mảnh tinh tế, viền to nổi bật, viền kép 2 màu có đổ bóng
    "glassDark": dict(_CHIP, font="bold", size=.96, y=68, fg="#ffffff", bg="#0c101a", bgOpacity=.62,
                      stroke="#000000", strokeWidth=.03, edgeWidth=0, shadow=.45, padX=28, padY=16, radiusPx=18, anim="slide", animDur=.22),
    "glassLight": dict(_CHIP, font="bold", size=.94, y=20, fg="#11131a", bg="#ffffff", bgOpacity=.78,
                       stroke="#ffffff", strokeWidth=0, edgeWidth=0, shadow=.25, padX=26, padY=15, radiusPx=18, anim="pop", animDur=.2),
    "thinOutline": dict(_CHIP, font="bold", size=.98, y=70, background="transparent", fg="#ffffff",
                        stroke="#0b0e17", strokeWidth=.048, edgeWidth=0, shadow=.68, anim="fade", animDur=.18),
    "heavyOutline": dict(_CHIP, font="impact", size=1.16, y=22, background="transparent", fg="#ffffff",
                         stroke="#000000", strokeWidth=.18, edgeWidth=0, shadow=.75, anim="bounce", animDur=.24),
    # chữ Editorial 2-font (giống Reel Kienobi): chữ thường Sans sạch + từ khoá trong [ngoặc vuông] phóng to 1.55× Serif nghiêng
    "editorial": dict(_CHIP, font="bold", size=.94, y=30, background="transparent", plate="editorial",
                      fg="#ffffff", stroke="#0b0e17", strokeWidth=.025, edgeWidth=0, shadow=.58,
                      padX=28, padY=18, lh=1.18, anim="zoomBlur", animDur=.24, exit="fade"),
    "editorialGold": dict(_CHIP, font="bold", size=.94, y=30, background="transparent", plate="editorial",
                          fg="#ffffff", bg="#ffe27a", stroke="#0b0e17", strokeWidth=.025, edgeWidth=0, shadow=.62,
                          padX=28, padY=18, lh=1.18, anim="slide", animDur=.26, exit="fade"),
    "dualGlow": dict(_CHIP, font="impact", size=1.08, y=66, background="transparent", fg="#ffffff",
                     stroke="#0b0e17", strokeWidth=.085, edge="#55cbed", edgeWidth=.055, shadow=.6, anim="pop", animDur=.2),
}


def dress(text, recipe, **override):
    """Gắn kiểu vào khối chữ, giữ nguyên nội dung và thời gian."""
    text.pop("fontPx", None)
    text.pop("boxW", None)
    text.update(_BASE)
    text.update(RECIPES[recipe])
    text.update(override)
    return text


def is_plain(text):
    """Khối chữ còn ở kiểu mặc định (nền trắng trơn, chưa ai chỉnh)."""
    return text.get("style", "chip-white") == "chip-white" and not text.get("font") and not text.get("plate") \
        and not text.get("fg") and not text.get("bg")


def auto(text, index, count):
    """Chọn kiểu theo vị trí cảnh. Chữ dài luôn là phụ đề."""
    words = str(text.get("text", "")).strip()
    short = len(words) <= 32
    if short and count > 1 and index == count - 1:
        return dress(text, "ctaGold")
    if short and index == 0:
        return dress(text, "productBlue")
    return dress(text, "viralCyan" if index % 2 else "viralGold")
