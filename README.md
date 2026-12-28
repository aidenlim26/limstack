# limstack

Use `$limstack` in Codex to plan parallel changes, give each implementation worker a separate Git branch and check one combined change. The boss creates a single local result commit after review.

[Full-resolution board](limstack.png) · [Vector original](limstack.svg) · [Execution guide](limstack/references/workflow.md) · [Live rulebook](.limstack/LINT_RULES.md)

![Eight limstack architecture diagrams](limstack.png)

## Install

Clone this repository and link its inner skill folder from your personal skill directory. Keep the checkout in place. Use a new Codex thread after installation.

```sh
git clone https://github.com/aidenlim26/limstack.git
cd limstack
mkdir -p ~/.agents/skills
ln -s "$PWD/limstack" ~/.agents/skills/limstack
```

Python 3.10+, Git 2.38+ and a Mac or Linux environment are required for the helper. A write run needs a clean Git checkout, an authorised remote and the ability to create worktrees and push worker refs. Each worker uses the repository's own checks. Review the checkers and scripts in a repository before allowing execution.

## Invoke it in Codex

| Command | Effect |
| --- | --- |
| `$limstack plan <goal>` | Inspect the requested work and propose parallel tasks and checks. |
| `$limstack <goal>` | Run the approved task and publish each implementation branch to its authorised remote. |
| `$limstack review <revision>` | Inspect a revision and return findings in chat. |
| `$limstack resume <run-id>` | Check branch state, dependencies and evidence before continuing. |

The skill requires explicit invocation. It operates in the selected project for one task. Use the plan command for a read-only preview. A write run can trigger remote automation on worker pushes.

The boss uses GPT-6.3 Astra at xhigh or max. Workers use GPT-6.2 Sol at medium or high. A fresh GPT-6.2 Sol verifier at xhigh reviews the combined revision. Select the boss model and effort in Codex. Model choice, delegation and the independent review depend on the host and session. The helper checks the approved revision supplied by the boss. It does not authenticate a human or agent reviewer.

## Git and review

Every writer has one worktree and one remote branch under `limstack/<run>/<worker>`. Ready workers can run concurrently. Dependent workers start after their tested inputs are available. The coordinator serialises updates to run state. It stores these under the common Git directory in `limstack/<run>/state.json`.

```mermaid
stateDiagram-v2
    [*] --> Working : explicit run
    Working --> Working : commit, test and push worker changes
    Working --> Combined : combine current remote tips
    Combined --> Working : input changed or new finding
    Combined --> Verified : rules and combined suite pass
    Verified --> Working : repair or refresh
    Verified --> Blocked : stale tips, changed base or different approval
    Blocked --> Working : reconcile and resume
    Verified --> Finished : approved revision matches
    Finished --> [*] : one local result commit
```

The result branch is `limstack/<run>/result`. Its commit contains the verified candidate's file tree and has the original base as its only parent. The helper keeps worker history, the candidate and run evidence for inspection. Repositories can enforce branch protection separately. The helper checks its own pushes. Agents with direct Git access can also run other commands.

## Correction rules

When Codex observes an issue during a run, the boss invokes `issue` immediately. The helper creates a pending entry in `.limstack/LINT_RULES.md`, an incident file and fixture folders. Codex writes a project-specific checker, proves the original defect fails for the intended reason, and checks the fix and a similar valid case. Each recurrence gets another numbered record. The same checker may enforce all cases for a cause.

The runner checks the whole registry, reports each failure and blocks pending, missing or failing entries. The repository contains two real development regressions. Read [the example checker](limstack/references/check.md) for the interface. Issue discovery and checker authoring happen in Codex during an invoked run. Checks run when the helper is called. A project can also run the checks from its own CI.

## Verify locally

```sh
python3 -m unittest discover -s tests -v
```

The tests create temporary local repositories and bare remotes. They cover branch ownership, changed prerequisites, failed checks, repeats, missing evidence and the result tree. To view the board offline, open index.html alongside limstack.svg.

## Design influences

- Lauren Tan's [pstack correction workflow](https://github.com/cursor/plugins/blob/main/pstack/skills/correct/SKILL.md) inspired executable corrections.
- [Cursor's planner and worker model](https://cursor.com/blog/self-driving-codebases) inspired parallel ownership.
- [OpenAI Symphony](https://openai.com/index/open-source-codex-orchestration-symphony/) inspired isolated workspaces.
- [OpenAI's harness engineering](https://openai.com/index/harness-engineering/) and [Anthropic's harness design](https://www.anthropic.com/research/harness-design-long-running-apps) informed the automated checks and independent evaluation.
