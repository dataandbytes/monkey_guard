"""Verify a real detector on images or video and print detections + FPS.

Run on your dev machine to check a downloaded/trained model works, or on the Pi 5
to measure real inference FPS (the number that decides whether an accelerator is
ever needed).

    python scripts/smoke_detect.py --model models/monkey_ncnn_model --source dataset/test/images --limit 100
    python scripts/smoke_detect.py --model runs/detect/monkey_yolov8n/weights/best.pt --source clip.mp4
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# make the monkeyguard package importable when run from repo root or elsewhere
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monkeyguard.camera import Frame          # noqa: E402
from monkeyguard.detector import UltralyticsDetector  # noqa: E402

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
VID_EXT = {".mp4", ".avi", ".mov", ".mkv"}


def iter_images(folder: Path, limit: int):
    import cv2
    files = [p for p in sorted(folder.iterdir()) if p.suffix.lower() in IMG_EXT]
    if limit:
        files = files[:limit]
    for i, p in enumerate(files):
        data = cv2.imread(str(p))
        if data is None:
            continue
        h, w = data.shape[:2]
        yield Frame(i, 0.0, w, h, data)


def iter_video(path: Path, limit: int):
    import cv2
    cap = cv2.VideoCapture(str(path))
    i = 0
    while True:
        ok, data = cap.read()
        if not ok or (limit and i >= limit):
            break
        h, w = data.shape[:2]
        yield Frame(i, 0.0, w, h, data)
        i += 1
    cap.release()


def main():
    ap = argparse.ArgumentParser(description="Detector smoke test + FPS")
    ap.add_argument("--model", required=True, help="best.pt, .onnx, or *_ncnn_model dir")
    ap.add_argument("--source", required=True, help="image folder or video file")
    ap.add_argument("--imgsz", type=int, default=320)
    ap.add_argument("--conf", type=float, default=0.5)
    ap.add_argument("--limit", type=int, default=100, help="max frames (0 = all)")
    args = ap.parse_args()

    det = UltralyticsDetector(args.model, args.imgsz)
    print(f"[+] model classes: {list(det.class_names)}")

    src = Path(args.source)
    if src.is_dir():
        frames = iter_images(src, args.limit)
    elif src.suffix.lower() in VID_EXT:
        frames = iter_video(src, args.limit)
    else:
        raise SystemExit(f"unsupported source: {src}")

    n = 0
    hits = 0
    t0 = time.perf_counter()
    for frame in frames:
        dets = [d for d in det.detect(frame) if d.confidence >= args.conf]
        n += 1
        if any(d.class_name.lower() == "monkey" for d in dets):
            hits += 1
    dt = time.perf_counter() - t0

    if n == 0:
        raise SystemExit("no frames read from source")
    print(f"[+] frames: {n}")
    print(f"[+] frames with a monkey (conf>={args.conf}): {hits} ({100*hits/n:.1f}%)")
    print(f"[+] speed: {n/dt:.1f} FPS  ({1000*dt/n:.1f} ms/frame) at imgsz={args.imgsz}")


if __name__ == "__main__":
    main()
