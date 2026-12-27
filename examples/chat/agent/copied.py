"""The tool of the harness that gives work to a sub-agent, as this chat offers it: always waited for (what runs in the
background is a task of its own, jobs.py), and with a copy of the conversation when the work needs what was said in it.
The assistant decides that at each `delegate_task`: a sub-agent that starts with only its task costs less."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from contextvars import ContextVar
from dataclasses import replace
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ThinkingPart,
    UserPromptPart,
    repair_messages,
)

from .tasks import DELEGATE

WITH = "with_conversation"
BACKGROUND = ("background", "resume")  # arguments of the harness for its own background mode
CONTROLS = ("list_tasks", "check_task", "message_task", "answer_task", "cancel_task")  # and the tools for it
ABOUT = ("Give it a copy of this conversation, besides the task. Use it when the work depends on what was said or "
         "found here; leave it out when the task says all it needs.")
NOTE = ("[Above is a copy of the conversation of the assistant with the user, for you to know the context. It is not "
        "yours to go on with: your work is only the task that follows.]")
SIDE_NOTE = ("[Above is a copy of the conversation of the assistant with the user, for you to know the context. It is "
             "not yours to go on with: what follows is the side chat.]")
WORKING = "[The assistant is working now. This is its turn so far, for you to know and not to go on with:]"
NOW_CHARS = 30_000  # of the turn going on, its end

COPIED: ContextVar[tuple[ModelMessage, ...]] = ContextVar("COPIED", default=())


def without_thinking(messages: Iterable[ModelMessage]) -> Iterator[ModelMessage]:
    """Some models take back their thoughts only in the very conversation where they had them."""
    for message in messages:
        if not isinstance(message, ModelResponse):
            yield message
        elif parts := [p for p in message.parts if not isinstance(p, ThinkingPart)]:
            yield replace(message, parts=parts)


def repaired(messages: Iterable[ModelMessage]) -> tuple[ModelMessage, ...]:
    """A history another run left, ready for a new one: a call it had no time to answer gets an answer."""
    return tuple(repair_messages(list(without_thinking(messages))))


def lent(messages: Iterable[ModelMessage], now: str) -> tuple[ModelMessage, ...]:
    """The conversation for the side chat to start with. `now`: the turn going on, which the history does not have."""
    note = f"{SIDE_NOTE}\n\n{WORKING}\n\n{now[-NOW_CHARS:]}" if now else SIDE_NOTE
    return *repaired(messages), ModelRequest(parts=[UserPromptPart(content=note)])


def read_args(args: Any) -> dict[str, Any] | None:
    """The arguments of a call, which come as JSON or ready; None when they cannot be read."""
    if not isinstance(args, str):
        return args
    try:
        found = json.loads(args or "{}")
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


class Lends(AbstractCapability[Any]):
    """On the assistant: the argument that asks for the copy, and the copy, around the call that starts the work. What
    the harness has for the background is left out, also when the model asks for it."""

    async def prepare_tools(self, ctx: RunContext[Any], tool_defs: list) -> list:
        return [waited(tool) if tool.name == DELEGATE else tool for tool in tool_defs if tool.name not in CONTROLS]

    async def before_tool_validate(self, ctx: RunContext[Any], *, call: Any, tool_def: Any, args: Any) -> Any:
        given = read_args(args) if call.tool_name == DELEGATE else None
        return args if given is None else {name: value for name, value in given.items()
                                             if name not in (WITH, *BACKGROUND)}

    async def wrap_tool_execute(self, ctx: RunContext[Any], *, call: Any, tool_def: Any, args: Any,
                                handler: Any) -> Any:
        if call.tool_name != DELEGATE or (read_args(call.args) or {}).get(WITH) is not True:
            return await handler(args)
        # the last message is the answer with this very call, which has no result yet
        copy = COPIED.set(tuple(without_thinking(ctx.messages[:-1])))
        try:
            return await handler(args)
        finally:
            COPIED.reset(copy)


def waited(tool: Any) -> Any:
    schema = tool.parameters_json_schema
    taken = {name: about for name, about in schema.get("properties", {}).items() if name not in BACKGROUND}
    asked = {WITH: {"type": "boolean", "default": False, "description": ABOUT}}
    return replace(tool, parameters_json_schema={**schema, "properties": {**taken, **asked}})


class Borrows(AbstractCapability[Any]):
    """On a sub-agent: its history begins with the copy, when there is one."""

    # shortcut: a sub-agent never shortens its history, add `shortening` to it if a copy fills a small window

    async def before_model_request(self, ctx: RunContext[Any], request_context: Any) -> Any:
        copy = COPIED.get()
        if copy and len(request_context.messages) == 1:
            note = ModelRequest(parts=[UserPromptPart(content=NOTE)])
            ctx.messages[:0] = [*copy, note]
            request_context.messages = list(ctx.messages)
        return request_context
