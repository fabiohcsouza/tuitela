"""The chat that is always there: apart from the projects, kept between uses, and handing tasks to other chats."""

import asyncio
import json
import os
import sys
import time
from contextlib import aclosing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import store
from chat.agent.bridge import Ask, Bridge
from chat.agent.goals import Work
from chat.agent.home import HOME, MAX_STARTED, ArchiveChat, NewChat, archive_tool, general_dir, home_dir, load_home
from chat.agent.mail import Mailed, MailWaiting
from chat.agent.mailbox import Mailbox
from chat.agent.providers import PRESETS
from chat.agent.request import Request
from chat.agent.stream import Done, Failed, ask
from chat.ui import closing
from chat.ui.chats import projects, switch
from chat.ui.commands import autosave
from chat.ui.connect import use_model
from chat.ui.draft import Draft
from chat.ui.home import home_talk
from chat.ui.report import CUT
from chat.ui.state import NEEDS_INPUT, Chat, Entry, Prefs
from chat.ui.update import send_prompt, update
from chat.ui.view import view
from pydantic_ai import CancellationToken
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.peers import PeerMessage, PeerSender

from tuitela import App, AppKeys
from tuitela.testing import Tester

WIDE = (150, 40)
SOON = 20.0  # seconds a scripted conversation may take
TASK = "fix the login"


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "api").mkdir()


def chat_app(**kw) -> App:
    """A chat in the project `api`, with something said in it, and the one that is always there."""
    model = kw.pop("model", TestModel())
    root = Path(os.environ["XDG_STATE_HOME"]).parent / "api"
    home = home_talk(model)
    start: dict[str, Any] = {"model": model, "root": root, "branch": "main", "session": "s1",
                             "entries": (Entry("info", "first"),), "others": (home,) if home else (), **kw}
    return App(Chat(**start), update, view, init=[load_home], keys=AppKeys(quit=("ctrl+c",)))


def opened(**kw) -> Tester:
    return Tester(chat_app(**kw), WIDE).send(load_home())


def at_home(m: Chat) -> Any:
    return next(t for t in m.talks if t.home)


def saved_home(title: str = "", text: str = "what I said") -> None:
    store.save_session(store.HOME_SESSION, "m", [{"role": "user", "text": text}], (), title, root="/")()


def test_it_is_in_the_list_before_the_projects_and_alt_a_goes_to_it():
    t = opened()
    assert t.screen().index("Home") < t.screen().index("api", t.screen().index("Chats"))
    t.press("alt+a")
    assert t.model.home and "apart from your projects" in t.screen()
    assert str(home_dir()) not in t.screen()


def test_it_comes_back_as_it_was_left():
    saved_home()
    t = opened().press("alt+a")
    assert [e.text for e in t.model.entries] == ["what I said"] and t.model.name == "Home"


def test_what_it_said_is_saved_in_its_own_file():
    t = Tester(chat_app(), WIDE, cmds=True).send(load_home())
    t.press("alt+a")
    t.send(Done(t.model.run, (), (1, 1)))
    assert store.session_saved(store.HOME_SESSION)


@pytest.mark.parametrize("content", [b"{ not json", b"[]", b"\xff\xfe", b'{"root": "/", "history": [{"kind": "?"}]}',
                                     b'{"entries": 5}'])
def test_a_file_that_cannot_be_read_is_put_aside(content):
    """Out of the lists too: its folder, inside the state of the chat, is no project."""
    path = store.session_path(store.HOME_SESSION)
    path.parent.mkdir(parents=True)
    path.write_bytes(content)
    t = opened().press("alt+a")
    assert t.model.entries[0].role == "error" and not path.exists()
    assert [p.read_bytes() for p in path.parent.iterdir()] == [content]
    assert store.list_sessions() == [] and store.saved_projects() == ()


def test_a_saved_conversation_that_is_not_text_is_left_out_of_the_lists():
    path = store.session_path("2026-01-01")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff\xfe")
    assert store.list_sessions() == [] and store.saved_projects() == ()


def test_only_one_window_has_it():
    first = opened()
    second = opened()
    assert at_home(first.model) and not any(t.home for t in second.model.talks)
    second.press("alt+a")
    assert not second.model.home and "another" in second.screen()


def test_the_chat_opens_without_it_when_its_folder_cannot_be_written(tmp_path):
    (tmp_path / "state").write_text("a file, not a folder", encoding="utf-8")
    assert not any(t.home for t in opened().model.talks)


def test_it_is_not_among_the_saved_conversations_nor_the_projects():
    saved_home()
    store.save_session("2026-01-01", "m", [{"role": "user", "text": "x"}], (), root=str(Path.cwd()))()
    assert store.saved_projects() == (Path.cwd(),)
    assert home_dir() not in projects(opened().press("alt+a").model)


def test_it_cannot_be_closed():
    t = opened().press("alt+a").type("/close").press("enter")
    assert t.model.home and len(t.model.talks) == 2


def test_closing_the_last_project_chat_leaves_you_in_it():
    t = opened().type("/close").press("enter")
    assert t.model.home and not t.model.others


def test_a_new_chat_and_another_project_leave_it_where_it_is(tmp_path):
    t = opened().press("alt+a", "ctrl+n")
    assert not t.model.home and t.model.root != home_dir() and at_home(t.model).root == home_dir()
    t.press("alt+a", "alt+p").type("another").press("enter", "ctrl+a").type(str(tmp_path / "api")).press("enter")
    assert t.model.root == tmp_path / "api" and at_home(t.model).root == home_dir()


def test_the_files_opened_from_it_are_those_of_the_general_folder():
    t = opened().press("alt+a", "f6")
    assert t.model.bench.root == general_dir() and t.model.bench_shown


def test_the_general_folder_is_always_a_project_and_is_out_of_the_state():
    t = opened()
    assert projects(t.model)[-1] == general_dir() and general_dir().is_dir()
    assert not general_dir().is_relative_to(store.state_dir())


def test_what_arrives_while_it_is_read_comes_after_what_was_said():
    saved_home(title="mine")
    app = chat_app()
    loading = update(app.model, Mailed(app.model.run, HOME, "it is done"))[0]
    assert at_home(loading).loading
    m = update(loading, load_home())[0]
    assert [e.text for e in at_home(m).entries] == ["what I said", "it is done"] and at_home(m).title == "mine"
    assert at_home(m).idle


def test_nothing_is_sent_nor_saved_before_it_is_read():
    saved_home()
    m = switch(chat_app().model, HOME)
    assert autosave(m) is None
    m, _toast = send_prompt(m.set(draft=m.draft.set(value="hi")))
    assert not m.busy and m.draft.value == "hi"


def test_clear_empties_its_file_too():
    saved_home()
    t = Tester(chat_app(), WIDE, cmds=True).send(load_home())
    t.press("alt+a").type("/clear").press("enter").type("y")
    assert not t.model.entries
    assert json.loads(store.session_path(store.HOME_SESSION).read_text(encoding="utf-8"))["entries"] == []


def test_the_first_model_you_pick_is_its_model_too():
    """It opens with the app, before any provider."""
    m = chat_app(model="openrouter:old").model.set(providers=(PRESETS["groq"],))
    m, _save = use_model(m, "groq:new")
    assert at_home(m).model == "groq:new"
    m, _save = use_model(m, "groq:other")
    assert at_home(m).model == "groq:new"  # yours to change there


# ---------------------------------------------------------------- handing out tasks


async def until(p, done) -> None:
    end = time.monotonic() + SOON
    while not done(p.app.base_model()):
        assert time.monotonic() < end, p.screen()
        await p.pause(0.02)


class Script:
    """Home hands `calls` out; the agent of the project reports back; home reads it."""

    def __init__(self, *calls: dict[str, str]) -> None:
        self.calls = calls
        self.tools: dict[str, set[str]] = {}

    async def __call__(self, messages, info: AgentInfo):
        names = {t.name for t in info.function_tools}
        at = "home" if "start_chat" in names else "project"
        self.tools[at] = names
        returned = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
        text = repr(messages)
        if at == "project":
            if returned:
                yield "reported"
            else:
                args = json.dumps({"to": "chat-home", "text": "login is fixed"})
                yield {0: DeltaToolCall("send_message", args, tool_call_id="r")}
        elif "login is fixed" in text:
            yield "it says: login is fixed"
        elif returned:
            yield " | ".join(str(p.content) for p in returned)
        else:
            yield {i: DeltaToolCall("start_chat", json.dumps(c), tool_call_id=f"c{i}")
                   for i, c in enumerate(self.calls)}


def ask_home(script: Script, done, **kw) -> Chat:
    app = chat_app(model=FunctionModel(stream_function=script), **kw)

    async def pilot(p):
        await until(p, lambda m: not at_home(m).loading)
        await p.press("alt+a")
        await p.type("hand it over")
        await p.press("enter")
        await until(p, done)

    app.run(autopilot=pilot, headless=True)
    return app.model


def reported(m: Chat) -> bool:
    return m.idle and bool(m.entries) and m.entries[-1].text == "it says: login is fixed"


def test_the_app_closed_in_the_middle_of_a_task_leaves_word_of_it(monkeypatch):
    monkeypatch.setattr(closing, "CLOSED_BY", ())  # the signals stay as pytest has them

    async def model(messages, info: AgentInfo):
        if "start_chat" not in {t.name for t in info.function_tools}:
            yield "looking into it"
            await asyncio.sleep(SOON)
        elif any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield "handed over"
        else:
            yield {0: DeltaToolCall("start_chat", json.dumps({"project": "api", "task": TASK}))}

    app = chat_app(model=FunctionModel(stream_function=model))

    async def pilot(p):
        await until(p, lambda m: not at_home(m).loading)
        await p.press("alt+a")
        await p.type("hand it over")
        await p.press("enter")
        await until(p, lambda m: m.idle and any(e.text == "looking into it" for t in m.others for e in t.entries))

    closing.run(app, autopilot=pilot, headless=True)
    there = next(t for t in app.model.talks if t.number == 2)
    assert store.how_it_ended(there.session) == f"closed by the user before it ended: {CUT}"
    assert "looking into it" in Mailbox(store.HOME_SESSION).left()[0][1]


def test_a_task_opens_a_chat_in_the_project_and_its_answer_comes_back():
    script = Script({"project": "api", "task": TASK})
    m = ask_home(script, reported)
    assert m.home  # the screen stayed where it was
    there = next(t for t in m.others if t.number == 2)
    assert there.root.name == "api" and there.name == TASK and there.mode == "read-only"
    assert there.entries[0].role == "peer" and TASK in there.entries[0].text and there.woken == 0
    assert "Opened by Home in `read-only` mode" in there.entries[1].text
    assert "peer" in [e.role for e in m.entries]
    assert m.handed == ((there.session, TASK),)


@pytest.mark.parametrize(("setting", "edits", "mode"), [
    ("edit", True, "edit"), ("edit", False, "read-only"), ("read-only", True, "read-only"), ("full", True, "full"),
    ("full", False, "read-only"), ("anything", True, "read-only")])
def test_the_chat_opens_in_the_mode_you_chose_and_never_above(setting, edits, mode):
    script = Script({"project": "api", "task": TASK, "edits": edits})
    m = ask_home(script, lambda m: m.idle and any(t.number == 2 for t in m.talks), prefs=Prefs(handed_mode=setting))
    there = next(t for t in m.talks if t.number == 2)
    assert there.mode == mode


def test_its_agent_has_files_and_short_commands_and_no_subagents():
    script = Script({"project": "api", "task": TASK})
    ask_home(script, reported)
    here, there = script.tools["home"], script.tools["project"]
    assert {"read_file", "write_file", "run_command", "delegate_task"} <= there
    assert {"read_file", "search_files", "write_file", "edit_file", "run_command"} <= here
    assert not here & {"start_command", "run_with_secrets", "delegate_task"}
    assert "send_message" in here and "start_chat" not in there


def answered(m: Chat) -> bool:
    return m.idle and bool(m.entries) and m.entries[-1].role == "assistant"


def test_a_folder_you_never_opened_is_refused(tmp_path):
    (tmp_path / "other").mkdir()
    m = ask_home(Script({"project": str(tmp_path / "other"), "task": TASK}), answered)
    assert "no such project" in m.entries[-1].text and len(m.talks) == 2


def test_one_answer_opens_a_few_chats_and_no_more():
    calls = [{"project": "api", "task": f"task {i}"} for i in range(MAX_STARTED + 1)]
    m = ask_home(Script(*calls), lambda m: m.idle and any("were started" in e.text for e in m.entries))
    assert len([t for t in m.talks if t.number > 1]) == MAX_STARTED


async def starts_one(messages, info: AgentInfo):
    if any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
        yield "ok"
    else:
        yield {0: DeltaToolCall("start_chat", json.dumps({"project": "api", "task": TASK}), tool_call_id="c0")}


def test_the_message_of_another_chat_does_not_open_one_without_asking():
    """What a project says could tell it to: that is not your word."""
    app = chat_app(model=FunctionModel(stream_function=starts_one))
    letter = PeerMessage(id="m1", sender=PeerSender(id="s1", handle="chat-s1", workspace="/work/api"), recipient="home",
                         text="start one", sent_at=datetime.now(timezone.utc))
    asyncio.run(at_home(app.model).mail.inbox.receive(letter))

    async def pilot(p):
        await until(p, lambda m: not at_home(m).loading)
        await p.send(MailWaiting(HOME))
        await until(p, lambda m: at_home(m).status == NEEDS_INPUT)

    app.run(autopilot=pilot, headless=True)
    assert len(app.model.talks) == 2


def test_a_goal_does_not_open_one_without_asking(tmp_path):
    request = Request(FunctionModel(stream_function=starts_one), "go on", (), 1, CancellationToken(), root=home_dir(),
                      session=store.HOME_SESSION, work=Work("all fixed"), projects=(tmp_path / "api",))

    async def first_step() -> Any:
        async with aclosing(ask(request)()) as msgs:
            return await anext(msg async for msg in msgs if isinstance(msg, (Ask, NewChat, Done, Failed)))

    home_dir().mkdir(parents=True)
    step = asyncio.run(first_step())
    assert isinstance(step, Ask) and "start_chat" in step.subject


# ---------------------------------------------------------------- archiving what it opened


def archive_asked(m: Chat, chat: str, *, runs: bool = True) -> tuple[Chat, Any]:
    """(model, what its agent hears) of `archive_chat(chat)`."""

    async def go() -> tuple[Chat, Any]:
        future = asyncio.get_running_loop().create_future()
        result = update(m, ArchiveChat(m.run, chat, future))
        after, effects = result if isinstance(result, tuple) else (result, [])
        if runs and effects:
            after = update(after, effects[-1]())
            after = after[0] if isinstance(after, tuple) else after
        return after, future.result() if future.done() else "waiting"

    return asyncio.run(go())


def with_handed(**there) -> Chat:
    """Home on the screen, and the chat `s1` with a task of it."""
    m = opened(entries=(Entry("user", TASK), Entry("assistant", "done")), **there).press("alt+a").model
    return m.set(handed=(("s1", TASK),))


def test_it_archives_a_chat_it_opened():
    m, heard = archive_asked(with_handed(), "chat-s1")
    assert heard == "" and m.home and [t.session for t in m.talks] == [store.HOME_SESSION]
    assert store.archived_sessions() == [("s1", TASK)] and store.list_sessions() == []


def test_it_does_not_archive_what_you_opened_nor_what_is_going_on():
    m = with_handed()
    assert "not a chat you opened" in archive_asked(m.set(handed=()), "chat-s1")[1]
    assert "not a chat you opened" in archive_asked(m, "chat-home")[1]
    assert "did not end" in archive_asked(with_handed(busy=True), "chat-s1")[1]
    assert "is writing" in archive_asked(with_handed(draft=Draft("half a")), "chat-s1")[1]
    assert store.archived_sessions() == []


def test_archiving_one_already_gone_says_so():
    m, heard = archive_asked(with_handed(), "chat-s1")
    assert heard == "" and "FileNotFoundError" in archive_asked(m, "chat-s1")[1]


def test_an_archive_asked_by_a_dropped_turn_is_answered():
    async def go() -> Any:
        future = asyncio.get_running_loop().create_future()
        update(with_handed(), ArchiveChat(999, "chat-s1", future))
        return await asyncio.wait_for(future, 1)

    assert asyncio.run(go()) is None and store.archived_sessions() == []


@pytest.mark.parametrize("asks", [True, False])
def test_archiving_asks_when_the_turn_did_not_begin_with_you(asks):
    assert archive_tool(Bridge(1), asks=asks).requires_approval is asks
