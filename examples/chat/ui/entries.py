"""How what an agent sends becomes the messages on the screen: of the assistant, and of a sub-agent in its own chat."""

from __future__ import annotations

from tuitela import set_at

from ..agent.board import SHOW
from ..agent.bridge import Drawn
from ..agent.document import WRITE
from ..agent.stream import Delta, Thought, ToolCall, ToolResult
from .state import ARTIFACT, Entry
from .tool_text import short_result

Said = Delta | Thought | ToolCall | ToolResult


def joined(entries: tuple[Entry, ...], msg: Said) -> tuple[Entry, ...]:
    """The messages after `msg`: text goes on the last one while it is of the same kind."""
    match msg:
        case Delta(text=text):
            return written(entries, "assistant", text)
        case Thought(text=text):
            return written(entries, "thinking", text)
        case ToolCall(name=name) if name in (SHOW, WRITE):
            return entries  # what it shows comes by itself (`drawn`)
        case ToolCall():
            return (*entries, Entry("tool", msg.name, msg.args, call=msg.call))
    i = call_of(entries, msg)
    if i is None:
        return entries
    e = entries[i]
    return set_at(entries, i, e.set(detail=f"{e.detail}\n{short_result(msg.content)}", received=msg.content))


def drawn(entries: tuple[Entry, ...], msg: Drawn) -> tuple[Entry, ...]:
    """The new version of an artifact is open; the earlier ones stay where they were, in one line."""
    old = (e.set(open=False) if e.role == ARTIFACT and e.text == msg.name else e for e in entries)
    return (*old, Entry(ARTIFACT, msg.name, msg.title, open=True, received=msg.text))


def written(entries: tuple[Entry, ...], role: str, text: str) -> tuple[Entry, ...]:
    if entries and entries[-1].role == role:
        return (*entries[:-1], entries[-1].set(text=entries[-1].text + text))
    return (*entries, Entry(role, text))


def call_of(entries: tuple[Entry, ...], result: ToolResult) -> int | None:
    """Where the call of a result is: tools running side by side end in any order."""
    return latest(entries, "tool", result.call)


def latest(entries: tuple[Entry, ...], role: str, call: str | None = None) -> int | None:
    return next((i for i in range(len(entries) - 1, -1, -1)
                 if entries[i].role == role and call in (None, entries[i].call)), None)
