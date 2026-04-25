#!/usr/bin/env python3
"""Ratchet CLI — deterministic state machine for the /ratchet skill.

Subcommands print JSON to stdout. Errors print JSON to stderr and exit nonzero.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from config import RatchetConfig
from decision import classify, evaluate_stop, threshold_met
from runner import run_once
from store import Store

HISTORY_TAIL = 10


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _emit(payload: dict) -> None:
    json.dump(payload, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


def _fail(msg: str, code: int = 1) -> None:
    json.dump({"error": msg}, sys.stderr, indent=2)
    sys.stderr.write("\n")
    sys.exit(code)


def _git_clean(cwd: Path) -> tuple[bool, str]:
    try:
        rev = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(cwd), capture_output=True, text=True,
        )
        if rev.returncode != 0:
            return False, "not a git repository"
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(cwd), capture_output=True, text=True,
        )
        if status.returncode != 0:
            return False, status.stderr.strip() or "git status failed"
        if status.stdout.strip():
            return False, "working tree is dirty; commit or stash before init"
        return True, ""
    except FileNotFoundError:
        return False, "git not found on PATH"


def _stop_verdict(state, config: RatchetConfig, next_iter: int) -> dict:
    verdict = evaluate_stop(
        iteration=next_iter,
        iterations_cap=config.iterations,
        best_score=state.best_score,
        threshold=config.threshold,
        direction=config.direction,
        consecutive_crashes=state.consecutive_crashes,
        max_consecutive_crashes=config.max_consecutive_crashes,
        consecutive_no_improvement=state.consecutive_no_improvement,
        patience=config.patience,
    )
    return {"should_stop": verdict.should_stop, "stop_reason": verdict.stop_reason}


def _next_iter(history: list[dict]) -> int:
    if not history:
        return 0
    return max(rec.get("iter", -1) for rec in history) + 1


# ---------- subcommands ----------

def cmd_init(args: argparse.Namespace) -> None:
    cwd = Path.cwd()
    ok, why = _git_clean(cwd)
    if not ok:
        _fail(f"git preflight failed: {why}")

    instructions = args.instructions or ""
    if args.instructions_file:
        try:
            instructions = Path(args.instructions_file).read_text()
        except OSError as e:
            _fail(f"could not read --instructions-file: {e}")

    config = RatchetConfig(
        run_command=args.run_command,
        direction=args.direction,
        metric_name=args.metric_name,
        report_source=args.report_source,
        trials=args.trials,
        iterations=args.iterations,
        threshold=args.threshold,
        critic=args.critic,
        max_consecutive_crashes=args.max_consecutive_crashes,
        patience=args.patience,
        min_improvement=args.min_improvement,
        trial_timeout_seconds=args.trial_timeout_seconds,
        instructions=instructions,
    )
    store = Store(cwd)
    store.init_run(config)
    _emit({
        "ok": True,
        "run_id": config.run_id,
        "config_path": str(store.config_path),
        "next_iter": 0,
        "message": "ready. iter 0 is the baseline — record-hypothesis 'baseline', then run trials without edits.",
    })


def cmd_status(args: argparse.Namespace) -> None:
    store = Store(Path.cwd())
    if not store.exists():
        _fail("no ratchet run initialized in cwd; call `ratchet.py init`")
    state = store.state()
    cfg = state.config
    history = state.history
    next_iter = _next_iter(history) if state.current is None else state.current["iter"]

    stop = _stop_verdict(state, cfg, next_iter)
    _emit({
        "run_id": cfg.run_id,
        "direction": cfg.direction,
        "metric_name": cfg.metric_name,
        "report_source": cfg.report_source,
        "trials": cfg.trials,
        "iterations": cfg.iterations,
        "threshold": cfg.threshold,
        "patience": cfg.patience,
        "min_improvement": cfg.min_improvement,
        "max_consecutive_crashes": cfg.max_consecutive_crashes,
        "instructions": cfg.instructions,
        "iteration_next": next_iter,
        "best_score": state.best_score,
        "best_iter": state.best_iter,
        "last_score": state.last_score,
        "last_iter": state.last_iter,
        "consecutive_crashes": state.consecutive_crashes,
        "consecutive_no_improvement": state.consecutive_no_improvement,
        "history_tail": history[-HISTORY_TAIL:],
        "history_len": len(history),
        "current": state.current,
        **stop,
    })


def cmd_record_hypothesis(args: argparse.Namespace) -> None:
    store = Store(Path.cwd())
    if not store.exists():
        _fail("no ratchet run initialized")
    state = store.state()
    if state.current is not None:
        _fail(f"iteration {state.current['iter']} is already in progress; finalize it first")

    iter_n = _next_iter(state.history)
    if iter_n >= state.config.iterations + 1:
        _fail("max iterations reached; nothing to do")

    current = {
        "iter": iter_n,
        "hypothesis": args.text,
        "trial_scores": [],
        "started_at": _now(),
    }
    store.write_current(current)
    _emit({
        "ok": True,
        "iter": iter_n,
        "trials_needed": state.config.trials,
    })


def cmd_run_trial(args: argparse.Namespace) -> None:
    cwd = Path.cwd()
    store = Store(cwd)
    if not store.exists():
        _fail("no ratchet run initialized")
    state = store.state()
    cfg = state.config
    current = state.current
    if current is None:
        _fail("no iteration in progress; call record-hypothesis first")
    if len(current["trial_scores"]) >= cfg.trials:
        _fail(f"already have {cfg.trials} scores recorded for this iteration")

    trial_n = len(current["trial_scores"]) + 1
    result = run_once(
        run_command=cfg.run_command,
        report_source=cfg.report_source,
        cwd=cwd,
        timeout_seconds=cfg.trial_timeout_seconds,
    )
    report_path = store.save_report(current["iter"], trial_n, result.report)
    _emit({
        "iter": current["iter"],
        "trial_n": trial_n,
        "of": cfg.trials,
        "metric_name": cfg.metric_name,
        "report": result.report,
        "report_path": str(report_path),
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "message": (
            f"parse the value of '{cfg.metric_name}' from the report. "
            "if found, call record-score <value>; if not, call record-crash <reason>."
        ),
    })


def cmd_record_score(args: argparse.Namespace) -> None:
    store = Store(Path.cwd())
    if not store.exists():
        _fail("no ratchet run initialized")
    state = store.state()
    cfg = state.config
    current = state.current
    if current is None:
        _fail("no iteration in progress")
    if len(current["trial_scores"]) >= cfg.trials:
        _fail("all trials already recorded")

    current["trial_scores"].append(args.value)
    store.write_current(current)

    if len(current["trial_scores"]) < cfg.trials:
        _emit({
            "iter": current["iter"],
            "trials_recorded": len(current["trial_scores"]),
            "of": cfg.trials,
            "finalized": False,
        })
        return

    scores = current["trial_scores"]
    avg = sum(scores) / len(scores)
    decision = classify(avg, state.best_score, cfg.direction, cfg.min_improvement)

    finalized = {
        "iter": current["iter"],
        "hypothesis": current["hypothesis"],
        "trial_scores": scores,
        "avg": avg,
        "decision": decision,
        "kept": None,
        "description": None,
        "sha": None,
        "timestamp": _now(),
    }
    current["finalized"] = finalized
    store.write_current(current)

    next_state_after_record = state
    payload = {
        "iter": current["iter"],
        "trials_recorded": len(scores),
        "of": cfg.trials,
        "finalized": True,
        "trial_scores": scores,
        "avg": avg,
        "decision": decision,
        "best_score": state.best_score,
        "threshold_met": threshold_met(avg, cfg.threshold, cfg.direction),
    }
    payload["message"] = _decision_message(decision, current["iter"])
    _emit(payload)


def _decision_message(decision: str, iter_n: int) -> str:
    if iter_n == 0:
        return "baseline scored. call record-decision kept '<desc>' (with --sha <git-sha>) to log it."
    if decision == "improve":
        return "improved. commit your change and call record-decision kept '<desc>' --sha <new-sha>."
    if decision == "regress":
        return "regression. revert (git reset --hard HEAD~1) and call record-decision discarded '<desc>'."
    return "no change vs best. either keep or discard — call record-decision accordingly."


def cmd_record_crash(args: argparse.Namespace) -> None:
    store = Store(Path.cwd())
    if not store.exists():
        _fail("no ratchet run initialized")
    state = store.state()
    current = state.current
    if current is None:
        _fail("no iteration in progress")

    record = {
        "iter": current["iter"],
        "hypothesis": current["hypothesis"],
        "trial_scores": current["trial_scores"],
        "avg": None,
        "decision": "crash",
        "kept": False,
        "description": args.reason,
        "sha": None,
        "timestamp": _now(),
    }
    store.append_record(record)
    store.clear_current()

    new_state = store.state()
    stop = _stop_verdict(new_state, new_state.config, _next_iter(new_state.history))
    _emit({
        "ok": True,
        "iter": record["iter"],
        "consecutive_crashes": new_state.consecutive_crashes,
        **stop,
    })


def cmd_record_decision(args: argparse.Namespace) -> None:
    store = Store(Path.cwd())
    if not store.exists():
        _fail("no ratchet run initialized")
    state = store.state()
    current = state.current
    if current is None or "finalized" not in current:
        _fail("no finalized iteration to record a decision for; call record-score for all trials first")

    rec = current["finalized"]
    rec["kept"] = (args.action == "kept")
    rec["description"] = args.description
    rec["sha"] = args.sha
    store.append_record(rec)
    store.clear_current()

    new_state = store.state()
    stop = _stop_verdict(new_state, new_state.config, _next_iter(new_state.history))
    _emit({
        "ok": True,
        "iter": rec["iter"],
        "kept": rec["kept"],
        "best_score": new_state.best_score,
        "best_iter": new_state.best_iter,
        "consecutive_no_improvement": new_state.consecutive_no_improvement,
        **stop,
    })


def cmd_list(args: argparse.Namespace) -> None:
    store = Store(Path.cwd())
    runs = store.list_archived_runs()
    current = None
    if store.exists():
        current = store.load_config().run_id
    _emit({"current_run": current, "archived_runs": runs})


def cmd_show(args: argparse.Namespace) -> None:
    store = Store(Path.cwd())
    target = store.dir
    if args.run_id:
        target = store.runs_dir / args.run_id
        if not target.exists():
            _fail(f"run not found: {args.run_id}")
    cfg_path = target / "config.json"
    res_path = target / "results.jsonl"
    config = json.loads(cfg_path.read_text()) if cfg_path.exists() else None
    history: list[dict] = []
    if res_path.exists():
        for line in res_path.read_text().splitlines():
            line = line.strip()
            if line:
                history.append(json.loads(line))
    _emit({"config": config, "history": history})


# ---------- argparse ----------

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ratchet", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("init", help="initialize a new ratchet run in cwd")
    pi.add_argument("--run-command", required=True)
    pi.add_argument("--direction", required=True, choices=("max", "min"))
    pi.add_argument("--metric-name", required=True)
    pi.add_argument("--report-source", required=True,
                    help="'stdout', 'stderr', or a path read after each run")
    pi.add_argument("--trials", type=int, default=1)
    pi.add_argument("--iterations", type=int, default=20)
    pi.add_argument("--threshold", type=float, default=None)
    pi.add_argument("--critic", action="store_true")
    pi.add_argument("--max-consecutive-crashes", type=int, default=3)
    pi.add_argument("--patience", type=int, default=0)
    pi.add_argument("--min-improvement", type=float, default=0.0)
    pi.add_argument("--trial-timeout-seconds", type=int, default=None)
    pi.add_argument("--instructions", default=None)
    pi.add_argument("--instructions-file", default=None)
    pi.set_defaults(func=cmd_init)

    ps = sub.add_parser("status", help="dump current run state")
    ps.set_defaults(func=cmd_status)

    ph = sub.add_parser("record-hypothesis", help="start a new iteration")
    ph.add_argument("text")
    ph.set_defaults(func=cmd_record_hypothesis)

    pr = sub.add_parser("run-trial", help="execute the run-command once, return report")
    pr.set_defaults(func=cmd_run_trial)

    psc = sub.add_parser("record-score", help="record a parsed score for the current trial")
    psc.add_argument("value", type=float)
    psc.set_defaults(func=cmd_record_score)

    pc = sub.add_parser("record-crash", help="record an iteration as a crash")
    pc.add_argument("reason")
    pc.set_defaults(func=cmd_record_crash)

    pd = sub.add_parser("record-decision", help="finalize the current iteration as kept|discarded")
    pd.add_argument("action", choices=("kept", "discarded"))
    pd.add_argument("description")
    pd.add_argument("--sha", default=None)
    pd.set_defaults(func=cmd_record_decision)

    pl = sub.add_parser("list", help="list archived runs")
    pl.set_defaults(func=cmd_list)

    psh = sub.add_parser("show", help="dump config + history for current or archived run")
    psh.add_argument("run_id", nargs="?", default=None)
    psh.set_defaults(func=cmd_show)

    return p


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
