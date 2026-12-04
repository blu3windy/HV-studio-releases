"""Bộ kiểu chữ của chủ kênh (lấy từ các video đã dựng/duyệt). Dựa trên TEXT_RECIPES trong index.html,
cỡ chữ lớn hơn một chút cho dễ đọc trên điện thoại; tem vàng dùng viền trắng để chữ đỏ đỡ bết.

dress(text, kiểu)      → gắn một kiểu vào khối chữ
auto(text, cảnh, tổng) → chế độ đơn giản tự chọn kiểu: tiêu đề mở đầu, phụ đề viền màu, bong bóng CTA cuối
"""

_BASE = dict(style="chip-white", pos="top", x=50, maxWidth=90, minWidth=0, lh=1.1, padX=26, padY=16, radiusPx=14,
             fg="#ffffff", bg="#ffffff", background="transparent", plate="rounded", stroke="#101319",
             strokeWidth=0, edge="#65dfff", edgeWidth=0, anim="none", animDur=.25, exit="none")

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
    "ingredientGreen": dict(_CHIP, font="narrow", size=.84, y=18, x=28, padX=24, padY=14, bg="#007d68", stroke="#064c45", strokeWidth=.04, edge="#f9cf1f", edgeWidth=.035),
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
