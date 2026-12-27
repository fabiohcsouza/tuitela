"""What keeps the list of steps current: ids the model can see, and short reminders of the app.

The harness shows the model its plan as a numbered list without the ids its update tools ask for, so an update by
number was refused and the list on the screen stood still.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse, OperatorSource, OperatorText, ToolCallPart
from pydantic_ai_harness.planning import InMemoryPlanStore, PlanItem, Planning, TaskStatus
from pydantic_ai_harness.system_reminders import ReminderPart, SystemReminders
from pydantic_ai_harness.wrap_up_at_limits import WrapUpPart

PLAN_TOOLS = ("write_plan", "add_task", "update_task_status", "update_task_statuses", "remove_task")
# requests with tool calls, without one to the list, before a reminder: a step of the work takes a few, a batch counts
# once, and a turn of 50 requests gets 8 at most
QUIET_ROUNDS = 6
OPEN = (TaskStatus.pending, TaskStatus.in_progress)
_MADE_UP = re.compile(r"[0-9a-f]{8}")  # the id the harness makes when the model gives none

_GUIDANCE = (
    "Work of more than one step needs a list, a single step does not: write_plan at the start, then mark each step as "
    "you start it and as you finish it, together with your other calls and never all at the end{why}. Mark with "
    "update_task_statuses, a step's id being its number in the list (1, 2, …). Do not end with a step open without "
    "saying why."
)
GUIDANCE = (_GUIDANCE.format(why=", because the user follows it on the screen")
            + " remove_task renumbers the steps after it: update by number only after you have seen the new list.")
SUB_GUIDANCE = _GUIDANCE.format(why="")  # the list of a sub-agent is not on the screen
SUB_TOOLS = ("write_plan", "update_task_statuses")
QUIET = ("Reminder of the app: you made several tool calls without updating your list of steps. If it is behind, mark "
         "it now with update_task_statuses, along with your next calls.")
NO_LIST = ("Reminder of the app: you made several tool calls with no list of steps. If this work has more than one "
           "step, call write_plan along with your next calls.")
CLOSING = ("Reminder of the app: you ended with steps of your list open. Mark what is done, and say in a line why the "
           "rest stays open. Do not repeat your answer.")


def _is_number(item_id: str) -> bool:
    """Whether the id stands for a place in the list: a number, or one the harness made up."""
    return item_id.isdigit() or _MADE_UP.fullmatch(item_id) is not None


class NumberedPlanStore(InMemoryPlanStore):
    """A step without a name of the model's own has as id the number the model sees beside it, also after one before
    it is removed or the list comes in another order."""

    async def set_items(self, items: list[PlanItem]) -> None:
        for number, item in enumerate(items, 1):
            if _is_number(item.id):
                items[number - 1] = item.model_copy(update={"id": str(number)})
        await super().set_items(items)

    async def remove_item(self, item_id: str) -> bool:
        removed = await super().remove_item(item_id)
        if removed:
            await self.set_items(await self.get_items())
        return removed

    async def add_item(self, item: PlanItem) -> PlanItem:
        taken = {other.id for other in await self.get_items()}
        number = str(len(taken) + 1)
        if _MADE_UP.fullmatch(item.id) and number not in taken:
            item = item.model_copy(update={"id": number})
        return await super().add_item(item)


def planning(store: InMemoryPlanStore, *, sub: bool = False) -> Planning:
    return Planning(store=store, guidance=SUB_GUIDANCE if sub else GUIDANCE, tools=SUB_TOOLS if sub else None)


def quiet_rounds(messages: Sequence[ModelMessage], run_id: str | None) -> int:
    """The responses with tool calls since the list was last written, or a reminder given, in this turn."""
    count = 0
    for message in reversed(messages):
        if message.run_id != run_id:
            continue
        if any(isinstance(part, ReminderPart) and part.content in (QUIET, NO_LIST) for part in message.parts):
            break
        if isinstance(message, ModelResponse):
            names = [part.tool_name for part in message.parts if isinstance(part, ToolCallPart)]
            if any(name in PLAN_TOOLS for name in names):
                break
            count += bool(names)
    return count


class PlanReminders(SystemReminders):
    """Reminds the agent of its list: after QUIET_ROUNDS without touching it, and once if it ends with steps open.

    The harness sends each as a part of the application's own for one request, after what is cached: it is not a message
    of the person, and the cache of the prompt stays.
    """

    def __init__(self, store: InMemoryPlanStore, *, spent: Sequence[Any] = (),
                 waiting: Callable[[], Awaitable[bool]] | None = None) -> None:
        """`spent`: what bounds the turn (`reached(usage)`), after which nothing more is asked of the model.
        `waiting`: whether steps are open because an answer is still to come."""
        self.store, self.spent, self.waiting = store, tuple(spent), waiting
        self.closed = False  # the reminder at the end was given in this turn
        super().__init__(dynamic_reminders=[self.quiet], id="plan_reminders")

    async def for_run(self, ctx: RunContext[Any]) -> PlanReminders:
        clone = await super().for_run(ctx)
        clone.closed = False
        clone.dynamic_reminders = (clone.quiet,)
        return clone

    async def quiet(self, ctx: RunContext[Any]) -> str | None:
        if quiet_rounds(ctx.messages, ctx.run_id) < QUIET_ROUNDS:
            return None
        items = await self.store.get_items()
        if not items:  # said once: a task of one step takes none
            given = any(isinstance(part, ReminderPart) and part.content == NO_LIST
                        for message in ctx.messages if message.run_id == ctx.run_id for part in message.parts)
            return None if given else NO_LIST
        return QUIET if any(item.status in OPEN for item in items) else None

    async def after_output_process(self, ctx: RunContext[Any], *, output_context: Any, output: Any) -> Any:
        if ctx.partial_output or self.closed or not _worked(ctx) or self._over(ctx):
            return output
        if any(item.status in OPEN for item in await self.store.get_items()):
            if self.waiting is not None and await self.waiting():
                return output
            self.closed = True
            ctx.enqueue(ReminderPart(content=OperatorText(CLOSING), source=OperatorSource(), scope="request"))
        return output

    def _over(self, ctx: RunContext[Any]) -> bool:
        """Whether the turn has no more to spend, or was made to answer by its limit of requests: one more request
        would turn a whole answer into a failure, or be answered without tools."""
        if any(limit.reached(ctx.usage) for limit in self.spent):
            return True
        return any(isinstance(part, WrapUpPart) for message in ctx.messages if message.run_id == ctx.run_id
                   for part in message.parts)


def _worked(ctx: RunContext[Any]) -> bool:
    """Whether this turn called a tool: a list left open by an earlier one is not its business otherwise."""
    return any(isinstance(part, ToolCallPart) for message in ctx.messages
               if message.run_id == ctx.run_id for part in message.parts)
