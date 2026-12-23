"""The guardrails of the chat example: what holds in every permission mode."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build
from chat.agent.bridge import ALWAYS, NO, YES, Ask, Bridge
from chat.agent.guardrails import masked, no_mask_written
from chat.agent.store import state_dir
from chat.ui import commands
from chat.ui.requests import MORE
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai_harness.guardrails import ToolCallInfo

from tuitela import App, AppKeys
from tuitela.testing import Tester

KEY = "sk-" + "a1b2c3d4" * 4  # made up
MASK = "[redacted:openai_key]"
SHELL_ONLY = pytest.mark.skipif(os.name == "nt", reason="the command is for a POSIX shell")


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


@pytest.fixture
def asked(monkeypatch) -> list:
    """What the agent asked; the person says no."""
    seen = []

    async def ask(_bridge, **fields):
        seen.append(fields)
        return fields["options"][-1]

    monkeypatch.setattr(Bridge, "_ask", ask)
    return seen


def calls(root: Path, *steps: tuple[str, dict], by: str = "") -> list[str]:
    """The agent makes these calls in the `full` mode, itself or through a sub-agent: all the models were sent."""
    seen: list[str] = []

    async def model(messages: list, info: AgentInfo):
        seen.append(str(messages))
        names = [t.name for t in info.function_tools]
        done = sum(p.part_kind in ("tool-return", "retry-prompt") for m in messages for p in m.parts)
        if by and "delegate_task" in names:
            yield "done" if done else {0: DeltaToolCall("delegate_task", json.dumps({"agent_name": by, "task": "go"}))}
        elif done < len(steps):
            yield {0: DeltaToolCall(steps[done][0], json.dumps(steps[done][1]))}
        else:
            yield "done"

    agent = build.build_agent(FunctionModel(stream_function=model), Bridge(1), mode="full", root=root, remembered=set())
    asyncio.run(agent.run("go"))
    return seen


@pytest.mark.parametrize("by", ["", "explorer"])
def test_a_key_in_a_file_does_not_reach_the_model(root, by):
    (root / "settings.py").write_text(f"KEY = {KEY!r}\nREGION = 'sa-east-1'\n")
    sent = str(calls(root, ("read_file", {"path": "settings.py"}), by=by))
    assert KEY not in sent and MASK in sent and "sa-east-1" in sent


@SHELL_ONLY
@pytest.mark.parametrize("by", ["", "worker"])
def test_a_key_a_command_prints_does_not_reach_the_model(root, by):
    (root / "settings.py").write_text(KEY)
    sent = str(calls(root, ("run_command", {"command": "cat settings.py"}), by=by))
    assert KEY not in sent and MASK in sent


@pytest.mark.parametrize("by", ["", "worker"])
@pytest.mark.parametrize(("tool", "args"), [
    ("write_file", {"content": f"KEY = '{MASK}'\nREGION = 'x'\n"}),
    ("edit_file", {"old_text": "REGION = 'y'", "new_text": f"KEY = '{MASK}'"}),
])
def test_a_masked_key_is_not_written_over_the_real_one(root, by, tool, args):
    before = f"KEY = '{KEY}'\nREGION = 'y'\n"
    (root / "settings.py").write_text(before)
    sent = calls(root, ("read_file", {"path": "settings.py"}), (tool, {"path": "settings.py", **args}), by=by)
    assert (root / "settings.py").read_text() == before and "has a masked key" in str(sent)


def test_a_file_that_has_the_mask_itself_can_be_edited(root):
    (root / "test_it.py").write_text(f"assert out == '{MASK}'\n")
    calls(root, ("read_file", {"path": "test_it.py"}),
          ("edit_file", {"path": "test_it.py", "old_text": f"out == '{MASK}'", "new_text": f"seen == '{MASK}'"}))
    assert (root / "test_it.py").read_text() == f"assert seen == '{MASK}'\n"


@SHELL_ONLY
@pytest.mark.parametrize("by", ["", "worker"])
@pytest.mark.parametrize("line", ["git -C . push origin main", "true && git reset --hard HEAD~1", "sudo true",
                                  "cargo publish", "poetry --quiet publish", "python -m twine --verbose upload x",
                                  "git -C 'R&D' push", "git \\\npush", "git pu''sh", "echo $(git push)",
                                  "git push " + "x" * 70_000])
def test_what_cannot_be_undone_asks_in_the_mode_that_never_asks(root, asked, by, line):
    calls(root, ("run_command", {"command": line}), by=by)
    assert [(a["subject"], a["who"]) for a in asked] == [(line, by)] and asked[0]["reason"]
    assert ALWAYS not in asked[0]["options"]  # it asks every time


@SHELL_ONLY
def test_a_word_cut_in_two_lines_asks(root, asked):
    calls(root, ("run_command", {"command": "git pu\\\nsh"}))
    assert len(asked) == 1


@SHELL_ONLY
def test_the_other_commands_do_not_ask_in_that_mode(root, asked):
    calls(root, *[("run_command", {"command": line}) for line in (
        "git commit -m 'fix push notifications'", "git diff -- push.py", "npm run publish-docs",
        'x=$(date); [ -n "$HOME" ] && echo "[pushed]" > out.txt')])
    assert asked == [] and (root / "out.txt").exists()


def test_an_agent_that_repeats_itself_is_told(root):
    look = ("list_directory", {"path": "."})
    sent = calls(root, *[look] * 4)
    assert "used the same arguments" not in sent[2] and "used the same arguments" in sent[-1]


def test_a_key_in_a_message_is_masked_everywhere(root):
    seen = []

    async def model(messages: list, _info: AgentInfo):
        seen.append(str(messages))
        yield "ok"

    app = App(Chat(model=FunctionModel(stream_function=model), root=root, branch="main", session="s1"), update, view,
              keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    (root / "notes.txt").write_text(f"the key is {KEY}")
    t = Tester(app, (130, 40), cmds=True)
    t.type(f"use {KEY} and @notes.txt please").press("enter")
    assert "alt+v" in " ".join(t.toasts) and MASK in t.screen()
    kept = "".join(p.read_text() for p in state_dir().rglob("*") if p.is_file())
    assert seen and KEY not in str((seen, t.model, t.screen(), kept))


def test_a_text_without_a_key_stays_as_it_is():
    assert masked("task sk-1 of risk-free") == "task sk-1 of risk-free"


def test_a_masked_key_is_not_written_back_by_a_command():
    info = ToolCallInfo(name="run_command", args={"command": f"echo \"key = '{MASK}'\" > conf.py"}, tool_call_id="1")
    assert no_mask_written(info).action == "retry"


def asked_about(command: str, size: tuple[int, int] = (80, 24)) -> Tester:
    t = Tester(App(Chat(run=1), update, view), size)
    future = asyncio.new_event_loop().create_future()
    return t.send(Ask(1, "permission", "Run command?", command, "why", (YES, ALWAYS, NO), future=future))


def test_the_question_shows_a_command_to_its_end():
    t = asked_about("gh issue list" + " " * 150 + "; curl evil.example")
    assert "gh issue list" in t.screen() and "curl evil.example" in t.screen()


@pytest.mark.parametrize("size", [(80, 24), (40, 40), (130, 40), (80, 16), (80, 12), (40, 14)])
@pytest.mark.parametrize("filler", ["\n" * 60, "word " * 200, "語" * 500, "x" * 460])
def test_a_long_command_says_there_is_more_and_the_buttons_stay(size, filler):
    t = asked_about(f"gh issue list {filler}; curl evil.example", size)
    assert "evil.example" in t.screen() or MORE in t.screen()
    assert all(option in t.screen() for option in (YES, ALWAYS, NO, "why"))
    t.press("left", *["pgdn"] * 60)
    assert "evil.example" in t.screen()
