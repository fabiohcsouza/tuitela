"""An agent that goes on alone, from one goal to the next: what it is told, how it says that a goal is met, and the
money it may spend. The screen (ui/goals.py) starts each turn and counts them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic_ai import RunContext, Tool
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.usage import RunUsage

from .bridge import Bridge, GoalMet
from .prices import Limits, counted_tokens, turn_cost

SPENT = "the money for this work is spent"
ALONE = """You work alone through a list of goals of the user, one at a time, turn after turn. The goal now:

{goal}

Do what brings it closer, and nothing beyond it. When it is met, check the result, then call finish_goal. Without that
call you get another turn for the same goal. When only the user can decide or do something, use ask_user_question."""


@dataclass(frozen=True)
class Work:
    """What a turn that nobody sent needs: one of the goals, or of a loop (agent/loop.py)."""

    told: str
    dollars: float | None = None  # left to spend; None: no limit
    limits: Limits = Limits()  # of the model, with its prices
    prices: Mapping[str, Limits] = field(default_factory=dict)  # of the other models, for the sub-agents
    loop: int | None = None  # seconds between two turns of the loop, 0 when the agent chooses; None: a goal


def finish_tool(bridge: Bridge) -> Tool:
    async def finish_goal(report: str) -> str:
        """Say that the goal is met. Call it only after you checked the result.

        Args:
            report: what was done and how it was checked, in a few lines.
        """
        bridge.note(GoalMet(bridge.run, report))
        return "Noted. End your answer: the next goal comes in another turn."

    return Tool(finish_goal)


@dataclass
class Purse(AbstractCapability[Any]):
    """Stops the turn when its money is spent. The assistant and its sub-agents count together.

    shortcut: the price of a request is known when it ends, so the last one can go over; reserve its largest cost if
    that ever matters."""

    work: Work
    bridge: Bridge

    def reached(self, usage: RunUsage) -> str:
        work = self.work
        spent = work.dollars is not None and turn_cost(counted_tokens(usage), work.limits, self.bridge.apart,
                                                       work.prices) >= work.dollars
        return SPENT if spent else ""

    async def before_model_request(self, ctx: RunContext[Any], request_context: ModelRequestContext,
                                   ) -> ModelRequestContext:
        if why := self.reached(ctx.usage):
            raise UsageLimitExceeded(why)
        return request_context
