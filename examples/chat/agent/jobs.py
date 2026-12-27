"""Background tasks: work a sub-agent does alone while the conversation goes on. The tool only asks for one; the screen
starts it as a turn of its own (ui/jobs.py), in a mode no higher than that of the turn that asked, and brings its
report."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import SkipToolExecution
from pydantic_ai.tools import ToolDenied

from .bridge import Bridge
from .goals import Work
from .hands import Hands, senders
from .mailbox import Reading
from .tasks import DEFAULT_AGENT, NewTask

READS = ("read_file", "list_directory", "find_files", "search_files", "file_info")
STARTED = ("it runs in the background: go on, or end your turn and say what you started. Its report comes to you by "
           "itself when it ends, so do not wait for it nor look for it")


async def asked(bridge: Bridge, **task: Any) -> str:
    """What the agent hears after it asks for a task."""
    future = asyncio.get_running_loop().create_future()
    await bridge.queue.put(NewTask(bridge.run, future=future, **task))
    refused = await future
    if refused is None:
        return "the task did not start"
    return f"not started: {refused}" if refused else STARTED


def job_tools(bridge: Bridge, crowd: Sequence[Agent], inbox: Reading | None, work: Work | None) -> list[Tool]:
    """For the assistant, when there is who does it. In a turn that goes on alone it has none: that work ends with the
    turn, and leaves nothing behind."""
    if not crowd or work is not None:
        return []
    home = inbox is not None and inbox.of_home  # a message of Home started the turn
    guest = inbox is not None and not home  # another chat did

    async def run_in_background(task: str, agent: str = DEFAULT_AGENT, files: list[str] | None = None) -> str:
        """Give long, independent work to a sub-agent that goes on by itself while you and the user talk. Four at most
        run at once. For a part you need before you go on, use delegate_task, which waits.

        Args:
            task: all it needs to know, since it sees nothing of this conversation. Its first line says what it is.
            agent: one of the sub-agents: worker edits files and runs commands, explorer and reviewer only read.
            files: those of an agent that edits, files or folders: it writes no other, and nobody else writes
                them while it runs. Give each task its own, and keep the shared ones for yourself. Without them
                it edits nothing.
        """
        return await asked(bridge, agent=agent, prompt=task, guest=guest, home=home, files=tuple(files or ()))

    return [Tool(run_in_background)]


def home_job_tools(bridge: Bridge, hands: Hands, work: Work | None, *, asks: bool) -> list[Tool]:
    """For Home, in a project it names. `asks`: as in `start_tool`."""
    if work is not None:
        return []

    async def run_in_background(ctx: RunContext[Any], project: str, task: str, agent: str = DEFAULT_AGENT,
                                files: list[str] | None = None) -> str:
        """Give work in a project to a sub-agent that goes on by itself, without a chat of its own. Four at most run at
        once.

        Args:
            ctx: The run.
            project: the folder, or its name when only one project has it.
            task: all it needs to know, since it sees nothing of this conversation. Its first line says what it is.
            agent: worker edits files and runs commands, explorer and reviewer only read.
            files: those of an agent that edits, files or folders of the project: it writes no other. Without
                them it edits nothing.
        """
        root = hands.root_of(project)
        if isinstance(root, str):
            return root
        chats = senders(ctx.messages, ctx.run_id) if hands.guest else None
        return await asked(bridge, agent=agent, prompt=task, root=root, guest=hands.guest, chats=chats,
                           files=tuple(files or ()))

    return [Tool(run_in_background, requires_approval=asks)]


class AsksReads(AbstractCapability[Any]):
    """On a task that Home launched in a turn another chat started (`chats`, those that wrote): each read asks, as those
    of Home do in such a turn."""

    def __init__(self, bridge: Bridge, root: Path, chats: tuple[str, ...]) -> None:
        self.bridge, self.root, self.chats = bridge, root, chats

    async def before_tool_execute(self, ctx: RunContext[Any], *, call: Any, tool_def: Any,
                                  args: dict[str, Any]) -> dict[str, Any]:
        if call.tool_name in READS:
            said = ", ".join(f"{name}={value!r}" for name, value in args.items())
            if not await self.bridge.may_read(f"{call.tool_name}({said})", self.root, self.chats):
                raise SkipToolExecution(ToolDenied("not done: the user did not allow this read"))
        return args
