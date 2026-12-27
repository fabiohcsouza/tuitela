"""A window over the conversation (a sub-agent, the settings) takes the wheel, the keys and the clicks."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent.stream import Delta
from chat.agent.tasks import TaskSaid
from test_chat_team import delegating, no_disk_writes, transcript

from tuitela import Scroll

__all__ = ["no_disk_writes"]  # a fixture of the other file, for these tests too


def talking(lines=200):
    """The window of a sub-agent that said more than it can show."""
    t, run = delegating()
    said = "".join(f"line-{n:03}\n\n" for n in range(lines))
    t.batch(TaskSaid(run, "t1", Delta(run, said)))
    transcript(t, "t1")
    return t, run


def wheel(t, delta, at=None, times=1):
    x, y = at or (t.size[0] // 2, t.size[1] // 2)
    for _ in range(times):
        t.send(Scroll(x, y, delta))


def shown(t):
    return [word for word in t.screen().split() if word.startswith("line-")]


def test_the_wheel_scrolls_the_window_and_never_the_conversation():
    t, _ = talking()
    end = shown(t)
    wheel(t, -1)
    assert shown(t) != end and t.model.scroll == 0
    wheel(t, 1, times=3)
    assert shown(t) == end and t.model.scroll == 0
    wheel(t, -1, at=(0, 0))  # over the darkened part
    assert t.model.scroll == 0


@pytest.mark.parametrize("key", ["up", "pgup", "home"])
def test_the_keys_scroll_the_window(key):
    t, _ = talking()
    end = shown(t)
    t.press(key)
    assert shown(t) != end
    t.press({"up": "down", "pgup": "pgdn", "home": "end"}[key])
    assert shown(t) == end and t.model.scroll == 0 and t.focus == ("aside", "draft")


def test_with_text_in_the_field_home_and_end_move_its_cursor():
    t, _ = talking()
    end = shown(t)
    t.type("ab").press("home").type("c")
    assert t.model.aside.draft.value == "cab" and shown(t) == end


def test_what_is_under_the_window_takes_no_focus_nor_click():
    t, _ = talking()
    for _ in range(8):
        t.press("tab")
        assert t.focus[0] == "aside" or "agent" in str(t.focus)
    t.click((t.size[0] // 2, t.size[1] // 2))
    assert t.focus != ("draft",) and t.model.aside is not None


def test_new_text_does_not_pull_who_scrolled_up_and_is_followed_at_the_end():
    t, run = talking()
    t.batch(TaskSaid(run, "t1", Delta(run, "line-200\n\n")))
    assert "line-200" in shown(t)
    t.press("pgup")
    read = shown(t)
    t.batch(TaskSaid(run, "t1", Delta(run, "".join(f"line-{n}\n\n" for n in range(201, 230)))))
    assert shown(t) == read


def test_closing_gives_the_focus_back_to_where_it_was():
    t, _ = talking()
    t.press("esc")
    assert t.model.aside is None and t.focus == ("draft",)


def test_the_wheel_over_the_settings_does_not_scroll_the_conversation():
    t, _ = delegating()
    t.press("f2")
    wheel(t, -1, at=(0, 0))
    assert t.model.configuring and t.model.scroll == 0
