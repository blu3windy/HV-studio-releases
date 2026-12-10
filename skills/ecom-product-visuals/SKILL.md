---
name: ecom-product-visuals
description: Quy trình 0 đồng sản xuất bộ ảnh sản phẩm thương mại (Shopify / Ecom Store) khóa hình học 100% bằng Blender 3D Stage có sẵn trong HV Studio + Muse.ai local, bắt buộc qua Contact Sheet có vạch thước ngang trước khi lên chữ hay đẩy lên store. Dùng khi tạo ảnh sản phẩm, ảnh Hero, Before/After, Action, Install, Diagram cho bất kỳ sản phẩm dropship/ecom nào.
---

# Ecom Product Visuals — 5 Điều Luật Thép (100% Miễn Phí · 0đ)

Skill này khóa kỷ luật sản xuất bộ ảnh sản phẩm eCom đồng nhất từng milimet, **triệt tiêu 100% AI Slop** (lệch móc treo, méo kích thước, sai tỷ lệ cửa, đẻ cửa thứ 2, tự in chữ rác lên gỗ/vỏ hộp).

## Luật 0 — Nguyên tắc 0 đồng & Dùng sẵn Blender 3D Stage của HV Studio
- **TUYỆT ĐỐI KHÔNG** dùng công cụ mất tiền (cấm đụng dịch vụ 3D/AI trả phí ngoài luồng).
- **KHÔNG cài đúp Blender** khi HV Studio đã cài sẵn Blender 4.2 LTS GPU! Luôn kiểm tra trước bằng:
  ```
  GET {{STUDIO_URL}}/api/3d/status
  ```
  - Nếu `ready: true`: gọi thẳng API **`POST {{STUDIO_URL}}/api/3d/render`** (chạy Cycles GPU ngay trên máy — 0đ, tự xuất `.blend`, bộ ảnh sạch và tấm Contact Sheet QA có vạch thước căn!).
  - Nếu cần tùy biến geometry sâu ngoài template sẵn có: dùng đúng binary `blender_path` mà `/api/3d/status` trả về (hoặc nạp model `.glb`/`.gltf`/`.obj`/`.fbx`/`.stl` qua `POST {{STUDIO_URL}}/api/3d/upload`).
  - Trang tương tác trực quan (xoay góc, thả vật phẩm, chọn tỉ lệ `1:1` / `4:5` / `9:16`): `{{STUDIO_URL}}/3d`.

## Luật 1 — Tự đọc Source thật trước (Cấm hỏi lại, cấm đoán mò)
- Trước khi dựng/vẽ bất kỳ tấm nào, **bắt buộc tự kiểm tra đầy đủ ảnh gốc của nhà cung cấp (trang sản phẩm + thư mục dự án)** và mở soi trực tiếp bằng mắt.
- Đo và chốt toàn bộ tỷ lệ thực tế vào file **`product_master_spec.json`**:
  - Kích thước sản phẩm thật (`board_w`, `board_h`, `board_d`, `rim_r`, `bag_h`, hoặc kích thước vật thể tương ứng).
  - Vị trí lắp đặt thực tế so với kiến trúc chuẩn (`door_h: 2.032`, `door_w: 0.80`, `knob_h: 0.914`, `hook_drop`, `hook_spacing`, vị trí đáy túi so với tay nắm cửa, loại móc/ốc vít, tông màu gỗ/chất liệu `wood_dark`, `wood_light`, `wall_color`).
- Truyền nguyên khối `spec` đó vào `POST {{STUDIO_URL}}/api/3d/render` để Blender dựng **khớp 100.0% từng milimet ảnh supplier thật**.

## Luật 2 — Khóa 1 Scene `.blend` duy nhất cho toàn bộ góc máy
- Dùng **`mode: "render_ecom_pack"`** kèm **`aspect: "1:1"`** (hoặc `"4:5"`), **`save_blend: true`**, **`save_src_master: true`** và mảng `props`:
  ```json
  POST {{STUDIO_URL}}/api/3d/render
  {
    "mode": "render_ecom_pack",
    "product": "<product_id>",
    "template": "<template_id hoặc custom_asset_id>",
    "aspect": "1:1",
    "env": "bedroom_door",
    "samples": 48,
    "prefix": "<tên_sản_phẩm>",
    "spec": { "door_h": 2.032, "door_w": 0.80, "knob_h": 0.914, "board_w": 0.457, "board_h": 0.330, "hook_drop": 0.20, "bag_h": 0.72 },
    "props": [
      { "kind": "laundry_basket", "pos": [0.0, 0.34, 0.0] },
      { "kind": "mini_basketball", "pos": [0.34, 0.38, 0.08] }
    ],
    "save_blend": true,
    "save_src_master": true,
    "keep_to_library": true
  }
  ```
- Hệ thống tự dựng **1 căn phòng + 1 cánh cửa duy nhất (tường phẳng, cấm đẻ cửa thứ 2) + 1 model sản phẩm khóa cứng tọa độ** rồi xuất trọn **6 tấm chuẩn thương mại trong cùng 1 lần chạy**:
  1. `01_hero_after.jpg` — Chính diện gọn gàng (After)
  2. `02_before_messy.jpg` — **CÙNG 100% CAMERA với tấm 1**, ẩn sản phẩm + sàn bừa quần áo (khớp thanh kéo Before/After từng pixel!)
  3. `03_action_34.jpg` — Góc nghiêng 3/4 (Start Frame cho cảnh hành động)
  4. `04_zipper_dump.jpg` — Trạng thái mở khóa kéo xả đồ thẳng vào giỏ bên dưới
  5. `05_install_hooks.jpg` — Cận cảnh 2 móc kẹp mép cửa + chất liệu sản phẩm thật
  6. `06_diagram_png.png` — Tách nền trong suốt RGBA PNG sẵn sàng làm ảnh thông số/Diagram

## Luật 3 — Phối hợp Blender Local + Muse.ai Local (0đ)
- **Góc KHÔNG cần người** (`Hero / After`, `Before`, `Diagram PNG`): ưu tiên dùng thẳng ảnh PBR từ Blender (hoặc chỉ tinh chỉnh nhẹ ánh sáng/nhiễu ảnh bằng Muse local nhưng **khóa chặt ảnh gốc 3D**, cấm dịch chuyển cửa/móc/túi và cấm sinh chữ rác).
- **Góc CẦN người / bàn tay thật** (`Action`, `Zipper`, `Install`): nạp đúng ảnh render góc đó từ Blender làm **Base / Start Frame** + ảnh sản phẩm thật vào **Muse.ai local** để chỉ thêm người/bàn tay trên đúng hệ tọa độ 3D gốc (luôn khóa câu `"plain blank unbranded surface, zero printed text, no watermark"`).

## Luật 4 — Cổng QA bắt buộc: Contact Sheet có vạch thước căn ngang
- **CẤM tuyệt đối** tự ý ghép chữ/badge marketing hay đẩy thẳng lên store trước khi qua cổng QA!
- `render_ecom_pack` tự sinh sẵn tấm **`<prefix>_CONTACT_SHEET_QA.jpg`** ghép cả 6 góc cạnh nhau kèm **4 đường thước ngang chiếu trực tiếp từ ma trận camera 3D** (`Mép cửa 80"`, `Đáy bảng`, `Tay nắm 36"`, `Đáy túi`).
- Mở soi ảnh Contact Sheet này và **gửi cho chủ kênh duyệt trước**. Bất kỳ tấm nào lệch móc, lệch chiều dài túi, thừa cửa, sai phụ kiện → chỉnh lại `spec` rồi render lại ngay tại chỗ. **Chỉ khi chủ kênh gõ OK** mới sang bước thêm chữ/infographic và đăng lên store.

## Luật 5 — Lưu thành Kho `src_master/` chuẩn để tái sử dụng lâu dài
- Bật `"save_src_master": true` (hoặc truyền `"master_dir": "<đường_dẫn>"`) để lưu trọn gói vào `src_master/<slug>/`:
  - `<slug>_master.blend` (file gốc 3D mở chỉnh bất cứ lúc nào)
  - `product_master_spec.json` (thông số milimet đã duyệt)
  - `<slug>_CONTACT_SHEET_QA.jpg` (bảng duyệt có thước)
  - Bộ ảnh sạch không chữ dùng chung cho cả Store, Ads, và Video Reels trong HV Studio.

## Luật 6 — Phối hợp Firecrawl MCP & Marketing Skills (khi máy có cài)
- **Trước Luật 1:** Khi có link trang sản phẩm nhà cung cấp hoặc store đối thủ, ưu tiên gọi **`firecrawl` MCP (`firecrawl_scrape`)** để lấy sạch thông số thật, bảng giá Bundle, FAQ & review dạng Markdown.
- **Sau khi chủ kênh duyệt OK Contact Sheet (Luật 4):** Khi bước sang khâu viết chữ infographic lên ảnh hoặc viết copy trang sản phẩm (PDP), thiết kế Bundle/Pricing, Popup/Email → phối hợp thêm **`cro`**, **`copywriting`**, **`copy-editing`**, **`pricing`**, **`offers`**, **`marketing-psychology`**.
