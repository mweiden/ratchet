import tempfile
import unittest
from pathlib import Path

from . import _path  # noqa: F401

from config import RatchetConfig


class TestRatchetConfig(unittest.TestCase):
    def _ok(self, **overrides):
        base = dict(
            run_command="echo 1",
            direction="max",
            metric_name="acc",
            report_source="stdout",
        )
        base.update(overrides)
        return RatchetConfig(**base)

    def test_minimal_valid(self):
        c = self._ok()
        self.assertEqual(c.direction, "max")
        self.assertEqual(c.trials, 1)
        self.assertEqual(c.iterations, 20)
        self.assertTrue(c.run_id)
        self.assertTrue(c.created_at)

    def test_invalid_direction(self):
        with self.assertRaises(ValueError):
            self._ok(direction="huh")

    def test_invalid_trials(self):
        with self.assertRaises(ValueError):
            self._ok(trials=0)

    def test_invalid_iterations(self):
        with self.assertRaises(ValueError):
            self._ok(iterations=0)

    def test_invalid_max_crashes(self):
        with self.assertRaises(ValueError):
            self._ok(max_consecutive_crashes=0)

    def test_invalid_patience_negative(self):
        with self.assertRaises(ValueError):
            self._ok(patience=-1)

    def test_patience_zero_allowed(self):
        c = self._ok(patience=0)
        self.assertEqual(c.patience, 0)

    def test_invalid_min_improvement(self):
        with self.assertRaises(ValueError):
            self._ok(min_improvement=-0.1)

    def test_invalid_trial_timeout(self):
        with self.assertRaises(ValueError):
            self._ok(trial_timeout_seconds=0)

    def test_round_trip(self):
        c = self._ok(trials=3, threshold=0.9, instructions="don't touch eval.py")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            c.save(p)
            loaded = RatchetConfig.load(p)
        self.assertEqual(loaded.trials, 3)
        self.assertEqual(loaded.threshold, 0.9)
        self.assertEqual(loaded.instructions, "don't touch eval.py")
        self.assertEqual(loaded.run_id, c.run_id)
        self.assertEqual(loaded.created_at, c.created_at)

    def test_load_ignores_unknown_fields(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text(
                '{"run_command": "x", "direction": "min", "metric_name": "loss", '
                '"report_source": "stdout", "extra_field": "ignored"}'
            )
            loaded = RatchetConfig.load(p)
        self.assertEqual(loaded.direction, "min")


if __name__ == "__main__":
    unittest.main()
