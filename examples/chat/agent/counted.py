"""A model other than that of the conversation, for its short calls: what it uses is counted by its own price."""

from __future__ import annotations

from typing import Any

from pydantic_ai.models.wrapper import WrapperModel

from .bridge import Bridge
from .prices import counted_tokens


class Counted(WrapperModel):
    def __init__(self, model: Any, bridge: Bridge, name: str) -> None:
        super().__init__(model)
        self.bridge, self.called = bridge, name

    async def request(self, *args: Any, **kwargs: Any) -> Any:
        response = await super().request(*args, **kwargs)
        self.bridge.count_as(self.called, counted_tokens(response.usage))
        return response
