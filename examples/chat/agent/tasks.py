"""The news of the sub-agents, as the screen gets them. Apart from team.py, which waits for the libraries of the
agent."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TaskAssigned:
    run: int
    id: str
    agent: str
    prompt: str


@dataclass(frozen=True)
class TaskStep:
    """What a sub-agent is doing now."""

    run: int
    id: str
    text: str
    args: str = ""  # of a tool call, as JSON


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
