"""The memory: Markdown notes the agent writes for later conversations, and you too. There is a notebook per project and
a general one, read in every project.

They are in the chat's own folder ($XDG_STATE_HOME/tuitela-chat/memory): nothing is added to the repository, and no
project sees the notes of another. An archived note is beside its notebook, where no agent reads it.
"""

from __future__ import annotations

import json
import time
from contextlib import suppress
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness import Memory
from pydantic_ai_harness.memory import FileMemoryStore

from .store import project_key, state_dir

NOTEBOOK, ARCHIVE = "main", "archive"  # folders: the first is where the harness keeps the notes of an agent
GENERAL = "general"  # the folder of the general notebook, and how its tools begin
USED = "used.json"  # beside the notes: when the agent last read each one
READS = ("read_memory", f"{GENERAL}_read_memory")
DAY = 86_400  # seconds
FIRST = "MEMORY.md"  # the note the agent reads without asking for it
MEMORY_WRITES = ("write_memory", "delete_memory")
GENERAL_WRITES = tuple(f"{GENERAL}_{tool}" for tool in MEMORY_WRITES)
GUIDANCE = (f"The tools that begin with {GENERAL}_ keep notes that every project reads. Write there only what holds "
            "everywhere, such as how the user likes to work; what is about this project goes to its own notes.")


@dataclass(frozen=True)
class Note:
    name: str
    general: bool = False
    archived: bool = False

    @property
    def label(self) -> str:
        return "".join((f"{ARCHIVE}: " * self.archived, f"{GENERAL}: " * self.general, self.name))


def memory_dir(root: Path, *, general: bool = False) -> Path:
    return state_dir() / "memory" / (GENERAL if general else project_key(root))


def note_path(root: Path, note: Note) -> Path:
    return memory_dir(root, general=note.general) / (ARCHIVE if note.archived else NOTEBOOK) / note.name


@cache
def _store(folder: Path) -> FileMemoryStore:
    """One per folder: two conversations of a project take turns to write."""
    return FileMemoryStore(".", workspace=LocalWorkspaceBackend(folder))


def kept(path: Path) -> dict[str, Any]:
    """A small JSON file of the notes; empty when there is none, or it cannot be read."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def keep(path: Path, more: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(kept(path) | more), encoding="utf-8")


def mark_used(root: Path, note: Note) -> None:
    keep(memory_dir(root, general=note.general) / USED, {note.name: time.time()})


def idle_days(root: Path, note: Note) -> float:
    """Days since the note was written or the agent read it."""
    used = kept(memory_dir(root, general=note.general) / USED).get(note.name, 0)
    return (time.time() - max(used, note_path(root, note).stat().st_mtime)) / DAY


@dataclass
class Used(AbstractCapability[Any]):
    """Records which notes the agent opens, so those nobody needs can be found.

    shortcut: a note that only shows up in a search does not count; count it if useful ones get proposed for the
    archive."""

    root: Path

    async def after_tool_execute(self, ctx: RunContext[Any], *, call: Any, tool_def: Any, args: Any,
                                 result: Any) -> Any:
        if call.tool_name in READS:
            note = Note(str(args.get("file", "")), call.tool_name != READS[0])
            with suppress(OSError):  # without the record the note only looks older
                if note in notes_of(self.root):
                    mark_used(self.root, note)
        return result


def memories(root: Path) -> list:
    """The notebooks as the agent has them: the one of the project, and the general one with tools of its own."""
    own, general = memory_dir(root), memory_dir(root, general=True)
    for folder in (own, general):
        folder.mkdir(parents=True, exist_ok=True)
    return [Memory(_store(own), agent_name=NOTEBOOK, heading="Notes about this project"),
            Memory(_store(general), agent_name=NOTEBOOK, heading="Notes for every project", guidance=GUIDANCE,
                   id=GENERAL).prefix_tools(GENERAL),
            Used(root)]


def notes_of(root: Path, *, archived: bool = False) -> tuple[Note, ...]:
    """The notes the agent reads here, or the archived ones: those of the project first."""
    found = []
    for general in (False, True):
        folder = note_path(root, Note("", general, archived))
        found += [Note(name, general, archived)
                  for name in sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*.md"))]
    return tuple(found)


def read_note(root: Path, note: Note) -> str:
    try:
        return note_path(root, note).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return f"{type(e).__name__}: {e}"


def add_note(root: Path, text: str, *, general: bool) -> None:
    """One more line in the first note of a notebook."""
    _append(note_path(root, Note(FIRST, general)), f"- {text}\n")


def forget_note(root: Path, note: Note) -> None:
    note_path(root, note).unlink(missing_ok=True)


def archive_note(root: Path, note: Note, *, archived: bool = True) -> None:
    """Out of what the agent reads, or back. One of the same name there gets the text at its end."""
    source, target = note_path(root, note), note_path(root, replace(note, archived=archived))
    if target.exists():
        _append(target, source.read_text(encoding="utf-8"))
        source.unlink()
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.replace(target)


def _append(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    path.write_text(f"{old.rstrip()}\n{text}" if old.strip() else text, encoding="utf-8")
