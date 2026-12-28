"""Resolve one relevant pstack document without executing external instructions."""

import os
from pathlib import Path
import re

# Each pair maps a verifiable outcome to the lead and implementation guides.
TASKS = {
    "feature": ("feature", "principle-prove-it-works"),
    "bug-fix": ("bug-fix", "tdd"),
    "performance": ("perf-issue", "benchmark-checklist"),
    "refactor": ("refactoring", "principle-test-behavior-not-implementation"),
    "investigate": ("investigation", "how"),
    "architecture": ("architect", "architect"),
    "state": ("architect", "statechart"),
    "docs": ("technical-writing", "technical-writing"),
    "visual": ("visual-parity", "principle-experience-first"),
    "review": ("blast-radius", "blast-radius"),
    "adversarial": ("interrogate", "interrogate"),
}
PLAYBOOKS = {
    "feature",
    "bug-fix",
    "perf-issue",
    "refactoring",
    "investigation",
    "visual-parity",
}
ROLES = ("lead", "worker", "verifier", "correction")
HINTS = (
    ("adversarial", r"adversarial review|interrogate|stress test this design"),
    ("review", r"review|audit|blast radius"),
    ("investigate", r"investigate|diagnose|explain|why|how does|trace"),
    (
        "performance",
        r"latency|profil\w*|bottleneck|speed up|slowdown|performance|optimi[sz]e|benchmark",
    ),
    (
        "bug-fix",
        r"fix(?:es|ing)?|debug|regression|crash(?:es)?|broken|fails?|failing|incorrect",
    ),
    ("refactor", r"refactor\w*|restructure|rename|extract"),
    ("state", r"state machine|state transitions?|statechart"),
    ("architecture", r"architect\w*|design the api|module boundaries"),
    ("visual", r"visual parity|match (?:the )?(?:design|screenshot|mockup)"),
    ("docs", r"readme|documentation|docs|write a guide"),
)


def classify(goal):
    for kind, pattern in HINTS:
        if re.search(r"\b(?:" + pattern + r")\b", goal, re.I):
            return kind
    return "feature"


def resolve(kind, role, read=False):
    lead, worker = TASKS[kind]
    guide = {
        "lead": lead,
        "worker": worker,
        "correction": "correct",
        "verifier": "interrogate" if kind == "adversarial" else "blast-radius",
    }[role]
    route = dict(kind=kind, role=role, guide=guide, source="limstack")
    configured = os.environ.get("LIMSTACK_PSTACK_ROOT")
    root = Path(configured) if configured else Path.home() / ".codex/pstack/0.15.51"
    if not root.is_absolute():
        return route
    try:
        skills = root.resolve() / "skills"
        ref = (
            skills / "poteto-mode" / "playbooks" / (guide + ".md")
            if guide in PLAYBOOKS
            else skills / guide / "SKILL.md"
        )
        if (
            ref.resolve(strict=True) != ref
            or not ref.is_file()
            or not 0 < ref.stat().st_size <= 262144
        ):
            return route
        if read:
            content = ref.read_text(encoding="utf-8")
            if not content.strip():
                return route
    except (OSError, RuntimeError, UnicodeError):
        return route
    route.update(source="pstack", path=str(ref))
    if read:
        route["content"] = content
    return route
