"""The chats that were open come back with the app, and the turns it cut go on."""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import home as home_module
from chat.agent import store
from chat.agent.checkpoint import Checkpoint
from chat.agent.home import HOME, load_home
from chat.agent.mailbox import Mailbox
from chat.agent.resume import INTERRUPTED, OpenSeen, Shelf, load_open, run_path, see_open
from chat.ui import closing
from chat.ui.chats import autosave, switch
from chat.ui.home import home_talk
from chat.ui.state import GOING, WAITS, Chat, Entry, Prefs
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.testing import Tester

WIDE = (150, 40)
SOON = 20.0


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(closing, "CLOSED_BY", ())  # the signals stay as pytest has them
    (tmp_path / "api").mkdir()


def chat_app(shelf: Shelf, *, home: bool = False, model=None, prefs: Prefs | None = None, session: str = "s1",
             reads: bool = False) -> App:
    model = model or TestModel()
    root = Path(os.environ["XDG_STATE_HOME"]).parent / "api"
    others = (home_talk(model),) if home else ()
    entries = (Entry("info", "first"),) if session == "s1" else ()
    start = Chat(model=model, root=root, session=session, shelf=shelf, others=others, prefs=prefs or Prefs(),
                 entries=entries)
    init = [*([load_home] if home else []), *([load_open(shelf)] if reads else [])]  # `reads`: as the app opens
    return App(start, update, view, init=init, keys=AppKeys(quit=("ctrl+c",)))


def closed(shelf: Shelf) -> None:
    """The window goes away: its locks are let go, and nothing else is written."""
    for file in (*shelf.locks.values(), *home_module._claimed):
        file.close()
    home_module._claimed.clear()


def reopened(**kw) -> tuple[Tester, Shelf]:
    shelf = Shelf()
    kw.setdefault("session", "new")
    t = Tester(chat_app(shelf, **kw), WIDE)
    return t.send(load_open(shelf)()), shelf


def talk(m: Chat, session: str):
    return next(t for t in m.talks if t.session == session)


def kept_of(queued: tuple) -> list:
    """All but the numbers, which start again."""
    return [(q.shown, q.full, q.read, q.received, q.pasted) for q in queued]


def kept(there) -> list:
    return kept_of(there.queued)


def left_in_a_tool(mode: str = "auto", turn_mode: str = "auto") -> None:
    """A chat that died with a command asked for and no result of it."""
    shelf = Shelf()
    store.save_session("s1", "m", [{"role": "user", "text": "deploy"}], (), root="/")()
    root = str(Path(os.environ["XDG_STATE_HOME"]).parent / "api")
    shelf.keep("s1", {"number": 1, "root": root, "mode": mode, "busy": True, "owes": True})
    call = ToolCallPart("run_command", {"command": "deploy"}, "c1")
    Checkpoint("s1", mode=turn_mode).write((ModelRequest([UserPromptPart("deploy")]), ModelResponse([call])))
    closed(shelf)


def test_an_open_chat_comes_back_and_a_closed_one_does_not():
    shelf = Shelf()
    t = Tester(chat_app(shelf), WIDE, cmds=True).type("/rename kept").press("enter", "ctrl+n")
    other = t.model.session
    t.type("/rename gone").press("enter").type("/close").press("enter")
    closed(shelf)
    back, _ = reopened()
    assert [x.session for x in back.model.talks] == ["s1"] and back.model.talks[0].title == "kept"
    assert other != "s1"


def test_two_windows_never_have_the_same_chat():
    shelf = Shelf()
    Tester(chat_app(shelf), WIDE).type("/rename mine").press("enter")
    second, _ = reopened()
    assert [x.session for x in second.model.talks] == ["new"]


def test_a_turn_cut_in_a_tool_goes_on_without_running_it_again():
    left_in_a_tool()
    t, _ = reopened()
    there = talk(t.model, "s1")
    assert there.paused == GOING and there.mode == "auto" and not there.careful and there.owes
    result = there.history[-1].parts[0]
    assert isinstance(result, ToolReturnPart) and result.content == INTERRUPTED and result.tool_call_id == "c1"
    assert not there.busy  # they start one at a time
    t.tick()
    assert talk(t.model, "s1").busy


def test_a_turn_that_had_other_permissions_goes_on_asking():
    left_in_a_tool(mode="auto", turn_mode="read-only")
    t, _ = reopened()
    assert talk(t.model, "s1").careful


def test_a_turn_a_message_started_comes_back_read_only():
    left_in_a_tool()
    Checkpoint("s1", guest=True, mode="auto").write((ModelRequest([UserPromptPart("from Home")]),))
    t, _ = reopened()
    t.tick()
    there = talk(t.model, "s1")
    assert there.busy and there.turn_mode == "read-only" and there.mode == "auto"


@pytest.mark.parametrize("resume", ["ask", "off"])
def test_with_the_setting_it_waits(resume):
    left_in_a_tool()
    t, _ = reopened(prefs=Prefs(resume=resume))
    assert talk(t.model, "s1").paused == WAITS
    t.tick()
    assert not talk(t.model, "s1").busy
    if resume == "ask":
        t.type("y").tick()
        assert talk(t.model, "s1").busy


def test_the_waiting_messages_come_back_held_with_their_pastes():
    log = "\n".join(f"line {n}" for n in range(9))
    shelf = Shelf()
    t = Tester(chat_app(shelf), WIDE).type("one").press("enter").paste(log).press("enter")  # busy: it waits
    waiting = t.model.queued
    assert waiting[0].shown != log and waiting[0].full == log
    closed(shelf)
    back, shelf = reopened()
    there = talk(back.model, "s1")
    assert kept(there) == kept_of(waiting) and there.outbox.waiting == there.queued and there.outbox.held
    back.tick()
    assert kept(talk(back.model, "s1")) == kept_of(waiting)  # the turn that goes on does not take them
    closed(shelf)
    again, _ = reopened()
    assert kept(talk(again.model, "s1")) == kept_of(waiting)  # once, not twice


def test_a_waiting_message_with_a_file_comes_back(tmp_path):
    (tmp_path / "api" / "notes.txt").write_text("one\ntwo\n")
    shelf = Shelf()
    t = Tester(chat_app(shelf), WIDE).type("one").press("enter").type("see @notes.txt ").press("enter")
    waiting = t.model.queued
    assert waiting[0].read == (("notes.txt", "2 lines"),)
    closed(shelf)
    assert kept(talk(reopened()[0].model, "s1")) == kept_of(waiting)


def test_quitting_before_it_went_on_keeps_it_interrupted():
    left_in_a_tool()
    _, shelf = reopened(prefs=Prefs(resume="off"))
    closed(shelf)
    t, _ = reopened()
    assert talk(t.model, "s1").paused == GOING and run_path("s1").exists()


async def until(p, done) -> None:
    end = time.monotonic() + SOON
    while not done(p.app.base_model()):
        assert time.monotonic() < end, p.screen()
        await p.pause(0.02)


def test_quit_with_a_command_waiting_for_you_asks_again_and_never_runs_it(tmp_path):
    async def model(messages, info: AgentInfo):
        yield {0: DeltaToolCall("run_command", json.dumps({"command": "touch made"}), tool_call_id="c1")}
        await asyncio.sleep(0)

    shelf = Shelf()
    app = chat_app(shelf, model=FunctionModel(stream_function=model))

    async def pilot(p):
        await p.type("do it")
        await p.press("enter")
        await until(p, lambda m: bool(m.asks))

    closing.run(app, autopilot=pilot, headless=True)
    closed(shelf)
    assert not (tmp_path / "api" / "made").exists()
    t, _ = reopened()
    there = talk(t.model, "s1")
    assert there.paused == GOING and not there.asks and there.history[-1].parts[0].content == INTERRUPTED
    assert not (tmp_path / "api" / "made").exists()


def test_home_hears_the_answer_of_a_task_after_reopening():
    async def stuck(messages, info: AgentInfo):
        names = {t.name for t in info.function_tools}
        returned = any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts)
        if "start_chat" not in names:
            yield "looking into it"
            await asyncio.sleep(SOON)
        elif returned:
            yield "handed over"
        else:
            yield {0: DeltaToolCall("start_chat", json.dumps({"project": "api", "task": "fix it"}))}

    shelf = Shelf()
    app = chat_app(shelf, home=True, model=FunctionModel(stream_function=stuck))

    async def pilot(p):
        await until(p, lambda m: not talk(m, "home").loading)
        await p.press("alt+a")
        await p.type("hand it over")
        await p.press("enter")
        await until(p, lambda m: talk(m, "home").idle and any(
            e.text == "looking into it" for t in m.talks for e in t.entries))

    closing.run(app, autopilot=pilot, headless=True)
    task = next(t for t in app.model.talks if t.number not in (HOME, 1)).session
    assert not Mailbox("home").left()  # not over: home was not told it is
    assert "it goes on there" in store.how_it_ended(task)
    closed(shelf)

    async def finishes(messages, info: AgentInfo):
        yield "the login is fixed"

    again = chat_app(Shelf(), home=True, model=FunctionModel(stream_function=finishes), session="new", reads=True)

    def heard(m: Chat) -> bool:
        return any(e.role == "peer" and "the login is fixed" in e.text for t in m.talks if t.home for e in t.entries)

    async def waits(p):
        await until(p, heard)

    again.run(autopilot=waits, headless=True)
    assert [s for s, _ in talk(again.model, "home").handed] == [task] and not talk(again.model, task).owes


def left_open(session: str = "s2") -> None:
    """A chat with something said, and the window that had it gone."""
    shelf = Shelf()
    root = Path(os.environ["XDG_STATE_HOME"]).parent / "api"
    history = (ModelRequest(parts=[UserPromptPart("the port is 8080")]),)
    store.save_session(session, "m", [{"role": "user", "text": "the port is 8080"}], history, root=str(root))()
    shelf.keep(session, {"number": 2, "root": str(root), "title": "ports"})
    closed(shelf)


def test_what_was_said_shows_before_the_history_is_read_and_is_not_saved_without_it():
    left_open()
    shelf = Shelf()
    t = Tester(chat_app(shelf, session="new"), WIDE).send(see_open(shelf)())
    early = talk(t.model, "s2")
    assert early.loading and early.title == "ports" and [e.text for e in early.entries] == ["the port is 8080"]
    assert autosave(early) is None
    t.app.model = switch(t.model, early.number).add(Entry("info", "meanwhile"))
    t.send(load_open(shelf)())
    whole = talk(t.model, "s2")
    assert not whole.loading and len(whole.history) == 1
    assert [e.text for e in whole.entries] == ["the port is 8080", "meanwhile"]


@pytest.mark.parametrize("before", [True, False])
def test_a_chat_closed_while_it_is_read_does_not_come_back(before):
    left_open()
    shelf = Shelf()
    t = Tester(chat_app(shelf), WIDE).send(see_open(shelf)())
    if before:  # while the libraries load, or another chat is read
        shelf.forget("s2")
    whole = load_open(shelf)()
    shelf.forget("s2")
    t.app.model = t.model.set(others=())
    t.send(whole)
    assert "s2" not in [x.session for x in t.model.talks]


def test_home_shows_what_was_said_once():
    store.save_session(store.HOME_SESSION, "m", [{"role": "user", "text": "good morning"}], ())()
    shelf = Shelf()
    t = Tester(chat_app(shelf, home=True), WIDE)
    seen = see_open(shelf)()
    assert isinstance(seen, OpenSeen)
    t.send(seen)
    home = next(x for x in t.model.talks if x.home)
    assert home.loading and [e.text for e in home.entries] == ["good morning"]
    t.send(load_home())
    home = next(x for x in t.model.talks if x.home)
    assert not home.loading and [e.text for e in home.entries] == ["good morning"]
