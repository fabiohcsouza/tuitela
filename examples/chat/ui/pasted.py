"""What is behind a marker: a click on it, in the field or in a message sent with it, or alt+o, opens the text in a
window that only reads."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable
from functools import lru_cache
from itertools import accumulate

from tuitela import Autocomplete, Box, Click, Input, Modal, Model, Text, Viewport, fx
from tuitela.core.state import lines_of
from tuitela.render.style import as_style
from tuitela.render.text import str_width
from tuitela.widget import Buffer, Node, Rect
from tuitela.widgets.input.field import scroll_start
from tuitela.widgets.input.wrap import screen_rows, wrap_starts

from .draft import MARKER, Draft, cleaner
from .mentions import MENTIONED
from .state import Chat, Entry

# the targets of a click on a marker
IN_FIELD = "pasted"  # (IN_FIELD, marker)
IN_MESSAGE = "sent"  # (IN_MESSAGE, the whole message)
WIDTH = 110
KEYS = "esc close · ↑/↓ pgup/pgdn home/end scroll"
SENT = "Message as sent"


class Pasted(Model):
    """The window."""

    title: str
    text: str


@lru_cache(maxsize=4)  # the window is measured at more than one width in a frame
def _wrapped(text: str, width: int) -> tuple[list[str], list[int]]:
    """The lines of `text` and the row where each starts when wrapped at `width`; the last item is how many rows."""
    lines = text.split("\n")
    return lines, list(accumulate((len(wrap_starts(line, width)) for line in lines), initial=0))


class Numbered(Node):
    """A text with line numbers, wrapped. In a Viewport only the rows on screen are read."""

    __slots__ = ("text",)

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text

    def _layout(self, width: int) -> tuple[list[str], list[int], int]:
        """(lines, first rows, columns of the numbers) at `width` columns."""
        gutter = len(str(self.text.count("\n") + 1)) + 2
        return *_wrapped(self.text, max(1, width - gutter)), gutter

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, self._layout(max_w)[1][-1]

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lines, firsts, gutter = self._layout(rect.w)
        number = (as_style("$muted") | self.style).cell
        for row in range(max(0, -rect.y), min(rect.h, firsts[-1], buf.h - rect.y)):
            i = bisect_right(firsts, row) - 1
            starts, part = wrap_starts(lines[i], max(1, rect.w - gutter)), row - firsts[i]
            end = starts[part + 1] if part + 1 < len(starts) else len(lines[i])
            if not part:
                buf.put(rect.x, rect.y + row, str(i + 1).rjust(gutter - 2), number, rect)
            buf.put(rect.x + gutter, rect.y + row, lines[i][starts[part] : end], self.style.cell, rect)


def pasted_view(p: Pasted):
    with Modal(title=p.title, subtitle=KEYS, width=WIDTH):
        yield Viewport(Numbered(p.text), grow=1)


def opened(m: Chat, title: str, text: str):
    return m, fx.push(Pasted(title, text.expandtabs(4)), pasted_view, modal=True)


def open_marker(m: Chat, draft: Draft, marker: str):
    return opened(m, marker[1:-1], cleaner()(dict(draft.pasted)[marker]))


def open_sent(m: Chat, received: str):
    return opened(m, SENT, cleaner()(received))  # a secret may have been kept after it was sent


def writing(m: Chat) -> Draft:
    """The field you write in: that of the window over the conversation, or that of the conversation."""
    return m.aside.draft if m.beside else m.draft


def show_pasted(m: Chat):
    """alt+o: the marker at the cursor, else the last of the field, else the last message sent with one."""
    draft = writing(m)
    if found := draft.markers():
        at = next((f for f in found if f.start() <= draft.cursor <= f.end()), found[-1])
        return open_marker(m, draft, at[0])
    entries = m.agent.entries if m.beside else m.entries
    if sent := next((e.received for e in reversed(entries) if e.role == "user" and e.received), ""):
        return open_sent(m, sent)
    return m, fx.toast("there is no pasted text")


def marker_clicked(m: Chat, msg: Click):
    match msg.target:
        case (where, marker) if where == IN_FIELD:
            return open_marker(m, writing(m), marker)
        case (where, received) if where == IN_MESSAGE:
            return open_sent(m, received)
    return None  # not on a marker


# ---------------------------------------------------------------- where the markers are


def _clickable(buf: Buffer, area: Rect, text: str, row: tuple[int, int],
               markers: Iterable[tuple[re.Match[str], tuple[str, str]]]) -> None:
    """The click targets of the `markers` in the characters `row` of `text`, drawn at the start of `area`."""
    start, end = row
    for found, target in markers:
        lo, hi = max(found.start(), start), min(found.end(), end)
        if lo < hi:
            cell = Rect(area.x + str_width(text[start:lo]), area.y, str_width(text[lo:hi]), 1)
            buf.regions.append((target, cell.intersect(area)))


def in_field(draft: Draft) -> list[tuple[re.Match[str], tuple[str, str]]]:
    return [(found, (IN_FIELD, found[0])) for found in draft.markers()]


class PromptField(Autocomplete):
    """The message field, with the markers as click targets."""

    __slots__ = ()

    def _render(self, buf: Buffer, rect: Rect) -> None:
        super()._render(buf, rect)
        draft = self.state
        if not draft.pasted or rect.w <= 0:
            return
        index, text = lines_of(draft.content), draft.value
        line = index.line_of(draft.cursor)
        # the rows as the TextArea of the field draws them
        rows = screen_rows(index, max(0, line - rect.h + 1), line, draft.cursor - index.start(line), rect.w, rect.h)
        for y, row in enumerate(rows):
            area = Rect(rect.x, rect.y + y, rect.w, 1)
            _clickable(buf, area, text, (row.start + row.a, row.start + row.b), in_field(draft))


class SideField(Input):
    """The field of the window over the conversation, with the markers as click targets."""

    __slots__ = ()

    def _field(self, buf: Buffer, rect: Rect) -> None:
        super()._field(buf, rect)
        draft = self.state
        if draft.pasted:
            text = draft.value
            _clickable(buf, rect, text, (scroll_start(text, draft.cursor, rect.w), len(text)), in_field(draft))


# ---------------------------------------------------------------- a message of yours


class SentText(Text):
    """A message with pastes. Only its markers are click targets, so the rest can be selected."""

    __slots__ = ("received",)

    def __init__(self, *parts, received: str) -> None:
        super().__init__(*parts)
        self.received = received

    def _render(self, buf: Buffer, rect: Rect) -> None:
        super()._render(buf, rect)
        markers = [(found, (IN_MESSAGE, self.received)) for found in MARKER.finditer(self.plain)]
        for y, (start, end, _) in enumerate(self._lines(rect.w)):
            _clickable(buf, Rect(rect.x, rect.y + y, rect.w, 1), self.plain, (start, end), markers)


def user_view(e: Entry):
    """A message you sent. Its markers look like links, and are."""
    parts = [("> ", "$muted")]
    for i, chunk in enumerate(MARKER.split(e.text) if e.received else [e.text]):
        if i % 2:  # a marker
            parts.append((chunk, "underline $primary"))
            continue
        pos = 0
        for mt in MENTIONED.finditer(chunk):
            parts += [chunk[pos : mt.start()], (mt.group(0), "$secondary")]
            pos = mt.end()
        parts.append(chunk[pos:])
    text = SentText(*parts, received=e.received) if e.received else Text(*parts)
    return Box(text, style="on $surface", padding=(0, 1))
