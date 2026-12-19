"""Frame sources + a threaded grabber that always holds the latest frame.

The synthetic source needs no camera and no third-party deps, so the whole
pipeline runs in simulation. The OpenCV source (webcam index or video path)
imports cv2 lazily and reconnects on read failure.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional

log = logging.getLogger(__name__)


@dataclass
class Frame:
    index: int
    timestamp: float          # seconds since source start
    width: int
    height: int
    data: Any = None          # ndarray for a real camera/video; None for synthetic


class FrameSource:
    """read() returns a Frame, or None on transient failure / exhaustion."""

    def read(self) -> Optional[Frame]:
        raise NotImplementedError

    def close(self) -> None:
        pass


class SyntheticSource(FrameSource):
    """Blank frames at a target rate. No camera or extra dependencies required."""

    def __init__(self, width: int, height: int, fps: float = 10.0):
        self.width = width
        self.height = height
        self.period = 1.0 / max(fps, 0.1)
        self._i = 0
        self._t0 = time.monotonic()
        self._next = self._t0

    def read(self) -> Optional[Frame]:
        now = time.monotonic()
        if now < self._next:
            time.sleep(self._next - now)
        self._next += self.period
        frame = Frame(self._i, time.monotonic() - self._t0, self.width, self.height, None)
        self._i += 1
        return frame


class OpenCVSource(FrameSource):
    """Webcam (int index) or video file (path). cv2 is imported lazily."""

    def __init__(self, spec, width: int, height: int):
        import cv2  # noqa: F401  (lazy: only needed for real capture)
        self._cv2 = cv2
        self.spec = spec
        self.width = width
        self.height = height
        self._t0 = time.monotonic()
        self._i = 0
        self._cap = None
        self._open()

    def _open(self) -> None:
        cv2 = self._cv2
        self._cap = cv2.VideoCapture(self.spec)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if not self._cap.isOpened():
            log.error("could not open source %r", self.spec)

    def read(self) -> Optional[Frame]:
        if self._cap is None:
            return None
        ok, data = self._cap.read()
        if not ok:
            log.warning("frame read failed from %r; attempting reopen", self.spec)
            self._cap.release()
            time.sleep(0.5)
            self._open()
            return None
        h, w = data.shape[:2]
        frame = Frame(self._i, time.monotonic() - self._t0, w, h, data)
        self._i += 1
        return frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()


class ThreadedCamera:
    """Runs a FrameSource in a background thread and always exposes the newest
    frame, so the main loop never processes a stale buffered frame."""

    def __init__(self, source: FrameSource):
        self._source = source
        self._lock = threading.Lock()
        self._latest: Optional[Frame] = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> "ThreadedCamera":
        self._thread.start()
        return self

    def _run(self) -> None:
        while not self._stop.is_set():
            frame = self._source.read()
            if frame is None:
                time.sleep(0.02)
                continue
            with self._lock:
                self._latest = frame

    def read(self) -> Optional[Frame]:
        with self._lock:
            return self._latest

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)
        self._source.close()


def build_source(cfg) -> FrameSource:
    if cfg.source == "synthetic":
        return SyntheticSource(cfg.frame_width, cfg.frame_height, cfg.fps)
    if cfg.source == "camera":
        return OpenCVSource(cfg.camera_id, cfg.frame_width, cfg.frame_height)
    return OpenCVSource(cfg.source, cfg.frame_width, cfg.frame_height)  # treat as a path
