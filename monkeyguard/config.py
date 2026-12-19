"""Configuration: a validated dataclass loaded from JSON with sane defaults.

Defaults favour safe simulation (synthetic frames + stub detector) so the
pipeline runs on a dev machine with no hardware. A deployment config.json
overrides source/backend to the real camera and model.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

PERSON_SAFETY_MODES = {"off", "soften", "suppress"}
BACKENDS = {"stub", "pt", "onnx", "ncnn"}


@dataclass
class Config:
    # --- input ---
    source: str = "synthetic"            # "synthetic" | "camera" | <path to video file>
    camera_id: int = 0
    frame_width: int = 640
    frame_height: int = 480
    fps: float = 10.0                     # synthetic source rate / loop pacing hint

    # --- detection ---
    model_backend: str = "stub"           # stub | pt | onnx | ncnn
    model_path: str = "models/monkey.ncnn"
    infer_size: int = 320                 # inference resolution (lower = faster)
    infer_every: int = 1                  # run detector every Nth frame (CPU throttle)
    target_classes: list[str] = field(default_factory=lambda: ["monkey"])
    confidence_threshold: float = 0.5

    # --- decision ---
    temporal_window: int = 5              # frames looked back
    temporal_required: int = 3            # detections needed within the window
    cooldown_sec: float = 3.0             # min seconds between deterrents
    escalate_after_sec: float = 6.0       # persistence before escalation to strong
    clear_after_sec: float = 2.0          # quiet time before declaring the area clear

    # --- deterrent ---
    sounds_dir: str = "sounds"
    volume_min: float = 0.6
    volume_max: float = 1.0
    led_enabled: bool = True
    led_pin: int = 17                     # BCM pin

    # --- safety ---
    person_safety: str = "soften"         # off | soften | suppress

    # --- data capture ---
    capture_frames: bool = True
    capture_dir: str = "captures"
    capture_max_files: int = 2000

    # --- ops ---
    log_file: str = "logs/monkeyguard.log"
    dry_run: bool = False

    def validate(self) -> None:
        errs: list[str] = []
        if self.model_backend not in BACKENDS:
            errs.append(f"model_backend must be one of {sorted(BACKENDS)}")
        if self.person_safety not in PERSON_SAFETY_MODES:
            errs.append(f"person_safety must be one of {sorted(PERSON_SAFETY_MODES)}")
        if self.temporal_window < 1 or self.temporal_required < 1:
            errs.append("temporal_window and temporal_required must be >= 1")
        if self.temporal_required > self.temporal_window:
            errs.append("temporal_required cannot exceed temporal_window")
        if not 0.0 <= self.confidence_threshold <= 1.0:
            errs.append("confidence_threshold must be in [0, 1]")
        if not 0.0 <= self.volume_min <= self.volume_max <= 1.0:
            errs.append("require 0 <= volume_min <= volume_max <= 1")
        if self.infer_every < 1:
            errs.append("infer_every must be >= 1")
        if self.infer_size < 64:
            errs.append("infer_size looks too small (< 64)")
        if errs:
            raise ValueError("Invalid config:\n  - " + "\n  - ".join(errs))


def load_config(path: str | None = None) -> Config:
    known = {f.name for f in fields(Config)}
    data: dict[str, Any] = {}
    if path:
        p = Path(path)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            for u in sorted(set(data) - known):
                log.warning("ignoring unknown config key: %s", u)
            data = {k: v for k, v in data.items() if k in known}
        else:
            log.warning("config file not found: %s (using defaults)", path)
    cfg = Config(**data)
    cfg.validate()
    return cfg
