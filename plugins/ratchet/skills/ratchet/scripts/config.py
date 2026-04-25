"""Run configuration: dataclass + JSON round-trip."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path

VALID_DIRECTIONS = ("max", "min")


@dataclass
class RatchetConfig:
    run_command: str
    direction: str
    metric_name: str
    report_source: str
    trials: int = 1
    iterations: int = 20
    threshold: float | None = None
    critic: bool = False
    max_consecutive_crashes: int = 3
    patience: int = 0
    min_improvement: float = 0.0
    trial_timeout_seconds: int | None = None
    instructions: str = ""
    run_id: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        if self.direction not in VALID_DIRECTIONS:
            raise ValueError(
                f"direction must be one of {VALID_DIRECTIONS}, got {self.direction!r}"
            )
        if self.trials < 1:
            raise ValueError(f"trials must be >= 1, got {self.trials}")
        if self.iterations < 1:
            raise ValueError(f"iterations must be >= 1, got {self.iterations}")
        if self.max_consecutive_crashes < 1:
            raise ValueError(
                f"max_consecutive_crashes must be >= 1, got {self.max_consecutive_crashes}"
            )
        if self.patience < 0:
            raise ValueError(f"patience must be >= 0, got {self.patience}")
        if self.min_improvement < 0:
            raise ValueError(
                f"min_improvement must be >= 0, got {self.min_improvement}"
            )
        if self.trial_timeout_seconds is not None and self.trial_timeout_seconds < 1:
            raise ValueError(
                f"trial_timeout_seconds must be >= 1 or None, got {self.trial_timeout_seconds}"
            )
        if not self.run_id:
            self.run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat()

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json())

    @classmethod
    def load(cls, path: Path) -> RatchetConfig:
        data = json.loads(path.read_text())
        known = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)
