"""Read saved Codex events incrementally. Never expose messages or tool arguments."""

import json
import re
import time
from datetime import datetime


def timestamp(value):
    return datetime.fromisoformat(
        value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else "")
    ).timestamp()


class Trace:
    def __init__(self, path, meta):
        self.path = path
        self.id = meta["id"]
        spawn = meta.get("source") or {}
        spawn = spawn.get("subagent", {}) if isinstance(spawn, dict) else {}
        source = spawn.get("thread_spawn", {}) if isinstance(spawn, dict) else {}
        self.parent = meta.get("parent_thread_id") or source.get("parent_thread_id")
        self.task = (meta.get("agent_path") or source.get("agent_path") or "").split(
            "/"
        )[-1]
        self.agent = (
            meta.get("agent_nickname") or source.get("agent_nickname") or self.task
        )
        self.cwd = meta.get("cwd", "")
        self.offset = self.last = self.start = 0
        self.state = "Unknown"
        self.events = []
        self.spawns = {}
        self.refs = set()
        self.turn = None
        self.calls = {}
        self.failed_check = False

    def ingest(self, record):
        p = record.get("payload", {})
        kind = p.get("type")
        if kind in (
            "token_count",
            "reasoning",
            "item_completed",
            "message",
            "agent_message",
        ):
            if self.state == "Active" and kind in ("reasoning", "agent_message"):
                self.last = timestamp(record["timestamp"])
                if kind == "agent_message":
                    self.events.append([self.last, "Progress update"])
                    self.events = self.events[-60:]
            return
        now = timestamp(record["timestamp"])
        label = None
        if kind in ("task_started", "turn_started"):
            self.start, self.turn = now, p.get("turn_id")
            self.state, label = "Active", "Turn started"
            self.failed_check = False
        elif kind in (
            "task_complete",
            "turn_complete",
            "turn_aborted",
            "turn_failed",
            "error",
        ):
            if self.turn and p.get("turn_id") and self.turn != p["turn_id"]:
                return
            self.state = {
                "error": "Error",
                "turn_failed": "Failed",
                "turn_aborted": "Interrupted",
            }.get(kind, "Finished")
            label = "Turn " + self.state.lower()
        elif kind in ("function_call", "custom_tool_call"):
            name = p.get("name", "tool")
            label = "Tool · " + name
            if name == "spawn_agent":
                args = json.loads(p["arguments"])
                key = (args.get("task_name") or args.get("nickname") or "").split("/")[
                    -1
                ]
                if key:
                    self.spawns[key] = now
                    label = "Requested " + key
            elif name in ("wait_agent", "wait"):
                label = "Waiting for workers"
            elif name in ("request_user_input", "request_user_input_async"):
                label = "Requested input"
            data = p.get("arguments") or p.get("input") or ""
            if name in ("exec_command", "exec", "shell", "shell_command"):
                for pattern, description in [
                    (
                        r"\b(?:pytest|unittest|vitest|jest|playwright|npm test|npm run test)\b",
                        "Tests",
                    ),
                    (r"\b(?:tsc|typecheck|lint|eslint)\b", "Code checks"),
                    (r"\bgit (?:push|commit|merge)\b", "Git write"),
                    (r"\b(?:npm run build|cargo build)\b", "Build"),
                    (r"\b(?:rg|grep|git status|git diff)\b", "Inspect files"),
                ]:
                    if re.search(pattern, data):
                        label = description
                        break
            self.calls[p.get("call_id")] = label
            self.refs.update(
                re.findall(r"/limstack/([a-z0-9-]+)/work-([a-z0-9-]+)\b", data)
            )
            if self.state == "Active" and label.startswith(
                ("Waiting", "Requested input")
            ):
                self.state = "Waiting"
        elif kind in ("function_call_output", "custom_tool_call_output"):
            tool = self.calls.pop(p.get("call_id"), "Tool")
            label = (
                tool + " returned"
                if tool in ("Tests", "Code checks", "Git write", "Build")
                else "Tool returned"
            )
            if tool in ("Build", "Code checks", "Tests"):
                exit_code = re.search(
                    r'(?:Process exited with code |"exit_code":\s*)(-?\d+)',
                    str(p.get("output", ""))[:500],
                )
                if exit_code:
                    self.failed_check = int(exit_code[1]) != 0
                    label = tool + " exited " + exit_code[1]
            if self.state == "Waiting":
                self.state = "Active"
        elif kind in ("exec_command_begin", "exec_command_end"):
            label = (
                "Command started"
                if kind.endswith("begin")
                else "Command exited " + str(p.get("exit_code", "?"))
            )
        if label:
            self.events.append([now, label])
            self.events = self.events[-60:]
            self.last = now

    def update(self):
        if self.path.stat().st_size < self.offset:
            self.offset = self.last = 0
            self.events.clear()
            self.calls.clear()
            self.failed_check = False
            self.state = "Unknown"
        with self.path.open("rb") as src:
            src.seek(self.offset)
            for line in src:
                if not line.endswith(b"\n"):
                    return
                self.offset = src.tell()
                try:
                    self.ingest(json.loads(line))
                except (ValueError, TypeError, KeyError, AttributeError):
                    continue

    def summary(self, now):
        state = self.state
        if state in ("Active", "Waiting") and not 0 <= now - self.last <= 90:
            state = "Unknown"
        return {
            "thread": self.id,
            "agent": self.agent,
            "status": state,
            "at": self.last,
            "failedCheck": self.failed_check,
            "started": self.start,
            "events": self.events[-20:],
        }


class Sessions:
    def __init__(self, home):
        self.home = home
        self.traces = {}
        self.scan = 0
        self.headers = {}

    def refresh(self, projects):
        roots = {str(root) for root in projects}
        if time.monotonic() >= self.scan:
            self.scan = time.monotonic() + 4
            # Read only headers in recent date folders and dates of earlier runs.
            days = {
                datetime.now().date(),
                datetime.fromtimestamp(time.time() - 86400).date(),
            }
            for project in projects:
                for state in (project / ".git/limstack").glob("*/state.json"):
                    try:
                        days.add(
                            datetime.fromtimestamp(state.parent.stat().st_ctime).date()
                        )
                        days.add(datetime.fromtimestamp(state.stat().st_mtime).date())
                    except OSError:
                        continue
            for day in days:
                for f in (self.home / "sessions" / day.strftime("%Y/%m/%d")).glob(
                    "rollout-*.jsonl"
                ):
                    if f.stem[-36:] in self.traces or f.is_symlink():
                        continue
                    try:
                        if f not in self.headers:
                            with f.open("rb") as src:
                                header = json.loads(src.readline())["payload"]
                            self.headers[f] = {
                                k: header[k]
                                for k in (
                                    "id",
                                    "agent_path",
                                    "agent_nickname",
                                    "parent_thread_id",
                                    "cwd",
                                    "source",
                                )
                                if k in header
                            }
                        meta = self.headers[f]
                        if (
                            meta.get("cwd") in roots
                            or meta.get("cwd") in {str(r.parent) for r in projects}
                            or any(
                                meta.get("cwd", "").startswith(r + "/.git/limstack/")
                                for r in roots
                            )
                        ):
                            self.traces[meta["id"]] = Trace(f, meta)
                    except (OSError, ValueError, KeyError, TypeError):
                        continue
        for t in list(self.traces.values()):
            try:
                t.update()
            except OSError:
                self.traces.pop(t.id, None)

    def rows(self, root, run, state, binding, now, until=None):
        workers = state["workers"]
        threads = [
            t
            for t in self.traces.values()
            if t.cwd in (str(root), str(root.parent))
            or t.cwd.startswith(str(root) + "/.git/limstack/" + run + "/")
        ]
        by_id = {t.id: t for t in threads}
        owners = binding.get("owners", {})
        lead = by_id.get(binding.get("lead"))
        if not binding.get("lead"):
            parents = {
                t.parent
                for t in threads
                if t.parent and any((run, k) in t.refs for k in workers)
            }
            if len(parents) == 1:
                lead = by_id.get(next(iter(parents)))
        rows = []

        def row(key, role, t, item, fallback):
            data = {
                "key": key,
                "role": role,
                "status": fallback,
                "at": 0,
                "started": 0,
                "events": [],
                "thread": "",
                "agent": "",
                "paths": item.get("paths", []),
                "needs": item.get("needs", []),
                "branch": item.get("branch", ""),
                "tip": item.get("tip", ""),
                "checks": item.get("checks", []),
            }
            if t:
                data.update(t.summary(now))
                if until and t.last > until and (role == "Lead" or t.start > until):
                    data.update(status="Run closed", at=0, started=0, events=[])
                if until and data["status"] in ("Active", "Waiting"):
                    data["status"] = "Unknown"
            if role == "Lead" and key != "lead":
                data["agent"] = "Lead session"
            data["parent"] = t.parent if t else None
            rows.append(data)

        row("lead", "Lead", lead, {}, "Unknown")
        children = {}
        since = binding.get("since") or (
            min(
                (
                    t.start
                    for t in threads
                    if t.parent == lead.id
                    and (
                        (binding.get("lead") and t.task in workers)
                        or any((run, k) in t.refs for k in workers)
                    )
                ),
                default=0,
            )
            if lead
            else 0
        )
        if lead and since:
            for t in threads:
                if (
                    t.parent == lead.id
                    and (not until or t.start <= until)
                    and (
                        t.start >= since - 2 or any((run, k) in t.refs for k in workers)
                    )
                ):
                    children.setdefault(t.task or t.id, []).append(t)
        used = set()
        for key, item in workers.items():
            owner = owners.get(key)
            if owner == "lead" or (
                not owner
                and lead
                and (run, key) in lead.refs
                and key not in lead.spawns
                and not children.get(key)
                and not binding.get("since")
            ):
                row(key, "Lead", lead, item, "Unknown")
                continue
            matches = (
                [t for t in threads if t.id == owner]
                if owner and owner != "pending"
                else [
                    t
                    for t in threads
                    if (t.parent and (run, key) in t.refs) or t in children.get(key, [])
                ]
            )
            if lead and owner in (None, "pending"):
                matches = [t for t in matches if t.parent == lead.id]
            t = max(matches, key=lambda t: t.start, default=None)
            if t:
                used.add(t.id)
            row(
                key,
                "Worker",
                t,
                item,
                "Unconfirmed"
                if owner or (lead and key in lead.spawns)
                else "Unassigned",
            )
        for key, owner in owners.items():
            if key not in workers:
                t = by_id.get(owner) or max(
                    children.get(key, []), key=lambda a: a.start, default=None
                )
                if t:
                    used.add(t.id)
                row(
                    key,
                    "Verifier" if "verif" in key else "Subagent",
                    t,
                    {},
                    "Unconfirmed",
                )
        for name, group in children.items():
            for t in group:
                if t.id not in used:
                    row(
                        name
                        if len(group) == 1
                        and name not in owners
                        and name not in workers
                        else name + " · " + t.id[-6:],
                        "Verifier" if "verif" in name else "Subagent",
                        t,
                        {},
                        "Unknown",
                    )
        if lead and binding.get("since") and state.get("phase") != "finished":
            for name, at in lead.spawns.items():
                if (
                    name not in children
                    and name not in workers
                    and name not in owners
                    and at >= binding.get("since", 0)
                ):
                    row(name, "Subagent", None, {}, "Unconfirmed")
        return rows
