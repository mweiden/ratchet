# Critic mode

When `--critic` is set, replace step 4c of the main loop ("design ONE change") with this protocol. Two proposers each draft a candidate change *as text*, then a critic picks the better one, then you apply it.

## Why

Two proposals from independent contexts get more diverse hypotheses than one. The critic, who has not seen the implementation, judges purely on the merits of the plans. This raises the quality of the iteration without spending compute on running both — only the chosen one is implemented and evaluated.

## Protocol

1. **Spawn two proposers in parallel** using the Agent tool with `subagent_type: ratchet-proposer-a` and `ratchet-proposer-b`. In each prompt include:
   - the metric name and direction
   - the user's `--instructions`
   - the last ~10 history entries (from `status.history_tail`), with hypotheses, scores, and decisions
   - the current best score
   - the relevant source files (or pointers to them)

2. Each proposer returns a JSON-shaped response with:
   - `hypothesis`: one falsifiable claim
   - `plan`: file paths and a short description of the edit (NOT the diff itself)
   - `rationale`: why this is likely to help
   - `risk`: what could go wrong / what the plan assumes

3. **Spawn the critic** (`subagent_type: ratchet-critic`). Give it both proposals plus the same history context. It returns `{choice: "A"|"B", reason: "<one paragraph>"}`.

4. **You** apply the chosen plan: edit the files, commit, then proceed with `record-hypothesis` (use the chosen hypothesis text), trials, and the standard decision flow.

## Hard rules for proposers

- Proposers return *text plans*, never edited files. Two agents writing files in parallel will stomp on each other.
- Each proposer must respect the integrity rules in `instructions/integrity.md` and the user's `--instructions`. The orchestrator should re-state these in the proposer prompts.

## When critic mode is wasteful

If the same proposer produces near-identical plans repeatedly, drop critic mode for the rest of the run — the diversity dividend has dried up. Add `(critic disabled, proposers converged)` to the next `record-hypothesis` and proceed in single-proposer mode.
