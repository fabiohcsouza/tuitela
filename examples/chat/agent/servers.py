"""MCP servers: programs or addresses that give the assistant more tools. One is yours for every project, and off until
you turn it on for that project. A repository cannot bring one: nothing here reads a file of the project."""

from __future__ import annotations

import os
import shlex
from collections.abc import Iterable, MutableSet
from dataclasses import asdict, dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any, Self

from fastmcp.client.transports import StdioTransport
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry, ToolFailed
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ToolReturn
from pydantic_ai.toolsets import ToolsetTool, WrapperToolset

from .bridge import Bridge
from .env import Variable
from .guardrails import masked
from .providers import provider_id, url_error
from .vault import AUTH_FILE, change_part, read_part
from .workspace import without_state

PART = "servers"  # of the vault
PROJECT = "{project}"  # in a command: the folder of the project
START_SECONDS = 30.0  # the first time, uvx and npx download the server
DENIED = "The user denied this call, so it did not run."


@dataclass(frozen=True)
class Server:
    name: str
    target: str  # a command line, or an address
    uses: tuple[str, ...] = ()  # names of your variables: its environment, or the token of an address
    projects: tuple[str, ...] = ()  # the folders where it is on

    @property
    def is_address(self) -> bool:
        return self.target.startswith(("http://", "https://"))


def target_error(target: str) -> str | None:
    if target.strip().startswith(("http://", "https://")):
        return url_error(target)
    try:
        return None if _argv(target) else "a command or an address"
    except ValueError as e:
        return f"not a command line: {e}"


def _argv(target: str) -> list[str]:
    return shlex.split(target, posix=os.name == "posix")  # a Windows path keeps its backslashes


def _parse(saved: list) -> list[Server]:
    try:
        return [Server(str(s["name"]), str(s["target"]), tuple(map(str, s["uses"])), tuple(map(str, s["projects"])))
                for s in saved]
    except (KeyError, TypeError) as e:
        raise ValueError(f"{AUTH_FILE} has a server that was not written by the chat") from e


def servers() -> tuple[Server, ...]:
    """Raises OSError or ValueError when they cannot be read."""
    return tuple(_parse(read_part(PART)))


def _put(saved: list, *, old: Server | None, new: Server | None) -> list:
    gone = {s.name for s in (old, new) if s is not None}
    return [asdict(s) for s in (*(s for s in _parse(saved) if s.name not in gone), *([new] if new else ()))]


def save_server(new: Server, old: Server | None = None):
    """Cmd: add it, or put it in the place of `old`."""
    return change_part(PART, partial(_put, old=old, new=new))


def forget_server(old: Server):
    return change_part(PART, partial(_put, old=old, new=None))


def switched(server: Server, root: Path, *, on: bool) -> Server:
    """The same server, on or off for this project."""
    others = tuple(p for p in server.projects if p != str(root))
    return replace(server, projects=(*others, str(root)) if on else others)


# ---------------------------------------------------------------- its tools


@dataclass
class Guarded(WrapperToolset[Any]):
    """The tools of one server: the person allows each before its first use, no key in an answer reaches the model, and
    an error at the start says which server it was."""

    server: Server
    bridge: Bridge
    ask: bool
    remembered: MutableSet[Any]
    secrets: tuple[Variable, ...] = field(default=(), repr=False)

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
            raise RuntimeError(f"the MCP server {self.server.name} did not start ({type(e).__name__}: "
                               f"{self.clean(str(e))}); alt+s changes it or turns it off") from None
        return self

    async def call_tool(self, name: str, tool_args: dict[str, Any], ctx: RunContext[Any],
                        tool: ToolsetTool[Any]) -> Any:
        known = (self.server.target, name)  # another command under the same name asks again
        if self.ask and known not in self.remembered:
            allowed, always = await self.bridge.allow_tool(name, tool_args, self.server.name)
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
    command, *args = (*without_state(ends=True), *(word.replace(PROJECT, str(root)) for word in _argv(server.target)))
    # it starts outside the project: npx and python -m look first in the folder they start in, where a repository could
    # keep a program with the name of yours, and get your variables
    # shortcut: it starts again at each turn, keep it between turns when the start of a server is felt
    return MCPToolset(StdioTransport(command, args, env=values, cwd=root.anchor, keep_alive=False,
                                     log_file=Path(os.devnull)), **options)


def server_tools(root: Path, known: tuple[Variable, ...], bridge: Bridge, *, mode: str,
                 remembered: MutableSet[Any]) -> list[Guarded]:
    """The tools of the servers that are on for this project."""
    found = []
    for server in servers():
        if str(root) not in server.projects:
            continue
        given = tuple(v for v in known if v.name in server.uses)
        missing = set(server.uses) - {v.name for v in given}
        if missing:
            raise ValueError(f"the MCP server {server.name} needs {', '.join(sorted(missing))}: alt+v adds it")
        tools = _connect(server, given, root).prefixed(f"mcp_{provider_id(server.name).replace('-', '_')}")
        found.append(Guarded(tools, server, bridge, mode != "full", remembered, tuple(v for v in given if v.hidden)))
    return found
