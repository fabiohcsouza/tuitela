"""The news of the sub-agents, as the screen gets them. Apart from team.py, which waits for the libraries of the
agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DELEGATE = "delegate_task"  # the tool of the harness that gives work to a sub-agent
DEFAULT_AGENT = "worker"  # does a background task that names nobody
MAX_RUNNING = 4  # sub-agents the assistant waits for at once, and background tasks of a conversation
MAX_LAUNCHED = 10  # background tasks agents start in a conversation until you write again: each has its own limit


@dataclass(frozen=True)
class TaskAssigned:
    run: int
    id: str
    agent: str
    prompt: str


@dataclass(frozen=True)
class TaskSaid:
    """What a sub-agent wrote, thought or did: a `Delta`, `Thought`, `ToolCall` or `ToolResult`, as those of the
    assistant come."""

    run: int
    id: str
    said: Any


@dataclass(frozen=True)
class TaskEnded:
    run: int
    id: str
    outcome: str  # "done", "failed" or "stopped"
    output: str


@dataclass(frozen=True)
class NewTask:
    """A background task that the turn `run` asks for. The screen starts it: `future` gets "" then, why not when it
    did not, None when the conversation is gone. The marks of the turn come from the app, never from the model."""

    run: int
    agent: str
    prompt: str
    future: Any = field(compare=False)
    root: Path | None = None  # of the project Home named; None: the folder of the conversation
    guest: bool = False  # another chat started the turn
    home: bool = False  # a message of Home did
    chats: tuple[str, ...] | None = None  # those that wrote, in such a turn of Home
    files: tuple[str, ...] = ()  # the only ones it writes
