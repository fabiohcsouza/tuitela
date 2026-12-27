"""Background tasks: a sub-agent works alone, the conversation goes on, and its report comes to it."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent.bridge import NO, YES, Ask, Bridge
from chat.agent.build import build_agent, build_member
from chat.agent.config import Gate
from chat.agent.goals import Work
from chat.agent.home import LookAtTasks
from chat.agent.mail import MailWaiting
from chat.agent.mailbox import Mailbox
from chat.agent.request import Request
from chat.agent.resume import Left
from chat.agent.roster import SIDE
from chat.agent.stream import STOPPED as ENDED_BY_YOU
from chat.agent.stream import Delta, Done, Failed, Planned, Reading, ToolCall
from chat.agent.tasks import MAX_LAUNCHED, MAX_RUNNING, NewTask
from chat.ui.commands import do_clear, exit_question
from chat.ui.jobs import ENOUGH, REPORTED
from chat.ui.mail import WAKE_LIMIT
from chat.ui.mode import set_mode
from chat.ui.resume import filled, record
from chat.ui.state import A_CHAT, GOING, ONLY_HOME, RUNNING, Entry, Loop, Prefs, Quest, Report, Task
from chat.ui.turns import beside
from pydantic_ai.messages import ModelResponse, TextPart, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.sub_agents import TaskOutputPart
from test_chat_home import at_home
from test_chat_home import opened as with_home
from test_chat_team import chat_app, no_disk_writes, opened, until

from tuitela.testing import Tester

__all__ = ["no_disk_writes"]  # a fixture of the other file, for these tests too
KEY = "sk-or-v1-" + "a1b2c3d4" * 8
ANSWER = (ModelResponse(parts=[TextPart("it is fine")]),)


# ---------------------------------------------------------------- helpers


def bg(t: Tester, task: str) -> Task:
    """You start one."""
    started = len(t.model.tasks)
    refuses(t, task)
    assert len(t.model.tasks) == started + 1, told(t)
    return t.model.tasks[-1]


def refuses(t: Tester, task: str) -> str:
    """What the conversation says of one that does not start."""
    t.type(f"/bg {task}").press("enter")
    return told(t)


def asks_for(t: Tester, prompt: str = "read the tests", agent: str = "explorer", **kw) -> str | None:
    """What the agent of the turn hears when it asks for one."""
    future = asyncio.new_event_loop().create_future()
    t.send(NewTask(kw.pop("run", t.model.run), agent, prompt, future, **kw))
    return future.result()


def working(prompt: str = "go", **kw) -> Tester:
    """A chat whose assistant is answering you."""
    return opened(**kw).type(prompt).press("enter")


def ends(t: Tester, task: Task, text: str = "all is fine") -> Tester:
    """The task answers, and the conversation looks at what came."""
    return t.batch(Delta(task.run, text), Done(task.run, ANSWER, (7, 3))).tick()


def reports(m: Any) -> list[TaskOutputPart]:
    return [p for message in m.history for p in message.parts if isinstance(p, TaskOutputPart)]


def told(t: Tester) -> str:
    return "\n".join(e.text for e in t.model.entries)


def answered(t: Tester) -> Tester:
    """The turn of the assistant ends."""
    return t.send(Done(t.model.run, ANSWER, (1, 1)))


def one_left_behind(t: Tester, **kw) -> Task:
    """The turn ends, and the task it started goes on."""
    assert asks_for(t, **kw) == ""
    task = t.model.tasks[-1]
    answered(t)
    return task


@pytest.fixture
def asked(monkeypatch) -> list[Request]:
    """What each turn begins with, of the assistant and of the tasks."""
    found: list[Request] = []

    def ask(req: Request) -> None:
        found.append(req)

    monkeypatch.setattr("chat.ui.turns.ask", ask)
    monkeypatch.setattr("chat.ui.jobs.ask", ask)
    return found


# ---------------------------------------------------------------- you start one


def test_you_start_one_and_go_on_talking():
    t = opened()
    task = bg(t, "find where the parser fails")
    assert t.model.idle and task.background and task.name == "worker" and task.state == RUNNING
    assert "in the background · worker · find where the parser fails" in told(t)
    t.type("meanwhile").press("enter")
    assert t.model.busy and t.model.entries[-1].text == "meanwhile"
    t.send(Delta(task.run, "found it"))
    assert t.model.tasks[0].entries[-1].text == "found it" and "found it" not in told(t)


@pytest.mark.parametrize(("line", "agent", "title"), [
    ("reviewer review the last commit", "reviewer", "review the last commit"),
    ("review the last commit", "worker", "review the last commit")])
def test_the_first_word_can_be_the_agent(line, agent, title):
    task = bg(opened(), line)
    assert (task.name, task.title) == (agent, title)


def test_without_a_task_it_asks_for_one_and_an_agent_alone_has_nothing_to_do():
    t = opened()
    t.type("/bg").press("enter")
    assert "Run in the background" in t.screen()
    t.type("explorer map the code").press("enter")
    assert t.model.tasks[0].name == "explorer"
    assert "not started: the task is empty" in refuses(t, "explorer") and len(t.model.tasks) == 1


def test_it_shows_only_in_the_background_of_the_side_panel():
    t = opened()
    task = bg(t, "explorer map the code")
    t.send(ToolCall(task.run, "read_file", '{"path": "parser.py"}', "s1"))
    screen = t.screen()
    assert screen.count("map the code") == 2  # the line of the conversation and the row of the panel
    assert "Background" in screen and "Sub-agents" not in screen and "read_file parser.py" in screen
    t.click(("task", task.id))
    assert t.model.agent.id == task.id and t.focus == ("aside", "draft")


def test_its_report_comes_to_the_conversation_and_starts_no_turn():
    t = opened()
    task = bg(t, "explorer map the code")
    ends(t, task, "three modules")
    entry = t.model.entries[-1]
    assert entry.role == "peer" and "map the code" in entry.text and "three modules" in entry.text
    assert entry.detail == "explorer · background · done"
    assert t.model.idle and not t.model.reports and not t.model.running_tasks
    (part,) = reports(t.model)
    assert part.content == "three modules" and part.agent_name == "explorer" and part.outcome is None
    assert "map the code" in t.toasts


def test_its_cost_is_of_the_conversation():
    t = opened()
    ends(t, bg(t, "explorer map the code"))
    assert t.model.tokens == (7, 3)


# ---------------------------------------------------------------- an agent starts one


def test_the_agent_does_not_wait_and_goes_on_when_the_report_comes():
    t = working()
    assert asks_for(t) == ""
    task = t.model.tasks[0]
    answered(t)
    assert t.model.idle and t.model.jobs  # the answer ended, and the task did not
    ends(t, task, "the tests cover it")
    assert t.model.busy and t.model.turn_mode == "read-only" and t.model.woken == 1
    assert reports(t.model)[0].content == "the tests cover it"
    assert REPORTED not in told(t)  # it is not a message of yours


def test_a_report_waits_for_the_end_of_the_turn_and_those_together_start_one():
    t = working()
    assert [asks_for(t, "one"), asks_for(t, "two")] == ["", ""]
    for task in t.model.tasks:
        ends(t, task)
    run = t.model.run
    assert len(t.model.reports) == 2 and not reports(t.model)
    answered(t).tick()
    assert t.model.busy and t.model.run != run and len(reports(t.model)) == 2 and t.model.woken == 1


def test_the_reports_reach_a_conversation_out_of_sight():
    t = working()
    asks_for(t)
    task = t.model.tasks[0]
    answered(t).press("ctrl+n")
    ends(t, task)
    there = next(c for c in t.model.others if c.session == "s1")
    assert there.busy and there.woken == 1 and not t.model.busy and not there.unseen


def test_one_too_many_is_refused():
    t = working()
    assert [asks_for(t, str(n)) for n in range(MAX_RUNNING)] == [""] * MAX_RUNNING
    assert "background tasks already run" in (asks_for(t) or "")
    answered(t)
    assert "not started: 4 background tasks already run" in refuses(t, "one more") and len(t.model.jobs) == MAX_RUNNING


def test_agents_start_only_so_many_until_you_write_again():
    t = working()
    for _ in range(MAX_LAUNCHED):
        assert asks_for(t) == ""
        ends(t, t.model.tasks[-1])
    assert f"{MAX_LAUNCHED} background tasks" in (asks_for(t) or "") and not t.model.jobs
    answered(t).tick()  # the turn its reports start does not begin the count again
    assert t.model.busy and f"{MAX_LAUNCHED} background tasks" in (asks_for(t) or "")
    answered(t)
    bg(t, "explorer map the code")  # you still can
    t.type("go on").press("enter")
    assert asks_for(t) == ""


def test_one_that_is_refused_does_not_count():
    t = working()
    asks_for(t, agent="wizard")
    assert t.model.launched == 0


def test_an_agent_that_is_not_there_is_refused_by_name():
    said = asks_for(working(), agent="wizard") or ""
    assert "no agent wizard" in said and "worker" in said


def test_a_conversation_that_is_gone_leaves_nobody_waiting():
    t = working()
    assert asks_for(t, run=999) is None
    run = t.model.run
    answered(t)
    assert asks_for(t, run=run) is None and not t.model.tasks


def test_after_too_many_turns_without_you_the_reports_only_arrive():
    t = working()
    asks_for(t)
    task = t.model.tasks[0]
    answered(t)
    t.app.model = t.app.base_model().set(woken=WAKE_LIMIT)
    ends(t, task)
    assert t.model.idle and reports(t.model) and ENOUGH in told(t)
    t.type("go on").press("enter")
    assert t.model.busy and t.model.woken == 0


@pytest.mark.parametrize("now", [
    {"limited": True}, {"loop": Loop("check", 60, None, due=float("inf"))},
    {"quest": Quest(("x",), 5, None, "read-only")}],
    ids=["over the limit", "in a loop", "with goals"])
def test_no_turn_starts_over_the_limit_nor_between_the_turns_of_a_loop_or_goals(now):
    t = working()
    asks_for(t)
    task = t.model.tasks[0]
    answered(t)
    t.app.model = t.app.base_model().set(**now)
    run = t.model.run
    ends(t, task)
    assert t.model.run == run and t.model.idle
    assert bool(t.model.reports) is ("limited" not in now)


def test_one_you_stop_starts_no_turn_and_the_conversation_says_so():
    t = working()
    asks_for(t)
    task = t.model.tasks[0]
    answered(t)
    t.click(("task", task.id)).click("stop-agent")
    assert task.token.cancelled
    t.send(Failed(task.run, ENDED_BY_YOU)).tick()
    assert t.model.idle and "the user stopped it" in t.model.entries[-1].text
    assert reports(t.model)[0].outcome == "cancelled"


def test_after_you_stop_the_assistant_the_reports_wait_for_your_word():
    t = working()
    asks_for(t)
    task = t.model.tasks[0]
    t.send(Failed(t.model.run, ENDED_BY_YOU))
    ends(t, task)
    assert t.model.idle and reports(t.model)


def test_one_that_fails_says_why():
    t = opened()
    task = bg(t, "explorer map the code")
    t.batch(Delta(task.run, "half of it"), Failed(task.run, "no such model")).tick()
    assert "no such model\n\nhalf of it" in t.model.entries[-1].text and reports(t.model)[0].outcome == "failed"


# ---------------------------------------------------------------- what it may do


def test_it_has_the_mode_of_the_turn_and_never_more():
    t = working(mode="edit")
    asks_for(t, agent="worker")
    task = t.model.tasks[0]
    assert task.gate.mode == "edit" and task.edits
    for mode, its in (("full", "edit"), ("read-only", "read-only"), ("auto", "edit")):
        set_mode(t.model, mode)
        assert task.gate.mode == its


def test_shift_tab_past_read_only_leaves_it_as_it_was():
    t = opened(mode="auto")
    task = bg(t, "worker fix the parser")
    t.press("shift+tab", "shift+tab")
    assert t.model.mode == "read-only" and task.gate.mode == "read-only"
    t.press("shift+tab", "shift+tab", "shift+tab")
    assert t.model.mode == "full" and task.gate.mode == "auto"


def test_a_mode_you_lower_holds_for_one_that_ended_too():
    t = opened(mode="edit")
    task = bg(t, "worker fix the parser")
    ends(t, task)
    set_mode(t.model, "read-only")
    assert t.model.tasks[0].gate.mode == "read-only"


def test_one_of_another_chat_never_goes_up():
    t = working(mode="auto")
    asks_for(t, "mine")
    asks_for(t, "not mine", guest=True)
    asks_for(t, "of home", home=True)
    set_mode(t.model, "full")
    assert [task.gate.mode for task in t.model.tasks] == ["auto", "read-only", "auto"]


def test_what_you_said_not_to_ask_again_stays_in_the_conversation(asked):
    t = working()
    t.model.remembered.add("x")
    asks_for(t)
    assert asked[0].remembered == {"x"} and asked[1].member == "explorer" and not asked[1].remembered


def test_the_report_of_a_guest_task_starts_a_guest_turn():
    t = working(mode="full")
    asks_for(t, guest=True)
    task = t.model.tasks[0]
    answered(t)
    ends(t, task)
    assert t.model.busy and t.model.gate.mode == "read-only" and t.model.mode == "full"


def test_your_task_reports_in_a_guest_turn_after_another_chat_wrote(asked):
    t = working(mode="full")
    task = one_left_behind(t)
    t.send(MailWaiting(t.model.number))
    assert t.model.busy and t.model.peers == A_CHAT
    ends(answered(t), task)
    assert asked[-1].unasked and asked[-1].inbox is not None and asked[-1].remembered == set()
    assert t.model.gate.mode == "read-only"


def test_a_guest_report_that_started_no_turn_makes_the_next_one_a_guest(asked):
    t = working(mode="full")
    asks_for(t, "theirs", guest=True)
    theirs, mine = t.model.tasks[0], one_left_behind(t)
    theirs.token.cancel()
    t.send(Failed(theirs.run, ENDED_BY_YOU)).tick()
    assert t.model.idle and t.model.peers == A_CHAT
    ends(t, mine)
    assert t.model.busy and t.model.gate.mode == "read-only" and asked[-1].inbox is not None


def test_your_word_gives_the_reports_your_rights_again(asked):
    t = working(mode="full")
    t.send(Done(t.model.run, ANSWER, (1, 1))).send(MailWaiting(t.model.number))
    answered(t).type("go on").press("enter")
    assert t.model.peers == "" and t.model.gate.mode == "full"
    ends(t, one_left_behind(t))
    assert asked[-1].unasked and asked[-1].inbox is None and t.model.gate.mode == "full"


def test_in_home_your_task_reports_in_a_guest_turn_after_a_chat_wrote(tmp_path, asked):
    t = of_home()
    task = one_left_behind(t, root=tmp_path / "api")
    t.send(MailWaiting(t.model.number))
    ends(answered(t), task)
    assert asked[-1].projects is not None and asked[-1].unasked and asked[-1].inbox is not None


def test_who_wrote_and_the_count_of_tasks_survive_a_restart():
    t = opened(mode="full", entries=(Entry("info", "x"),), peers=A_CHAT, launched=3)
    kept = json.loads(json.dumps(record(t.model)))
    t = opened()
    t.app.model = filled(t.app.base_model(), Left("s1", kept, None))
    assert t.model.mode == "full" and (t.model.peers, t.model.launched) == (A_CHAT, 3)
    t.app.model = t.app.base_model().set(reports=(Report(task="b", agent="worker", text="ok", wakes=True),))
    t.tick()
    assert t.model.busy and t.model.gate.mode == "read-only"
    assert filled(opened().model, Left("s1", kept | {"peers": "?"}, None)).peers == A_CHAT


def opened_by_home(**kw) -> Tester:
    """A chat that Home opened."""
    t = with_home(mode="full", prefs=Prefs(handed_mode="edit"), **kw)
    home = at_home(t.model).set(handed=(("s1", "fix it"),))
    t.app.model = t.app.base_model().set(others=(home,))
    return t


def test_after_only_home_wrote_your_task_reports_in_a_turn_with_its_mode(asked):
    t = opened_by_home().type("go").press("enter")
    task = one_left_behind(t)
    t.send(MailWaiting(t.model.number, home=True))
    assert t.model.peers == ONLY_HOME
    ends(answered(t), task)
    assert asked[-1].home and asked[-1].inbox is not None and t.model.gate.mode == "edit"
    assert t.model.peers == ONLY_HOME


def test_the_report_of_a_task_of_home_starts_a_turn_with_the_lower_mode():
    t = opened_by_home().type("go").press("enter")
    asks_for(t, home=True)
    task = t.model.tasks[0]
    answered(t)
    ends(t, task)
    assert t.model.busy and t.model.gate.mode == "edit"


def test_keys_are_masked_in_the_task_and_in_the_report():
    t = working()
    asks_for(t, f"use {KEY}")
    task = t.model.tasks[0]
    assert KEY not in task.title and KEY not in task.entries[0].text
    ends(t, task, f"it is {KEY}")
    assert KEY not in told(t) and KEY not in t.model.reports[0].text


def test_its_request_shows_its_own_mode_which_no_key_changes():
    t = working(mode="read-only")
    asks_for(t, agent="worker")
    task = t.model.tasks[0]
    future = asyncio.new_event_loop().create_future()
    t.send(Ask(task.run, "permission", "Run command?", "pytest", "", (YES, NO), who="worker", future=future))
    assert "worker, in the background, wants to" in t.screen() and "Mode: read-only." in t.screen()
    t.press("shift+tab")
    assert t.model.mode == "read-only" and task.gate.mode == "read-only"
    t.press("esc")
    assert future.result() != YES


def test_its_plan_is_not_that_of_the_conversation():
    t = working()
    asks_for(t)
    before = t.model.plan
    t.send(Planned(t.model.tasks[0].run, ("read",)))
    assert t.model.plan == before


def test_the_requests_of_two_tasks_are_each_answered_by_its_own_dialog():
    t = working(mode="read-only")
    asks_for(t, "one", "worker")
    asks_for(t, "two", "worker")
    loop = asyncio.new_event_loop()
    first, second = loop.create_future(), loop.create_future()
    for task, command, future in zip(t.model.tasks, ("ls -la", "rm notes.txt"), (first, second), strict=True):
        t.send(Ask(task.run, "permission", "Run command?", command, "", (YES, NO), who="worker", future=future))
    assert "rm notes.txt" in t.screen()
    t.press("2")
    assert second.result() == NO and not first.done() and "ls -la" in t.screen()


def test_its_request_goes_when_it_ends():
    t = working()
    asks_for(t, agent="worker")
    task = t.model.tasks[0]
    future = asyncio.new_event_loop().create_future()
    t.send(Ask(task.run, "permission", "Run command?", "pytest", "", (YES, NO), who="worker", future=future))
    t.send(Failed(task.run, "gone"))
    assert future.done() and not t.model.asks


@pytest.mark.parametrize(("agent", "starts"), [("worker", False), ("explorer", True)])
def test_one_that_edits_does_not_start_where_another_chat_works(agent, starts):
    t = working()  # it is at work
    t.press("ctrl+n")
    said = refuses(t, f"{agent} look at the parser")
    assert bool(t.model.jobs) is starts and ("is at work in" in said) is not starts


@pytest.mark.parametrize(("agent", "one"), [("worker", True), ("explorer", False)])
def test_a_chat_that_starts_beside_one_that_edits_is_beside_another_at_work(agent, one):
    t = opened()
    bg(t, f"{agent} look at the parser")
    t.press("ctrl+n")
    assert beside(t.model.set(branch="main")) is one


def tools_of(agent, **kw) -> set[str]:
    seen: set[str] = set()

    async def model(_messages, info):
        seen.update(t.name for t in info.function_tools)
        yield "ok"

    async def run():
        with agent.override(model=FunctionModel(stream_function=model)):
            await agent.run("go", **kw)

    asyncio.run(run())
    return seen


def test_who_has_the_tool(tmp_path):
    root = tmp_path / "api"
    common: dict[str, Any] = {"mode": "read-only", "remembered": set()}
    assert "run_in_background" in tools_of(build_agent(TestModel(), Bridge(1), root=root, **common))
    home = build_agent(TestModel(), Bridge(1), root=tmp_path, projects=(root,), **common)
    assert "run_in_background" in tools_of(home)
    alone = build_agent(TestModel(), Bridge(1), root=root, work=Work(""), **common)
    assert "run_in_background" not in tools_of(alone)
    for name in ("worker", "explorer", SIDE.name):
        bridge = Bridge(1)
        bridge.models = {"": TestModel()}
        names = tools_of(build_member(name, bridge, root=root, **common))
        assert not names & {"run_in_background", "delegate_task", "start_chat"}


# ---------------------------------------------------------------- Home


def of_home(**kw) -> Tester:
    """Home, answering you."""
    return with_home(**kw).press("alt+a").type("go").press("enter")


def test_home_runs_one_in_a_project_with_the_lower_mode(tmp_path):
    t = of_home(prefs=Prefs(handed_mode="edit"))
    t.app.model = set_mode(t.app.base_model(), "full")
    assert asks_for(t, "fix it", "worker", root=tmp_path / "api") == ""
    task = t.model.tasks[0]
    assert task.root == tmp_path / "api" and task.gate.mode == "edit"
    assert len(t.model.talks) == 2  # no chat was opened for it


def test_home_does_not_change_a_project_where_a_chat_or_a_task_of_its_own_works(tmp_path):
    t = of_home()
    root = tmp_path / "api"
    assert asks_for(t, "fix it", "worker", root=root) == ""
    assert "is at work in" in (asks_for(t, "fix that", "worker", root=root) or "")
    assert asks_for(t, "look", "explorer", root=root) == ""


def test_a_chat_with_a_task_of_home_answers_it_when_its_background_ends():
    t = with_home(owes=True).type("go").press("enter")
    asks_for(t)
    task = t.model.tasks[0]
    answered(t)
    assert t.model.owes  # the work is not over
    t.click(("task", task.id)).click("stop-agent")
    t.send(Failed(task.run, ENDED_BY_YOU)).tick()
    assert t.model.idle and not t.model.owes


def test_home_hears_that_its_tasks_are_not_over(tmp_path):
    t = of_home()
    future = asyncio.new_event_loop().create_future()
    asks_for(t, "look", root=tmp_path / "api")
    t.send(LookAtTasks(t.model.run, future, waiting=True))
    assert future.result() is True


async def served(turn: asyncio.Task, bridge: Bridge, say: str) -> tuple[str, list[Ask], list[NewTask]]:
    """(answer, questions, tasks) of a turn, with the screen that says `say` to each question and starts each task."""
    asked, wanted = [], []
    while not turn.done() or not bridge.queue.empty():
        if bridge.queue.empty():
            await asyncio.sleep(0.01)
            continue
        item = bridge.queue.get_nowait()
        if isinstance(item, Ask):
            asked.append(item)
            item.future.set_result(say)
        elif isinstance(item, NewTask):
            wanted.append(item)
            item.future.set_result("")
    return (await turn).output, asked, wanted


def calls(tool: str, args: dict) -> FunctionModel:
    """A model that calls the tool once and answers with what it returned."""

    async def model(messages, _info):
        returned = [p for p in messages[-1].parts if isinstance(p, ToolReturnPart)]
        yield str(returned[0].content) if returned else {0: DeltaToolCall(tool, json.dumps(args), tool_call_id="c1")}

    return FunctionModel(stream_function=model)


def home_asks(root: Path, project: str, *, guest: bool = False, unasked: bool = False,
              say: str = YES) -> tuple[str, list[Ask], list[NewTask]]:
    async def run():
        bridge = Bridge(1)
        inbox = Reading(Mailbox("home").inbox, only=bool) if guest else None
        model = calls("run_in_background", {"project": project, "task": "look"})
        agent = build_agent(model, bridge, mode="read-only", remembered=set(), root=root.parent, projects=(root,),
                            inbox=inbox, unasked=unasked)
        return await served(asyncio.create_task(agent.run("go")), bridge, say)

    return asyncio.run(run())


def test_home_names_a_project_it_can_open_chats_in(tmp_path):
    root = tmp_path / "api"
    said, asked, wanted = home_asks(root, "api")
    assert "it runs in the background" in said and wanted[0].root == root and not wanted[0].guest and not asked
    said, _, wanted = home_asks(root, "/etc")
    assert not wanted and "api" in said


@pytest.mark.parametrize(("say", "starts"), [(YES, 1), (NO, 0)])
def test_in_a_turn_another_chat_started_home_asks_first_and_the_task_is_a_guest(tmp_path, say, starts):
    _, asked, wanted = home_asks(tmp_path / "api", "api", guest=True, say=say)
    assert len(asked) == 1 and len(wanted) == starts
    assert all(task.guest and task.chats is not None for task in wanted)


def test_in_a_turn_a_report_started_home_asks_before_each_chat_and_task(tmp_path):
    _, asked, wanted = home_asks(tmp_path / "api", "api", unasked=True)
    assert len(asked) == 1 and len(wanted) == 1 and not wanted[0].guest
    _, asked, wanted = home_asks(tmp_path / "api", "api", unasked=True, say=NO)
    assert len(asked) == 1 and not wanted


@pytest.mark.parametrize(("chats", "questions"), [(None, 0), (("api 2",), 1)])
def test_a_guest_task_of_home_asks_before_it_reads(tmp_path, chats, questions):
    root = tmp_path / "api"
    (root / "app.py").write_text("old = 1\n")

    async def run():
        bridge = Bridge(1)
        agent = build_member("explorer", bridge, mode=Gate("read-only"), remembered=set(), root=root, guest=True,
                             chats=chats, far=True)
        turn = asyncio.create_task(agent.run("go", model=calls("read_file", {"path": "app.py"})))
        return await served(turn, bridge, YES)

    said, asked, _ = asyncio.run(run())
    assert "old = 1" in said and len(asked) == questions


# ---------------------------------------------------------------- a chat of its own, and the end


def test_one_that_ended_becomes_a_chat_and_leaves_the_panel():
    t = opened(mode="edit")
    task = bg(t, "worker fix the parser")
    t.press("shift+tab").click(("task", task.id))  # the conversation goes up a mode, and the task does not
    assert "a chat of its own" not in t.screen()
    ends(t, task, "it is fixed")
    t.click("to-chat")
    m = t.model
    assert m.session != "s1" and next(c for c in m.others if c.session == "s1").mode == "auto"
    assert m.root == task.root and m.mode == "edit" and m.name == "fix the parser"
    assert m.history == ANSWER and any(e.text == "it is fixed" for e in m.entries) and not m.aside and not m.tasks
    there = next(c for c in m.others if c.session == "s1")
    assert not there.tasks and reports(there)
    t.type("and the lexer").press("enter")
    assert t.model.busy


def test_one_that_only_read_becomes_a_chat_that_only_reads():
    t = opened(mode="edit")
    task = bg(t, "explorer map the code")
    ends(t, task)
    t.click(("task", task.id)).click("to-chat")
    assert t.model.mode == "read-only" and "goes on here in `read-only` mode" in told(t)


def test_you_go_on_talking_with_one_and_no_second_report_comes():
    t = opened()
    task = bg(t, "explorer map the code")
    ends(t, task)
    t.click(("task", task.id)).type("and the tests?").press("enter")
    again = t.model.tasks[0]
    assert again.state == RUNNING and again.run != task.run
    ends(t, again, "two files")
    assert len(reports(t.model)) == 1 and t.model.tasks[0].entries[-1].text == "two files"


def test_closing_says_what_stops():
    t = opened()
    task = bg(t, "explorer map the code")
    assert "1 background task will be stopped" in str(exit_question(t.model))
    t.press("ctrl+n").type("other").press("enter")
    answered(t)
    t.press("alt+up").type("/close").press("enter")
    assert "1 background task will be stopped." in t.screen() and "answer being written" not in t.screen()
    t.press("left", "enter")
    assert task.token.cancelled


@pytest.mark.parametrize(("owes", "paused"), [(False, ""), (True, GOING)])
def test_a_chat_that_comes_back_says_its_tasks_were_stopped_and_goes_on_when_home_waits(owes, paused):
    t = opened(owes=owes)
    bg(t, "explorer map the code")
    kept = record(t.model)
    assert kept is not None
    m = filled(opened(history=ANSWER).model, Left("s1", kept, None))
    assert "its background tasks were stopped" in "".join(e.text for e in m.entries)
    assert m.paused == paused and m.history == ANSWER and m.careful is owes


def test_one_asked_for_after_you_stopped_the_turn_does_not_start():
    t = working()
    t.model.token.cancel()
    assert asks_for(t) is None and not t.model.tasks


def test_clearing_says_what_stops_and_no_report_comes():
    t = opened()
    task = bg(t, "explorer map the code")
    t.type("/clear").press("enter")
    assert "1 background task will" in t.screen()
    t.press("left", "enter")
    assert task.token.cancelled
    ends(t, task)
    assert not t.model.entries and not t.model.history


def test_clearing_answers_the_request_of_a_task_also_with_the_conversation_idle():
    t = opened()
    task = bg(t, "worker fix it")
    t.type("/clear").press("enter")
    future = asyncio.new_event_loop().create_future()
    t.send(Ask(task.run, "permission", "Run command?", "pytest", "", (YES, NO), who="worker", future=future))
    t.press("esc")  # its dialog is over the question, and goes with a no
    later = asyncio.new_event_loop().create_future()
    t.send(Ask(task.run, "permission", "Run command?", "ls", "", (YES, NO), who="worker", future=later))
    cleared = do_clear(t.model)
    assert later.done() and later.result() != YES and not cleared.asks and cleared.idle


def test_from_the_tool_to_the_answer_after_the_report():
    async def script(messages, _info):
        text = repr(messages)
        if messages[0].parts[-1].content == "SUBTASK":
            await asyncio.sleep(0.2)
            yield "THE REPORT"
        elif "THE REPORT" in text:
            assert "<task_output" in text  # as data, which the harness says the user did not write
            yield "the explorer says so"
        elif any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield "it is on its way"
        else:
            args = {"agent": "explorer", "task": "SUBTASK"}
            yield {0: DeltaToolCall("run_in_background", json.dumps(args), tool_call_id="c0")}

    app = chat_app(model=FunctionModel(stream_function=script))

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.idle and m.entries[-1].text == "the explorer says so")

    app.run(autopilot=pilot, headless=True)
    said = [e.text for e in app.model.entries if e.role == "assistant"]
    assert said == ["it is on its way", "the explorer says so"] and app.model.tasks[0].state == "done"
