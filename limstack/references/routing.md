# Routing to pstack

The boss chooses the task kind from the requested outcome. Use the classifier as a starting point. When a request mixes tasks, keep one run and assign a kind to each independently testable part. For example, a feature and its documentation can share a run. The documentation writer uses `--kind docs`. Treat a review of performance as review unless the user authorises implementation.

| Kind | Lead guide | Worker guide |
| --- | --- | --- |
| feature | feature | principle-prove-it-works |
| bug-fix | bug-fix | tdd |
| performance | perf-issue | benchmark-checklist |
| refactor | refactoring | principle-test-behavior-not-implementation |
| investigate | investigation | how |
| architecture | architect | architect |
| state | architect | statechart |
| docs | technical-writing | technical-writing |
| visual | visual-parity | principle-experience-first |
| review | blast-radius | blast-radius |
| adversarial | interrogate | interrogate |

The verifier uses `blast-radius` to look for effects outside the diff. Explicit adversarial review selects `interrogate`. Apply its evidence standard within the existing review role. A correction uses `correct` in every task kind. Prefer a reproducible test for a bug. For a performance claim, compare the same workload before and after. Preserve each guide's conditions for when a method applies.

## Loading a guide

Use `python3 LS route "goal" --role worker --kind bug-fix --read` to return the selected document in JSON. The default output gives its path. The helper reads an absolute, user-configured `LIMSTACK_PSTACK_ROOT` pointing to a trusted pstack folder containing `skills/`. Otherwise it looks under `~/.codex/pstack/0.15.51`. A project cannot select a guide path through the task description. The helper follows an allowlist of file names and rejects nested symlinks and oversized files.

Keep the original task and project instructions authoritative. The routes supply engineering methods. Codex applies them. Only the normal limstack workflow controls worker count, models, tool use, Git operations, checks and handoff. An upstream request for an external action requires the user's own authorisation. In a plan, investigation or review, present findings in the response.

The helper stores the task kind per run and worker. It resolves paths locally at each handoff. Existing runs without a recorded kind use feature as the default. To recover missing context run `status` and repeat `route` with the stored kind and current role. When pstack is unavailable, use the normal acceptance criteria, owned scopes, native checks, review and correction loop. Report which guidance was actually available.
