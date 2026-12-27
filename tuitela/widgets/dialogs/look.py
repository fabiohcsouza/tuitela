"""The look dialog: every setting of `look` in one list, applied at once.

    return m, pick_look()       # with App(settings="myapp") the choices are kept between runs

An app with settings of its own on the screen adds them at the end: `pick_look(more=[Setting(...)], on_change=changed)`
calls `changed(m, change)` for those.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

from ...core.effects import Push
from ...core.effects import look as change_look
from ...render.look import look
from ...render.style import BORDERS, COLOR_MODES
from ...render.theme import THEMES
from .settings import Change, Setting, settings

LOOK_HELP = {  # each row, in order, and what it changes
    "theme": "the colors",
    "border": "Panel, Modal, dialogs and boxes",
    "solid": "blocks of color: buttons, checks, switches, header, footer",
    "colors": "how many colors the terminal gets",
    "tabs": "every Tabs left without look=",
    "input": "every Input and Select left without look=",
    "progress": "every Progress left without look=",
    "spinner": "every Spinner left without kind=",
    "grid": "every Table left without grid=",
    "guides": "every Tree left without guides=",
    "paginator": "every Paginator left without kind=",
}
LOOK_ROWS = tuple(LOOK_HELP)


def pick_look(*, more: Sequence[Setting] = (), on_change: Callable | None = None) -> Push:
    """Dialog with the theme, the border, the solid look, the colors and the look of each widget. Each change applies
    at once, so the screen behind shows it. `more`: settings of the app, whose changes call
    `on_change(model, change)`."""
    options = {"theme": tuple(THEMES), "border": tuple(BORDERS), "solid": (), "colors": COLOR_MODES, **look.choices}
    rows = [Setting(name, name.capitalize(), look.theme.name if name == "theme" else getattr(look, name),
                    options=options[name], help=about) for name, about in LOOK_HELP.items()]
    return settings([*rows, *more], title="Look", on_change=partial(_changed, then=on_change))


def _changed(m: Any, change: Change, *, then: Callable | None) -> Any:
    if change.key in LOOK_HELP:
        return m, change_look(**{change.key: change.value})
    return then(m, change) if then is not None else m
