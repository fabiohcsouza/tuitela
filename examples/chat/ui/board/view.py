"""An artifact in the conversation, and the whiteboard: the last version of each one, beside what is said."""

from __future__ import annotations

from collections.abc import Hashable

from tuitela import Clickable, Col, Collapsible, Panel, Row, Tabs, Text, Viewport, fx, lazy

from ...agent import board
from ..commands import toggle_entry
from ..config import BOARD_KEY
from ..state import Chat, Entry
from .draw import content

ALL = "All"
NAME_ROOM = 24  # columns of a tab
BOARD = "board"
EMPTY = "Nothing here yet. Ask for a chart, a table, a diagram or a drawing: it shows in the chat and stays here."


def drawing(text: str, place: Hashable):
    """The nodes of an artifact. A conversation saved by another version, or changed by hand, says what is wrong."""
    try:
        return content(board.read(text).content, place)
    except ValueError as e:
        return Text(f"could not show it: {e}", style="$error")


def artifact_view(e: Entry, i: int):
    """In the conversation: closed, it is one line."""
    title = Text((e.detail, "bold"), (f"  {e.text}", "$muted"))
    body = Panel(drawing(e.received, ("said", i)), border_style="$border", padding=(0, 1)) if e.open else Text("")
    return Collapsible(title, body, open=e.open, summary="click to view", on_toggle=toggle_entry, value=i,
                       focusable=False, id=("entry", i))


def cmd_board(m: Chat):
    """f9: show or hide the whiteboard; from the files, it takes their place."""
    if m.board_shown:
        return m.set(board_open=False), fx.focus("draft")
    return m.set(board_open=True, bench_open=False), fx.focus("draft")


def open_artifact(m: Chat, name: str):
    return m.set(board_open=True, bench_open=False, artifact=name), fx.focus("draft")


def pick_tab(m: Chat, i: int) -> Chat:
    return m.set(artifact=m.artifacts[i - 1].text if i else "")


def short(title: str) -> str:
    return title if len(title) <= NAME_ROOM else f"{title[:NAME_ROOM - 1]}…"


def titled(e: Entry):
    return Col(Text(e.detail, style="bold $primary"), drawing(e.received, (BOARD, e.text)), gap=1)


def board_view(m: Chat):
    shown = m.artifacts
    at = next((i for i, e in enumerate(shown, 1) if e.text == m.artifact), 0)
    close = Clickable(Text("×", style="$muted"), on_click=cmd_board, key="close-board",
                      tip=f"hide the whiteboard ({BOARD_KEY})")
    labels = (ALL, *(short(e.detail) for e in shown))
    yield Row(Tabs(labels, at, on_change=pick_tab, key="board-tabs", grow=1), Text(" "), close)
    if not shown:
        yield Text(EMPTY, style="$muted", grow=1)
        return
    picked = shown[at - 1:at] if at else shown
    yield Viewport(Col(*(lazy(titled, e, key=(BOARD, e.text)) for e in picked), gap=2), key=(BOARD, m.number, at),
                   focusable=True, selectable=True, grow=1)
