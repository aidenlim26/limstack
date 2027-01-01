"""Pure verification policy. Only the CLI executes the selected argument lists."""

from dataclasses import dataclass
from enum import Enum
import shlex
from typing import Iterable, Literal, Sequence


class Kind(str, Enum):
    STATIC = "static"
    BEHAVIOR = "behavior"
    PROPERTY = "property"
    MUTATION = "mutation"
    MODEL = "model"
    RUNTIME = "runtime"
    BUILD = "build"
    EVAL = "eval"
    EXTRA = "extra"


@dataclass(frozen=True)
class Gate:
    kind: Kind
    argv: tuple[str, ...]

    @classmethod
    def parse(cls, kind: str, command: str) -> "Gate":
        argv = tuple(shlex.split(command))
        if not argv or not argv[0] or "\0" in command:
            raise ValueError("Supply a non-empty executable and arguments")
        return cls(Kind(kind), argv)


def select(
    fast: Iterable[Sequence[str]],
    combined: Iterable[Sequence[str]],
    extra: Iterable[str],
    stage: Literal["worker", "candidate"],
) -> tuple[Gate, ...]:
    gates = [Gate.parse(kind, command) for kind, command in fast]
    if stage == "candidate":
        gates.extend(Gate.parse(kind, command) for kind, command in combined)
    gates.extend(Gate.parse("extra", command) for command in extra)
    if not gates:
        raise ValueError(
            "No checks for this stage. Supply --check or pin --fast at start."
        )
    return tuple(dict.fromkeys(gates))


@dataclass(frozen=True)
class Receipt:
    revision: str
    passed: tuple[Gate, ...]

    @classmethod
    def read(cls, evidence: object) -> "Receipt":
        if not isinstance(evidence, dict) or not isinstance(
            evidence.get("revision"), str
        ):
            raise ValueError("Missing revision evidence. Repeat verification.")
        rows = evidence.get("results")
        if not isinstance(rows, list) or not rows:
            raise ValueError("No gate evidence. Repeat verification.")
        passed = []
        for row in rows:
            if (
                not isinstance(row, dict)
                or row.get("outcome") != "passed"
                or not isinstance(row.get("kind"), str)
                or not isinstance(row.get("command"), str)
            ):
                raise ValueError("Incomplete gate evidence. Repeat verification.")
            passed.append(Gate.parse(row["kind"], row["command"]))
        return cls(evidence["revision"], tuple(passed))

    def approve(self, head: str, approved: str, required: tuple[Gate, ...]) -> None:
        if not head or self.revision != head or approved != head:
            raise ValueError("Review the verified candidate")
        if not required or self.passed != required:
            raise ValueError("Verification plan changed. Verify again.")
