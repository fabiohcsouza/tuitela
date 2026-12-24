"""The news of the sub-agents, as the screen gets them. Apart from team.py, which waits for the libraries of the
agent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DELEGATE = "delegate_task"  # the tool of the harness that gives work to a sub-agent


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
class TaskDetached:
    """The assistant went on without waiting for it."""

    run: int
    id: str


@dataclass(frozen=True)
class TaskEnded:
    run: int
    id: str
    outcome: str  # "done", "failed" or "stopped"
    output: str
