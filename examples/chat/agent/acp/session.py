"""A conversation in the other agent, and what it lets the person choose."""

from __future__ import annotations

import contextlib
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..providers import Provider
from .client import AgentError, Client, started

VERSION = 1  # of the protocol
MODEL, MODE, EFFORT = "model", "mode", "thought_level"  # categories of what can be chosen
OWN_MODEL = "default"  # the name of the one it uses, when it does not say which it has
ASKING = ("read-only", "default", "ask")  # ids of the modes that ask before writing, in the agents that are known


@dataclass(frozen=True)
class Chosen:
    """What answers instead of a model of a provider."""

    provider: Provider
    name: str  # of the model


@dataclass
class Session:
    client: Client
    id: str
    options: list[dict[str, Any]]
    modes: dict[str, Any] = field(default_factory=dict)  # as agents without `options` tell them

    def option(self, category: str) -> dict[str, Any] | None:
        return next((o for o in self.options if o.get("category") == category or o.get("id") == category), None)

    async def choose(self, category: str, value: str) -> bool:
        """False when it does not have this value, or says it kept another."""
        option = self.option(category)
        if option is None or value not in dict(values(option)):
            return False
        if option.get("currentValue") != value:
            answer = await self.client.call("session/set_config_option", sessionId=self.id, configId=option["id"],
                                            value=value)
            self.options = listed(answer.get("configOptions")) or self.options  # one changes what the others have
            if listed(answer.get("configOptions")):
                now = self.option(category)
                return now is not None and now.get("currentValue") == value
        return True

    async def ask_first(self) -> bool:
        """Put it in the mode that asks before it writes; False when it has none that is known."""
        for value in ASKING:
            if await self.choose(MODE, value):
                return True
        known = {mode.get("id") for mode in listed(self.modes.get("availableModes"))}
        found = next((value for value in ASKING if value in known), None)
        if found is not None:
            await self.client.call("session/set_mode", sessionId=self.id, modeId=found)
        return found is not None


def listed(found: Any) -> list[dict[str, Any]]:
    return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []


def values(option: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """(value, name) of what can be chosen, also when it comes in groups."""
    for item in listed(option.get("options")):
        if "options" in item:
            yield from values(item)
        elif isinstance(item.get("value"), str):
            yield item["value"], str(item.get("name") or item["value"])


async def greeted(client: Client) -> dict[str, Any]:
    """What the agent can do."""
    answer = await client.call("initialize", protocolVersion=VERSION, clientCapabilities={},
                               clientInfo={"name": "tuitela-chat", "version": "1"})
    if answer.get("protocolVersion") != VERSION:
        raise AgentError(f"{client.name} speaks another version of ACP ({answer.get('protocolVersion')})")
    found = answer.get("agentCapabilities")
    return found if isinstance(found, dict) else {}


async def opened(client: Client, root: Path, can: dict[str, Any], old: str = "") -> tuple[Session, bool]:
    """(the session, whether it is `old`, which knows what was said). A new one when it does not find that."""
    where = {"cwd": str(root), "mcpServers": []}
    more = can.get("sessionCapabilities")
    if old and isinstance(more, dict) and more.get("resume") is not None:
        with contextlib.suppress(AgentError):
            return _session(client, await client.call("session/resume", sessionId=old, **where), old), True
    answer = await client.call("session/new", **where)
    id = answer.get("sessionId")
    if not isinstance(id, str):
        raise AgentError(f"{client.name} opened no session")
    return _session(client, answer, id), False


def _session(client: Client, answer: dict[str, Any], id: str) -> Session:
    modes = answer.get("modes")
    return Session(client, id, listed(answer.get("configOptions")), modes if isinstance(modes, dict) else {})


async def models(provider: Provider) -> tuple[tuple[str, str], ...]:
    """(name, about) of those it offers."""
    with tempfile.TemporaryDirectory() as folder:
        async with started(provider) as client:
            session, _ = await opened(client, Path(folder), await greeted(client))
            option = session.option(MODEL)
    return tuple(values(option)) if option else ((OWN_MODEL, OWN_MODEL),)
