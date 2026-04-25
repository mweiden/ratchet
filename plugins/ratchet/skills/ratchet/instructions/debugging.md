# Debugging a failing trial

Read this when `run-trial` returns a non-zero `returncode`, `timed_out: true`, or you cannot find `<metric_name>` in the report.

## Diagnostic order

1. **Read the report.** Even when the run failed, the captured `report` field usually contains the proximate error. Look at the last ~30 lines.
2. **Read stdout AND stderr** if the report source is one of them — `run-trial` only returns the configured source. To inspect the other, you can run the command yourself once (outside the trial loop) to see both streams. Don't call `run-trial` for diagnosis; that consumes a trial slot.
3. **Compare against the previous green commit.** What did your last edit change? Most failures are the most recent change.

## Decide: fix or revert

- If the failure is *clearly your edit's fault* (syntax error, typo, missing import): revert with `git reset --hard HEAD~1`, call `record-crash "<reason>"`, move on.
- If the edit is sound but exposed a *real bug under optimization*: that's a legitimate finding — fix the bug as part of this iteration, recommit, and re-run trials. Stay in the same iteration; don't start a new one.
- If the failure is in the *harness* (eval set missing, scoring code raising): stop the loop and surface to the user. See `instructions/integrity.md` — never fix harness issues silently.

## Crashes that aren't process failures

A successful exit with no parseable metric is also a crash from ratchet's perspective:

- `record-crash "metric '<name>' not found in report"` is the right call.
- Don't invent a value. Don't pick a nearby number. Don't change the metric name in config.

## Timeouts

If `timed_out: true`, your edit likely made the run slower or introduced a hang. If `--trial-timeout-seconds` is set tight and the work itself is legitimately variable, the user picked too tight a budget — surface that observation in your `record-crash` reason rather than silently running over.

## When the same crash repeats

Two crashes in a row on related causes is a signal you're confused, not unlucky. Stop, re-read the recent history (`$RATCHET show`), and pick a *different* class of change. The crash budget is there to catch infinite loops; don't burn through it.
