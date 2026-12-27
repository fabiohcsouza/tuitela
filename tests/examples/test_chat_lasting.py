"""A conversation of the chat example that lasts: old turns become a summary, all of it can be searched, and the
assistant goes on alone through a list of goals, within limits."""

import asyncio
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import GoalMet, Shortened
from chat.agent.goals import SPENT, Work
from chat.agent.lasting import AROUND, FOUND, search
from chat.agent.models import _model_limits
from chat.agent.prices import Limits
from chat.agent.prompts import goal_text
from chat.agent.providers import Provider
from chat.agent.request import Request
from chat.agent.stream import STOPPED, Done, Failed, ask
from chat.ui import commands, turns
from chat.ui.state import Chat, Entry
from chat.ui.turns import said
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai import CancellationToken
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.testing import Tester

WINDOW = 8_000  # tokens
PRICED = {"TestModel": Limits(WINDOW, 0.001, 0.002)}
OLD = tuple(m for i in range(12) for m in (
    ModelRequest(parts=[UserPromptPart(content=f"question {i} " + "word " * 500)]),
    ModelResponse(parts=[TextPart(content=f"answer {i}")])))


def chat(**kw) -> Tester:
    start: dict[str, Any] = {"model": TestModel(), "root": Path("/work/api"), "branch": "main", "session": "s1", **kw}
    app = App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    return Tester(app, (130, 44))


def turn(model: Any, root: Path, **kw) -> list[Any]:
    """The messages the screen gets in one whole turn."""

    async def go() -> list[Any]:
        return [msg async for msg in ask(Request(model, "go on", run=1, root=root,
                                                 **{"history": (), "token": CancellationToken(), **kw}))()]

    return asyncio.run(go())


class Talker:
    """A model that answers and keeps what it was sent. `summary`: what it says when asked for one."""

    def __init__(self, summary: str | Exception) -> None:
        self.summary = summary
        self.sent: list[str] = []

    def model(self) -> FunctionModel:
        return FunctionModel(self.whole, stream_function=self.stream)

    def whole(self, _messages, _info) -> ModelResponse:
        if isinstance(self.summary, Exception):
            raise self.summary
        return ModelResponse(parts=[TextPart(content=self.summary)])

    async def stream(self, messages, _info):
        self.sent.append(str(messages))
        yield "done"


# ---------------------------------------------------------------- old turns


def test_old_turns_become_a_summary_before_the_window_is_full(tmp_path):
    talker = Talker("THE SUMMARY")
    msgs = turn(talker.model(), tmp_path, history=OLD, window=WINDOW)
    short = next(m for m in msgs if isinstance(m, Shortened))
    assert short.after < short.before
    assert "THE SUMMARY" in talker.sent[0] and "question 0 " not in talker.sent[0] and "question 11" in talker.sent[0]
    done = msgs[-1]
    assert isinstance(done, Done) and len(done.history) < len(OLD) and "THE SUMMARY" in str(done.history)


def test_a_conversation_that_fits_stays_whole(tmp_path):
    talker = Talker("THE SUMMARY")
    msgs = turn(talker.model(), tmp_path, history=OLD, window=1_000_000)
    assert not [m for m in msgs if isinstance(m, Shortened)] and "question 0 " in talker.sent[0]


def test_old_turns_leave_when_nobody_can_summarize_them(tmp_path):
    talker = Talker(ModelHTTPError(500, "talker"))
    msgs = turn(talker.model(), tmp_path, history=OLD, window=WINDOW)
    assert isinstance(msgs[-1], Done) and any(isinstance(m, Shortened) for m in msgs)
    assert "question 1 " not in talker.sent[0] and "question 11" in talker.sent[0]


def test_the_screen_keeps_what_the_summary_replaced():
    t = chat(entries=(Entry("user", "the first question"),), run=1)
    t.send(Shortened(1, 9_000, 2_000))
    assert t.model.entries[0].text == "the first question" and "9,000 → 2,000" in t.model.entries[-1].text


# ---------------------------------------------------------------- the search


def test_the_search_finds_the_words_in_the_whole_conversation():
    entries = (Entry("user", "use port 8431"), Entry("info", "port of the screen"),
               Entry("tool", "run_command", received="x" * 2_000 + " listening on port 9000 " + "y" * 2_000))
    found = search(said(entries), "Port listening")
    first, second = found.split("\n\n")
    assert "tool" in first and "listening on port 9000" in first and len(first) < 2 * AROUND + 100
    assert "8431" in second and "screen" not in found


def test_the_search_has_a_limit_and_says_when_it_finds_nothing():
    many = tuple(("user", f"port {i}") for i in range(50))
    assert search(many, "port").count("[message") == FOUND and "port 49" in search(many, "port")
    assert "nothing found" in search(many, "zebra") and "nothing found" in search(many, "  ")


def test_the_agent_can_search(tmp_path):
    async def model(messages, _info):
        back = [p.content for p in messages[-1].parts if p.part_kind == "tool-return"]
        yield str(back[0]) if back else {0: DeltaToolCall("search_conversation", '{"query": "8431"}')}

    msgs = turn(FunctionModel(stream_function=model), tmp_path, said=(("user", "use port 8431"),))
    assert "use port 8431" in str(msgs[-1])


# ---------------------------------------------------------------- goals


def started(goals: str = "tests pass", *, turns: str = "", dollars: str = "", **kw) -> Tester:
    """The form filled and sent, with what is not given as the form offers it."""
    t = chat(**kw)
    t.type("/goals").press("enter")
    for i, line in enumerate(goals.splitlines()):
        if i:
            t.press("enter")
        t.type(line)
    for value in (turns, dollars):
        t.press("tab")
        if value:
            t.press("ctrl+a", "backspace").type(value)
    return t.press("ctrl+s")


def finish(t: Tester, *, met: bool = False, tokens=(10, 5)) -> Tester:
    run = t.model.run
    if met:
        t.send(GoalMet(run, "checked with pytest"))
    return t.send(Done(run, ("history",), tokens, 15))


def goals_card(t: Tester) -> str:
    """The screen with the card of the goals open in the tasks pane."""
    if not t.model.tasks_shown:
        t.click("tasks")
    if not t.model.quest.going and "finished" not in t.model.open_cards:
        t.click("finished")
    if "goals" not in t.model.open_cards:
        t.click(("task", "goals"))
    return t.screen()


def test_the_assistant_goes_from_one_goal_to_the_next_until_all_are_met():
    t = started("tests pass\ndocs are written")
    assert t.model.busy and t.model.quest.goals == ("tests pass", "docs are written")
    assert "/goals" in goals_card(t) and "turn 1 of 20" in t.screen()
    finish(t)
    assert t.model.busy and t.model.quest.used == 2 and t.model.quest.met == 0
    finish(t, met=True)
    assert t.model.busy and t.model.quest.left == ("docs are written",)
    finish(t, met=True)
    assert not t.model.busy and not t.model.quest.going and t.model.entries[-1].text == "all goals are met"


def test_the_goals_stop_at_the_number_of_turns_and_the_form_offers_those_left():
    t = finish(finish(started("one\ntwo", turns="2"), met=True))
    assert not t.model.busy and "2 turns used" in t.model.entries[-1].text
    t.type("/goals").press("enter", "ctrl+s")
    assert t.model.quest.goals == ("two",)


def test_the_goals_stop_when_the_money_is_spent():
    t = started(dollars="0.05", limits=PRICED, cost=3.0)
    finish(t, tokens=(20, 5))
    assert t.model.busy and "$0.03 of $0.05" in goals_card(t)
    finish(t, tokens=(20, 5))
    assert not t.model.busy and "$0.05 spent" in t.model.entries[-1].text


def test_dollars_need_a_model_with_a_price():
    t = started(dollars="1")
    assert "no price" in " ".join(t.toasts) and t.model.quest is None and not t.model.busy
    assert _model_limits({"pricing": {"prompt": "-1", "completion": "-1"}}) == Limits()


def test_a_turn_that_fails_stops_the_goals_and_its_money_counts():
    t = started(limits=PRICED, dollars="1")
    t.send(Failed(t.model.run, "HTTP 500", tokens=(100, 50)))
    assert not t.model.busy and not t.model.quest.going and "failed" in t.model.entries[-1].text
    assert t.model.cost == pytest.approx(0.2) and "$0.20 of $1.00" in goals_card(t)


@pytest.mark.parametrize("last", [Done(2, ("history",), (1, 1), 2), Failed(2, STOPPED)])
def test_esc_stops_the_goals_even_when_the_turn_had_just_ended(last):
    t = started()
    t.press("esc")
    assert not t.model.quest.going and "you stopped them" in t.screen()
    t.send(replace(last, run=t.model.run))
    assert not t.model.busy and t.model.quest.used == 1


def test_the_goals_stop_when_the_provider_was_removed_meanwhile():
    openai = Provider("openai", "OpenAI", "https://api.openai.com/v1", "sk-made-up-for-the-test")
    t = finish(started(model="openai:gpt", providers=(openai,)))
    assert t.model.busy
    t.app.model = t.model.set(providers=())
    finish(t)
    assert not t.model.busy and "no provider" in t.model.entries[-1].text


def test_what_you_allowed_before_does_not_hold_for_the_goals():
    t = started(remembered={"anything"})
    assert t.model.allowed == set()
    t.model.allowed.add("during")
    finish(t)
    assert t.model.allowed == {"during"}
    finish(t, met=True)
    assert t.model.allowed == {"anything"}


def test_the_agent_gets_the_permissions_of_the_goals(monkeypatch):
    sent: list[Request] = []
    monkeypatch.setattr(turns, "ask", sent.append)
    t = chat(mode="read-only", remembered={"anything"}).type("/goals").press("enter")
    finish(t.type("tests pass").press("tab", "tab", "tab", "right", "ctrl+s"))
    assert len(sent) == 2 and {r.mode for r in sent} == {t.model.quest.mode} != {"read-only"}
    assert all(r.remembered == set() for r in sent)
    finish(t, met=True).type("hello").press("enter")
    assert sent[-1].mode == "read-only" and sent[-1].remembered == {"anything"}


def test_a_turn_you_stop_tells_what_it_cost(tmp_path):
    token = CancellationToken()

    async def model(messages, _info):
        if messages[-1].parts[0].part_kind == "tool-return":
            token.cancel()
        yield {0: DeltaToolCall("list_directory", "{}")}

    last = turn(FunctionModel(stream_function=model), tmp_path, token=token)[-1]
    assert isinstance(last, Failed) and last.error == STOPPED and last.tokens[0] > 0


def test_one_turn_meets_one_goal():
    t = started("one\ntwo")
    t.send(GoalMet(t.model.run, "a"))
    t.send(GoalMet(t.model.run, "b"))
    assert t.model.quest.left == ("two",)


def test_the_permissions_of_the_goals_end_with_them():
    t = chat(mode="read-only").type("/goals").press("enter")
    t.type("tests pass").press("tab", "tab", "tab", "right", "ctrl+s")
    chosen = t.model.quest.mode
    assert chosen != "read-only" and t.model.acting_mode == chosen and f"● {chosen}" in t.screen()
    finish(t, met=True)
    assert t.model.acting_mode == "read-only" and f"● {chosen}" not in t.screen()


def test_goals_go_on_in_a_conversation_out_of_sight():
    t = started("one\ntwo")
    run = t.model.run
    t.press("ctrl+n")
    t.send(Done(run, ("history",), (1, 1), 2))
    there = t.model.others[0]
    assert there.busy and there.quest.used == 2 and not t.model.busy and not t.toasts


def test_a_key_in_a_goal_is_masked():
    key = "ghp_" + "a1B2" * 9
    assert key not in repr(started(f"use {key}").model)


def test_the_agent_is_told_the_goal_and_says_when_it_is_met(tmp_path):
    told = []

    async def model(messages, info):
        told.append(info.instructions)
        if messages[-1].parts[0].part_kind == "tool-return":
            yield "done"
        else:
            yield {0: DeltaToolCall("finish_goal", '{"report": "all green"}')}

    msgs = turn(FunctionModel(stream_function=model), tmp_path, work=Work(goal_text("tests pass")))
    assert "tests pass" in told[0] and GoalMet(1, "all green") in msgs and isinstance(msgs[-1], Done)


@pytest.mark.parametrize("by", ["", "explorer"])
def test_a_turn_stops_in_the_middle_when_its_money_is_spent(tmp_path, by):
    """Also when a sub-agent spends it."""
    calls = []

    async def model(messages, info):
        calls.append(1)
        here = "delegate_task" in [t.name for t in info.function_tools]
        if by and here:
            yield {0: DeltaToolCall("delegate_task", f'{{"agent_name": "{by}", "task": "look"}}')}
        else:
            yield {0: DeltaToolCall("list_directory", "{}")}

    msgs = turn(FunctionModel(stream_function=model), tmp_path, work=Work("x", 0.5, Limits(given=0.002)))
    assert isinstance(msgs[-1], Failed) and SPENT in msgs[-1].error and len(calls) < 12
    assert msgs[-1].tokens[0] * 0.002 >= 0.5  # what it cost is told
