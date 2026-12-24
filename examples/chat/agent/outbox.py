"""What you write while the agent works. It waits here and goes with its next request to the model, after the tools
that are running. The screen and the agent share it in one event loop, so what one took the other no longer has."""

from __future__ import annotations

from dataclasses import dataclass, replace

from pydantic_ai.messages import ModelResponse, TextPart

from .copied import repaired

INTERRUPTED = "[the user interrupted this answer to send a new message]"


@dataclass(frozen=True)
class Queued:
    id: int
    shown: str  # what you wrote, with keys masked
    full: str  # what the agent gets: also the files you mentioned
    read: tuple[tuple[str, int], ...] = ()  # (file, lines) read for it


class Outbox:
    """The messages of one conversation, and what "send now" needs to know about its turn."""

    def __init__(self) -> None:
        self.waiting: tuple[Queued, ...] = ()
        self.last = 0
        self.held = False  # after a turn you stopped, or that failed: nothing goes before you say
        self.begin()

    def begin(self) -> None:
        """A turn starts."""
        self.sent: tuple[Queued, ...] = ()  # taken by this turn
        self.messages: list | None = None  # of this turn, once it asked the model
        self.tools = 0  # running now
        self.interrupted = False

    def add(self, shown: str, full: str, read: tuple = ()) -> None:
        self.last += 1
        self.waiting = (*self.waiting, Queued(self.last, shown, full, read))

    def change(self, id: int, shown: str, full: str, read: tuple) -> bool:
        """False when it already went."""
        found = any(q.id == id for q in self.waiting)
        self.waiting = tuple(replace(q, shown=shown, full=full, read=read) if q.id == id else q for q in self.waiting)
        return found

    def remove(self, id: int) -> bool:
        left = tuple(q for q in self.waiting if q.id != id)
        found, self.waiting = len(left) < len(self.waiting), left
        return found

    def take(self) -> tuple[Queued, ...]:
        taken, self.waiting = () if self.held else self.waiting, self.waiting if self.held else ()
        self.sent += taken
        return taken

    def cut_history(self) -> tuple | None:
        """The history of an interrupted turn: all it did, with an answer for each call that had none."""
        if self.messages is None:
            return None
        return (*repaired(self.messages), ModelResponse(parts=[TextPart(content=INTERRUPTED)]))
