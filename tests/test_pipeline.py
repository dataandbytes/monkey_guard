"""Phase 1 unit tests. Pure stdlib (unittest) -- no third-party deps needed.

Run from the repo root:
    python -m unittest discover -s tests -v
"""
import unittest

from monkeyguard.config import Config, load_config
from monkeyguard.decision import Decision, State
from monkeyguard.deterrent import SoundLightDeterrent


def sim_cfg(**over) -> Config:
    cfg = Config(source="synthetic", model_backend="stub", dry_run=True,
                 led_enabled=False, sounds_dir="__none__")
    for k, v in over.items():
        setattr(cfg, k, v)
    cfg.validate()
    return cfg


class TestConfig(unittest.TestCase):
    def test_defaults_valid(self):
        Config().validate()  # must not raise

    def test_bad_temporal(self):
        with self.assertRaises(ValueError):
            Config(temporal_required=6, temporal_window=5).validate()

    def test_bad_volume(self):
        with self.assertRaises(ValueError):
            Config(volume_min=0.9, volume_max=0.5).validate()

    def test_bad_backend(self):
        with self.assertRaises(ValueError):
            Config(model_backend="magic").validate()


class TestDecision(unittest.TestCase):
    def _confirm(self, d: Decision, t0: float):
        """Drive 3 monkey frames to reach CONFIRMED; return the deter Action."""
        d.tick(t0 + 0.0, True, False)
        d.tick(t0 + 0.1, True, False)
        return d.tick(t0 + 0.2, True, False)

    def test_temporal_filter_needs_three(self):
        d = Decision(sim_cfg())
        self.assertEqual(d.tick(0.0, True, False).kind, "none")   # 1/3
        self.assertEqual(d.tick(0.1, True, False).kind, "none")   # 2/3
        self.assertEqual(d.state, State.SUSPECTED)
        self.assertEqual(d.tick(0.2, True, False).kind, "deter")  # 3/3

    def test_cooldown_blocks_second_fire(self):
        d = Decision(sim_cfg(cooldown_sec=3.0))
        self.assertEqual(self._confirm(d, 0.0).kind, "deter")
        # still confirmed but within cooldown -> no new deter
        self.assertEqual(d.tick(0.3, True, False).kind, "none")
        self.assertEqual(d.state, State.COOLDOWN)
        # after cooldown -> fires again
        self.assertEqual(d.tick(3.5, True, False).kind, "deter")

    def test_escalation_after_persistence(self):
        d = Decision(sim_cfg(cooldown_sec=1.0, escalate_after_sec=5.0))
        self.assertEqual(self._confirm(d, 0.0).level, 0)          # mild first
        a = d.tick(6.0, True, False)                              # persistent
        self.assertEqual(a.kind, "deter")
        self.assertEqual(a.level, 1)                             # escalated

    def test_person_safety_soften_caps_level(self):
        d = Decision(sim_cfg(cooldown_sec=1.0, escalate_after_sec=5.0,
                             person_safety="soften"))
        self._confirm(d, 0.0)
        a = d.tick(6.0, True, True)   # would escalate, but person present
        self.assertEqual(a.kind, "deter")
        self.assertEqual(a.level, 0)  # softened back to mild

    def test_person_safety_suppress_blocks_fire(self):
        d = Decision(sim_cfg(person_safety="suppress"))
        a = self._confirm_with_person(d)
        self.assertEqual(a.kind, "none")

    def _confirm_with_person(self, d: Decision):
        d.tick(0.0, True, True)
        d.tick(0.1, True, True)
        return d.tick(0.2, True, True)

    def test_clear_after_monkey_leaves(self):
        d = Decision(sim_cfg(temporal_window=3, temporal_required=2, clear_after_sec=1.0))
        d.tick(0.0, True, False)
        d.tick(0.1, True, False)      # confirmed -> deter
        # monkey gone; drain the window, then wait past clear_after
        d.tick(2.0, False, False)
        d.tick(2.1, False, False)
        a = d.tick(2.2, False, False)  # window all False, quiet > 1s
        self.assertEqual(a.kind, "clear")
        self.assertEqual(d.state, State.IDLE)


class TestDeterrentAntiHabituation(unittest.TestCase):
    def test_no_back_to_back_repeat_and_volume_range(self):
        cfg = sim_cfg(volume_min=0.6, volume_max=1.0)
        det = SoundLightDeterrent(cfg, seed=123)  # uses virtual clips (empty dir)
        names, vols = [], []
        orig = det.audio.play

        def spy(path, name, volume):
            names.append(name)
            vols.append(volume)
            orig(path, name, volume)

        det.audio.play = spy
        for _ in range(30):
            det.trigger(level=0)

        for a, b in zip(names, names[1:]):
            self.assertNotEqual(a, b, "a clip repeated back to back")
        for v in vols:
            self.assertGreaterEqual(v, 0.6)
            self.assertLessEqual(v, 1.0)

    def test_escalation_uses_strong_pool(self):
        cfg = sim_cfg()
        det = SoundLightDeterrent(cfg, seed=1)
        strong_names = {n for n, _ in det.strong}
        det.trigger(level=1)
        self.assertIn(det._last_name, strong_names)


if __name__ == "__main__":
    unittest.main()
