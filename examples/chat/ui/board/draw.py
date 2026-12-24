"""An artifact as nodes: each component of `agent/board.py` with the widget of tuitela that draws it."""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from functools import singledispatch

from tuitela import (
    BarChart,
    BigText,
    Button,
    Code,
    Col,
    Collapsible,
    Diagram,
    Diff,
    Fit,
    Heatmap,
    LineChart,
    Markdown,
    Panel,
    Pixels,
    Progress,
    Row,
    Stepper,
    Table,
    Text,
    fx,
)
from tuitela.widget import Node

from ...agent import board as made
from ..state import Chat

LINE_COLORS = ("$primary", "$secondary", "$success", "$warning", "$error", "$muted")
CHART_ROWS = 10
TABLE_HEAD = 2  # rows over those of a table: the names of the columns and the line under them
COLUMN_FROM = 24  # columns each one needs to stay beside the others
LABEL_ROOM = 16  # before a progress bar


def color(name: str) -> str:
    return name if name.startswith("#") else f"${name}"


def ask_this(m: Chat, prompt: str):
    """A button of an artifact: its prompt goes to the field, after what you were writing. You send it, or not."""
    text = f"{m.draft.value.rstrip()} {prompt}" if m.draft.value.strip() else prompt
    return m.set(draft=m.draft.set_text(text), menu=0, hist_pos=-1), fx.focus("draft")


def content(parts: Iterable[made.Part], place: Hashable) -> Node:
    """Components from top to bottom. `place` tells apart what the person opens in one artifact and in another."""
    return Col(*(drawn(part, (place, i)) for i, part in enumerate(parts)), gap=1)


@singledispatch
def drawn(part: made.Part, _place: Hashable) -> Node:
    raise TypeError(f"no widget draws {type(part).__name__}")


@drawn.register
def _(part: made.Words, _place):
    return Text(part.text, style=color(part.color)) if part.color else Markdown(part.text)


@drawn.register
def _(part: made.Big, _place):
    return BigText(part.text, style=color(part.color))


@drawn.register
def _(part: made.Source, _place):
    return Code(part.text, part.language or None, copy=True)


@drawn.register
def _(part: made.Changes, _place):
    return Diff(part.old, part.new)


@drawn.register
def _(part: made.Table, place):
    rows = [tuple("" if cell is None else str(cell) for cell in row) for row in part.rows]
    return Table(rows, columns=part.columns, focusable=False, key=place, height=len(rows) + TABLE_HEAD,
                 selected_style=None)


@drawn.register
def _(part: made.Bars, _place):
    return BarChart([(bar.label, bar.value) for bar in part.items], style=color(part.color))


@drawn.register
def _(part: made.Lines, _place):
    names = tuple(s.name for s in part.series)
    return LineChart([s.values for s in part.series], colors=LINE_COLORS[:len(names)],
                     legend=names if any(names) else (), height=CHART_ROWS + any(names))


@drawn.register
def _(part: made.Heat, _place):
    return Heatmap(part.rows)


@drawn.register
def _(part: made.Progress, _place):
    bar = Progress(part.value, style=color(part.color), label=True, grow=1)
    return Row(Text(part.label, wrap=False, width=LABEL_ROOM), bar, gap=1) if part.label else bar


@drawn.register
def _(part: made.Steps, _place):
    return Stepper(part.labels, min(part.current, len(part.labels)))


@drawn.register
def _(part: made.Tree, _place):
    return Col(*lines(part.items))


def lines(items: tuple[made.Branch, ...], before: str = ""):
    """All of it open: there is nothing to pick in it."""
    for i, one in enumerate(items):
        last = i == len(items) - 1
        yield Text((f"{before}{'└' if last else '├'} ", "$border"), one.label, wrap=False)
        yield from lines(one.children, before + ("  " if last else "│ "))


@drawn.register
def _(part: made.Diagram, _place):
    return Diagram(part.source)


@drawn.register
def _(part: made.Pixels, _place):
    wide = max(map(len, part.rows))
    shades = {char: color(name) for char, name in part.colors.items()}
    return Row(Pixels([[shades.get(char) for char in row.ljust(wide)] for row in part.rows]))


@drawn.register
def _(part: made.Button, place):
    return Row(Button(part.label, on_click=ask_this, value=part.prompt, key=place, focusable=False))


@drawn.register
def _(part: made.Box, place):
    return Panel(content(part.content, place), title=part.title or None, border_style="$border")


@drawn.register
def _(part: made.Section, place):
    return Collapsible(Text(part.title, style="bold"), content(part.content, place), key=place, focusable=False)


@drawn.register
def _(part: made.Columns, place):
    sides = [content(column, (place, i)) for i, column in enumerate(part.columns)]
    return Fit({0: Col(*sides, gap=1), COLUMN_FROM * len(sides): Row(*(Col(s, grow=1) for s in sides), gap=2)})
