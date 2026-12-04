"""Validate the shared ad-analysis schema and render its one canonical report."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]


def validate(data):
    schema = json.loads((ROOT / "references/analysis-schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(data)
    vocabulary = json.loads((ROOT / "references/taxonomy.json").read_text(encoding="utf-8"))
    for group, value in (("pain_point", data["pain_point"]["key"]), ("angle", data["angle"]["key"]),
                         ("format", data["execution"]["format"])):
        if value not in vocabulary[group]:
            raise ValueError("Key không thuộc taxonomy: " + group + "/" + value)
    evidence = data["evidence"]
    ids = {item["id"] for item in evidence}
    if len(ids) != len(evidence):
        raise ValueError("ID bằng chứng bị trùng.")
    duration = data["source"]["duration_s"]
    if data["source"]["coverage"] == "metadata_only" and data["source"]["audio_reviewed"]:
        raise ValueError("Chỉ có metadata không được đánh dấu đã nghe audio.")
    if data["source"]["coverage"] == "metadata_only" and any(item["kind"] != "metadata" for item in evidence):
        raise ValueError("Chỉ đọc metadata thì chưa có bằng chứng quan sát hình/âm thanh trong video.")
    if not data["source"]["audio_reviewed"] and any(item["basis"] == "observed" for item in (data["hook"]["audio"], data["execution"]["sound"])):
        raise ValueError("Chưa nghe audio thì không được kết luận đã quan sát âm thanh.")
    if (data["hook"]["spoken_quote"] or data["hook"]["onscreen_quote"]) and not data["hook"]["evidence_ids"]:
        raise ValueError("Câu trích nguyên văn của hook cần tham chiếu bằng chứng.")
    if any(not block["evidence_ids"] for block in data["structure"]):
        raise ValueError("Chặng thuyết phục cần bằng chứng, không chỉ gắn nhãn theo công thức.")
    if duration is not None and any(item["kind"] != "metadata" and item["start_s"] is None for item in evidence):
        raise ValueError("Bằng chứng trong video cần mốc giây để đối chiếu.")
    for item in evidence + data["structure"]:
        start, end = item["start_s"], item["end_s"]
        if (start is None) != (end is None) or (start is not None and (end < start or duration is not None and end > duration)):
            raise ValueError("Mốc thời gian không khớp nguồn.")
    def walk(value):
        if isinstance(value, dict):
            if "evidence_ids" in value and not set(value["evidence_ids"]) <= ids:
                raise ValueError("Nhận xét tham chiếu bằng chứng không tồn tại.")
            if "basis" in value:
                if value["basis"] != "unknown" and (not value["evidence_ids"] or not value["text"]):
                    raise ValueError("Nhận xét observed/inferred cần nội dung và bằng chứng.")
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    walk(data)
    if data["effectiveness_hypothesis"]["basis"] == "observed":
        raise ValueError("Giả thuyết hiệu quả không phải kết quả đã xác thực.")
    if data["test_plan"]["status"] == "ready":
        plan = data["test_plan"]
        if not plan["hypothesis"] or not plan["variable"] or len(plan["variants"]) < 2 or not plan["keep_constant"]:
            raise ValueError("Kế hoạch ready cần giả thuyết, một biến so sánh, >=2 bản và các biến giữ nguyên.")
        if data["adaptation"]["fit"] == "unknown" or not data["adaptation"]["target_product"]:
            raise ValueError("Chưa biết sản phẩm áp dụng thì chưa sẵn sàng test.")
    return data


def render(data):
    lines = []
    vocabulary = json.loads((ROOT / "references/taxonomy.json").read_text(encoding="utf-8"))
    def line(text=""):
        lines.append(str(text))
    def finding(label, item):
        basis = {"observed": "quan sát", "inferred": "diễn giải", "unknown": "chưa đủ dữ liệu"}[item["basis"]]
        refs = ", ".join(item["evidence_ids"])
        line("- **" + label + "**: " + (item["text"] or "Chưa biết") + " (" + basis + ("; " + refs if refs else "") + ")")
    def bullets(label, values):
        line("- **" + label + "**: " + ("; ".join(values) if values else "Chưa xác định"))
    source = data["source"]
    def span(item):
        return "chưa có mốc giây" if item["start_s"] is None else str(item["start_s"]) + "–" + str(item["end_s"]) + " s"
    line("# Phân tích quảng cáo · " + source["id"])
    line("\n## 1. Tổng quan\n")
    line(data["summary"])
    coverage = {"full": "toàn bộ", "partial": "một phần", "metadata_only": "chỉ metadata"}[source["coverage"]]
    line("\nNguồn: " + source["kind"] + " · Phạm vi: " + coverage + " · Đã nghe audio: " + ("có" if source["audio_reviewed"] else "chưa"))
    duration = "chưa biết" if source["duration_s"] is None else str(source["duration_s"]) + " s"
    line("SHA-256: " + (source["media_sha256"] or "chưa có") + " · Thời lượng: " + duration)
    line("\n## 2. Khách hàng & pain point\n")
    finding("Khách hàng được gợi ý", data["audience"])
    finding("Pain point", data["pain_point"])
    line("\n## 3. Angle & hook\n")
    finding("Angle", data["angle"])
    line("- **Lời mở đầu nguyên văn**: " + (data["hook"]["spoken_quote"] or "Chưa có"))
    line("- **Chữ mở đầu nguyên văn**: " + (data["hook"]["onscreen_quote"] or "Chưa có"))
    for key, label in (("visual", "Hình mở đầu"), ("audio", "Âm thanh mở đầu"), ("reason_to_watch", "Lý do xem tiếp")):
        finding(label, data["hook"][key])
    line("\n## 4. Cấu trúc thuyết phục\n")
    for block in data["structure"]:
        line("- " + span(block) + " · **" + block["role"] + "**: " + block["description"] + " [" + ", ".join(block["evidence_ids"]) + "]")
    for key, label in (("promise", "Lời hứa"), ("mechanism", "Cơ chế được quảng cáo nêu"), ("proof", "Bằng chứng được trình bày"),
                       ("objections", "Phản đối được xử lý"), ("offer", "Offer"), ("cta", "CTA")):
        finding(label, data["persuasion"][key])
    line("\n## 5. Cách thể hiện\n")
    line("Format: " + vocabulary["format"][data["execution"]["format"]])
    for key, label in (("visual", "Hình ảnh"), ("editing", "Nhịp dựng"), ("text", "Chữ"), ("sound", "Giọng & âm thanh")):
        finding(label, data["execution"][key])
    line("\n## 6. Khả năng áp dụng\n")
    adaptation = data["adaptation"]
    fit = {"relevant": "phù hợp", "partial": "phù hợp một phần", "not_relevant": "không phù hợp", "unknown": "chưa xác định"}[adaptation["fit"]]
    line("Sản phẩm: " + (adaptation["target_product"] or "chưa cung cấp") + " · Độ phù hợp: " + fit)
    for key, label in (("reuse", "Có thể học"), ("change", "Cần thay"), ("needs_verification", "Cần xác minh")):
        bullets(label, adaptation[key])
    line("\n## 7. Giả thuyết hiệu quả & kế hoạch test\n")
    finding("Giả thuyết hiệu quả", data["effectiveness_hypothesis"])
    plan = data["test_plan"]
    line("Trạng thái: " + ("đủ đầu vào để đề xuất test" if plan["status"] == "ready" else "cần bổ sung đầu vào"))
    for key, label in (("hypothesis", "Giả thuyết test"), ("variable", "Biến cần so sánh"), ("primary_metric", "Chỉ số cần theo dõi")):
        line("- **" + label + "**: " + (plan[key] or "Chưa xác định"))
    for key, label in (("variants", "Các phiên bản"), ("keep_constant", "Giữ nguyên"), ("missing_inputs", "Đầu vào còn thiếu")):
        bullets(label, plan[key])
    line("\n## 8. Catalog & bằng chứng\n")
    line("Nhóm: `" + data["pain_point"]["key"] + "/" + data["angle"]["key"] + "/" + data["execution"]["format"] + "`")
    bullets("Điều chưa biết", data["unknowns"])
    for item in data["evidence"]:
        line("- **" + item["id"] + "** · " + item["kind"] + " · " + span(item) + ": " + item["description"])
        if item["quote"]:
            line("  - Nguyên văn: " + item["quote"])
    return "\n".join(lines) + "\n"


def save(input_path, out_dir):
    data = validate(json.loads(Path(input_path).read_text(encoding="utf-8-sig")))
    stem = data["source"]["kind"] + "_" + re.sub(r"[^A-Za-z0-9_-]", "_", data["source"]["id"])
    output = Path(out_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for suffix, text in ((".json", json.dumps(data, ensure_ascii=False, indent=2) + "\n"), (".md", render(data))):
        destination = output / (stem + suffix)
        if destination.exists():
            shutil.copy2(destination, destination.with_suffix(".previous" + suffix))
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output, delete=False) as stream:
            stream.write(text)
            temporary = Path(stream.name)
        try:
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        results.append(str(destination))
    return results


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis")
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(save(args.analysis, args.out_dir), ensure_ascii=False))
    except Exception as error:
        parser.exit(1, "Analysis: " + str(error) + "\n")
