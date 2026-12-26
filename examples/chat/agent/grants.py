"""The permissions you keep between conversations, listed in the settings: the commands that run without asking.

They are in your own folder (library.py), which the file tools of an agent refuse, or it could allow itself. What asks
in every mode still asks: what cannot be undone, what `auto` asks about, a secret, the state of the chat, and what is
not wholly understood (basic.py).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic_ai_harness.permissions import DEFAULT_ASK_COMMANDS

from .basic import CHANGE_FOLDER, folder_in, given_variables, is_of_the_system, is_secret, plain_path, read_steps
from .guardrails import IRREVERSIBLE
from .library import OWN
from .store import state_dir
from .tree.place import project_of

COMMAND, ALLOW = "command", "allow"
# A closed list: what is not on it cannot be allowed, and asks. Tests and builds run the code of the project, which the
# chat cannot see into, so the settings say so.
TESTS = (("pytest",), ("mypy",), ("ruff", "check"), ("ty", "check"))  # they also take paths and QUIET_FLAGS
BUILDS = (("tox",), ("nox",), ("npm", "test"), ("pnpm", "test"), ("yarn", "test"), ("cargo", "test"),
          ("cargo", "check"), ("cargo", "build"), ("cargo", "clippy"), ("go", "test"), ("go", "build"), ("go", "vet"))
TARGETS = (("make",), ("task",), ("npm", "run"), ("pnpm", "run"), ("yarn", "run"))  # the next word names the job
UV_GROUPS = ("--group", "--extra")  # the options of `uv run` that only say what to install
QUIET_FLAGS = ("-q", "-v", "-vv", "-x", "-s", "--lf")
# git shows names and messages with these, never what is in a file
GIT = {"status": ("-s", "--short", "-b", "--branch", "--porcelain"),
       "log": ("--oneline", "--graph", "--all", "--stat", "--decorate")}
COUNT = re.compile(r"-[0-9]+")  # of `git log`
NOT_LISTED = "only tests, builds, git status and git log can be allowed; anything else keeps asking"


@dataclass(frozen=True)
class Grant:
    pattern: str  # for a command, its first words
    project: str = ""  # the folder it holds in; empty: every project
    kind: str = COMMAND
    verdict: str = ALLOW


def grants_path() -> Path:
    return state_dir() / OWN / "permissions.json"


def load_grants() -> tuple[Grant, ...]:
    """All that are saved, of every kind and project. Raises OSError or ValueError."""
    try:
        text = grants_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()
    try:
        return tuple(Grant(**{key: str(value) for key, value in item.items()}) for item in json.loads(text))
    except (TypeError, AttributeError) as e:
        raise ValueError(f"{grants_path()} is not a list of permissions") from e


def _write(grants: tuple[Grant, ...]) -> None:
    path = grants_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps([asdict(g) for g in grants], ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def save_grant(new: Grant) -> None:
    kept = load_grants()
    if new not in kept:
        _write((*kept, new))


def forget_grant(old: Grant) -> None:
    _write(tuple(g for g in load_grants() if g != old))


def allowed_commands(root: Path) -> tuple[str, ...]:
    """Those in effect in `root`. None when they cannot be read: then everything asks, as without them."""
    try:
        kept = load_grants()
    except (OSError, ValueError):
        return ()
    return tuple(g.pattern for g in kept
                 if g.kind == COMMAND and g.verdict == ALLOW and g.project in ("", str(project_of(root))))


def _undoable(words: list[str]) -> bool:
    """Whether it cannot be undone: the words of one that always asks, in order, other words between them."""
    for said in IRREVERSIBLE:
        rest = iter([Path(words[0]).name, *words[1:]])
        if all(word in rest for word in said.split()):
            return True
    return False


def command_error(pattern: str) -> str:
    """Why this cannot be allowed, or ""."""
    if os.name == "nt":  # shortcut: the line is read as a POSIX shell reads it; parse PowerShell when asked
        return "not on Windows yet: a command there cannot be read for sure"
    steps = read_steps(pattern)
    if steps is None or len(steps) != 1 or len(steps[0]) != 1 or not steps[0][0]:
        return "write one command: no pipes, redirections, variables or wildcards"
    words = steps[0][0]
    if _undoable(words):
        return "what cannot be undone always asks"
    return "" if _git_shows_names(words) or _runner(words) else NOT_LISTED


def _runner(words: list[str]) -> tuple[str, ...]:
    """What in TESTS, BUILDS or TARGETS the command runs, maybe through `uv run` or `python -m`; empty for any other."""
    rest = words
    if rest[:2] == ["uv", "run"]:
        rest = rest[2:]
        while len(rest) > 1 and rest[0] in UV_GROUPS and not rest[1].startswith("-"):
            rest = rest[2:]
    if rest[:1] in (["python"], ["python3"]) and rest[1:2] == ["-m"]:
        rest = rest[2:]
    found = next((tool for tool in (*TESTS, *BUILDS) if tuple(rest[: len(tool)]) == tool), ())
    if found:
        return found
    return next((tool for tool in TARGETS if tuple(rest[: len(tool)]) == tool and len(rest) > len(tool)
                 and not rest[len(tool)].startswith("-") and "=" not in rest[len(tool)]), ())


def _git_shows_names(words: list[str]) -> bool:
    """`git status` or `git log` with options that only show names and messages."""
    if len(words) < 2 or words[0] != "git" or words[1] not in GIT:
        return False
    rest = iter(words[2:])
    for word in rest:
        counted = words[1] == "log" and (COUNT.fullmatch(word) or (word == "-n" and next(rest, "").isdecimal()))
        if not counted and word not in GIT[words[1]]:
            return False
    return True


def runs_code(pattern: str) -> bool:
    """Whether what was allowed runs the code of the project, which can read and change files."""
    words = pattern.split()
    return words[:1] != ["git"]


def _sensitive(word: str, here: Path, root: Path) -> bool:
    """Whether a word of a command can reach a secret, the state of the chat or a place out of the project."""
    for part in (word, *word.split()):
        value = (part.partition("=")[2] or part).lstrip("@")  # `@file`: options read from it
        if value.startswith("-") and "/" in value:  # an option with its value glued: -f/etc/passwd
            value = value[value.index("/"):]
        try:
            path = (here / value).resolve()
        except (OSError, RuntimeError, ValueError):
            return True
        state = state_dir().resolve()
        if path.is_relative_to(state) or state.is_relative_to(path) or not path.is_relative_to(root):
            return True
        named = (value, value.rpartition(":")[2])  # `REV:path` of git
        if any(is_secret(Path(name).parts) for name in named) or is_secret(path.relative_to(root).parts):
            return True
    return False


def _narrows(word: str, here: Path, root: Path) -> bool:
    """Whether a word added to a test command only says which tests run, or how much it tells."""
    name = word.partition("::")[0]
    return word in QUIET_FLAGS or (bool(name) and not name.startswith("-") and os.path.exists(here / name)
                                   and plain_path(name, here, root, content=True))


def _covered(words: list[str], start: list[str], here: Path, root: Path) -> bool:
    """Whether the command is the one allowed: as written, or with what only narrows it."""
    if words[: len(start)] != start:
        return False
    added = words[len(start):]
    if _git_shows_names(start):
        return _git_shows_names(words) and (root / ".git").exists()
    return all(_runner(start) in TESTS and _narrows(word, here, root) for word in added)


def _runs(words: list[str], allowed: list[list[str]], here: Path, root: Path, path: list[str]) -> bool:
    if not words or _undoable(words) or any(_sensitive(w, here, root) for w in words[1:]):
        return False
    if words[0] == "git" and not is_of_the_system("git", path, root):
        return False
    return any(_covered(words, start, here, root) for start in allowed)


def is_allowed(command: str, root: Path, patterns: tuple[str, ...]) -> bool:
    """Whether every command in the line is one you allowed, and nothing it names is protected."""
    steps = read_steps(command)
    if not patterns or steps is None or any(re.search(p, command) for p in DEFAULT_ASK_COMMANDS):
        return False
    allowed = [steps_of[0][0] for p in patterns if not command_error(p) for steps_of in [read_steps(p)]]
    root = here = root.resolve()
    if state_dir().resolve().is_relative_to(root):  # a command with no path would read all that is under the project
        return False
    given = given_variables(root)
    if given is None:
        return False
    path = given.get("PATH", os.environ.get("PATH", os.defpath)).split(os.pathsep)
    for piped in steps:
        if len(piped) == 1 and piped[0][:1] == [CHANGE_FOLDER]:
            here = folder_in(piped[0][1:], here, root)
            if here is None or ";" in command or "CDPATH" in given or "CDPATH" in os.environ:
                return False
        elif not all(_runs(words, allowed, here, root, path) for words in piped):
            return False
    return True
