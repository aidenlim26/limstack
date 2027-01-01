"""Check the imports and direct process APIs used by the installed scripts."""

import ast
from pathlib import Path
import sys
import tokenize

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "limstack/scripts"
LOCAL_IMPORTS = {
    "limstack.py": {"assurance", "monitor", "routing"},
    "monitor.py": {"observe"},
}
PROCESS_OWNERS = {"limstack.py", "monitor.py"}
PROCESS_MODULES = {"_posixsubprocess", "_winapi", "multiprocessing", "pty", "subprocess"}
SHELL_HELPERS = {"subprocess.getoutput", "subprocess.getstatusoutput"}
SUBPROCESS_CALLS = {
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "subprocess.run",
}
OS_PROCESS_NAMES = {"fork", "forkpty", "popen", "system"}
OS_PROCESS_PREFIXES = ("exec", "posix_spawn", "spawn", "startfile")


def imported_names(node):
    if isinstance(node, ast.Import):
        for alias in node.names:
            root = alias.name.split(".")[0]
            yield alias.name, alias.asname or root, alias.name if alias.asname else root
    elif isinstance(node, ast.ImportFrom) and not node.level:
        for alias in node.names:
            qualified = f"{node.module}.{alias.name}"
            yield qualified, alias.asname or alias.name, qualified


def qualified_name(node, aliases):
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{qualified_name(node.value, aliases)}.{node.attr}"
    return ""


def uses_other_process_api(name):
    module, _, member = name.partition(".")
    if module in {"os", "posix", "nt"}:
        return member in OS_PROCESS_NAMES or member.startswith(OS_PROCESS_PREFIXES)
    if module == "asyncio":
        return member.rsplit(".", 1)[-1].startswith("create_subprocess_")
    return name in {
        "concurrent.futures.ProcessPoolExecutor",
        "concurrent.futures.process.ProcessPoolExecutor",
    }


def check_source(path, source):
    """Return line-numbered diagnostics for statically visible imports and calls."""
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as error:
        return [f"{path}:{error.lineno}: {error.msg}"]

    errors = []
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            errors.append((node.lineno, "Use absolute imports in installed scripts"))
        for imported, binding, target in imported_names(node):
            aliases[binding] = target
            root = imported.split(".")[0]
            if (
                root not in sys.stdlib_module_names
                and root not in LOCAL_IMPORTS.get(path, ())
            ):
                errors.append((node.lineno, f"Disallowed import {imported}"))
            elif root in PROCESS_MODULES and not (
                root == "subprocess" and path in PROCESS_OWNERS
            ):
                errors.append((node.lineno, f"Process module {root} is outside its owner"))
            elif imported.endswith(".*") or uses_other_process_api(imported):
                errors.append((node.lineno, f"Disallowed import {imported}"))
            elif imported in SHELL_HELPERS:
                errors.append((node.lineno, f"Use argument lists instead of {imported}"))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = qualified_name(node.func, aliases)
        if uses_other_process_api(name):
            errors.append((node.lineno, f"Use the owned subprocess APIs instead of {name}"))
        elif name in SHELL_HELPERS:
            errors.append((node.lineno, f"Use argument lists instead of {name}"))
        elif name in SUBPROCESS_CALLS and any(
            keyword.arg == "shell"
            and not (
                isinstance(keyword.value, ast.Constant) and keyword.value.value is False
            )
            for keyword in node.keywords
        ):
            errors.append((node.lineno, f"Use argument lists with shell disabled in {name}"))

    return [f"{path}:{line}: {message}" for line, message in sorted(set(errors))]


def main():
    errors = []
    for path in sorted(SCRIPTS.rglob("*.py")):
        with tokenize.open(path) as source:
            errors.extend(check_source(path.relative_to(SCRIPTS).as_posix(), source.read()))
    for error in errors:
        print(f"limstack/scripts/{error}", file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
