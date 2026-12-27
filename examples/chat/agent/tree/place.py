"""Which folder is a worktree the app made, and of which project: what you set for the project holds in it too.

The worktrees are in $XDG_DATA_HOME/tuitela-chat/worktrees. What is known of each is in the state folder, where no
command of an agent can say that a worktree is of another project.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ..store import state_dir

LEFT_NAMED = 20  # files it names to the agent, of those left behind


@dataclass(frozen=True)
class Tree:
    root: Path
    project: Path
    branch: str
    left: tuple[str, ...] = ()  # changed files that were not brought: secrets, and what your rules do not let be read
    was: str = ""  # what was in it when it was made (make.py)


@dataclass(frozen=True)
class TreeMade:
    """The turn `run` goes on in `root`. With a `problem`, none was made and `root` is the project."""

    run: int
    root: Path
    branch: str = ""
    left: tuple[str, ...] = ()
    problem: str = ""


@dataclass(frozen=True)
class TreeKept:
    """The chat closed, and its worktree has work that is nowhere else."""

    root: Path
    branch: str


def trees_dir() -> Path:
    return _real(Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"))


@cache
def _real(data: Path) -> Path:
    return data.absolute().resolve() / "tuitela-chat" / "worktrees"


def record_path(root: Path) -> Path:
    return state_dir() / "trees" / f"{root.name}.json"


@cache
def _read(path: Path, root: Path) -> Tree:
    """Read once: it never changes, and no other worktree takes its name."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return Tree(root, Path(data["project"]), str(data["branch"]), tuple(map(str, data["left"])), str(data["was"]))


def tree_of(root: Path) -> Tree | None:
    """None when the folder is not one the app made. Its record stays after it is removed."""
    if root.parent != trees_dir():
        return None
    try:
        return _read(record_path(root), root)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def project_of(root: Path) -> Path:
    """The project of a folder a chat works in: itself, but for a worktree."""
    tree = tree_of(root)
    return tree.project if tree else root


def about(tree: Tree) -> str:
    """For the agent that works there."""
    text = (
        f"You work in a git worktree of your own, {tree.root}, on the branch {tree.branch}, because another agent is "
        f"working in the project, {tree.project}. The app made it from the last commit and brought the changes that "
        "were not committed: they were there before you. Change files only here, never in the folder of the project, "
        "and make no other worktree. Files git ignores (.env, .venv, node_modules, builds) are not here: create what "
        "you need. Do not merge into the branch of the project unless the user asks. When you finish, say the name of "
        "the branch and what is not committed.")
    if not tree.left:
        return text
    named = ", ".join(map(repr, tree.left[:LEFT_NAMED])) + (", …" if len(tree.left) > LEFT_NAMED else "")
    return (f"{text} These were left behind, because the read rules do not let them be copied or because they are a "
            f"repository inside this one: {named}.")
