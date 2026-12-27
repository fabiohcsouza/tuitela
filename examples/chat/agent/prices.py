"""What the tokens of a model cost."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, NamedTuple

from .providers import PRESETS, Provider

PER_MILLION = 1_000_000
CACHE_WRITE = 1.25  # of the input price, for the five minutes the chat asks for
# Anthropic gives no price in its API. In dollars per million tokens: (input, output, input read from the cache), of
# https://platform.claude.com/docs/en/about-claude/pricing on 2026-12-23. A model that is not here has no price.
# shortcut: Haiku 5.5 costs five times this in a request over 100K tokens; count each request apart when that matters
ANTHROPIC = {
    "claude-fable-5-2": (8, 40, 0.20),
    "claude-fable-5-1": (10, 50, 0.25),
    "claude-fable-5": (10, 50, 1),
    "claude-opus-5-6": (4, 20, 0.20),
    "claude-opus-5-5": (4, 20, 0.20),
    "claude-opus-5": (5, 25, 0.50),
    "claude-opus-4-8": (5, 25, 0.50),
    "claude-opus-4-7": (5, 25, 0.50),
    "claude-opus-4-6": (5, 25, 0.50),
    "claude-opus-4-5": (5, 25, 0.50),
    "claude-sonnet-5-6": (2, 10, 0.10),
    "claude-sonnet-5-5": (2, 10, 0.10),
    "claude-sonnet-5": (2, 10, 0.20),
    "claude-sonnet-4-6": (3, 15, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-4-5": (1, 5, 0.10),
}


class Limits(NamedTuple):
    """What is known of a model; zero for what its service does not tell. Prices are of one token."""

    window: int = 0
    given: float = 0.0
    answered: float = 0.0
    read: float = 0.0  # input that was in the cache of the service; zero: as the rest of the input
    written: float = 0.0  # input it puts in the cache

    @property
    def priced(self) -> bool:
        return bool(self.given or self.answered)

    def cost(self, tokens: tuple[int, ...]) -> float:
        """Of `counted_tokens`."""
        given, answered, read, written = (*tokens, 0, 0)[:4]
        return ((given - read - written) * self.given + answered * self.answered + read * (self.read or self.given)
                + written * (self.written or self.given))


Apart = tuple[tuple[str, tuple[int, ...]], ...]  # (model, tokens) of what other models than the assistant's used


class Share(NamedTuple):
    """The part of a turn that one model did."""

    model: str
    tokens: tuple[int, ...]
    cost: float
    priced: bool  # by its own price


def shared_out(name: str, tokens: tuple[int, ...], limits: Limits, apart: Apart,
               known: Mapping[str, Limits]) -> tuple[Share, ...]:
    """The tokens of a turn of the model `name`, with those of the sub-agents that ran on another at its own price.
    One with no known price counts at the assistant's, or a limit of money would not see it."""
    rest = [*tokens, 0, 0][:4]
    others = []
    for other, used in apart:
        price = known.get(other, Limits())
        others.append(Share(other, used, (price if price.priced else limits).cost(used), price.priced))
        rest = [max(0, left - n) for left, n in zip(rest, used, strict=True)]
    mine = Share(name, tuple(rest), limits.cost(tuple(rest)), limits.priced)
    return tuple(share for share in (mine, *others) if any(share.tokens))


def turn_cost(tokens: tuple[int, ...], limits: Limits, apart: Apart, known: Mapping[str, Limits]) -> float:
    return sum(share.cost for share in shared_out("", tokens, limits, apart, known))


def counted_tokens(usage: Any) -> tuple[int, int, int, int]:
    """(input, output, read from the cache, written to it); the last two are part of the input."""
    return usage.input_tokens, usage.output_tokens, usage.cache_read_tokens, usage.cache_write_tokens


def anthropic_limits(provider: Provider, name: str, window: int) -> Limits:
    """Of a model of a service of the Anthropic protocol. Another service has its own prices."""
    found = ANTHROPIC.get(re.sub(r"-\d{8}$", "", name)) if provider.base == PRESETS["anthropic"].base else None
    if found is None:
        return Limits(window)
    given, answered, read = (price / PER_MILLION for price in found)
    return Limits(window, given, answered, read, given * CACHE_WRITE)
