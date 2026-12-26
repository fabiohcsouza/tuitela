"""What you do with a text selected with the mouse: answer it, or ask about it in the side chat. It goes to the field as
a marker that says where it came from, after what you already wrote."""

from __future__ import annotations

from collections.abc import Hashable

from tuitela import Selected, fx

from .board.view import BOARD
from .draft import Draft, cleaner
from .side.talk import open_side
from .state import Chat

TERMINAL_PATH = ("term",)
MAX_NAME = 40  # characters of the name of a file or of an artifact in the marker


def reply(m: Chat, selected: Selected):
    """In the field you are writing in: that of the window open over the conversation, or that of the conversation."""
    if m.beside:
        return m.set(aside=m.aside.set(draft=quoted(m, m.aside.draft, selected))), fx.focus(("aside", "draft"))
    return m.set(draft=quoted(m, m.draft, selected)), fx.focus("draft")


def ask_aside(m: Chat, selected: Selected):
    """In the side chat, which answers while the assistant works."""
    opened, focus = open_side(m)
    return opened.set(aside=opened.aside.set(draft=quoted(m, opened.aside.draft, selected))), focus


SELECT_MENU = (("Reply", reply), ("Ask in side chat", ask_aside))


def quoted(m: Chat, draft: Draft, selected: Selected) -> Draft:
    """Masked before the quote: a secret that takes two rows of the screen is not whole once each has its mark."""
    return draft.quote(where(m, selected.path), cleaner(screen=True)(selected.text))


def where(m: Chat, path: tuple[Hashable, ...]) -> str:
    """Where a selected text is, from the path of its widget."""
    if path[:1] == TERMINAL_PATH:
        return "the terminal"
    if path[:1] == ("benches",):
        bench = m.bench
        file = bench.editor.current.path if bench.on_editor else bench.files.path
        return short(file.name) if file is not None else "a file"
    if any(isinstance(part, tuple) and part[:1] == (BOARD,) for part in (path, *path)):
        return short(m.artifact) or "the whiteboard"
    if m.beside:
        return f"the {m.agent.name}"
    return "the conversation"


def short(name: str) -> str:
    """One line, with nothing that does not show."""
    return "".join(c for c in name if c.isprintable())[:MAX_NAME]
