"""The button over the conversation that goes back to its end."""

import pytest
from test_chat_narrow import chat_at

from tuitela import Scroll

pytest.importorskip("pydantic_ai_harness")

from chat.ui.state import Entry
from chat.ui.talk import TO_END

LABEL = TO_END.strip()


def talking(size, messages):
    t = chat_at(size)
    t.app.model = t.model.set(entries=tuple(Entry("user", f"line-{n:03}") for n in range(messages)))
    return t.resize(*size)


def wheel(t, delta):
    t.send(Scroll(t.size[0] // 2, t.size[1] // 3, delta))


@pytest.mark.parametrize("size", [(80, 24), (120, 32), (160, 40)])
def test_it_shows_away_from_the_end_and_a_click_goes_there(size):
    t = talking(size, 100)
    assert LABEL not in t.screen() and "line-099" in t.screen()
    wheel(t, -5)
    assert LABEL in t.screen() and "line-099" not in t.screen()
    wheel(t, 1)
    assert LABEL in t.screen()  # also on the way down, until the end
    focus = t.focus
    t.click("to end")
    assert t.model.scroll == 0 and t.focus == focus
    assert LABEL not in t.screen() and "line-099" in t.screen()


def test_the_wheel_down_to_the_end_hides_it():
    t = talking((80, 24), 100)
    wheel(t, -1)
    assert LABEL in t.screen()
    wheel(t, 1)
    assert LABEL not in t.screen()


def test_a_conversation_that_fits_has_none():
    t = talking((80, 24), 1)
    wheel(t, -1)
    assert LABEL not in t.screen()
