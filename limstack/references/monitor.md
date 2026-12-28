# Local monitor

Invoke `$limstack` from the project root. The lead opens a local browser window at the beginning of each invocation. The helper also launches it when routing the lead or verifier and starting a run. Nearby helper calls reuse the same server. To force a fresh view run `python3 ~/.agents/skills/limstack/scripts/limstack.py monitor`. Set `LIMSTACK_MONITOR=off` to disable it or `headless` to suppress browser launch. The server exits after an hour without authenticated polls.

On macOS the launcher requests a Chrome app window when Chrome is installed. Other browsers may use a tab. A local Codex UserPromptSubmit hook can start the monitor immediately for prompts beginning with `$limstack`. Review the exact command in `/hooks` before trusting it. The installed skill and CLI also launch the monitor when the hook is unavailable. The skill link must include scripts, references and the monitor folder.

## Follow a run

Read from the lead down to the workers, verifier and final commit. The connectors show handoffs. Select a node or choose an assignment in the inspector. Review its brief, branch, publication evidence, thread ID and recent activity. Use the Active filter for recent turns and Attention for failures, unknown activity or missing assignments. Compare the thread status with publication evidence. A push proves the recorded revision reached the remote at publication time.

For older runs the monitor looks up the latest non-merge commit subject in the worker's scope. A missing description stays visible. New runs register one short task sentence per assignment. Use the following helper commands in the project root. Replace LS with the path to the installed limstack.py file.

```sh
python3 LS monitor demo --task layout "Keep long agent names readable on phones."
python3 LS monitor demo --owner layout pending
python3 LS monitor demo --owner layout THREAD_UUID
python3 LS monitor demo --update layout "Testing narrow screens in Chrome."
python3 LS monitor demo --owner docs lead
```

Keep the assignment key equal to the Codex task name. Bind returned UUIDs as soon as they become available. The dashboard reads the Codex parent and child metadata and falls back to worktree references for older runs. A lead can own multiple assignments on a single thread. Branch publication and run completion are separate from thread activity.

## Status

Only a recent event in an open turn can mark a thread active. The state chart below also applies when a finished thread resumes. Branch publication alone never changes runtime status.

```mermaid
stateDiagram-v2
    [*] --> Unassigned
    Unassigned --> Unconfirmed: Launch requested
    Unconfirmed --> Unknown: Thread linked without events
    Unknown --> Active: Open turn with fresh evidence
    Active --> Waiting: Input or worker wait
    Waiting --> Active: Tool returns
    Active --> Unknown: 90 seconds silent or disconnected
    Waiting --> Unknown: 90 seconds silent or disconnected
    Active --> Finished: Turn completed
    Active --> Interrupted: Turn aborted
    Active --> Failed: Turn failed
    Finished --> Active: Next turn
    Interrupted --> Active: New turn
    Failed --> Active: New turn
```

A long command can run silently. Unknown means visibility is limited. Finished refers to a turn. If the underlying Codex log format changes or session storage is disabled, the dashboard can still show Git evidence. The page polls every three seconds and discovers new session files every four seconds. Tool events show a category and timestamp. A failed check is flagged when the local record exposes the exit code of a recognised check.

## Local records

The Python service binds to a random loopback port. The page uses a private session token. Keep the launch URL private. The registry under `$CODEX_HOME/limstack-monitor` stores registered project paths, task descriptions, progress notes, ownership and local connection settings. The dashboard reads project run manifests, local Git subjects and matching Codex session records from the same Codex home. It sends selected metadata to your local browser. Treat assignment text, scope, commit titles and progress notes as visible to anyone looking at the screen. Raw prompts, tool arguments, outputs and hidden reasoning stay outside the dashboard. The monitor uses no model calls or additional agents.
