"""What the agent asks the person (a permission, a question): the dialog, and the answer that lets it go on."""

from __future__ import annotations

from functools import partial

from tuitela import Box, Col, Text, Viewport, fx
from tuitela.widget import Buffer, Rect

from ..agent.bridge import Ask
from ..agent.fetched import readable
from ..agent.preview import Preview
from .changes import COLORS, DIFF_ROWS
from .mode import next_mode
from .question import question
from .state import Chat

MIN_ROWS, MAX_ROWS = 3, 10  # of what is asked about
MORE = "more: wheel, ← then pgdn"  # fits in 40 columns, after the number of rows


class Whole(Viewport):
    """What is asked about, wrapped and never cut, with what does not show written as its code: what is not on the
    screen is what a hostile command would hide. When it does not fit, the last row says so. It takes the room the
    buttons leave, and in a very short terminal it comes before them."""

    __slots__ = ()

    def __init__(self, text: str, reason: str, change: Preview | None = None) -> None:
        why = (f"{readable(reason)}\n", "$muted") if reason else ""  # first: a long command cannot push it out
        rows = [Text(why, readable(text)), *(changed(change) if change else ())]
        super().__init__(Box(Col(*rows), style="on $bg", padding=(0, 1)), focusable=True, grow=1,
                         min_height=MIN_ROWS, max_height=DIFF_ROWS if change and change.lines else MAX_ROWS)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        total = self.child.measure(rect.w - 1)[1]  # 1: the scroll bar
        if total > rect.h:
            rect = Rect(rect.x, rect.y, rect.w, max(0, rect.h - 1))
            more = f"{total - rect.h} {MORE}"
            Text(more, style="$warning", wrap=False).render(buf, Rect(rect.x, rect.y + rect.h, rect.w, 1))
        super()._render(buf, rect)


def changed(change: Preview):
    """The rows of a diff, wrapped and never cut at the side, as the rest of what is asked about."""
    if change.summary:
        yield Text(change.summary, style="bold $fg")
    if change.note:
        yield Text(change.note, style="$warning")
    for sign, line in change.lines:
        yield Text(readable(line), style=COLORS.get(sign, "$muted"))


def request_dialog(m: Chat, aid: int, msg: Ask):
    """The dialog of request `aid`: the agent waits on its future until `answer` is called. The mode of a background
    task is its own, and does not change there."""
    task = next((t for t in m.jobs if t.run == msg.run), None)
    reply = partial(answer, aid=aid)
    if msg.kind == "question":
        return question(msg.subject, msg.options, title=msg.title, about=msg.about, many=msg.many, on_close=reply)
    who = f"{task.name}, in the background," if task else msg.who or "The assistant"  # a sub-agent asks by its name
    mode = f"Mode: {task.gate.mode}." if task else f"Mode: {m.acting_mode} (shift+tab)."
    there = f"In {task.root}." if task and task.root != m.root and str(task.root) not in msg.reason else ""
    why = " ".join(filter(None, (there, msg.reason, mode)))
    return fx.choose(f"{who} wants to:", msg.options, title=msg.title, on_pick=reply, on_cancel=reply,
                     body=[Whole(msg.subject, why, msg.preview)],
                     keys={} if task else {"shift+tab": partial(switched, aid=aid)})


def switched(m: Chat, _key: str, *, aid: int):
    """The mode changes and the request, which still waits for you, shows again."""
    m = next_mode(m)
    request = dict(m.asks).get(aid)
    return m if request is None else (m, request_dialog(m, aid, request))


def answer(m: Chat, value: str | tuple[str, ...] | None = None, *, aid: int) -> Chat:
    """The answer to request `aid` (None: the dialog was closed without one)."""
    settle(dict(m.asks).get(aid), value)
    return m.set(asks=tuple(a for a in m.asks if a[0] != aid))


def settle(request: Ask | None, value: str | tuple[str, ...] | None = None) -> None:
    """Side effect on purpose: unblocks the agent that waits for this request (None: a no)."""
    if request is not None and not request.future.done():
        request.future.set_result(value)
