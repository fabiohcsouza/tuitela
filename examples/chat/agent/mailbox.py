"""Where a conversation gets what the others write to it: in a file beside its own, so a message nobody read is still
there when the conversation comes back."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Sequence
from functools import cached_property
from pathlib import Path

from pydantic import TypeAdapter
from pydantic_ai.messages import ModelSource
from pydantic_ai_harness.peers import LocalPeerInbox, PeerMessage, PeerMessagePart

from .store import state_dir


class Mailbox:
    """The inbox of the conversation `session`; in memory without one. It is made when it is first used: the harness
    takes long to load, and the screen does not wait for it.

    shortcut: two windows with the same conversation write over each other's file, lock it when people open one twice.
    """

    def __init__(self, session: str = "") -> None:
        self.path = mail_path(session) if session else None

    @cached_property
    def inbox(self) -> LocalPeerInbox:
        if self.path is not None and self.path.exists():
            check(self.path)
        return LocalPeerInbox(path=self.path)

    @property
    def used(self) -> bool:
        """Whether there can be a message in it."""
        return "inbox" in vars(self) or (self.path is not None and self.path.exists())

    def left(self) -> tuple[tuple[str, str], ...]:
        """(who, text) of the messages in the file that no agent read."""
        found = letters(self.path) if self.path is not None else None
        return tuple((str(e["sender"]["handle"]), str(e["text"])) for e in found or ())


class Reading:
    """The inbox during one turn. What the agent read leaves the file only when the turn ends (`settle`): the harness
    lets it go as soon as it is in a request, and a turn that is cut there would lose it."""

    def __init__(self, inbox: LocalPeerInbox, *, only: Callable[[PeerMessage], bool] | None = None,
                 of_home: bool = False) -> None:
        """`only`: the turn reads these; the others stay for a later one. `of_home`: a message of Home started it."""
        self.inbox = inbox
        self.only, self.of_home = only, of_home
        self.taken: dict[str, PeerMessage] = {}
        self.read: list[PeerMessage] = []

    async def take(self, run_id: str) -> Sequence[PeerMessage]:
        found = await self.inbox.take(run_id)
        if self.only is not None:
            found = [message for message in found if self.only(message)]
        self.taken |= {message.id: message for message in found}
        return found

    async def acknowledge(self, message_id: str) -> None:
        self.read.append(self.taken[message_id])

    async def release(self, run_id: str) -> None:
        await self.inbox.release(run_id)

    async def settle(self) -> None:
        for message in self.read:
            await self.inbox.acknowledge(message.id)


def as_read(message: PeerMessage) -> PeerMessagePart:
    """The message in the history, as the harness puts it there: data of another agent, never the user's words."""
    return PeerMessagePart(content=message.text, source=ModelSource(f"peer `{message.sender.handle}`"),
                           sender=message.sender.handle, id=message.id, message=message)


def mail_path(session: str) -> Path:
    return state_dir() / "mail" / f"{Path(session).name}.json"


def check(path: Path) -> None:
    """A file that cannot be read is put aside, never written over."""
    try:
        TypeAdapter(list[PeerMessage]).validate_json(json.dumps(letters(path)))
    except ValueError:
        os.replace(path, path.with_suffix(".bad"))


def letters(path: Path) -> list[dict] | None:
    """The messages in the file; None when it is not one the harness wrote."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))["messages"]
        return found if all(isinstance(e["text"], str) and e["sender"]["id"] and e["sender"]["handle"]
                            for e in found) else None
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        return None
