# MonkeyGuard v2 — Handoff

**Pick this up when the Raspberry Pi 5 arrives.** Phases 1 and 2 are done and
validated on the dev machine; what remains is Phase 3 (deploy on the Pi) and a
real on-device FPS measurement.

Read [PRD.md](PRD.md) for the full spec. This file is the practical resume point.

---

## 1. TL;DR — where we are

- **Software pipeline: DONE & tested.** Camera → detector → temporal decision →
  anti-habituation sound + LED deterrent. 12/12 unit tests pass.
- **Model: TRAINED & EXPORTED.** YOLOv8n fine-tuned on 4,631 monkey images.
  Val **mAP@50 = 0.90**; **93.9%** detection on the unseen test split.
- **Deployable model ready:** `models/monkey_ncnn_model/` (NCNN) and
  `models/monkey.onnx`. `config.json` already points at the NCNN model.
- **End-to-end verified:** `pi_detector.py` running the real NCNN model drives
  the deterrent with correct escalation.
- **Not done yet:** run on a real Pi 5, measure on-device FPS, and Phase 3
  deployment hardening (systemd, watchdog, install script, real sound clips).

---

## 2. What's validated (dev machine: Windows, RTX 4070 Ti SUPER)

| Check | Result |
|---|---|
| Unit tests (`python -m unittest discover -s tests`) | 12/12 pass |
| Simulation run (stub detector) | Full pipeline fires, escalation + person-safety work |
| Training (50 epochs, GPU) | ~14 min, mAP@50 = 0.90, P = 0.886, R = 0.829 |
| Test-split detection @320px | 93.9% (pt) / 96% (ncnn) |
| NCNN CPU speed (i9-14900KF) | ~95 FPS @320px → Pi 5 will clear 1-3 FPS easily |
| End-to-end with real model | `pi_detector.py --source <video> --backend ncnn` fires deterrents |

**Accelerator decision stands: no Coral/Hailo needed** (the CPU is far above the
frame-rate a scare deterrent requires).

---

## 3. Repo layout (current)

```
monkey_guard/
  pi_detector.py          main loop (case-insensitive class match)
  monkeyguard/            config, camera, detector, decision, deterrent, events
  config.json             DEPLOYMENT config (source=camera, backend=ncnn, model=models/monkey_ncnn_model)
  config.sim.json         SIMULATION config (synthetic + stub + dry_run)
  models/
    monkey_ncnn_model/    <- deploy this to the Pi (NCNN)
    monkey.onnx           <- ONNX fallback
  yolov8n.pt              base weights (already downloaded)
  dataset/                Roboflow training data (YOLOv8 format, CC BY 4.0)
  train/                  dataset.yaml, train.py, export_ncnn.py, DATA_SOURCES.md
  scripts/smoke_detect.py detection + FPS check
  sounds/                 CREDITS.txt only — NO real clips yet (falls back to virtual)
  tests/                  unit tests
  .venv/                  Python 3.11 + torch 2.11.0+cu128 + ultralytics + onnx/ncnn/pnnx
  v1_archive/             old water-cannon version
  PRD.md  README.md  HANDOFF.md

# NOTE: trained weights live OUTSIDE the project (ultralytics runs dir):
#   D:\python_projects\runs\detect\monkey_yolov8n\weights\best.pt (and last.pt)
```

---

## 4. Rebuild the model (only if needed)

The exported model already exists in `models/`. To retrain from scratch:

```powershell
cd D:\python_projects\monkey_guard
.\.venv\Scripts\python.exe train\train.py --epochs 50 --imgsz 640 --device 0
.\.venv\Scripts\python.exe train\export_ncnn.py "D:\python_projects\runs\detect\monkey_yolov8n\weights\best.pt" --imgsz 320 --onnx
```

**Dev-machine network gotchas** (this Windows box intercepts TLS; a normal Pi
network won't need these):
- Base weights: fetch with `curl.exe --ssl-no-revoke <url>`.
- pip: add `--use-feature=truststore`.
- Export deps: pre-install `pnnx`, `ncnn`, `onnx`, `onnxslim`, `onnxruntime`
  with pip+truststore, because ultralytics auto-installs via `uv` which ignores
  the trust store and fails.

---

## 5. Phase 3 — deploy on the Raspberry Pi 5 (the actual next work)

> **Bring-up runbook ready.** `scripts/bundle_for_pi.sh` builds
> `dist/monkeyguard-pi.tar.gz` (deploy subset + ~50 sample FPS images + deps +
> runbook). The full step-by-step — flash, SSH, install, **measure real Pi 5
> FPS**, dry-run, live — is in [`docs/PI_BRINGUP.md`](docs/PI_BRINGUP.md). This
> pass produced the bundle + runbook; on-device execution is the next hands-on
> session. Hardening (systemd / watchdog / `install.sh` / camera reopen fix /
> real sound clips) is deferred to a follow-up Phase 3 pass.

### 5a. Hardware to wire
- USB camera (or Pi Camera) → Pi.
- Speaker: cheap USB speaker, or PAM8403 amp + speaker on the 3.5mm / I2S out.
- LED + resistor on a GPIO pin (default BCM **17**, set by `led_pin` in config).

### 5b. Copy the project to the Pi
Copy the repo, but you only need: `pi_detector.py`, `monkeyguard/`,
`config.json`, `models/monkey_ncnn_model/`, `sounds/`, `scripts/`. You do **not**
need `dataset/`, `.venv/`, `train/`, or `v1_archive/` on the Pi.

### 5c. Install runtime deps on the Pi (Raspberry Pi OS Bookworm, aarch64)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install ultralytics gpiozero        # ultralytics pulls a CPU torch aarch64 wheel
# (if the Pi is on the same TLS-intercepting network, add --use-feature=truststore)
```
> Footprint note (PRD NFR-3): ultralytics pulls full PyTorch even for NCNN
> inference. It works fine on a Pi 5, but a later optimization is a torch-free
> `NcnnDetector` using the `ncnn` python API directly. Fine to skip for first
> bring-up.

### 5d. Point config at the camera and test
`config.json` is already set to `source: "camera"`, `model_backend: "ncnn"`,
`model_path: "models/monkey_ncnn_model"`. Adjust `camera_id`, `led_pin`, and
`sounds_dir` for your wiring.

```bash
# measure REAL Pi 5 FPS on the test images (copy a few over, or point at a video)
python scripts/smoke_detect.py --model models/monkey_ncnn_model --source <images-or-video> --imgsz 320

# run it live (dry-run first to watch logs without blasting sound)
python pi_detector.py --dry-run
python pi_detector.py                 # live: real audio + LED
```

### 5e. Add real sound clips (currently missing → uses virtual placeholders)
Drop CC0 clips into `sounds/mild/` and `sounds/strong/` (WAV/MP3/OGG, 1-4s).
Record each source in `sounds/CREDITS.txt` (CC0/royalty-free only — see PRD
FR-L5/L6). Suggested: freesound.org (CC0 filter), pixabay. Aim for 6+ mild and
4+ strong so clips rarely repeat.

### 5f. Phase 3 engineering still to build
- `scripts/install.sh` + `scripts/monkeyguard.service` (systemd auto-start +
  restart-on-failure).
- Watchdog / heartbeat and a status-LED pattern showing the device is alive.
- **Fix camera reopen logic** in `monkeyguard/camera.py`: it currently tears
  down and reopens on a *single* failed `read()`, which is too aggressive for a
  live camera dropping the odd frame. Add a retry counter before reopening.
- Weatherproofing / mounting notes; update README BOM for the sound-only build.

---

## 6. Known issues / open items

- **Real Pi 5 FPS unknown** — must be measured on-device. The runbook + sample
  images are staged for this (see [`docs/PI_BRINGUP.md`](docs/PI_BRINGUP.md),
  step 5); run it once the Pi is flashed. Expected well above the 1-3 FPS
  requirement. Record the measured value here when done: **FPS = ____,
  ms/frame = ____**.
- **No real sound clips yet** — deterrent logs virtual clip names until you add
  files (5e).
- **Camera reopen too aggressive** — see 5f.
- **Person-safety is `soften`** by default (caps escalation when a human is in
  frame). Change to `suppress` in config if you want zero deterrent while a
  person is present.

## 7. Quick resume commands (dev machine)

```powershell
cd D:\python_projects\monkey_guard
.\.venv\Scripts\python.exe -m unittest discover -s tests -v          # tests
.\.venv\Scripts\python.exe pi_detector.py --config config.sim.json --duration 22   # simulation
```

Everything else (goals, decisions D1-D6, requirements) is in [PRD.md](PRD.md).
