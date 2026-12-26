"""The notes as the agent has them: the tools of the harness over the folders of notes.py."""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness import Memory
from pydantic_ai_harness.artifact_scanning import ArtifactScanner
from pydantic_ai_harness.memory import FileMemoryStore

from .notes import GENERAL, NOTEBOOK, Note, mark_used, memory_dir, notes_of

READS = ("read_memory", f"{GENERAL}_read_memory")
# what tells the model to obey, or does not show, is neither written nor read as a note; the other kinds of the
# harness also find what a note about a project says, such as a command with a $TOKEN
SCANNER = ArtifactScanner(("injection", "invisible_unicode"))
GUIDANCE = (f"The tools that begin with {GENERAL}_ keep notes that every project reads. Write there only what holds "
            "everywhere, such as how the user likes to work; what is about this project goes to its own notes.")


@cache
def _store(folder: Path) -> FileMemoryStore:
    """One per folder: two conversations of a project take turns to write."""
    return FileMemoryStore(".", workspace=LocalWorkspaceBackend(folder))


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
    return [Memory(_store(own), agent_name=NOTEBOOK, heading="Notes about this project", scanner=SCANNER),
            Memory(_store(general), agent_name=NOTEBOOK, heading="Notes for every project", guidance=GUIDANCE,
                   id=GENERAL, scanner=SCANNER).prefix_tools(GENERAL),
            Used(root)]
