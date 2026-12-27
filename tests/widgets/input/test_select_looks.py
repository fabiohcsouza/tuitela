"""Select(look=, label=): the looks of Input, closed and open."""

import pytest

from tuitela import App, Col, Field, Input, Model, Select, SelectState, Style, Viewport, look, render, render_to_string
from tuitela.render.options import InputLook
from tuitela.testing import Tester

OPTIONS = ("auto", "manual")
LOOK_ROWS = {"plain": 1, "box": 3, "underline": 2, "filled": 1}
CLOSED = {
    "plain": ["Mode auto      ▾"],
    "box": ["┌─ Mode ───────┐", "│ auto       ▾ │", "└──────────────┘"],
    "underline": ["Mode auto      ▾", "▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁"],
    "filled": ["Mode auto      ▾"],
}


class Form(Model):
    mode: SelectState = SelectState(options=OPTIONS)
    name: Field = Field()


def one(name: InputLook, width: int = 16, options: tuple = OPTIONS, label: str = "Mode"):
    def view(m: Form):
        return Col(Select(m.mode, look=name, label=label, id="sel"))

    return Tester(App(Form(mode=SelectState(options=options)), view), (width, 8))


def fg(color: str):
    return Style(fg=color).cell[0]


@pytest.mark.parametrize("name", LOOK_ROWS)
def test_closed_and_open_in_each_look(name):
    t = one(name)
    rows = LOOK_ROWS[name]
    assert [line.rstrip() for line in t.screen().splitlines()[:rows]] == CLOSED[name]
    t.press("enter", "down")
    lines = t.screen().splitlines()
    assert lines[rows].startswith("   auto") and lines[rows + 1].startswith(" › manual")
    assert "▴" in lines[1 if name == "box" else 0]
    t.press("enter")
    assert t.model.mode.value == "manual" and not t.model.mode.open
    t.press(" ", "esc")
    assert not t.model.mode.open


@pytest.mark.parametrize("name", LOOK_ROWS)
def test_a_click_on_any_row_of_the_field_and_on_the_label_opens_it(name):
    for x, y in ((0, 0), (1, LOOK_ROWS[name] - 1), (14, 0)):
        t = one(name)
        t.click((x, y))
        assert t.model.mode.open, (x, y)
    t.click((4, LOOK_ROWS[name] + 1))  # the second option
    assert t.model.mode.value == "manual"


@pytest.mark.parametrize("name", LOOK_ROWS)
def test_the_height_and_the_width_follow_the_look(name):
    state = SelectState(OPTIONS)
    assert Select(state, look=name).measure(40)[1] == LOOK_ROWS[name]
    labelled = Select(state, look=name, label="Mode").measure(40)[0]
    assert labelled >= len("Mode ") + len("manual")


@pytest.mark.parametrize("name", LOOK_ROWS)
def test_a_long_option_is_cut_and_a_narrow_field_keeps_the_arrow(name):
    node = Select(SelectState(("a very long option indeed",)), look=name, label="Mode").pin(False)
    drawn = render_to_string(node, 14, LOOK_ROWS[name])
    assert "…" in drawn and "▾" in drawn
    for width in range(8):
        render_to_string(node, width, LOOK_ROWS[name])


def test_the_focus_lights_the_border_the_line_and_the_value():
    state = SelectState(OPTIONS)
    assert render(Select(state, look="box").pin(True), 16, 3).styles[0][0] == fg("$primary")
    assert render(Select(state, look="box").pin(False), 16, 3).styles[0][0] == fg("$border")
    assert render(Select(state, look="underline").pin(True), 16, 2).styles[16][0] == fg("$primary")
    buf = render(Select(state, label="Mode").pin(True), 16, 1)
    assert (buf.styles[0][0], buf.styles[5][0]) == (fg("$muted"), fg("$primary"))


def test_filled_paints_the_row_and_the_other_looks_do_not():
    surface = Style(bg="$surface").cell[1]
    state = SelectState(OPTIONS)
    assert render(Select(state, look="filled"), 12, 1).styles[0][1] == surface
    assert render(Select(state, look="plain"), 12, 1).styles[0][1] != surface


def test_left_out_it_follows_the_library_look():
    state = SelectState(OPTIONS)
    assert Select(state).measure(40) == (10, 1)
    look.set(input="box")
    try:
        assert Select(state).measure(40)[1] == 3
    finally:
        look.set(input="plain")


def test_an_unknown_look_is_refused():
    with pytest.raises(ValueError, match="Select: unknown look"):
        Select(SelectState(OPTIONS), look="fancy")  # ty: ignore[invalid-argument-type]


def test_in_a_form_the_dropdown_opens_over_the_next_field():
    def view(m: Form):
        return Col(Select(m.mode, look="box", label="Mode"), Input(m.name, look="box", label="Name"))

    t = Tester(App(Form(), view), (20, 6))
    t.press("enter")
    assert t.screen().splitlines()[3].startswith(" › auto")
    t.press("down", "enter", "tab").type("ada")
    assert (t.model.mode.value, t.model.name.value) == ("manual", "ada")


@pytest.mark.parametrize("name", LOOK_ROWS)
def test_with_no_room_below_the_dropdown_opens_above_the_whole_field(name):
    def view(m: Form):
        return Col(*(["."] * 5), Select(m.mode, look=name, label="Mode"))

    height = 5 + LOOK_ROWS[name]
    t = Tester(App(Form(), view), (16, height))
    t.press("enter")
    lines = t.screen().splitlines()
    assert lines[3].startswith(" › auto") and lines[4].startswith("   manual")
    assert "▴" in lines[6 if name == "box" else 5]


@pytest.mark.parametrize("name", LOOK_ROWS)
def test_inside_a_scrolled_viewport(name):
    def view(m: Form):
        return Viewport(Col(*(["."] * 6), Select(m.mode, look=name, label="Mode", id="sel")), height=6)

    t = Tester(App(Form(), view), (16, 12))
    y = next(i for i, line in enumerate(t.screen().splitlines()) if "auto" in line)  # scrolled to the focus
    t.click((1, y))
    assert t.model.mode.open
    lines = t.screen().splitlines()
    assert any(line.startswith(" › auto") for line in lines) and any("▴" in line for line in lines)
    row = next(i for i, line in enumerate(lines) if line.startswith("   manual"))
    t.click((4, row))
    assert t.model.mode.value == "manual"
