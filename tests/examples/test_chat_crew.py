"""The chat example: each conversation has its model, and so has each sub-agent."""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import Bridge
from chat.agent.config import MODELS
from chat.agent.crew import MENU_SIZE, crew, named, newest
from chat.agent.prices import Limits, turn_cost
from chat.agent.providers import PRESETS
from chat.agent.store import SessionLoaded
from chat.agent.stream import Done, ToolCall
from chat.agent.tasks import TaskAssigned
from chat.ui import commands
from chat.ui.chats import new_talk, switch
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.testing import Tester

HAIKU, SONNET, OPUS = (name for name, _ in MODELS[:3])
ROUTER = (PRESETS["openrouter"],)


def chat_app(tmp_path, **kw) -> App:
    root = tmp_path / "api"
    root.mkdir(exist_ok=True)
    start = {"model": HAIKU, "providers": ROUTER, "root": root, "session": "s1", **kw}
    return App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)


def chat(tmp_path, **kw) -> Tester:
    return Tester(chat_app(tmp_path, **kw), (150, 40))


# ---------------------------------------------------------------- each conversation has its own


def test_changing_the_model_of_a_chat_leaves_the_others_as_they_are(tmp_path):
    t = chat(tmp_path)
    m = new_talk(t.model, t.model.root)
    m = commands.use_model(m, OPUS)[0]
    assert m.model == OPUS and switch(m, 1).model == HAIKU


def test_a_resumed_conversation_has_its_model_its_thinking_and_its_subagents(tmp_path):
    t = chat(tmp_path)
    t.send(SessionLoaded("s9", OPUS, [], (), setup={"effort": "high", "crew": {"worker": SONNET}}))
    assert (t.model.model, t.model.effort, t.model.crew) == (OPUS, "high", (("worker", SONNET),))


def test_a_resumed_conversation_whose_provider_is_gone_keeps_the_current_model(tmp_path):
    t = chat(tmp_path)
    t.send(SessionLoaded("s9", "anthropic:claude-opus-5-6", [], (), setup={"effort": "enormous", "crew": 3}))
    assert (t.model.model, t.model.effort, t.model.crew) == (HAIKU, "low", ())


# ---------------------------------------------------------------- the menu of the sub-agents


def test_the_name_in_the_conversation_brings_the_model_to_the_menu():
    models = tuple((f"maker/thing-{n}", "") for n in range(300)) + (("google/gemini-3-pro", ""),)
    assert "google/gemini-3-pro" in dict(crew(models, ROUTER, {}, (), "open a sub-agent with gemini").menu)
    menu = crew(models, ROUTER, {}, (), "").menu
    assert "google/gemini-3-pro" not in dict(menu) and {HAIKU, OPUS} <= set(dict(menu)) and len(menu) <= MENU_SIZE


def test_the_best_match_of_a_name_comes_first():
    names = ["a/claude-opus-4.8", "a/claude-opus-5.6", "a/claude-haiku-5.5", "b/gpt-5"]
    assert named(names, "use opus please") == ["a/claude-opus-5.6", "a/claude-opus-4.8"]
    assert named(names, "claude opus 4.8")[0] == "a/claude-opus-4.8"
    assert named(names, "5 files") == []


def test_only_the_newest_of_each_family_is_offered():
    assert newest(["x:claude-opus-4-8", "x:claude-opus-5-6", "x:claude-haiku-4-5-20251001"]) == [
        "x:claude-opus-5-6", "x:claude-haiku-4-5-20251001"]


def test_the_menu_tells_the_price_and_leaves_out_what_no_provider_answers_for():
    menu = dict(crew((("openai:gpt-5", ""),), ROUTER, {HAIKU: Limits(given=1e-6, answered=5e-6)}, (), "gpt").menu)
    assert "openai:gpt-5" not in menu and menu[HAIKU] == "$1 in, $5 out per million tokens"


# ---------------------------------------------------------------- what it costs


def test_what_another_model_used_has_its_own_price():
    cheap, dear = Limits(given=1.0, answered=1.0), Limits(given=10.0, answered=10.0)
    assert turn_cost((10, 10), cheap, (("dear", (4, 1, 0, 0)),), {"dear": dear}) == 15 + 50
    assert turn_cost((10, 10), cheap, (("new", (4, 1, 0, 0)),), {"new": Limits(200_000)}) == 20  # no known price


def test_only_the_models_of_the_menu_are_counted_apart():
    bridge, other = Bridge(1), TestModel()
    bridge.models = {"x": other}
    for model in (other, other, TestModel()):
        bridge.count(model, (1, 2, 0, 0))
    assert bridge.apart == (("x", (2, 4, 0, 0)),)


def test_the_cost_of_a_turn_adds_each_model_at_its_price(tmp_path):
    t = chat(tmp_path, limits={HAIKU: Limits(given=1.0, answered=1.0), OPUS: Limits(given=2.0, answered=2.0)})
    t.send(Done(t.model.run, (), (3, 0), apart=((OPUS, (1, 0, 0, 0)),)))
    assert t.model.cost == 4


# ---------------------------------------------------------------- on the screen


def test_a_model_picked_for_a_subagent_stays_with_the_conversation(tmp_path):
    t = chat(tmp_path)
    t.type("/agents").press("enter", "/").type("worker").press("enter", "shift+tab", "enter")
    t.type("model").press("enter").type("opus").press("enter")
    assert t.model.crew == (("worker", OPUS),)
    assert new_talk(t.model, t.model.root).crew == t.model.crew
    t.press("enter").type("model").press("enter").type("assistant chooses").press("enter")  # still on the same row
    assert t.model.crew == ()


@pytest.mark.parametrize(("args", "crew_", "shown"), [
    ({"model": OPUS}, (), OPUS), ({"model": None}, (), HAIKU), ({}, (("worker", SONNET),), SONNET)])
def test_its_card_says_which_model_a_subagent_uses(tmp_path, args, crew_, shown):
    t = chat(tmp_path, crew=crew_)
    run = t.model.run
    t.batch(ToolCall(run, "delegate_task", json.dumps({"agent_name": "worker", "task": "fix it", **args}), "c0"),
            TaskAssigned(run, "t1", "worker", "fix it"))
    screen = t.click("tasks").click(("task", "t1")).screen()
    assert t.model.tasks[0].model == shown and shown.split("/")[-1] in screen


# ---------------------------------------------------------------- through the harness


def test_the_agent_runs_a_subagent_on_the_model_it_picked(tmp_path, monkeypatch):
    async def helper(_messages, _info):
        yield "THE REPORT OF OPUS"

    async def main(messages, info):
        if any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield "Opus says so"
            return
        tool = next(tool for tool in info.function_tools if tool.name == "delegate_task")
        assert OPUS in json.dumps(tool.parameters_json_schema)
        args = {"agent_name": "explorer", "task": "SUBTASK", "model": OPUS}
        yield {0: DeltaToolCall("delegate_task", json.dumps(args), tool_call_id="c0")}

    models = {OPUS: FunctionModel(stream_function=helper)}
    monkeypatch.setattr("chat.agent.build.resolve_model", lambda name, _: models.setdefault(name, TestModel()))
    app = chat_app(tmp_path, model=FunctionModel(stream_function=main), limits={OPUS: Limits(given=1.0)})

    async def pilot(p):
        """The answer ends at once: its last text is on the screen before `Done`, so the end is waited for too."""
        await p.type("go")
        await p.press("enter")
        await p.wait_for("Opus says", timeout=20.0)
        while not p.app.base_model().idle:
            await p.pause(0.02)

    app.run(autopilot=pilot, headless=True)
    task = app.model.tasks[0]
    assert (task.state, task.model) == ("done", OPUS) and "OPUS" in task.output and app.model.cost > 0
