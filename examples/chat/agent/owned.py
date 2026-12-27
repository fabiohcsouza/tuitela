"""The files of the background tasks that edit. Each writes only those it was given, and nobody else in the
conversation writes them while it runs. It holds in the file tools: a command of the shell is not looked at."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import SkipToolExecution
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition, ToolDenied

from .config import FILE_WRITES

Claims = Mapping[str, tuple[Path, tuple[str, ...]]]  # task id -> (its folder, its files), of those running


@dataclass(frozen=True)
class Owner:
    """Who writes, and what the tasks of the conversation hold."""

    claims: Claims = field(default_factory=dict)  # the screen changes it while the turn goes
    me: str = ""  # the id of the task that writes; empty: the assistant
    files: tuple[str, ...] | None = None  # the only ones it writes; None: not limited


def places(root: Path, files: tuple[str, ...]) -> list[Path]:
    # shortcut: compared as text, so on a disk that ignores case `A.py` passes for another file than `a.py`
    return [(root / name).resolve() for name in files]


def held(claims: Claims, me: str, place: Path) -> str:
    """The task, other than `me`, that has `place`."""
    others = ((task, places(*claim)) for task, claim in tuple(claims.items()) if task != me)
    return next((task for task, theirs in others if any(place.is_relative_to(one) for one in theirs)), "")


def overlap(root: Path, files: tuple[str, ...], claims: Claims) -> str:
    """Why a task cannot have these files, or ""."""
    mine = places(root, files)
    if outside := [name for name, place in zip(files, mine, strict=True) if not place.is_relative_to(root.resolve())]:
        return f"{outside[0]} is outside {root}"
    for task, claim in claims.items():
        for name, place in zip(files, mine, strict=True):
            if any(place.is_relative_to(one) or one.is_relative_to(place) for one in places(*claim)):
                return f"{name} is of the task {task}, still running: give it other files, or wait"
    return ""


def refusal(owner: Owner, root: Path, tool: str, path: str) -> str:
    """Why `tool` cannot write `path`, or ""."""
    place = (root / path).resolve()
    if task := held(owner.claims, owner.me, place):
        return f"not done: {path} is of the task {task}, which is running. Leave it to it, or wait for it to end"
    if owner.files is None:
        return ""
    mine = places(root, owner.files)
    above = tool == "create_directory" and any(one.is_relative_to(place) for one in mine)
    if above or any(place.is_relative_to(one) for one in mine):
        return ""
    yours = ", ".join(owner.files) or "none"
    return f"not done: {path} is not yours. Your files: {yours}. Say in your report what else needs a change"


class OwnedFiles(AbstractCapability[Any]):
    def __init__(self, root: Path, owner: Owner) -> None:
        self.root, self.owner = root, owner

    def get_instructions(self) -> str | None:
        if self.owner.files is None:
            return None
        yours = ", ".join(self.owner.files) or "none: you write no file"
        return f"You may write only these files: {yours}. Other writes are refused, and a command must not make them."

    async def before_tool_execute(self, ctx: RunContext[Any], *, call: ToolCallPart, tool_def: ToolDefinition,
                                  args: dict[str, Any]) -> dict[str, Any]:
        writing = call.tool_name in FILE_WRITES
        if writing and (why := refusal(self.owner, self.root, call.tool_name, str(args.get("path", ".")))):
            raise SkipToolExecution(ToolDenied(why))
        return args
