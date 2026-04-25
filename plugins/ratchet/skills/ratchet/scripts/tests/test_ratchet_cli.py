"""End-to-end CLI tests: run ratchet.py as a subprocess against temp git repos."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import _path  # noqa: F401

PY = sys.executable
SCRIPTS_DIR = Path(__file__).resolve().parent.parent
RATCHET = SCRIPTS_DIR / "ratchet.py"


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True)


def _init_git(cwd: Path) -> None:
    _git(cwd, "init", "-q", "-b", "main")
    _git(cwd, "config", "user.email", "test@example.com")
    _git(cwd, "config", "user.name", "Test")
    (cwd / "README.md").write_text("hi\n")
    _git(cwd, "add", "-A")
    _git(cwd, "commit", "-q", "-m", "init")


def _ratchet(cwd: Path, *args: str) -> tuple[int, dict | str, str]:
    proc = subprocess.run(
        [PY, str(RATCHET), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(SCRIPTS_DIR)},
    )
    out: dict | str
    try:
        out = json.loads(proc.stdout) if proc.stdout.strip() else ""
    except json.JSONDecodeError:
        out = proc.stdout
    return proc.returncode, out, proc.stderr


class TestCLI(unittest.TestCase):
    def test_init_refuses_non_git(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            rc, _, err = _ratchet(
                cwd, "init",
                "--run-command", "true",
                "--direction", "max",
                "--metric-name", "x",
                "--report-source", "stdout",
            )
        self.assertNotEqual(rc, 0)
        self.assertIn("git", err.lower())

    def test_init_refuses_dirty_tree(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            (cwd / "dirty.txt").write_text("x")
            rc, _, err = _ratchet(
                cwd, "init",
                "--run-command", "true",
                "--direction", "max",
                "--metric-name", "x",
                "--report-source", "stdout",
            )
        self.assertNotEqual(rc, 0)
        self.assertIn("dirty", err.lower())

    def test_init_then_status(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            rc, out, _ = _ratchet(
                cwd, "init",
                "--run-command", "echo done",
                "--direction", "max",
                "--metric-name", "score",
                "--report-source", "stdout",
                "--trials", "2",
                "--iterations", "5",
                "--instructions", "do not edit eval.py",
            )
            self.assertEqual(rc, 0)
            self.assertTrue(out["ok"])
            rc2, status, _ = _ratchet(cwd, "status")
            self.assertEqual(rc2, 0)
            self.assertEqual(status["iteration_next"], 0)
            self.assertEqual(status["instructions"], "do not edit eval.py")
            self.assertFalse(status["should_stop"])

    def test_full_iteration_flow(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            _ratchet(
                cwd, "init",
                "--run-command", f"{PY} -c \"print('metric=0.5')\"",
                "--direction", "max",
                "--metric-name", "metric",
                "--report-source", "stdout",
                "--trials", "2",
                "--iterations", "3",
            )
            _ratchet(cwd, "record-hypothesis", "baseline")
            rc, out, _ = _ratchet(cwd, "run-trial")
            self.assertEqual(rc, 0)
            self.assertEqual(out["trial_n"], 1)
            self.assertIn("metric=0.5", out["report"])
            rc, out, _ = _ratchet(cwd, "record-score", "0.5")
            self.assertFalse(out["finalized"])
            _ratchet(cwd, "run-trial")
            rc, out, _ = _ratchet(cwd, "record-score", "0.5")
            self.assertTrue(out["finalized"])
            self.assertEqual(out["avg"], 0.5)
            self.assertEqual(out["decision"], "improve")
            rc, out, _ = _ratchet(cwd, "record-decision", "kept", "baseline established")
            self.assertEqual(rc, 0)
            self.assertEqual(out["best_score"], 0.5)

    def test_record_score_rejects_too_many(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            _ratchet(
                cwd, "init",
                "--run-command", "true",
                "--direction", "max",
                "--metric-name", "x",
                "--report-source", "stdout",
                "--trials", "1",
            )
            _ratchet(cwd, "record-hypothesis", "h")
            _ratchet(cwd, "run-trial")
            _ratchet(cwd, "record-score", "0.5")
            rc, _, err = _ratchet(cwd, "record-score", "0.6")
            self.assertNotEqual(rc, 0)
            self.assertIn("already", err.lower())

    def test_crash_budget_stops_run(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            _ratchet(
                cwd, "init",
                "--run-command", "true",
                "--direction", "max",
                "--metric-name", "x",
                "--report-source", "stdout",
                "--max-consecutive-crashes", "2",
                "--iterations", "10",
            )
            _ratchet(cwd, "record-hypothesis", "h0")
            rc, out, _ = _ratchet(cwd, "record-crash", "boom")
            self.assertFalse(out["should_stop"])
            _ratchet(cwd, "record-hypothesis", "h1")
            rc, out, _ = _ratchet(cwd, "record-crash", "boom2")
            self.assertTrue(out["should_stop"])
            self.assertEqual(out["stop_reason"], "crash-budget-exceeded")

    def test_threshold_stops_run(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            _ratchet(
                cwd, "init",
                "--run-command", "true",
                "--direction", "max",
                "--metric-name", "x",
                "--report-source", "stdout",
                "--threshold", "0.4",
                "--iterations", "10",
            )
            _ratchet(cwd, "record-hypothesis", "h")
            _ratchet(cwd, "run-trial")
            _ratchet(cwd, "record-score", "0.5")
            _ratchet(cwd, "record-decision", "kept", "good")
            _, status, _ = _ratchet(cwd, "status")
            self.assertTrue(status["should_stop"])
            self.assertEqual(status["stop_reason"], "threshold-met")

    def test_patience_stops_run(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            _ratchet(
                cwd, "init",
                "--run-command", "true",
                "--direction", "max",
                "--metric-name", "x",
                "--report-source", "stdout",
                "--patience", "2",
                "--iterations", "10",
            )
            # iter 0 baseline (improve), iter 1 regress, iter 2 regress → patience exhausted
            for i, (score, expected_stop) in enumerate([(0.5, False), (0.3, False), (0.2, True)]):
                _ratchet(cwd, "record-hypothesis", f"h{i}")
                _ratchet(cwd, "run-trial")
                _ratchet(cwd, "record-score", str(score))
                _, dec, _ = _ratchet(cwd, "record-decision", "discarded" if i else "kept", "x")
                if i == 2:
                    self.assertTrue(dec["should_stop"])
                    self.assertEqual(dec["stop_reason"], "patience-exhausted")

    def test_list_and_show(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            _init_git(cwd)
            _ratchet(
                cwd, "init",
                "--run-command", "true",
                "--direction", "max",
                "--metric-name", "x",
                "--report-source", "stdout",
            )
            _ratchet(cwd, "record-hypothesis", "h")
            _ratchet(cwd, "run-trial")
            _ratchet(cwd, "record-score", "0.5")
            _ratchet(cwd, "record-decision", "kept", "first")
            _, lst, _ = _ratchet(cwd, "list")
            self.assertIsNotNone(lst["current_run"])
            _, shown, _ = _ratchet(cwd, "show")
            self.assertEqual(len(shown["history"]), 1)
            self.assertEqual(shown["history"][0]["description"], "first")


if __name__ == "__main__":
    unittest.main()
