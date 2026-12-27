"""A reminder of the app, or a task that goes on by itself, answers no request of permission and changes no mode."""

import asyncio
import json

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent.bridge import NO, Ask
from chat.agent.config import Gate, TaskLimits
from chat.agent.home import LookAtTasks
from chat.agent.nudge import CLOSING
from chat.agent.request import Request
from chat.agent.stream import Done, WentOn, ask
from pydantic_ai import CancellationToken
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

PLAN = ("write_plan", {"items": [{"content": "write it"}, {"content": "tell"}]})
WRITE = ("write_file", {"path": "made.txt", "content": "x"})


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.mark.parametrize("requests", [2, 100])  # one goes on by itself; the other is reminded of its open steps
def test_each_write_still_waits_for_you_and_the_mode_stays(tmp_path, requests):
    steps = (PLAN, WRITE, WRITE)

    async def model(messages, info):
        n = sum(isinstance(p, ToolReturnPart) for m in messages for p in m.parts)
        if (info.model_settings or {}).get("tool_choice") == "none":
            yield "stopped here"
        elif n < len(steps):
            tool, args = steps[n]
            yield {0: DeltaToolCall(tool, json.dumps(args), tool_call_id=f"c{n}")}
        else:
            yield "done"

    gate = Gate("read-only")
    req = Request(FunctionModel(stream_function=model), "go", (), 1, CancellationToken(), root=tmp_path, gate=gate,
                  limits=TaskLimits(requests=requests))

    async def run() -> list:
        said = []
        async for msg in ask(req)():
            if isinstance(msg, Ask):
                msg.future.set_result(NO)
            elif isinstance(msg, LookAtTasks):  # as the screen says that nothing runs in the background
                msg.future.set_result(False)
            said.append(msg)
        return said

    said = asyncio.run(run())
    assert isinstance(said[-1], Done) and sum(isinstance(m, Ask) for m in said) == 2
    assert gate.mode == "read-only" and not (tmp_path / "made.txt").exists()
    assert any(isinstance(m, WentOn) for m in said) if requests == 2 else CLOSING in repr(said[-1].history)
