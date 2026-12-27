"""The files you write for the agents, in the chat's state folder: instructions and hooks, and the shelves of agents,
skills and rules. Each thing on a shelf is on in every project or only in some. No tool of an agent opens them and a
repository cannot bring its own: what comes from one (fetched.py) is here only after you read and accepted it."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from .store import project_key, state_dir
from .tree.place import project_of

OWN = "tuitela-own"  # the folder of all of it
AGENTS, SKILLS, RULES, PROMPTS = "agents", "skills", "rules", "prompts"  # the shelves
ORIGINALS = "originals"  # what your agents and prompts started from, to say when an update changed it
SKILL_FILE = "SKILL.md"
ARCHIVE = "archive"  # what you removed or replaced, for you to take back by hand
SWITCHES = "on.json"
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")  # of a thing on a shelf: also a file name and a /command
MAX_NAME = 64
FENCE = "---"  # around the fields at the start of a file


def own_path(root: Path | None, name: str) -> Path:
    """A file you write for one project, or for every one (`root` None)."""
    folder = state_dir() / OWN
    return folder / f"general-{name}" if root is None else folder / project_key(project_of(root)) / name


def own_text(path: Path) -> str | None:
    """What one of your files says; None when you never made it. A link is an error: a command of the agent could write
    where it leads."""
    top = state_dir() / OWN
    link = next((p for p in (path, *path.parents) if p.is_relative_to(top) and p.is_symlink()), None)
    if link is not None:
        raise OSError(f"{link} is a link: put the real one there")
    return path.read_text(encoding="utf-8") if path.exists() else None


def write_own(path: Path, text: str) -> None:
    """The whole file or nothing: a crash leaves the old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        Path(tmp).replace(path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------- the shelves


def shelf(kind: str) -> Path:
    return state_dir() / OWN / kind


def path_of(kind: str, name: str) -> Path:
    """The file that says what it is; that of a skill is in a folder with the others it has."""
    return shelf(kind) / name / SKILL_FILE if kind == SKILLS else shelf(kind) / f"{name}.md"


def names_on(kind: str) -> tuple[str, ...]:
    """What is on a shelf, by name. Hidden files are not: an editor or a crash leaves them."""
    if not shelf(kind).is_dir():
        return ()
    found = (p.name if kind == SKILLS else p.stem for p in shelf(kind).iterdir()
             if (p.is_dir() if kind == SKILLS else p.suffix == ".md") and not p.name.startswith("."))
    return tuple(sorted(found))


def name_problem(name: str) -> str | None:
    if NAME.fullmatch(name) and len(name) <= MAX_NAME:
        return None
    return "small letters, numbers and - between them (code-review)"


class Fields(yaml.SafeLoader):
    """No aliases: a few lines of one inside another are gigabytes as text."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("an alias (*name) is not taken here")
        return super().compose_node(parent, index)


def fields_of(text: str) -> tuple[dict[str, Any], str]:
    """The fields between the `---` at the start of a file, and the rest. Raises ValueError when they are not right."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != FENCE:
        return {}, text.strip()
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == FENCE), None)
    if end is None:
        raise ValueError(f"the {FENCE} at the start has no other to close it")
    try:
        fields = yaml.load("\n".join(lines[1:end]), Fields) or {}  # noqa: S506  # nosec B506: a SafeLoader
    except (yaml.YAMLError, AttributeError, KeyError, TypeError, RecursionError) as e:  # a wrong tag, or too deep
        raise ValueError(f"the fields at the start are not right: {' '.join(str(e).split())}") from e
    if not isinstance(fields, dict):
        raise ValueError(f"between the {FENCE} there must be fields, such as `description: what it is for`")
    return fields, "\n".join(lines[end + 1:]).strip()


def with_fields(fields: dict[str, Any], body: str) -> str:
    said = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True, width=float("inf"))
    return f"{FENCE}\n{said}{FENCE}\n\n{body.strip()}\n"


def described(fields: dict[str, Any]) -> str:
    """What the assistant reads to know when to use it. Raises ValueError without one."""
    about = " ".join(str(fields.get("description") or "").split())
    if not about:
        raise ValueError("it needs a `description` at the start, which says when to use it")
    return about


# ---------------------------------------------------------------- on and off


@dataclass(frozen=True)
class Switch:
    """Where it is on: in every project or in none, but for some."""

    every: bool = True
    but: tuple[str, ...] = ()
    source: str = ""  # the repository it came from

    def on(self, root: Path) -> bool:
        return self.every != (str(project_of(root)) in self.but)

    def flipped(self, root: Path) -> Switch:
        """The other way in this project."""
        here = str(project_of(root))
        rest = tuple(p for p in self.but if p != here)
        return replace(self, but=rest if here in self.but else (*rest, here))


def switches() -> dict[str, Switch]:
    """kind/name -> where it is on. Raises OSError or ValueError when it cannot be read: a thing you turned off must
    not come back by itself."""
    text = own_text(state_dir() / OWN / SWITCHES)
    if text is None:
        return {}
    try:
        return {str(key): Switch(s["every"] is True, tuple(map(str, s["but"])), str(s["source"]))
                for key, s in json.loads(text).items()}
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        raise ValueError(f"{SWITCHES} was not written by the chat") from e


def set_switch(kind: str, name: str, switch: Switch | None) -> None:
    """Keep it; None forgets it."""
    known = switches()
    known.pop(f"{kind}/{name}", None)
    if switch is not None:
        known[f"{kind}/{name}"] = switch
    write_own(state_dir() / OWN / SWITCHES, json.dumps({key: asdict(s) for key, s in known.items()}, indent=1))


def switch_of(kind: str, name: str) -> Switch:
    return switches().get(f"{kind}/{name}", Switch())


@dataclass(frozen=True)
class Rule:
    """A rule as the settings show it."""

    name: str
    switch: Switch
    about: str = ""  # its first line


def every_rule() -> tuple[Rule, ...]:
    """On or off. Raises OSError or ValueError when they cannot be read."""
    known = switches()
    return tuple(Rule(name, known.get(f"{RULES}/{name}", Switch()),
                      (own_text(path_of(RULES, name)) or "").strip().partition("\n")[0]) for name in names_on(RULES))


def on_in(root: Path, kind: str) -> tuple[str, ...]:
    """The names on a shelf that are on in a project."""
    known = switches()
    return tuple(name for name in names_on(kind) if known.get(f"{kind}/{name}", Switch()).on(root))


# ---------------------------------------------------------------- what changes them


def original_path(kind: str, name: str) -> Path:
    return shelf(ORIGINALS) / f"{kind}-{name}.md"


def keep_original(kind: str, name: str, text: str) -> None:
    write_own(original_path(kind, name), text)


def kept_original(kind: str, name: str) -> str | None:
    """None for a file made before originals were kept, or not from one."""
    return own_text(original_path(kind, name))


def create(kind: str, name: str, text: str) -> Path:
    """A new thing on a shelf, on in every project. Never replaces one."""
    if problem := name_problem(name):
        raise ValueError(f"{name!r} is not a name: {problem}")
    path = path_of(kind, name)
    if path.exists():
        raise FileExistsError(f"there is already {name} among the {kind}")
    original_path(kind, name).unlink(missing_ok=True)  # of one that is gone: not where this one started
    write_own(path, text)
    return path


def put_away(kind: str, name: str) -> Path:
    """Take it off its shelf, with its files: they stay in the archive."""
    path = path_of(kind, name)
    what = path.parent if kind == SKILLS else path
    base = shelf(ARCHIVE) / f"{kind}-{name}-{time.strftime('%Y%m%d-%H%M%S')}"
    new, tries = base.with_name(base.name + what.suffix), 1
    while new.exists():
        tries += 1
        new = base.with_name(f"{base.name}-{tries}{what.suffix}")
    new.parent.mkdir(parents=True, exist_ok=True)
    what.rename(new)
    original_path(kind, name).unlink(missing_ok=True)  # what takes its place did not start there
    return new


def remove(kind: str, name: str) -> Path:
    """Put it away and forget where it was on."""
    new = put_away(kind, name)
    set_switch(kind, name, None)
    return new


# ---------------------------------------------------------------- rules


def rules_of(root: Path) -> list[str]:
    """The rules that are on in a project, for every agent of it."""
    texts = [(name, (own_text(path_of(RULES, name)) or "").strip()) for name in on_in(root, RULES)]
    return [f"Rule of the user ({name}):\n\n{text}" for name, text in texts if text]
