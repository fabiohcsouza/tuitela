"""On the assistant: what you wrote while it worked goes with its next request, and what it is doing is noted for
"send now". Apart from outbox.py, which the screen needs before the libraries of the agent are read."""

from __future__ import annotations

from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import ModelRequest, UserPromptPart

from .bridge import Bridge, Delivered
from .outbox import Outbox


class Steering(AbstractCapability[Any]):
    """On the assistant. `deliver` is off in a turn another chat started: what you write is not for it."""

    def __init__(self, box: Outbox, bridge: Bridge, deliver: bool) -> None:
        self.box, self.bridge, self.deliver = box, bridge, deliver

    async def before_model_request(self, ctx: RunContext[Any], request_context: Any) -> Any:
        self.box.messages = ctx.messages
        taken = self.box.take() if self.deliver else ()
        if taken:
            request = ModelRequest(parts=[UserPromptPart(content=q.full) for q in taken])
            if request_context.messages is not ctx.messages:
                request_context.messages = [*request_context.messages, request]
            ctx.messages.append(request)
            self.bridge.note(Delivered(self.bridge.run, taken))
        return request_context

    async def wrap_tool_execute(self, ctx: RunContext[Any], *, call: Any, tool_def: Any, args: Any,
                                handler: Any) -> Any:
        self.box.tools += 1
        try:
            return await handler(args)
        finally:
            self.box.tools -= 1
