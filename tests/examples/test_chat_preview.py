import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import NO, YES, Ask, Bridge
from chat.agent.preview import SHOWN_LINES, preview
from chat.ui.requests import MORE
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ModelRequest, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from test_chat import drive, send

from tuitela import App
from tuitela.testing import Tester

CLOSED = ("**/auth.json*",)


def seen(root: Path, tool: str = "edit_file", pending=None, **args):
    return preview(tool, {"path": "a.txt", **args}, root, CLOSED, pending or {})


def signs(change) -> list[str]:
    return [f"{sign}{line.split(maxsplit=2)[-1]}" for sign, line in change.lines if sign in "+-"]


def test_an_edit_shows_every_replacement_with_line_numbers_and_writes_nothing(tmp_path):
    (tmp_path / "a.txt").write_text("one\ntwo\nthree\n")
    change = seen(tmp_path, replacements=[{"old_text": "one", "new_text": "1"}, {"old_text": "three", "new_text": "3"}])
    assert change.summary == "+2 -2" and signs(change) == ["-one", "+1", "-three", "+3"]
    assert ("+", "3 + 3") in change.lines and change.after == b"1\ntwo\n3\n"
    assert (tmp_path / "a.txt").read_text() == "one\ntwo\nthree\n"


def test_a_new_file_and_an_overwrite(tmp_path):
    change = seen(tmp_path, "write_file", content="x\ny\n")
    assert change.summary == "new file · +2 -0" and not (tmp_path / "a.txt").exists()
    (tmp_path / "a.txt").write_text("old\n")
    assert signs(seen(tmp_path, "write_file", content="new\n")) == ["-old", "+new"]


def test_what_cannot_be_shown_says_so(tmp_path):
    (tmp_path / "a.txt").write_text("a a\n")
    assert "2 times" in seen(tmp_path, old_text="a", new_text="b").note
    assert "not found" in seen(tmp_path, old_text="z", new_text="b").note
    (tmp_path / "a.txt").write_bytes(b"\0\1")
    assert "binary" in seen(tmp_path, old_text="z", new_text="b").note
    change = seen(tmp_path, "write_file", content="text")
    assert "binary" in change.note and not change.lines
    for name in ("auth.json", ".env", "../outside"):
        refused = seen(tmp_path, "write_file", path=name, content="x")
        assert "refuse" in refused.note and not refused.lines


def test_keys_are_masked_and_a_long_diff_says_how_much_is_left_out(tmp_path):
    key = "ghp_" + "a1B2" * 9
    (tmp_path / "a.txt").write_text(f"token = {key}\n")
    assert key not in str(seen(tmp_path, "write_file", content="token = none\n").lines)
    change = seen(tmp_path, "write_file", content="n\n" * (SHOWN_LINES + 50))
    assert len(change.lines) == SHOWN_LINES + 1 and "not shown" in change.lines[-1][1]


def test_the_dialog_shows_the_diff_and_keeps_the_buttons(tmp_path):
    (tmp_path / "a.txt").write_text("before\n" * 40)
    change = seen(tmp_path, "write_file", content="after\n" * 40)

    async def shown() -> str:
        future = asyncio.get_running_loop().create_future()
        t = Tester(App(Chat(run=1, root=tmp_path, branch="main"), update, view), (80, 30))
        t.send(Ask(1, "permission", "Change file?", "a.txt", "why", (YES, NO), preview=change, future=future))
        return t.screen()

    screen = asyncio.run(shown())
    assert "+40 -40" in screen and "1 - before" in screen and MORE in screen
    assert YES in screen and NO in screen


def calls_model(*calls: tuple[str, dict]):
    """One answer with these calls, then a text."""

    async def answer(messages, info):
        if any(isinstance(p, ToolReturnPart) for m in messages if isinstance(m, ModelRequest) for p in m.parts):
            yield "done"
            return
        yield {i: DeltaToolCall(name, json.dumps(args), tool_call_id=f"c{i}") for i, (name, args) in enumerate(calls)}

    return FunctionModel(stream_function=answer)


def test_a_file_changed_after_the_diff_is_not_written(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("one\n")
    model = calls_model(("write_file", {"path": "a.txt", "content": "two\n"}))
    _m, stream = send(Chat(root=tmp_path, model=model), "go")

    async def go():
        async for msg in stream():
            if isinstance(msg, Ask):
                assert msg.preview.summary == "+1 -1"
                path.write_text("someone else\n")  # while the person reads
                msg.future.set_result(YES)

    asyncio.run(go())
    assert path.read_text() == "someone else\n"


def test_two_edits_of_one_file_in_one_answer_are_both_shown_and_written(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("one\ntwo\n")
    model = calls_model(("edit_file", {"path": "a.txt", "old_text": "one", "new_text": "1"}),
                        ("edit_file", {"path": "a.txt", "old_text": "two", "new_text": "2"}))
    m, stream = send(Chat(root=tmp_path, model=model), "go")
    m, asked = drive(m, stream, [YES, YES])
    assert [a.preview.summary for a in asked] == ["+1 -1", "+1 -1"] and path.read_text() == "1\n2\n"


def test_the_bridge_keeps_nothing_of_a_refused_write():
    assert Bridge(1).shown == {}
