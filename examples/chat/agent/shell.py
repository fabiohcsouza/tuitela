"""The commands of the agents. An ordinary one gets the variables you do not hide. A secret goes only to a command that
names it, in a tool of its own that asks you every time, whatever the permission mode."""

from __future__ import annotations

import re
from typing import Any

from pydantic_ai import ModelRetry, RunContext, Tool
from pydantic_ai_harness import Shell

from .bridge import Bridge
from .env import Variable

RUN, START, CHECK, STOP = "run_command", "start_command", "check_command", "stop_command"
SECRETS_TOOL = "run_with_secrets"
STARTED = re.compile(r"^ID: ([0-9a-f]{32})$", re.MULTILINE)  # in the result of start_command
STATUS = re.compile(r"^\[(status: running|status: finished|stopped)\]$", re.MULTILINE)
UNKNOWN = "[Error: unknown command ID"
DENIED = "The user denied this command, so it did not run."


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
    return Shell(env={v.name: v.value for v in found if not v.hidden}, **options)


def secret_tools(found: tuple[Variable, ...], bridge: Bridge, who: str = "") -> list[Tool]:
    """The tool that gives secrets to a command; none without a secret. It waits for the command: the output of
    one left running goes to a log in the project, unmasked. `who`: the sub-agent that has it."""
    hidden = {v.name: v.value for v in found if v.hidden}

    async def run_with_secrets(ctx: RunContext[Any], command: str, secrets: list[str],
                               timeout_seconds: float | None = None) -> str:
        """Run a shell command that needs secrets of the user, and wait for its output. The user is asked every time.

        Args:
            ctx: The run.
            command: The shell command. It reads each secret from the environment, by its name ($NAME).
            secrets: The names of the secrets it needs, and no others.
            timeout_seconds: Maximum seconds to wait (default: 30).
        """
        names = tuple(dict.fromkeys(secrets))
        if not names or set(names) - hidden.keys():
            raise ModelRetry(f"name one or more of these secrets: {', '.join(hidden)}")
        if not await bridge.give_secrets(command, names, who=who):
            return DENIED
        tools = shell(found, secret_env={name: hidden[name] for name in names}, tools=(RUN,)).get_toolset()
        tools = await tools.for_run(ctx)
        args = {"command": command, "timeout_seconds": timeout_seconds}
        return await tools.call_tool(RUN, args, ctx, (await tools.get_tools(ctx))[RUN])

    return [Tool(run_with_secrets, name=SECRETS_TOOL)] if hidden else []
