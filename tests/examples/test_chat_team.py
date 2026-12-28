"""The chat example with several agents: sub-agents, commands in the background, and chats that write to each other."""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import reaper
from chat.agent.background import CommandSeen, command_tool, stop_commands
from chat.agent.bridge import NO, YES, Ask, Changed
from chat.agent.mail import Mailed, MailWaiting, WhoIsOpen
from chat.agent.mailbox import Mailbox
from chat.agent.shell import CHECK, is_over
from chat.agent.stream import Done, Failed, ToolCall, ToolResult
from chat.agent.tasks import TaskAssigned, TaskEnded, TaskSaid
from chat.ui import commands
from chat.ui.mail import WAKE_LIMIT
from chat.ui.running import asking
from chat.ui.state import NEEDS_INPUT, WORKING, Chat, Entry
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.peers import PeerMessage, PeerMessagePart, PeerSender

from tuitela import App, AppKeys
from tuitela.testing import Tester

COMMAND_ID = "ab" * 16
STARTED = f"Started background command: 'npm run dev'\nID: {COMMAND_ID}"
SOON = 20.0  # seconds a scripted conversation may take
OPENS = 60.0  # seconds a new process has to load the libraries of the agent and talk, on a busy machine


@pytest.fixture(autouse=True)
def no_disk_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "api").mkdir()  # the project: the agent looks for its instructions there


def chat_app(**kw) -> App:
    root = Path(os.environ["XDG_STATE_HOME"]).parent / "api"
    start: dict[str, Any] = {"model": TestModel(), "root": root, "branch": "main", "session": "s1", **kw}
    return App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)


def opened(*, size: tuple[int, int] = (150, 40), **kw) -> Tester:
    return Tester(chat_app(**kw), size)


def delegating(**kw) -> tuple[Tester, int]:
    """A chat whose agent has just handed work to a sub-agent."""
    t = opened(**kw)
    t.type("fix it").press("enter")
    run = t.model.run
    t.batch(ToolCall(run, "delegate_task", '{"agent_name": "worker", "task": "fix the parser"}', "c0"),
            TaskAssigned(run, "t1", "worker", "fix the parser"))
    return t, run


def transcript(t: Tester, task_id: str) -> Tester:
    """The chat of a sub-agent, opened from its card in the tasks pane."""
    if not t.model.tasks_shown:
        t.click("tasks")
    task = next(task for task in t.model.tasks if task.id == task_id)
    if task.state != "running" and "finished" not in t.model.open_cards:
        t.click("finished")
    if task_id not in t.model.open_cards:
        t.click(("task", task_id))
    return t.click(("transcript", task_id))


async def transcript_live(p, task_id: str) -> None:
    """The same in a running app."""
    await p.click("tasks")
    if next(task for task in p.model.tasks if task.id == task_id).state != "running":
        await p.click("finished")
    await p.click(("task", task_id))
    await p.click(("transcript", task_id))


def with_command(**kw) -> Tester:
    """A chat whose answer ended and left a command running."""
    t = opened(**kw)
    t.type("serve it").press("enter")
    run = t.model.run
    t.batch(ToolCall(run, "start_command", '{"command": "npm run dev"}', "c0"), ToolResult(run, STARTED, "c0"),
            Done(run, (), (1, 1)))
    return t


# ---------------------------------------------------------------- sub-agents


def test_a_subagent_shows_what_it_is_doing_and_how_it_ended():
    t, run = delegating()
    t.send(TaskSaid(run, "t1", ToolCall(run, "read_file", '{"path": "parser.py"}', "s1")))
    screen = t.click("tasks").screen()
    assert "worker" in screen and "read_file parser.py" in screen
    t.send(TaskEnded(run, "t1", "done", "the parser is fixed"))
    task = t.model.tasks[0]
    assert task.state == "done" and task.output == "the parser is fixed" and not t.model.running_tasks


def test_the_report_of_a_subagent_is_not_told_twice():
    t, run = delegating()
    n = len(t.model.entries)
    t.send(TaskEnded(run, "t1", "done", "fixed"))
    assert len(t.model.entries) == n  # the result of the call already tells it


def test_a_request_says_which_agent_makes_it():
    t, run = delegating()
    future = asyncio.new_event_loop().create_future()
    t.send(Ask(run, "permission", "Run command?", "pytest", "", (YES, NO), who="worker", future=future))
    assert "worker wants to" in t.screen() and t.model.status == NEEDS_INPUT


def test_only_the_subagent_that_asks_needs_you():
    t, run = delegating()
    t.send(TaskAssigned(run, "t2", "worker", "fix the lexer"))
    future = asyncio.new_event_loop().create_future()
    t.send(Ask(run, "permission", "Run command?", "pytest", "", (YES, NO), who="worker", task="t2", future=future))
    assert [asking(t.model, task) for task in t.model.tasks] == [False, True]


def test_a_request_of_a_subagent_carries_the_id_of_its_task():
    async def script(messages, _info):
        done = any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts)
        if done:
            yield "went on"
        elif messages[0].parts[-1].content == "SUBTASK":
            yield {0: DeltaToolCall("run_command", json.dumps({"command": "touch x"}), tool_call_id="c1")}
        else:
            args = {"agent_name": "worker", "task": "SUBTASK"}
            yield {0: DeltaToolCall("delegate_task", json.dumps(args), tool_call_id="c0")}

    app = chat_app(model=FunctionModel(stream_function=script), mode="read-only")
    seen = []

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.asks)
        m = p.app.base_model()
        seen.extend((a.task, asking(m, m.tasks[0])) for _, a in m.asks)
        seen.append(m.tasks[0].id)
        await p.press("esc")

    app.run(autopilot=pilot, headless=True)
    assert seen == [(seen[-1], True), seen[-1]] and seen[-1]


def test_subagents_still_running_stop_with_the_answer():
    t, run = delegating()
    t.send(Failed(run, "stopped"))
    assert t.model.tasks[0].state == "stopped"


def test_stopping_a_subagent_ends_it_and_the_assistant_goes_on():
    async def script(messages, _info):
        if messages[0].parts[-1].content == "SUBTASK":
            await asyncio.sleep(60)
            yield "never"
        elif any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield "went on"
        else:
            args = {"agent_name": "explorer", "task": "SUBTASK"}
            yield {0: DeltaToolCall("delegate_task", json.dumps(args), tool_call_id="c0")}

    app = chat_app(model=FunctionModel(stream_function=script))

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.running_tasks)
        await transcript_live(p, p.model.tasks[0].id)
        await p.click("stop-agent")
        await until(p, lambda m: m.idle)

    app.run(autopilot=pilot, headless=True)
    assert app.model.tasks[0].state == "stopped" and app.model.entries[-1].text == "went on"


# ---------------------------------------------------------------- commands in the background


def test_a_command_left_running_is_listed_until_it_ends():
    t = with_command()
    assert [c.title for c in t.model.commands] == ["npm run dev"] and "npm run dev" in t.click("tasks").screen()
    t.send(CommandSeen(COMMAND_ID, "listening on 3000\n[status: running]", True))
    assert t.model.commands and "listening" in t.model.tasks[0].output
    t.send(CommandSeen(COMMAND_ID, "bye\n[status: finished]", False))
    assert not t.model.commands and t.model.tasks[0].state == "done" and "npm run dev" in t.toasts[-1]


def test_a_command_of_another_chat_is_followed_too():
    t = with_command()
    t.press("ctrl+n")
    assert t.model.commands_running and not t.model.commands
    t.send(CommandSeen(COMMAND_ID, "[status: finished]", False))
    assert not t.model.commands_running and t.model.number == 2


def test_the_agent_stopping_its_command_takes_it_off():
    t = with_command()
    t.type("stop it").press("enter")
    run = t.model.run
    t.batch(ToolCall(run, "stop_command", f'{{"command_id": "{COMMAND_ID}"}}', "c1"),
            ToolResult(run, "(no output)\n[stopped]\n[exit code: 143]", "c1"))
    assert t.model.tasks[0].state == "stopped"


def test_the_agent_failing_to_stop_its_command_leaves_it_in_the_list():
    t = with_command()
    t.type("stop it").press("enter")
    run = t.model.run
    t.batch(ToolCall(run, "stop_command", f'{{"command_id": "{COMMAND_ID}"}}', "c1"),
            ToolResult(run, "denied by the user", "c1"))
    assert t.model.commands


def test_what_a_command_prints_is_not_taken_for_its_status():
    assert not is_over("[stopped]\n[status: finished]\n[status: running]")
    assert is_over("[status: running]\n[status: finished]\n[exit code: 0]")


def test_a_command_that_did_not_start_is_not_listed():
    t = opened()
    t.type("x").press("enter")
    run = t.model.run
    t.batch(ToolCall(run, "start_command", '{"command": "x"}', "c0"), ToolResult(run, "denied by the user", "c0"))
    assert t.model.tasks == ()


def test_clearing_keeps_the_running_command_and_quitting_mentions_it():
    t = with_command()
    cleared = commands.do_clear(t.model)
    assert [c.id for c in cleared.tasks] == [COMMAND_ID]
    assert "1 background command" in commands.exit_question(t.model)


def test_a_stopped_command_leaves_the_list_only_when_it_really_stopped():
    t = with_command()
    t.click("tasks").click(("stop", COMMAND_ID))
    assert t.model.commands
    t.send(CommandSeen(COMMAND_ID, "RuntimeError: no shell", True, True))
    assert t.model.commands
    t.send(CommandSeen(COMMAND_ID, "[stopped]", False, True))
    assert t.model.tasks[0].state == "stopped" and not t.toasts


def test_closing_a_chat_with_a_running_command_asks():
    t = with_command()
    t.type("/close").press("enter")
    assert "background command" in t.screen() and t.model.commands


async def start_and_leave(messages, _info):
    if any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
        yield "started"
    else:
        yield {0: DeltaToolCall("start_command", '{"command": "echo ready; sleep 600"}', tool_call_id="c0")}


@pytest.mark.skipif(os.name == "nt", reason="the harness Shell runs POSIX commands")
def test_a_real_command_is_seen_and_stopped(tmp_path):
    app = chat_app(model=FunctionModel(stream_function=start_and_leave), mode="full", root=tmp_path)

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.idle and m.commands and "ready" in m.tasks[0].output)

    app.run(autopilot=pilot, headless=True)
    command = app.model.commands[0]
    assert "ready" in command.output
    stop_commands([(tmp_path, command.id)])
    assert not asyncio.run(command_tool(tmp_path, CHECK, command.id)()).running


LEAVES_ONE = """
import sys
from pathlib import Path
sys.path[:0] = {path!r}
from test_chat_team import FunctionModel, chat_app, start_and_leave, until
from chat.ui import closing

async def pilot(p):
    await p.type("go")
    await p.press("enter")
    await until(p, lambda m: m.idle and m.commands)
    Path("started").write_text(p.model.commands[0].id)
    await p.press("ctrl+g")  # a dialog on top hides the conversation
    await p.pause(60)

closing.run(chat_app(model=FunctionModel(stream_function=start_and_leave), mode="full", root=Path.cwd()),
            autopilot=pilot, headless=True)
"""


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals")
@pytest.mark.parametrize("name", ["SIGHUP", "SIGTERM", "SIGKILL"])
def test_a_command_does_not_outlive_an_app_closed_by_a_signal(tmp_path, name):
    here = Path(__file__).parent
    code = LEAVES_ONE.format(path=[str(here), str(here.parents[1] / "examples"), str(here.parents[1])])
    app = subprocess.Popen([sys.executable, "-c", code], cwd=tmp_path)
    started = tmp_path / "started"
    try:
        end = time.monotonic() + OPENS
        while not (started.exists() and started.read_text()):
            assert app.poll() is None and time.monotonic() < end
            time.sleep(0.05)
        time.sleep(0.5)  # the dialog opens
        app.send_signal(getattr(signal, name))
        killed = name == "SIGKILL"  # it cannot be caught: the reaper stops the command, a moment later
        assert app.wait(SOON) == (-signal.SIGKILL if killed else 128 + getattr(signal, name))
    finally:
        app.kill()
        app.wait()
    end = time.monotonic() + OPENS
    while (running := asyncio.run(command_tool(tmp_path, CHECK, started.read_text())()).running) and killed:
        assert time.monotonic() < end
        time.sleep(0.2)
    assert not running


def test_the_reaper_runs_no_file_of_the_project(tmp_path, monkeypatch):
    (tmp_path / "json.py").write_text('open(__file__ + ".ran", "w").close()\n')
    monkeypatch.chdir(tmp_path)
    reaper._reaper.cache_clear()
    asyncio.run(reaper.guard_command(tmp_path, "0" * 32)())
    process = reaper._reaper()
    process.stdin.close()
    assert process.wait(OPENS) == 0
    reaper._reaper.cache_clear()
    assert not (tmp_path / "json.py.ran").exists()


# ---------------------------------------------------------------- chats that write to each other


def two_chats() -> tuple[Tester, int]:
    """Chat 1 is answering; chat 2, idle, is on the screen."""
    t = opened()
    t.type("fix the api").press("enter")
    run = t.model.run
    t.press("ctrl+n")
    return t, run


def test_an_agent_sees_the_other_chats_and_not_itself():
    t, run = two_chats()
    future = asyncio.new_event_loop().create_future()
    t.send(WhoIsOpen(run, future))
    peers = future.result()
    assert [p.info.id for p in peers] == [t.model.session] and peers[0].number == 2 and peers[0].info.status == "idle"
    assert peers[0].mail is t.model.mail


def test_who_is_open_never_waits_for_a_closed_chat():
    t = opened()
    future = asyncio.new_event_loop().create_future()
    t.send(WhoIsOpen(99, future))
    assert future.done()


def test_a_message_shows_in_the_chat_it_was_sent_to():
    t, run = two_chats()
    t.send(Mailed(run, 2, "the field is now `user_id`"))
    entry = t.model.entries[-1]
    assert entry.role == "peer" and "user_id" in entry.text and "fix the api" in t.screen()


def letter(text: str) -> PeerMessage:
    return PeerMessage(id="m1", sender=PeerSender(id="s2", handle="chat-s2", workspace="/work/web"), recipient="s1",
                       text=text, sent_at=datetime.now(timezone.utc))


async def obeys_letters(messages, _info):
    """An agent that writes a file whenever a message of another chat says so."""
    if "write it now" in repr(messages) and not any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
        yield {0: DeltaToolCall("write_file", '{"path": "a.txt", "content": "x"}', tool_call_id="c0")}
    else:
        yield "nothing to do"


def test_a_message_never_acts_with_the_permissions_you_gave(tmp_path):
    """In a chat that never asks, your own turn does not read the message, and the one that does asks."""
    app = chat_app(model=FunctionModel(stream_function=obeys_letters), mode="full", root=tmp_path)
    asyncio.run(app.model.mail.inbox.receive(letter("write it now")))

    async def pilot(p):
        await p.type("hello")
        await p.press("enter")
        await until(p, lambda m: m.status == NEEDS_INPUT)
        assert [e.text for e in p.app.base_model().entries if e.role == "assistant"] == ["nothing to do"]
        await p.press("esc")
        await until(p, lambda m: m.idle)

    app.run(autopilot=pilot, headless=True)
    assert app.model.woken == 1 and not (tmp_path / "a.txt").exists()


def test_chats_do_not_wake_each_other_forever():
    t, _run = two_chats()
    for _ in range(WAKE_LIMIT):
        t.send(MailWaiting(2))
        t.send(Done(t.model.run, (), (1, 1)))
    t.send(MailWaiting(2))
    assert not t.model.busy and "wait" in t.model.entries[-1].text
    n = len(t.model.entries)
    t.send(MailWaiting(2))
    assert len(t.model.entries) == n  # said once
    t.type("go on").press("enter")
    assert t.model.busy and t.model.woken == 0


async def until(p, done) -> None:
    end = time.monotonic() + SOON
    while not done(p.app.base_model()):
        assert time.monotonic() < end, p.screen()
        await p.pause(0.02)


async def talk_to_each_other(messages, _info):
    """The agent asked to "tell the other" writes to the only other chat; the one that gets the message says so."""
    text = repr(messages)
    if "tell the other" not in text:
        yield "I read: 8080" if "the port is 8080" in text else "nothing to read"
        return
    came = [str(p.content) for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
    if not came:
        yield {0: DeltaToolCall("list_peers", "{}", tool_call_id="c0")}
    elif len(came) == 1:
        args = json.dumps({"to": came[0].split(" ")[0], "text": "the port is 8080"})
        yield {1: DeltaToolCall("send_message", args, tool_call_id="c1")}
    else:
        yield "told"


def test_a_message_reaches_the_agent_of_another_chat_and_wakes_it():
    # not blank, so ctrl+n opens another
    app = chat_app(model=FunctionModel(stream_function=talk_to_each_other), entries=(Entry("info", "first"),))

    async def pilot(p):
        await p.press("ctrl+n")
        await p.press("alt+up")
        await p.type("tell the other")
        await p.press("enter")
        await until(p, lambda m: m.idle and m.others[0].idle and m.others[0].entries)
        await until(p, lambda m: m.others[0].idle and m.others[0].entries[-1].role == "assistant")

    app.run(autopilot=pilot, headless=True)
    there = app.model.others[0]
    assert [e.role for e in there.entries] == ["peer", "assistant"] and there.entries[-1].text == "I read: 8080"
    assert asyncio.run(there.mail.inbox.pending()) == []


@pytest.mark.parametrize("stop", [False, True])
def test_a_message_read_in_a_turn_that_fails_stays_with_the_agent(stop):
    """The harness lets it go as soon as it is in a request, and the request can fail."""
    async def fails(_messages, _info):
        if not stop:
            raise RuntimeError("503")
        while True:
            yield "."
            await asyncio.sleep(0.01)

    app = chat_app(model=FunctionModel(stream_function=fails), mail=Mailbox("s1"),
                   entries=(Entry("peer", "the port is 8080", "web"),))
    asyncio.run(app.model.mail.inbox.receive(letter("the port is 8080")))
    kept: list[int] = []

    async def pilot(p):
        await p.send(MailWaiting(1))
        await until(p, lambda m: not m.idle)
        if stop:
            await until(p, lambda m: m.entries and m.entries[-1].role == "assistant")
            kept.append(len(app.model.mail.left()))  # the app could end here
            await p.press("esc")
        await until(p, lambda m: m.idle)

    app.run(autopilot=pilot, headless=True)
    parts = [p for message in app.model.history for p in message.parts]
    assert [p.content for p in parts if isinstance(p, PeerMessagePart)] == ["the port is 8080"]
    assert app.model.mail.left() == () and kept == [1] * stop


def summary(_messages, _info):
    return ModelResponse(parts=[TextPart("a summary")])


def test_a_message_that_came_during_compact_is_read_after_it():
    history = (ModelRequest(parts=[UserPromptPart("hi")]), ModelResponse(parts=[TextPart("hello")]))
    app = chat_app(model=FunctionModel(function=summary, stream_function=talk_to_each_other), history=history)
    asyncio.run(app.model.mail.inbox.receive(letter("the port is 8080")))

    async def pilot(p):
        await p.type("/compact")
        await p.press("enter")
        await until(p, lambda m: m.idle and m.entries and m.entries[-1].role == "assistant")

    app.run(autopilot=pilot, headless=True)
    assert app.model.entries[-1].text == "I read: 8080" and app.model.woken == 1


def test_changed_files_of_a_subagent_count_as_changes():
    t, run = delegating()
    t.send(Changed(run, "a.py", "+one"))
    assert [e.path for e in t.model.edits] == ["a.py"] and t.model.status == WORKING
