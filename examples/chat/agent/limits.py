"""What bounds a task: the requests of one stretch of it, after which it goes on by itself, and what it may spend in
all, after which it stops and waits for you."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelMessage, ModelRequest
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.usage import RunUsage, UsageLimits
from pydantic_ai_harness import WrapUpAtLimits
from pydantic_ai_harness.detect_loops import LoopNudgePart
from pydantic_ai_harness.wrap_up_at_limits import WrapUpPart

from .bridge import Bridge
from .config import LIMIT, TaskLimits
from .prices import counted_tokens, turn_cost

GO_ON = ("[The app, not the user: you reached the request limit of one stretch of this task, and it goes on by itself. "
         "Continue from where you stopped. If nothing is left to do, say so in one line.]")
LOOPED = f"{LIMIT} of requests while repeating itself, so it did not go on by itself"


class Spent(UsageLimitExceeded):
    """The task reached what it may spend."""


@dataclass
class Ceiling(AbstractCapability[Any]):
    """On the assistant and every sub-agent, which count together.

    shortcut: the cost of a request is known when it ends, so the last one can go over."""

    limits: TaskLimits
    bridge: Bridge

    def reached(self, usage: RunUsage) -> str:
        """Why the task may spend no more, or ""."""
        most = self.limits
        if usage.input_tokens + usage.output_tokens >= most.tokens:
            return f"{LIMIT} of {most.tokens:,} tokens for one task"
        if most.dollars and most.price and most.price.priced and turn_cost(
                counted_tokens(usage), most.price, self.bridge.apart, most.prices) >= most.dollars:
            return f"{LIMIT} of ${most.dollars:.2f} for one task"
        return ""

    async def before_model_request(self, ctx: RunContext[Any], request_context: ModelRequestContext,
                                   ) -> ModelRequestContext:
        if why := self.reached(ctx.usage):
            raise Spent(why)
        return request_context


@dataclass
class Stretch(WrapUpAtLimits[Any]):
    """The last request of a stretch is an answer without tools. It counts the requests of the assistant alone: those
    of its sub-agents are bounded by what the task may spend."""

    requests: int = TaskLimits().requests

    async def before_model_request(self, ctx: RunContext[Any], request_context: ModelRequestContext,
                                   ) -> ModelRequestContext:
        own = replace(ctx, usage=RunUsage(requests=ctx.run_step - 1),
                      usage_limits=UsageLimits(request_limit=self.requests))
        return await super().before_model_request(own, request_context)


def _last_run(history: Sequence[ModelMessage]) -> list[Any]:
    """The parts the app and the harness added in the run that ended."""
    run = history[-1].run_id if history else None
    return [part for message in history if isinstance(message, ModelRequest) and message.run_id == run
            for part in message.parts]


def cut_short(history: Sequence[ModelMessage]) -> bool:
    """Whether the run that ended was made to answer by its limit of requests."""
    return any(isinstance(part, WrapUpPart) for part in _last_run(history))


def looped(history: Sequence[ModelMessage]) -> bool:
    return any(isinstance(part, LoopNudgePart) for part in _last_run(history))
