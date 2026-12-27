"""What is behind a marker of the chat: a click on it, or alt+o, opens the text in a window."""

import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.ui.pasted import Pasted
from chat.ui.quote import SELECT_MENU
from chat.ui.update import update
from chat.ui.view import view
from test_chat_draft import CODE, FIRST, KEY, LOG, SECOND, answered, chat, sent

from tuitela import App, MouseMove, Release, Scroll
from tuitela.testing import Tester

__all__ = ["sent"]  # the fixture

HUGE = 100_000


def point(t: Tester, text: str) -> tuple[int, int]:
    """The last place of `text` on the screen: the field is under the conversation."""
    lines = t.screen().split("\n")
    y = max(i for i, line in enumerate(lines) if text in line)
    return lines[y].rindex(text), y


def opened(t: Tester) -> tuple[str, str]:
    assert isinstance(t.dialog, Pasted), t.screen()
    return t.dialog.title, t.dialog.text


def test_a_click_on_each_marker_of_the_field_opens_its_text():
    t = chat().paste(LOG).type(" and \\").press("enter").paste(CODE)
    assert opened(t.click(point(t, FIRST))) == (FIRST[1:-1], LOG)
    assert FIRST[1:-1] in t.screen() and "1  line 0" in t.screen()
    t.press("esc")
    x, y = point(t, SECOND)
    assert opened(t.click((x + len(SECOND) - 1, y))) == (SECOND[1:-1], CODE)


def test_each_row_of_a_wrapped_marker_opens_it():
    for words in range(1, 60):
        t = chat().type("word " * words).paste(LOG)
        if FIRST not in t.screen() and "[Pasted" in t.screen():
            break
    first, second = point(t, "[Pasted"), point(t, "lines]")
    assert first[1] != second[1]
    for at in (first, second):
        assert opened(t.click(at))[1] == LOG
        t.press("esc")


def test_a_click_beside_a_marker_opens_nothing():
    t = chat().type("why? ").paste(LOG).type(" thanks")
    x, y = point(t, FIRST)
    for at in ((x - 1, y), (x + len(FIRST), y), (x, y - 1)):
        assert t.click(at).dialog is None


def test_alt_o_takes_the_marker_of_the_cursor_then_the_last_one():
    t = chat().paste(LOG).type(" and ").paste(CODE).type(" end")
    assert opened(t.press("alt+o"))[1] == CODE  # the cursor is away: the last one
    t.press("esc", "home")
    assert opened(t.press("alt+o"))[1] == LOG  # touching the first
    t.press("esc", "right", "right")
    assert opened(t.press("alt+o"))[1] == LOG


def test_alt_o_with_no_marker_takes_the_last_message_that_has_one(sent):
    t = chat().type("see ").paste(LOG)
    answered(t.press("enter"))
    answered(t.type("no paste").press("enter"))
    assert opened(t.press("alt+o")) == ("Message as sent", f"see {LOG}")


def test_alt_o_with_nothing_pasted_says_so(sent):
    t = answered(chat().type("hello").press("enter")).press("alt+o")
    assert t.dialog is None and "no pasted text" in t.screen()


def test_a_click_on_the_marker_of_a_sent_message_opens_it_as_it_was_sent(sent):
    t = chat().type("see ").paste(LOG).type(f" {KEY}")
    answered(t.press("enter"))
    title, text = opened(t.click(point(t, FIRST)))
    assert title == "Message as sent" and text.startswith(f"see {LOG}") and KEY not in text


def test_the_text_beside_the_marker_of_a_sent_message_can_be_selected(sent):
    before = answered(chat().paste(LOG).type(" please look at this").press("enter"))
    t = Tester(App(before.model, update, view, select_menu=SELECT_MENU), (100, 32))
    x, y = point(t, "please look")
    end = x + len("please look") - 1
    t.click((x, y)).send(MouseMove(end, y, "left")).send(Release(end, y))
    assert t.dialog is None and t.app.selected_text == "please look" and "Reply" in t.screen()


def test_each_row_of_a_wrapped_marker_of_a_sent_message_opens_it(sent):
    for words in range(1, 60):
        t = chat().type("word " * words).paste(LOG)
        answered(t.press("enter"))
        if FIRST not in t.screen() and "[Pasted" in t.screen():
            break
    first, second = point(t, "[Pasted"), point(t, "lines]")
    assert first[1] != second[1]
    for at in (first, second):
        assert opened(t.click(at))[0] == "Message as sent"
        t.press("esc")


def test_a_message_without_paste_does_not_react(sent):
    t = answered(chat().type("hello there").press("enter"))
    assert t.click(point(t, "hello there")).dialog is None


def test_the_field_is_as_it_was_after_esc():
    t = chat().type("why ").paste(LOG).press("left")
    draft = t.model.draft
    t.press("alt+o", "pgdn", "down", "esc")
    assert t.model.draft is draft
    assert t.type("!").model.draft.value == f"why {FIRST}!"  # the cursor was in the marker: after it


def test_the_window_scrolls():
    t = chat().paste(LOG).press("alt+o")
    assert "line 0" in t.screen() and "line 119" not in t.screen()
    assert "line 119" in t.press("end").screen()
    assert "line 0" in t.press("home").screen()
    assert "line 0 " not in t.press("pgdn").screen()
    at = point(t.press("home"), "line 5")
    t.send(Scroll(*at, 1))
    assert "line 0 " not in t.screen()


def test_a_long_line_wraps_and_is_seen_whole():
    t = chat().paste("a" * 900 + " the-end").press("alt+o")
    assert "the-end" in t.press("end").screen()


def test_a_key_of_a_paste_does_not_show():
    t = chat().paste(f"{CODE}\n{KEY}\n{CODE}").press("alt+o")
    assert KEY not in opened(t)[1]


def test_control_characters_show_as_pictures():
    t = chat().paste("a\x1b[31mred\x07\nb\nc\nd\ne").press("alt+o")
    assert "␛[31mred␇" in t.screen() and "\x1b" not in t.screen()


def test_the_side_chat_opens_over_its_window_and_gives_it_back(sent):
    t = chat().press("alt+q").type("q ").paste(LOG)
    draft = t.model.aside.draft
    assert opened(t.click(point(t, FIRST)))[1] == LOG
    t.press("esc")
    assert t.model.beside and t.model.aside.draft is draft
    assert opened(t.press("alt+o"))[1] == LOG
    assert t.press("esc").type("!").model.aside.draft.value == f"q {FIRST}!"
    t.press("enter")
    assert opened(t.click(point(t, FIRST)))[1] == f"q {LOG}!"


def test_a_huge_paste_opens_and_scrolls():
    text = "\n".join(f"row {i}" for i in range(HUGE))
    t = chat().paste(text)
    took = []
    for key in ("alt+o", "pgdn", "down", "end", "home"):
        start = time.perf_counter()
        t.press(key)
        took.append(f"{key} {1000 * (time.perf_counter() - start):.0f} ms")
    sys.stdout.write(", ".join(took) + "\n")  # seen with -s
    assert f"row {HUGE - 1}" in t.press("end").screen()
