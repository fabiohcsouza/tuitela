"""The Shell of the agents, with your variables in the environment of its commands."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from pydantic_ai import ModelRetry
from pydantic_ai.toolsets import AbstractToolset, WrapperToolset
from pydantic_ai_harness import Shell

from .env import Variable

START, CHECK, STOP = "start_command", "check_command", "stop_command"
STARTED = re.compile(r"^ID: ([0-9a-f]{32})$", re.MULTILINE)  # in the result of start_command
STATUS = re.compile(r"^\[(status: running|status: finished|stopped)\]$", re.MULTILINE)
UNKNOWN = "[Error: unknown command ID"
NOT_OURS = "its output is hidden: another run of the chat started this command, and it could show a value of then"

_given: dict[str, str] = {}  # each hidden value a command got since the chat opened, and its name
_started: set[str] = set()  # the background commands that got them


def started_id(result: str) -> str:
    """The id in what start_command returned; empty when the command did not start."""
    found = STARTED.findall(result)
    return found[-1] if found else ""


def is_over(result: str) -> bool:
    """Whether a command ended, by what check_command or stop_command returned. The harness writes its status after
    the output, so the last one counts: a command can print the same words."""
    found = STATUS.findall(result)
    return result.startswith(UNKNOWN) or (bool(found) and found[-1] != "status: running")


def shell(found: tuple[Variable, ...], **options: Any) -> Shell:
    """The harness masks the hidden values of now; `OldMasks` those a running command got before you changed them."""
    hidden = {v.name: v.value for v in found if v.hidden}
    _given.update({value: name for name, value in hidden.items()})
    return ShellWithOldMasks(env={v.name: v.value for v in found if not v.hidden}, secret_env=hidden, **options)


def without_output(result: str) -> str:
    """Only the status of a command: the values to mask in what it printed are not known."""
    status = [found.group() for found in STATUS.finditer(result)][-1:]
    return "\n".join((NOT_OURS, *status)) if status else result if result.startswith(UNKNOWN) else NOT_OURS


@dataclass
class ShellWithOldMasks(Shell[Any]):
    def get_wrapper_toolset(self, toolset: AbstractToolset[Any]) -> AbstractToolset[Any]:
        return OldMasks(toolset, tuple(self.tools), frozenset((self.env or {}).values()))


@dataclass
class OldMasks(WrapperToolset[Any]):
    tools: tuple[str, ...]
    shown: frozenset[str]  # the values that are not hidden now

    def masked(self, text: str) -> str:
        # shortcut: an old value that the output limit of the harness cut, or that holds the new one, is
        # masked in part, mask before the harness if that matters
        for value in sorted(_given.keys() - self.shown, key=len, reverse=True):
            text = text.replace(value, f"[REDACTED:{_given[value]}]")
        return text

    async def call_tool(self, name: str, tool_args: dict[str, Any], ctx: Any, tool: Any) -> Any:
        if name not in self.tools:
            return await super().call_tool(name, tool_args, ctx, tool)
        try:
            result = await super().call_tool(name, tool_args, ctx, tool)
        except ModelRetry as e:
            raise ModelRetry(self.masked(e.message)) from None
        if not isinstance(result, str):
            return result
        if name == START:
            _started.add(started_id(result))
        elif name in (CHECK, STOP) and tool_args.get("command_id") not in _started:
            return without_output(result)
        return self.masked(result)
