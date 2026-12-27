"""Your variables: tokens and settings the commands of the agent run with. The agent reads the name and the description
of each one, to know when to use it, and never the value of a hidden one (a secret): it goes only to a command that
names it, after you allow it, and is masked in what that command prints."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path

from .providers import load_providers
from .tree.place import project_of
from .vault import AUTH_FILE, change_part, read_part

PART = "variables"  # of the vault
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MIN_HIDDEN = 8  # characters: a shorter value would be masked in every place it shows up by chance
HEADER = (
    "The user keeps these variables for your commands. Use one when its description fits the task, by its name "
    "($NAME). Every command has the ones not marked as secret. A secret is only in a command that names it, run with "
    "run_with_secrets, which asks the user each time. You do not see its value, and must not try to: do not print it, "
    "transform it, write it to a file, or send it anywhere its description does not say."
)


@dataclass(frozen=True)
class Variable:
    name: str
    about: str  # when to use it: what the agent reads
    value: str = field(default="", repr=False)
    hidden: bool = True
    project: str = ""  # the folder it is for; empty for every one


def name_error(name: str) -> str | None:
    return None if NAME.fullmatch(name.strip()) else "letters, numbers and _ (GITHUB_TOKEN)"


def value_error(value: str, *, hidden: bool) -> str | None:
    if hidden and len(value) < MIN_HIDDEN:
        return f"a secret needs {MIN_HIDDEN} characters or more: a short one shows up by chance in other text"
    return None


def _parse(saved: list) -> list[Variable]:
    try:
        return [Variable(str(v["name"]), str(v["about"]), str(v["value"]), v["hidden"] is not False,
                         str(v["project"])) for v in saved]
    except (KeyError, TypeError) as e:
        raise ValueError(f"{AUTH_FILE} has a variable that was not written by the chat") from e


def variables(root: Path) -> tuple[Variable, ...]:
    """Those of every project and those of this one. Raises OSError or ValueError when they cannot be read."""
    return tuple(v for v in _parse(read_part(PART)) if v.project in ("", str(project_of(root))))


def in_effect(found: tuple[Variable, ...]) -> tuple[Variable, ...]:
    """One of each name: the one of the project wins."""
    return tuple({v.name: v for v in sorted(found, key=_of_a_project)}.values())


def secrets_of() -> tuple[tuple[str, str], ...]:
    """(name, value) of what no agent may read: every hidden variable, of any project (Home works in all of them), and
    the keys of the providers."""
    return (*((v.name, v.value) for v in _parse(read_part(PART)) if v.hidden),
            *((p.id, p.key) for p in load_providers()[0] if len(p.key) >= MIN_HIDDEN))


def _of_a_project(v: Variable) -> bool:
    return bool(v.project)


def _put(saved: list, *, old: Variable | None, new: Variable | None) -> list:
    gone = {(v.name, v.project) for v in (old, new) if v is not None}
    kept = [v for v in _parse(saved) if (v.name, v.project) not in gone]
    return [asdict(v) for v in (*kept, *([new] if new else ()))]


def save_variable(new: Variable, old: Variable | None = None):
    """Cmd: add it, or put it in the place of `old`."""
    return change_part(PART, partial(_put, old=old, new=new))


def forget_variable(old: Variable):
    return change_part(PART, partial(_put, old=old, new=None))


def env_text(found: tuple[Variable, ...]) -> str:
    """What the agent is told; empty without variables."""
    if not found:
        return ""
    return "\n".join((HEADER, *(f"- {v.name}{' (secret)' if v.hidden else ''}: {v.about}" for v in found)))
