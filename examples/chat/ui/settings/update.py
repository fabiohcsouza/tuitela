"""What the keys and the controls of the settings do."""

from __future__ import annotations

from tuitela import Click, Field, Update, fx
from tuitela.layout.overlay import BACKDROP

from ..config import HOME_KEY
from ..home import cmd_home
from ..state import Chat
from .page import BAR, QUERY, ROW, close_settings, read_again
from .rows import SECTIONS, Line, shown

settings = Update()  # it takes every key while the settings are open


def line_at(m: Chat, key: str) -> Line | None:
    return next((line for group in shown(m) for line in group.lines if line.key == key), None)


def run_line(m: Chat, key: str):
    """A control was used: the settings remember which, to come back to it."""
    line = line_at(m, key)
    if line is None or line.run is None:
        return m
    if line.waits and not m.idle:
        return m, fx.toast(f"{line.label} waits for the answer to end", "warning")
    return line.run(m.set(config=m.config.set(row=key)))


def more_of(m: Chat, key: str):
    line = line_at(m, key)
    return m if line is None or line.more is None else line.more(m.set(config=m.config.set(row=key)))


def run_first(m: Chat, _text: str):
    """enter in the search: the keys go to the first row found."""
    first = next((line.key for group in shown(m) for line in group.lines), None)
    return m if first is None else (m, fx.focus((ROW, first)))


def to_section(m: Chat, i: int) -> Chat:
    return read_again(m.set(config=m.config.set(section=SECTIONS[i], query=Field(), row="")))


@settings.key("down", help="next")
def down(m: Chat):
    return m, fx.focus_next()


@settings.key("up", help="previous")
def up(m: Chat):
    return m, fx.focus_previous()


@settings.key("left", help="sections")
def to_bar(m: Chat):
    return m, fx.focus(BAR)


@settings.key("right", "enter", help="rows")
def to_rows(m: Chat):
    return run_first(m, "")


@settings.key("/", help="search")
def to_search(m: Chat):
    return m, fx.focus(QUERY)


@settings.key(HOME_KEY, help="home")
def to_home(m: Chat):
    closed = close_settings(m)
    m, effects = closed if isinstance(closed, tuple) else (closed, None)
    moved = cmd_home(m)
    m, more = moved if isinstance(moved, tuple) else (moved, None)
    return m, [effects, more]


@settings.on(Click, target=BACKDROP)
def click_outside(m: Chat):
    return close_settings(m)


@settings.key("esc", "f2", help="close")
def leave(m: Chat):
    """The search goes first, then the settings."""
    if m.config.query.value:
        return m.set(config=m.config.set(query=Field())), fx.focus(BAR)
    return close_settings(m)
