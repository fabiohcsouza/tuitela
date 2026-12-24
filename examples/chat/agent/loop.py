"""A prompt that comes back by itself: how /loop reads what you typed, what the agent is told, and how it says when to
go again or that there is no more to do. The screen (ui/loop.py) keeps the time and starts each turn."""

from __future__ import annotations

import math
import re

from pydantic_ai import Tool

from .bridge import Bridge, LoopSaid

MINUTE, HOUR = 60, 3600  # seconds
SECONDS = {"s": 1, "m": MINUTE, "h": HOUR, "d": 24 * HOUR}  # by the first letter of the unit
NAMES = r"s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?|d|days?"
LEADING = re.compile(r"(\d+)([smhd])(?:\s+|$)", re.IGNORECASE)
TRAILING = re.compile(rf"(?:^|\s+)every\s+(?:(\d+)\s*({NAMES})|(minute|hour|day))$", re.IGNORECASE)
LONGEST = 30 * SECONDS["d"]
SOONEST, LATEST = 1, 60  # minutes the agent can wait, when it chooses

AGAIN = "This prompt of the user runs again and again while they may be away. Do it now, once, and answer in short. "
FIXED = AGAIN + ("It comes back every {every} by itself: do not wait here nor run it twice. When there is no more to "
                 "do, or going on cannot help, call end_loop.")
CHOSEN = AGAIN + ("You choose when it comes back: before you end your answer, call next_run with the minutes to wait, "
                  "from how fast what you watch changes. Without that call the loop ends: that is how you end it.")


def split_prompt(text: str) -> tuple[int, str]:
    """(seconds, prompt). 0 seconds: the agent chooses. "5m look at the tests", "look at the tests every 5 minutes"
    and "look at the tests"; in "look at every test" no time comes after "every", so it is only the prompt."""
    text = text.strip()
    if found := LEADING.match(text):
        amount, unit, prompt = found[1], found[2], text[found.end():]
    elif found := TRAILING.search(text):
        amount, unit, prompt = found[1] or "1", found[2] or found[3], text[:found.start()]
    else:
        return 0, text
    return min(max(int(amount) * SECONDS[unit[0].lower()], MINUTE), LONGEST), prompt.strip()


def span(seconds: float) -> str:
    """90 minutes: "1h 30m"."""
    minutes = math.ceil(seconds / MINUTE)
    days, hours, minutes = minutes // (24 * 60), minutes // 60 % 24, minutes % 60
    return " ".join(f"{n}{unit}" for n, unit in ((days, "d"), (hours, "h"), (minutes, "m")) if n) or "0m"


def told(every: int) -> str:
    return FIXED.format(every=span(every)) if every else CHOSEN


def loop_tool(bridge: Bridge, every: int) -> Tool:
    async def next_run(minutes: float, reason: str) -> str:
        """Say when this prompt runs again.

        Args:
            minutes: how long to wait, from 1 to 60.
            reason: why that long, in a few words, for the user.
        """
        wait = min(max(minutes, SOONEST), LATEST) * MINUTE
        bridge.note(LoopSaid(bridge.run, wait, reason))
        return f"Noted: again in {span(wait)}. End your answer."

    async def end_loop(reason: str) -> str:
        """Stop this prompt from running again.

        Args:
            reason: why there is no more to do, in a few words, for the user.
        """
        bridge.note(LoopSaid(bridge.run, None, reason))
        return "Noted: it does not run again. End your answer."

    return Tool(end_loop if every else next_run)
