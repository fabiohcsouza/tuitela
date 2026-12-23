"""What the agent knows about a project before you say anything: the instructions its repository keeps for agents, yours
(in the chat's own folder), and the notes in notes.py."""

from __future__ import annotations

import glob
from pathlib import Path
from typing import Any

from .config import git_branch
from .notes import notes_of
from .store import project_key, state_dir

INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")  # the harness RepoContext loads the first one that exists
OWN = "tuitela-own"  # the folder of the files you write for the agent; its file tools do not open it
OWN_INSTRUCTIONS = "instructions.md"
FOR_ALL, FOR_THIS = "Instructions of the user, for every project:", "Instructions of the user, for this project:"


def own_path(root: Path | None, name: str) -> Path:
    """A file you write for one project, or for every one (`root` None)."""
    folder = state_dir() / OWN
    return folder / f"general-{name}" if root is None else folder / project_key(root) / name


def own_text(path: Path) -> str | None:
    """What one of your files says; None when you never made it. A link is an error: a command of the agent could write
    where it leads."""
    top = state_dir() / OWN
    link = next((p for p in (path, *path.parents) if p.is_relative_to(top) and p.is_symlink()), None)
    if link is not None:
        raise OSError(f"{link} is a link: put the real one there")
    return path.read_text(encoding="utf-8") if path.exists() else None


def own_inside(root: Path) -> tuple[str, ...]:
    """The pattern of your files when their folder is inside the project. Raises ValueError for a project inside that
    folder: there the file tools of the agent would write its own hooks."""
    base, top = root.resolve(), state_dir() / OWN
    if top == base or top in base.parents:
        raise ValueError(f"{root} has your hooks and instructions: open another folder")
    return (f"{glob.escape(top.relative_to(base).as_posix())}/**",) if base in top.parents else ()


def own_instructions(root: Path) -> list[str]:
    """Your instructions for the agent, those for every project first. Raises OSError when they cannot be read."""
    found = [(title, own_path(at, OWN_INSTRUCTIONS)) for title, at in ((FOR_ALL, None), (FOR_THIS, root))]
    texts = [(title, (own_text(path) or "").strip()) for title, path in found]
    return [f"{title}\n\n{text}" for title, text in texts if text]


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
    return {"branch": git_branch(root), "instructions": instructions_of(root), "notes": notes_of(root)}
