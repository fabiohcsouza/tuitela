"""Changing the permission mode: at any time, also for the turn that runs."""

import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import NO, Bridge
from chat.ui.state import Chat
from chat.ui.turns import begin
from chat.ui.update import update
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.permissions import PermissionRequest
from test_chat import drive, make_tester

from tuitela import Key


def test_shift_tab_changes_the_mode_while_the_agent_works():
    t = make_tester(busy=True)
    t.press("shift+tab")
    assert t.model.acting_mode == "edit" and "● edit" in t.screen()


def test_the_turn_that_runs_takes_the_new_mode():
    m, stream = begin(Chat(model=TestModel(call_tools=["run_command"])), "run it")
    m = update(m, Key("shift+tab"))  # edit
    m = update(m, Key("shift+tab"))  # auto
    m, asked = drive(m, stream)
    assert asked == [] and m.mode == "auto"


def test_a_turn_of_another_chat_shows_read_only_and_you_can_change_it():
    m, _ = begin(Chat(model=TestModel(call_tools=["run_command"]), mode="full"), "go", guest=True)
    assert m.acting_mode == "read-only"
    m = update(m, Key("shift+tab"))
    assert m.acting_mode == "edit" and m.mode == "edit"


@pytest.mark.parametrize(("tool", "asks"), [("write_file", 0), ("run_command", 1)])
def test_edit_writes_without_asking_and_asks_before_a_command(tmp_path, monkeypatch, tool, asks):
    monkeypatch.chdir(tmp_path)
    m, stream = begin(Chat(root=tmp_path, model=TestModel(call_tools=[tool]), mode="edit"), "go")
    assert len(drive(m, stream, [NO])[1]) == asks


def test_shift_tab_over_a_question_goes_to_its_text_and_keeps_the_mode():
    async def go():
        bridge = Bridge(run=1)
        long = "\n".join(f"reason {n}" for n in range(60))
        task = asyncio.ensure_future(bridge._ask(kind="question", title="Which?", subject=long, reason="",
                                                 options=("a", "b")))
        t = make_tester(run=1, busy=True)
        t.send(await bridge.queue.get())
        t.press("shift+tab")
        assert t.model.mode == "read-only" and t.dialog is not None
        t.press("esc")
        await task

    asyncio.run(go())


def test_shift_tab_works_with_a_permission_on_the_screen():
    async def go():
        bridge = Bridge(run=1)
        request = PermissionRequest(call=None, action="command", subject="make test", reason="")
        task = asyncio.ensure_future(bridge.approve(request, mode="read-only", root=Path("/work/project")))
        t = make_tester(run=1, busy=True)
        t.send(await bridge.queue.get())
        assert "Mode: read-only (shift+tab)" in t.screen()
        t.press("shift+tab")
        assert t.model.mode == "edit" and t.dialog is not None and "Mode: edit" in t.screen()
        t.press("1")
        return (await task).approved and t.model.asks == ()

    assert asyncio.run(go())
