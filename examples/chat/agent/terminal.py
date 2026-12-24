"""The terminal of the person, as the assistant sees it: it reads what is there, waits for more and types nothing."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from pydantic_ai import Tool

from .bridge import Bridge
from .env import variables
from .guardrails import masked
from .providers import load_providers

LINES, MAX_LINES = 100, 500  # of the end of the output: what is sent unless the agent asks for more, and at most
MAX_CHARS = 30_000
MAX_WAIT = 120.0  # seconds
LOOK_EVERY = 0.5  # seconds between two looks while it waits
QUIET = 1.0  # seconds without a change, back at the prompt: the command is over
SHORT_LINE = 8  # characters: a shorter line of a secret is in too many other texts to be masked alone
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


Secrets = tuple[tuple[str, str], ...]  # (name, value): two can have the same name


def secrets_of(root: Path) -> Secrets:
    """What must not leave the terminal: every hidden variable, also one that another of the same name hides, and the
    keys of the providers."""
    return (*((v.name, v.value) for v in variables(root) if v.hidden),
            *((p.id, p.key) for p in load_providers()[0] if len(p.key) >= SHORT_LINE))


def without_secrets(text: str, secrets: Secrets) -> str:
    """The text without the secrets and without what has the shape of a key."""
    for name, value in sorted(secrets, key=longest, reverse=True):
        for part in (value, *(line for line in value.splitlines() if len(line) >= SHORT_LINE)):
            text = without(text, part, f"[REDACTED:{name}]")
    return masked(text)


def without(text: str, secret: str, instead: str) -> str:
    """The text without `secret`, also when a program broke it in lines or shows only the start of it."""
    whole = "".join(secret.split())
    if not whole:
        return text
    start = whole[:max(SHORT_LINE, len(whole) // 2)]
    parts, at = [], 0
    for found in re.finditer(r"\s*".join(map(re.escape, start)), text):
        if found.start() >= at:
            parts += [text[at:found.start()], instead]
            at = goes_on(text, found.end(), whole[len(start):])
    return "".join((*parts, text[at:]))


def goes_on(text: str, at: int, rest: str) -> int:
    """Where `rest`, or as much of it as is there, ends in the text."""
    for ch in rest:
        found = re.compile(r"\s*" + re.escape(ch)).match(text, at)
        if found is None:
            break
        at = found.end()
    return at


def longest(item: tuple[str, str]) -> int:
    """A secret can be part of another."""
    return len(item[1])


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
        text = without_secrets(seen.text, secrets).split("\n")[-min(max(lines, 1), MAX_LINES):]
        return "\n".join(text)[-MAX_CHARS:] + f"\n{RUNNING if seen.busy else PROMPT}"

    return Tool(read_terminal)
