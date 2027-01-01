# Running limstack

Use Python 3.10+ and Git 2.38+. Replace LS below with the absolute path to the installed scripts/limstack.py. Run commands at the original repository root. Only execute trusted project tools. Use unique lower-case run and worker names.

1. Preview the task with `python3 LS route "goal" --read`. Choose checks using [the evidence guide](assurance.md). Run `python3 LS start run-id "goal and acceptance criteria" --remote origin --fast static 'native lint' --gate behavior 'native tests'` with the actual commands. Omit inapplicable checks. Pass `--kind` to pin the intended route. Record the printed base. The private state lives under the common Git directory. Worktrees share Git metadata. Remote branch protection or a restricted credential is necessary for server-side enforcement.
2. Run `python3 LS add run-id a path/to/file path/to/dir` for each writer. Use `--kind` to override the run route for that particular assignment. Pass literal repository paths. For dependent work append `--needs a b` after the paths. The helper combines the verified input revisions in a new worktree. Check that interface before releasing the owner. Assign one owner to shared files. Keep .limstack with the boss. The boss can use the candidate worktree to integrate the rulebook and its tests.
3. Workers commit scoped changes in the printed worktree. From the original root run `python3 LS publish run-id a` to run the pinned fast checks in A's worktree. Use --check for additional worker-specific commands. Without fast checks, supply at least one --check. Include project-native checks for the full active set. Check outbound files for sensitive data and generated noise. Push only the worker branch. Workers never run finish.
4. Run `python3 LS combine run-id`. Resolve an interrupted merge in the named worktree, commit it, then retry. A changed prerequisite requires a new snapshot. Use `python3 LS refresh run-id d` to merge current prerequisites into D and retest. Re-publish branches whose inputs changed. Preserve unrelated work. Resolve a moved project base by replanning a fresh run.
5. For each observed issue, immediately call `python3 LS issue run-id ls-001 "short problem" "specific repair"`. Give a distinct cause a new family ID. Reuse the family for the same cause. Keep safe reproduction details, owner, expected and observed outcomes in the generated issue file. During parallel work the boss stages these in the integration worktree in serial order. Resolve the cause structurally where possible. Choose lint, types, a regression test or a preflight check. A recurring checker outage gets one open incident until resolved.
6. Add a reviewed executable under .limstack/checks/ls-001.py. It receives a single argument, either the fixture directory or the literal --current to inspect the checkout. Exit 0 for a valid input. Exit 1 and print the exact line ls-001 for the intended defect. Other exits are errors. Create bad, fixed and valid fixtures in the numbered directory, preserving previous cases. Use a deterministic reproduction of the original error, the corrected input and a nearby legitimate input. See references/check.md. Run `python3 LS activate run-id ls-001.01`. Review any edits to existing checks against the accepted baseline. Add all rule changes and commit in the candidate. A pending decision blocks acceptance.
7. Run `python3 LS verify run-id` to run the pinned plan. For older runs without a plan, supply the full project check list with repeated --check flags. Reverify older candidates before finish. Inspect every verdict. Independently review the resulting revision. Then run `python3 LS finish run-id --approved EXACT_CANDIDATE_ID` only after a passing review. Recheck history-sensitive requirements on the output. Report blocked if any fail. Use `python3 LS status run-id` to inspect a paused run.

The Markdown index stores IDs and descriptions. Executable checks are trusted project code and require review before execution. Keep evidence out of tracked files. No background listener runs. A Codex session records observed failures and writes checks during an active invocation. A continuously enforced shared branch requires repository CI configured by its owner.

## Handoff and recovery

Use status to read each worker's absolute path, inputs, paths and published commit. For a new invocation, recover from the run ID and original task. Recheck dirty worktrees, unresolved merges, stale dependencies and pushed hashes. Keep the previous evidence until the run completes. If a conflict requires a change outside worker ownership, route the correction to the original owner. For an interrupted push compare the local, stored and remote revisions before retrying. Recombine after every change to a dependency. Leave the run blocked when a failure cannot be reproduced or needs judgement.

Every worker should test its own branch and push only its assigned ref. The helper serialises publication and changes to shared run state while implementation proceeds concurrently. The boss consolidates reports and commits rule files in the candidate before combining again. Include the native tool names, test outputs, verifier findings, and approved revision in the final report. Record history-sensitive checks separately after the one-parent commit.

## Run states

```mermaid
stateDiagram-v2
    [*] --> Working : explicit run
    Working --> Working : commit, test and push worker changes
    Working --> Combined : combine current remote tips
    Combined --> Working : input changed or new finding
    Combined --> Working : failed or interrupted checks
    Combined --> Verified : rules and combined suite pass
    Verified --> Working : verification retry starts
    Verified --> Working : repair or refresh
    Verified --> Blocked : stale tips, changed base or different approval
    Blocked --> Working : reconcile and resume
    Verified --> Finished : approved revision matches
    Finished --> [*] : one local result commit
```
