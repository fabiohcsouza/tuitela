"""A Switch or Checkbox alone in a row: without a label, the mark itself shows the focus."""

import pytest

from tuitela import App, Checkbox, Model, Row, Switch, Text
from tuitela.testing import Tester


class Setting(Model):
    on: bool = False


def switched(m: Setting, on: bool) -> Setting:
    return m.set(on=on)


@pytest.mark.parametrize("kind", [Switch, Checkbox])
def test_without_a_label_the_mark_shows_the_focus(kind):
    def view(_m: Setting):
        yield Row(Text("Sound "), kind(False, on_change=switched, key="a"))
        yield Row(Text("Sound "), kind(False, on_change=switched, key="b"))

    t = Tester(App(Setting(), view), (20, 2))
    styles = t.app._last.styles
    assert styles[6] != styles[20 + 6] and styles[0] == styles[20]
