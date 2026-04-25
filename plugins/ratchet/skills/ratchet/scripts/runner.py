"""Run the user's command once, capture the configured report source."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TrialResult:
    returncode: int
    stdout: str
    stderr: str
    report: str
    timed_out: bool


def run_once(
    run_command: str,
    report_source: str,
    cwd: Path,
    timeout_seconds: int | None = None,
) -> TrialResult:
    """Execute the command, return the captured report.

    report_source: "stdout", "stderr", or a path (relative to cwd) read after the run.
    """
    timed_out = False
    try:
        proc = subprocess.run(
            run_command,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        stdout, stderr, rc = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as e:
        timed_out = True
        stdout = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        stderr = e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        rc = -1

    if report_source == "stdout":
        report = stdout
    elif report_source == "stderr":
        report = stderr
    else:
        report_path = (cwd / report_source).resolve()
        try:
            report = report_path.read_text()
        except FileNotFoundError:
            report = ""
    return TrialResult(rc, stdout, stderr, report, timed_out)
