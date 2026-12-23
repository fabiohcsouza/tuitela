"""The commands the assistant left running (a server, a watcher). They outlive the answer that started them, so the
screen looks at them and stops them with the same harness tools the assistant has."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.capabilities import LocalWorkspace
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from .env import Variable, in_effect, variables
from .shell import STOP, is_over, shell

UNMASKED = "its output is hidden: the variables could not be read, and it could show one (/env says why)"


@dataclass(frozen=True)
class CommandSeen:
    """What a background command has printed (the end of it), and whether it still runs."""

    id: str
    output: str
    running: bool
    stopped: bool = False  # it ended because it was asked to


async def _call(root: Path, tool: str, command_id: str, known: tuple[Variable, ...]) -> str:
    """Call one tool of the harness Shell without a model: a scripted one asks for it and ends."""

    def script(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        results = [p.model_response_str() for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
        part = TextPart(results[-1]) if results else ToolCallPart(tool, {"command_id": command_id})
        return ModelResponse(parts=[part])

    agent = Agent(FunctionModel(script), capabilities=[LocalWorkspace(root), shell(known, tools=(tool,))])
    return (await agent.run("go")).output


def command_tool(root: Path, tool: str, command_id: str):
    """Cmd: look at a command (CHECK) or stop it (STOP)."""

    async def run() -> CommandSeen:
        try:
            known = in_effect(variables(root))  # it masks the hidden ones in what the command printed
        except (OSError, ValueError):  # a command must stop all the same
            known = None
        try:
            text = await _call(root, tool, command_id, known or ())
        except Exception as e:  # noqa: BLE001 - shown as its output; it may still run, so it stays in the list
            return CommandSeen(command_id, f"{type(e).__name__}: {e}", True)
        return CommandSeen(command_id, UNMASKED if known is None else text, not is_over(text), tool == STOP)

    return run


def stop_commands(commands: Iterable[tuple[Path, str]]) -> None:
    """Stop every (folder, id) and wait: for when the app quits, or they would go on without a screen."""

    async def stop_all() -> None:
        await asyncio.gather(*(command_tool(root, STOP, command_id)() for root, command_id in commands))

    asyncio.run(stop_all())
