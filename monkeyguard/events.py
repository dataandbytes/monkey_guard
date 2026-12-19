"""Logging setup + bounded on-disk capture of confirmed-detection frames.

Captured frames and metadata stay on the device and feed the offline training
loop (Phase 4). Storage is capped; oldest records are pruned past the limit.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import time
from pathlib import Path

log = logging.getLogger(__name__)


def setup_logging(log_file: str, level: int = logging.INFO) -> None:
    root = logging.getLogger()
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                            datefmt="%H:%M:%S")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)
    try:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(
            log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except Exception as e:
        log.warning("file logging disabled (%s)", e)


class FrameCapture:
    """Saves a confirmed-detection frame (+ metadata) to a bounded folder."""

    def __init__(self, cfg):
        self.enabled = cfg.capture_frames
        self.dir = Path(cfg.capture_dir)
        self.max_files = cfg.capture_max_files
        if self.enabled:
            self.dir.mkdir(parents=True, exist_ok=True)

    def save(self, frame, detections) -> None:
        if not self.enabled:
            return
        stem = f"{time.strftime('%Y%m%d-%H%M%S')}-{frame.index:06d}"
        meta = {
            "index": frame.index,
            "timestamp": round(frame.timestamp, 3),
            "width": frame.width,
            "height": frame.height,
            "detections": [
                {"class": d.class_name, "conf": round(d.confidence, 3),
                 "box": [round(v, 1) for v in d.box]}
                for d in detections
            ],
        }
        try:
            if frame.data is not None:
                import cv2
                cv2.imwrite(str(self.dir / f"{stem}.jpg"), frame.data)
            (self.dir / f"{stem}.json").write_text(json.dumps(meta), encoding="utf-8")
            self._prune()
        except Exception as e:
            log.warning("frame capture failed (%s)", e)

    def _prune(self) -> None:
        files = sorted(self.dir.glob("*.json"))
        excess = len(files) - self.max_files
        for f in files[:max(0, excess)]:
            f.unlink(missing_ok=True)
            f.with_suffix(".jpg").unlink(missing_ok=True)
