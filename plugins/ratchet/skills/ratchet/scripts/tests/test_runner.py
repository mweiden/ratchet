import sys
import tempfile
import unittest
from pathlib import Path

from . import _path  # noqa: F401

from runner import run_once


PY = sys.executable


class TestRunner(unittest.TestCase):
    def test_stdout_capture(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_once(
                run_command=f'{PY} -c "print(\'metric: 0.42\')"',
                report_source="stdout",
                cwd=Path(d),
            )
        self.assertIn("metric: 0.42", r.report)
        self.assertEqual(r.returncode, 0)
        self.assertFalse(r.timed_out)

    def test_stderr_capture(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_once(
                run_command=f'{PY} -c "import sys; sys.stderr.write(\'loss=1.5\\n\')"',
                report_source="stderr",
                cwd=Path(d),
            )
        self.assertIn("loss=1.5", r.report)

    def test_file_capture(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            cmd = f'{PY} -c "open(\'out.txt\',\'w\').write(\'score=7\\n\')"'
            r = run_once(run_command=cmd, report_source="out.txt", cwd=cwd)
        self.assertIn("score=7", r.report)

    def test_missing_file_returns_empty(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_once(
                run_command=f'{PY} -c "pass"',
                report_source="nope.txt",
                cwd=Path(d),
            )
        self.assertEqual(r.report, "")

    def test_nonzero_exit_still_returns(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_once(
                run_command=f'{PY} -c "import sys; print(\'x\'); sys.exit(2)"',
                report_source="stdout",
                cwd=Path(d),
            )
        self.assertEqual(r.returncode, 2)
        self.assertIn("x", r.report)

    def test_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_once(
                run_command=f'{PY} -c "import time; time.sleep(5)"',
                report_source="stdout",
                cwd=Path(d),
                timeout_seconds=1,
            )
        self.assertTrue(r.timed_out)


if __name__ == "__main__":
    unittest.main()
