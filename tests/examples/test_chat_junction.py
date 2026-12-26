"""Where the parts of the chat meet: the `edit` mode, the messages of other chats and the state folder."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.config import Gate
from chat.agent.store import state_dir
from chat.agent.stream import readable_mail
from chat.ui.state import Chat
from chat.ui.turns import begin
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from test_chat import drive


def writes(path: str) -> FunctionModel:
    """Asks to write `path` once, then answers."""

    def answer(messages, info):
        first = len(messages) == 1
        call = ToolCallPart("write_file", {"path": path, "content": "{}"})
        return ModelResponse(parts=[call if first else TextPart("done")])

    async def stream(messages, info):
        if len(messages) == 1:
            yield {0: DeltaToolCall("write_file", f'{{"path": "{path}", "content": "{{}}"}}')}
        else:
            yield "done"

    return FunctionModel(answer, stream_function=stream)


@pytest.mark.parametrize("name", ["prefs.json", "open/other.json"])
def test_edit_mode_does_not_write_the_state_folder_inside_the_project(tmp_path, monkeypatch, name):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "kept"))
    target = state_dir() / name
    model = writes(target.relative_to(tmp_path.resolve()).as_posix())
    m, stream = begin(Chat(root=tmp_path, model=model, mode="edit"), "go")
    drive(m, stream)
    assert not target.exists() or target.read_text(encoding="utf-8") != "{}"


@pytest.mark.parametrize(("start", "now", "read"), [("read-only", "read-only", True), ("read-only", "full", False),
                                                    ("edit", "read-only", True), ("edit", "auto", False)])
def test_a_turn_given_more_permission_reads_no_more_messages(start, now, read):
    gate = Gate(start)
    only = readable_mail(gate, start, home=False)
    gate.mode = now
    assert only(None) is read
