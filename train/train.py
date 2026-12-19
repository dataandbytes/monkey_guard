"""Fine-tune YOLOv8n on the monkey dataset.

Runs on the builder's machine or a free Colab GPU (not on the Pi). After
training, convert the best weights with export_ncnn.py for Pi 5 deployment.

    pip install ultralytics
    python train/train.py --epochs 50 --device 0        # GPU
    python train/train.py --epochs 50 --device cpu       # slow, CPU only
"""
from __future__ import annotations

import argparse
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description="Fine-tune YOLOv8n for MonkeyGuard")
    ap.add_argument("--data", default=str(Path(__file__).with_name("dataset.yaml")))
    ap.add_argument("--model", default="yolov8n.pt", help="base weights to fine-tune")
    ap.add_argument("--epochs", type=int, default=50)
    ap.add_argument("--imgsz", type=int, default=640, help="train resolution")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default=None, help="'0' for GPU, 'cpu' for CPU")
    ap.add_argument("--name", default="monkey_yolov8n", help="run name under runs/detect")
    args = ap.parse_args()

    from ultralytics import YOLO  # heavy import; only needed for training

    model = YOLO(args.model)
    results = model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        name=args.name,
        patience=20,     # early stop if val stops improving
        seed=0,
    )
    best = Path(results.save_dir) / "weights" / "best.pt"
    print("\n[+] Training done.")
    print(f"[+] Best weights: {best}")
    print(f"[+] Next: python train/export_ncnn.py \"{best}\" --imgsz 320")


if __name__ == "__main__":
    main()
