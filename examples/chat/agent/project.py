"""What the agent knows about a project before you say anything: the instructions its repository keeps for agents, yours
(library.py), and the notes in notes.py."""

from __future__ import annotations

import glob
from pathlib import Path
from typing import Any

from .config import git_branch
from .library import OWN, own_path, own_text, rules_of
from .notes import notes_of
from .skills import commands_of
from .store import state_dir
from .tree.place import about, tree_of

INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")  # the harness RepoContext loads the first one that exists
OWN_INSTRUCTIONS = "instructions.md"
FOR_ALL, FOR_THIS = "Instructions of the user, for every project:", "Instructions of the user, for this project:"


def own_inside(root: Path) -> tuple[str, ...]:
    """The pattern of the state folder of the chat when it is inside the project (the home folder): your files, the
    settings and the conversations. Raises ValueError for a project inside that of your files: there the file tools of
    the agent would write its own hooks."""
    base, state = root.resolve(), state_dir()
    top = state / OWN
    if top == base or top in base.parents:
        raise ValueError(f"{root} has your hooks and instructions: open another folder")
    if base not in top.parents:
        return ()
    shut = state if base in state.parents else top
    return (f"{glob.escape(shut.relative_to(base).as_posix())}/**",)


def own_instructions(root: Path) -> list[str]:
    """Your instructions for the agents, those for every project first, your rules, and what to know of a worktree.
    Raises OSError or ValueError when they cannot be read."""
    tree = tree_of(root)
    found = [(title, own_path(at, OWN_INSTRUCTIONS)) for title, at in ((FOR_ALL, None), (FOR_THIS, root))]
    texts = [(title, (own_text(path) or "").strip()) for title, path in found]
    return [*(f"{title}\n\n{text}" for title, text in texts if text), *rules_of(root),
            *([about(tree)] if tree else [])]


def instructions_of(root: Path) -> str:
    """The name of the file the agent reads its instructions from; empty without one. A link to any other file is
    skipped, as the harness does."""
    for name in INSTRUCTION_FILES:
        real = (root / name).resolve()
        if real.is_file() and real.name in INSTRUCTION_FILES and real.parent == root.resolve():
            return real.name
    return ""


def look(root: Path) -> dict[str, Any]:
    """The fields of a conversation that come from its folder. Reads a few names: fast enough for the update."""
    return {"branch": git_branch(root), "instructions": instructions_of(root), "notes": notes_of(root),
            "skills": commands_of(root)}
