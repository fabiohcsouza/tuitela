"""The documents of the chat example: whole texts the agent writes, read and selected on the whiteboard, on disk only
when the person saves them."""

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent import board, document
from chat.agent.bridge import Drawn
from chat.agent.stream import Done, ToolCall, ToolResult
from chat.ui.board import save
from chat.ui.board.view import drawing, pick_tab
from chat.ui.entries import joined
from chat.ui.quote import SELECT_MENU
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from test_chat_lasting import chat, turn

from tuitela import App, MouseMove, Release, Scroll, render_to_string
from tuitela.testing import Tester

PLAN = "# The plan\n\nfirst **do** it\n"


def made(name: str = "plan.md", title: str = "The plan", text: str = PLAN) -> dict:
    return {"name": name, "title": title, "text": text}


def drawn(t, **kw):
    data = made(**kw)
    return t.send(Drawn(t.model.run, data["name"], data["title"], json.dumps(data)))


def on_board(t, **kw):
    """A chat with the document picked on the whiteboard."""
    drawn(t, **kw)
    t.press("f9")
    t.app.model = pick_tab(t.model, len(t.model.artifacts))
    return t.tick()


def saving(tmp_path: Path, typed: str | None = None, **kw):
    """Save… pressed, with `typed` in place of the name, and enter."""
    t = on_board(chat(root=tmp_path), **kw)
    t.click(text="Save…")
    if typed is not None:
        t.press("ctrl+u").type(typed)
    return t.press("enter")


# ---------------------------------------------------------------- the data


@pytest.mark.parametrize(("data", "why"), [
    (made(name="../x"), "name"),
    (made(name=".env"), "name"),
    (made(name="a/b"), "name"),
    (made(name="x" * 61), "name"),
    (made(text="red \x1b[31m"), r"U\+001B on line 1"),
    (made(text="old\rmac"), r"U\+000D"),
    (made(text="a\nc1 \x9b"), r"U\+009B on line 2"),
    (made(title="two\nlines"), "title"),
    (made(title="bi\u202edi"), "title"),
    (made(text="x" * (document.MAX_TEXT + 1)), "text"),
    (made(text=""), "text"),
    (made(title="x" * 81), "title"),
    ({**made(), "path": "/etc"}, "path"),
])
def test_what_is_wrong_is_said(data, why):
    with pytest.raises(ValueError, match=why):
        document.checked(data)


@pytest.mark.parametrize("text", [
    "zero\u200bwidth", "bi\u202edi", "no\xa0break", "filler\u3164", "tag\U000e0041", "a\ufe0f", "a\u200db", "\u200d",
    "\U0001f469\u200d\u200d\U0001f469", "\U0001f469\ufe0f\ufe0f", "\U0001f469\u200d", "\u2800\ufe0f", "x\ufe01",
])
def test_what_does_not_show_is_refused(text):
    with pytest.raises(ValueError, match=r"U\+[0-9A-F]{4,5} on line 1"):
        document.checked(made(text=text))


def test_emoji_pass():
    text = "👩\u200d👩\u200d👧 ❤\ufe0f\u200d🔥 👍🏽 1\ufe0f\u20e3 ✔\ufe0f ⚠\ufe0f 🏳\ufe0f\u200d🌈 ‼\ufe0f 🧑🏽\u200d💻"
    assert document.checked(made(text=text)).text == text


def test_an_artifact_title_is_one_printable_line():
    data = {"name": "a", "title": "two\nlines", "content": [{"type": "text", "text": "x"}]}
    with pytest.raises(ValueError, match="title"):
        board.checked(data)


@pytest.mark.parametrize("received", [3, ["a"], {"a": 1}, None])
def test_an_entry_whose_data_is_not_text_says_so(received):
    t = chat()
    t.send(Drawn(t.model.run, "plan.md", "The plan", received))
    assert "could not show it" in t.screen()
    t.press("f9")
    assert "could not show it" in t.screen()
    t.app.model = pick_tab(t.model, 1)
    assert "could not show it" in t.tick().screen()


def test_windows_line_breaks_are_normalised():
    assert document.checked(made(text="a\r\n\tb\r\n")).text == "a\n\tb\n"


def test_an_entry_edited_by_hand_says_so_instead_of_breaking():
    for text in ('{"name": "../x", "title": "t", "text": "y"}', '{"text": 3}', "[" * 200_000):
        assert "could not show it" in render_to_string(drawing(text, "here"), 60, 12)
    t = chat()
    t.send(Drawn(t.model.run, "plan.md", "The plan", '{"text": "\\u001b[2J"}'))
    assert "could not show it" in t.screen()
    t.press("f9")
    t.app.model = pick_tab(t.model, 1)
    t.tick()
    assert "could not show it" in t.screen() and "Save…" not in t.screen()


# ---------------------------------------------------------------- the tool


def test_the_agent_writes_one_and_hears_what_is_wrong(tmp_path):
    heard = []

    async def stream(messages, _info):
        answers = [p for m in messages for p in m.parts if p.part_kind in ("retry-prompt", "tool-return")]
        heard.extend(str(p.content) for p in answers)
        if any("on the whiteboard" in text for text in heard):
            yield "there it is"
            return
        data = made(text="a\r\nb") if heard else made(name="../x")
        yield {0: DeltaToolCall(document.WRITE, json.dumps(data), tool_call_id=f"c{len(heard)}")}

    said = turn(FunctionModel(stream_function=stream), tmp_path)
    shown = [msg for msg in said if isinstance(msg, Drawn)]
    assert [(msg.name, msg.title) for msg in shown] == [("plan.md", "The plan")] and isinstance(said[-1], Done)
    assert document.read(shown[0].text).text == "a\nb"
    assert "name" in heard[0] and any("not a file of the project" in text for text in heard)
    assert not list(tmp_path.glob("plan.md"))


def test_the_call_of_the_tool_is_not_a_line():
    entries = joined((), ToolCall("c1", document.WRITE, "{}"))
    assert entries == () and joined(entries, ToolResult("c1", document.WRITE, "ok")) == ()


# ---------------------------------------------------------------- the screen


def test_one_line_in_the_conversation_and_a_click_opens_it():
    t = drawn(chat())
    assert "The plan  plan.md · 3 lines" in t.screen() and "first" not in t.screen()
    t.click(("entry", 0))
    assert t.model.board_shown and t.model.artifact == "plan.md"
    assert "first do it" in t.screen() and "**" not in t.screen()  # drawn as Markdown


def test_code_keeps_its_text_as_it_is():
    t = on_board(chat(), name="run.py", title="Script", text="x = '**y**'\n")
    assert "x = '**y**'" in t.screen() and " 1 " in t.screen()


@pytest.mark.parametrize(("name", "width"), [("run.py", 300), ("run.py", 9000)])
def test_a_long_line_of_code_can_be_read_to_its_end(name, width):
    t = on_board(chat(), name=name, title="Script", text=f"x = 1  #{' ' * width}hidden_end()\n")
    [y] = [y for y, line in enumerate(t.screen().split("\n")) if "x = 1" in line]
    x = t.screen().split("\n")[y].index("x = 1")
    for _ in range(3000):
        if "hidden_end()" in t.screen():
            break
        t.send(Scroll(x, y, 1, sideways=True))
        if "hidden_end()" not in t.screen() and width > 4000:
            t.send(Scroll(x, y, 1))
    assert "hidden_end()" in t.screen()


def test_the_source_of_a_markdown_shows_what_the_format_hides():
    hidden = "# Title\n\n```sh secret_words\nls\n```\n"
    t = on_board(chat(), text=hidden)
    assert "secret_words" not in t.screen()
    t.click(text="Source")
    assert "secret_words" in t.screen() and "# Title" in t.screen()
    t.click(text="Formatted")
    assert "secret_words" not in t.screen()
    t.click(text="Source")
    t.app.model = pick_tab(t.model, 0)
    t.app.model = pick_tab(t.tick().model, 1)
    assert "secret_words" not in t.tick().screen()


def test_code_has_no_source_button():
    assert "Source" not in on_board(chat(), name="run.py").screen()


def test_the_all_tab_has_only_the_line():
    t = drawn(chat())
    t.press("f9")
    assert t.screen().count("plan.md · 3 lines") == 2 and "first" not in t.screen()
    t.click(("document", "plan.md"))
    assert t.model.artifact == "plan.md" and "first do it" in t.screen()


def test_copy_takes_the_text_as_written():
    t = on_board(chat())
    t.click(text="Copy")
    assert t.app.copied == PLAN and any("copied" in toast for toast in t.toasts)


def test_a_selection_quotes_with_the_name_of_the_file():
    before = on_board(chat())
    t = Tester(App(before.model, update, view, select_menu=SELECT_MENU), (130, 44))
    [(y, line)] = [(y, line) for y, line in enumerate(t.screen().split("\n")) if "first do it" in line]
    x, end = line.index("first"), line.index("first") + len("first do it") - 1
    t.click((x, y)).send(MouseMove(end, y, "left")).send(Release(end, y))
    t.click(text="Reply")
    assert t.model.draft.value.startswith("[Quote from plan.md #1 ")


# ---------------------------------------------------------------- saving


def test_save_writes_the_text_and_adds_the_last_line_break(tmp_path):
    t = saving(tmp_path, text="one\ntwo")
    assert (tmp_path / "plan.md").read_bytes() == b"one\ntwo\n"
    assert any("Saved" in toast for toast in t.toasts)


def test_the_question_names_the_folder_and_an_empty_answer_does_nothing(tmp_path):
    t = on_board(chat(root=tmp_path))
    t.click(text="Save…")
    assert str(tmp_path) in t.dialog.question and t.dialog.field.value == "plan.md"
    t.press("ctrl+u", "enter")
    assert not t.dialog and not list(tmp_path.iterdir()) and not t.toasts


def test_an_absolute_path_inside_the_folder_is_accepted(tmp_path):
    (tmp_path / "docs").mkdir()
    saving(tmp_path, str(tmp_path / "docs" / "a.md"))
    assert (tmp_path / "docs" / "a.md").read_text() == PLAN


def test_replacing_asks_first_and_cancel_leaves_the_file(tmp_path):
    (tmp_path / "plan.md").write_text("mine\n")
    t = saving(tmp_path)
    assert t.dialog and (tmp_path / "plan.md").read_text() == "mine\n"
    t.press("esc")
    assert (tmp_path / "plan.md").read_text() == "mine\n"
    t.click(text="Save…")
    t.press("enter")
    t.click("yes")
    assert (tmp_path / "plan.md").read_text() == PLAN


def test_the_same_text_is_not_asked_about(tmp_path):
    (tmp_path / "plan.md").write_bytes(PLAN.replace("\n", "\r\n").encode())
    t = saving(tmp_path)
    assert not t.dialog and b"\r\n" in (tmp_path / "plan.md").read_bytes()


@pytest.mark.parametrize("typed", ["../out.md", "a/../../out.md", "/etc/out.md", "out/x.md", "away.md", "."])
def test_nothing_is_written_outside_the_folder_nor_through_a_link(tmp_path, typed):
    root, other = tmp_path / "root", tmp_path / "other"
    root.mkdir()
    other.mkdir()
    (other / "kept.md").write_text("kept")
    (root / "out").symlink_to(other)
    (root / "away.md").symlink_to(other / "kept.md")
    t = saving(root, typed)
    assert not t.dialog and t.toasts
    assert [p.name for p in other.iterdir()] == ["kept.md"] and (other / "kept.md").read_text() == "kept"
    assert (root / "away.md").is_symlink() and not (tmp_path / "out.md").exists()


def test_the_path_is_checked_again_after_the_yes(tmp_path):
    root, other = tmp_path / "root", tmp_path / "other"
    (root / "docs").mkdir(parents=True)
    other.mkdir()
    (root / "docs" / "plan.md").write_text("mine\n")
    t = saving(root, "docs/plan.md")
    (root / "docs").rename(root / "moved")
    (root / "docs").symlink_to(other)
    t.click("yes")
    assert not list(other.iterdir()) and any("outside" in toast for toast in t.toasts)


@pytest.mark.skipif(not Path("/proc/self/fd").is_dir(), reason="the folder is held open through /proc")
def test_a_folder_swapped_for_a_link_during_the_write_gets_nothing(tmp_path, monkeypatch):
    root, other = tmp_path / "root", tmp_path / "other"
    (root / "docs").mkdir(parents=True)
    other.mkdir()

    def swapped(path, text, write=save.write):
        (root / "docs").rename(root / "moved")
        (root / "docs").symlink_to(other)
        return write(path, text)

    monkeypatch.setattr(save, "write", swapped)
    saving(root, "docs/plan.md")
    assert not list(other.iterdir()) and (root / "moved" / "plan.md").read_text() == PLAN


@pytest.mark.skipif(not Path("/proc/self/fd").is_dir(), reason="the folder is held open through /proc")
def test_a_folder_that_became_a_link_is_not_written_through(tmp_path):
    root, other = tmp_path / "root", tmp_path / "other"
    root.mkdir()
    other.mkdir()
    (root / "docs").symlink_to(other)
    save.put(root, root / "docs" / "plan.md", PLAN)
    assert not list(other.iterdir())


def test_a_folder_and_a_folder_that_is_not_there_are_told(tmp_path):
    (tmp_path / "docs").mkdir()
    for typed in ("docs", "none/a.md", "x" * 300):
        t = saving(tmp_path, typed)
        assert not t.dialog and t.toasts
    assert [p.name for p in tmp_path.iterdir()] == ["docs"]


def test_a_masked_key_is_not_written_over_the_real_one(tmp_path):
    (tmp_path / "plan.md").write_text("key = sk-real\n")
    t = saving(tmp_path, text="key = [redacted:openai_key]\n")
    assert not t.dialog and any("real key" in toast for toast in t.toasts)
    assert (tmp_path / "plan.md").read_text() == "key = sk-real\n"


def test_what_is_saved_is_the_version_that_was_open(tmp_path):
    t = on_board(chat(root=tmp_path))
    t.click(text="Save…")
    drawn(t, text="second\n")
    t.press("enter")
    assert (tmp_path / "plan.md").read_text() == PLAN


@pytest.mark.parametrize("typed", ["alias/plan.md", "alias/deeper/plan.md"])
def test_no_link_on_the_way_even_one_that_stays_inside(tmp_path, typed):
    (tmp_path / "docs" / "deeper").mkdir(parents=True)
    (tmp_path / "alias").symlink_to(tmp_path / "docs")
    t = saving(tmp_path, typed)
    assert not list((tmp_path / "docs").rglob("*.md")) and any("link" in toast for toast in t.toasts)


def test_a_folder_reached_by_a_link_is_still_the_folder(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "root").symlink_to(tmp_path / "real")
    saving(tmp_path / "root")
    assert (tmp_path / "real" / "plan.md").read_text() == PLAN


def test_the_state_of_the_chat_is_not_written_from_a_folder_around_it(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    state = tmp_path / "state" / "tuitela-chat"
    (state / "tree").mkdir(parents=True)
    t = saving(tmp_path, "state/tuitela-chat/auth.json")
    assert not (state / "auth.json").exists() and any("state" in toast for toast in t.toasts)
    saving(state / "tree")  # a folder of a chat that is in it, as a worktree
    assert (state / "tree" / "plan.md").read_text() == PLAN
