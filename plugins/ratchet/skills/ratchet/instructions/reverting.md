# Commit and revert pattern

The whole loop relies on git as the undo mechanism. Get this right and the loop is cheap to run. Get it wrong and you'll lose work or pollute history.

## Per-iteration sequence

```
record-hypothesis "<claim>"
<edit files>
git add -A
git commit -m "<hypothesis>"
<trials × N: run-trial → record-score>
on final record-score, response includes decision:
  if regress:
    git reset --hard HEAD~1
    record-decision discarded "<outcome>"
  else (improve | no-change):
    record-decision kept "<outcome>" --sha $(git rev-parse --short HEAD)
```

## Why commit *before* trials

The commit is what makes the revert one command. If you run trials first and only commit on success, a regression requires `git stash` + `git checkout .` and you've lost the proof of what you tried. Commit, run, decide, then keep or `reset --hard HEAD~1`.

## What "no-change" means for the revert

`no-change` (current avg ≈ best within `--min-improvement`) is *not* a regression. Keep the commit — it costs nothing and the next iteration may build on it. But note "no-change" in the record-decision description so the history reflects the lack of signal, not improvement.

## Never

- Never `git reset` past commits older than HEAD~1 in the loop. Each iteration owns at most one commit.
- Never amend the iteration commit. The history of attempts has value.
- Never push during a run. The branch is local-only until the user wants to ship.

## When git complains

- Pre-commit hooks failing: investigate (don't `--no-verify`). The hook is part of the user's harness.
- Merge conflicts on `git reset --hard HEAD~1` aren't a thing — `reset --hard` discards. If you see conflicts, you're using the wrong command.
- A stale `.ratchet/current.json` after a manual abort: clear it with `rm .ratchet/current.json`. Then `status` reflects reality again.
