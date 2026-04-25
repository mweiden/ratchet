---
name: ratchet
description: Iteratively optimize the result of a user-supplied command by editing code, running trials, and keeping changes that improve the metric.
disable-model-invocation: true
---

# /ratchet

Generalized autoresearch. The user names a metric and a command that emits it; you iteratively edit the workspace to improve that metric. Python (`scripts/ratchet.py`) owns all loop control, averaging, and stop logic — your job is hypothesis design, code edits, and (on regression) reverts.

**Script path** (use literally — env var is set by Claude Code):

```
$CLAUDE_PLUGIN_ROOT/skills/ratchet/scripts/ratchet.py
```

Alias it once at the top of the run for brevity:

```
RATCHET="python3 \"$CLAUDE_PLUGIN_ROOT/skills/ratchet/scripts/ratchet.py\""
```

All subcommands print JSON to stdout. Read it.

## Universal integrity rules — non-negotiable

Read `instructions/integrity.md` once at the start of every run and treat it as binding. Brief summary: edit the *subject under optimization*, never the *evaluation harness*. Never edit `.ratchet/` or any path the user marks off-limits.

Then read the user's `--instructions` (echoed in `status`) — those layer on top of the universal rules and bind for this run specifically.

## Args (parsed from the slash-command body)

| flag | required | notes |
|---|---|---|
| `--run-command` | yes | shell command that produces the report |
| `--direction max\|min` | yes | optimization direction |
| `--metric-name` | yes | label of the metric inside the report (you parse it out) |
| `--report-source stdout\|stderr\|<path>` | yes | where the report appears after each run |
| `--trials N` | no (default 1) | per-iteration trials, averaged |
| `--iterations N` | no (default 20) | hard cap |
| `--threshold F` | no | early stop when best score crosses this |
| `--patience K` | no (default 0=off) | stop after K iterations without improvement |
| `--min-improvement F` | no (default 0) | required margin over current best to count as "improve" |
| `--max-consecutive-crashes N` | no (default 3) | hard stop on N crashes in a row |
| `--trial-timeout-seconds N` | no | per-trial wall-clock cap |
| `--critic` | no flag | enable two-proposer + judge mode (read `instructions/critic-mode.md`) |
| `--instructions "<text>"` or `--instructions-file <path>` | no | user-supplied integrity rules for this run |

## Main loop

```
1. $RATCHET init <args>          # validates clean git tree, saves config
2. Read instructions/integrity.md
3. ITERATION 0 (baseline): no edits.
   $RATCHET record-hypothesis "baseline (no edits)"
   loop trials × times:
     $RATCHET run-trial            → returns {report, trial_n, of}
     parse <metric_name> from report.report
     $RATCHET record-score <value>  (or record-crash <reason> on parse failure)
   $RATCHET record-decision kept "baseline" --sha $(git rev-parse --short HEAD)
4. ITERATION 1+:
   a. $RATCHET status                # read history_tail, best, instructions, should_stop
   b. if should_stop: stop and report (see "Stopping" below)
   c. design ONE change. cite relevant history entries.
      if --critic: read instructions/critic-mode.md and follow it instead of editing directly.
   d. $RATCHET record-hypothesis "<short, falsifiable claim>"
   e. apply edit; git add -A; git commit -m "<hypothesis>"
   f. loop trials × times: run-trial → parse → record-score (or record-crash)
   g. on the final record-score, response includes {decision, threshold_met}.
      if decision == "regress":
        git reset --hard HEAD~1
        $RATCHET record-decision discarded "<one-line outcome>"
      else (improve | no-change):
        $RATCHET record-decision kept "<one-line outcome>" --sha $(git rev-parse --short HEAD)
        on no-change: still kept (no reason to revert), but flag in description.
   h. response from record-decision includes should_stop. if true, stop.
5. Goto 4.
```

## Parsing the metric

Each `run-trial` returns `report` (the captured text). Find the value of `<metric_name>` in it. The format is whatever the user's command produces — a line like `accuracy: 0.873`, a JSON blob, a CSV row, etc. Be robust to formatting variation. If the metric is genuinely missing or unparseable, that's a crash — call `record-crash <reason>` and move on.

If the report contains *multiple* candidate values (e.g., per-step logs), use the final/summary value. Never pick the best — that's cheating against the harness.

## Stopping

When `should_stop` is true, do not start a new iteration. Print a final summary:

- best score and which iteration found it
- total iterations, total crashes
- `stop_reason`: `threshold-met` | `max-iterations` | `crash-budget-exceeded` | `patience-exhausted`

Then exit cleanly. The user can `$RATCHET show` for the full log.

## Lazy-loaded references

Only read these when the situation calls for it:

- `instructions/integrity.md` — read once at start, every run.
- `instructions/critic-mode.md` — only when `--critic` is set.
- `instructions/debugging.md` — when `run-trial` returns a non-zero `returncode` or `timed_out`, or when metric parsing fails.
- `instructions/reverting.md` — refresher on the git commit/reset pattern; read if you're unsure.

## Hard rules

- **Never** edit `.ratchet/`, `config.json`, `results.jsonl`, or anything described in the user's `--instructions` as off-limits. The skill aborts on integrity violations; you don't get to undo them silently.
- **Never** parse the metric "creatively" to inflate the score. Use the value the harness emits; if it isn't there, record a crash.
- **Never** skip the baseline iteration. Without it, "improvement" has no anchor.
- Prefer **one variable change per iteration**. Multi-variable changes muddy the signal and make reverts uninformative.
- Hypotheses should be **falsifiable** ("smaller hidden dim → faster eval") not mush ("optimize the model").
