# MonkeyGuard v2 — Product Requirements Document

| Field | Value |
|-------|-------|
| Product | MonkeyGuard v2 — offline sound/light monkey deterrent (Pi 5) |
| Version | 2.0 (draft) |
| Status | Design / pre-build (no hardware assembled yet) |
| Author | dataandbytes |
| Last updated | 2026-07-02 |
| Supersedes | v1 (vision + water cannon turret) |

---

## 1. Overview

MonkeyGuard is a self-contained device that watches a farm plot with a camera,
detects monkeys on-device, and drives them off with escalating sound and light.
It runs fully offline on a cheap Raspberry Pi. There is no cloud service, no
subscription, and no internet requirement after setup.

v1 was a vision-guided water cannon (~$120-150) using a Raspberry Pi plus an
Arduino, two servos, a pump, and a solenoid valve. v2 removes the water system,
the servos, and the Arduino entirely and replaces them with a Pi-driven speaker
and LED. This cuts the bill of materials to roughly $45-55, removes all
consumables (no water refills), and removes the parts most likely to fail or
need maintenance in the field.

## 2. Problem statement

Monkeys raid crops and cause direct income loss for small farmers. Existing
options are poor:

- Guarding the field by hand costs labor the farmer cannot spare.
- Commercial deterrents are expensive and often need mains power, water, or
  ongoing purchases.
- Static scarecrows and single fixed sounds stop working once monkeys learn
  they are harmless (habituation).

A farmer on a low income needs protection that is cheap to build, cheap to run
(ideally zero recurring cost), robust with little maintenance, and effective
enough that monkeys do not simply learn to ignore it.

## 3. Goals and non-goals

### 3.1 Goals

- G1. Detect monkeys reliably on-device, offline, on low-cost hardware.
- G2. Deter monkeys with sound and light in a way that resists habituation.
- G3. Keep the total device cost at or below ~$55, with zero recurring cost to
  the farmer.
- G4. Require minimal maintenance: no refills, no calibration, survives weather
  and power interruptions, restarts itself.
- G5. Be reproducible at scale: one model, trained once, shipped to many units.
- G6. Capture detection frames on-device so the model can improve over time
  without any cloud service.

### 3.2 Non-goals

- N1. Precise aiming at an individual animal. v2 scares monkeys off the plot; it
  does not target them.
- N2. Physical contact deterrents (water, projectiles). Left as an optional
  future escalation layer, not in v2 scope.
- N3. Real-time high frame-rate tracking. A few frames per second is enough to
  trigger a scare.
- N4. A cloud dashboard, remote control, or fleet management. Out of scope for
  v2; may be considered later as an offline-first, opt-in add-on.
- N5. Species classification beyond "monkey vs not monkey" (and "person" for the
  safety rule).

## 4. Target users and context

### 4.1 Primary user: the farmer (operator)

- Low income, may have limited technical background.
- Wants to power the device on and have it work. Cannot debug software or
  re-calibrate hardware.
- May have unreliable mains power; may rely on a small battery or solar panel.
- Usually has no reliable internet at the field.

### 4.2 Secondary user: the builder / distributor

- The person who assembles units, trains the model once, flashes the SD card,
  and hands finished devices to farmers.
- Has a normal laptop and internet, and one-time access to a free GPU (for
  example Google Colab) for training.
- Bears the one-time training cost so every deployed unit stays free to run.

## 5. Success metrics

| Metric | Target |
|--------|--------|
| Detection recall on local monkey footage | >= 85% of monkey appearances trigger a response |
| False-positive fire rate (non-monkey triggers) | <= 1 per hour in a typical plot |
| Time from monkey entering frame to first deterrent | <= 2 seconds |
| Device unit cost (parts) | <= $55 |
| Recurring cost to farmer | $0 |
| Unattended uptime | Runs 24/7, auto-restarts after power loss with no operator action |
| Maintenance actions per month | 0 required (no refills, no calibration) |
| Habituation resistance | Deterrent stimulus varies every trigger; no clip repeats back to back |

Recall and false-positive numbers are validated on collected local footage
during Phase 2, not claimed up front.

## 6. Guiding principles and hard constraints

- P1. **Zero recurring cost.** Nothing in the deployed device may require a
  subscription, paid API, or per-use fee.
- P2. **Fully offline.** All inference and logic run on the device. No network
  call is required to detect or deter.
- P3. **No part without payback.** Deployment target is the Pi 5 (chosen for
  compute headroom); do not add hardware (e.g. an NPU) unless measurements show
  it is needed. Keep the software portable to cheaper Pis for a low-cost tier.
- P4. **Fail safe and self-healing.** A crash, power cut, or unplugged camera
  must not leave the device in a stuck or harmful state. It restarts itself.
- P5. **Deterministic, testable software.** The pipeline must run in simulation
  on a normal computer with a webcam or a test video, before any hardware
  exists.
- P6. **Pluggable deterrent layer.** Sound and LED are the v2 deterrent, but the
  interface must allow an optional water or other escalation later without
  touching the vision code.
- P7. **Privacy by default.** Captured frames stay on the device. Nothing is
  uploaded.

## 7. System overview

```
              ┌──────────────────────── Raspberry Pi (Zero 2 W) ────────────────────────┐
              │                                                                          │
┌──────────┐  │  ┌───────────┐   ┌───────────┐   ┌───────────┐   ┌──────────────────┐   │   ┌──────────┐
│  Camera  │──┼─►│  Capture  │──►│  Detector │──►│  Decision │──►│    Deterrent     │───┼──►│ Speaker  │
│ (USB/Pi) │  │  │ (threaded)│   │  (NCNN)   │   │ (N-of-M + │   │ sound + LED +    │   │   │  + LED   │
└──────────┘  │  └───────────┘   └───────────┘   │ cooldown) │   │ anti-habituation │   │   └──────────┘
              │                        │         └───────────┘   └──────────────────┘   │
              │                        ▼                                                 │
              │                  ┌───────────┐                                           │
              │                  │  Events:  │  logs + saved detection frames            │
              │                  │  on disk  │  (offline training data)                  │
              │                  └───────────┘                                           │
              └──────────────────────────────────────────────────────────────────────────┘
```

No Arduino, no serial link, no servos, no water circuit. The Pi drives the
speaker over its audio output (or a small amplifier) and the LED over one GPIO
pin.

## 8. Hardware requirements

### 8.1 Bill of materials (target ~$45-55)

| Item | Est. cost | Notes |
|------|-----------|-------|
| Raspberry Pi 5 | $60-80 | Deployment target (chosen). Runs YOLOv8n on CPU with headroom; no accelerator needed. Pi Zero 2 W / Pi 4 remain code-compatible. |
| microSD card (16 GB+) | $6 | Holds OS, model, sounds, captured frames. |
| Camera (USB webcam 720p, or Pi Camera module) | $10-15 | Wide angle preferred. |
| Amplified speaker (PAM8403 amp + speaker, or USB speaker) | $3-6 | Loud enough to carry across the plot. |
| LED + resistor | $1 | Flashing visual deterrent (base build), driven from one GPIO pin. |
| Power supply (or small solar panel + battery, later) | $10-12 | 5V. Solar option documented separately. |
| Weatherproof enclosure + mount | $5 | Protects camera and Pi. |
| **Total** | **~$95-125** | No consumables. Compute is the main cost driver (Pi 5 by choice). |

> **Note on cost vs. platform.** Choosing the Pi 5 raises unit cost to ~$95-125,
> above the ~$55 target a Pi Zero 2 W would hit. This is an accepted trade for
> more compute headroom. The software stays portable to the Zero 2 W / Pi 4 for a
> lower-cost tier if needed. Recurring cost remains $0 either way.

### 8.3 Hardware accelerator (Coral / Hailo): evaluated, not adopted

A USB Coral Edge TPU or Hailo AI Kit was considered to offload inference from the
CPU. Decision: **not included in the deployed build.** Rationale:

- The Pi 5 CPU already exceeds the frame-rate this deterrent needs (1-3 FPS is
  enough; Pi 5 + NCNN INT8 at 320 px clears that comfortably), so an accelerator
  solves a bottleneck that does not exist here.
- A Coral USB Accelerator (~$60+) nearly doubles unit cost, working against the
  cost goal.
- The Edge TPU toolchain adds builder friction: models must be converted to INT8
  TFLite and compiled with `edgetpu_compiler`, YOLOv8 Edge TPU export is fragile
  (op fallbacks), and `pycoral`/`libedgetpu` lags recent Python / Pi OS versions.
- If acceleration is ever justified by measurement, the better-integrated Pi 5
  option is the Raspberry Pi AI Kit (Hailo-8L, ~$70) over PCIe.

The detector backend is kept pluggable (`ncnn` / `onnx` / `pt`, extensible to
`edgetpu` / `hailo`) so an accelerator can be added later without rework. The
decision is deferred to Phase 2 CPU-FPS measurements, not made up front.

### 8.2 Hardware notes

- The LED is optional but nearly free and adds a second stimulus type.
- A speaker with its own small amplifier (PAM8403) is louder per dollar than the
  Pi's bare audio output and is the recommended default.
- Night operation (optional, future): an IR camera plus IR illuminator. Not in
  the base BOM.

## 9. Functional requirements

### 9.1 Detection

- FR-D1. The system SHALL run an object detector on camera frames on-device.
- FR-D2. The detector SHALL load the model in NCNN format for deployment, with
  ONNX and PyTorch (`.pt`) supported as alternative backends for development.
- FR-D3. The target class(es) SHALL be read from the model's own class names, not
  a hardcoded map. (v1 hardcoded COCO's 80 classes, which do not include a
  monkey, so v1 could never detect its target.)
- FR-D4. Each detection SHALL carry a class label, confidence score, and bounding
  box.
- FR-D5. Detections below a configurable confidence threshold SHALL be discarded.

### 9.2 Decision logic

- FR-X1. The system SHALL apply a temporal filter: a monkey is only "confirmed"
  when it is detected in at least `temporal_required` of the last
  `temporal_window` frames. This suppresses single-frame false positives.
- FR-X2. After a deterrent fires, a configurable `cooldown_sec` SHALL pass before
  the same escalation level can fire again.
- FR-X3. The decision module SHALL expose a clear state machine: IDLE →
  SUSPECTED → CONFIRMED → DETERRING → COOLDOWN → IDLE.

### 9.3 Deterrent and anti-habituation (core feature)

- FR-R1. On a confirmed monkey, the system SHALL play a deterrent sound through
  the speaker and MAY flash the LED.
- FR-R2. The system SHALL maintain a library of distinct sound clips (for
  example dog barks, predator calls, human shouts, sudden bangs, novel noises).
- FR-R3. The system SHALL NOT play the same clip twice in a row (no immediate
  repeat).
- FR-R4. The system SHALL randomize clip selection, playback volume (within a
  configured range), and inter-trigger timing so the stimulus is not
  predictable.
- FR-R5. The system SHALL escalate for a persistent intruder: start with a
  quieter or milder stimulus, and if the monkey is still present after a
  configured duration, increase volume and add the LED and stronger clips.
- FR-R6. The deterrent SHALL be implemented behind a common interface
  (`Deterrent`) so an optional water or other escalation layer can be added
  later without changing detection or decision code.
- FR-R7. The system SHALL hold a "novelty budget": reserve the strongest clips
  for persistent or repeat intruders rather than spending them on brief passes.

### 9.4 Safety

- FR-S1. If the detector identifies a person in the frame, the system SHALL
  suppress or soften the deterrent (configurable), to avoid startling or
  harassing people working near the plot. (A sound deterrent is low-risk, but a
  person-aware rule is cheap and respectful, and is mandatory if a physical
  escalation layer is ever added.)

### 9.5 Logging and data capture

- FR-L1. The system SHALL log every state change and deterrent event with a
  timestamp to a rotating log file.
- FR-L2. The system SHALL optionally save a frame (and detection metadata) on
  each confirmed detection, to a capped local folder, for later model
  improvement.
- FR-L3. Saved frames and logs SHALL remain on the device. No upload.

#### Sound library licensing

- FR-L5. The shipped `sounds/` library SHALL contain only CC0 / royalty-free
  clips cleared for redistribution. No copyrighted audio ships with the device.
- FR-L6. A `sounds/CREDITS.txt` SHALL record each clip's source, author, and
  license.
- FR-L4. Disk use for captured frames SHALL be bounded (oldest frames pruned
  when a size or count cap is reached).

### 9.6 Configuration

- FR-C1. All tunable behavior SHALL be set through a single JSON config file with
  sane defaults, validated on load, with clear errors on bad values.
- FR-C2. The system SHALL run with no config file present, using defaults.
- FR-C3. Config SHALL cover at least: camera, model path and backend, confidence
  threshold, temporal window/required, cooldown, escalation timing, volume
  range, sound folder, LED pin, capture-frames on/off and caps, person-safety
  behavior.

### 9.7 Reliability and deployment

- FR-P1. The system SHALL start automatically on boot (systemd service).
- FR-P2. On camera read failure, the system SHALL attempt to reconnect rather
  than exit.
- FR-P3. On an unhandled error, the service SHALL restart automatically.
- FR-P4. A status indication (LED pattern or log heartbeat) SHALL show the device
  is alive.
- FR-P5. An install script SHALL set up dependencies, the service, and default
  config in as few steps as possible.

## 10. Non-functional requirements

- NFR-1. **Performance.** On Pi Zero 2 W, sustain at least ~1-2 FPS end to end at
  the configured inference resolution (for example 320 px). On Pi 4/5,
  materially higher. Frame capture SHALL be decoupled from inference so the
  detector always works on the latest frame, not a stale buffered one.
- NFR-2. **Cost.** Deployed unit parts <= $55; recurring cost $0.
- NFR-3. **Footprint.** Deployment image SHALL avoid full PyTorch on-device; use
  NCNN or ONNX Runtime.
- NFR-4. **Power.** Runs from a 5V supply; documented path for small solar +
  battery operation.
- NFR-5. **Maintainability.** Code organized into small modules with clear
  responsibilities; runnable and testable on a normal computer.
- NFR-6. **Portability.** Same codebase runs on Pi Zero 2 W, Pi 4/5, and a
  Windows/Linux dev machine (webcam or video file input).
- NFR-7. **Determinism in test.** Given a fixed input video, the pipeline
  behavior SHALL be reproducible for testing.

## 11. Software architecture

```
monkey_guard/
  pi_detector.py        thin entrypoint and main loop
  monkeyguard/
    __init__.py
    config.py           dataclass config, JSON load, validation
    camera.py           threaded latest-frame grabber (no stale frames)
    detector.py         backend-agnostic detector (ncnn / onnx / pt)
    decision.py         temporal N-of-M filter + cooldown state machine
    deterrent.py        Deterrent interface + SoundLightDeterrent, anti-habituation
    events.py           logging + bounded frame/metadata capture
  sounds/               sound clip library shipped with the device
  config.json           default deployment config
  models/               ncnn/onnx model files
  scripts/
    install.sh          one-shot setup: deps, systemd service, config
    monkeyguard.service systemd unit
  train/                (builder-side, not deployed) dataset.yaml, train+export
  tests/                unit tests + a sample-video smoke test
  README.md             sound-only build, BOM, wiring, setup
  PRD.md                this document
```

Module responsibilities:

- `config.py` — one source of truth for settings, with validation and defaults.
- `camera.py` — background thread reads the camera and always exposes the newest
  frame; the main loop never blocks on capture and never processes stale frames.
- `detector.py` — wraps the model behind one `detect(frame) -> [Detection]` call;
  chooses NCNN/ONNX/PT by config; reads class names from the model.
- `decision.py` — holds the deque-based temporal filter and cooldown, and emits
  high-level events (CONFIRMED, CLEARED).
- `deterrent.py` — the `Deterrent` interface plus the sound+light implementation
  with the anti-habituation logic (randomization, no-repeat, escalation, novelty
  budget). Future water layer implements the same interface.
- `events.py` — structured logging and bounded on-disk frame capture for the
  offline training loop.

## 12. Model strategy

- M1. **Start with a pretrained public model.** Use an existing monkey/primate
  detection model or dataset from a public source (for example Roboflow
  Universe) to get a working detector fast and validate the pipeline. This is
  used once by the builder, not by the device.
- M2. **Move to a custom fine-tune.** Collect ~200-500 local monkey images for
  Nepal species (rhesus macaque, Hanuman langur), all labeled as one `monkey`
  class; the deployed cameras double as the collection tool via FR-L2. Fine-tune
  YOLOv8n and export.
- M3. **Export to NCNN for deployment.** Ship the exported model with the device
  and run it on the Pi 5 CPU (INT8, ~320 px). The device never contacts any
  training service. No hardware accelerator in the base build (see 8.3); the
  backend stays pluggable if one is justified later by measurement.
- M4. **One-time cost only.** Any labeling/training tools (Roboflow free tier,
  CVAT/Label Studio, Colab free GPU) are used by the builder once. The farmer's
  device has zero model-related cost and needs no internet.

## 13. Data and privacy

- Captured frames and logs are stored only on the device SD card.
- Storage is capped; oldest data is pruned automatically.
- Nothing is transmitted off-device. If a future opt-in sync is ever added, it
  must be explicit and off by default.

## 14. Deployment and operations

- A single `install.sh` installs dependencies, copies the default config and
  sounds, and enables the `monkeyguard` systemd service.
- The service starts on boot, restarts on failure, and logs to a rotating file.
- The farmer's only actions are: mount the device, point the camera at the plot,
  power it on. No calibration, no refilling.
- Recovery from power loss is automatic on next power-up.

## 15. Testing and acceptance criteria

- T1. **Simulation smoke test.** With a sample video containing monkeys, the
  pipeline confirms detections and fires the deterrent (audible on a dev
  machine), with correct temporal filtering and cooldown. Runs with the stub or
  a real model.
- T2. **No-hardware dry run.** With no camera and no speaker, the system runs in
  a documented dry-run mode without crashing.
- T3. **Anti-habituation check.** Over many consecutive triggers, no clip repeats
  back to back; volume and timing vary; escalation activates for a sustained
  intruder.
- T4. **Reliability check.** Killing the process restarts it via systemd; pulling
  the camera triggers reconnect, not exit.
- T5. **Cost check.** Final BOM totals <= $55.
- T6. **Detection accuracy (Phase 2).** On local footage, recall and
  false-positive targets from section 5 are met or the model/thresholds are
  retuned.

Acceptance for v2 release: T1-T5 pass, and T6 is measured on real footage with a
documented result.

## 16. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Monkeys habituate to sound | Deterrent stops working | Core anti-habituation logic (FR-R2..R7): variety, randomization, escalation, novelty budget |
| Pi Zero 2 W too slow for reliable detection | Missed monkeys | Low-res inference (320 px), NCNN, threaded capture; Pi 4 as fallback tier |
| Pretrained model weak on local species | Low recall | Custom fine-tune path (M2) using device-captured frames |
| Power interruption in the field | Device offline | Auto-start on boot; documented solar + battery option |
| Sound annoys neighbors / livestock | Complaints | Configurable volume caps, quiet hours, person-aware softening |
| SD card fills with captured frames | Crash | Bounded capture with pruning (FR-L4) |
| No internet at field | Cannot update | Fully offline by design; updates are manual SD swaps if ever needed |

## 17. Roadmap and milestones

- **Phase 1 — Software skeleton (runs in simulation).** New Pi-only codebase:
  config, threaded camera, detector abstraction with a stub model, temporal
  decision, sound+light deterrent with anti-habituation, event logging and frame
  capture. Verifiable on a dev machine with a webcam or test video. Old v1 files
  kept until v2 is proven.
- **Phase 2 — Real detection.** Integrate a pretrained monkey model, add the
  NCNN export path, tune thresholds on sample footage, measure section-5 metrics.
- **Phase 3 — Deployment hardening.** systemd service, watchdog, status LED,
  reconnect logic, install script, sounds library, solar/power notes. Rewrite
  README and BOM for the sound-only build; remove v1 water/Arduino files.
- **Phase 4 — Custom model loop.** Use device-captured frames to fine-tune a
  local model; document the retrain-and-reflash workflow.

## 18. Decisions and remaining questions

Resolved (2026-07-02):

- D1. **Compute:** deploy on **Pi 5**. Software stays portable to Zero 2 W / Pi 4
  for a lower-cost tier. (Accepts the higher unit cost per 8.2.)
- D2. **Accelerator:** **no Coral / Hailo in the base build** (see 8.3). Backend
  kept pluggable; revisit only if Phase 2 CPU-FPS measurements demand it.
- D3. **LED:** part of the **base build**.
- D4. **Quiet hours / night mode:** out of scope for v1.
- D5. **Sound licensing:** ship **CC0 / royalty-free only**, credited in
  `sounds/CREDITS.txt` (FR-L5, FR-L6).
- D6. **Region / target species:** **Nepal.** Primary crop raider is the
  **rhesus macaque** (*Macaca mulatta*); secondary is the **Hanuman / gray
  langur** (*Semnopithecus* spp.); Assam macaque is a minor case. The deterrent
  does not need species discrimination, so both are trained under a single
  `monkey` target class to maximize recall. Per-species labels remain optional
  for logging only.

Still open:

- None blocking. Phase 2 data collection targets rhesus + langur imagery
  (public datasets first, then Nepal-local footage via FR-L2).

## 19. Appendix A — configuration reference (draft)

| Key | Default | Description |
|-----|---------|-------------|
| `camera_id` | 0 | Camera index or device path. |
| `frame_width` / `frame_height` | 640 / 480 | Capture resolution. |
| `infer_size` | 320 | Inference resolution (lower = faster on Zero 2 W). |
| `model_path` | models/monkey.ncnn | Deployed model. |
| `model_backend` | ncnn | ncnn / onnx / pt. |
| `target_classes` | ["monkey"] | Read against model class names. |
| `confidence_threshold` | 0.5 | Minimum detection confidence. |
| `temporal_window` | 5 | Frames looked back. |
| `temporal_required` | 3 | Detections needed within the window. |
| `cooldown_sec` | 3.0 | Minimum seconds between same-level deterrents. |
| `escalate_after_sec` | 6.0 | Persistence before escalation. |
| `volume_min` / `volume_max` | 0.6 / 1.0 | Randomized playback volume range. |
| `sounds_dir` | sounds/ | Deterrent clip library. |
| `led_pin` | 17 | GPIO pin for the LED (BCM). |
| `led_enabled` | true | Use the LED deterrent. |
| `capture_frames` | true | Save confirmed-detection frames for training. |
| `capture_dir` | captures/ | Where frames are saved. |
| `capture_max_files` | 2000 | Prune oldest beyond this. |
| `person_safety` | soften | off / soften / suppress deterrent when a person is present. |
| `quiet_hours` | null | Optional time range with deterrent disabled. |
| `dry_run` | false | Run without speaker/LED/camera hardware. |

## 20. Appendix B — sound library spec (draft)

- Clips stored as short WAV or MP3 files in `sounds/`, grouped by intensity, for
  example `sounds/mild/`, `sounds/strong/`.
- Each clip 1-4 seconds, normalized loudness.
- Minimum recommended: 6+ mild and 4+ strong clips at launch to make repetition
  unlikely.
- Selection rule: never repeat the last clip; pick strong clips for escalation
  and repeat intruders; otherwise pick from mild at randomized volume.
