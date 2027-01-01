# limstack

[![limstack agent harness showing task routing, isolated workers, independent verification and the correction loop](limstack.svg)](limstack.svg)

An opt-in agent harness for Codex. Give each worker an isolated Git worktree, turn failures into executable rules and review one verified commit.

## Install

Use Python 3.10+ and Git 2.38+ on macOS or Linux. Keep the checkout in place and open a new Codex thread after installation.

```sh
git clone https://github.com/aidenlim26/limstack.git
cd limstack
mkdir -p ~/.agents/skills
ln -s "$PWD/limstack" ~/.agents/skills/limstack
```

## Use in Codex

| Command | Effect |
| --- | --- |
| `$limstack plan <goal>` | Inspect the requested work and map task dependencies and acceptance checks. |
| `$limstack <goal>` | Run the approved task and publish each implementation branch to its authorised remote. |
| `$limstack review <revision>` | Inspect a revision and return findings in chat. |
| `$limstack resume <run-id>` | Check branch state, dependencies and evidence before continuing. |

Start with a read-only plan. A write run requires a clean checkout and permission to push worker branches. Those pushes can trigger remote automation.

The lead assigns independent tasks to workers. Each worker tests and pushes a separate branch. A fresh verifier checks the combined revision. The lead records each defect in [the rulebook](.limstack/LINT_RULES.md) and adds an executable check. Once the checks and review pass, the lead creates one local commit on `limstack/<run>/result`.

## Pin verification checks

The lead picks checks from the target project before assigning work. Use `--fast KIND COMMAND` at start for checks that run before each worker push and again on the combined candidate. Use `--gate KIND COMMAND` for candidate-only checks such as an end-to-end suite. A retry runs the same pinned checks. Inspect `status` for the revision and individual command outcomes. [Choosing checks, replaying failures and reviewing evidence](limstack/references/assurance.md)

## Monitor workers

Invoke `$limstack` to open a separate local dashboard. Use `$limstack monitor` to reopen it or `$limstack monitor <run-id>` to select a run. From the project root you can also run `python3 ~/.agents/skills/limstack/scripts/limstack.py monitor`.

Follow the lead, implementation workers and verifier in the run graph. Select an assignment to see its goal, latest update, files, dependencies and published commit. The monitor checks local records every three seconds. **Active** means a recent event in an open Codex turn. After 90 seconds without evidence the status becomes **Unknown**. A finished turn can still have a failed check. [Launch options, status transitions and privacy](limstack/references/monitor.md)

## Optional pstack guides

limstack can select a guide from [Lauren Tan’s pstack](https://github.com/cursor/plugins/tree/main/pstack) for each role and task. Set `LIMSTACK_PSTACK_ROOT` to a trusted pstack folder containing `skills/`. If a guide is missing, the built-in workflow continues.

[Execution guide](limstack/references/workflow.md) · [Guide selection](limstack/references/routing.md) · [Writing checks](limstack/references/check.md) · [MIT licence](LICENSE)

## Tests

The suite uses disposable local Git remotes. It exercises failed retries, checks the approval decision against a finite model and verifies that the model catches deliberately broken guards. CI also runs Ruff 0.17.8 and mypy 2.5.0. The installed skill requires neither package.

```sh
python3 tools/check_architecture.py
python3 -m unittest discover -s tests -v
```
