# MonkeyGuard

Vision-guided water cannon to deter monkeys from crops. ~$120 all-in.

## Bill of Materials

| Item | Est. Cost | Notes |
|------|-----------|-------|
| Raspberry Pi 5 (or 4/3B+) | $60 | Pi Zero 2 works too (~3 FPS) |
| USB camera (720p, wide-angle) | $20 | Logitech C270 or similar |
| Arduino Nano / Uno | $5 | Clone is fine |
| MG996R servo (pan) | $8 | Metal gear, strong enough for nozzle |
| SG90 servo (tilt) | $4 | Or second MG996R |
| 12V diaphragm pump (60-80 PSI) | $15 | For water jet range |
| 12V normally-closed solenoid valve | $8 | 1/2" or 3/4" |
| 2-channel relay module | $5 | For pump + valve |
| 12V 5A power supply | $10 | |
| PVC pipe + fittings + nozzle | $10 | Make a simple turret |
| Water bucket/barrel | $5 | 20L+ |
| USB speaker (optional) | $8 | For sound deterrent |
| Jumper wires + breadboard | $5 | |
| **Total** | **~$120-150** | |

## System Architecture

```
┌──────────────┐    USB     ┌─────────────┐    serial    ┌──────────────────┐
│  USB Camera  │◄──────────►│  Raspberry  │◄────────────►│     Arduino      │
│  (720p)      │            │  Pi 5       │  115200 baud  │                  │
└──────────────┘            │             │              │  ┌──► Servo pan   │
                            │  YOLOv8n    │              │  ├──► Servo tilt  │
                            │  detects    │              │  ├──► Pump relay  │
                            │  monkey →   │              │  ├──► Valve relay │
                            │  compute    │              │  └──► Alarm/buzzer│
                            │  aim coords │              └──────────────────┘
                            └─────────────┘
```

## Wiring

```
Arduino Nano:
  D9  ──► Servo Pan (PWM orange wire)
  D10 ──► Servo Tilt (PWM orange wire)
  D6  ──► Relay CH1 (IN1) ──► DC Pump (+)
  D7  ──► Relay CH2 (IN2) ──► Solenoid Valve (+)
  D8  ──► Buzzer (+) (optional)
  5V  ──► Servo VCC (red) + Relay VCC
  GND ──► Servo GND (brown) + Relay GND + Pump/Valve common GND

Raspberry Pi → Arduino over USB cable.

Relay wiring (12V side):
  COM1 ──► 12V(+) ──► Pump(+)
  NO1  ──► Pump(+)
  Pump(-) ──► 12V GND

  COM2 ──► 12V(+) ──► Valve(+)
  NO2  ──► Valve(+)
  Valve(-) ──► 12V GND

Water circuit:
  Bucket ──► Pump ──► Solenoid Valve ──► PVC Nozzle (on servo turret)
```

## Mechanical Build (Turret)

```
          ┌────────────┐
          │  PVC Nozzle │
          └─────┬──────┘
                │  (tilt axis)
            ┌───┴───┐
            │ SG90  │  ← tilt servo
            └───┬───┘
                │  (pan axis)
            ┌───┴───┐
            │MG996R │  ← pan servo (base)
            └───┬───┘
                │
           ┌────┴────┐
           │  Base   │  (wood/plastic plate)
           └─────────┘
```

Mount nozzle directly on tilt servo horn, tilt servo on pan servo horn.
Use a stiff hose from the solenoid to the nozzle (not the pump directly — the solenoid lets you burst-fire without running the pump continuously).

## Setup Steps

### 1. Arduino
- Open `arduino_control/arduino_control.ino` in Arduino IDE
- Upload to Arduino Nano/Uno
- Open Serial Monitor (115200 baud) — should see "OK"

### 2. Raspberry Pi
```bash
# Install dependencies
sudo apt update
sudo apt install python3-pip python3-opencv
pip3 install -r requirements.txt

# First run uses COCO pre-trained model (detects monkeys out of the box)
python3 pi_detector.py
```

### 3. Calibration
```bash
python3 calibrate.py
```
Aim the water jet at centre / top-left / bottom-right of the camera view and enter the servo angles. Copy the results into `config.json`.

### 4. Auto-start (optional)
```bash
# Add to /etc/rc.local or use systemd
# /home/pi/monkey_guard/run.sh
#!/bin/bash
cd /home/pi/monkey_guard
python3 pi_detector.py --config config.json
```

## Custom Training (for better accuracy)

If monkeys look very different in your region, fine-tune YOLOv8 on local images:

```python
from ultralytics import YOLO
model = YOLO("yolov8n.pt")
model.train(data="dataset.yaml", epochs=50, imgsz=640)
model.export(format="onnx")  # optional: smaller & faster
```

Collect ~200 images of local monkeys from phone/camera at different times of day. Use [Roboflow](https://roboflow.com) to label them for free.

## Configuration Reference

| Key | Default | Description |
|-----|---------|-------------|
| `camera_id` | 0 | /dev/video0 on Linux |
| `frame_width` | 640 | Lower = faster inference |
| `frame_height` | 480 | |
| `model_path` | yolov8n.pt | Pre-trained or custom model |
| `confidence_threshold` | 0.55 | Lower catches more, more false positives |
| `temporal_window` | 5 | Frames to look back |
| `temporal_required` | 3 | Detections needed out of window |
| `target_class` | monkey | COCO class name |
| `serial_port` | /dev/ttyACM0 | Linux; COM3 on Windows |
| `serial_baud` | 115200 | Match Arduino |
| `cooldown_sec` | 3.0 | Min seconds between water bursts |
| `burst_duration_sec` | 1.5 | Water stays on after last detection |
| `servo_pan_min/max` | 0/180 | Clamp range (from calibration) |
| `servo_tilt_min/max` | 30/150 | Clamp range |
| `cannon_home_pan/tilt` | 90/90 | Rest position |
| `show_preview` | false | Display OpenCV window (set to true for testing) |

## Tuning Tips

- **False positives**: increase `confidence_threshold` or `temporal_required`
- **Missed detections**: decrease `confidence_threshold`, add more training data
- **Water wastage**: increase `temporal_required` and `cooldown_sec`
- **Speed**: reduce `frame_width` to 320 for 2x inference speed on Pi Zero
- **Night ops**: use an IR camera or add an IR illuminator
