"""Conversations that write to each other: the harness gives the agent `list_peers` and `send_message`, and `Office`
connects them to the conversations open in the app. A message reaches an agent as data another agent wrote, never as
the user's words."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple
from uuid import NAMESPACE_OID, uuid4, uuid5

from pydantic_ai_harness.peers import PeerDelivery, PeerInfo, PeerMessage, PeerSender

from .bridge import Bridge
from .mailbox import Mailbox
from .store import HOME_SESSION

YOURS = "yours-"  # starts the id of what Home sends in a turn you started; the app writes it, never an agent


def from_home(message: PeerMessage) -> bool:
    """Whether Home sent it, in a turn you started. By its session, which the app fills in: a name can be copied.
    A message it writes on its own could carry what another chat told it to say."""
    return message.sender.id == HOME_SESSION and message.id.startswith(YOURS)


class Peer(NamedTuple):  # a dataclass would load the harness here, to look at the types
    """An open conversation, as the others see it."""

    info: PeerInfo
    mail: Mailbox
    number: int


@dataclass(frozen=True)
class WhoIsOpen:
    """The agent wants the other conversations: `future` receives them, a tuple of `Peer`."""

    run: int
    future: asyncio.Future = field(compare=False)


@dataclass(frozen=True)
class Mailed:
    """The agent of `run` wrote to conversation `to`; the message is in its inbox."""

    run: int
    to: int
    text: str


@dataclass(frozen=True)
class MailWaiting:
    """Conversation `number` has messages its agent has not read."""

    number: int
    home: bool = False  # one of them is from Home (`from_home`)


@dataclass(frozen=True)
class Reported:
    """The app wrote to home for the chat `who`, which did not; the message is in the inbox of home."""

    who: str
    text: str


def handle(session: str) -> str:
    """The name of a conversation among agents. It is that of its file, and not its number, which another conversation
    has after the app opens again: agents remember who they wrote to."""
    return f"chat-{session}"


class Office:
    """The connection of one conversation to the others (a harness `PeerConnection`)."""

    def __init__(self, bridge: Bridge, session: str, root: Path, *, yours: bool = False) -> None:
        """`yours`: you started the turn that sends."""
        self.bridge = bridge
        self.mark = YOURS if yours else ""
        self.me = PeerSender(id=session, handle=handle(session), workspace=str(root))

    async def _open(self) -> tuple[Peer, ...]:
        future = asyncio.get_running_loop().create_future()
        await self.bridge.queue.put(WhoIsOpen(self.bridge.run, future))
        return await future or ()

    async def peers(self) -> list[PeerInfo]:
        return [p.info for p in await self._open()]

    async def send(self, recipient: str, text: str, *, key: str, reply_to: str | None = None) -> PeerDelivery:
        there = next((p for p in await self._open() if p.info.id == recipient), None)
        if there is None:
            raise LookupError(recipient)
        sent = self.mark + uuid5(NAMESPACE_OID, key).hex
        message = PeerMessage(id=sent, sender=self.me, recipient=recipient, text=text,
                              sent_at=datetime.now(timezone.utc), reply_to=reply_to)
        try:
            delivery = await there.mail.inbox.receive(message)
        except OSError as e:  # the disk is full, or the folder cannot be written
            return PeerDelivery(message_id=message.id, status="refused", reason=f"it could not be kept: {e}")
        if delivery.status != "refused":
            await self.bridge.queue.put(Mailed(self.bridge.run, there.number, text))
        return delivery


def report(mail: Mailbox, session: str, root: Path, who: str, text: str):
    """Cmd: a message to home, whose inbox is `mail`, in the name of a chat that had a task."""

    async def write() -> Reported:
        me = PeerSender(id=session, handle=handle(session), workspace=str(root))
        message = PeerMessage(id=uuid4().hex, sender=me, recipient=HOME_SESSION, text=text,
                              sent_at=datetime.now(timezone.utc))
        with contextlib.suppress(OSError):  # it cannot be kept: home still shows it
            await mail.inbox.receive(message)
        return Reported(who, text)

    return write


def look_at_mail(number: int, mail: Mailbox):
    """Cmd: say so when conversation `number` has messages nobody read."""
    if not mail.used:
        return None

    async def look() -> MailWaiting | None:
        found = await mail.inbox.pending()
        return MailWaiting(number, any(map(from_home, found))) if found else None

    return look
