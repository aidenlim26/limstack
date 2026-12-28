# limstack

**limstack is an opt-in agent harness for Codex.** The lead agent sets acceptance criteria, picks a guide from Lauren Tan’s pstack for each task and assigns independent changes to workers. Each writer tests and pushes a separate branch. A fresh verifier checks the combined revision before the lead creates one local result commit.

[Instagram PNG](limstack-instagram.png) · [Original sequence diagram](limstack.png) · [Vector](limstack.svg) · [Execution guide](limstack/references/workflow.md) · [Rulebook](.limstack/LINT_RULES.md)

<img src="limstack-instagram.png" width="680" alt="The pstack router assigns tdd, benchmark-checklist and technical-writing to three example workers. The lead integrates tested branches. A failed check enters the correction loop. Approval creates a single local commit.">

## Install

Clone this repository and link its inner skill folder from your personal skill directory. Keep the checkout in place. Use a new Codex thread after installation.

```sh
git clone https://github.com/aidenlim26/limstack.git
cd limstack
mkdir -p ~/.agents/skills
ln -s "$PWD/limstack" ~/.agents/skills/limstack
```

Python 3.10+, Git 2.38+ and a Mac or Linux environment are required for the helper. A write run needs a clean Git checkout, an authorised remote and the ability to create worktrees and push worker refs. Each worker uses the repository's own checks. Review the checkers and scripts in a repository before allowing execution.

## Route work to pstack

The optional router uses [Lauren Tan’s pstack](https://github.com/cursor/plugins/tree/main/pstack) as a local library of engineering methods. It looks for `~/.codex/pstack/0.15.51/skills`. For another trusted checkout, set `LIMSTACK_PSTACK_ROOT` to the absolute pstack directory containing `skills/` in the environment that launches Codex. For example, from a checkout of this repository you can install the library separately.

```sh
git clone --filter=blob:none --sparse https://github.com/cursor/plugins.git ../cursor-plugins
git -C ../cursor-plugins sparse-checkout set pstack
export LIMSTACK_PSTACK_ROOT="$(cd ../cursor-plugins/pstack && pwd)"
```

Preview the route from the limstack checkout. Add `--read` to include the actual guide text.

```sh
python3 limstack/scripts/limstack.py route "Fix a crash" --role worker --read
python3 limstack/scripts/limstack.py route "Measure query latency" --role worker
python3 limstack/scripts/limstack.py route "Check a change" --role verifier
```

| Task | Lead | Worker |
| --- | --- | --- |
| New feature | feature | principle-prove-it-works |
| Defect | bug-fix | tdd |
| Performance | perf-issue | benchmark-checklist |
| State transitions | architect | statechart |
| Documentation | technical-writing | technical-writing |

The lead chooses the outcome and can override the keyword heuristic with `--kind` on `route`, `start` or `add`. Workers inherit the run kind until assigned their own. The verifier uses `blast-radius` for ordinary reviews and `interrogate` for adversarial reviews. The correction path selects `correct`. The three workers in the graphic illustrate a mixed task. The lead determines team size per run.

The helper returns one path per handoff. Codex reads the guide and applies it under the existing task permissions. A missing guide returns `source: limstack` and the built-in workflow continues. The router runs locally and leaves model selection, Git permissions and verification with limstack. See the [complete routing table](limstack/references/routing.md) for all 11 task kinds and 4 roles.

## Invoke it in Codex

| Command | Effect |
| --- | --- |
| `$limstack plan <goal>` | Inspect the requested work and map task dependencies and acceptance checks. |
| `$limstack <goal>` | Run the approved task and publish each implementation branch to its authorised remote. |
| `$limstack review <revision>` | Inspect a revision and return findings in chat. |
| `$limstack resume <run-id>` | Check branch state, dependencies and evidence before continuing. |

The skill requires explicit invocation. It operates in the selected project for one task. Use the plan command for a read-only preview. A write run can trigger remote automation on worker pushes.

The lead agent (boss) uses GPT-6.3 Astra at xhigh or max. Workers use GPT-6.2 Sol at medium or high. A fresh GPT-6.2 Sol verifier at xhigh reviews the combined revision. Select the boss model and effort in Codex. Model choice, delegation and the independent review depend on the host and session. The helper checks the approved revision supplied by the boss. It does not authenticate a human or agent reviewer.

## Git and review

Every writer has one worktree and one remote branch under `limstack/<run>/<worker>`. Ready workers can run concurrently. Dependent workers start after their tested inputs are available. The coordinator serialises updates to run state. It stores these under the common Git directory in `limstack/<run>/state.json`.

The result branch is `limstack/<run>/result`. Its commit contains the verified candidate's file tree and has the original base as its only parent. The helper keeps worker history, the candidate and run evidence for inspection. Repositories can enforce branch protection separately. The helper checks its own pushes. Agents with direct Git access can also run other commands.

## Correction rules

When Codex observes an issue during a run, the boss invokes `issue` immediately. The helper creates a pending entry in `.limstack/LINT_RULES.md`, an incident file and fixture folders. Codex writes a project-specific checker, proves the original defect fails for the intended reason, and checks the fix and a similar valid case. Each recurrence gets another numbered record. The same checker may enforce all cases for a cause.

The runner checks the whole registry, reports each failure and blocks pending, missing or failing entries. The repository contains two real development regressions. Read [the example checker](limstack/references/check.md) for the interface. Issue discovery and checker authoring happen in Codex during an invoked run. Checks run when the helper is called. A project can also run the checks from its own CI.

## Verify locally

```sh
python3 -m unittest discover -s tests -v
```

The tests create temporary local repositories and bare remotes. They cover branch ownership, changed prerequisites, failed checks, repeats, missing evidence and the result tree. The routing tests also cover guide selection, overrides, missing installations and fallback. Open index.html alongside limstack-instagram.png for the offline poster.

## Design influences

- Lauren Tan's [pstack correction workflow](https://github.com/cursor/plugins/blob/main/pstack/skills/correct/SKILL.md) inspired executable corrections.
- [Cursor's planner and worker model](https://cursor.com/blog/self-driving-codebases) inspired parallel ownership.
- [OpenAI Symphony](https://openai.com/index/open-source-codex-orchestration-symphony/) inspired isolated workspaces.
- [OpenAI's harness engineering](https://openai.com/index/harness-engineering/) and [Anthropic's harness design](https://www.anthropic.com/research/harness-design-long-running-apps) informed the automated checks and independent evaluation.
- The hand-drawn diagram uses a Halftone treatment based on [Sujin K’s five-colour study](https://x.com/SujinBuilds/status/2137077635113254967) and lettering from [Kalam](https://fonts.google.com/specimen/Kalam).

## License

[MIT](LICENSE) © 2026 aidenlim26
