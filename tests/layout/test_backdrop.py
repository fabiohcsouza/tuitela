"""A layer with `backdrop=True`: what it darkens is only drawn, and the layer alone takes focus, keys and clicks."""

import pytest

from tuitela import Align, App, Button, Click, Layers, Modal, Model, Text, Update, render_to_string
from tuitela.testing import Tester


class Page(Model):
    opened: bool = True
    pressed: tuple[str, ...] = ()


def press(m: Page, name: str) -> Page:
    return m.set(pressed=(*m.pressed, name))


update = Update()


@update.on(Click)
def clicked(m: Page, msg: Click) -> Page:
    return press(m, str(msg.target))


@update.key("esc", when="opened")
def close(m: Page) -> Page:
    return m.set(opened=False)


def view(m: Page):
    under = Align(Button("Under", on_click=press, value="under", key="under"), "left", "top")
    if not m.opened:
        return under
    return Layers(under, Modal(Button("Over", on_click=press, value="over", key="over"), width=20))


def test_only_the_layer_over_a_backdrop_takes_the_focus():
    t = Tester(App(Page(), update, view), (40, 12))
    assert t.focus == ("over",) and "Under" in t.screen()
    t.press("tab", "enter")
    assert t.focus == ("over",) and t.model.pressed == ("over",)


def test_what_is_under_takes_the_focus_again_when_the_layer_leaves():
    t = Tester(App(Page(), update, view), (40, 12))
    t.press("esc", "enter")
    assert t.focus == ("under",) and t.model.pressed == ("under",)


def test_a_click_outside_the_window_is_of_the_backdrop():
    t = Tester(App(Page(), update, view), (40, 12))
    t.click((1, 0))  # where the button under it is
    assert t.model.pressed == ("backdrop",)


@pytest.mark.parametrize(("side", "left"), [("left", 1), ("center", 15), ("right", 29)])
def test_a_modal_goes_to_the_side_asked(side, left):
    screen = render_to_string(Modal(Text("hi"), width=10, side=side, shadow=False), 40, 7)
    row = next(line for line in screen.split("\n") if "hi" in line)
    assert len(row) - len(row.lstrip()) == left
