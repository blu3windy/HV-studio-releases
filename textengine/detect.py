"""Buoc 1: do chu tren video (PaddleOCR TextDetection, chay tren GPU).

Chi DOC video, ghi ket qua JSON vao thu muc work. Khong sua file nguon.
Chay RIENG voi buoc inpaint (torch) de tranh xung dot DLL cudnn giua paddle va torch.

Dung:
  python detect.py --out WORKDIR --step 2 video1.mp4 video2.mp4 ...
  python detect.py --out WORKDIR --list danh_sach.txt
"""
import argparse, hashlib, json, os, sys, time

os.environ.setdefault("FLAGS_enable_pir_api", "0")
import torch  # noqa: F401  PHAI import torch truoc paddle (tranh loi nap DLL tren Windows)
import cv2
import numpy as np
import paddle  # noqa: E402
from paddleocr import TextDetection

MODEL_DIR = os.path.join(os.environ["TEXT_ENGINE"], "vsr", "backend", "models", "V5", "ch_det")   # thu muc bo xoa chu (text_erase.py dat)


def key_of(path):
    return hashlib.md5(os.path.abspath(path).lower().encode("utf-8")).hexdigest()[:16]


def poly_to_box(poly):
    p = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
    x0, y0 = p.min(0)
    x1, y1 = p.max(0)
    # goc nghieng cua canh tren (do)
    d = p[1] - p[0]
    ang = float(np.degrees(np.arctan2(d[1], d[0]))) if len(p) >= 2 else 0.0
    return [float(x0), float(y0), float(x1), float(y1), ang]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="*")
    ap.add_argument("--list")
    ap.add_argument("--out", required=True)
    ap.add_argument("--step", type=int, default=2, help="do moi N frame")
    ap.add_argument("--maxside", type=int, default=1280)
    ap.add_argument("--thresh", type=float, default=0.2)
    ap.add_argument("--box-thresh", type=float, default=0.5)
    ap.add_argument("--unclip", type=float, default=1.6)
    ap.add_argument("--scan", action="store_true",
                    help="che do quet nhanh: chi lay ~10 frame deu nhau de biet video co chu hay khong")
    a = ap.parse_args()

    vids = list(a.videos)
    if a.list:
        with open(a.list, encoding="utf-8-sig") as f:
            vids += [l.strip() for l in f if l.strip()]
    os.makedirs(a.out, exist_ok=True)

    det = TextDetection(model_name="PP-OCRv5_server_det", model_dir=MODEL_DIR, device="gpu:0",
                        thresh=a.thresh, box_thresh=a.box_thresh, unclip_ratio=a.unclip,
                        limit_side_len=a.maxside, limit_type="max")

    for vi, vp in enumerate(vids):
        out_json = os.path.join(a.out, key_of(vp) + (".scan.json" if a.scan else ".det.json"))
        if os.path.exists(out_json):
            continue
        t0 = time.time()
        cap = cv2.VideoCapture(vp)
        if not cap.isOpened():
            print(f"[{vi+1}/{len(vids)}] KHONG MO DUOC: {vp}", flush=True)
            continue
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if a.scan:
            want = set(int(x) for x in np.linspace(0, max(n - 1, 0), min(10, max(n, 1))))
        else:
            want = None
        dets = {}

        def run_det(frame, key):
            res = det.predict(frame)
            boxes = []
            for r in res:
                polys = r.get("dt_polys")
                scores = r.get("dt_scores")
                if polys is None:
                    continue
                for k, p in enumerate(polys):
                    b = poly_to_box(p)
                    b.append(float(scores[k]) if scores is not None else 1.0)
                    boxes.append(b)
            dets[str(key)] = boxes

        if want is not None:
            # quet nhanh: nhay toi tung frame can lay (khong giai ma ca video 4K)
            for fi in sorted(want):
                cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
                ok, frame = cap.read()
                if ok:
                    run_det(frame, fi)
            fi = n
        else:
            fi = 0
            while True:
                ok = cap.grab()
                if not ok:
                    break
                if fi % a.step == 0:
                    ok, frame = cap.retrieve()
                    if not ok:
                        break
                    run_det(frame, fi)
                fi += 1
                if fi % 30 == 0:
                    print(f"DO {fi}/{max(n, fi)}", flush=True)   # tien do cho Studio
        cap.release()
        data = dict(video=vp, W=W, H=H, fps=fps, n=fi, step=a.step, dets=dets)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(data, f)
        nb = sum(len(v) for v in dets.values())
        print(f"[{vi+1}/{len(vids)}] {os.path.basename(vp)}  {W}x{H} n={fi} boxes={nb}  {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
