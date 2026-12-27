"""Select (a closed field that opens a dropdown), SelectState and Dropdown.

    Select(m.mode, on_change=mode_changed)                                 # a SelectState in the model
    Select(m.mode, look="box", label="Mode")                               # the looks of Input
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...core.keys import PICK_KEYS, Click, row_step
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.node import UNSET, Node, Rect, Widget
from ...render.options import InputLook
from ...render.style import Style, StyleLike
from ...render.text import str_width, truncate
from ..data.list import Rows
from .field import BOX_INSET, LOOK_ROWS, draw_look, look_style, resolve_look

SELECT_CLOSE_KEYS = ("esc", "tab", "shift+tab")
SELECT_MARKER = " ›"  # with a leading space, so it does not touch the dropdown border
ARROW_ROOM = 2  # a space and the arrow
CLOSED_PAD = 4  # columns past the longest option: the arrow, and room for the marker of the dropdown
LABEL_ROOM = 6  # columns a title leaves to the border


class SelectState(Model):
    """A select box's options, the chosen one and whether the dropdown is open.

        mode: SelectState = SelectState(options=("auto", "manual", "off"))     # in the model
        Select(m.mode, on_change=mode_changed)                                # mode_changed(m, option)
        m.mode.value                                                          # "auto"

    Closed: enter or space opens. Open: ↑/↓ move, enter picks, esc or tab closes. While open, the App gives it
    every key and click (an open dropdown is never interrupted by the app's shortcuts); the `Select` widget
    handles the clicks: on an option picks it, on the box toggles it, anywhere else closes it.
    """

    options: tuple = ()
    index: int = 0
    open: bool = False
    highlighted: int = 0

    def __post_init__(self) -> None:  # the options may shrink under the index (a reload with fewer of them)
        last = max(0, len(self.options) - 1)
        object.__setattr__(self, "index", clamp(self.index, 0, last))
        object.__setattr__(self, "highlighted", clamp(self.highlighted, 0, last))

    @property
    def value(self) -> Any:
        return self.options[self.index] if self.options else None

    @property
    def keeps(self) -> tuple[str, ...]:
        return ("tab",) if self.open else ()  # tab closes the open dropdown instead of moving the focus

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        return (("↑/↓", "move"), ("enter", "pick"), ("esc", "close")) if self.open else (("enter", "open"),)

    def handles(self, msg: Any) -> bool:
        if self.open:  # an open dropdown takes every key until it closes
            return getattr(msg, "name", None) is not None
        return getattr(msg, "name", None) in PICK_KEYS

    def handle(self, msg: Any) -> SelectState:
        name = getattr(msg, "name", None)
        if not self.open:
            return self.set(open=True, highlighted=self.index) if name in PICK_KEYS else self
        if name in ("enter", " "):
            return self.set(index=self.highlighted, open=False)
        if name in SELECT_CLOSE_KEYS:
            return self.set(open=False)
        step = row_step(msg, self.highlighted, len(self.options))
        return self if step is None else self.set(highlighted=step)


class Select(Widget):
    """Select box over a `SelectState`. Closed, it shows the value; open, it lists the options in a floating
    dropdown, over whatever is below (it does not push the layout).

        Select(m.mode, on_change=mode_changed)            # the App routes keys and clicks

    Picking an option calls `on_change(model, option)`.

    `look` and `label` are those of `Input`: "plain" (the value alone), "box" (its own border, with `label` as the
    title; the other looks write it before the value, muted), "underline" or "filled" (a `$surface` block). The
    border, the line and the value are `$primary` while it has the focus. Left out, the look is `look.input`.
    """

    __slots__ = ("label", "look")
    own_targets = True

    def __init__(self, state: SelectState, *, look: InputLook | None = None, label: str = "",
                 on_change: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 style: StyleLike = None, **layout) -> None:
        look = resolve_look("Select", look)
        super().__init__(look_style(look, style), state=state, key=key, value=value, on={"change": on_change},
                         **layout)
        self.look = look
        self.label = label

    def handles(self, msg: Any) -> bool:
        state = self.state
        if isinstance(msg, Click):
            return state.open or msg.target == self._tag()
        return state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        if isinstance(msg, Click):
            target, tag = msg.target, self._tag()
            if state.open and isinstance(target, tuple) and len(target) == 2 and target[0] == tag:
                new = state.set(index=target[1], open=False)
            elif target == tag:
                new = state.set(open=not state.open, highlighted=state.index)
            else:
                new = state.set(open=False)
        else:
            new = state.handle(msg)
        changed = new.index != state.index and new.options
        return new, ((("change", new.value),) if changed else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        widest = max((str_width(o) for o in self.state.options), default=0)
        if self.look != "box":
            return str_width(self._lead()) + widest + CLOSED_PAD, LOOK_ROWS[self.look]
        sides = BOX_INSET[1] + BOX_INSET[3]
        return max(widest + ARROW_ROOM + sides, str_width(self.label) + LABEL_ROOM), LOOK_ROWS[self.look]

    def _lead(self) -> str:
        """The label written before the value; "box" titles its border with it instead."""
        return "" if self.look == "box" or not self.label else f"{self.label} "

    def _render(self, buf: Buffer, rect: Rect) -> None:
        state = self.state
        head = Rect(rect.x, rect.y, rect.w, min(rect.h, LOOK_ROWS[self.look]))
        buf.regions.append((self._tag(), head))
        inner = draw_look(buf, head, self.look, self.label, self.style, self.focused)
        if inner.w > 0 and inner.h > 0:
            self._closed(buf, Rect(inner.x, inner.y, inner.w, 1))
        if state.open and state.options:
            options = Rows(state.options, state.highlighted, style=Style(bg="$surface"), marker=SELECT_MARKER,
                           id=self._tag())
            buf.float(Dropdown(options, field_rows=head.h),
                      Rect(rect.x, rect.y + head.h, rect.w, len(state.options)))

    def _closed(self, buf: Buffer, line: Rect) -> None:
        """The label, the value and the arrow, on one row."""
        if self.style.bg is not None:
            buf.fill(line, " ", self.style.cell)
        lead = self._lead()
        buf.put(line.x, line.y, lead, (self.style | Style(fg="$muted")).cell, line)
        style = self.style | Style(fg="$primary", bold=True) if self.focused else self.style
        x = line.x + str_width(lead)
        value = self.state.value if self.state.options else ""
        buf.put(x, line.y, truncate(value, line.x + line.w - x - ARROW_ROOM), style.cell, line)
        buf.put(line.x + line.w - 1, line.y, "▴" if self.state.open else "▾", style.cell, line)


class Dropdown(Node):
    """Background of a floating menu: fills the area, draws the content on top and the shadow
    (one column to the right and one row below; `shadow=False` removes it). `field_rows` is the height of the field
    that opened it: with no room below, the menu goes above the whole field."""

    __slots__ = ("child", "field_rows", "shadow")

    def __init__(self, child: Node, style: StyleLike = "$fg on $surface", *, shadow: bool = True,
                 field_rows: int = 1, **layout) -> None:
        super().__init__(style, **layout)
        self.child = child
        self.shadow = shadow
        self.field_rows = field_rows

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.shadow:
            buf.shadow(rect)
        buf.fill(rect, " ", self.style.cell)
        self.child.render(buf, rect)
