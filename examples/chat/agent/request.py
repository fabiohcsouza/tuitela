"""What the agent needs to answer. Apart from stream.py, whose messages the screen knows from the start: this one waits
for the libraries of the agent."""

from __future__ import annotations

from collections.abc import Callable, MutableSet
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai import CancellationToken
from pydantic_ai_harness.planning import PlanItem
from pydantic_ai_harness.sub_agents import DelegationTasks

from .config import ROOT, Gate, TaskLimits
from .crew import Crew
from .goals import Work
from .owned import Owner


@dataclass(frozen=True)
class Request:
    """What a question needs to run."""

    model: Any
    prompt: str
    history: tuple
    run: int
    token: CancellationToken
    effort: str = "off"
    mode: str = "read-only"
    remembered: MutableSet | None = None
    root: Path = ROOT  # the folder it works in
    session: str = "new"  # the conversation
    inbox: Any = None  # what other conversations wrote to this one, when this answer is to read it
    plan: tuple[PlanItem, ...] = ()  # as the last answer left it
    said: tuple[tuple[str, str], ...] = ()  # (who, text) of all the conversation, for the agent to search
    window: int = 0  # tokens the model takes, when the provider says
    work: Work | None = None  # the goal, when the agent goes on alone
    projects: tuple[Path, ...] | None = None  # those the chat that is always there can hand a task to
    crew: Crew = Crew()  # the models of its sub-agents
    off: tuple[str, ...] = ()  # the tools it goes without: WEB, TERMINAL, or the name of an MCP server
    outbox: Any = None  # the `Outbox` of the conversation
    steered: bool = True  # this turn reads it
    manual: Callable[[str], str] | None = None  # what app_help says about the chat itself
    member: str = ""  # the sub-agent that answers, by its name, instead of the assistant
    guest: bool = False  # another chat started the turn that launched it: nothing the person allowed holds
    chats: tuple[str, ...] | None = None  # those that wrote, when a turn of Home launched it: every call asks
    far: bool = False  # Home launched it, in a project it named: what asks says where
    tasks: DelegationTasks = field(default_factory=DelegationTasks)  # its sub-agents: `tasks.cancel(id)` stops one
    gate: Gate | None = None  # what the screen changes; None: `mode` for the whole turn
    home: bool = False  # a message of Home to a chat it opened started it: it reads those alone
    checkpoint: Any = None  # the `Checkpoint` that writes the turn at each step, for it to go on after a restart
    limits: TaskLimits = TaskLimits()
    moved: bool = False  # `root` is a worktree made for this turn: what was said before was about another folder
    owner: Owner | None = None  # the files it may write, and those the tasks hold
    unasked: bool = False  # the report of a background task started it, and not a message of the person
