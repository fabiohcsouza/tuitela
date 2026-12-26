"""The files and commands of the chat that is always there. Each call names a project and runs as the one call of a
small agent of that project, with the tools and the guards of any chat there: there is no second permission system."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai_harness.peers import PeerMessagePart

from .basic import is_basic, read_steps
from .bridge import Bridge

GIT_LOOKS = ("status", "diff", "log", "show")  # what tells how the work of another chat goes, and changes nothing
BUSY = ("not done: {chats} is working in {root}. Wait for it to end, or give the task to a chat with start_chat, "
        "telling it to work in a git worktree of its own. Tell the user.")
# their own dialog asks; the others only read, and ask here in a turn another chat started
ASKS_ITSELF = ("write_file", "edit_file", "create_directory", "run_command")
RESUMED_PROMPTS = 2  # the prompt that resumed a turn, and the one of the turn that was cut


@dataclass(frozen=True)
class WhoWorks:
    """The agent of `run` is about to change `root`: `future` receives the names of the chats at work there."""

    run: int
    root: Path
    future: asyncio.Future = field(compare=False)


def only_looks(command: str, root: Path) -> bool:
    """Whether the command can run beside a chat at work in the folder: it changes nothing there."""
    if is_basic(command, root):
        return True
    steps = read_steps(command)
    words = steps[0][0] if steps and len(steps) == 1 and len(steps[0]) == 1 else []
    return words[:1] == ["git"] and words[1:2] != [] and words[1] in GIT_LOOKS \
        and not any(w.startswith(("--output", "--ext-diff")) for w in words)


def one_call_model(name: str, args: dict[str, Any], call_id: str, found: list[Any]) -> FunctionModel:
    """A model that makes this one call and keeps in `found` what came of it. Streamed or not: a capability that
    reads the events of a run makes it stream."""

    def came(messages: list[ModelMessage]) -> bool:
        back = [p.content for p in messages[-1].parts if isinstance(p, ToolReturnPart | RetryPromptPart)]
        found.extend(back)
        return bool(back)

    def whole(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        part = TextPart("done") if came(messages) else ToolCallPart(name, args, tool_call_id=call_id)
        return ModelResponse(parts=[part])

    async def stream(messages: list[ModelMessage], info: AgentInfo):
        if came(messages):
            yield "done"
        else:
            yield {0: DeltaToolCall(name, json.dumps(args), tool_call_id=call_id)}

    return FunctionModel(whole, stream_function=stream)


def senders(messages: list[ModelMessage], run_id: str | None) -> tuple[str, ...]:
    """The chats whose messages the turn answers. A resumed turn read them in the run that was cut."""

    def wrote(some: list[ModelMessage]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(p.sender for m in some if isinstance(m, ModelRequest) for p in m.parts
                                   if isinstance(p, PeerMessagePart)))

    if found := wrote([m for m in messages if m.run_id == run_id]):
        return found
    prompts = [i for i, m in enumerate(messages)
               if isinstance(m, ModelRequest) and any(isinstance(p, UserPromptPart) for p in m.parts)]
    return wrote(messages[prompts[-RESUMED_PROMPTS] if len(prompts) >= RESUMED_PROMPTS else 0:])


class Hands:
    """`build`: the agent of one project, around the model that makes the call. `guest`: another chat started the
    turn."""

    def __init__(self, bridge: Bridge, projects: tuple[Path, ...],
                 build: Callable[[Path, Any, str, tuple[str, ...] | None], Agent], *, guest: bool = False) -> None:
        self.bridge, self.projects, self.build, self.guest = bridge, projects, build, guest

    def root_of(self, project: str) -> Path | str:
        wanted = os.path.expanduser(project)
        found = [p for p in self.projects if wanted in (str(p), p.name)]
        if len(found) != 1:
            listed = ", ".join(map(str, found or self.projects))
            return f"{'which one' if found else 'no such project'}? The projects are: {listed}"
        return found[0] if found[0].is_dir() else f"{found[0]} is not there anymore"

    async def occupied(self, root: Path) -> str:
        future = asyncio.get_running_loop().create_future()
        await self.bridge.queue.put(WhoWorks(self.bridge.run, root, future))
        chats = await future
        return BUSY.format(chats=", ".join(chats), root=root) if chats else ""

    async def call(self, ctx: RunContext[Any], name: str, project: str, changes: bool, **args: Any) -> Any:
        root = self.root_of(project)
        if isinstance(root, str):
            return root
        # shortcut: looked at before you are asked, not after; a chat can start while the dialog waits
        if changes and (busy := await self.occupied(root)):
            return busy
        chats = senders(ctx.messages, ctx.run_id) if self.guest else None
        if chats is not None and name not in ASKS_ITSELF:
            said = ", ".join(f"{k}={v!r}" for k, v in args.items())
            if not await self.bridge.may_read(f"{name}({said})", root, chats):
                return "not done: the user did not allow this read"
        found: list[Any] = []
        try:
            agent = self.build(root, one_call_model(name, args, ctx.tool_call_id, found), name, chats)
            # what you said not to ask again is for this project alone
            await agent.run("call", conversation_id=f"{ctx.conversation_id}:{root}")
        except (OSError, ValueError) as e:  # a project that cannot be opened, or rules that cannot be read
            return f"not done: {e}"
        return found[-1] if found else "not done"

    def tools(self) -> list[Tool]:
        call = self.call

        async def read_file(ctx: RunContext[Any], project: str, path: str, offset: int = 0,
                            limit: int | None = None) -> Any:
            """Read a file of a project, with line numbers.

            Args:
                ctx: The run.
                project: the folder, or its name when only one project has it.
                path: from the project.
                offset: lines to skip.
                limit: lines to return.
            """
            return await call(ctx, "read_file", project, False, path=path, offset=offset, limit=limit)

        async def list_directory(ctx: RunContext[Any], project: str, path: str = ".") -> Any:
            """List a folder of a project."""
            return await call(ctx, "list_directory", project, False, path=path)

        async def find_files(ctx: RunContext[Any], project: str, pattern: str, path: str = ".") -> Any:
            """Find files of a project by a glob pattern of their names."""
            return await call(ctx, "find_files", project, False, pattern=pattern, path=path)

        async def search_files(ctx: RunContext[Any], project: str, pattern: str, path: str = ".",
                               include_glob: str | None = None) -> Any:
            """Search the contents of the files of a project with a regular expression."""
            return await call(ctx, "search_files", project, False, pattern=pattern, path=path,
                              include_glob=include_glob)

        async def file_info(ctx: RunContext[Any], project: str, path: str) -> Any:
            """Size and type of a file or folder of a project."""
            return await call(ctx, "file_info", project, False, path=path)

        async def write_file(ctx: RunContext[Any], project: str, path: str, content: str) -> Any:
            """Create or replace a file of a project."""
            return await call(ctx, "write_file", project, True, path=path, content=content)

        async def edit_file(ctx: RunContext[Any], project: str, path: str, old_text: str, new_text: str) -> Any:
            """Replace a text that appears exactly once in a file of a project."""
            return await call(ctx, "edit_file", project, True, path=path, old_text=old_text, new_text=new_text)

        async def create_directory(ctx: RunContext[Any], project: str, path: str) -> Any:
            """Create a folder in a project."""
            return await call(ctx, "create_directory", project, True, path=path)

        async def run_command(ctx: RunContext[Any], project: str, command: str,
                              timeout_seconds: float | None = None) -> Any:
            """Run a short shell command in the folder of a project and wait for it. Each call starts there: `cd` does
            not last. For what runs for long, give the task to a chat.

            Args:
                ctx: The run.
                project: the folder, or its name when only one project has it.
                command: one step.
                timeout_seconds: Maximum seconds to wait (default: 30).
            """
            root = self.root_of(project)
            changes = isinstance(root, Path) and not only_looks(command, root)
            return await call(ctx, "run_command", project, changes, command=command, timeout_seconds=timeout_seconds)

        return [Tool(f) for f in (read_file, list_directory, find_files, search_files, file_info, write_file,
                                  edit_file, create_directory, run_command)]
