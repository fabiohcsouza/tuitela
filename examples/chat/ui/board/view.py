"""An artifact in the conversation, and the whiteboard: the last version of each one, beside what is said."""

from __future__ import annotations

from collections.abc import Hashable
from functools import partial
from pathlib import Path

from editor.files import language_of

from tuitela import Button, Clickable, Code, Col, Collapsible, Markdown, Panel, Row, Tabs, Text, Viewport, fx, lazy

from ...agent import board, document
from ..commands import toggle_entry
from ..config import BOARD_KEY
from ..state import Chat, Entry
from .draw import content
from .save import cmd_copy, cmd_save

ALL = "All"
NAME_ROOM = 24  # columns of a tab
PROSE = (".md", ".markdown")
FOLD = 2000  # characters of a line of code: a Viewport cuts what is past 4096 columns
BOARD = "board"
EMPTY = ("Nothing here yet. Ask for a chart, a table, a diagram, a drawing or a document: it shows in the chat "
         "and stays here.")


def read_text(text: object) -> board.Artifact | document.Document:
    """What a message keeps. The file of a conversation changed by hand can have anything in its place."""
    if not isinstance(text, str):
        raise ValueError("it is not text")
    return document.read(text)


def read_entry(text: object) -> board.Artifact | document.Document | None:
    try:
        return read_text(text)
    except ValueError:
        return None


def drawing(text: object, place: Hashable, source: bool = False):
    """The nodes of an artifact or of a document. A conversation saved by another version, or changed by hand, says
    what is wrong."""
    try:
        made = read_text(text)
    except ValueError as e:
        return Text(f"could not show it: {e}", style="$error")
    if isinstance(made, document.Document):
        return page(made, source)
    return content(made.content, place)


def prose(made: document.Document) -> bool:
    return made.name.lower().endswith(PROSE)


def page(made: document.Document, source: bool):
    """Code, and a Markdown asked for as written, keep their lines: a very long one is folded to be read whole."""
    if prose(made) and not source:
        return Markdown(made.text)
    lines = made.text.expandtabs(4).split("\n")
    folded = "\n".join(line[i:i + FOLD] for line in lines for i in range(0, len(line) or 1, FOLD))
    return Code(folded, "markdown" if prose(made) else language_of(Path(made.name)))


def card(made: document.Document, key: Hashable):
    """A document in one line: its text is only on its tab."""
    lines = len(made.text.removesuffix("\n").split("\n"))
    note = f"  {made.name} · {lines} {'line' if lines == 1 else 'lines'}"
    return Clickable(Text((made.title, "bold"), (note, "$muted")), on_click=open_artifact, value=made.name, key=key,
                     tip="read it on the whiteboard")


def artifact_view(e: Entry, i: int):
    """In the conversation: closed, it is one line. A document is always one, and opens on the whiteboard."""
    if isinstance(made := read_entry(e.received), document.Document):
        return card(made, ("entry", i))
    title = Text((e.detail, "bold"), (f"  {e.text}", "$muted"))
    body = Panel(drawing(e.received, ("said", i)), border_style="$border", padding=(0, 1)) if e.open else Text("")
    return Collapsible(title, body, open=e.open, summary="click to view", on_toggle=toggle_entry, value=i,
                       focusable=False, id=("entry", i))


def cmd_board(m: Chat):
    """f9: show or hide the whiteboard; from the files, it takes their place."""
    if m.board_shown:
        return m.set(board_open=False), fx.focus("draft")
    return m.set(board_open=True, bench_open=False, tasks_open=False), fx.focus("draft")


def open_artifact(m: Chat, name: str):
    m = m.set(board_open=True, bench_open=False, tasks_open=False, artifact=name, source_shown=False)
    return m, fx.focus("draft")


def pick_tab(m: Chat, i: int) -> Chat:
    return m.set(artifact=m.artifacts[i - 1].text if i else "", source_shown=False)


def short(title: str) -> str:
    return title if len(title) <= NAME_ROOM else f"{title[:NAME_ROOM - 1]}…"


def titled(e: Entry):
    if isinstance(made := read_entry(e.received), document.Document):
        return card(made, ("document", e.text))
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
    made = read_entry(shown[at - 1].received) if at else None
    sideways = False
    if isinstance(made, document.Document):
        yield actions(made, m.source_shown)
        sideways = m.source_shown or not prose(made)
        body = lazy(drawing, shown[at - 1].received, (BOARD, made.name), m.source_shown, key=(BOARD, made.name))
    else:
        picked = shown[at - 1:at] if at else shown
        body = Col(*(lazy(titled, e, key=(BOARD, e.text)) for e in picked), gap=2)
    yield Viewport(body, key=(BOARD, m.number, at), sideways=sideways, focusable=True, selectable=True, grow=1)


def toggle_source(m: Chat) -> Chat:
    return m.set(source_shown=not m.source_shown)


def actions(made: document.Document, source: bool):
    """What is done with a document. Each button keeps the text it was drawn with."""
    save = Button("Save…", on_click=partial(cmd_save, name=made.name, text=made.text), key="save-document")
    copy = Button("Copy", on_click=partial(cmd_copy, text=made.text), key="copy-document")
    label = "Formatted" if source else "Source"
    other = [Button(label, on_click=toggle_source, key="document-source")] if prose(made) else []
    return Row(save, copy, *other, Text(made.name, style="$muted", wrap=False), gap=1)
