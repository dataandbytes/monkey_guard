"""Export trained YOLO weights to NCNN for the Pi 5 (and optionally ONNX).

    python train/export_ncnn.py runs/detect/monkey_yolov8n/weights/best.pt --imgsz 320

Produces models/monkey_ncnn_model/ -- point config.json's model_path at that
folder and set model_backend to "ncnn".
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description="Export YOLO weights to NCNN/ONNX")
    ap.add_argument("weights", help="path to trained best.pt")
    ap.add_argument("--imgsz", type=int, default=320, help="inference size for the Pi")
    ap.add_argument("--onnx", action="store_true", help="also export ONNX")
    ap.add_argument("--out", default="models", help="destination folder")
    args = ap.parse_args()

    from ultralytics import YOLO

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    model = YOLO(args.weights)

    ncnn_src = Path(model.export(format="ncnn", imgsz=args.imgsz))
    ncnn_dst = out / "monkey_ncnn_model"
    if ncnn_dst.exists():
        shutil.rmtree(ncnn_dst)
    shutil.copytree(ncnn_src, ncnn_dst)
    print(f"[+] NCNN model -> {ncnn_dst}")
    print(f'[+] Set in config.json:  "model_path": "{ncnn_dst.as_posix()}", "model_backend": "ncnn"')

    if args.onnx:
        onnx_src = Path(model.export(format="onnx", imgsz=args.imgsz, opset=12))
        onnx_dst = out / "monkey.onnx"
        shutil.copy2(onnx_src, onnx_dst)
        print(f"[+] ONNX model -> {onnx_dst}")


if __name__ == "__main__":
    main()
