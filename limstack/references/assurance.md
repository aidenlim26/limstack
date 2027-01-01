# Choosing evidence for a change

Start with a concrete failure the user could see. Trace it from the entry point to the module that owns the decision. Find the fastest native command that would catch it and the combined check that exercises the outcome. Run both on the baseline. Report existing failures separately. A command that exits successfully after collecting zero relevant cases needs a better test or an explicit collection check.

## Set the plan once

From the original repository root, substitute the absolute helper path for LS. For example, in a Python project with these tests and tools installed, an authorised write run could start with

```sh
python3 LS start retry-fix "A retry must not charge twice" \
  --fast static 'python3 -m ruff check src tests' \
  --fast behavior 'python3 -m unittest discover -s tests -p test_retry.py' \
  --gate behavior 'python3 -m unittest discover -s tests' \
  --gate model 'python3 tools/check_payment_states.py'
```

Use only reviewed commands that work in the target repository. The last command assumes that project has a model checker. Put commands that need several workers' changes together under `--gate`. Every worker runs every `--fast` check before push. The candidate runs all fast checks followed by all candidate gates. Within each group, flags preserve order. Duplicate argument lists of the same kind run once. `--check` on publish or verify adds a one-off command. It cannot remove a pinned check. Pin anything required for acceptance. Start a new run to change the pinned plan.

`status RUN` shows the plan and latest evidence per worker and candidate. Inspect the revision, command, kind and outcome. A failed or interrupted command cannot certify a revision. A recorded pass describes that command only. The rule audit, clean tree, unchanged inputs and independent approval still matter. Re-run `verify RUN` to replay pinned commands and repeat any one-off checks explicitly. Reproduce the toolchain, seed and inputs separately. Never put credentials in arguments. Commands are stored in local Git metadata, run directly with inherited environment and can execute arbitrary project code. A worktree isolates files, not processes or credentials.

## Decide what to automate

| Failure mode | Prefer this intervention | Evidence to request |
| --- | --- | --- |
| Invalid values reach several callers | Validate at one boundary, represent valid states with distinct types and hide constructors or unsafe operations. | A type error or rejected invalid input plus a valid round trip. |
| Agents copy a deprecated API | Migrate callers with the language's syntax tree tools, inspect the diff, remove the old entry point and reject forbidden imports. | A failing example for the rule, a valid neighbour and a clean second migration. Run unused-export detection before deletion. |
| A feature crosses services or storage | Exercise the public flow with isolated data and verify the contract at each boundary. | Integration or end-to-end evidence. Review stable output changes against a small golden file. |
| Many inputs or sequences share a rule | Generate examples, vary ordering and compare with a simple independent model or previous implementation. | Record the seed and smallest failure. Mutate the relevant guard and confirm the test detects the intended defect. |
| A retry, race or irreversible transition could lose data | State the invariant and draw transitions before editing. Check failure, timeout, restart and duplicate delivery. | Use an existing TLA+, SMT or proof tool when appropriate. Record assumptions and bounds. A finite exploration only covers its model. |
| Timing or production state affects the result | Inject time and randomness, replay redacted events and assert the invariant at the owning boundary. | A deterministic local reproduction, trace or counter. Document a flag, canary stop condition and rollback if rollout is relevant. Deployment requires separate authority. |
| Builds or agent decisions drift | Use locked dependencies, a clean sandbox, fixed fixtures and CI with the same commands. | A reproducible build or an eval with explicit expected outcomes, including a negative example. |

Label commands `static`, `behavior`, `property`, `mutation`, `model`, `runtime`, `build` or `eval`. Labels help review the evidence. They cannot tell whether a command actually tests the claim. Select checks proportionate to the risk. For a documentation change, link validation may suffice. Reserve human and agent judgement for ambiguous requirements, design tradeoffs, scope and whether the evidence addresses the user's goal. Record gaps honestly.
