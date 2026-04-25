"""Filesystem-backed state: config + results.jsonl + in-progress iteration buffer."""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from config import RatchetConfig


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class RunState:
    config: RatchetConfig
    history: list[dict]
    current: dict | None
    best_score: float | None
    best_iter: int | None
    last_score: float | None
    last_iter: int | None
    consecutive_crashes: int
    consecutive_no_improvement: int


class Store:
    """Owns `.ratchet/` directory inside the working dir."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.dir = root / ".ratchet"
        self.config_path = self.dir / "config.json"
        self.results_path = self.dir / "results.jsonl"
        self.current_path = self.dir / "current.json"
        self.runs_dir = self.dir / "runs"
        self.reports_dir = self.dir / "reports"

    def exists(self) -> bool:
        return self.config_path.exists()

    def init_run(self, config: RatchetConfig) -> None:
        if self.exists():
            self._archive_current()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        config.save(self.config_path)
        self.results_path.write_text("")
        if self.current_path.exists():
            self.current_path.unlink()

    def _archive_current(self) -> None:
        prior = RatchetConfig.load(self.config_path)
        dest = self.runs_dir / prior.run_id
        dest.mkdir(parents=True, exist_ok=True)
        for name in ("config.json", "results.jsonl", "current.json"):
            src = self.dir / name
            if src.exists():
                shutil.copy2(src, dest / name)
        if self.reports_dir.exists():
            archived_reports = dest / "reports"
            if archived_reports.exists():
                shutil.rmtree(archived_reports)
            shutil.copytree(self.reports_dir, archived_reports)
            shutil.rmtree(self.reports_dir)

    def load_config(self) -> RatchetConfig:
        return RatchetConfig.load(self.config_path)

    def read_history(self) -> list[dict]:
        if not self.results_path.exists():
            return []
        out = []
        for line in self.results_path.read_text().splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def append_record(self, record: dict) -> None:
        with self.results_path.open("a") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")

    def read_current(self) -> dict | None:
        if not self.current_path.exists():
            return None
        return json.loads(self.current_path.read_text())

    def write_current(self, current: dict) -> None:
        self.current_path.write_text(json.dumps(current, sort_keys=True, indent=2))

    def clear_current(self) -> None:
        if self.current_path.exists():
            self.current_path.unlink()

    def save_report(self, iteration: int, trial: int, report: str) -> Path:
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        path = self.reports_dir / f"iter-{iteration:04d}-trial-{trial:02d}.txt"
        path.write_text(report)
        return path

    def list_archived_runs(self) -> list[str]:
        if not self.runs_dir.exists():
            return []
        return sorted(p.name for p in self.runs_dir.iterdir() if p.is_dir())

    def state(self) -> RunState:
        config = self.load_config()
        history = self.read_history()
        current = self.read_current()
        best_score: float | None = None
        best_iter: int | None = None
        last_score: float | None = None
        last_iter: int | None = None
        consecutive_crashes = 0
        consecutive_no_improvement = 0

        for rec in history:
            if rec.get("decision") == "crash":
                consecutive_crashes += 1
                consecutive_no_improvement += 1
                continue
            consecutive_crashes = 0
            avg = rec.get("avg")
            if avg is None:
                continue
            last_score = avg
            last_iter = rec.get("iter")
            if rec.get("decision") == "improve" or best_score is None:
                if best_score is None or _better(avg, best_score, config.direction):
                    best_score = avg
                    best_iter = rec.get("iter")
                    consecutive_no_improvement = 0
                else:
                    consecutive_no_improvement += 1
            else:
                consecutive_no_improvement += 1

        return RunState(
            config=config,
            history=history,
            current=current,
            best_score=best_score,
            best_iter=best_iter,
            last_score=last_score,
            last_iter=last_iter,
            consecutive_crashes=consecutive_crashes,
            consecutive_no_improvement=consecutive_no_improvement,
        )


def _better(a: float, b: float, direction: str) -> bool:
    return a > b if direction == "max" else a < b
