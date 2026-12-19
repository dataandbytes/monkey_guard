"""
MonkeyGuard v2 -- Raspberry Pi vision + sound/light deterrent controller.

Detects monkeys on-device with a pluggable detector, applies a temporal filter,
and drives an anti-habituation sound + LED deterrent. Runs fully offline.

It runs in simulation on a dev machine with no camera, no model, and no audio
hardware:  python pi_detector.py --duration 22
"""
from __future__ import annotations

import argparse
import logging
import time

from monkeyguard.camera import ThreadedCamera, build_source
from monkeyguard.config import load_config
from monkeyguard.decision import Decision
from monkeyguard.detector import build_detector
from monkeyguard.deterrent import SoundLightDeterrent
from monkeyguard.events import FrameCapture, setup_logging

log = logging.getLogger("monkeyguard")


def parse_args():
    p = argparse.ArgumentParser(description="MonkeyGuard v2 detector")
    p.add_argument("--config", help="path to JSON config file")
    p.add_argument("--source", help="override source: synthetic | camera | <video path>")
    p.add_argument("--backend", help="override model_backend: stub | pt | onnx | ncnn")
    p.add_argument("--dry-run", action="store_true", help="no real audio/LED output")
    p.add_argument("--duration", type=float, default=0.0,
                   help="stop after N seconds (0 = run forever)")
    return p.parse_args()


def main():
    args = parse_args()
    cfg = load_config(args.config)
    if args.source:
        cfg.source = args.source
    if args.backend:
        cfg.model_backend = args.backend
    if args.dry_run:
        cfg.dry_run = True
    cfg.validate()

    setup_logging(cfg.log_file)
    log.info("MonkeyGuard v2 starting (source=%s backend=%s dry_run=%s)",
             cfg.source, cfg.model_backend, cfg.dry_run)

    detector = build_detector(cfg)
    camera = ThreadedCamera(build_source(cfg)).start()
    decision = Decision(cfg)
    deterrent = SoundLightDeterrent(cfg)
    capture = FrameCapture(cfg)

    target = {t.lower() for t in cfg.target_classes}  # case-insensitive match
    thr = cfg.confidence_threshold
    last_index = -1
    frame_counter = 0
    last_detections = []
    t_start = time.monotonic()

    try:
        while True:
            if args.duration and (time.monotonic() - t_start) >= args.duration:
                log.info("duration reached; stopping")
                break

            frame = camera.read()
            if frame is None or frame.index == last_index:
                time.sleep(0.005)
                continue
            last_index = frame.index
            frame_counter += 1

            # CPU throttle: only run the detector every Nth new frame
            if frame_counter % cfg.infer_every == 0:
                last_detections = detector.detect(frame)
            detections = last_detections

            monkey = any(d.class_name.lower() in target and d.confidence >= thr for d in detections)
            person = any(d.class_name.lower() == "person" and d.confidence >= thr for d in detections)

            action = decision.tick(time.monotonic(), monkey, person)

            if action.kind == "deter":
                deterrent.trigger(action.level)
                capture.save(frame, detections)
                log.info("state=%s -> DETER (%s)", action.state.value, action.reason)
            elif action.kind == "clear":
                deterrent.stop()
                log.info("state=%s -> CLEAR (%s)", action.state.value, action.reason)

    except KeyboardInterrupt:
        log.info("interrupted; shutting down")
    finally:
        deterrent.close()
        camera.stop()
        detector.close()
        log.info("stopped")


if __name__ == "__main__":
    main()
