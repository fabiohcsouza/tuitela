"""What the chat used, in `usage.jsonl` of its state folder: a line for each model of each turn, by any chat of any
window. The reports (ui/usage.py) are sums of those lines."""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import inf, isfinite
from threading import Lock
from typing import Any, NamedTuple

from .prices import Share
from .store import HOME_SESSION, NotSaved, all_sessions, not_saved, saved_again, state_dir, titled

LEDGER = "usage.jsonl"
BLOCK = 5 * 3600  # seconds: the window in which the plans of some services count what you use
MINUTE, HOUR = 60, 3600
MOST_TOKENS = 10**12  # of one line: more is a broken file
DAY = "%Y-%m-%d"
_adding = Lock()


class Use(NamedTuple):
    at: float
    session: str
    root: str
    model: str
    tokens: tuple[int, ...]  # as in `counted_tokens`
    cost: float
    priced: bool = True  # the price of this model is known
    whole: bool = False  # a conversation from before this file, all at once


class Total(NamedTuple):
    given: int = 0  # input that was not in the cache, nor put there
    answered: int = 0
    written: int = 0  # to the cache
    read: int = 0  # from it
    cost: float = 0.0

    @property
    def tokens(self) -> int:
        return self.given + self.answered + self.written + self.read


class Line(NamedTuple):
    """What was used under one name: a day, a conversation, a model."""

    name: str
    total: Total
    last: float
    models: tuple[Line, ...] = ()  # the same, of each model; empty in the line of a model


class Block(NamedTuple):
    start: float
    end: float
    uses: tuple[Use, ...]

    @property
    def total(self) -> Total:
        return total(self.uses)


class Rate(NamedTuple):
    """How fast a block goes, and where it gets at that pace."""

    per_minute: float  # tokens
    per_hour: float  # dollars
    tokens: int  # when the block ends
    cost: float


@dataclass(frozen=True)
class UsedNow:
    """For the side panel: today, and the block that is open."""

    day: str = ""
    today: float = 0.0  # dollars
    block: float = 0.0
    until: float = 0.0  # when the block ends; 0 without one


@dataclass(frozen=True)
class UsageLoaded:
    uses: tuple[Use, ...] = ()
    titles: tuple[tuple[str, str], ...] = ()  # (session, title)
    error: str = ""


# ---------------------------------------------------------------- the file


def record(session: str, root: str, shares: Sequence[Share]):
    """Cmd: add what a turn used, and tell how the day goes."""
    at = time.time()

    def run() -> UsedNow | NotSaved | None:
        uses = [Use(at, session, root, s.model, s.tokens, s.cost, s.priced) for s in shares]
        try:
            with _adding:
                _begin()
                with (state_dir() / LEDGER).open("a", encoding="utf-8") as f:
                    f.write("\n" + "".join(map(_line, uses)))  # a line cut by a crash does not take this one
        except OSError as e:
            return not_saved(LEDGER, session, "what this turn used", e)
        saved_again(LEDGER)
        return look_now()

    return run


def look_now() -> UsedNow | None:
    """Cmd: how the day goes."""
    # shortcut: reads the whole file after each turn (a year of heavy use is about 10 MB), keep sums when that shows
    try:
        with _adding:
            _begin()
        return used_now(load_uses(), time.time())
    except OSError:
        return None  # `record` and the report tell


def load_usage() -> UsageLoaded:
    """Cmd: all of it, for the report."""
    try:
        with _adding:
            _begin()
        uses = load_uses()
    except OSError as e:
        return UsageLoaded(error=f"{type(e).__name__}: {e}")
    named = titled((path.stem, data) for path, data in all_sessions())
    return UsageLoaded(uses, (*named, (HOME_SESSION, "Home")))


def load_uses() -> tuple[Use, ...]:
    """In the order they happened; a line that is not ours is left out."""
    text = (state_dir() / LEDGER).read_text(encoding="utf-8", errors="replace")
    return tuple(sorted(filter(None, map(_use, text.split("\n")))))


def _begin() -> None:
    """The first time, with the conversations that were already saved: each one whole, when its file was written."""
    path = state_dir() / LEDGER
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text("".join(map(_line, filter(None, (_saved_use(*found) for found in all_sessions())))),
                   encoding="utf-8")
    if path.exists():  # another window did it meanwhile, and may have added to it
        tmp.unlink()
    else:
        tmp.replace(path)


def _saved_use(path: Any, data: dict) -> Use | None:
    usage = data.get("usage")
    try:
        given, answered = map(int, usage["tokens"])
        cost = float(usage.get("cost", 0.0))
        at = path.stat().st_mtime
    except (AttributeError, KeyError, OSError, OverflowError, TypeError, ValueError):
        return None
    if not given + answered or not sane((given, answered), cost):
        return None
    return Use(at, path.stem, str(data.get("root") or ""), str(data.get("model") or ""), (given, answered, 0, 0), cost,
               cost > 0, whole=True)


def _line(use: Use) -> str:
    return json.dumps(use._asdict()) + "\n"


def _use(line: str) -> Use | None:
    try:
        data = json.loads(line)
        tokens = tuple(int(n) for n in data["tokens"])
        use = Use(float(data["at"]), str(data["session"]), str(data["root"]), str(data["model"]), tokens,
                  float(data["cost"]), data["priced"] is True, data["whole"] is True)
        datetime.fromtimestamp(use.at + BLOCK)  # when its block ends
    except (KeyError, OSError, OverflowError, RecursionError, TypeError, ValueError):
        return None
    return use if len(tokens) == 4 and sane(tokens, use.cost) else None


def sane(tokens: tuple[int, ...], cost: float) -> bool:
    """A number that a sum can take: a broken file must not break the report."""
    return all(0 <= n <= MOST_TOKENS for n in tokens) and isfinite(cost)


# ---------------------------------------------------------------- the sums


def total(uses: Iterable[Use]) -> Total:
    given = answered = written = read = 0
    cost = 0.0
    for use in uses:
        i, o, from_cache, to_cache = use.tokens
        given += max(0, i - from_cache - to_cache)
        answered += o
        written += to_cache
        read += from_cache
        cost += use.cost
    return Total(given, answered, written, read, cost)


def grouped(uses: Iterable[Use], name_of: Callable[[Use], str]) -> list[Line]:
    """A line for each name, each with a line for each of its models, the most expensive first."""
    found: dict[str, list[Use]] = defaultdict(list)
    for use in uses:
        found[name_of(use)].append(use)
    return [line_of(name, those) for name, those in found.items()]


def line_of(name: str, uses: Sequence[Use]) -> Line:
    models: dict[str, list[Use]] = defaultdict(list)
    for use in uses:
        models[use.model].append(use)
    lines = [Line(model, total(those), those[-1].at) for model, those in models.items()]
    return Line(name, total(uses), max(use.at for use in uses), tuple(sorted(lines, key=by_cost, reverse=True)))


def by_cost(line: Line) -> tuple[float, int]:
    return line.total.cost, line.total.tokens


def day(use: Use) -> str:
    return datetime.fromtimestamp(use.at).strftime(DAY)


def week(use: Use) -> str:
    """Its Monday."""
    when = datetime.fromtimestamp(use.at)
    return (when - timedelta(days=when.weekday())).strftime(DAY)


def month(use: Use) -> str:
    return datetime.fromtimestamp(use.at).strftime("%Y-%m")


def model(use: Use) -> str:
    return use.model


def blocks(uses: Iterable[Use], now: float = inf) -> list[Block]:
    """Five hours each, from the hour of its first use: the next use after its end begins another. The conversations
    from before the file have no time of their own, so they are in none, nor are
    those later than `now`, from a clock that was wrong."""
    found: list[tuple[float, float, list[Use]]] = []
    for use in uses:
        if use.whole or use.at > now:
            continue
        if not found or use.at >= found[-1][1]:
            start = datetime.fromtimestamp(use.at).replace(minute=0, second=0, microsecond=0).timestamp()
            if found and start < found[-1][1]:
                start = use.at
            found.append((start, start + BLOCK, []))
        found[-1][2].append(use)
    return [Block(start, end, tuple(those)) for start, end, those in found]


def rate(block: Block, now: float) -> Rate:
    """From its first use until now; a block just begun counts as one minute."""
    minutes = max(1.0, (now - block.uses[0].at) / MINUTE)
    left = max(0.0, block.end - now) / MINUTE
    used = block.total
    tokens, dollars = used.tokens / minutes, used.cost / minutes
    return Rate(tokens, dollars * HOUR / MINUTE, round(used.tokens + tokens * left), used.cost + dollars * left)


def used_now(uses: Sequence[Use], now: float) -> UsedNow:
    today = datetime.fromtimestamp(now).strftime(DAY)
    spent = sum(use.cost for use in uses if not use.whole and day(use) == today)
    found = blocks(uses, now)
    if not found or found[-1].end <= now:
        return UsedNow(today, spent)
    return UsedNow(today, spent, found[-1].total.cost, found[-1].end)
