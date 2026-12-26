"""The files and commands of Home: in a project it names, under the guards of that project."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import Ask, Bridge, Changed
from chat.agent.build import build_agent
from chat.agent.hands import WhoWorks, only_looks
from chat.agent.mailbox import Mailbox
from chat.agent.stream import Reading
from chat.ui.chats import switch
from chat.ui.home import who_works
from chat.ui.state import GOING, Task
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel
from test_chat_home import opened


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    root = tmp_path / "api"
    root.mkdir()
    (root / "app.py").write_text("old = 1\n")
    (root / ".env").write_text("TOKEN=fake-secret-value\n")
    return root


def reply(item, say: str, busy: tuple[str, ...], asked: list[Ask], steps: list) -> None:
    """What the screen does with what the agent put in the queue."""
    if isinstance(item, Ask):
        asked.append(item)
        item.future.set_result(say)
    elif isinstance(item, WhoWorks):
        item.future.set_result(busy)
    else:
        steps.append(item)


async def served(agent, bridge: Bridge, say: str, busy: tuple[str, ...]) -> tuple[str, list[Ask], list]:
    task = asyncio.create_task(agent.run("go"))
    asked, steps = [], []
    while not task.done() or not bridge.queue.empty():
        if bridge.queue.empty():
            await asyncio.sleep(0.01)
            continue
        reply(bridge.queue.get_nowait(), say, busy, asked, steps)
    return (await task).output, asked, steps


def call(root: Path, tool: str, args: dict, *, mode: str = "read-only", guest: bool = False, say: str = "Yes",
         busy: tuple[str, ...] = ()) -> tuple[str, list[Ask], list]:
    """(result, what was asked, the other steps) of one call of Home. A guest turn has the inbox of another chat."""

    async def model(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                yield str(part.content)
                return
        yield {0: DeltaToolCall(tool, json.dumps({"project": "api", **args}), tool_call_id="c1")}

    async def run():
        bridge = Bridge(1)
        agent = build_agent(FunctionModel(stream_function=model), bridge, mode=mode, remembered=set(), root=root.parent,
                            projects=(root,), inbox=Reading(Mailbox("home").inbox, only=bool) if guest else None)
        return await served(agent, bridge, say, busy)

    return asyncio.run(run())


def test_it_reads_a_file_of_the_project_without_asking(project):
    result, asked, _ = call(project, "read_file", {"path": "app.py"})
    assert "old = 1" in result and not asked


def test_an_edit_shows_the_diff_and_the_project_then_changes_the_file(project):
    _, asked, steps = call(project, "edit_file", {"path": "app.py", "old_text": "old", "new_text": "new"})
    assert (project / "app.py").read_text() == "new = 1\n"
    assert str(project) in asked[0].reason and asked[0].preview.lines
    assert [s.path for s in steps if isinstance(s, Changed)] == [str(project / "app.py")]


@pytest.mark.parametrize("mode", ["read-only", "edit", "full"])
def test_a_turn_of_another_chat_cannot_write_whatever_the_mode(project, mode):
    _, asked, _ = call(project, "write_file", {"path": "app.py", "content": "bad"}, mode=mode, guest=True, say="No")
    assert len(asked) == 1 and (project / "app.py").read_text() == "old = 1\n"


def test_a_turn_of_another_chat_asks_before_a_command_in_full(project):
    _, asked, _ = call(project, "run_command", {"command": "touch made"}, mode="full", guest=True, say="No")
    assert asked and not (project / "made").exists()


@pytest.mark.parametrize(("tool", "args"), [("read_file", {"path": ".env"}),
                                        ("run_command", {"command": "cat .env"})])
def test_a_secret_is_not_read(project, tool, args):
    result, _, _ = call(project, tool, args, mode="full", guest=True)
    assert "fake-secret-value" not in result


@pytest.mark.parametrize("name", ["state/tuitela-chat/prefs.json", "state/tuitela-chat/tuitela-own/permissions.json"])
def test_the_settings_are_outside_what_it_writes(project, name):
    target = project.parent / name
    call(project, "write_file", {"path": str(target), "content": "{}"}, mode="full")
    assert not target.exists()


def test_it_does_not_write_outside_the_projects(project):
    call(project, "write_file", {"path": "../loose.txt", "content": "x"}, mode="full")
    assert not (project.parent / "loose.txt").exists()
    result, _, _ = call(project, "read_file", {"project": "nowhere", "path": "a"})
    assert "no such project" in result


def test_what_cannot_be_undone_asks_in_full(project):
    _, asked, _ = call(project, "run_command", {"command": "git push"}, mode="full", say="No")
    assert asked


def test_it_changes_nothing_where_a_chat_works(project):
    result, _, _ = call(project, "write_file", {"path": "app.py", "content": "x"}, mode="full", busy=("fix login",))
    assert "fix login" in result and "worktree" in result and (project / "app.py").read_text() == "old = 1\n"
    result, _, _ = call(project, "read_file", {"path": "app.py"}, busy=("fix login",))
    assert "old = 1" in result


def test_what_can_run_beside_a_chat_at_work(project):
    assert only_looks("git diff --stat", project) and only_looks("cat app.py", project)
    assert not only_looks("git diff --output=x", project) and not only_looks("touch x", project)
    assert not only_looks("git status && touch x", project)


@pytest.mark.parametrize("unfinished", [{"paused": GOING}, {"tasks": (Task("1", "explorer", "look", detached=True),)}],
                         ids=["a turn about to go on", "a sub-agent in the background"])
def test_a_chat_between_turns_still_works_in_its_folder(unfinished):
    t = opened(model=TestModel())
    here = next(c for c in t.model.talks if not c.home)

    async def ask():
        future = asyncio.get_running_loop().create_future()
        who_works(switch(t.model, here.number).set(**unfinished), WhoWorks(1, here.root, future))
        return await future

    assert len(asyncio.run(ask())) == 1


def test_the_screen_says_which_chats_work_in_a_folder():
    t = opened(model=TestModel(), busy=True)

    async def ask():
        future = asyncio.get_running_loop().create_future()
        here = next(c for c in t.model.talks if not c.home)
        who_works(t.model, WhoWorks(1, here.root, future))
        return await future

    assert len(asyncio.run(ask())) == 1
