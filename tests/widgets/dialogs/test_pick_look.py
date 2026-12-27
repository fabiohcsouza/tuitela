"""The look dialog: every setting of the look, and those an app adds."""

from tuitela import App, Model, Setting, Text, Update, fx, look
from tuitela.testing import Tester
from tuitela.widgets.dialogs.look import LOOK_HELP, LOOK_ROWS


class Screen(Model):
    zoom: bool = False


def changed(m: Screen, change) -> Screen:
    return m.set(**{change.key: change.value})


def opened(**kw) -> Tester:
    update = Update()

    @update.key("l")
    def show(m: Screen):
        return m, fx.pick_look(**kw)

    return Tester(App(Screen(), update, view), (90, 30)).press("l")


def view(m: Screen):
    return Text(f"zoom {m.zoom}")


def test_it_has_every_setting_and_applies_it_at_once():
    assert set(look.choices) | {"theme", "border", "solid", "colors"} == set(LOOK_HELP)
    t = opened().press(*["down"] * LOOK_ROWS.index("tabs"), "right")
    assert look.tabs == "box" and t.dialog is not None


def test_the_app_gets_the_changes_of_its_own_settings_only():
    t = opened(more=(Setting("zoom", "Zoom", False),), on_change=changed)
    t.press(*["down"] * LOOK_ROWS.index("solid"), "enter").press(*["down"] * (len(LOOK_ROWS) - 2), "enter")
    assert look.solid and t.model.zoom
