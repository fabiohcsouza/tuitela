"""What the agent asks the person (a permission, a question): the dialog, and the answer that lets it go on."""

from __future__ import annotations

from functools import partial

from tuitela import Box, Text, Viewport, fx
from tuitela.widget import Buffer, Rect

from ..agent.bridge import Ask
from .mode import next_mode
from .question import question
from .state import Chat

MIN_ROWS, MAX_ROWS = 3, 10  # of what is asked about
MORE = "more below: wheel, ← then pgdn"  # fits in 40 columns


class Whole(Viewport):
    """What is asked about, wrapped and never cut: what is not on the screen is what a hostile command would hide. When
    it does not fit, the last row says so. It takes the room the buttons leave, and in a very
    short terminal it comes before them."""

    __slots__ = ()

    def __init__(self, text: str, reason: str) -> None:
        why = (f"{reason}\n", "$muted") if reason else ""  # first: a long command cannot push it out
        super().__init__(Box(Text(why, text), style="on $bg", padding=(0, 1)), focusable=True, grow=1,
                         min_height=MIN_ROWS, max_height=MAX_ROWS)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.child.measure(rect.w - 1)[1] > rect.h:  # 1: the scroll bar
            rect = Rect(rect.x, rect.y, rect.w, max(0, rect.h - 1))
            Text(MORE, style="$warning", wrap=False).render(buf, Rect(rect.x, rect.y + rect.h, rect.w, 1))
        super()._render(buf, rect)


def request_dialog(aid: int, msg: Ask, mode: str):
    """The dialog of request `aid`: the agent waits on its future until `answer` is called."""
    reply = partial(answer, aid=aid)
    if msg.kind == "question":
        return question(msg.subject, msg.options, title=msg.title, about=msg.about, many=msg.many, on_close=reply)
    who = msg.who or "The assistant"  # a sub-agent asks by its name
    why = f"{msg.reason} Mode: {mode} (shift+tab).".strip()
    return fx.choose(f"{who} wants to:", msg.options, title=msg.title, on_pick=reply, on_cancel=reply,
                     body=[Whole(msg.subject, why)],
                     keys={"shift+tab": partial(switched, aid=aid)})


def switched(m: Chat, _key: str, *, aid: int):
    """The mode changes and the request, which still waits for you, shows again."""
    m = next_mode(m)
    request = dict(m.asks).get(aid)
    return m if request is None else (m, request_dialog(aid, request, m.acting_mode))


def answer(m: Chat, value: str | tuple[str, ...] | None = None, *, aid: int) -> Chat:
    """The answer to request `aid` (None: the dialog was closed without one)."""
    settle(dict(m.asks).get(aid), value)
    return m.set(asks=tuple(a for a in m.asks if a[0] != aid))


def settle(request: Ask | None, value: str | tuple[str, ...] | None = None) -> None:
    """Side effect on purpose: unblocks the agent that waits for this request (None: a no)."""
    if request is not None and not request.future.done():
        request.future.set_result(value)
