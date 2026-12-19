# MonkeyGuard v2: Use Cases

This document describes **who uses MonkeyGuard, for what, and exactly how the system behaves** in each situation. Each use case is tied to the code (`monkeyguard/…`) and to the configuration keys that control it, so it can be used both as user documentation and as an acceptance checklist.

Related documents: [README](../README.md) · [PRD](../PRD.md) · [Pi bring-up runbook](PI_BRINGUP.md)

---

## Actors

| Actor | Description |
|---|---|
| **Farmer (operator)** | Owns the field. Low income, may have little technical background, usually no internet at the field and possibly unreliable power. Wants to power the device on and forget about it. |
| **Field worker / passer-by** | A person who walks into the camera's view while the device is running. |
| **Monkey (intruder)** | Rhesus macaque, Hanuman/gray langur or other primate entering the plot. Learns quickly; habituates to predictable stimuli. |
| **Builder / distributor** | Assembles units, trains the model once, flashes SD cards, hands finished devices to farmers. Has a laptop, internet and occasional GPU access (e.g. Colab). |
| **Developer** | Works on the code; needs to run and test it without hardware. |
| **MonkeyGuard device** | Raspberry Pi 5 + camera + speaker + LED running `pi_detector.py`. |

## Use case overview

```mermaid
flowchart LR
    F([Farmer]) --- UC1[UC-1 Scare off a passing monkey]
    F --- UC2[UC-2 Handle a persistent intruder]
    F --- UC4[UC-4 Unattended 24/7 operation]
    W([Field worker]) --- UC3[UC-3 People working in the field]
    B([Builder]) --- UC5[UC-5 Train and export the model]
    B --- UC6[UC-6 Bring up and deploy a Pi 5]
    B --- UC8[UC-8 Validate on recorded footage]
    B --- UC9[UC-9 Improve the model from field data]
    B --- UC10[UC-10 Tune for a specific site]
    D([Developer]) --- UC7[UC-7 Develop and test with no hardware]
    D --- UC11[UC-11 Adapt to other wildlife or settings]
```

| ID | Use case | Primary actor | Priority |
|---|---|---|---|
| UC-1 | Scare off a passing monkey | Farmer (device) | Core |
| UC-2 | Handle a persistent intruder (escalation) | Farmer (device) | Core |
| UC-3 | People working in the field (person safety) | Field worker | Core |
| UC-4 | Unattended 24/7 field operation | Farmer | Core (partly Phase 3) |
| UC-5 | Train and export the detection model once | Builder | Core |
| UC-6 | Bring up and deploy a Raspberry Pi 5 | Builder | Core |
| UC-7 | Develop and test with no hardware | Developer | Supporting |
| UC-8 | Validate the model on recorded footage | Builder | Supporting |
| UC-9 | Improve the model from field data | Builder | Phase 4 |
| UC-10 | Tune the device for a specific site | Builder / Farmer | Supporting |
| UC-11 | Adapt to other wildlife or settings | Developer | Extension |

---

## UC-1: Scare off a passing monkey

**Goal.** A monkey that wanders into the plot is noticed and startled away quickly, without wasting the strongest sounds.

| | |
|---|---|
| **Primary actor** | MonkeyGuard device, on behalf of the farmer |
| **Preconditions** | Device running with `--config config.json`; camera aimed at the plot; NCNN model loaded |
| **Trigger** | A monkey enters the camera's view |
| **Success outcome** | One mild deterrent (random clip + LED) within about 2 s; the system returns to `IDLE` and the LED switches off after the monkey leaves |

**Main flow**

1. `ThreadedCamera` keeps grabbing frames; the main loop takes the newest one.
2. `UltralyticsDetector.detect()` returns a `monkey` detection with confidence ≥ `confidence_threshold`.
3. `Decision.tick()` adds it to the rolling window → state `SUSPECTED` (1 of 3, 2 of 3 …).
4. On the 3rd monkey frame within the last 5 (`temporal_required` of `temporal_window`), the state becomes `CONFIRMED` and a `deter` action at **level 0** is returned.
5. `SoundLightDeterrent.trigger(0)` switches the LED on and plays a random **mild** clip at a random volume in `[volume_min, volume_max]`.
6. `FrameCapture.save()` stores the frame (`.jpg`) and detections (`.json`) in `captures/`.
7. The monkey runs off; the window empties and the state returns to `IDLE`.
8. After `clear_after_sec` with no monkey, a `clear` action switches the LED off. The log shows `CLEAR (area clear)`.

**Alternate flows**

- **1a. Single-frame false positive** (a branch or shadow detected once): fewer than N of M frames, so the state stays `SUSPECTED` and returns to `IDLE` without firing.
- **4a. Monkey still there before `cooldown_sec` has passed:** state `COOLDOWN`, no new sound.
- **5a. No real clips installed:** a virtual clip name is logged instead (simulation behaviour).

**Configuration:** `confidence_threshold`, `temporal_window`, `temporal_required`, `cooldown_sec`, `clear_after_sec`, `volume_min/max`, `led_enabled`, `led_pin`.

---

## UC-2: Handle a persistent intruder (escalation)

**Goal.** A monkey that ignores the first sounds gets progressively stronger, varied stimuli, so it cannot learn a pattern.

| | |
|---|---|
| **Primary actor** | MonkeyGuard device |
| **Preconditions** | As UC-1; ideally real clips in `sounds/mild/` and `sounds/strong/` |
| **Trigger** | A monkey stays confirmed for longer than `escalate_after_sec` |
| **Success outcome** | Deterrent switches to the **strong** pool at a higher volume; clips never repeat back to back |

**Main flow**

1. UC-1 steps 1–5 happen (mild deterrent at t = 0).
2. The monkey stays. Every `cooldown_sec` (default 3 s) another **mild** deterrent fires, each time a **different clip** from the last one and a **new random volume**.
3. Once the monkey has been continuously confirmed for `escalate_after_sec` (default 6 s), the deterrent level becomes **1**.
4. `trigger(1)` picks from the **strong** pool (air horn, siren, dog pack …) with the volume floor raised by 0.2.
5. Strong deterrents keep firing every `cooldown_sec`, never repeating the previous clip, until the monkey leaves.
6. When the monkey leaves, the area is declared clear (UC-1 step 8) and the persistence timer resets, so the next visit starts mild again.

**Alternate flows**

- **2a. Monkey briefly hidden** (e.g. behind a plant) but still in some of the last M frames: the state may drop to `SUSPECTED`, but the persistence timer only resets when the window is completely empty.
- **3a. Person present:** see UC-3.

**Why it matters:** the PRD's anti-habituation requirements (FR-R2…R7). Variety, randomness and escalation, with the strongest sounds held back for monkeys that stay (the "novelty budget").

**Configuration:** `escalate_after_sec`, `cooldown_sec`, `volume_min/max`, `sounds_dir`.

---

## UC-3: People working in the field (person safety)

**Goal.** Farmers and workers near the plot are not blasted with loud sounds.

| | |
|---|---|
| **Primary actor** | Field worker |
| **Preconditions** | The model can detect a `person` class (see limitation below); `person_safety` set to `soften` or `suppress` |
| **Trigger** | A monkey is confirmed **while** a person is also in the frame |
| **Success outcome** | `soften`: deterrent stays at the mild level. `suppress`: no deterrent at all while the person is visible. |

**Main flow (`soften`, default)**

1. A monkey is confirmed (UC-1) and a `person` detection is also present.
2. `Decision.tick()` forces the level to **0**, even if the monkey has been there longer than `escalate_after_sec`.
3. A mild deterrent fires; the log shows `person present: softened`.
4. When the person leaves, escalation can resume (UC-2).

**Alternate flow (`suppress`)**

- 2a. No action is returned; the log reason is `person present: suppressed`. No sound and no LED until the person leaves.

**Alternate flow (`off`)**

- 2b. People are ignored; normal UC-1/UC-2 behaviour.

> **Limitation:** the shipped model (`models/monkey_ncnn_model`) has one class, `monkey`. Person safety therefore works in simulation (the stub detector emits `person`) but **not with the shipped model** until it is retrained with a `person` class or paired with a person detector. This is required before any physical escalation layer is ever added (PRD FR-S1).

**Configuration:** `person_safety` (`off` | `soften` | `suppress`), `confidence_threshold`.

---

## UC-4: Unattended 24/7 field operation

**Goal.** The farmer mounts the device and never has to touch it: no refills, no calibration, no internet, no subscription.

| | |
|---|---|
| **Primary actor** | Farmer |
| **Preconditions** | Device built and flashed by the builder (UC-6); 5 V power; weatherproof enclosure |
| **Trigger** | Farmer powers the device on |
| **Success outcome** | Device protects the plot around the clock; recovers from power cuts; uses no network |

**Main flow**

1. Farmer mounts the enclosure and points the camera at the plot.
2. Farmer connects power. *(Phase 3: the `monkeyguard` systemd service starts `pi_detector.py --config config.json` automatically on boot.)*
3. The device runs UC-1/UC-2/UC-3 continuously.
4. Logs rotate automatically (1 MB × 3 files); captured frames are pruned past `capture_max_files`, so the SD card does not fill up.
5. After a power cut, the device boots and resumes on its own.

**Alternate flows**

- **3a. Camera unplugged or a read fails:** `OpenCVSource` releases and reopens the camera instead of exiting. *(Phase 3: add a retry counter so a single dropped frame doesn't force a reopen.)*
- **3b. Process crashes:** *(Phase 3: systemd restarts it.)*

**Status:** the runtime pieces (bounded logs and captures, reconnect) exist; auto-start, watchdog, heartbeat LED and `install.sh` are Phase 3 work.

**Configuration:** `log_file`, `capture_max_files`, `capture_frames`.

---

## UC-5: Train and export the detection model once

**Goal.** The builder produces one accurate, small model that every deployed unit can run offline, so farmers never pay for model training.

| | |
|---|---|
| **Primary actor** | Builder |
| **Preconditions** | Laptop with internet; GPU (local or Colab) recommended; `pip install ultralytics` |
| **Trigger** | First build, or new training data available (UC-9) |
| **Success outcome** | `models/monkey_ncnn_model/` (and optionally `models/monkey.onnx`) with validated accuracy |

**Main flow**

1. Download *Monkey detection v2* (YOLOv8 format, CC BY 4.0) from Roboflow Universe into `dataset/`.
2. Set `path:` in `train/dataset.yaml` to the local `dataset/` folder.
3. `python train/train.py --epochs 50 --device 0`: fine-tunes YOLOv8n (early stop at 20 epochs without improvement, `seed=0`).
4. `python train/export_ncnn.py runs/detect/monkey_yolov8n/weights/best.pt --imgsz 320 --onnx`
5. `python scripts/smoke_detect.py --model models/monkey_ncnn_model --source dataset/test/images --limit 100`: checks the detection rate and FPS.
6. Point `config.json` at the model (`model_backend: "ncnn"`, `model_path: "models/monkey_ncnn_model"`).

**Reference result:** mAP@50 0.90, P 0.886, R 0.829; 93.9% (`.pt`) / 96% (NCNN) of test images detected at 320 px.

**Alternate flows**

- **3a. No GPU:** `--device cpu` works but is slow; use free Colab instead.
- **4a. Export fails behind a TLS-intercepting proxy:** pre-install `pnnx ncnn onnx onnxslim onnxruntime` with `pip --use-feature=truststore` (see `handoff.md` §4).

---

## UC-6: Bring up and deploy a Raspberry Pi 5

**Goal.** Turn a blank Pi 5 into a working MonkeyGuard and record its real speed.

| | |
|---|---|
| **Primary actor** | Builder |
| **Preconditions** | Trained model in `models/`; Pi 5, microSD card, camera, speaker, LED + resistor |
| **Trigger** | New unit to assemble |
| **Success outcome** | Live device firing deterrents; Pi 5 FPS recorded |

**Main flow**

1. On the dev machine: `bash scripts/bundle_for_pi.sh` → `dist/monkeyguard-pi.tar.gz`.
2. Flash Raspberry Pi OS **Bookworm 64-bit** with Raspberry Pi Imager (hostname, SSH, Wi-Fi preset).
3. `scp` the bundle to the Pi, extract it, create a venv, `pip install -r requirements-pi.txt`.
4. Measure FPS: `python scripts/smoke_detect.py --model models/monkey_ncnn_model --source sample_images --imgsz 320`. Record the result in `handoff.md` §6.
5. Wire the hardware: camera → USB/CSI, speaker → USB or amp, LED → GPIO 17 + resistor → GND.
6. Dry run: `python pi_detector.py --config config.json --dry-run`. Watch the logs; no sound.
7. Live: `python pi_detector.py --config config.json`.
8. Add CC0 clips to `sounds/mild/` and `sounds/strong/` and credit them in `sounds/CREDITS.txt`.

**Alternate flows**

- **4a. FPS unexpectedly low (< ~5):** check `uname -m` (must be `aarch64`), `vcgencmd measure_temp` (throttling), and that the 320 px NCNN model is used. Only then consider a Hailo AI Kit.
- **6a. Camera won't open:** try another `camera_id`; for a CSI camera use `libcamerify`.
- **7a. No sound / LED:** see the troubleshooting table in the README.

Full details: [PI_BRINGUP.md](PI_BRINGUP.md).

---

## UC-7: Develop and test with no hardware

**Goal.** Anyone can run, change and verify the whole pipeline on a normal laptop, with no camera, model, speaker or third-party packages.

| | |
|---|---|
| **Primary actor** | Developer |
| **Preconditions** | Python 3.11+ |
| **Trigger** | Code change, review, or first look at the project |
| **Success outcome** | Simulation shows the full scenario; all unit tests pass |

**Main flow**

1. `python pi_detector.py --config config.sim.json --duration 22`
   - `SyntheticSource` generates blank frames at 10 FPS.
   - `StubDetector` plays a scripted timeline: brief monkey (2–5 s), lingering monkey (9–20 s), person overlap (13–16 s).
   - `dry_run` logs virtual clips; the LED is simulated.
2. Check the log: one deterrent → `CLEAR` → repeated mild deterrents → `person present: softened` → level-1 strong clip. No back-to-back repeats; volume varies.
3. `python -m unittest discover -s tests -v`: 12 tests covering config validation, the decision state machine and anti-habituation.

**Extension:** pass a custom `scenario` (a list of `StubEvent(start, end, class_name, conf)`) to `StubDetector` to reproduce a specific situation deterministically (PRD NFR-7).

---

## UC-8: Validate the model on recorded footage

**Goal.** Check how the real model and decision logic behave on actual monkey video before going to the field, and compare models or thresholds.

| | |
|---|---|
| **Primary actor** | Builder or researcher |
| **Preconditions** | `opencv-python` + `ultralytics` installed; a video or image folder |
| **Trigger** | New model, new site footage, or a threshold change |
| **Success outcome** | Detection rate and FPS numbers, plus a log of when deterrents would have fired |

**Main flow**

1. Detector only: `python scripts/smoke_detect.py --model models/monkey_ncnn_model --source footage.mp4 --conf 0.5`. Prints the share of frames with a monkey and FPS.
2. Full pipeline without sound: `python pi_detector.py --config config.json --source footage.mp4 --dry-run`.
3. Read `logs/monkeyguard.log` for `DETER`/`CLEAR` timing; check `captures/` for the saved frames and boxes.
4. Adjust `confidence_threshold`, `temporal_required` etc. and repeat (see UC-10).

**Outcome feeds:** PRD success metrics: ≥ 85% recall on local footage, ≤ 1 false trigger per hour, ≤ 2 s to first deterrent.

---

## UC-9: Improve the model from field data

**Goal.** Make the detector better at local species (rhesus macaque, Hanuman langur) and local backgrounds, using frames the devices themselves collected, without any cloud service.

| | |
|---|---|
| **Primary actor** | Builder |
| **Preconditions** | Deployed devices with `capture_frames: true` |
| **Trigger** | Enough new captures collected, or missed or false detections observed |
| **Success outcome** | A retrained model that performs better on local footage, re-flashed to the devices |

**Main flow**

1. Devices save the frame + JSON on every deterrent to `captures/` (capped by `capture_max_files`).
2. The builder collects the SD card or copies `captures/` off the device by hand. Nothing is uploaded automatically.
3. Review and label the images (Roboflow free tier, CVAT or Label Studio) as `monkey`; add hard negatives (false alarms) as unlabeled backgrounds. Target ~200–500 local images.
4. Merge with the base dataset, retrain (UC-5), export, and smoke-test (UC-8).
5. Copy the new `models/monkey_ncnn_model/` to the devices (manual update or SD swap).
6. Credit any new datasets in `train/DATA_SOURCES.md`.

**Privacy:** captures can contain people. They stay on the device and should be handled with care when copied off it.

---

## UC-10: Tune the device for a specific site

**Goal.** Balance missed monkeys, false alarms and noise for a particular field and its neighbours.

| Situation | Adjust |
|---|---|
| False alarms from branches, dogs, birds | Raise `confidence_threshold` (0.55–0.65) and/or `temporal_required` (4 of 5) |
| Monkeys get missed | Lower `confidence_threshold` (0.4–0.45); add local training data (UC-9); improve camera placement |
| Deterrent too slow to react | Lower `temporal_required` or `temporal_window`; keep `infer_every` at 1 |
| Too noisy for neighbours / livestock | Lower `volume_max`; raise `cooldown_sec`; use gentler `strong/` clips; raise `escalate_after_sec` |
| Monkeys getting used to it | Add more and more varied clips (6+ mild, 4+ strong); lower `escalate_after_sec` |
| Pi running hot or slow | `infer_every: 2`–`3`; keep `infer_size: 320` |
| Workers often in the field | `person_safety: "suppress"` (needs a person-capable model; see UC-3) |
| SD card small | Lower `capture_max_files` or set `capture_frames: false` |

Change `config.json`, restart, and verify with a dry run on recorded footage (UC-8) before going live.

---

## UC-11: Adapt to other wildlife or settings

**Goal.** Reuse the same offline detect → decide → deter pipeline for other places or animals.

**Settings where the current monkey model applies directly**

- Smallholder farms and terrace fields (the primary target: Nepal).
- Orchards, nurseries, kitchen gardens and rooftop gardens in towns with macaque problems.
- Campuses, guest houses or temple grounds where monkeys raid bins or outdoor dining areas (check that sound deterrents are acceptable there, and set `person_safety` carefully).

**Adapting to another animal** (e.g. wild boar, deer, birds)

1. Collect or download a labeled dataset for the new class.
2. Train and export as in UC-5.
3. Set `target_classes` in `config.json` to the new class name(s). Matching is case-insensitive and uses the model's own class names.
4. Replace the sound library with clips that are effective for that species.

**Extending the deterrent**

- Implement the `Deterrent` interface (`trigger(level)`, `stop()`, `close()`) for a new output, such as a relay-driven light bar or a sprinkler, without touching detection or decision code (PRD FR-R6). Any physical layer **must** have a working person-safety rule first.

**Adding an accelerator**

- Subclass `Detector` (e.g. a Hailo or Edge TPU backend) and register it in `build_detector()`. Only do this if measured FPS shows it is needed (PRD D2).

---

## Out of scope (by design)

- Aiming at or hitting individual animals (v2 scares; it does not target).
- Physical contact deterrents (water, projectiles) in the base build.
- Cloud dashboards, remote control or fleet management.
- Species classification beyond "monkey vs. not monkey" (+ "person" for safety).
