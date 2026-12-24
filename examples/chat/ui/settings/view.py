"""The settings, in a window over the conversation: the sections at the left; at the right the search and the rows,
with their controls."""

from __future__ import annotations

from tuitela import Button, Col, Footer, Input, Modal, Row, Switch, Tabs, Text, Viewport

from ..state import Chat
from .page import BAR, QUERY, ROW, SECTIONS
from .rows import Line, shown
from .update import more_of, run_first, run_line, to_section

WIDTH, HEIGHT = 108, 36  # the same for every section, so the window does not jump


def settings_view(m: Chat):
    c = m.config
    searching = bool(c.query.value.strip())
    bar = Tabs(SECTIONS, -1 if searching else SECTIONS.index(c.section), vertical=True, on_change=to_section, key=BAR)
    page = Col(Input(c.query, placeholder="search the settings (/)", on_submit=run_first, key=QUERY),
               Viewport(Col(*rows(m), gap=1), grow=1), gap=1, grow=1)
    return Modal(Row(bar, page, gap=3, grow=1), Text(""), Footer(), title="Settings", width=WIDTH, height=HEIGHT,
                 shadow=False)


def rows(m: Chat):
    for section, error in m.config.errors:
        if section == m.config.section:
            yield Text(error, style="$error")
    groups = shown(m)
    if not groups:
        yield Text("nothing found", style="$muted")
    for group in groups:
        yield Text(group.title, style="bold $secondary")
        yield from map(line_view, group.lines)


def line_view(line: Line):
    with Row(gap=2):
        with Col(grow=1):
            yield Text(line.label)
            if line.help:
                yield Text(line.help, style="$muted")
        if line.more is not None:
            yield Button("Edit", on_click=more_of, value=line.key, key=("edit", line.key))
        if line.on is not None:
            yield Switch(line.on, on_change=run_line, value=line.key, key=(ROW, line.key))
        elif line.button:  # a row with none only tells
            yield Button(line.button, on_click=run_line, value=line.key, key=(ROW, line.key))
