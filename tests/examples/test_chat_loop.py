"""/loop of the chat example: how it reads what you type, when it runs again, and what ends it."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent.bridge import LoopSaid
from chat.agent.goals import Work
from chat.agent.loop import span, split_prompt, told
from chat.agent.mail import MailWaiting
from chat.agent.stream import STOPPED, Done, Failed
from chat.ui.commands import exit_question
from chat.ui.loop import TURNS, look_at_loops
from chat.ui.state import WORKING, Talk
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel
from test_chat_lasting import PRICED, chat, turn


@pytest.mark.parametrize(("text", "every", "prompt"), [
    ("5m look at the tests", 300, "look at the tests"),
    ("look at the tests every 20m", 1200, "look at the tests"),
    ("look at the tests every 5 minutes", 300, "look at the tests"),
    ("look at the tests every hour", 3600, "look at the tests"),
    ("look at the tests", 0, "look at the tests"),
    ("look at every PR", 0, "look at every PR"),
    ("30s look", 60, "look"),  # a minute is the least
    ("5m", 300, ""),
    ("every 5m", 300, ""),
    ("5mb of logs to read", 0, "5mb of logs to read"),
])
def test_the_interval_comes_first_or_last_or_not_at_all(text, every, prompt):
    assert split_prompt(text) == (every, prompt)


def test_a_span_reads_as_you_would_type_it():
    assert [span(s) for s in (60, 5400, 86400)] == ["1m", "1h 30m", "1d"]


def looping(text: str = "5m look at the tests", **kw):
    return chat(**kw).type(f"/loop {text}").press("enter")


def over(t, tokens=(10, 5)):
    return t.send(Done(t.model.run, ("history",), tokens, 15))


def time_comes(t):
    """Its next turn is due, and the clock ticks."""
    t.app.model = t.model.set(loop=t.model.loop.set(due=0.0))
    return t.tick()


def test_it_runs_now_and_again_when_its_time_comes():
    t = looping()
    assert t.model.busy and [e.text for e in t.model.entries if e.role == "user"] == ["look at the tests"]
    over(t)
    assert not t.model.busy and t.model.loop.used == 1 and "again at" in t.model.entries[-1].text
    t.tick()
    assert not t.model.busy  # not yet
    time_comes(t)
    assert t.model.busy and t.model.loop.used == 2
    assert t.model.history == ("history",)  # it goes on in the same conversation


def test_your_own_message_goes_between_two_runs():
    t = over(looping())
    due = t.model.loop.due
    t.type("and the docs?").press("enter")
    time_comes(t)
    assert t.model.loop.used == 1  # it waits for your answer
    t.app.model = t.model.set(loop=t.model.loop.set(due=due))
    over(t)
    assert t.model.loop.due == due and not t.model.busy
    t.type("again").press("enter", "esc")
    t.send(Failed(t.model.run, STOPPED))
    assert t.model.loop is not None  # you stopped your turn, not the loop


def test_without_an_interval_the_assistant_chooses_when_or_ends_it():
    t = looping("look at the tests")
    t.send(LoopSaid(t.model.run, 600.0, "the build takes ten minutes"))
    over(t)
    assert "ten minutes" in t.model.entries[-1].text
    time_comes(t)
    over(t)  # it said nothing this time
    assert t.model.loop is None and "loop ended" in t.model.entries[-1].text


def test_the_assistant_ends_a_loop_with_an_interval():
    t = looping()
    t.send(LoopSaid(t.model.run, None, "all green"))
    over(t)
    assert t.model.loop is None and t.model.entries[-1].text == "loop ended: all green"


@pytest.mark.parametrize("how", ["esc", "failed", "stop", "panel", "clear"])
def test_what_ends_it(how):
    t = looping()
    if how == "esc":
        t.press("esc")
    elif how == "failed":
        t.send(Failed(t.model.run, "no network"))
    else:
        over(t)
        assert t.model.status == WORKING
        if how == "stop":
            t.type("/loop stop").press("enter")
        elif how == "panel":
            t.click("tasks").click(("stop", "loop"))
        else:
            t.type("/clear").press("enter").type("y")
    assert t.model.loop is None


def test_it_stops_at_its_limits():
    t = looping()
    t.app.model = t.model.set(loop=t.model.loop.set(used=TURNS))
    assert over(t).model.loop is None
    t = looping(limits=PRICED)
    assert "$1.00" in t.model.entries[0].text
    over(t, (400, 100))
    spent = t.model.loop.spent
    assert spent == pytest.approx(0.6)
    t.type("mine").press("enter")
    over(t, (400, 100))
    assert t.model.loop.spent == spent  # what you ask is not on its account
    time_comes(t)
    over(t, (400, 100))
    assert t.model.loop is None and "$1.00 spent" in t.model.entries[-1].text


def test_it_goes_on_in_a_conversation_out_of_sight():
    t = over(looping(others=(Talk(number=2, root=Path("/work/api")),)))
    t.press("alt+down")
    assert t.model.number == 2
    first = t.model.others[0]
    t.app.model = t.model.set(others=(first.set(loop=first.loop.set(due=0.0)),))
    t.tick()
    assert t.model.number == 2 and not t.model.busy and t.model.others[0].busy
    over_there = t.model.others[0].run
    t.send(Done(over_there, (), (1, 1), 2))
    assert t.model.others[0].loop.used == 2 and not t.model.others[0].busy


def test_leaving_says_that_a_loop_ends():
    t = over(looping())
    assert "1 loop will end" in exit_question(t.model)
    t.type("/close").press("enter")
    assert "Its loop ends" in t.screen()


def test_stopping_the_loop_stops_its_turn():
    t = looping()
    token = t.model.token
    t.type("/loop stop").press("enter")
    assert token.cancelled and t.model.loop is None


def test_a_turn_that_began_behind_the_question_does_not_bring_back_what_you_clear():
    t = over(looping())
    t.app.model = t.model.set(loop=t.model.loop.set(due=0.0))
    t.type("/clear").press("enter")
    t.tick()
    token, run = t.model.token, t.model.run
    assert t.model.busy
    t.type("y")
    t.send(Done(run, ("history",), (1, 1), 2))
    assert token.cancelled and not t.model.busy and t.model.history == () and not t.model.entries


def test_the_messages_of_other_chats_wait_until_it_ends():
    t = over(looping())
    t.send(MailWaiting(t.model.number))
    assert not t.model.busy
    t.type("/loop stop").press("enter")
    t.send(MailWaiting(t.model.number))
    assert t.model.busy


def test_it_ends_when_the_money_can_no_longer_be_counted():
    t = over(looping(limits=PRICED))
    t.app.model = t.model.set(limits={})
    assert time_comes(t).model.loop is None and not t.model.busy


def test_what_is_not_a_loop_says_how_to_write_one():
    assert "every 5 minutes" in looping("5m").model.entries[-1].text
    assert looping("5m /tidy").model.entries[-1].role == "error"
    t = chat().type("/loop").press("enter")
    t.type("5m look").press("enter")  # without a prompt, a field asks for it
    assert t.model.loop.every == 300


def test_a_key_in_it_is_masked():
    assert "a1a1a1" not in repr(looping("5m use sk-or-v1-" + "a1" * 32).model)


def test_the_provider_can_leave_meanwhile():
    t = over(looping())
    t.app.model = t.model.set(model="openrouter:gone", loop=t.model.loop.set(due=0.0))
    m, _ = look_at_loops(t.model)
    assert m.loop is None and not m.busy


@pytest.mark.parametrize(("every", "tool", "args", "wait"), [
    (0, "next_run", '{"minutes": 500, "reason": "slow"}', 3600.0), (300, "end_loop", '{"reason": "done"}', None)])
def test_the_agent_says_when_it_goes_again(tmp_path, every, tool, args, wait):
    names = set()

    async def model(messages, info):
        names.update(t.name for t in info.function_tools)
        if isinstance(messages[-1].parts[-1], ToolReturnPart):
            yield "done"
        else:
            yield {0: DeltaToolCall(tool, args, tool_call_id="c1")}

    msgs = turn(FunctionModel(stream_function=model), tmp_path, work=Work(told(every), loop=every))
    assert [m.wait for m in msgs if isinstance(m, LoopSaid)] == [wait]
    assert len(names & {"next_run", "end_loop", "finish_goal"}) == 1


def test_a_plain_turn_has_no_such_tool(tmp_path):
    msgs = turn(TestModel(call_tools=[]), tmp_path)
    assert not any(isinstance(m, LoopSaid) for m in msgs)
