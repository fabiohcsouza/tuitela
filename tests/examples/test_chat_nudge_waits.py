"""When an answer with open steps is not reminded: Home waiting for a chat, and a task that may spend no more."""

import asyncio
import json

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent.config import TaskLimits
from chat.agent.home import LookAtTasks, home_dir
from chat.agent.nudge import CLOSING
from chat.agent.request import Request
from chat.agent.store import HOME_SESSION
from chat.agent.stream import Done, ask
from chat.ui.home import look_at_tasks
from chat.ui.state import Chat
from pydantic_ai import CancellationToken
from pydantic_ai.messages import ModelResponse, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

TWO = {"items": [{"content": "ask a chat"}, {"content": "tell the user"}]}


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


async def plans(messages, info):
    if (info.model_settings or {}).get("tool_choice") == "none":
        yield "stopped here"
    elif any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
        yield "done"
    else:
        yield {0: DeltaToolCall("write_plan", json.dumps(TWO), tool_call_id="c0")}


def turn(root, *, waiting: bool = False, **kw) -> list:
    req = Request(FunctionModel(stream_function=plans), "go", (), 1, CancellationToken(), root=root, **kw)

    async def run() -> list:
        said = []
        async for msg in ask(req)():
            if isinstance(msg, LookAtTasks):
                msg.future.set_result(waiting)
            said.append(msg)
        return said

    return asyncio.run(run())


@pytest.mark.parametrize("waiting", [True, False])
def test_home_waiting_for_a_chat_is_not_reminded(tmp_path, waiting):
    home_dir().mkdir(parents=True)
    done = turn(home_dir(), waiting=waiting, session=HOME_SESSION, projects=(tmp_path,))[-1]
    assert isinstance(done, Done) and (CLOSING in repr(done.history)) is not waiting


def test_home_waits_while_a_chat_it_opened_owes_its_answer():
    async def heard(owes: bool, handed: tuple) -> bool:
        future = asyncio.get_running_loop().create_future()
        there = Chat(session="s1", owes=owes)
        look_at_tasks(Chat(others=(there.talks[0],), handed=handed), LookAtTasks(0, future, True))
        return future.result()

    assert asyncio.run(heard(True, (("s1", "task"),)))
    assert not asyncio.run(heard(False, (("s1", "task"),)))
    assert not asyncio.run(heard(True, ()))  # a chat it did not open


def test_no_reminder_once_the_task_may_spend_no_more_and_the_answer_stays(tmp_path):
    whole = turn(tmp_path)[-1]
    answers = [m for m in whole.history if isinstance(m, ModelResponse)]
    assert CLOSING in repr(whole.history)
    spent = sum(m.usage.input_tokens + m.usage.output_tokens for m in answers[:2])
    done = turn(tmp_path, limits=TaskLimits(tokens=spent))[-1]
    assert isinstance(done, Done) and CLOSING not in repr(done.history)


def test_no_reminder_on_the_answer_a_stretch_was_made_to_give(tmp_path):
    said = turn(tmp_path, limits=TaskLimits(requests=2))
    first = next(m for m in said if type(m).__name__ == "WentOn")
    assert first and repr(said[-1].history).count("stopped here") == 1
