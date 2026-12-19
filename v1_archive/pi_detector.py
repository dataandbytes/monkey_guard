"""
MonkeyGuard — Raspberry Pi vision + deterrent controller
=======================================================
Runs YOLOv8 on USB camera feed, detects monkeys, and sends
pan/tilt/fire commands to Arduino over serial.
"""

import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
import serial
from ultralytics import YOLO

# ---------------------------------------------------------------------------
# Default configuration (overridable via --config JSON file)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "camera_id": 0,
    "frame_width": 640,
    "frame_height": 480,
    "model_path": "yolov8n.pt",
    "confidence_threshold": 0.55,
    "temporal_window": 5,
    "temporal_required": 3,
    "target_class": "monkey",
    "serial_port": "COM3",
    "serial_baud": 115200,
    "cooldown_sec": 3.0,
    "burst_duration_sec": 1.5,
    "servo_pan_min": 0,
    "servo_pan_max": 180,
    "servo_tilt_min": 30,
    "servo_tilt_max": 150,
    "cannon_home_pan": 90,
    "cannon_home_tilt": 90,
    "show_preview": False,
}

CLASS_NAME_MAP = {
    0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 4: "airplane",
    5: "bus", 6: "train", 7: "truck", 8: "boat", 9: "traffic light",
    10: "fire hydrant", 11: "stop sign", 12: "parking meter", 13: "bench",
    14: "bird", 15: "cat", 16: "dog", 17: "horse", 18: "sheep", 19: "cow",
    20: "elephant", 21: "bear", 22: "zebra", 23: "giraffe", 24: "backpack",
    25: "umbrella", 26: "handbag", 27: "tie", 28: "suitcase", 29: "frisbee",
    30: "skis", 31: "snowboard", 32: "sports ball", 33: "kite",
    34: "baseball bat", 35: "baseball glove", 36: "skateboard",
    37: "surfboard", 38: "tennis racket", 39: "bottle", 40: "wine glass",
    41: "cup", 42: "fork", 43: "knife", 44: "spoon", 45: "bowl",
    46: "banana", 47: "apple", 48: "sandwich", 49: "orange", 50: "broccoli",
    51: "carrot", 52: "hot dog", 53: "pizza", 54: "donut", 55: "cake",
    56: "chair", 57: "couch", 58: "potted plant", 59: "bed",
    60: "dining table", 61: "toilet", 62: "tv", 63: "laptop", 64: "mouse",
    65: "remote", 66: "keyboard", 67: "cell phone", 68: "microwave",
    69: "oven", 70: "toaster", 71: "sink", 72: "refrigerator",
    73: "book", 74: "clock", 75: "vase", 76: "scissors", 77: "teddy bear",
    78: "hair drier", 79: "toothbrush",
}


def load_config(path=None):
    if path and Path(path).exists():
        with open(path) as f:
            return {**DEFAULT_CONFIG, **json.load(f)}
    return dict(DEFAULT_CONFIG)


def map_coord_to_servo(x, y, fw, fh, cfg):
    """Map bounding-box centre to pan/tilt angles (0-180)."""
    pan = cfg["servo_pan_min"] + (x / fw) * (cfg["servo_pan_max"] - cfg["servo_pan_min"])
    tilt = cfg["servo_tilt_min"] + (1.0 - y / fh) * (cfg["servo_tilt_max"] - cfg["servo_tilt_min"])
    return int(round(pan)), int(round(tilt))


def send_command(ser, cmd):
    if ser and ser.is_open:
        ser.write(f"{cmd}\n".encode())


def main():
    parser = argparse.ArgumentParser(description="MonkeyGuard detector")
    parser.add_argument("--config", help="Path to JSON config file")
    args = parser.parse_args()
    cfg = load_config(args.config)

    target_id = None
    for cid, name in CLASS_NAME_MAP.items():
        if name == cfg["target_class"]:
            target_id = cid
            break
    if target_id is None:
        print(f"Class '{cfg['target_class']}' not found in COCO map")
        sys.exit(1)

    print(f"[+] Loading model {cfg['model_path']} ...")
    model = YOLO(cfg["model_path"])

    print(f"[+] Opening camera {cfg['camera_id']} ...")
    cap = cv2.VideoCapture(cfg["camera_id"])
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg["frame_width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg["frame_height"])

    ser = None
    try:
        ser = serial.Serial(cfg["serial_port"], cfg["serial_baud"], timeout=0.1)
        print(f"[+] Serial connected on {cfg['serial_port']}")
    except Exception as e:
        print(f"[!] Serial not available: {e} — running in dry-run mode")

    detection_history = deque(maxlen=cfg["temporal_window"])
    last_fire_time = 0.0
    water_on = False

    print("[+] Monitoring for monkeys ...")

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("[!] Camera read failed")
                time.sleep(0.5)
                continue

            fh, fw = frame.shape[:2]
            results = model(frame, verbose=False)[0]
            monkey_detected = False
            best_box = None
            best_conf = 0.0

            for box in results.boxes:
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                if cls_id == target_id and conf >= cfg["confidence_threshold"]:
                    if conf > best_conf:
                        best_conf = conf
                        best_box = box.xyxy[0].tolist()
                    monkey_detected = True

            detection_history.append(monkey_detected)
            triggers = sum(detection_history)
            confirmed = triggers >= cfg["temporal_required"]

            now = time.time()

            if confirmed and best_box and (now - last_fire_time) > cfg["cooldown_sec"]:
                x1, y1, x2, y2 = best_box
                cx = (x1 + x2) / 2.0
                cy = (y1 + y2) / 2.0
                pan, tilt = map_coord_to_servo(cx, cy, fw, fh, cfg)

                send_command(ser, f"T{pan},{tilt}")
                time.sleep(0.05)
                send_command(ser, "F")
                last_fire_time = now
                water_on = True
                print(f"[!] FIRE pan={pan} tilt={tilt} conf={best_conf:.2f}")
            elif not confirmed and water_on and (now - last_fire_time) > cfg["burst_duration_sec"]:
                send_command(ser, "S")
                send_command(ser, "H")
                water_on = False
                print("[.] Stop — no monkey")

            if cfg["show_preview"]:
                for box in results.boxes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    cls_id = int(box.cls[0])
                    conf = box.conf[0]
                    label = f"{CLASS_NAME_MAP.get(cls_id, '?')} {conf:.2f}"
                    color = (0, 255, 0) if cls_id == target_id else (0, 0, 255)
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    cv2.putText(frame, label, (x1, y1 - 6),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
                cv2.imshow("MonkeyGuard", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

    except KeyboardInterrupt:
        print("\n[+] Shutting down ...")
    finally:
        send_command(ser, "S")
        send_command(ser, "H")
        cap.release()
        cv2.destroyAllWindows()
        if ser and ser.is_open:
            ser.close()


if __name__ == "__main__":
    main()
