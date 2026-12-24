"""The messages of the turn on disk as it goes, for it to go on after a restart (resume.py). Apart from it: this class
is made from one of the libraries of the agent, which the screen does not wait for."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter

from .resume import run_path, write_json


@dataclass
class Checkpoint(AbstractCapability[Any]):
    """Written before each request and before the calls of an answer run."""

    session: str = ""
    guest: bool = False
    mode: str = "read-only"

    def write(self, messages: Iterable[ModelMessage]) -> None:
        history = json.loads(ModelMessagesTypeAdapter.dump_json(list(messages)))
        write_json(run_path(self.session), {"guest": self.guest, "mode": self.mode, "history": history})

    async def before_model_request(self, ctx, request_context):
        await asyncio.to_thread(self.write, list(ctx.messages))
        return request_context

    async def after_model_request(self, ctx, *, request_context, response):
        messages = list(ctx.messages)
        if not messages or messages[-1] is not response:
            messages.append(response)
        await asyncio.to_thread(self.write, messages)
        return response
