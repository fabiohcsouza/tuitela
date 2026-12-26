"""What you do with a text selected with the mouse, and the side chat that answers while the assistant works."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent.bridge import Drawn
from chat.agent.copied import NOW_CHARS, lent
from chat.agent.env import Variable, save_variable
from chat.agent.library import name_problem
from chat.agent.roster import SIDE, roster
from chat.agent.stream import Delta, Done
from chat.ui.bench.update import OpenFile
from chat.ui.draft import Draft
from chat.ui.quote import SELECT_MENU
from chat.ui.state import Chat, Entry
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ModelResponse, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from test_chat_draft import sent
from test_chat_team import chat_app, no_disk_writes, until
from test_chat_terminal import with_shell

from tuitela import App
from tuitela.core.keys import Click, MouseMove, Release
from tuitela.testing import Tester

__all__ = ["no_disk_writes", "sent"]  # fixtures of the other files, for these tests too
WIDE = (150, 44)


def shows(m: Chat, wide=WIDE, **kw) -> Tester:
    return Tester(App(m, update, view, select_menu=SELECT_MENU), wide, **kw)


def spot(t: Tester, text: str) -> tuple[int, int]:
    return next((line.index(text), y) for y, line in enumerate(t.screen().split("\n")) if text in line)


def select(t: Tester, text: str) -> Tester:
    x, y = spot(t, text)
    t.send(Click(x, y)).send(MouseMove(x + len(text) - 1, y, "left")).send(Release(x + len(text) - 1, y))
    assert t.app.selected_text == text
    return t


def pick(t: Tester, option: str) -> Tester:
    return t.send(Click(*spot(t, option)))


def quoted(t: Tester) -> str:
    return t.model.draft.whole(t.model.draft.value)


def test_reply_quotes_the_answer_after_what_is_in_the_field(tmp_path):
    t = shows(Chat(root=tmp_path, entries=(Entry("user", "hi"), Entry("assistant", "use the parser module"))))
    t.type("why?")
    pick(select(t, "parser module"), "Reply")
    assert t.model.draft.value == "why? [Quote from the conversation #1 +13 characters] " and t.focus == ("draft",)
    assert "The user selected this in the conversation:\n> parser module" in quoted(t)
    t.type("and this").press("home").type("so, ")
    assert t.model.draft.value.startswith("so, why? [Quote") and t.model.draft.value.endswith("] and this")


def test_reply_to_the_output_of_the_terminal(tmp_path):
    m, shell = with_shell(tmp_path, term_open=True)
    shell.ran("make: Error 1\r\n")
    t = shows(m)
    pick(select(t, "make: Error 1"), "Reply")
    assert "in the terminal:\n> make: Error 1" in quoted(t) and t.focus == ("draft",)


def test_reply_to_an_artifact(tmp_path):
    t = shows(Chat(root=tmp_path, board_open=True))
    data = {"name": "sizes", "title": "Sizes", "content": [{"type": "text", "text": "forty two lines"}]}
    t.send(Drawn(t.model.run, "sizes", "Sizes", json.dumps(data)))
    x = max(line.rfind("forty two lines") for line in t.screen().split("\n"))
    y = next(y for y, line in enumerate(t.screen().split("\n")) if line.rfind("forty two lines") == x)
    t.send(Click(x, y)).send(MouseMove(x + 14, y, "left")).send(Release(x + 14, y))
    pick(t, "Reply")
    assert "in the whiteboard:\n> forty two lines" in quoted(t)


def test_reply_to_a_file_from_its_preview_and_from_the_editor(tmp_path):
    root = tmp_path / "api"  # the fixture makes it
    (root / "notes.txt").write_text("remember the milk\n", encoding="utf-8")
    t = shows(Chat(root=root), cmds=True).press("f6")
    pick(select(t, "remember the milk"), "Reply")
    t.send(OpenFile("notes.txt"))
    assert t.model.bench.on_editor
    pick(select(t, "remember the milk"), "Reply")
    assert quoted(t).count("in notes.txt:\n> remember the milk") == 2


def test_a_quote_goes_whole_comes_back_from_the_history_and_a_secret_stays_out(tmp_path, sent):
    save_variable(Variable("TOKEN", "", "hunter2-hunter2"))()
    t = shows(Chat(root=tmp_path, model=FunctionModel(stream_function=silent),
                   entries=(Entry("assistant", "it is hunter2-hunter2 there"),)))
    pick(select(t, "is hunter2-hunter2 there"), "Reply")
    t.press("backspace").press("backspace")
    assert t.model.draft.value == ""  # the marker goes whole
    pick(select(t, "is hunter2-hunter2 there"), "Reply")
    t.type("explain").press("enter")
    assert "The user selected this in the conversation:\n> is " in sent[0] and "explain" in sent[0]
    assert "hunter2" not in sent[0] + repr(t.model.prompts)
    back = Draft(multiline=True).recall(t.model.prompts[-1])
    assert back.value.startswith("[Quote from the conversation #1") and "> is " in back.whole(back.value)


LONG = "zq9Kd8Lm3Np5Qr7St1Uv6Wx8Yz0Ab2Cd4Ef6Gh8Ij0Kl2" * 4


@pytest.mark.parametrize("option", ["Reply", "Ask in side chat"])
def test_a_secret_that_takes_two_rows_of_the_screen_is_masked_in_the_quote(tmp_path, option):
    save_variable(Variable("TOKEN", "", LONG))()
    m, shell = with_shell(tmp_path, term_open=True)
    shell.ran(LONG + "\r\n")
    t = shows(m, wide=(220, 44))  # the shell of the test has 80 columns: all of them show
    rows = [y for y, line in enumerate(t.screen().split("\n")) if any(LONG[i:i + 20] in line for i in range(45))]
    assert len(rows) > 1
    x = next(line.index(LONG[:30]) for line in t.screen().split("\n") if LONG[:30] in line)
    end = len(t.screen().split("\n")[rows[-1]].rstrip()) - 1
    t.send(Click(x, rows[0])).send(MouseMove(end, rows[-1], "left")).send(Release(end, rows[-1]))
    assert LONG in t.app.selected_text.replace("\n", "").replace(" ", "")
    pick(t, option)
    draft = t.model.aside.draft if option != "Reply" else t.model.draft
    assert "Quote from the terminal" in draft.value and LONG[:30] not in repr(draft)


@pytest.mark.parametrize("said", ["{}", "> {}", "- {}", "| a | b |\n|---|---|\n| {} | x |", "```\n{}\n```"])
def test_a_secret_with_something_drawn_between_its_rows_is_masked_in_the_quote(tmp_path, said):
    save_variable(Variable("TOKEN", "", LONG))()
    t = shows(Chat(root=tmp_path, entries=(Entry("user", "hi"), Entry("assistant", said.format(LONG)))))
    lines = t.screen().split("\n")
    rows = [y for y, line in enumerate(lines) if any(LONG[i:i + 20] in line for i in range(45))]
    x = lines[rows[0]].index(LONG[:20])
    t.send(Click(x, rows[0])).send(MouseMove(115, rows[-1], "left")).send(Release(115, rows[-1]))
    pick(t, "Reply")
    assert "[REDACTED:TOKEN]" in quoted(t) and not any(LONG[i:i + 12] in quoted(t) for i in range(45))


def test_a_secret_with_spaces_beside_another_column_is_masked_in_the_quote(tmp_path):
    phrase = "correct horse battery staple lantern river"
    save_variable(Variable("PHRASE", "", phrase))()
    other = "word " * 30
    t = shows(Chat(root=tmp_path, entries=(Entry("assistant", f"| a | b |\n|---|---|\n| {phrase} | {other} |"),)))
    x, y = spot(t, "correct horse")
    t.send(Click(x, y)).send(MouseMove(115, y + 3, "left")).send(Release(115, y + 3))
    assert phrase not in t.app.selected_text and "horse" in t.app.selected_text
    pick(t, "Reply")
    assert not any(phrase[i:i + 12] in quoted(t) for i in range(len(phrase) - 11))


def test_another_window_keeps_what_you_were_writing_in_the_one_before(tmp_path):
    t = shows(Chat(root=tmp_path, model=FunctionModel(stream_function=silent)))
    t.press("alt+q")
    t.type("half a question").press("ctrl+n")
    first, second = t.model.tasks
    assert first.draft.value == "half a question" and t.model.aside.id == second.id and not t.model.aside.draft.value


async def silent(_messages, _info):
    yield "ok"


def test_a_quote_of_many_lines_keeps_them_and_a_paste_stays_as_it_is():
    draft = Draft(multiline=True).quote("the terminal", "one\n\ntwo").paste("a\nb\nc\nd")
    assert draft.value == "[Quote from the terminal #1 +3 lines] [Pasted text #2 +4 lines]"
    assert draft.whole(draft.value).endswith("in the terminal:\n> one\n>\n> two\n\n a\nb\nc\nd")


def test_ask_in_side_chat_opens_it_with_the_quote_and_the_assistant_goes_on(tmp_path):
    t = shows(Chat(root=tmp_path, busy=True, run=3, entries=(Entry("user", "hi"), Entry("assistant", "a parser"))))
    pick(select(t, "a parser"), "Ask in side chat")
    assert t.model.aside_mine and t.model.busy and t.focus == ("aside", "draft")
    assert "[Quote from the conversation #1" in t.model.aside.draft.value and t.model.draft.value == ""
    t.send(Delta(3, " and more"))
    assert "a parser and more" in t.screen().replace("\n", "")  # in sight beside the window


def test_reply_in_the_side_chat_goes_to_its_field(tmp_path):
    t = shows(Chat(root=tmp_path)).press("alt+q")
    task = t.model.agent.set(entries=(Entry("assistant", "look at the lexer"),))
    t = shows(t.model.set(tasks=(task,)))
    pick(select(t, "the lexer"), "Reply")
    assert "Quote from the side chat" in t.model.aside.draft.value and t.model.draft.value == ""


def test_the_side_chat_comes_back_as_it_was_and_ctrl_n_starts_another(tmp_path):
    t = shows(Chat(root=tmp_path)).press("alt+q")
    t.type("half a question")
    first = t.model.aside.id
    assert "knows this conversation · only reads" in t.screen() and "done" not in t.screen()
    t.press("esc")
    assert t.model.aside is None
    t.press("alt+q")
    assert t.model.aside.id == first and len(t.model.tasks) == 1 and t.model.aside.draft.value == "half a question"
    t.press("ctrl+n")
    assert t.model.aside.id != first and len(t.model.tasks) == 2 and t.model.number == 1


@pytest.mark.parametrize("mode", ["read-only", "full"])
def test_it_answers_while_the_assistant_works_knows_the_turn_and_only_reads(mode):
    go_on, seen = asyncio.Event(), {}

    async def script(messages, info):
        if "side chat" in (info.instructions or ""):
            seen.update(tools={tool.name for tool in info.function_tools}, said=repr(messages))
            yield "it is reading"
        elif isinstance(messages[-1].parts[-1], ToolReturnPart):
            await go_on.wait()
            yield "THE END"
        else:
            yield {0: DeltaToolCall("list_directory", json.dumps({"path": "."}), tool_call_id="d0")}

    app = chat_app(model=FunctionModel(stream_function=script), mode=mode)

    async def pilot(p):
        await p.type("look at the FOLDER")
        await p.press("enter")
        await until(p, lambda m: any(e.role == "tool" for e in m.entries))
        await p.press("alt+q")
        await p.type("what is it doing?")
        await p.press("enter")
        await until(p, lambda m: m.agent.entries[-1].text == "it is reading" and not m.turns_aside)
        assert p.model.busy
        go_on.set()
        await until(p, lambda m: m.idle)

    app.run(autopilot=pilot, headless=True)
    assert app.model.entries[-1].text == "THE END" and "what is it doing?" not in repr(app.model.history)
    assert "look at the FOLDER" in seen["said"] and "The assistant is working now" in seen["said"]
    assert seen["tools"] == {"file_info", "find_files", "list_directory", "read_file", "search_files",
                             "write_plan", "update_task_statuses"}  # reads, and a list of steps of its own


def test_it_knows_what_was_said_before_and_the_end_of_a_long_turn():
    before = (ModelResponse(parts=[]),)
    copy = lent(before, "x" * NOW_CHARS + "THE END")
    assert len(copy) == len(lent(before, "")) and "THE END" in repr(copy[-1]) and len(repr(copy[-1])) < NOW_CHARS + 2000


def test_no_file_can_take_its_name_and_the_assistant_cannot_hand_it_work():
    assert name_problem(SIDE.name) and SIDE.name not in {who.name for who in roster(Path.cwd())}


def test_a_turn_of_it_costs_the_conversation(tmp_path, monkeypatch):
    monkeypatch.setattr("chat.ui.side.update.ask", lambda _req: None)
    t = shows(Chat(root=tmp_path, model=FunctionModel(stream_function=silent))).press("alt+q")
    t.type("hello").press("enter")
    run = t.model.agent.run
    t.batch(Delta(run, "hi"), Done(run, ("h",), (10, 5)))
    assert t.model.agent.title == "hello" and t.model.tokens == (10, 5) and t.model.entries == ()
