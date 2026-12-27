"""What you write while the agent works: it waits, goes at the next step, or now."""

import asyncio

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.ui.queue import LATER
from chat.ui.state import Chat
from pydantic_ai.messages import ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from test_chat_home import chat_app, opened, state, until  # noqa: F401 - `state` is a fixture used by all

from tuitela import Key
from tuitela.core.keys import KeyParser


def prompts(messages) -> list[str]:
    return [p.content for r in messages if isinstance(r, ModelRequest) for p in r.parts
            if isinstance(p, UserPromptPart) and isinstance(p.content, str) and not p.content.startswith("<")]


class Slow:
    """A model that waits for `go` in its first request, after calling a tool or with nothing said yet."""

    def __init__(self, tool: bool = False) -> None:
        self.tool, self.go, self.asked = tool, asyncio.Event(), []

    async def __call__(self, messages, info: AgentInfo):
        self.asked.append(list(messages))
        if len(self.asked) == 1:
            await self.go.wait()
            if self.tool:
                yield {0: DeltaToolCall("list_directory", "{}", tool_call_id="c1")}
                return
        yield f"answer {len(self.asked)}"


def run(model: Slow, steps) -> Chat:
    seen: list[Chat] = []

    async def pilot(p):
        await p.type("first")
        await p.press("enter")
        await until(p, lambda m: model.asked)
        await steps(p)
        seen.append(p.app.base_model())

    chat_app(model=FunctionModel(stream_function=model)).run(autopilot=pilot, headless=True)
    return seen[0]


def users(m: Chat) -> list[str]:
    return [e.text for e in m.entries if e.role == "user"]


async def say(p, *texts: str) -> None:
    for text in texts:
        await p.type(text)
        await p.press("enter")


def done(m: Chat) -> bool:
    return not m.busy


def test_it_goes_with_the_next_request_after_the_tool_in_order():
    model = Slow(tool=True)

    async def steps(p):
        await say(p, "second", "third")
        assert [q.shown for q in p.app.base_model().queued] == ["second", "third"]
        assert p.app.base_model().draft.value == ""
        model.go.set()
        await until(p, done)

    m = run(model, steps)
    assert not m.failed, [e.text for e in m.entries]
    assert len(model.asked) == 2 and prompts(model.asked[1]) == ["first", "second", "third"]
    assert any(isinstance(part, ToolReturnPart) for r in model.asked[1] for part in r.parts)
    assert users(m) == ["first", "second", "third"] and not m.queued
    assert prompts(m.history) == ["first", "second", "third"]


def test_one_left_when_the_answer_ends_starts_the_next_turn():
    model = Slow()

    async def steps(p):
        await say(p, "second")
        model.go.set()
        await until(p, lambda m: done(m) and not m.queued)

    m = run(model, steps)
    assert prompts(model.asked[1]) == ["first", "second"] and users(m) == ["first", "second"]


def test_stopping_keeps_it_until_you_send_it():
    model = Slow()

    async def steps(p):
        await say(p, "second")
        await p.press("esc")
        await until(p, done)
        assert [q.shown for q in p.app.base_model().queued] == ["second"] and len(model.asked) == 1
        await p.press("alt+g")
        await until(p, lambda m: done(m) and len(model.asked) == 2)

    m = run(model, steps)
    assert users(m) == ["first", "second"] and not m.queued


def test_send_now_interrupts_the_answer_and_the_history_stays_whole():
    model = Slow()

    async def steps(p):
        await say(p, "second")
        await p.press("alt+g")
        await until(p, lambda m: done(m) and len(model.asked) == 2)

    m = run(model, steps)
    assert prompts(model.asked[1]) == ["first", "second"] and not m.failed and not m.queued


def test_send_now_does_not_cut_a_tool():
    model = Slow(tool=True)

    async def steps(p):
        await say(p, "second")
        p.app.base_model().outbox.tools = 1  # as while one runs
        await p.press("alt+g")
        assert p.app.base_model().busy and not p.app.base_model().token.cancelled and LATER[:20] in p.screen()
        model.go.set()
        await until(p, done)

    assert users(run(model, steps)) == ["first", "second"]


def test_a_waiting_message_can_be_removed_and_edited():
    model = Slow()

    async def steps(p):
        await say(p, "second", "third")
        await p.click(("remove", p.app.base_model().queued[0].id))
        await p.click(("edit", p.app.base_model().queued[0].id))
        await p.type(" changed")
        await p.press("enter")
        model.go.set()
        await until(p, lambda m: done(m) and not m.queued)

    assert users(run(model, steps)) == ["first", "third changed"]


@pytest.mark.parametrize("screen", ["", "f2", "f3"])
def test_alt_a_goes_home_from_anywhere_and_the_drafts_stay(screen):
    seen = []

    async def pilot(p):
        await p.press("alt+a")
        await p.type("at home")
        await p.press("ctrl+n")
        await p.type("in the project")
        if screen:
            await p.press(screen)
        await p.press("alt+a")
        await until(p, lambda m: m.home)
        assert p.app.base_model().draft.value == "at home" and p.app.base_model().config is None
        seen.extend(t.draft.value for t in p.app.base_model().talks if not t.home)

    chat_app().run(autopilot=pilot, headless=True)
    assert "in the project" in seen


@pytest.mark.parametrize("keys", [("shift+enter",), ("alt+enter",), ("\\", "enter")])
def test_a_new_line_in_the_field_and_enter_sends(keys):
    t = opened().type("one").press(*keys).type("two")
    assert t.model.draft.value == "one\ntwo" and "one" in t.screen() and "two" in t.screen()
    assert [e.text for e in t.press("enter").model.entries if e.role == "user"] == ["one\ntwo"]


def test_arrows_walk_the_lines_before_the_history():
    t = opened(prompts=("old",)).type("one").press("alt+enter").type("two").press("up").type("!")
    assert t.model.draft.value == "one!\ntwo"
    t = opened(prompts=("a\nb",)).press("up")
    assert t.model.draft.value == "a\nb" and t.press("up").model.draft.cursor < 2


def test_the_field_grows_up_to_a_limit_and_scrolls():
    t = opened()
    for n in range(12):
        t.type(f"line{n}").press("alt+enter")
    assert "line11" in t.screen() and "line2 " not in t.screen()


def test_alt_enter_is_read_from_any_terminal():
    assert KeyParser().feed(b"\x1b\r") == [Key("alt+enter")]
