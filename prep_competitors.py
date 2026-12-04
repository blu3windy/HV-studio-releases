"""Build data/competitors.json: per video -> slots (from cut detection) with OCR text, guessed type, overlapping voice lines."""
import json
import os
import re

import cv2
from rapidocr_onnxruntime import RapidOCR

from studio_paths import REFERENCE, ref_video

HERE = os.path.dirname(os.path.abspath(__file__))
SPY = os.fspath(REFERENCE)
DATA = os.path.join(HERE, "data")
CT = os.path.join(DATA, "ctumbs")
os.makedirs(CT, exist_ok=True)

cuts = json.load(open(os.path.join(SPY, "analysis", "cuts.json"), encoding="utf-8"))
trs = json.load(open(os.path.join(SPY, "analysis", "transcripts.json"), encoding="utf-8"))
rank = {}
try:
    import openpyxl
    ws = openpyxl.load_workbook(os.path.join(SPY, "belani_adlibrary.xlsx"))["Phân tích video"]
    for r in ws.iter_rows(min_row=2, values_only=True):
        rank[str(r[1])] = {"rank": r[0], "start": r[2], "dest": r[6], "voice": r[7], "learn": r[13]}
except Exception as e:  # noqa
    print("rank sheet", e)

ocr = RapidOCR()

KW = [
    ("cert", r"FDA|GMP|CERTIF|EST[ÁA]NDAR|REGISTR"),
    ("factory", r"MODERN PRODUCT|MANUFACTUR|FABRIC"),
    ("collage", r"EXPERTOS|CUSTOMERS|CONF[IÍ]AN|DISTANCIAS"),
    ("doctor", r"HIGHLY|PEDIDO|CONS[IÍ]GU|BUY|AMAZON|TIKTOK|RECOMMEND|HAZ TU"),
    ("ingredient", r"VITAMIN|KARIT|GIRASOL|SUNFLOWER|SHEA|LOTO|MANTECA|ACEITE|VITAMINA"),
    ("3d", r"PENETRATION|GL[ÁA]NDULA|NELUPUR|GENETIC|HORMON|SEBACE|ACCI[ÓO]N"),
    ("beforeafter", r"BEFORE|AFTER|ANTES|DESPU|DAY ?\d|D[ÍI]A ?\d|SEMANAS|WEEKS|DAYS|7 D"),
]


def guess(txt, i, n):
    u = txt.upper()
    for t, rx in KW:
        if re.search(rx, u):
            return t
    if i == 0:
        return "macro"
    return ""


def read_text(fr):
    res, _ = ocr(cv2.resize(fr, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
    out = []
    for box, t, conf in (res or []):
        ys = [p[1] for p in box]
        h = (max(ys) - min(ys)) / 2
        if re.search(r"efectividad|effectiveness|please note|constitucion|constituci[oó]n", t, re.I):
            continue
        if float(conf) >= 0.7 and h >= 14 and len(t.strip()) >= 2:
            out.append((min(ys), t.strip()))
    out.sort()
    return " / ".join(t for _, t in out)


res = {}
for vid in sorted(cuts, key=lambda v: rank.get(v, {}).get("rank", 99)):
    f = os.fspath(ref_video(SPY, vid))
    dur = cuts[vid]["dur"]
    bounds = [0.0] + [c for c in cuts[vid]["cuts"] if 0.3 < c < dur - 0.3] + [dur]
    # merge tiny shots
    merged = [bounds[0]]
    for b in bounds[1:]:
        if b - merged[-1] < 0.8 and b != dur:
            continue
        merged.append(b)
    if len(merged) > 1 and merged[-1] - merged[-2] < 0.6:
        merged.pop(-2)
    cap = cv2.VideoCapture(f)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    slots = []
    for i in range(len(merged) - 1):
        a, b = merged[i], merged[i + 1]
        texts = []
        for k, frac in enumerate((0.3, 0.75)):
            t = a + (b - a) * frac
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ok, fr = cap.read()
            if not ok:
                continue
            if k == 0:
                cv2.imwrite(os.path.join(CT, f"{vid}_{i}.jpg"), cv2.resize(fr, (120, 213)), [cv2.IMWRITE_JPEG_QUALITY, 70])
            tx = read_text(fr)
            if tx and tx not in texts:
                texts.append(tx)
        txt = " | ".join(texts)
        slots.append({"i": i, "a": round(a, 2), "b": round(b, 2), "text": txt, "type": guess(txt, i, len(merged) - 1)})
    cap.release()
    lines = [{"a": s["s"], "b": s["e"], "text": s["t"]} for s in trs.get(vid, {}).get("segs", [])]
    info = rank.get(vid, {})
    res[vid] = {"id": vid, "dur": dur, "slots": slots, "lines": lines, "lang": trs.get(vid, {}).get("lang"),
                "rank": info.get("rank"), "start": info.get("start"), "dest": info.get("dest"), "voice": info.get("voice"), "learn": info.get("learn")}
    print(vid, len(slots), "slots", flush=True)

json.dump(res, open(os.path.join(DATA, "competitors.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE")
