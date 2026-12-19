"""Sound + light deterrent with anti-habituation.

The Deterrent interface lets an optional escalation layer (e.g. water) drop in
later without touching detection or decision code. SoundLightDeterrent is the
v2 implementation:
  - two intensity pools (mild / strong); escalation picks strong
  - never repeats the last clip back to back
  - randomizes volume within a configured range

When no real audio clips are present it falls back to virtual clip names and
just logs, so the anti-habituation behaviour is verifiable in simulation.
"""
from __future__ import annotations

import logging
import random
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

log = logging.getLogger(__name__)

VIRTUAL_MILD = ["dog_bark", "hawk_screech", "human_shout", "tin_clatter", "clap"]
VIRTUAL_STRONG = ["air_horn", "siren", "dog_pack", "loud_bang", "alarm_wail"]

Clip = Tuple[str, Optional[str]]  # (name, path-or-None)


class Led:
    """LED on a GPIO pin. No-ops (with a log line) when GPIO libs are absent,
    e.g. on a dev laptop."""

    def __init__(self, pin: int, enabled: bool):
        self.enabled = enabled
        self._dev = None
        if not enabled:
            return
        try:
            from gpiozero import LED as GpioLED  # type: ignore
            self._dev = GpioLED(pin)
            log.info("LED ready on GPIO %d", pin)
        except Exception as e:  # not on a Pi / no gpio backend
            log.info("LED simulated (%s)", e.__class__.__name__)

    def on(self) -> None:
        if self._dev is not None:
            self._dev.on()
        elif self.enabled:
            log.debug("[LED] on")

    def off(self) -> None:
        if self._dev is not None:
            self._dev.off()
        elif self.enabled:
            log.debug("[LED] off")

    def close(self) -> None:
        try:
            if self._dev is not None:
                self._dev.close()
        except Exception:
            pass


class AudioPlayer:
    """Best-effort cross-platform playback. In dry_run, or for a virtual clip
    with no file, it only logs -- enough to verify the deterrent logic."""

    def __init__(self, dry_run: bool):
        self.dry_run = dry_run

    def play(self, path: Optional[str], name: str, volume: float) -> None:
        if self.dry_run or path is None:
            tag = "" if path else " (virtual)"
            log.info("[audio] %-12s vol=%.2f%s", name, volume, tag)
            return
        log.info("[audio] %-12s vol=%.2f -> %s", name, volume, path)
        try:
            if sys.platform.startswith("win"):
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            elif sys.platform == "darwin":
                subprocess.Popen(["afplay", path])
            else:
                for player in (["paplay", path], ["aplay", path],
                               ["ffplay", "-nodisp", "-autoexit", path]):
                    try:
                        subprocess.Popen(player, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
                        break
                    except FileNotFoundError:
                        continue
        except Exception as e:
            log.warning("audio playback failed (%s); continuing", e)


class Deterrent:
    def trigger(self, level: int) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...


class SoundLightDeterrent(Deterrent):
    def __init__(self, cfg, audio: Optional[AudioPlayer] = None,
                 led: Optional[Led] = None, seed: Optional[int] = None):
        self.vol_min = cfg.volume_min
        self.vol_max = cfg.volume_max
        self.audio = audio or AudioPlayer(cfg.dry_run)
        self.led = led or Led(cfg.led_pin, cfg.led_enabled)
        self._rng = random.Random(seed)
        self._last_name: Optional[str] = None
        self.mild, self.strong = self._load_library(Path(cfg.sounds_dir))

    def _load_library(self, root: Path) -> Tuple[List[Clip], List[Clip]]:
        def scan(sub: str) -> List[Clip]:
            d = root / sub
            if d.is_dir():
                return [(p.stem, str(p)) for p in sorted(d.iterdir())
                        if p.suffix.lower() in {".wav", ".mp3", ".ogg"}]
            return []

        mild, strong = scan("mild"), scan("strong")
        if not mild and not strong:
            log.warning("no clips under %s/; using virtual clips for simulation", root)
            mild = [(n, None) for n in VIRTUAL_MILD]
            strong = [(n, None) for n in VIRTUAL_STRONG]
        return mild, strong

    def trigger(self, level: int) -> None:
        pool = self.strong if level >= 1 else self.mild
        pool = pool or self.mild or self.strong
        choices = [c for c in pool if c[0] != self._last_name] or pool
        name, path = self._rng.choice(choices)
        lo = min(self.vol_min + (0.2 if level >= 1 else 0.0), self.vol_max)
        volume = round(self._rng.uniform(lo, self.vol_max), 2)
        self.led.on()
        self.audio.play(path, name, volume)
        self._last_name = name
        log.info("DETER level=%d clip=%s vol=%.2f", level, name, volume)

    def stop(self) -> None:
        self.led.off()

    def close(self) -> None:
        self.led.off()
        self.led.close()
