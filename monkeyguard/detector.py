"""Detectors behind one interface: detect(frame) -> [Detection].

StubDetector runs a scripted scenario for simulation (no camera, no model).
UltralyticsDetector wraps a real YOLO model (pt/onnx/ncnn) and, importantly,
reads class names from the model itself -- fixing v1's fatal assumption that
COCO contains a "monkey" class (it does not).
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from typing import List, Optional, Sequence

log = logging.getLogger(__name__)


@dataclass
class Detection:
    class_name: str
    confidence: float
    box: tuple  # (x1, y1, x2, y2) in pixels

    @property
    def cx(self) -> float:
        return (self.box[0] + self.box[2]) / 2.0

    @property
    def cy(self) -> float:
        return (self.box[1] + self.box[3]) / 2.0


class Detector:
    class_names: Sequence[str] = ()

    def detect(self, frame) -> List[Detection]:
        raise NotImplementedError

    def close(self) -> None:
        pass


@dataclass
class StubEvent:
    start: float
    end: float
    class_name: str
    conf: float = 0.85


class StubDetector(Detector):
    """Scripted detector for simulation. Emits detections on a timeline (seconds
    from source start). The default scenario exercises the whole pipeline:
      2-5s   monkey passes briefly        -> one deterrent
      9-20s  monkey lingers               -> escalation to 'strong'
      13-16s person overlaps the monkey   -> safety softening
    """

    DEFAULT_SCENARIO = [
        StubEvent(2.0, 5.0, "monkey", 0.82),
        StubEvent(9.0, 20.0, "monkey", 0.88),
        StubEvent(13.0, 16.0, "person", 0.90),
    ]

    def __init__(self, scenario: Optional[Sequence[StubEvent]] = None, seed: int = 0):
        self.scenario = list(scenario) if scenario else list(self.DEFAULT_SCENARIO)
        self.class_names = sorted({e.class_name for e in self.scenario} | {"monkey", "person"})
        self._rng = random.Random(seed)

    def detect(self, frame) -> List[Detection]:
        t = frame.timestamp
        out: List[Detection] = []
        for e in self.scenario:
            if e.start <= t < e.end:
                conf = max(0.0, min(1.0, e.conf + self._rng.uniform(-0.03, 0.03)))
                w, h = frame.width, frame.height
                bw, bh = w * 0.2, h * 0.3
                cx = w * (0.4 + 0.2 * self._rng.random())
                cy = h * (0.4 + 0.2 * self._rng.random())
                box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
                out.append(Detection(e.class_name, conf, box))
        return out


class UltralyticsDetector(Detector):
    """Real detector for Phase 2 on. Loads a YOLO model via Ultralytics; the
    backend (pt/onnx/ncnn) is chosen by the model file/path."""

    def __init__(self, model_path: str, infer_size: int = 320):
        from ultralytics import YOLO  # lazy: not needed for simulation
        self._model = YOLO(model_path)
        self.infer_size = infer_size
        names = self._model.names
        self.class_names = [names[i] for i in range(len(names))]

    def detect(self, frame) -> List[Detection]:
        if frame.data is None:
            return []
        res = self._model(frame.data, imgsz=self.infer_size, verbose=False)[0]
        out: List[Detection] = []
        for b in res.boxes:
            cid = int(b.cls[0])
            conf = float(b.conf[0])
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            out.append(Detection(self._model.names[cid], conf, (x1, y1, x2, y2)))
        return out


def build_detector(cfg) -> Detector:
    if cfg.model_backend == "stub":
        log.info("using StubDetector (simulation)")
        return StubDetector()
    log.info("loading model %s (backend=%s)", cfg.model_path, cfg.model_backend)
    return UltralyticsDetector(cfg.model_path, cfg.infer_size)
