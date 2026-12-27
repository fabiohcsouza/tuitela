"""What becomes of a task that home gave to a chat: home hears of it however it ends."""

import asyncio
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import store
from chat.agent.bridge import Bridge
from chat.agent.home import HOME, LookAtTasks, load_home, tasks_tool
from chat.agent.mail import Mailed, Reported
from chat.agent.mailbox import Mailbox
from chat.agent.store import how_it_ended, load_session
from chat.agent.stream import STOPPED, Delta, Done, Failed, Planned
from chat.ui import closing
from chat.ui.home import at_home, home_talk
from chat.ui.report import CUT, how_it_goes, state_text
from chat.ui.state import QUIET_AFTER, Chat, Entry, Talk
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.planning import PlanItem, TaskStatus

from tuitela import App
from tuitela.testing import Tester

WIDE = (150, 40)
RUN = 7
KEY = "sk-" + "a1b2c3d4" * 4  # made up


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


def handed(**kw) -> Tester:
    """Home on the screen, and a chat at work on a task it gave."""
    fields = {"busy": True, "owes": True, "run": RUN, "started": time.monotonic(), "title": "fix the login",
              "entries": (Entry("peer", "do it"), Entry("assistant", "half of it")), **kw}
    there = Talk(number=2, session="s2", mail=Mailbox("s2"), model=TestModel(), **fields)
    home = Chat(number=HOME, session=store.HOME_SESSION, mail=Mailbox(store.HOME_SESSION), others=(there,),
                run_seq=RUN, model="nobody:none", handed=(("s2", "fix the login"),), entries=(Entry("info", "x"),))
    return Tester(App(home, update, view), WIDE, cmds=True)


def chat(t: Tester) -> Talk:
    return next(x for x in t.model.talks if x.number == 2)


def told(t: Tester) -> list[str]:
    home = next(x for x in t.model.talks if x.home)
    return [e.text for e in home.entries if e.role == "peer"]


@pytest.mark.parametrize(("msg", "says"), [
    (Done(RUN, (), (1, 1)), "without writing"),
    (Failed(RUN, "no money left"), "no money left"),
    (Failed(RUN, STOPPED), "The user stopped it"),
])
def test_home_hears_how_a_task_ended(msg, says):
    t = handed().send(msg)
    assert len(told(t)) == 1 and says in told(t)[0] and "half of it" in told(t)[0]
    assert "by the app" in told(t)[0] and not chat(t).owes
    assert [who for who, _ in Mailbox(store.HOME_SESSION).left()] == ["chat-s2"]  # it wakes with the message


def test_a_chat_that_wrote_itself_is_not_told_about_again():
    t = handed().send(Mailed(RUN, HOME, "the login is fixed")).send(Done(RUN, (), (1, 1)))
    assert told(t) == ["the login is fixed"]


def test_a_chat_home_did_not_ask_anything_says_nothing():
    assert told(handed(owes=False).send(Done(RUN, (), (1, 1)))) == []


def test_another_message_of_home_is_another_task():
    t = handed(owes=False, busy=False)
    t.send(Mailed(t.model.run, 2, "now the logout"))
    assert chat(t).owes


def test_closing_a_chat_that_answers_saves_what_there_is_and_tells_home():
    t = handed()
    t.click(("chat", 2))
    t.type("/close").press("enter").press("y")
    assert [x.number for x in t.model.talks] == [HOME]
    assert "closed the chat" in told(t)[0]
    assert load_session("s2")().entries[-1]["text"] == CUT
    assert how_it_ended("s2") == f"closed by the user before it ended: {CUT}"


def test_a_secret_in_the_last_answer_does_not_go_to_home():
    t = handed(entries=(Entry("assistant", f"the key is {KEY}"),)).send(Done(RUN, (), (1, 1)))
    assert KEY not in told(t)[0]


def test_quitting_leaves_the_answer_and_the_news_for_the_next_time():
    closing.keep_cut(handed().model)
    assert load_session("s2")().entries[-1]["text"] == CUT
    assert "app was closed" in Mailbox(store.HOME_SESSION).left()[0][1]


def test_quitting_with_nothing_going_on_writes_nothing():
    closing.keep_cut(handed(owes=False, busy=False).model)
    assert not store.session_saved("s2") and not Mailbox(store.HOME_SESSION).left()


def test_a_report_for_a_window_without_home_goes_nowhere():
    m = Chat(session="s1", entries=(Entry("info", "x"),))
    assert Tester(App(m, update, view), WIDE).send(Reported("x", "y")).model.entries == m.entries


# ---------------------------------------------------------------- how each one is doing


@pytest.fixture
def long_up(monkeypatch) -> None:
    """A clock that has run for hours: a machine just booted has less than the silence these tests look back over."""
    real = time.monotonic

    def later() -> float:
        return real() + 100 * QUIET_AFTER

    monkeypatch.setattr(time, "monotonic", later)


@pytest.mark.usefixtures("long_up")
def test_an_agent_without_a_sign_for_long_shows_it():
    t = handed(started=time.monotonic() - 2 * QUIET_AFTER)
    assert "Quiet 6m" in t.screen() and "may be stuck" in how_it_goes(chat(t))
    t.send(Delta(RUN, "more"))
    assert not chat(t).quiet and state_text(chat(t)) == "Working"


@pytest.mark.usefixtures("long_up")
def test_a_sign_of_the_chat_on_the_screen_counts_also_after_you_leave_it():
    t = handed(started=time.monotonic() - 2 * QUIET_AFTER).click(("chat", 2))
    assert t.model.quiet
    t.send(Delta(RUN, "more"))
    assert not t.model.quiet and "Quiet" not in t.screen()
    t.click(("chat", HOME))
    assert t.model.home and not chat(t).quiet


@pytest.mark.parametrize(("fields", "says"), [
    ({}, "working for 0s"),
    ({"busy": False}, "ended. The last it said: half of it"),
    ({"busy": False, "failed": True, "entries": (Entry("error", "no money"),)}, "failed: no money"),
    ({"busy": False, "entries": (Entry("peer", "do it"),)}, "did not begin"),
])
def test_how_it_goes(fields, says):
    assert how_it_goes(chat(handed(**fields))) == says


@pytest.mark.parametrize(("entries", "says"), [
    ([{"role": "peer", "text": "do it"}], "closed by the user before it ended"),
    ([{"role": "assistant", "text": "all\ndone"}, {"role": "info", "text": "x"}], "closed. The last it said: all done"),
])
def test_how_a_closed_one_ended_is_in_its_file(entries, says):
    store.save_session("s9", "m", entries, (), root="/")()
    assert how_it_ended("s9") == says


def steps(*states: str) -> tuple[PlanItem, ...]:
    return tuple(PlanItem(id=str(i), content=f"step {i}", status=TaskStatus(s)) for i, s in enumerate(states))


def test_the_lists_of_chats_say_how_many_steps_are_done():
    t = handed(plan=steps("completed", "completed", "in_progress"))
    assert t.screen().count("Working 2/3") == 2  # at the left, and in "Handed out"
    t.send(Planned(RUN, steps("completed", "completed", "completed")))
    assert t.screen().count("Working 3/3") == 2 and "2/3" not in t.screen()
    t.press("ctrl+g")
    assert "Working 3/3 ·" in t.screen()


def test_the_steps_show_in_the_finder_beside_a_long_name():
    t = handed(title="fix the login of the people who came back", plan=steps("completed", "pending"))
    before = t.screen().count("Working 1/2")
    assert t.press("ctrl+g").screen().count("Working 1/2") == before + 1


@pytest.mark.parametrize(("fields", "says"), [
    ({}, "1/2 steps done; working for 0s"),
    ({"busy": False}, "1/2 steps done; ended. The last it said: half of it"),
])
def test_home_hears_how_many_steps_are_done(fields, says):
    assert how_it_goes(chat(handed(plan=steps("completed", "pending"), **fields))) == says


def test_the_steps_of_a_closed_one_are_in_its_file():
    store.save_session("s9", "m", [{"role": "assistant", "text": "half"}], (), root="/",
                       plan=steps("completed", "blocked", "cancelled"))()
    assert how_it_ended("s9") == "1/3 steps done; closed. The last it said: half"


def test_a_file_that_is_gone_says_so():
    assert "cannot be read" in how_it_ended("s9")


def test_the_agent_of_home_asks_for_all_of_them():
    store.save_session("s9", "m", [{"role": "peer", "text": "x"}], (), root="/")()
    t = handed()
    m = t.model.set(handed=(("s9", "the docs"), ("s2", "fix the login")))
    bridge = Bridge(m.run)

    async def ask() -> str:
        answer = asyncio.create_task(tasks_tool(bridge).function())
        msg = await bridge.queue.get()
        assert isinstance(msg, LookAtTasks)
        update(m, msg)
        return await answer

    assert asyncio.run(ask()).splitlines() == [
        "- chat-s9 (the docs): closed by the user before it ended", "- chat-s2 (fix the login): working for 0s"]


# ---------------------------------------------------------------- where the chat opens


def test_the_chat_opens_in_home():
    m = Chat(session="s1", number=1, model=TestModel(), others=(home_talk("m"),))
    t = Tester(App(at_home(m), update, view), WIDE).send(load_home())
    assert t.model.home and "apart from your projects" in t.screen()
    t.type("hi")
    assert t.model.draft.value == "hi"


def test_an_error_at_the_start_is_what_you_see_first():
    m = Chat(session="s1", entries=(Entry("error", "bad file"),), others=(home_talk("m"),))
    assert not at_home(m).home and not at_home(Chat(session="s1")).home
