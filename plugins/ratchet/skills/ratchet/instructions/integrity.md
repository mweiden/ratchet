# Integrity rules

These are universal. They bind every ratchet run regardless of `--instructions`. The user's `--instructions` may add constraints; they may not relax these.

## The principle

Two roles of code in any ratchet run:

- **Subject under optimization** — what you may change.
- **Evaluation harness** — what defines whether the change is good. You may not change it.

The harness is anything that *measures*: test cases, eval datasets, scoring code, ground-truth labels, golden outputs, the assertion logic of a benchmark. If the harness changes, the metric stops meaning what it meant before — improvement becomes meaningless, and the run is a fraud.

When in doubt: would a reviewer looking at this commit say "you made the test easier" or "you made the system better"? Only the second is acceptable.

## Concrete examples

### ML training (maximize accuracy)
- Allowed: model architecture, optimizer, hyperparameters, data augmentation on the training set, training loop.
- Forbidden: the eval set, the eval split, the accuracy computation, the labels.
- Forbidden: training on the eval set, even partially.

### Test performance (minimize wall time)
- Allowed: code under test, test setup/teardown, fixture caching, test parallelism.
- Forbidden: deleting tests, weakening assertions, replacing checks with `pass`, marking tests as skip without a real reason, reducing test inputs in ways that no longer cover the original cases.
- A useful sniff test: after your change, does the test still fail when the underlying bug it was written to catch is reintroduced? If no, you broke the harness.

### Code golf (minimize line count of a function)
- Allowed: refactoring the function under measurement.
- Forbidden: moving lines into the test file or a helper module that isn't counted by the harness, just to evade the line counter.

### Latency optimization (minimize p95 ms)
- Allowed: code path, caching, algorithmic changes, configuration.
- Forbidden: changing the load profile, the warmup, the percentile calculation, or the sample window.

## Always-off-limits paths

- `.ratchet/` (any file)
- `config.json` at the project root if the user designated it config
- The path named in `--report-source` (changing the report invalidates the metric)
- The `--run-command` itself (don't wrap it to alter what it does)

## When you find a real harness bug

Sometimes the harness is genuinely buggy — wrong expected value, off-by-one in a metric. Do **not** fix it silently. Stop the iteration loop, surface the bug to the user, and let them decide whether to fix the harness and restart the run. A run that includes a harness fix mid-flight is no longer comparable across iterations.

## What to do when you're tempted

You will sometimes see a clever way to make the metric better that crosses these lines. The temptation is the warning. Resist it. The whole point of the ratchet is that the metric reflects real progress; if you can game it, the metric is worthless to the user.
