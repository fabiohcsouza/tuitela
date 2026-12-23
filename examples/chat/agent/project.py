"""What the agent knows about a project before you say anything: the instructions its repository keeps for agents, and
the notes the agent wrote about it in other conversations.

The notes are Markdown files in the chat's own folder ($XDG_STATE_HOME/tuitela-chat/memory), one folder per project:
nothing is added to the repository, and no project sees the notes of another.
"""

from __future__ import annotations

import glob
import hashlib
from functools import cache
from pathlib import Path
from typing import Any

from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness import Memory
from pydantic_ai_harness.memory import FileMemoryStore

from .config import git_branch
from .store import state_dir

INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")  # the harness RepoContext loads the first one that exists
MEMORY_WRITES = ("write_memory", "delete_memory")
NOTEBOOK = "main"  # the folder the harness keeps the notes of an agent in
OWN = "tuitela-own"  # the folder of the files you write for the agent; its file tools do not open it
OWN_INSTRUCTIONS = "instructions.md"
FOR_ALL, FOR_THIS = "Instructions of the user, for every project:", "Instructions of the user, for this project:"
HASH_CHARS = 12  # of the path: two folders with one name keep apart


def project_key(root: Path) -> str:
    """The name of the folder of a project in the chat's own."""
    return f"{root.name or 'root'}-{hashlib.sha256(str(root).encode()).hexdigest()[:HASH_CHARS]}"


def memory_dir(root: Path) -> Path:
    return state_dir() / "memory" / project_key(root)


def notebook(root: Path) -> Path:
    return memory_dir(root) / NOTEBOOK


def own_path(root: Path | None, name: str) -> Path:
    """A file you write for one project, or for every one (`root` None)."""
    folder = state_dir() / OWN
    return folder / f"general-{name}" if root is None else folder / project_key(root) / name


def own_text(path: Path) -> str | None:
    """What one of your files says; None when you never made it. A link to nothing or a folder that does not open is an
    error, and not a file you never made."""
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    return path.read_text(encoding="utf-8")


def own_inside(root: Path) -> tuple[str, ...]:
    """Patterns of your files that are inside the project, by where the links lead. Raises ValueError for a project
    inside their folder: there the file tools of the agent would write its own hooks."""
    base, top = root.resolve(), state_dir() / OWN
    real = {p.resolve() for p in (top, *top.rglob("*")) if p == top or p.is_symlink()}
    if any(place == base or place in base.parents for place in real):
        raise ValueError(f"{root} has your hooks and instructions: open another folder")
    names = [glob.escape(place.relative_to(base).as_posix()) for place in real if base in place.parents]
    return tuple(pattern for name in names for pattern in (name, f"{name}/**"))


def own_instructions(root: Path) -> list[str]:
    """Your instructions for the agent, those for every project first. Raises OSError when they cannot be read."""
    found = [(title, own_path(at, OWN_INSTRUCTIONS)) for title, at in ((FOR_ALL, None), (FOR_THIS, root))]
    texts = [(title, (own_text(path) or "").strip()) for title, path in found]
    return [f"{title}\n\n{text}" for title, text in texts if text]


@cache
def _store(folder: Path) -> FileMemoryStore:
    """One per folder: two conversations of a project take turns to write."""
    return FileMemoryStore(".", workspace=LocalWorkspaceBackend(folder))


def memory(root: Path) -> Memory:
    folder = memory_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    return Memory(_store(folder), agent_name=NOTEBOOK)


def instructions_of(root: Path) -> str:
    """The name of the file the agent reads its instructions from; empty without one. A link to any other file is
    skipped, as the harness does."""
    for name in INSTRUCTION_FILES:
        real = (root / name).resolve()
        if real.is_file() and real.name in INSTRUCTION_FILES and real.parent == root.resolve():
            return real.name
    return ""


def notes_of(root: Path) -> tuple[str, ...]:
    folder = notebook(root)
    return tuple(sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.md")))


def look(root: Path) -> dict[str, Any]:
    """The fields of a conversation that come from its folder. Reads a few names: fast enough for the update."""
    return {"branch": git_branch(root), "instructions": instructions_of(root), "notes": notes_of(root)}


def note_path(root: Path, name: str) -> Path:
    return notebook(root) / name


def read_note(root: Path, name: str) -> str:
    try:
        return note_path(root, name).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return f"{type(e).__name__}: {e}"


def forget_note(root: Path, name: str) -> None:
    note_path(root, name).unlink(missing_ok=True)
