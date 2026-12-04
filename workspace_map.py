"""Writes the "map" of a workspace so any machine (or a person / Claude opening the folder cold) knows what is where.

    python workspace_map.py [workspace_root]

Creates, inside the workspace root:
  WORKSPACE.json      machine-readable: products, folders, counts, sizes (the Studio uses it to list workspaces without scanning TBs)
  WORKSPACE-MAP.md    the same for humans, in Vietnamese: folder meaning, the two products, how to start on Windows / Mac, moving machines
  CLAUDE.md           only if the folder has none: points an assistant to the map
"""
import json
import os
import platform
import sys
import time
from pathlib import Path

import categories
import studio_paths

MEDIA = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif"}
TOP_NOTES = {
    "SOUND_COLLECTION": "Nhạc nền (BGM) và hiệu ứng âm thanh (SFX).",
    "SPY": "Kho quảng cáo đối thủ đã tải để làm video mẫu.",
    "OUTPUTS": "Video đã xuất (bản hoàn thiện).",
    "AI_GEN": "Ảnh/video do AI tạo.",
    "STAGED_FOOTAGE": "Clip tạm chờ phân loại.",
    "PROJECTS": "Mã nguồn HV Studio (clone-studio) và các dự án phụ.",
    "DISTRIBUTION": "Bản cài cho đồng nghiệp (file DMG cho Mac).",
}


def tally(folder, limit_seconds=600):
    """(files, media files, images, bytes) under a folder; tolerant of unreadable entries."""
    files = media = images = size = 0
    stack = [str(folder)]
    deadline = time.time() + limit_seconds
    while stack and time.time() < deadline:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for e in it:
                    if e.name.startswith(("._", ".")) or e.name in ("$RECYCLE.BIN", "System Volume Information"):
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            ext = os.path.splitext(e.name)[1].lower()
                            files += 1
                            size += e.stat().st_size
                            media += ext in MEDIA
                            images += ext in IMAGES
                    except OSError:
                        pass
        except OSError:
            pass
    return {"files": files, "videos": media, "images": images, "bytes": size}


def category_rows(sources_dir):
    rows = []
    known = {}
    for c in categories.CATEGORIES:
        known[c["folder"].split("/")[0]] = c
    try:
        names = sorted(n for n in os.listdir(sources_dir) if (Path(sources_dir) / n).is_dir() and not n.startswith("."))
    except OSError:
        return rows
    for name in names:
        c = known.get(name)
        t = tally(Path(sources_dir) / name)
        rows.append({"folder": name, "label": c["label"] if c else "(thư mục khác)", "category": c["id"] if c else None, **t})
    return rows


def scan(root, products=None):
    root = Path(root)
    products = studio_paths.workspace_products(root) if products is None else products
    out = {"schema": 1, "name": root.name, "generated": time.strftime("%Y-%m-%d %H:%M:%S"), "generated_on": platform.node(),
           "os": platform.system(), "products": {}, "folders": {}}
    for pid, spec in products.items():
        folder = root / spec["sources"]
        if folder.is_dir():
            cats = category_rows(folder)
            out["products"][pid] = {"label": spec["label"], "sources": spec["sources"], "categories": cats,
                                    "videos": sum(c["videos"] for c in cats), "images": sum(c["images"] for c in cats), "bytes": sum(c["bytes"] for c in cats)}
    for name, note in TOP_NOTES.items():
        p = root / name
        if p.is_dir() and name not in {s["sources"] for s in products.values()}:
            out["folders"][name] = {"note": note, **(tally(p) if name != "PROJECTS" else {"children": sorted(c.name for c in p.iterdir() if c.is_dir() and not c.name.startswith("."))})}
    spy = sorted(p for p in (root / "SPY").glob("*adlibrary*") if p.is_dir()) if (root / "SPY").is_dir() else []
    out["reference"] = ("SPY/" + spy[-1].name) if spy else None
    out["code"] = "PROJECTS/clone-studio" if (root / "PROJECTS" / "clone-studio" / "server.py").is_file() else None
    out["data"] = "PROJECTS/clone-studio/data" if (root / "PROJECTS" / "clone-studio" / "data").is_dir() else None
    return out


def gb(b):
    return f"{b / 1e9:,.1f} GB"


def markdown(m):
    L = []
    L.append(f"# Bản đồ workspace: {m['name']}\n")
    L.append(f"_Tạo tự động {m['generated']} trên máy {m['generated_on']} ({m['os']}). Tạo lại: `python PROJECTS/clone-studio/workspace_map.py`._\n")
    L.append("## Đây là gì\n")
    L.append("Thư mục này là kho làm video quảng cáo: tư liệu (video/ảnh) của các sản phẩm, nhạc, kho quảng cáo mẫu, "
             "và chương trình **HV Studio** (mã nguồn + dự án + thư viện). Có thể cắm ổ này vào Windows hoặc Mac, hoặc chép nguyên thư mục sang máy khác. "
             "Mọi đường dẫn lưu trong dự án đều **tính từ thư mục này**, nên đổi ổ hay đổi máy vẫn mở được.\n")
    L.append("## Sản phẩm (tư liệu mỗi sản phẩm để riêng)\n")
    L.append("| Sản phẩm | Mã | Thư mục tư liệu | Video | Ảnh | Dung lượng |\n|---|---|---|---|---|---|")
    for pid, p in m["products"].items():
        L.append(f"| {p['label']} | `{pid}` | `{p['sources']}/` | {p['videos']:,} | {p['images']:,} | {gb(p['bytes'])} |")
    L.append("\nHV Studio chặn việc lấy tư liệu của sản phẩm này đưa vào video của sản phẩm kia (lưu/xuất sẽ báo lỗi 409). "
             "Khi thêm clip mới, bỏ vào đúng thư mục sản phẩm.\n")
    for pid, p in m["products"].items():
        L.append(f"### {p['label']} — `{p['sources']}/`\n")
        L.append("| Thư mục | Nhóm | Video | Ảnh | Dung lượng |\n|---|---|---|---|---|")
        for c in p["categories"]:
            L.append(f"| `{c['folder']}` | {c['label']} | {c['videos']:,} | {c['images']:,} | {gb(c['bytes'])} |")
        L.append("")
    L.append("Gợi ý: clip mới chưa phân loại để vào `12_raw` (nhóm “Video gốc chưa biên tập”), Studio vẫn dùng được.\n")
    L.append("## Các thư mục còn lại\n")
    L.append("| Thư mục | Nội dung | Số file | Dung lượng |\n|---|---|---|---|")
    for name, f in m["folders"].items():
        L.append(f"| `{name}/` | {f['note']} | {f.get('files', '—')} | {gb(f['bytes']) if 'bytes' in f else '—'} |")
    L.append("")
    L.append("## Dữ liệu của Studio\n")
    L.append(f"- Mã nguồn: `{m['code']}`  ·  Dữ liệu: `{m['data']}` (dự án `projects/`, thư viện `library.json`, kho quảng cáo mẫu `spy_catalog.json` + `spy_media/`).")
    L.append(f"- Kho tham chiếu (video quảng cáo mẫu): `{m['reference']}`.")
    L.append("- `library.json` lưu đường dẫn tương đối (`rel`), máy nào mở cũng tự ghép lại đường dẫn đúng. Thêm file mới thì Studio tự quét khi mở.")
    L.append("- Video đã xuất bản hoàn thiện nằm ở `OUTPUTS/`.\n")
    L.append("## Chạy trên máy nào\n")
    L.append("- **Windows:** bấm đúp `MO-CLONE-STUDIO-WINDOWS.bat` (lần đầu tự cài Python/FFmpeg nếu thiếu).")
    L.append("- **Mac (khuyên dùng):** cài `DISTRIBUTION/HV-Studio-<số bản>.dmg` (kéo vào Applications, lần đầu chuột phải → Open). "
             "App tự tìm ổ có thư mục `CreativeVideoFactory` rồi dùng tư liệu, dự án và kho mẫu ở đó. "
             "Có thể đổi kho bằng nút **Kho tư liệu** trên đầu trang.")
    L.append("- **Mac (không cài app):** `MO-CLONE-STUDIO-MAC.command`.")
    L.append("- Mở `http://127.0.0.1:8780/` (nếu cổng bận Studio tự dùng cổng khác và báo).\n")
    L.append("## Khi chuyển ổ/máy\n")
    L.append("1. Đóng Studio (hoặc tắt máy) rồi **Eject** ổ đúng cách trước khi rút.")
    L.append("2. Cắm sang máy mới, mở Studio. Lần đầu Studio quét file mới (vài phút nếu mới thêm nhiều).")
    L.append("3. Hai bản copy của workspace là **độc lập**: sửa ở bản này không tự sang bản kia. Muốn đồng bộ lại thì chép đè thư mục (Windows: `robocopy`, Mac: `rsync -a`).")
    L.append("4. Nếu đổi chỗ để thư mục, vào **Kho tư liệu** chọn lại hoặc để Studio tự tìm.\n")
    return "\n".join(L) + "\n"


CLAUDE_MD = """# Workspace làm video quảng cáo (HV Studio)

Đọc `WORKSPACE-MAP.md` trước: nó mô tả thư mục, các sản phẩm (tư liệu TÁCH RIÊNG), cách chạy trên Windows/Mac.

- Không đưa clip của sản phẩm này vào video sản phẩm kia.
- Mã nguồn: `PROJECTS/clone-studio` (Python, giao diện web cổng 8780). Dữ liệu: `PROJECTS/clone-studio/data`.
- Đường dẫn trong dự án luôn tương đối với thư mục này; không ghi đường dẫn tuyệt đối của ổ/máy cụ thể.
- Khi được nhờ sửa/edit tool: làm trong `PROJECTS/clone-studio`, đọc `PROJECTS/clone-studio/CLAUDE.md` (bản đồ file, cách chạy, test, quy tắc) rồi làm luôn, không hỏi lại.
- Mở tool để dùng: bấm đúp `MO-CLONE-STUDIO-WINDOWS.bat` (Windows) hoặc `MO-CLONE-STUDIO-MAC.command` (Mac).
"""


# bản cũ từng tự ghi các đoạn mở đầu này vào kho của người dùng; agent_kit gỡ chúng đi
_TEN_CU = CLAUDE_MD.replace("(HV Studio)", "(Clone Studio)")   # trước khi app đổi tên
OLD_CLAUDE_MDS = (_TEN_CU, _TEN_CU.replace("các sản phẩm (tư liệu TÁCH RIÊNG)", "hai sản phẩm (Fordyce / Kelo Scar, tư liệu TÁCH RIÊNG)"))


def write(root, products=None):
    root = Path(root)
    m = scan(root, products)
    (root / "WORKSPACE.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    (root / "WORKSPACE-MAP.md").write_text(markdown(m), encoding="utf-8")
    # nội dung này chỉ đúng cho kho có mã nguồn bên trong; máy dùng bản cài được agent_kit.py ghi bảng chỉ đường riêng
    if not (root / "CLAUDE.md").exists() and (root / "PROJECTS" / "clone-studio").is_dir():
        (root / "CLAUDE.md").write_text(CLAUDE_MD, encoding="utf-8")
    return m


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
    result = write(target)
    print("OK", target, {pid: (p["videos"], p["images"]) for pid, p in result["products"].items()})
