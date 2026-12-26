"""What stops a turn of the chat example, and what does not."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import NO, Bridge
from chat.agent.config import LIMIT, TaskLimits
from chat.agent.errors import SAME_FAILURES
from chat.agent.request import Request
from chat.agent.store import how_it_ended, save_session
from chat.agent.stream import Done, Failed, WentOn, ask
from chat.ui.report import how_it_goes
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai import CancellationToken
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from tuitela import App, AppKeys
from tuitela.testing import Tester


def call(name: str, **args) -> dict:
    return {0: DeltaToolCall(name, json.dumps(args))}


def results(messages: list) -> list:
    return [p for m in messages for p in m.parts if p.part_kind in ("tool-return", "retry-prompt")]


def turn(model, root: Path, *, mode: str = "full", history: tuple = (), **limits) -> list:
    """All the messages of one turn of the app."""

    async def run() -> list:
        req = Request(FunctionModel(stream_function=model), "go", history, 1, CancellationToken(), mode=mode, root=root,
                      limits=TaskLimits(**limits))
        return [msg async for msg in ask(req)()]

    return asyncio.run(run())


def worker(until: int, seen: list):
    """Reads another file each request until it did `until`; answers at once when it has no tools."""

    async def model(messages, info):
        seen.append(len(seen))
        if (info.model_settings or {}).get("tool_choice") == "none":
            yield "stopped here"
        elif len(results(messages)) < until:
            yield call("file_info", path=f"f{len(results(messages))}")
        else:
            yield "all done"

    return model


def test_a_task_longer_than_one_stretch_goes_on_alone_to_its_end(tmp_path):
    seen: list = []
    said = turn(worker(7, seen), tmp_path, requests=3)
    assert isinstance(said[-1], Done) and "all done" in str(said[-1].history)
    assert sum(isinstance(m, WentOn) for m in said) >= 2 and len(seen) > 7


def test_the_default_is_past_the_fifty_requests_of_the_library(tmp_path):
    said = turn(worker(60, []), tmp_path)
    assert isinstance(said[-1], Done) and not any(isinstance(m, WentOn) for m in said)


def test_what_it_may_spend_stops_it_with_all_it_did(tmp_path):
    said = turn(worker(100, []), tmp_path, tokens=1000)
    stopped = said[-1]
    assert isinstance(stopped, Failed) and stopped.limit and stopped.error.startswith(LIMIT)
    assert len(results(stopped.history)) > 3
    again = turn(worker(0, []), tmp_path, history=stopped.history)
    assert isinstance(again[-1], Done)


def test_a_sub_agent_does_not_take_the_requests_of_the_assistant(tmp_path):
    child: list = []

    async def model(messages, info):
        if "delegate_task" not in [t.name for t in info.function_tools]:
            child.append(1)
            yield call("file_info", path=f"c{len(child)}") if len(child) < 8 else "found"
        elif results(messages):
            yield "all done"
        else:
            yield call("delegate_task", agent_name="explorer", task="go")

    assert isinstance(turn(model, tmp_path, requests=3)[-1], Done) and len(child) == 8


def test_an_agent_that_repeats_itself_does_not_go_on_alone(tmp_path):
    async def model(messages, info):
        if (info.model_settings or {}).get("tool_choice") == "none":
            yield "stopped here"
        else:
            yield call("file_info", path="same")

    stopped = turn(model, tmp_path, requests=8)[-1]
    assert isinstance(stopped, Failed) and stopped.limit and "repeating" in stopped.error


def answering(*steps: dict, seen: list):
    async def model(messages, info):
        seen[:] = results(messages)
        yield steps[len(seen)] if len(seen) < len(steps) else "all done"

    return model


def test_write_file_makes_the_folder_it_misses(tmp_path):
    seen: list = []
    said = turn(answering(call("write_file", path="a/b/c.txt", content="x"), seen=seen), tmp_path)
    assert isinstance(said[-1], Done) and (tmp_path / "a" / "b" / "c.txt").read_text() == "x"


def test_a_failing_tool_says_why_and_the_turn_goes_on(tmp_path):
    seen: list = []
    steps = [call("write_file", path=f"../no{i}", content="x") for i in range(4)] + [call("write_file", bad=1)]
    said = turn(answering(*steps, seen=seen), tmp_path)
    assert isinstance(said[-1], Done) and len(seen) == 5 and "no3" in str(seen[3].content)


def test_the_same_failure_again_and_again_ends_the_turn_and_keeps_it(tmp_path):
    seen: list = []
    steps = [call("write_file", path="../out", content="x")] * (SAME_FAILURES + 1)
    stopped = turn(answering(*steps, seen=seen), tmp_path)[-1]
    assert isinstance(stopped, Failed) and "failed the same way" in stopped.error and not stopped.limit
    assert len(results(stopped.history)) >= SAME_FAILURES - 1
    assert isinstance(turn(worker(0, []), tmp_path, history=stopped.history)[-1], Done)


def test_a_sub_agent_that_fails_gives_the_reason_back(tmp_path):
    async def model(messages, info):
        if "delegate_task" not in [t.name for t in info.function_tools]:
            yield call("write_file", path="../out", content="x")
        elif results(messages):
            yield "all done"
        else:
            yield call("delegate_task", agent_name="explorer", task="go")

    said = turn(model, tmp_path)
    assert isinstance(said[-1], Done) and "explorer" in str(results(said[-1].history)[0].content)


def test_a_refusal_stays_a_refusal(tmp_path, monkeypatch):
    asked = []

    async def refuse(_bridge, **fields):
        asked.append(fields)
        return NO if NO in fields["options"] else fields["options"][-1]

    monkeypatch.setattr(Bridge, "_ask", refuse)
    seen: list = []
    said = turn(answering(call("write_file", path="a/b.txt", content="x"), seen=seen), tmp_path, mode="read-only")
    assert isinstance(said[-1], Done) and len(asked) == 1 and not (tmp_path / "a").exists()


def test_the_screen_offers_to_go_on_and_home_reads_that_it_did_not_finish(tmp_path):
    error = f"{LIMIT} of $5.00 for one task"
    model = FunctionModel(stream_function=worker(0, []))
    app = App(Chat(model=model, root=tmp_path, busy=True), update, view, keys=AppKeys(quit=("ctrl+c",)))
    t = Tester(app, (100, 30))
    t.send(Failed(t.model.run, error, ("kept",), limit=True))
    assert t.model.limited and "Continue (alt+k)" in t.screen()
    assert how_it_goes(t.model).startswith(f"not finished, it {LIMIT}")
    t.press("alt+k")
    assert t.model.busy and not t.model.limited
    assert [e.text for e in t.model.entries if e.role == "user"] == ["Continue"]
    entry = {"role": "error", "text": error}
    save_session("s1", "m", [entry], ())()
    assert "not finished" in how_it_ended("s1")
