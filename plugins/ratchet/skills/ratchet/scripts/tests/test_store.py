import json
import tempfile
import unittest
from pathlib import Path

from . import _path  # noqa: F401

from config import RatchetConfig
from store import Store


def _config(**overrides):
    base = dict(
        run_command="echo 1",
        direction="max",
        metric_name="acc",
        report_source="stdout",
    )
    base.update(overrides)
    return RatchetConfig(**base)


class TestStore(unittest.TestCase):
    def test_init_creates_layout(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config())
            self.assertTrue(s.config_path.exists())
            self.assertTrue(s.results_path.exists())
            self.assertTrue(s.reports_dir.exists())

    def test_archive_on_reinit(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            cfg1 = _config(run_id="run-A")
            s.init_run(cfg1)
            s.append_record({"iter": 0, "decision": "improve", "avg": 1.0})
            cfg2 = _config(run_id="run-B")
            s.init_run(cfg2)
            archived = s.list_archived_runs()
            self.assertEqual(archived, ["run-A"])
            archived_results = (s.runs_dir / "run-A" / "results.jsonl").read_text()
            self.assertIn('"iter": 0', archived_results)
            # New run starts fresh
            self.assertEqual(s.read_history(), [])

    def test_append_and_read_history(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config())
            s.append_record({"iter": 0, "decision": "improve", "avg": 0.5})
            s.append_record({"iter": 1, "decision": "regress", "avg": 0.4})
            history = s.read_history()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[1]["decision"], "regress")

    def test_current_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config())
            self.assertIsNone(s.read_current())
            s.write_current({"iter": 3, "trial_scores": [0.1]})
            self.assertEqual(s.read_current()["iter"], 3)
            s.clear_current()
            self.assertIsNone(s.read_current())

    def test_save_report(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config())
            p = s.save_report(2, 1, "hello report")
            self.assertTrue(p.exists())
            self.assertIn("iter-0002-trial-01", p.name)
            self.assertEqual(p.read_text(), "hello report")

    def test_state_best_and_consecutive_max(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config(direction="max"))
            s.append_record({"iter": 0, "decision": "improve", "avg": 0.5})
            s.append_record({"iter": 1, "decision": "improve", "avg": 0.7})
            s.append_record({"iter": 2, "decision": "regress", "avg": 0.6})
            s.append_record({"iter": 3, "decision": "regress", "avg": 0.55})
            st = s.state()
        self.assertEqual(st.best_score, 0.7)
        self.assertEqual(st.best_iter, 1)
        self.assertEqual(st.last_score, 0.55)
        self.assertEqual(st.last_iter, 3)
        self.assertEqual(st.consecutive_no_improvement, 2)
        self.assertEqual(st.consecutive_crashes, 0)

    def test_state_best_min_direction(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config(direction="min"))
            s.append_record({"iter": 0, "decision": "improve", "avg": 1.0})
            s.append_record({"iter": 1, "decision": "improve", "avg": 0.5})
            s.append_record({"iter": 2, "decision": "regress", "avg": 0.8})
            st = s.state()
        self.assertEqual(st.best_score, 0.5)
        self.assertEqual(st.best_iter, 1)

    def test_state_consecutive_crashes(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config())
            s.append_record({"iter": 0, "decision": "improve", "avg": 0.5})
            s.append_record({"iter": 1, "decision": "crash", "avg": None})
            s.append_record({"iter": 2, "decision": "crash", "avg": None})
            st = s.state()
        self.assertEqual(st.consecutive_crashes, 2)

    def test_state_crash_resets_on_success(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(Path(d))
            s.init_run(_config())
            s.append_record({"iter": 0, "decision": "crash", "avg": None})
            s.append_record({"iter": 1, "decision": "crash", "avg": None})
            s.append_record({"iter": 2, "decision": "improve", "avg": 0.5})
            st = s.state()
        self.assertEqual(st.consecutive_crashes, 0)


if __name__ == "__main__":
    unittest.main()
