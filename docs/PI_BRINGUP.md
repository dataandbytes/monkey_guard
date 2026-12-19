# MonkeyGuard v2 — Raspberry Pi 5 Bring-Up Runbook

End-to-end: flash the Pi, copy the deploy bundle, measure real on-device FPS,
then run the deterrent live. This is the practical companion to
[handoff.md](../handoff.md) §5–6 and the PRD.

> Scope of this runbook: **bring-up + the real FPS measurement** only.
> Hardening (systemd auto-start, watchdog, `install.sh`, camera reopen fix, real
> CC0 sound clips) is deferred to a later Phase 3 pass.

Everything below assumes you built the bundle on the dev machine first:
```bash
# dev machine (Git Bash)
bash scripts/bundle_for_pi.sh
```
That produces `dist/monkeyguard-pi.tar.gz`.

---

## 0. What's in the bundle

```
monkeyguard-pi/
  pi_detector.py              main loop
  monkeyguard/                config, camera, detector, decision, deterrent, events
  config.json                 deployment config (source=camera, backend=ncnn)
  models/monkey_ncnn_model/   self-contained NCNN model (~12 MB)
  sounds/                     CREDITS.txt + empty mild/ strong/ (virtual fallback)
  scripts/smoke_detect.py     detection + FPS check
  sample_images/              ~50 monkey test images for the FPS run
  requirements-pi.txt         Pi runtime deps
  docs/PI_BRINGUP.md          this file
```

Nothing else is needed on the Pi (no `dataset/`, no `.venv/`, no `train/`).

---

## 1. Flash Raspberry Pi OS

Use the **Raspberry Pi Imager** (https://www.raspberrypi.com/software/).

- **OS:** Raspberry Pi OS **Bookworm, 64-bit** (aarch64). The aarch64 kernel is
  required for the NCNN / PyTorch wheels ultralytics depends on. Do not pick the
  32-bit image.
- **Storage:** a 16 GB+ microSD card.

Before writing, click the **gear / "Edit settings"** button and set:
- **Hostname:** e.g. `monkeyguard` (so it shows as `monkeyguard.local`).
- **Enable SSH:** on, "Use password authentication".
- **Set username and password:** e.g. `pi` / `<your-password>`. (You can also
  keep the older default and change it on first boot, but setting it here avoids
  the well-known-default problem.)
- **Configure wireless LAN:** your SSID + password, with the correct country
  code (so the Pi joins Wi-Fi on first boot with no monitor/keyboard needed).
- **Locale:** your timezone + keyboard.

Write the card, put it in the Pi, power on.

**Success:** after ~1–2 min the Pi is on your network. Skip to step 2.

---

## 2. SSH in

```bash
# from the dev machine (or any machine on the same network)
ssh pi@monkeyguard.local
# if .local doesn't resolve, find the Pi's IP from your router, then:
#   ssh pi@<PI_IP>
```

On first login, change the password if you didn't set it in the Imager:
```bash
passwd
```

Confirm the OS and arch (sanity check for step 4):
```bash
cat /etc/os-release | grep PRETTY_NAME     # expect ...GNU/Linux 12 (bookworm)
uname -m                                   # expect aarch64
```

**Success:** you're in, Bookworm, `aarch64`.

---

## 3. Copy + extract the bundle

From your **dev machine** (leave the SSH session or use a second terminal):
```bash
scp dist/monkeyguard-pi.tar.gz pi@monkeyguard.local:~/
```

Back **on the Pi**:
```bash
cd ~
tar xzf monkeyguard-pi.tar.gz      # creates ~/monkeyguard-pi/
cd monkeyguard-pi
ls -la                              # should match section 0 above
```

**Success:** `pi_detector.py`, `monkeyguard/`, `models/monkey_ncnn_model/`,
`sample_images/`, etc. are all present.

---

## 4. Create the venv and install deps

```bash
cd ~/monkeyguard-pi
sudo apt update && sudo apt install -y python3-venv
python3 -m venv .venv
source .venv/bin/activate
python -V                           # expect Python 3.11.x
pip install --upgrade pip
pip install -r requirements-pi.txt
```

This pulls `ultralytics` (which brings a CPU-only aarch64 PyTorch wheel) and
`gpiozero`. It can take a few minutes on first run.

> **TLS-intercepting networks only:** if pip fails certificate verification
> (corporate / MITM proxy — the dev machine hits this), add to each pip call:
> `--use-feature=truststore`. A normal home Pi does **not** need this.

**Success:** `pip list | grep ultralytics` shows ultralytics and torch, and
`python -c "import gpiozero"` does not error.

---

## 5. Measure the real Pi 5 FPS  ⬅ the key number

This is the open item from handoff §6 — the measurement that finalizes the
no-accelerator decision (PRD D2). The bundled `sample_images/` (~50 real monkey
frames) give a stable average.

```bash
cd ~/monkeyguard-pi
source .venv/bin/activate
python scripts/smoke_detect.py \
  --model models/monkey_ncnn_model \
  --source sample_images \
  --imgsz 320
```

Expected output shape:
```
[+] model classes: ['monkey']
[+] frames: 50
[+] frames with a monkey (conf>=0.5): <n> (<pct>%)
[+] speed: <FPS> FPS  (<ms> ms/frame) at imgsz=320
```

### 📝 Record this
- **FPS:** ____    **ms/frame:** ____
- **detection rate on sample images:** ____%

**Expectation** (per handoff): the dev machine's i9 CPU hit ~95 FPS @320px; the
Pi 5 should clear the 1–3 FPS deterrent requirement by a wide margin. As long as
the number is comfortably above 3 FPS, **no Coral / Hailo accelerator is needed**
and decision D2 stands. Record the result in `handoff.md` §6.

If FPS is unexpectedly low (< ~5), check `nproc` / `vcgencmd measure_temp`
(thermal throttle) and confirm you're on the 64-bit image before reconsidering
an accelerator.

---

## 6. Live dry-run (watch logs, no sound / no LED)

Before driving real hardware, run dry to confirm the loop and class matching:

```bash
cd ~/monkeyguard-pi
source .venv/bin/activate

# No camera wired yet? Point at the sample images as a one-off via the detector
# smoke test (step 5), OR run the loop against a webcam if you have one:
python pi_detector.py --dry-run
```

(With no camera connected this will log "could not open source" and retry; that's
expected — see step 8. If you want to exercise the loop logic on the Pi without
any camera, you can also run the simulation config copied from dev, but the
bring-up bundle ships the deployment config, so prefer a real webcam here.)

**Success:** the loop starts, logs the source/backend, and you see periodic
state lines. No crash.

---

## 7. Live run (real audio + LED)

Wire per PRD §8 / handoff §5a first:
- USB camera (or Pi Camera) → Pi.
- Speaker: USB speaker, or PAM8403 amp + speaker on 3.5mm / I2S.
- LED + resistor on **GPIO 17** (BCM), set by `led_pin` in `config.json`.

```bash
cd ~/monkeyguard-pi
source .venv/bin/activate

# first connection uses the bundle's config.json (source=camera, backend=ncnn)
python pi_detector.py
```

Notes:
- `config.json` already points at `models/monkey_ncnn_model` with `camera_id: 0`.
- Until real CC0 clips are added under `sounds/mild/` and `sounds/strong/`, the
  deterrent uses **virtual** clip names (just logs `[audio] <name> vol=…`) — the
  LED still fires for real. Adding clips is a later pass.
- Stop with `Ctrl-C`.

**Success:** with a monkey (or test video) in frame, you see `DETER level=…`
log lines, the LED lights, and — once clips are added — sound plays. Clips never
repeat back to back and volume varies (anti-habituation).

---

## 8. Troubleshooting

**Camera won't open (`could not open source 0`):**
- USB webcam: try `camera_id` 1, 2 in `config.json`. List devices with
  `ls /dev/video*` and `v4l2-ctl --list-devices` (`sudo apt install v4l-utils`).
- Pi Camera module (CSI): on Bookworm it's handled by `libcamera`; OpenCV's
  `VideoCapture(0)` may need `libcamerify` or the camera's `--to` path. Easiest
  fix for OpenCV: run `sudo apt install libcamera-apps` and launch with
  `libcamerify python pi_detector.py` so `/dev/video*` is exposed to V4L2.

**No audio device / no sound:**
- `aplay -l` should list a device. USB speakers may need `sudo raspi-config` →
  Audio out → the USB device. The player tries `paplay` → `aplay` → `ffplay`.

**GPIO permission denied (LED):**
- Add your user to the gpio group and re-login:
  `sudo usermod -aG gpio pi`, then log out and back in. On Bookworm,
  `gpiozero` normally "just works"; if not, run a quick
  `python -c "from gpiozero import LED; LED(17).on()"` test.

**NCNN load error / missing ncnn:**
- ultralytics should pull ncnn support; if it didn't, inside the venv run
  `pip install ncnn` and retry. Confirm the model dir is intact:
  `ls models/monkey_ncnn_model/` should show `model.ncnn.bin`,
  `model.ncnn.param`, `metadata.yaml`.

**FPS lower than expected:**
- Confirm 64-bit OS: `uname -m` → `aarch64`.
- Check throttling: `vcgencmd measure_temp`; if > 80°C, improve cooling.
- Confirm the model is the 320px NCNN export (`--imgsz 320`), not the larger
  `.pt` or `.onnx`.

---

After step 5 is done and the FPS number is recorded, the next pass is the
Phase 3 hardening listed in handoff §5f (`install.sh`, systemd service,
watchdog, camera reopen fix, real sound clips).
