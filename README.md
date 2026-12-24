[![ci](https://github.com/dataandbytes/monkey_guard/actions/workflows/ci.yml/badge.svg)](https://github.com/dataandbytes/monkey_guard/actions/workflows/ci.yml)
# 🐒 MonkeyGuard v2

**Low-cost, fully offline Raspberry Pi device that spots monkeys with a YOLO vision model and drives them away with unpredictable sound and light.**

No cloud. No subscription. No water, servos or Arduino. Mount it, point the camera at the plot, power it on.

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Platform](https://img.shields.io/badge/platform-Raspberry%20Pi%205-c51a4a)
![Model](https://img.shields.io/badge/model-YOLOv8n%20%E2%86%92%20NCNN-purple)
![Offline](https://img.shields.io/badge/runs-100%25%20offline-green)
![Tests](https://img.shields.io/badge/tests-12%2F12%20passing-brightgreen)
![Status](https://img.shields.io/badge/status-Phase%202%20done%20%C2%B7%20Pi%20bring--up%20next-orange)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)

---

## Table of contents

1. [Why MonkeyGuard](#why-monkeyguard)
2. [Key features](#key-features)
3. [How it works](#how-it-works)
4. [Project status](#project-status)
5. [Model performance](#model-performance)
6. [Hardware](#hardware)
7. [Repository layout](#repository-layout)
8. [Quick start (no hardware needed)](#quick-start-no-hardware-needed)
9. [Installation](#installation)
10. [Running MonkeyGuard](#running-monkeyguard)
11. [Configuration reference](#configuration-reference)
12. [Decision logic in detail](#decision-logic-in-detail)
13. [Anti-habituation deterrent](#anti-habituation-deterrent)
14. [Sound library](#sound-library)
15. [Data capture and privacy](#data-capture-and-privacy)
16. [Training your own model](#training-your-own-model)
17. [Deploying to a Raspberry Pi 5](#deploying-to-a-raspberry-pi-5)
18. [Use cases](#use-cases)
19. [Testing](#testing)
20. [Troubleshooting and tuning](#troubleshooting-and-tuning)
21. [Known limitations](#known-limitations)
22. [Roadmap](#roadmap)
23. [v1 archive (water cannon)](#v1-archive-water-cannon)
24. [Credits and licenses](#credits-and-licenses)
25. [License](#license)

---

## Why MonkeyGuard

Monkeys raid crops and cost small farmers real income. The usual options don't work well for a low-income farm:

| Option | Problem |
|---|---|
| Guarding the field by hand | Costs labour the farmer cannot spare |
| Commercial deterrents | Expensive; often need mains power, water or ongoing purchases |
| Scarecrows / one fixed sound | Monkeys quickly learn they are harmless (**habituation**) |

MonkeyGuard is designed to be **cheap to build, free to run, maintenance-free, and hard to get used to**. The primary target region is **Nepal**, where the main crop raider is the rhesus macaque (*Macaca mulatta*) and the secondary one is the Hanuman / gray langur (*Semnopithecus* spp.). Both are handled as a single `monkey` class, because the deterrent does not need to tell species apart.

The full product spec is in [PRD.md](PRD.md).

---

## Key features

- **On-device detection.** A YOLOv8n model fine-tuned on 4,631 monkey images and exported to **NCNN** for fast CPU inference on the Pi. ONNX and PyTorch (`.pt`) also work.
- **False-positive filter.** A monkey is only *confirmed* when it appears in at least **N of the last M frames** (default 3 of 5).
- **Escalation.** A brief pass gets a mild sound. A monkey that stays gets the **strong** sound pool at a higher volume.
- **Anti-habituation.** The same clip never plays twice in a row, the clip is picked at random, and the volume varies on every trigger.
- **Sound + light.** Plays audio through a speaker and switches on an LED on a GPIO pin.
- **Person-aware safety.** When a person is detected the deterrent can be `soften`ed (never escalates) or `suppress`ed (stays silent). Needs a model with a `person` class; see [Known limitations](#known-limitations).
- **Self-improving data loop.** Saves the frame and metadata of every deterrent event to a capped local folder, ready for retraining.
- **Fully offline and private.** No network calls; frames and logs never leave the device.
- **Runs anywhere.** The whole pipeline runs in **simulation on any laptop using only the Python standard library**: no camera, model or speaker needed.
- **Pluggable.** Detector, frame source and deterrent all sit behind small interfaces, so you can add a Hailo/Coral backend or a different deterrent without touching the vision code.

---

## How it works

```mermaid
flowchart LR
    CAM["📷 Camera<br/>USB / Pi Cam / video file"] --> GRAB["ThreadedCamera<br/>(always the newest frame)"]
    GRAB --> DET["Detector<br/>YOLOv8n · NCNN @ 320px"]
    DET --> DEC["Decision<br/>N-of-M filter · cooldown ·<br/>escalation · person safety"]
    DEC -->|"deter (level 0/1)"| DETR["SoundLightDeterrent<br/>random clip · no repeat ·<br/>random volume · LED"]
    DEC -->|"clear"| DETR
    DETR --> OUT["🔊 Speaker + 💡 LED"]
    DEC -->|"on deter"| CAP["FrameCapture<br/>JPG + JSON (capped)"]
    DEC --> LOG["Rotating log file"]
```

1. **Capture.** A background thread reads the camera continuously and keeps only the latest frame, so the detector never works on a stale, buffered image.
2. **Detect.** The detector returns a list of `Detection(class_name, confidence, box)`. Class names come **from the model itself**. v1 assumed COCO had a "monkey" class; it doesn't, so v1 could never detect its target.
3. **Decide.** Per frame, the main loop works out two flags, *monkey present* and *person present* (case-insensitive class match, confidence ≥ threshold), and feeds them to a small state machine.
4. **Deter.** On a `deter` action the deterrent picks a clip, sets the LED and logs the event; the frame is saved for later training. On `clear` the LED goes off.

### Module map

| Module | Responsibility |
|---|---|
| [`pi_detector.py`](pi_detector.py) | Entry point and main loop; CLI overrides |
| [`monkeyguard/config.py`](monkeyguard/config.py) | `Config` dataclass, JSON loading, validation with clear errors |
| [`monkeyguard/camera.py`](monkeyguard/camera.py) | `SyntheticSource`, `OpenCVSource` (webcam or video), `ThreadedCamera` |
| [`monkeyguard/detector.py`](monkeyguard/detector.py) | `StubDetector` (scripted scenario) and `UltralyticsDetector` (pt/onnx/ncnn) |
| [`monkeyguard/decision.py`](monkeyguard/decision.py) | Temporal filter, cooldown, escalation, person safety → `Action` |
| [`monkeyguard/deterrent.py`](monkeyguard/deterrent.py) | `Deterrent` interface, `SoundLightDeterrent`, `AudioPlayer`, `Led` |
| [`monkeyguard/events.py`](monkeyguard/events.py) | Rotating log setup, bounded `FrameCapture` |

---

## Project status

| Phase | Scope | Status |
|---|---|---|
| **1. Software skeleton** | Config, threaded camera, detector abstraction, decision state machine, anti-habituation deterrent, logging/capture, unit tests | ✅ Done |
| **2. Real detection** | Fine-tune YOLOv8n, export to NCNN/ONNX, verify end to end with the real model | ✅ Done |
| **3. Deployment hardening** | Pi 5 bring-up and FPS measurement, systemd service, watchdog, status LED, install script, camera reconnect fix, real CC0 sound clips | 🔜 Next (bundle + runbook ready) |
| **4. Custom model loop** | Retrain on frames captured by deployed devices (Nepal-local macaques/langurs) | 📋 Planned |

The current resume point for development is in [handoff.md](handoff.md).

---

## Model performance

Measured on the dev machine (Windows, RTX 4070 Ti SUPER for training, i9-14900KF for CPU inference):

| Metric | Result |
|---|---|
| Training | YOLOv8n, 50 epochs, ~14 min on GPU |
| Validation mAP@50 | **0.90** |
| Validation precision / recall | 0.886 / 0.829 |
| Frames with a monkey detected, unseen test split @ 320 px | **93.9%** (`.pt`) · **96%** (NCNN) |
| NCNN CPU speed @ 320 px | ~95 FPS on the i9 |
| Raspberry Pi 5 FPS | ⏳ To be measured on device ([runbook step 5](docs/PI_BRINGUP.md)) |

A scare deterrent only needs **1–3 FPS**, so the Pi 5 CPU is expected to have plenty of headroom. For that reason the base build has **no Coral/Hailo accelerator** (see PRD §8.3).

Deployable models in this repo:

- `models/monkey_ncnn_model/`: NCNN (default for the Pi)
- `models/monkey.onnx`: ONNX fallback

---

## Hardware

### Bill of materials (Pi 5 build)

| Item | Est. cost | Notes |
|---|---|---|
| Raspberry Pi 5 | $60–80 | Deployment target. Pi 4 / Zero 2 W stay code-compatible for a cheaper tier. |
| microSD card, 16 GB+ | $6 | OS, model, sounds, captured frames |
| Camera: USB webcam (720p, wide angle) or Pi Camera | $10–15 | Wide angle preferred |
| Amplified speaker: PAM8403 amp + speaker, or USB speaker | $3–6 | Louder per dollar than the bare Pi audio out |
| LED + resistor | $1 | Visual deterrent on one GPIO pin |
| 5 V power supply (solar + battery later) | $10–12 | |
| Weatherproof enclosure + mount | $5 | |
| **Total** | **~$95–125** | No consumables. **Recurring cost: $0.** |

### Wiring

```
Camera   ── USB (or CSI ribbon) ──► Raspberry Pi 5
Speaker  ── USB, or 3.5 mm / I2S ─► PAM8403 amp ─► speaker
LED      ── GPIO 17 (BCM, physical pin 11) ─► resistor (e.g. 220–330 Ω) ─► LED ─► GND
```

The LED pin is set by `led_pin` in `config.json`.

---

## Repository layout

```
monkey_guard/
├── pi_detector.py           # entry point / main loop
├── monkeyguard/             # the application package
│   ├── config.py            #   validated JSON config
│   ├── camera.py            #   synthetic / OpenCV sources + threaded grabber
│   ├── detector.py          #   StubDetector + UltralyticsDetector
│   ├── decision.py          #   temporal filter + cooldown + escalation
│   ├── deterrent.py         #   sound + LED with anti-habituation
│   └── events.py            #   logging + bounded frame capture
├── config.json              # DEPLOYMENT config (camera + NCNN model)
├── config.sim.json          # SIMULATION config (synthetic + stub + dry run)
├── models/
│   ├── monkey_ncnn_model/   # trained model, NCNN format (deploy this)
│   └── monkey.onnx          # trained model, ONNX format
├── train/                   # builder-side: dataset.yaml, train.py, export_ncnn.py
├── scripts/
│   ├── smoke_detect.py      # detection rate + FPS check on images/video
│   └── bundle_for_pi.sh     # builds dist/monkeyguard-pi.tar.gz for the Pi
├── dataset/                 # Roboflow metadata only (images not committed, see below)
├── sounds/                  # CC0 clip library: mild/ and strong/ (+ CREDITS.txt)
├── tests/                   # stdlib unittest suite
├── docs/
│   ├── PI_BRINGUP.md        # step-by-step Raspberry Pi 5 runbook
│   └── USE_CASES.md         # detailed use cases
├── v1_archive/              # previous water-cannon version (Pi + Arduino)
├── PRD.md                   # product requirements document
├── handoff.md               # current development resume point
├── requirements.txt         # dev-machine dependencies
└── requirements-pi.txt      # Raspberry Pi runtime dependencies
```

Not committed (see `.gitignore`): `.venv/`, the dataset images, base weights (`yolov8n.pt`), `runs/`, `dist/`, `logs/` and `captures/`.

---

## Quick start (no hardware needed)

The simulation needs **only the Python standard library**: no camera, no model, no speaker.

```bash
git clone https://github.com/dataandbytes/monkey_guard.git
cd monkey_guard

# run a 22-second scripted scenario
python pi_detector.py --config config.sim.json --duration 22

# run the unit tests
python -m unittest discover -s tests -v
```

The scripted scenario (`StubDetector.DEFAULT_SCENARIO`) is:

| Time | Event | Expected behaviour |
|---|---|---|
| 2–5 s | Monkey passes briefly | One mild deterrent, then `CLEAR` |
| 9–20 s | Monkey lingers | Repeated mild deterrents, then escalation to the **strong** pool |
| 13–16 s | Person enters the frame with the monkey | Deterrent **softened** (held at mild) |

Example output (clip names are *virtual* until you add real audio files):

```
MonkeyGuard v2 starting (source=synthetic backend=stub dry_run=True)
using StubDetector (simulation)
DETER level=0 clip=hawk_screech vol=0.74
state=CONFIRMED -> DETER (persistence=0.0s level=0)
state=IDLE -> CLEAR (area clear)
DETER level=0 clip=tin_clatter vol=0.80
DETER level=0 clip=human_shout vol=0.98
state=CONFIRMED -> DETER (person present: softened; persistence=6.0s level=0)
DETER level=1 clip=air_horn vol=0.83
state=CONFIRMED -> DETER (persistence=9.1s level=1)
```

Check that clips never repeat back to back and that the volume varies.

---

## Installation

### Dev machine (Windows / Linux / macOS)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

| Package | Needed for |
|---|---|
| *(none)* | Simulation and unit tests |
| `opencv-python`, `numpy` | Real webcam or video input, saving captured JPGs |
| `ultralytics` | Running the real model, training and export (pulls PyTorch, which is large) |
| `gpiozero` | LED on a Raspberry Pi (installed on Linux only) |

### Raspberry Pi 5 (Raspberry Pi OS Bookworm, 64-bit)

```bash
sudo apt update && sudo apt install -y python3-venv
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-pi.txt     # ultralytics + gpiozero
```

Use the **64-bit (aarch64)** image; the NCNN/PyTorch wheels need it. The full walkthrough (flashing, SSH, copying the bundle, FPS measurement) is in [docs/PI_BRINGUP.md](docs/PI_BRINGUP.md).

> **Behind a TLS-intercepting proxy?** If `pip` fails certificate checks, add `--use-feature=truststore`. A normal home network doesn't need this.

---

## Running MonkeyGuard

```
python pi_detector.py [--config FILE] [--source SRC] [--backend B] [--dry-run] [--duration SEC]
```

| Option | Meaning |
|---|---|
| `--config FILE` | JSON config to load. **Without it, built-in defaults are used, and those defaults are the simulation (`synthetic` + `stub`).** |
| `--source SRC` | Override the input: `synthetic`, `camera`, or a path to a video file |
| `--backend B` | Override `model_backend`: `stub`, `pt`, `onnx`, `ncnn` |
| `--dry-run` | No real audio or LED output; deterrent actions are only logged |
| `--duration SEC` | Stop after SEC seconds (`0` = run forever) |

### Common commands

```bash
# Simulation (stdlib only)
python pi_detector.py --config config.sim.json --duration 22

# Real model on a recorded video, logging only
python pi_detector.py --config config.json --source path/to/monkeys.mp4 --dry-run

# Real model on the webcam, logging only (first test on the Pi)
python pi_detector.py --config config.json --dry-run

# Live: camera + NCNN model + real audio + LED
python pi_detector.py --config config.json
```

> ⚠️ Always pass `--config config.json` for real runs. `python pi_detector.py` on its own runs the **simulation**, because the code defaults are simulation-safe.

Stop with `Ctrl+C`; the LED is switched off and the camera released on exit.

---

## Configuration reference

All settings live in one JSON file. Every key is optional, unknown keys are ignored with a warning, and invalid values stop startup with a clear error list.

| Key | Default (code) | `config.json` | Description |
|---|---|---|---|
| **Input** | | | |
| `source` | `"synthetic"` | `"camera"` | `synthetic`, `camera`, or a video file path |
| `camera_id` | `0` | `0` | OpenCV camera index |
| `frame_width` / `frame_height` | `640` / `480` | `640` / `480` | Requested capture resolution |
| `fps` | `10.0` | – | Frame rate of the synthetic source |
| **Detection** | | | |
| `model_backend` | `"stub"` | `"ncnn"` | `stub`, `pt`, `onnx`, `ncnn`. Any value other than `stub` loads `model_path` through Ultralytics, which picks the format from the file/folder. |
| `model_path` | `"models/monkey.ncnn"` | `"models/monkey_ncnn_model"` | Model file or NCNN folder |
| `infer_size` | `320` | `320` | Inference resolution (lower = faster) |
| `infer_every` | `1` | `1` | Run the detector on every Nth new frame (CPU throttle); results are reused in between |
| `target_classes` | `["monkey"]` | `["monkey"]` | Classes that count as a monkey (case-insensitive) |
| `confidence_threshold` | `0.5` | `0.5` | Minimum confidence for both monkey and person |
| **Decision** | | | |
| `temporal_window` | `5` | `5` | Frames looked back (M) |
| `temporal_required` | `3` | `3` | Monkey frames needed within the window (N) |
| `cooldown_sec` | `3.0` | `3.0` | Minimum seconds between two deterrent triggers |
| `escalate_after_sec` | `6.0` | `6.0` | Seconds of continuous confirmation before switching to the strong pool |
| `clear_after_sec` | `2.0` | `2.0` | Quiet seconds before declaring the area clear |
| **Deterrent** | | | |
| `sounds_dir` | `"sounds"` | `"sounds"` | Folder with `mild/` and `strong/` sub-folders |
| `volume_min` / `volume_max` | `0.6` / `1.0` | `0.6` / `1.0` | Random volume range (strong raises the floor by 0.2) |
| `led_enabled` | `true` | `true` | Use the LED |
| `led_pin` | `17` | `17` | BCM GPIO pin |
| **Safety** | | | |
| `person_safety` | `"soften"` | `"soften"` | `off`, `soften` (never escalate while a person is present), `suppress` (no deterrent while a person is present) |
| **Data capture** | | | |
| `capture_frames` | `true` | `true` | Save a frame + JSON on each deterrent |
| `capture_dir` | `"captures"` | `"captures"` | Where captures go |
| `capture_max_files` | `2000` | `2000` | Oldest records pruned beyond this count |
| **Ops** | | | |
| `log_file` | `"logs/monkeyguard.log"` | same | Rotating log (1 MB × 3 backups) |
| `dry_run` | `false` | `false` | Log deterrent actions instead of playing audio |

Validation rules: `temporal_required ≤ temporal_window`, both ≥ 1; `0 ≤ confidence_threshold ≤ 1`; `0 ≤ volume_min ≤ volume_max ≤ 1`; `infer_every ≥ 1`; `infer_size ≥ 64`.

---

## Decision logic in detail

`Decision.tick(now, monkey_present, person_present)` is called once per processed frame and returns an `Action` (`deter`, `clear` or `none`).

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> SUSPECTED: monkey seen, below N of M
    SUSPECTED --> IDLE: window empty
    SUSPECTED --> CONFIRMED: N of last M frames - DETER
    CONFIRMED --> COOLDOWN: within cooldown_sec
    COOLDOWN --> CONFIRMED: cooldown over - DETER again
    CONFIRMED --> SUSPECTED: drops below N of M
    CONFIRMED --> IDLE: window empty
    COOLDOWN --> IDLE: window empty
    IDLE --> IDLE: quiet for clear_after_sec - CLEAR, LED off
```

- **Temporal filter.** A rolling window of the last `temporal_window` frames. The monkey is confirmed when at least `temporal_required` of them contain one, which removes single-frame false positives.
- **Cooldown.** After any deterrent, no new one fires until `cooldown_sec` has passed.
- **Escalation.** Persistence is measured from the first confirmation. Once it reaches `escalate_after_sec`, the level goes from `0` (mild) to `1` (strong). Persistence resets once the window is completely empty.
- **Clear.** When the window holds no monkey frames and none has been seen for `clear_after_sec`, a single `clear` action switches the LED off.
- **Person safety.** With a person in frame: `soften` forces level 0; `suppress` returns no action; `off` ignores people.

---

## Anti-habituation deterrent

`SoundLightDeterrent.trigger(level)`:

1. Picks the pool: **strong** for level ≥ 1, otherwise **mild** (falls back to whichever pool has clips).
2. Removes the **last clip played** from the choices, so there are no back-to-back repeats.
3. Picks a clip **at random** from what's left.
4. Picks a **random volume** in `[volume_min, volume_max]`; for strong clips the floor is raised by 0.2.
5. Switches the **LED on**, plays the clip, and logs `DETER level=… clip=… vol=…`.

Combined with the cooldown and escalation, this means the stimulus changes on every trigger and the strongest sounds are kept for persistent intruders (the PRD's "novelty budget").

**Playback backends:** Windows `winsound` (WAV), macOS `afplay`, Linux `paplay` → `aplay` → `ffplay` (the first one found is used). The `Deterrent` interface makes it possible to add another escalation layer later (for example, water) without changing the detection or decision code.

---

## Sound library

```
sounds/
├── mild/      # quieter, novel first-response clips (dog bark, hawk, shout, clatter …)
├── strong/    # louder escalation clips (air horn, siren, dog pack, bang …)
└── CREDITS.txt
```

- Short **WAV / MP3 / OGG** clips, **1–4 s**, with normalised loudness. Use WAV if you need playback on Windows or through `aplay`.
- Aim for **6+ mild and 4+ strong** clips so repeats are rare.
- Ship **CC0 / royalty-free clips only** and record each clip's source, author and license in `sounds/CREDITS.txt`. Good sources: freesound.org (CC0 filter), pixabay.com sound effects.
- If both folders are empty, the deterrent uses **virtual** clip names and only logs them, so the logic can still be tested.

---

## Data capture and privacy

On every deterrent event, `FrameCapture` writes:

- `captures/YYYYMMDD-HHMMSS-<frame>.jpg`: the frame (real camera/video only)
- `captures/YYYYMMDD-HHMMSS-<frame>.json`: metadata, for example

```json
{"index": 12, "timestamp": 0.078, "width": 640, "height": 480,
 "detections": [{"class": "monkey", "conf": 0.814, "box": [273.0, 18.2, 519.5, 412.0]},
                {"class": "monkey", "conf": 0.692, "box": [76.1, 148.1, 354.8, 408.0]}]}
```

Storage is capped by `capture_max_files` (oldest records are pruned first). **Nothing is uploaded**: frames and logs stay on the SD card. They are the raw material for the Phase 4 custom fine-tune.

---

## Training your own model

Training runs on the **builder's machine or a free Colab GPU**, never on the Pi. The device only ships the exported model.

### 1. Get the dataset

The images are **not** in this repo. Download **Monkey detection v2** from Roboflow Universe in **YOLOv8** format:
<https://universe.roboflow.com/varun-czscb/monkey-detection-ja3rk/dataset/2> (CC BY 4.0)

| Split | Images |
|---|---|
| train | 3,297 |
| valid | 858 |
| test | 476 |
| **total** | **4,631** (single class) |

Unzip it so you have `dataset/train/images`, `dataset/valid/images` and `dataset/test/images`, then edit the `path:` line in [`train/dataset.yaml`](train/dataset.yaml) to point at your `dataset/` folder (it currently holds the original author's Windows path).

### 2. Fine-tune YOLOv8n

```bash
pip install ultralytics
python train/train.py --epochs 50 --device 0      # GPU ("cpu" works but is slow)
```

Options: `--model` (base weights, default `yolov8n.pt`, downloaded automatically), `--imgsz 640`, `--batch 16`, `--name monkey_yolov8n`. Early stopping (`patience=20`) and `seed=0` are built in. Weights land in `runs/detect/<name>/weights/best.pt`.

### 3. Export for the Pi

```bash
python train/export_ncnn.py runs/detect/monkey_yolov8n/weights/best.pt --imgsz 320 --onnx
```

This writes `models/monkey_ncnn_model/` (and `models/monkey.onnx` with `--onnx`).

### 4. Sanity-check accuracy and speed

```bash
python scripts/smoke_detect.py --model models/monkey_ncnn_model --source dataset/test/images --limit 100
# or on a video
python scripts/smoke_detect.py --model models/monkey_ncnn_model --source clip.mp4
```

Prints the model's classes, the percentage of frames with a monkey, and FPS / ms per frame.

---

## Deploying to a Raspberry Pi 5

1. **Build the bundle** on the dev machine (Git Bash works on Windows):

   ```bash
   bash scripts/bundle_for_pi.sh
   ```

   This produces `dist/monkeyguard-pi.tar.gz` with only what the Pi needs: code, `config.json`, the NCNN model, `sounds/`, the smoke-test script, ~50 sample images for the FPS run, `requirements-pi.txt` and the runbook.

2. **Follow [docs/PI_BRINGUP.md](docs/PI_BRINGUP.md)**: flash Bookworm 64-bit → SSH in → `scp` and extract the bundle → create the venv → **measure real FPS** → dry run → live run.

3. **Measure and record the Pi 5 FPS** with `scripts/smoke_detect.py`; this is the number that confirms no accelerator is needed. Record it in `handoff.md` §6.

4. **Run it** with `python pi_detector.py --config config.json --dry-run` first, then without `--dry-run`.

Auto-start on boot (systemd), the watchdog and the install script are Phase 3 work; see the [Roadmap](#roadmap).

---

## Use cases

| # | Use case | Who | Summary |
|---|---|---|---|
| UC-1 | Scare off a passing monkey | Farmer (device) | A brief visit triggers one mild sound + LED, then the device resets |
| UC-2 | Persistent intruder | Farmer (device) | A monkey that stays escalates to louder, stronger clips that never repeat |
| UC-3 | People working in the field | Farmer, workers | The deterrent softens or stays silent while a person is in view |
| UC-4 | Unattended 24/7 field operation | Farmer | Power on and leave; no refills, no calibration, no internet |
| UC-5 | Train and export the model once | Builder | Fine-tune YOLOv8n on a GPU, export to NCNN, ship to many units |
| UC-6 | Bring up and deploy a Pi 5 | Builder | Bundle → flash → install → FPS check → dry run → live |
| UC-7 | Develop and test with no hardware | Developer | Simulation + unit tests on any laptop |
| UC-8 | Validate on recorded footage | Builder, researcher | Run the real model on a video before going to the field |
| UC-9 | Improve the model from field data | Builder | Use captured frames to fine-tune for local species |
| UC-10 | Tune for a specific site | Builder, farmer | Adjust thresholds, cooldown and volume for false alarms, misses or neighbours |
| UC-11 | Adapt to other wildlife or settings | Developer | Retrain for a different animal, or use in orchards, gardens and campuses |

Each use case is described step by step (actors, preconditions, main and alternate flows, configuration) in **[docs/USE_CASES.md](docs/USE_CASES.md)**.

---

## Testing

```bash
python -m unittest discover -s tests -v
```

12 stdlib-only tests (no third-party packages):

| Area | Tests |
|---|---|
| Config | Defaults valid; rejects bad temporal window, bad volume range, unknown backend |
| Decision | Needs 3 of 5 frames to fire; cooldown blocks a second fire; escalation after persistence; `soften` caps the level; `suppress` blocks the fire; `clear` after the monkey leaves |
| Deterrent | No back-to-back clip repeats over 30 triggers; volume stays in range; escalation uses the strong pool |

The PRD's acceptance checks (T1–T6: simulation smoke test, no-hardware dry run, anti-habituation, reliability, cost, field accuracy) are listed in [PRD.md §15](PRD.md).

---

## Troubleshooting and tuning

| Symptom | Try |
|---|---|
| Too many false alarms | Raise `confidence_threshold` (e.g. 0.6) or `temporal_required` (e.g. 4 of 5) |
| Monkeys missed | Lower `confidence_threshold`, add local training images (UC-9), check camera angle and lighting |
| Too loud for neighbours / livestock | Lower `volume_max`, raise `cooldown_sec`, use gentler `strong/` clips |
| Pi CPU too busy / hot | Set `infer_every` to 2–3, keep `infer_size` at 320, check `vcgencmd measure_temp` |
| `could not open source 0` | Try `camera_id` 1 or 2; `ls /dev/video*`; for a CSI Pi Camera run with `libcamerify python pi_detector.py …` |
| No sound | `aplay -l`; select the USB device in `raspi-config`; make sure clips exist in `sounds/mild` / `sounds/strong` |
| LED doesn't light | `sudo usermod -aG gpio $USER` and log in again; test with `python -c "from gpiozero import LED; LED(17).on()"` |
| NCNN load error | `pip install ncnn`; check that `models/monkey_ncnn_model/` has `model.ncnn.bin`, `model.ncnn.param`, `metadata.yaml` |
| Runs the simulation instead of the camera | You left out `--config config.json` |

More in [docs/PI_BRINGUP.md §8](docs/PI_BRINGUP.md).

---

## Known limitations

- **Person safety needs a `person` class.** The shipped model is single-class (`monkey`), so the soften/suppress rule only takes effect in simulation or with a model that also detects people (for example, train with a `person` class or run a second detector).
- **Volume is chosen but not applied yet.** The random volume is logged, but `AudioPlayer` plays files at system volume; volume control is still to be wired in.
- **Camera reconnect is too eager.** `OpenCVSource` releases and reopens the camera after a *single* failed read; it needs a retry counter (Phase 3).
- **No real sound clips are shipped yet**; virtual clips are used until CC0 files are added.
- **Pi 5 FPS has not been measured on device yet.**
- **Runtime footprint.** `ultralytics` pulls full PyTorch even for NCNN inference. A torch-free `NcnnDetector` using the `ncnn` Python API is a planned optimisation (PRD NFR-3).
- **No auto-start yet.** systemd service, watchdog, status-LED heartbeat and `install.sh` are Phase 3.
- **Night operation** would need an IR camera and illuminator (not in the base build).

---

## Roadmap

- [x] Phase 1: simulation-ready pipeline + tests
- [x] Phase 2: fine-tuned YOLOv8n (mAP@50 0.90), NCNN/ONNX export, verified end to end
- [x] Pi deploy bundle (`scripts/bundle_for_pi.sh`) + bring-up runbook
- [ ] Measure Pi 5 FPS on device
- [ ] `scripts/install.sh` + `monkeyguard.service` (systemd auto-start, restart on failure)
- [ ] Watchdog / heartbeat + status-LED pattern
- [ ] Camera reconnect with a retry counter
- [ ] Real CC0 sound library (6+ mild, 4+ strong)
- [ ] Apply randomised volume during playback
- [ ] Torch-free NCNN detector for a smaller Pi image
- [ ] Optional quiet hours / night mode
- [ ] Phase 4: fine-tune on Nepal-local footage captured by the devices
- [ ] Solar + battery power notes, enclosure and mounting guide

---

## v1 archive (water cannon)

[`v1_archive/`](v1_archive/) holds the first version: a vision-guided water cannon (Pi + Arduino, two servos, pump and solenoid valve, ~$120–150). v2 removed the water system, servos and Arduino to cut cost, consumables and the parts most likely to fail in the field. v1 also relied on COCO's classes, which don't include "monkey"; v2 reads class names from its own trained model.

---

## Credits and licenses

- **Training data:** *Monkey detection* v2 by Roboflow user `varun-czscb`, [Roboflow Universe](https://universe.roboflow.com/varun-czscb/monkey-detection-ja3rk/dataset/2), **CC BY 4.0**. Attribution is required wherever the model or device documentation is distributed. See [train/DATA_SOURCES.md](train/DATA_SOURCES.md).
- **Detector framework:** [Ultralytics YOLO](https://github.com/ultralytics/ultralytics), licensed under **AGPL-3.0**. The exported model's `metadata.yaml` carries that license, which is why this project uses AGPL-3.0 too.
- **Sounds:** CC0 / royalty-free only; sources listed in [sounds/CREDITS.txt](sounds/CREDITS.txt).

**Author:** [dataandbytes](https://github.com/dataandbytes)

---

## License

Copyright (C) 2026 dataandbytes

MonkeyGuard is a personal, non-commercial project, shared as free software under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. The full text is in [LICENSE](LICENSE).

In short, you may use, study, modify and share this project as long as:

- anyone you give the software or a device running it to also gets the **complete corresponding source code**, including your changes, under AGPL-3.0;
- if you run a modified version that people use **over a network**, you offer them its source as well;
- the copyright and license notices are kept.

The software comes **without any warranty**. This summary is for convenience only; the [LICENSE](LICENSE) text is what applies.

Third-party material keeps its own license: the training dataset is **CC BY 4.0** (attribution required) and sound clips are **CC0 / royalty-free**, as listed in [Credits and licenses](#credits-and-licenses).
