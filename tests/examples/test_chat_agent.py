"""The chat of a sub-agent, in a window over the conversation: what it shows, writing to it, and the copy of the
conversation it can start with."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent.copied import WITH, without_thinking
from chat.agent.stream import Delta, Done, Failed, Thought, ToolCall, ToolResult
from chat.agent.tasks import TaskEnded, TaskSaid
from chat.ui.commands import exit_question
from chat.ui.state import WORKING
from pydantic_ai.messages import ModelResponse, TextPart, ThinkingPart, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from test_chat_team import chat_app, delegating, no_disk_writes, transcript, transcript_live, until

__all__ = ["no_disk_writes"]  # a fixture of the other file, for these tests too


def says(t, run, *said):
    return t.batch(*(TaskSaid(run, "t1", msg) for msg in said))


def test_a_subagent_opens_as_a_chat_with_all_it_said():
    t, run = delegating()
    says(t, run, Thought(run, "let me look"), ToolCall(run, "read_file", '{"path": "parser.py"}', "s1"),
         ToolResult(run, "def parse(): ...", "s1"), Delta(run, "the parser "), Delta(run, "is fine"))
    transcript(t, "t1")
    assert [e.role for e in t.model.agent.entries] == ["peer", "thinking", "tool", "assistant"]
    screen = t.screen()
    for part in ("fix the parser", "read_file", "parser.py", "def parse()", "the parser is fine", "■ stop"):
        assert part in screen
    assert t.focus == ("aside", "draft")


def test_the_report_shows_once_in_its_chat():
    t, run = delegating()
    says(t, run, Delta(run, "all good"))
    t.send(TaskEnded(run, "t1", "done", "all good"))
    assert [e.text for e in t.model.tasks[0].entries] == ["fix the parser", "all good"]
    t, run = delegating()
    t.send(TaskEnded(run, "t1", "failed", "no such file"))
    assert t.model.tasks[0].entries[-1].role == "error"


def test_the_keys_of_the_window_do_not_reach_the_conversation_under_it():
    t, run = delegating()
    t.send(Thought(run, "under"))
    says(t, run, Thought(run, "over"))
    transcript(t, "t1").press("ctrl+o")
    assert t.model.agent.entries[-1].open and not t.model.entries[-1].open
    t.press("esc")
    assert t.model.aside is None and t.model.busy and t.focus == ("draft",)
    transcript(t, "t1").click((0, 0))
    assert t.model.aside is None


async def explorer_that_talks(messages, _info):
    """The assistant gives one task; the explorer answers it, and then whatever you write."""
    last = messages[-1].parts[-1]
    if messages[0].parts[-1].content == "SUBTASK":
        yield "you said: " + last.content if last.content != "SUBTASK" else "THE REPORT"
    elif isinstance(last, ToolReturnPart):
        yield "went on"
    else:
        yield {0: DeltaToolCall("delegate_task", json.dumps({"agent_name": "explorer", "task": "SUBTASK"}),
                                tool_call_id="c0")}


def test_you_go_on_talking_with_a_subagent_after_its_work():
    app = chat_app(model=FunctionModel(stream_function=explorer_that_talks))

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.idle and m.tasks)
        await transcript_live(p, p.model.tasks[0].id)
        for text in ("one", "two"):
            await p.type(text)
            await p.press("enter")
            await until(p, lambda m, text=text: m.agent.entries[-1].text == f"you said: {text}" and not m.turns_aside)

    app.run(autopilot=pilot, headless=True)
    said = [e.text for e in app.model.agent.entries]
    assert said == ["SUBTASK", "THE REPORT", "one", "you said: one", "two", "you said: two"]
    assert app.model.entries[-1].text == "went on" and app.model.agent.state == "done"
    prompts = [p.content for m in app.model.agent.history for p in m.parts if isinstance(p, UserPromptPart)]
    assert prompts == ["SUBTASK", "one", "two"]


def test_what_you_write_reaches_a_subagent_at_work():
    go_on = asyncio.Event()

    async def script(messages, _info):
        text = repr(messages)
        if messages[0].parts[0].content == "SUBTASK":  # what you write can come with it, in the same request
            if len(messages) == 1:
                await go_on.wait()
                yield {0: DeltaToolCall("list_directory", json.dumps({"path": "."}), tool_call_id="d0")}
            else:
                yield "heard you" if "only the tests" in text else "heard nothing"
        elif isinstance(messages[-1].parts[-1], ToolReturnPart):
            yield "went on"
        else:
            yield {0: DeltaToolCall("delegate_task", json.dumps({"agent_name": "explorer", "task": "SUBTASK"}),
                                    tool_call_id="c0")}

    app = chat_app(model=FunctionModel(stream_function=script))

    async def pilot(p):
        await p.type("go")
        await p.press("enter")
        await until(p, lambda m: m.running_tasks)
        await transcript_live(p, p.model.tasks[0].id)
        await p.type("only the tests")
        await p.press("enter")
        await until(p, lambda m: m.agent.entries[-1].text == "only the tests")
        go_on.set()
        await until(p, lambda m: m.idle)

    app.run(autopilot=pilot, headless=True)
    said = [e.text for e in app.model.agent.entries]
    assert "only the tests" in said and said[-1] == "heard you"


@pytest.fixture
def following(monkeypatch):
    monkeypatch.setattr("chat.ui.jobs.past", lambda _task: ())
    return just_written_to


def just_written_to() -> tuple:
    """A finished sub-agent you just wrote to."""
    t, run = delegating()
    t.batch(TaskEnded(run, "t1", "done", "all good"), Done(run, (), (1, 1)))
    transcript(t, "t1").type("and now?").press("enter")
    return t, t.model.tasks[0].run


def test_a_turn_of_yours_is_of_the_subagent_and_costs_the_conversation(following):
    t, run = following()
    assert run != t.model.run and t.model.status == WORKING and t.model.idle
    entries = t.model.entries
    t.type("again").press("enter")
    assert t.model.aside.draft.value == "again"  # still answering: it stays in the field
    t.batch(Delta(run, "nothing more"), Done(run, ("h",), (10, 5)))
    task = t.model.agent
    assert t.model.entries == entries and task.entries[-1].text == "nothing more" and task.history == ("h",)
    assert t.model.tokens == (11, 6) and not t.model.turns_aside


def test_its_turn_stops_alone_and_with_the_conversation(following):
    t, run = following()
    token = t.model.agent.token
    t.press("ctrl+c")
    assert token.cancelled
    t.send(Failed(run, "stopped"))
    assert t.model.agent.state == "stopped" and not t.model.failed
    t, run = following()
    assert "still working" in exit_question(t.model)
    token = t.model.agent.token
    t.press("esc")
    t.type("/clear").press("enter").type("y")
    assert token.cancelled and not t.model.tasks


def test_its_messages_find_a_conversation_that_is_not_on_the_screen(following):
    t, run = following()
    t.press("esc", "ctrl+n")
    t.batch(Delta(run, "here"), Done(run, (), (1, 1)))
    assert t.model.others[0].tasks[0].entries[-1].text == "here" and not t.model.entries


def test_a_key_in_a_file_you_mention_to_it_is_masked(following, monkeypatch, tmp_path):
    (tmp_path / "conf.txt").write_text("key = sk-or-v1-" + "a1" * 32, encoding="utf-8")
    asked = []
    monkeypatch.setattr("chat.ui.jobs.ask", asked.append)
    t, run = following()
    t.send(Done(run, (), (1, 1)))
    t.app.model = t.model.set(root=tmp_path)
    t.type("look at @conf.txt ").press("enter")
    assert "key = " in asked[-1].prompt and "a1a1a1" not in asked[-1].prompt


def test_a_key_you_write_to_it_is_masked(following):
    t, run = following()
    t.send(Done(run, (), (1, 1)))
    t.type("use sk-or-v1-" + "a1" * 32).press("enter")
    assert "a1a1a1" not in repr(t.model.agent.entries)


@pytest.mark.parametrize("copied", [True, False])
def test_it_starts_with_the_conversation_only_when_the_assistant_says_so(copied):
    seen = []

    async def script(messages, info):
        if "SUBTASK" in str(messages[-1].parts[-1].content) and not isinstance(messages[-1].parts[-1], ToolReturnPart):
            seen.append(messages)
            yield "report"
        elif isinstance(messages[-1].parts[-1], ToolReturnPart):
            yield "went on"
        else:
            tool = next(tool for tool in info.function_tools if tool.name == "delegate_task")
            assert WITH in tool.parameters_json_schema["properties"]
            args = {"agent_name": "explorer", "task": "SUBTASK", WITH: copied}
            yield {0: DeltaToolCall("delegate_task", json.dumps(args), tool_call_id="c0")}

    app = chat_app(model=FunctionModel(stream_function=script))

    async def pilot(p):
        await p.type("the blue one")
        await p.press("enter")
        await until(p, lambda m: m.idle and m.tasks)

    app.run(autopilot=pilot, headless=True)
    assert app.model.tasks[0].state == "done", app.model.entries
    assert ("the blue one" in repr(seen[0])) is copied
    assert not any(isinstance(p, ToolCallPart) for m in seen[0] for p in m.parts)  # the call has no answer yet
    kept = app.model.tasks[0].team.history(app.model.tasks[0].id)
    assert ("the blue one" in repr(kept)) is copied  # so it still knows when you write to it


def test_a_copy_goes_without_thoughts():
    kept = ModelResponse(parts=[ThinkingPart(content="hm"), TextPart(content="yes")])
    assert [p.content for m in without_thinking([ModelResponse(parts=[ThinkingPart(content="hm")]), kept])
            for p in m.parts] == ["yes"]
