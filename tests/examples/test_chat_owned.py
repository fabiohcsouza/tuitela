"""Each background task that edits owns the files it was given: it writes no others, and nobody writes them while it
runs."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent.bridge import Bridge
from chat.agent.build import build_member
from chat.agent.owned import Owner, overlap, refusal
from chat.ui.state import RUNNING
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from test_chat_background import asks_for, ends, refuses, working
from test_chat_team import no_disk_writes

__all__ = ["no_disk_writes"]


def test_writes_only_inside_its_own_files(tmp_path: Path) -> None:
    mine = Owner(me="a", files=("a.py", "pkg"))
    assert not refusal(mine, tmp_path, "write_file", "a.py")
    assert not refusal(mine, tmp_path, "edit_file", "pkg/deep/b.py")
    assert refusal(mine, tmp_path, "write_file", "b.py")
    assert refusal(mine, tmp_path, "write_file", "pkg/../b.py")


def test_a_task_with_no_files_writes_nothing(tmp_path: Path) -> None:
    assert refusal(Owner(me="a", files=()), tmp_path, "write_file", "a.py")


def test_the_folders_above_its_file_can_be_made(tmp_path: Path) -> None:
    mine = Owner(me="a", files=("pkg/deep/a.py",))
    assert not refusal(mine, tmp_path, "create_directory", "pkg/deep")
    assert refusal(mine, tmp_path, "create_directory", "other")


def test_nobody_writes_what_another_task_holds(tmp_path: Path) -> None:
    claims = {"a": (tmp_path, ("a.py",))}
    assert refusal(Owner(claims), tmp_path, "write_file", "a.py")  # the assistant
    assert refusal(Owner(claims, me="b"), tmp_path, "edit_file", "a.py")
    assert not refusal(Owner(claims, me="a", files=("a.py",)), tmp_path, "write_file", "a.py")
    assert not refusal(Owner(claims), tmp_path, "write_file", "b.py")


def test_two_lists_that_cross_do_not_both_start(tmp_path: Path) -> None:
    claims = {"a": (tmp_path, ("pkg",))}
    assert overlap(tmp_path, ("pkg/a.py",), claims)
    assert overlap(tmp_path, ("../x",), {})  # outside the project
    assert not overlap(tmp_path, ("docs",), claims)


def writes(*paths: str) -> FunctionModel:
    """Writes each, then says what it heard."""

    async def model(messages: list, info: object):
        done = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
        if len(done) < len(paths):
            args = json.dumps({"path": paths[len(done)], "content": "x"})
            yield {0: DeltaToolCall("write_file", args, tool_call_id=f"c{len(done)}")}
        else:
            yield "; ".join(str(p.content) for p in done)

    return FunctionModel(stream_function=model)


def test_the_worker_is_held_to_its_files_by_its_tools(tmp_path: Path) -> None:
    worker = build_member("worker", Bridge(1), mode="full", remembered=set(), root=tmp_path,
                          owner=Owner(me="a", files=("a.py",)))
    with worker.override(model=writes("a.py", "b.py")):
        answer = asyncio.run(worker.run("go")).output
    assert (tmp_path / "a.py").exists()
    assert not (tmp_path / "b.py").exists()
    assert "not yours" in answer


def test_a_second_task_on_the_same_files_does_not_start() -> None:
    t = working()
    assert asks_for(t, "one", "worker", files=("a.py",)) == ""
    assert "a.py" in asks_for(t, "two", "worker", files=("a.py",))
    assert t.model.claims.keys() == {t.model.tasks[0].id}


def test_the_files_are_free_again_when_the_task_ends() -> None:
    t = working()
    asks_for(t, "one", "worker", files=("a.py",))
    task = t.model.tasks[0]
    assert task.state == RUNNING
    ends(t, task)
    assert not t.model.claims


def test_your_own_task_has_no_limit_of_files() -> None:
    t = working()
    refuses(t, "fix it")
    assert t.model.tasks[0].files is None
    assert not t.model.claims
