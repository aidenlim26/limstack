"""Local, read-only limstack monitor. Run from a project root."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from observe import Sessions

HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve()
STORE = HOME / "limstack-monitor"
ASSETS = Path(__file__).resolve().parents[1] / "monitor"
ID = re.compile(r"[a-z][a-z0-9-]{0,47}")
THREAD = re.compile(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}")


def write(file, data):
    tmp = file.with_suffix("." + secrets.token_hex(6))
    tmp.write_text(json.dumps(data))
    tmp.replace(file)


def read(file):
    try:
        data = json.loads(file.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def project_id(path):
    return hashlib.sha256(str(path).encode()).hexdigest()[:16]


def subject(root, worker):
    """Use a scoped commit title as evidence when the task predates registration."""
    tip = worker["tip"]
    if not re.fullmatch("[a-f0-9]{40,64}", tip or "") or not worker["paths"]:
        return ""
    try:
        return subprocess.check_output(
            [
                "git",
                "--no-pager",
                "--literal-pathspecs",
                "log",
                "-1",
                "--no-merges",
                "--first-parent",
                "--format=%s",
                tip,
                "--",
                *worker["paths"],
            ],
            cwd=root,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0"),
        ).strip()[:190]
    except (OSError, ValueError, subprocess.SubprocessError, TypeError):
        return ""


def snapshot(config, sessions):
    now = time.time()
    projects = [Path(p) for p in config["projects"]]
    sessions.refresh(projects)
    runs = []
    for root in projects:
        base = root / ".git/limstack"
        if base.is_symlink():
            continue
        for file in base.glob("*/state.json"):
            run = file.parent.name
            if not ID.fullmatch(run) or file.is_symlink() or file.parent.is_symlink():
                continue
            key = project_id(root) + "/" + run
            try:
                state = read(file)
                until = file.stat().st_mtime if state["phase"] == "finished" else None
                binding = config["runs"].get(key, {})
                actors = sessions.rows(root, run, state, binding, now, until)
                cache = vars(sessions).setdefault("subjects", {})
                for w in actors:
                    task = w["key"]
                    w["checks"] = ["passed"] * len(w["checks"])
                    w["assignment"] = binding.get("tasks", {}).get(task, "")
                    w["updates"] = binding.get("updates", {}).get(task, [])
                    if w["tip"]:
                        cache_key = (key, task, w["tip"])
                        if cache_key not in cache:
                            cache[cache_key] = subject(root, w)
                        w["outcome"] = cache[cache_key]
                    if not w["assignment"] and w["role"] == "Verifier":
                        w["assignment"] = (
                            "Check the combined changes against the original goal."
                        )
                    if not w["assignment"] and task in state["workers"]:
                        w["assignment"] = (
                            w.get("outcome") or "Awaiting a task description"
                        )
                runs.append(
                    {
                        "key": key,
                        "project": root.name,
                        "name": run,
                        "phase": state["phase"],
                        "at": file.stat().st_mtime,
                        "workers": actors,
                        "issues": len(state.get("issues", [])),
                        "result": state.get("result", ""),
                        "checks": len(state.get("checks", [])),
                    }
                )
            except (KeyError, OSError, TypeError, AttributeError, ValueError):
                runs.append(
                    {
                        "key": key,
                        "project": root.name,
                        "name": run,
                        "phase": "unavailable",
                        "at": 0,
                        "workers": [],
                        "issues": 0,
                        "result": "",
                        "checks": 0,
                    }
                )
    runs.sort(
        key=lambda v: (
            v["key"] == config.get("selected"),
            v["phase"] != "finished",
            v["project"] == config.get("project"),
            v["at"],
        ),
        reverse=True,
    )
    return {
        "now": now,
        "runs": runs,
        "project": config.get("project"),
        "mode": config.get("mode"),
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != self.server.address:
            return self.send_error(403)
        if self.path == "/data":
            if not secrets.compare_digest(
                self.headers.get("Authorization", "").encode(),
                ("Bearer " + self.server.key).encode(),
            ):
                return self.send_error(403)
            body = json.dumps(
                snapshot(read(STORE / "registry.json"), self.server.sessions)
            ).encode()
            content = "application/json"
            self.server.seen = time.time()
        elif self.path in ("/", "/style.css", "/view.js"):
            content = {
                "/": "text/html",
                "/style.css": "text/css",
                "/view.js": "text/javascript",
            }[self.path]
            body = (ASSETS / (self.path[1:] or "index.html")).read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", content + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve():
    with (STORE / "server.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            server.address = "127.0.0.1:" + str(server.server_port)
            server.key = secrets.token_urlsafe(32)
            server.sessions = Sessions(HOME)
            server.seen = time.time()
            server.timeout = 10
            write(
                STORE / "endpoint.json",
                {"address": server.address, "key": server.key, "pid": os.getpid()},
            )
            while time.time() - server.seen < 3600:
                server.handle_request()


def endpoint():
    # Check the existing server's lock before reusing its address.
    with (STORE / "server.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return read(STORE / "endpoint.json")
        (STORE / "endpoint.json").unlink(missing_ok=True)
    proc = subprocess.Popen(
        [sys.executable, "-I", str(Path(__file__).resolve()), "--serve"],
        cwd=STORE,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(100):
        info = read(STORE / "endpoint.json")
        if info.get("pid") == proc.pid:
            return info
        if proc.poll() is not None:
            break
        time.sleep(0.025)
    raise RuntimeError("Monitor could not start")


def launch(
    run=None,
    mode="monitor",
    owner=None,
    force=False,
    invocation="",
    task=None,
    progress=None,
):
    if os.environ.get("LIMSTACK_MONITOR") == "off":
        return
    STORE.mkdir(parents=True, exist_ok=True, mode=0o700)
    STORE.chmod(0o700)
    root = Path.cwd().resolve()
    thread = os.getenv("CODEX_THREAD_ID", "")
    key = project_id(root) + "/" + (run or "")
    with (STORE / "registry.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        file = STORE / "registry.json"
        config = read(file) or {"projects": [], "runs": {}}
        if str(root) not in config["projects"]:
            config["projects"].append(str(root))
        if not run and mode == "monitor":
            config.pop("selected", None)
            for key in config["runs"]:
                if (
                    key.startswith(project_id(root) + "/")
                    and config["runs"][key].get("lead") == thread
                ):
                    config["selected"] = key
        if run:
            meta = config["runs"].setdefault(key, {"owners": {}})
            if mode == "start":
                meta = {"owners": {}, "since": time.time()}
                config["runs"][key] = meta
            if THREAD.fullmatch(thread) and mode in ("start", "resume"):
                meta["lead"] = thread
            if task or progress:
                who, summary = task or progress
                if not ID.fullmatch(who) or not summary.strip() or len(summary) > 240:
                    raise ValueError("Use an assignment key and 1–240 characters")
                if task:
                    meta.setdefault("tasks", {})[who] = summary.strip()
                else:
                    updates = meta.setdefault("updates", {})
                    updates[who] = (
                        updates.get(who, []) + [[time.time(), summary.strip()]]
                    )[-20:]
                write(file, config)
                return
            if owner:
                if not meta.get("lead") and THREAD.fullmatch(thread):
                    meta["lead"] = thread
                task, who = owner
                if not ID.fullmatch(task) or not (
                    who in ("lead", "pending") or THREAD.fullmatch(who)
                ):
                    raise ValueError(
                        "Require a task and a Codex thread UUID, pending or lead"
                    )
                meta["owners"][task] = who
                write(file, config)
                return
            config["selected"] = key
        config.update(project=root.name, mode=mode)
        server = endpoint()
        # One window per invocation, including route followed by start.
        recent = config.get("opened", {})
        show = (
            force
            or recent.get("pid") != server["pid"]
            or recent.get("repo") != str(root)
            or (time.time() - recent.get("at", 0) > 30)
        )
        if invocation:
            show = (
                recent.get("turn") != invocation or recent.get("pid") != server["pid"]
            )
        url = "http://" + server["address"] + "/#" + server["key"]
        write(file, config)
        if show and os.environ.get("LIMSTACK_MONITOR") != "headless":
            if sys.platform == "darwin":
                cmd = (
                    ["open", "-na", "Google Chrome", "--args", "--app=" + url]
                    if Path("/Applications/Google Chrome.app").exists()
                    else ["open", url]
                )
            else:
                cmd = ["xdg-open", url]
            try:
                subprocess.run(cmd, check=True, timeout=6, stdout=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                if force:
                    print(url)
                raise
            config["opened"] = {
                "pid": server["pid"],
                "repo": str(root),
                "thread": thread,
                "turn": invocation,
                "at": time.time(),
            }
            write(file, config)
        if force:
            print(
                "Opened limstack monitor"
                if os.environ.get("LIMSTACK_MONITOR") != "headless"
                else url
            )


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--serve", action="store_true")
    args.add_argument("--prompt", action="store_true")
    options = args.parse_args()
    if options.serve:
        serve()
    elif options.prompt:
        try:
            event = json.load(sys.stdin)
            match = re.search(
                r"(?i)^\s*(?:please\s+)?(?:use\s+|run\s+)?\$limstack(?=\s|$|[.,!?])(?:\s+(?:resume|monitor)\s+([a-z][a-z0-9-]{0,47})\b)?",
                event.get("prompt", ""),
            )
            if match and event.get("hook_event_name") == "UserPromptSubmit":
                os.chdir(event["cwd"])
                os.environ["CODEX_THREAD_ID"] = event.get("session_id", "")
                launch(
                    match[1],
                    invocation=event.get("turn_id", "") or secrets.token_hex(8),
                )
        except (
            OSError,
            ValueError,
            KeyError,
            RuntimeError,
            subprocess.SubprocessError,
        ) as error:
            print("limstack monitor:", error, file=sys.stderr)
