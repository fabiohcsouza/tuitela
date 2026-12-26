"""The tools of the MCP servers that are on for a project. Apart from servers.py, which the screen needs from the start:
this one waits for the libraries of the agent."""

from __future__ import annotations

import os
from collections.abc import Iterable, MutableSet
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

from fastmcp.client.transports import StdioTransport
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry, ToolFailed
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ToolReturn
from pydantic_ai.toolsets import ToolsetTool, WrapperToolset

from .bridge import Bridge, ServerSeen
from .config import Gate
from .env import Variable
from .guardrails import masked
from .hands import senders
from .providers import provider_id
from .sandbox import without_state
from .servers import PROJECT, Server, command_words, servers

START_SECONDS = 30.0  # the first time, uvx and npx download the server
DENIED = "The user denied this call, so it did not run."


@dataclass
class Guarded(WrapperToolset[Any]):
    """The tools of one server: the person allows each before its first use, no key in an answer reaches the model, and
    an error at the start says which server it was."""

    server: Server
    bridge: Bridge
    gate: Gate
    remembered: MutableSet[Any]
    secrets: tuple[Variable, ...] = field(default=(), repr=False)
    guest: bool = False  # Home in a turn another chat started: every call asks, and only for itself, as its reads

    def clean(self, value: Any) -> Any:
        match value:
            case str():
                for v in self.secrets:
                    value = value.replace(v.value, f"[REDACTED:{v.name}]")
                return masked(value)
            case dict():
                return {self.clean(k): self.clean(v) for k, v in value.items()}
            case list():
                return [self.clean(v) for v in value]
            case ToolReturn():
                return self.clean(value.return_value)
        return value

    async def __aenter__(self) -> Self:
        try:
            await self.wrapped.__aenter__()
        except Exception as e:  # noqa: BLE001 - whatever it was, the person needs the name of the server
            why = f"{type(e).__name__}: {self.clean(str(e))}"
            self.bridge.note(ServerSeen(self.bridge.run, self.server.name, why))
            raise RuntimeError(f"the MCP server {self.server.name} did not start ({why}); "
                               "alt+s changes it or turns it off") from None
        self.bridge.note(ServerSeen(self.bridge.run, self.server.name))
        return self

    async def call_tool(self, name: str, tool_args: dict[str, Any], ctx: RunContext[Any],
                        tool: ToolsetTool[Any]) -> Any:
        known = (self.server.target, name)  # another command under the same name asks again
        chats = senders(ctx.messages, ctx.run_id) if self.guest else None
        if chats is not None or (self.gate.mode != "full" and known not in self.remembered):
            allowed, always = await self.bridge.allow_tool(name, tool_args, self.server.name, chats)
            if not allowed:
                return DENIED
            if always:
                self.remembered.add(known)
        try:
            return self.clean(await self.wrapped.call_tool(name, tool_args, ctx, tool))
        except (ModelRetry, ToolFailed) as e:
            raise type(e)(self.clean(e.message)) from None


def _connect(server: Server, given: Iterable[Variable], root: Path) -> MCPToolset[Any]:
    """What the server says about itself (its instructions) stays out: the model would take it as said by you."""
    values = {v.name: v.value for v in given}
    options: dict[str, Any] = {"init_timeout": START_SECONDS, "tool_error_behavior": "failed"}
    if server.is_address:
        token = next(iter(values.values()), "")
        return MCPToolset(server.target, headers={"Authorization": f"Bearer {token}"} if token else None, **options)
    words = (word.replace(PROJECT, str(root)) for word in command_words(server.target))
    command, *args = (*without_state(ends=True), *words)
    # it starts outside the project: npx and python -m look first in the folder they start in, where a repository could
    # keep a program with the name of yours, and get your variables
    # shortcut: it starts again at each turn, keep it between turns when the start of a server is felt
    return MCPToolset(StdioTransport(command, args, env=values, cwd=root.anchor, keep_alive=False,
                                     log_file=Path(os.devnull)), **options)


def server_tools(root: Path, known: tuple[Variable, ...], bridge: Bridge, *, mode: str | Gate,
                 remembered: MutableSet[Any], off: tuple[str, ...] = (), guest: bool = False) -> list[Guarded]:
    """The tools of the servers that are on for this project, but for those the conversation has `off`."""
    gate = mode if isinstance(mode, Gate) else Gate(mode)
    found = []
    for server in servers():
        if str(root) not in server.projects or server.name in off:
            continue
        given = tuple(v for v in known if v.name in server.uses)
        missing = set(server.uses) - {v.name for v in given}
        if missing:
            raise ValueError(f"the MCP server {server.name} needs {', '.join(sorted(missing))}: alt+v adds it")
        tools = _connect(server, given, root).prefixed(f"mcp_{provider_id(server.name).replace('-', '_')}")
        found.append(Guarded(tools, server, bridge, gate, remembered, tuple(v for v in given if v.hidden), guest))
    return found
