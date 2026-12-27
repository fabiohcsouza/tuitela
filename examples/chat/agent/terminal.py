"""The terminal of the person, as the assistant sees it: it reads what is there, waits for more and types nothing."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import NamedTuple

from pydantic_ai import Tool

from .bridge import Bridge
from .guardrails import Secrets, without_secrets

LINES, MAX_LINES = 100, 500  # of the end of the output: what is sent unless the agent asks for more, and at most
MAX_CHARS = 30_000
MAX_WAIT = 120.0  # seconds
LOOK_EVERY = 0.5  # seconds between two looks while it waits
QUIET = 1.0  # seconds without a change, back at the prompt: the command is over
CLOSED = "The terminal is closed. The user opens it with f3, or runs a command of yours with its ▶ button."
RUNNING, PROMPT = "[a program is running]", "[at the prompt]"
TOLD = (
    "The user has a terminal in this chat. A ```bash block in your answer has a ▶ button that runs it there when the "
    "user clicks it: write one, with only the commands and no prompt sign, when the user is the one to run something. "
    "Keep it to one short command, or a few on their own lines: never a long script or a chain. "
    "read_terminal shows what is in the terminal, and with wait_seconds it waits for the output. You cannot type "
    "there. When a command they ran with ▶ ends, you are called again to read its output: end your turn "
    "after you give one."
)


class Seen(NamedTuple):
    text: str  # all the terminal keeps
    busy: bool  # a program runs in the shell


@dataclass(frozen=True)
class LookAtTerminal:
    """The agent looks at the terminal of its conversation: `future` receives `Seen`, or None when it is closed."""

    run: int
    future: asyncio.Future = field(compare=False)


async def followed(look: Callable, wait: float) -> Seen | None:
    """What the terminal shows once its output changed and the command ended, or after `wait` seconds."""
    first = seen = await look()
    changed, ends = time.monotonic(), time.monotonic() + wait
    while time.monotonic() < ends:
        await asyncio.sleep(LOOK_EVERY)
        now = await look()
        if now != seen:
            seen, changed = now, time.monotonic()
        elif seen is not None and seen != first and not seen.busy and time.monotonic() - changed >= QUIET:
            break
    return seen


def terminal_tool(bridge: Bridge, secrets: Secrets) -> Tool:
    async def look() -> Seen | None:
        future = asyncio.get_running_loop().create_future()
        await bridge.queue.put(LookAtTerminal(bridge.run, future))
        return await future

    async def read_terminal(lines: int = LINES, wait_seconds: float = 0) -> str:
        """Read the terminal of the user: the end of its output, and whether a program is still running.

        Args:
            lines: how many lines of the end (at most 500).
            wait_seconds: wait up to this long (at most 120) for new output and for the command to end.
        """
        seen = await followed(look, min(max(wait_seconds, 0.0), MAX_WAIT))
        if seen is None:
            return CLOSED
        # masked before it is cut: half a key has no shape
        text = without_secrets(seen.text, secrets, screen=True).split("\n")[-min(max(lines, 1), MAX_LINES):]
        return "\n".join(text)[-MAX_CHARS:] + f"\n{RUNNING if seen.busy else PROMPT}"

    return Tool(read_terminal)
