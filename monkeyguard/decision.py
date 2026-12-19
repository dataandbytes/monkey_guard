"""Decision logic: temporal N-of-M filter + cooldown + escalation state machine.

Feed one observation per processed frame; get back an Action telling the
deterrent what to do. Keeps the pipeline's firing policy in one testable place.
"""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass
from enum import Enum

log = logging.getLogger(__name__)


class State(str, Enum):
    IDLE = "IDLE"
    SUSPECTED = "SUSPECTED"
    CONFIRMED = "CONFIRMED"
    COOLDOWN = "COOLDOWN"


@dataclass
class Action:
    kind: str          # "deter" | "clear" | "none"
    state: State
    level: int = 0     # escalation level for a "deter" (0 = mild, 1 = strong)
    reason: str = ""


class Decision:
    def __init__(self, cfg):
        self.window = cfg.temporal_window
        self.required = cfg.temporal_required
        self.cooldown = cfg.cooldown_sec
        self.escalate_after = cfg.escalate_after_sec
        self.clear_after = cfg.clear_after_sec
        self.person_safety = cfg.person_safety

        self._hist: deque[bool] = deque(maxlen=self.window)
        self._state = State.IDLE
        self._confirmed_since: float | None = None
        self._last_deter = -1e9
        self._last_monkey_seen = -1e9
        self._deterring = False

    @property
    def state(self) -> State:
        return self._state

    def tick(self, now: float, monkey_present: bool, person_present: bool) -> Action:
        self._hist.append(bool(monkey_present))
        count = sum(self._hist)
        confirmed = count >= self.required
        if monkey_present:
            self._last_monkey_seen = now

        # ----- fully cleared -----
        if count == 0:
            was_deterring = self._deterring
            self._state = State.IDLE
            self._confirmed_since = None
            if was_deterring and (now - self._last_monkey_seen) >= self.clear_after:
                self._deterring = False
                return Action("clear", self._state, reason="area clear")
            return Action("none", self._state)

        # ----- some detections, not enough to confirm -----
        if not confirmed:
            self._state = State.SUSPECTED
            return Action("none", self._state, reason=f"{count}/{self.required}")

        # ----- confirmed -----
        if self._confirmed_since is None:
            self._confirmed_since = now
        persistence = now - self._confirmed_since
        level = 1 if persistence >= self.escalate_after else 0

        prefix = ""
        if person_present and self.person_safety != "off":
            if self.person_safety == "suppress":
                self._state = State.CONFIRMED
                return Action("none", self._state, reason="person present: suppressed")
            level = 0  # soften: never escalate while a person is in frame
            prefix = "person present: softened; "

        if (now - self._last_deter) >= self.cooldown:
            self._last_deter = now
            self._deterring = True
            self._state = State.CONFIRMED
            return Action("deter", self._state, level=level,
                          reason=f"{prefix}persistence={persistence:.1f}s level={level}")

        self._state = State.COOLDOWN
        return Action("none", self._state, reason="cooldown")
