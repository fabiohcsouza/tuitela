"""A `Modal` in `Layers`: what is under it only shows; its scroll keys reach its Viewport."""

from tuitela import App, Clickable, Col, Field, Input, Layers, Modal, Model, Text, Update, Viewport
from tuitela.testing import Tester


class Page(Model):
    open: bool = True
    under: Field = Field()
    over: Field = Field()
    clicks: int = 0


def clicked(m: Page):
    return m.set(clicks=m.clicks + 1)


def view(m: Page):
    below = Col(Input(m.under, id="under"), Viewport(Col(*(Text(f"under {n}") for n in range(50))), grow=1),
                Clickable(Text("x" * 40), on_click=clicked), grow=1)
    if not m.open:
        return below
    said = Viewport(Col(*(Text(f"row {n}") for n in range(50))), anchor="bottom", grow=1)
    return Layers(below, Modal(said, Input(m.over, id="over"), width=30, height=10, shadow=False))


def app() -> Tester:
    return Tester(App(Page(), Update(), view), (40, 12))


def test_under_a_modal_nothing_takes_focus_click_or_wheel():
    t = app()
    assert t.focus == ("over",)
    t.press("tab", "tab")
    assert t.focus == ("over",)
    for y in range(12):
        t.click((1, y))
    t.scroll(1)
    assert t.model.clicks == 0 and t.focus == ("over",)


def test_the_scroll_keys_reach_the_viewport_of_the_modal():
    t = app()
    assert "row 49" in t.screen()
    t.press("home")
    assert "row 0" in t.screen()
    t.press("end", "up")
    assert "row 49" not in t.screen() and "row 46" in t.screen()
