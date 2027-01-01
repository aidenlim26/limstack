"""Explicitly invoked limstack worktree coordination and correction checks."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

from assurance import Kind, Receipt, select
from routing import ROLES, TASKS, classify, resolve


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(*args, cwd=None):
    result = subprocess.run(
        ["git", *args], cwd=cwd, text=True, stdout=subprocess.PIPE, check=True
    )
    return result.stdout.rstrip("\n")


def revision(path, ref="HEAD"):
    return git("rev-parse", "--verify", ref, cwd=path)


def clean(path):
    require(
        not git("status", "--porcelain", cwd=path),
        f"Commit or isolate changes in {path}",
    )


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(handle.name, path)


def guarded(path, child):
    folder = path / ".limstack"
    require(not folder.is_symlink(), "Unexpected rule directory symlink")
    target = folder / child
    require(target == target.resolve(), "Unexpected symlink in " + child)
    return target


def registry(path):
    file = guarded(path, "LINT_RULES.md")
    if not file.exists():
        require(not list(guarded(path, "issues").glob("*.md")), "Missing rulebook")
        return {}
    result = {}
    for line in file.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split(" | ")
        require(len(fields) == 4, f"Malformed rule entry {line!r}")
        ident, status, problem, remedy = fields
        require(
            re.fullmatch(r"ls-\d{3,}\.\d{2,}", ident) and ident not in result,
            "Invalid or duplicate rule ID",
        )
        require(
            status in ("pending", "active") and problem and remedy, "Incomplete rule"
        )
        result[ident] = fields
    return result


def write_book(path, rows):
    lines = ["# limstack lint rules", "", "## ID / status / problem / correction", ""]
    lines.extend(" | ".join(fields) for fields in rows.values())
    save(guarded(path, "LINT_RULES.md"), "\n".join(lines) + "\n")


def check_entry(path, ident, fields):
    family = ident.split(".")[0]
    checker = guarded(path, "checks/" + family + ".py")
    issue = guarded(path, "issues/" + ident + ".md")
    require(issue.is_file() and issue.read_text().strip(), "Missing issue record")
    require(checker.is_file(), "Missing checker")
    for case in ("bad", "fixed", "valid", "--current"):
        argument = case
        if case != "--current":
            fixture = guarded(path, "fixtures/" + ident + "/" + case)
            require(
                fixture.is_dir() and any(fixture.iterdir()),
                "Missing proof case " + case,
            )
            argument = str(fixture)
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(checker), argument],
            cwd=path,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if case == "bad":
            require(
                proc.returncode == 1 and family in proc.stdout.splitlines(),
                "Expected the original defect to fail with " + family,
            )
        else:
            require(
                proc.returncode == 0,
                case
                + " failed. "
                + fields[3]
                + " "
                + (proc.stdout + proc.stderr)[-500:],
            )


def audit(path, prior):
    rows = registry(path)
    issue_dir = path / ".limstack/issues"
    issues = {p.stem for p in issue_dir.glob("*.md")}
    failures = sorted(issues.symmetric_difference(rows))
    for key, entry in prior.items():
        if rows.get(key) != entry:
            failures.append(key + " baseline changed")
    for ident, fields in rows.items():
        try:
            require(fields[1] == "active", "Pending correction")
            check_entry(path, ident, fields)
            print(ident, "PASS")
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            print(ident, "BLOCKED", exc)
            failures.append(ident)
    require(not failures, "Rule audit blocked by " + ", ".join(failures))


def suite(path, gates, prior, record):
    clean(path)
    head = revision(path)
    audit(path, prior)
    for gate in gates:
        record(gate, "running")
        try:
            subprocess.run(gate.argv, cwd=path, check=True)
        except (OSError, subprocess.SubprocessError):
            record(gate, "failed")
            raise
        record(gate, "passed")
    clean(path)
    require(revision(path) == head, "Revision changed during verification")
    return head


def name(value):
    require(
        re.fullmatch("[a-z][a-z0-9-]{0,47}", value),
        "Use lowercase letters, digits and hyphens",
    )
    return value


def remote_id(remote, branch):
    result = git("ls-remote", "--refs", remote, "refs/heads/" + branch)
    return result.split()[0] if result else None


def contains(path, ancestor, tip):
    return (
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, tip], cwd=path
        ).returncode
        == 0
    )


def merge(path, tips):
    for tip in tips:
        if not contains(path, tip, "HEAD"):
            git("merge", "--no-ff", "--no-edit", tip, cwd=path)


def ownership(path, base, scopes, inputs):
    # A refresh brings in upstream edits. Inspect only the worker's own commits
    # and any edits beyond Git's automatic two-parent merge.
    commits = git("rev-list", "HEAD", "--not", base, *inputs, cwd=path)
    for commit in commits.splitlines():
        parents = git("show", "-s", "--format=%P", commit, cwd=path).split()
        require(len(parents) in (1, 2), "Unexpected worker history")
        before = parents[0]
        if len(parents) == 2:
            before = git("merge-tree", "--write-tree", *parents, cwd=path)
        changed = git(
            "diff", "--no-renames", "--name-only", "-z", before, commit, cwd=path
        )
        for file in filter(None, changed.split("\0")):
            require(
                any(file == scope or file.startswith(scope + "/") for scope in scopes),
                "Unowned path " + file,
            )


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    watch = actions.add_parser("monitor", help="Open the local worker dashboard")
    watch.add_argument("run", nargs="?", type=name)
    watch.add_argument("--owner", nargs=2, metavar=("TASK", "THREAD"))
    watch.add_argument("--task", nargs=2, metavar=("KEY", "SUMMARY"), help="Record a short public-safe task description")
    watch.add_argument("--update", nargs=2, metavar=("KEY", "PROGRESS"), help="Record a short public-safe work update")
    watch.add_argument("--resume", action="store_true")
    watch.add_argument("--auto", action="store_true", help="Reuse a recent automatic launch")
    route = actions.add_parser("route", help="Preview a task-specific pstack guide")
    route.add_argument("goal")
    route.add_argument("--kind", choices=TASKS)
    route.add_argument("--role", choices=ROLES, default="lead")
    route.add_argument(
        "--read", action="store_true", help="Include the selected guide as text"
    )
    for (
        action
    ) in (
        "start status add refresh publish combine issue activate verify finish".split()
    ):
        p = actions.add_parser(action)
        p.add_argument("run")
        if action in ("start", "add"):
            p.add_argument("--kind", choices=TASKS)
        if action == "start":
            p.add_argument("goal")
            p.add_argument("--remote", default="origin")
            for flag, stage in (
                ("--fast", "workers and candidate"),
                ("--gate", "candidate only"),
            ):
                p.add_argument(
                    flag,
                    nargs=2,
                    action="append",
                    default=[],
                    metavar=("KIND", "COMMAND"),
                    help=f"Pin a check for {stage}. Kinds: "
                    + ", ".join(k.value for k in Kind if k != Kind.EXTRA),
                )
        if action in ("add", "refresh", "publish"):
            p.add_argument("worker")
        if action == "add":
            p.add_argument("paths", nargs="+")
            p.add_argument("--needs", nargs="+", default=[])
        if action in ("publish", "verify"):
            p.add_argument(
                "--check",
                action="append",
                default=[],
                help="Add a check to the pinned plan",
            )
        if action == "issue":
            p.add_argument("family")
            p.add_argument("problem")
            p.add_argument("fix")
        if action == "activate":
            p.add_argument("entry")
        if action == "finish":
            p.add_argument("--approved", required=True)
    return cli


def observe(run, action):
    try:
        from monitor import launch
        launch(run, action)
    except (OSError, RuntimeError, subprocess.SubprocessError, ImportError) as error:
        print("limstack monitor:", error, file=sys.stderr)


def main():
    args = parser().parse_args()
    if args.action == "monitor":
        from monitor import launch
        if (args.owner or args.task or args.update) and not args.run:
            raise ValueError("Owner registration needs a run ID")
        launch(
            args.run,
            "resume" if args.resume else "monitor",
            args.owner,
            force=not args.auto,
            task=args.task,
            progress=args.update,
        )
        return
    if args.action == "route":
        if args.role in ("lead", "verifier"):
            observe(None, "route")
        print(
            json.dumps(
                resolve(args.kind or classify(args.goal), args.role, args.read),
                ensure_ascii=False,
            )
        )
        return
    require(
        Path(git("rev-parse", "--show-toplevel")).resolve() == Path.cwd(),
        "Run at the repository root",
    )
    common = Path(git("rev-parse", "--git-common-dir")).resolve()
    run = name(args.run)
    root = common / "limstack" / run
    manifest = root / "state.json"
    prefix = "limstack/" + run + "/"
    candidate = root / "candidate"
    action = args.action
    if action == "start":
        if args.fast or args.gate:
            select(args.fast, args.gate, [], "candidate")
        clean(Path.cwd())
        require(not root.exists(), "Run exists. Use status.")
        name(args.remote)
        ref = git("symbolic-ref", "HEAD")
        base = revision(".")
        destination = git("remote", "get-url", "--push", "--all", args.remote)
        require(
            destination == git("remote", "get-url", args.remote),
            "Require one matching fetch and push URL",
        )
        require(
            git(
                "config",
                "--bool",
                "--default",
                "false",
                "--get",
                "remote." + args.remote + ".mirror",
            )
            == "false",
            "Mirror remote",
        )
        kind = args.kind or classify(args.goal)
        prior = registry(Path.cwd())
        require(
            all(row[1] == "active" for row in prior.values()),
            "Resolve existing pending rules before starting",
        )
        root.mkdir(mode=0o700, parents=True)
        git("worktree", "add", "-b", prefix + "candidate", str(candidate), base)
        save(
            manifest,
            json.dumps(
                dict(
                    base=base,
                    ref=ref,
                    goal=args.goal,
                    kind=kind,
                    remote=args.remote,
                    destination=destination,
                    fast=args.fast,
                    gates=args.gate,
                    workers={},
                    baseline=prior,
                    issues=[],
                    phase="working",
                )
            ),
        )
        observe(run, "start")
        print(json.dumps(resolve(kind, "lead")))
        print(base, candidate)
        return
    require(
        manifest.is_file(), "Unknown or interrupted run. Inspect the run directory."
    )
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(manifest.read_text())
        kind = state.get("kind", "feature")
        workers = state["workers"]
        remote = state["remote"]
        base = state["base"]
        if action == "status":
            print(
                json.dumps(
                    {k: v for k, v in state.items() if k != "destination"}, indent=2
                )
            )
            return
        require(state["phase"] != "finished", "Run already finished")
        require(revision(".", state["ref"]) == base, "Base moved. Replan.")
        require(
            git("remote", "get-url", "--push", "--all", remote)
            == state["destination"]
            == git("remote", "get-url", remote),
            "Remote changed",
        )
        require(
            git(
                "config",
                "--bool",
                "--default",
                "false",
                "--get",
                "remote." + remote + ".mirror",
            )
            == "false",
            "Mirror remote",
        )

        def persist():
            save(manifest, json.dumps(state, indent=2))

        def invalidate():
            state["phase"] = "working"
            for field in ("verified", "checks", "approved_rules", "evidence", "extra"):
                state.pop(field, None)
            persist()

        def plan(stage, extra):
            return select(state.get("fast", []), state.get("gates", []), extra, stage)

        def run_suite(path, target, stage):
            gates = plan(stage, args.check)
            evidence = {"revision": revision(path), "results": []}
            target["evidence"] = evidence
            target.pop("checks", None)
            target.pop("extra", None)
            persist()

            def record(gate, outcome):
                results = evidence["results"]
                if outcome == "running":
                    results.append(
                        {"kind": gate.kind.value, "command": shlex.join(gate.argv)}
                    )
                results[-1]["outcome"] = outcome
                persist()

            tested = suite(path, gates, state["baseline"], record)
            require(tested == evidence["revision"], "Revision changed before checks")
            target["checks"] = [shlex.join(g.argv) for g in gates]
            target["extra"] = args.check
            return tested

        def ready(key, seen):
            if key in seen:
                return workers[key]["tip"]
            item = workers[key]
            tip = item.get("tip")
            local = revision(item["path"])
            require(
                tip and local == tip == remote_id(remote, item["branch"]),
                "Stale worker " + key,
            )
            require(item.get("checks"), "Repeat failed checks for " + key)
            if "evidence" in item or "fast" in state:
                Receipt.read(item.get("evidence")).approve(
                    local, tip, plan("worker", item.get("extra", []))
                )
            clean(item["path"])
            require(
                git("branch", "--show-current", cwd=item["path"]) == item["branch"],
                "Worker switched branch",
            )
            require(
                item["inputs"] == {k: ready(k, seen) for k in item["needs"]},
                "Refresh " + key,
            )
            seen.add(key)
            return tip

        def pins():
            seen = set()
            return {k: ready(k, seen) for k in workers}

        if action in ("add", "publish", "refresh"):
            key = name(args.worker)
            require(key not in ("candidate", "result"), "Reserved branch")
            if action == "add":
                require(
                    key not in workers and all(k in workers for k in args.needs),
                    "Check worker and dependencies",
                )
                paths = [p.rstrip("/") for p in args.paths]
                owned = [p for w in workers.values() for p in w["paths"]] + [
                    ".limstack",
                    ".git",
                ]
                for path in paths:
                    require(
                        path
                        and not Path(path).is_absolute()
                        and ".." not in Path(path).parts
                        and str(Path(path)) == path
                        and path != ".",
                        "Use canonical relative paths",
                    )
                    for other in owned:
                        a, b = path.casefold() + "/", other.casefold() + "/"
                        require(
                            not (a.startswith(b) or b.startswith(a)),
                            "Ownership collision " + path,
                        )
                branch = prefix + key
                require(
                    remote_id(remote, branch) is None, "Remote branch already exists"
                )
                invalidate()
                path = root / ("work-" + key)
                git("worktree", "add", "-b", branch, str(path), base)
                workers[key] = dict(
                    branch=branch,
                    path=str(path),
                    paths=paths,
                    needs=args.needs,
                    kind=args.kind or kind,
                    inputs={},
                    start=base,
                )
                persist()
            item = workers[key]
            path = Path(item["path"])
            require(
                git("branch", "--show-current", cwd=path) == item["branch"],
                "Unexpected worker branch",
            )
            inputs = {k: ready(k, set()) for k in item["needs"]}
            clean(path)
            if action in ("add", "refresh"):
                invalidate()
                merge(path, inputs.values())
                if not item["inputs"] and "tip" not in item and action == "add":
                    item["start"] = revision(path)
                item["inputs"] = inputs
                print(json.dumps(resolve(item.get("kind", kind), "worker")))
                print(path, item["branch"], revision(path))
            else:
                require(inputs == item["inputs"], "Refresh changed dependencies")
                invalidate()
                for tip in [item["start"], *inputs.values()]:
                    require(contains(path, tip, "HEAD"), "Missing dependency")
                require(contains(path, base, item["start"]), "Unknown base")
                ownership(path, base, item["paths"], inputs.values())
                require(
                    revision(path) != item["start"],
                    "Commit the worker changes before publishing",
                )
                tested = run_suite(path, item, "worker")
                dest = "refs/heads/" + item["branch"]
                old = remote_id(remote, item["branch"])
                require(old in (item.get("tip"), tested), "Remote moved independently")
                if old:
                    require(contains(path, old, tested), "Keep published history")
                if old != tested:
                    git(
                        "push",
                        "--no-follow-tags",
                        "--recurse-submodules=no",
                        remote,
                        tested + ":" + dest,
                        cwd=path,
                    )
                require(
                    remote_id(remote, item["branch"]) == tested == revision(path),
                    "Push mismatch",
                )
                item.update(tip=tested)
                print(item["branch"], tested)
        elif action in ("issue", "activate"):
            invalidate()
            rows = registry(candidate)
            require(
                git("branch", "--show-current", cwd=candidate) == prefix + "candidate",
                "Unexpected candidate branch",
            )
            if action == "issue":
                require(re.fullmatch(r"ls-\d{3,}", args.family), "Use ls-001 format")
                require(
                    all(
                        s.strip() and "|" not in s and len(s.splitlines()) == 1
                        for s in (args.problem, args.fix)
                    ),
                    "Use one line per field",
                )
                history = [
                    int(k.split(".")[1])
                    for k in rows
                    if k.startswith(args.family + ".")
                ]
                ident = args.family + ".%02d" % (max(history, default=0) + 1)
                issue = guarded(candidate, "issues/" + ident + ".md")
                require(not issue.exists(), "Preserve the existing record")
                state["issues"].append(ident)
                persist()
                rows[ident] = [ident, "pending", args.problem, args.fix]
                save(
                    issue,
                    f"# {ident}\n\nObserved at {revision(candidate)}\n\n{args.problem}\n\nCorrection — {args.fix}\n",
                )
                for case in ("bad", "fixed", "valid"):
                    guarded(candidate, "fixtures/" + ident + "/" + case).mkdir(
                        parents=True, exist_ok=True
                    )
                print(json.dumps(resolve(kind, "correction")))
                print(ident, issue)
            else:
                require(args.entry in rows, "Unregistered entry")
                check_entry(candidate, args.entry, rows[args.entry])
                rows[args.entry][1] = "active"
            write_book(candidate, rows)
        else:
            require(workers, "Assign a writer first")
            require(
                git("branch", "--show-current", cwd=candidate) == prefix + "candidate",
                "Unexpected candidate branch",
            )
            clean(candidate)
            current = pins()
            if action == "combine":
                invalidate()
                merge(candidate, current.values())
                state["combined"] = current
                print(candidate, revision(candidate))
            else:
                require(state.get("combined") == current, "Recombine changed branches")
                require(
                    all(
                        contains(candidate, tip, "HEAD")
                        for tip in [base, *current.values()]
                    ),
                    "Lost input",
                )
                entries = registry(candidate)
                require(set(state["issues"]) <= entries.keys(), "Missing issue")
                require(
                    set(entries) == set(state["baseline"]) | set(state["issues"]),
                    "Unrecorded issue",
                )
                if action == "verify":
                    invalidate()
                    checked = run_suite(candidate, state, "candidate")
                    require(pins() == current, "Worker changed while checking")
                    state["approved_rules"] = registry(candidate)
                    state.update(phase="verified", verified=checked)
                    print(json.dumps(resolve(kind, "verifier")))
                    print("Review", checked)
                else:
                    receipt = Receipt.read(state.get("evidence"))
                    require(
                        state["phase"] == "verified"
                        and state.get("verified") == receipt.revision,
                        "Verify the candidate before approval",
                    )
                    receipt.approve(
                        revision(candidate),
                        args.approved,
                        plan("candidate", state.get("extra", [])),
                    )
                    tree = revision(candidate, receipt.revision + "^{tree}")
                    branch = "refs/heads/" + prefix + "result"
                    require(
                        registry(candidate) == state["approved_rules"],
                        "Registry changed",
                    )
                    result = git("commit-tree", tree, "-p", base, "-m", state["goal"])
                    git("update-ref", branch, result, "0" * len(result))
                    require(
                        revision(".", result + "^{tree}") == tree
                        and git("show", "-s", "--format=%P", result) == base,
                        "Result mismatch",
                    )
                    state.update(phase="finished", result=result)
                    print(branch, result)
        persist()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit("limstack blocked — " + str(exc))
