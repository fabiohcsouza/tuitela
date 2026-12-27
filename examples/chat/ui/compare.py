"""The window that reads a long text and scrolls: yours against the original of this version (and, when an update
changed it, what changed in the original), or one of the fixed texts."""

from __future__ import annotations

from functools import partial

from tuitela import Button, Col, Help, Modal, Model, Row, Text, Update, Viewport, fx

from ..agent.fetched import readable
from ..agent.library import kept_original, own_text, path_of
from ..agent.prompts import Prompt, keep_mine, original_changed
from ..agent.trace import hunks
from .changes import COLORS, DIFF_WIDTH
from .settings.page import changed, failed
from .state import Chat

KEEP = "Keep mine"
AGAINST = "Yours against the original of this version"
SINCE = "What changed in the original since you began yours"
SAME_TEXT = "the same as the original"
CLOSE = "Close"
ROWS = 18  # of the diff, before it scrolls


class Compare(Model):
    title: str
    lines: tuple[tuple[str, str], ...]  # (text, style)
    newer: bool = False  # the original changed: it offers to keep yours


compare_keys = Update()


def closed(c: Compare, option: str = CLOSE):
    return c, fx.pop(option)


compare_keys.key("enter", "esc")(closed)


def view(c: Compare):
    with Modal(title=c.title, width=DIFF_WIDTH):
        yield Viewport(Col(*(Text(text, style=style) for text, style in c.lines)), max_height=ROWS, focusable=True,
                       key="compared")
        yield Text("")
        with Row(gap=2):
            yield Button(CLOSE, on_click=closed, value=CLOSE, key="close")
            if c.newer:
                yield Button(KEEP, on_click=closed, value=KEEP, key="keep")
        yield Help((("pgup/pgdn", "scroll"), ("tab", "the buttons"), ("esc", "close")))


def diff(title: str, old: str, new: str) -> list[tuple[str, str]]:
    """A part of the window. Its lines wrap: a paragraph of a prompt is one line."""
    found = hunks(old.strip(), new.strip())
    lines = [(readable(line), COLORS.get(line[:1], "$muted")) for line in found.split("\n")] if found else [
        (SAME_TEXT, "$muted")]
    return [(title, "bold $secondary"), *lines, ("", "")]


def compare(m: Chat, *, prompt: Prompt):
    try:
        theirs = own_text(path_of(prompt.kind, prompt.name))
        newer = original_changed(prompt)
        lines = diff(AGAINST, prompt.original, prompt.original if theirs is None else theirs)
        if newer:
            lines += diff(SINCE, kept_original(prompt.kind, prompt.name), prompt.original)
    except (OSError, ValueError) as e:
        return failed(m, f"could not compare {prompt.label}: {e}")
    return m, window(Compare(prompt.label, tuple(lines), newer), on_close=partial(compared, prompt=prompt))


def window(dialog: Compare, on_close=None) -> list:
    """Opens it, on its text: the arrows scroll."""
    return [fx.push(dialog, view, compare_keys, on_close=on_close, modal=True), fx.focus("compared")]


def compared(m: Chat, option: str | None = None, *, prompt: Prompt):
    return keep(m, prompt=prompt) if option == KEEP else m


def keep(m: Chat, *, prompt: Prompt):
    return changed(m, partial(keep_mine, prompt), prompt.label)
