"""The conversation, with a button over it that takes you back to the end while you read further up."""

from __future__ import annotations

from tuitela import Align, Clickable, Text, Viewport
from tuitela.widget import Buffer, Rect

from .state import Chat

TO_END = " ↓ Go to the end "


def to_end(m: Chat) -> Chat:
    return m.set(scroll=0)


class Talk(Viewport):
    """The button shows only when there is something below: a conversation that fits has none."""

    __slots__ = ()

    def _bars(self, buf: Buffer, rect: Rect, view: Rect, rows: tuple[int, int, int], cols: tuple[int, int]) -> None:
        super()._bars(buf, rect, view, rows, cols)
        offset, limit, _ = rows
        if offset < limit:
            button = Clickable(Text(TO_END, style="bold $bg on $primary", wrap=False), on_click=to_end, key="to end")
            Align(button, "center", "bottom").render(buf, view)
