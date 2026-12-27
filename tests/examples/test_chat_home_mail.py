"""A message of Home to a chat it opened keeps the mode of that chat; any other message asks, as before."""

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import Bridge
from chat.agent.home import HOME
from chat.agent.mail import YOURS, MailWaiting, Office, from_home, look_at_mail
from chat.agent.mailbox import Mailbox, Reading
from chat.ui.state import NEEDS_INPUT, Chat, Prefs, Talk
from chat.ui.update import update
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.peers import PeerMessage, PeerSender


def letter(sender: str = "home", *, yours: bool = True, key: str = "1", handle: str = "") -> PeerMessage:
    who = PeerSender(id=sender, handle=handle or f"chat-{sender}", workspace="/x")
    return PeerMessage(id=(YOURS if yours else "") + key, sender=who, recipient="s2", text="go on",
                       sent_at=datetime.now(timezone.utc))


def woken(*letters: PeerMessage, mode: str = "edit", ceiling: str = "edit", handed: bool = True) -> Talk:
    """The chat `s2` after it wakes for these messages."""
    there = Talk(number=2, session="s2", mode=mode, model=TestModel(), mail=Mailbox("s2"))
    home = Talk(number=HOME, session="home", handed=(("s2", "task"),) if handed else ())
    m = Chat(others=(home, there), prefs=Prefs(handed_mode=ceiling))

    async def arrive() -> MailWaiting:
        for message in letters:
            await there.mail.inbox.receive(message)
        return await look_at_mail(2, there.mail)()

    result = update(m, asyncio.run(arrive()))
    return next(t for t in result[0].talks if t.number == 2)


@pytest.mark.parametrize(("sent", "kw", "mode"), [
    (letter(), {}, "edit"),
    (letter(), {"mode": "read-only"}, "read-only"),  # you lowered it
    (letter(), {"mode": "full"}, "edit"),  # never above the ceiling
    (letter(), {"mode": "full", "ceiling": "auto"}, "auto"),
    (letter(), {"ceiling": "nonsense"}, "read-only"),
    (letter(), {"handed": False}, "read-only"),  # you opened that chat
    (letter("s9"), {}, "read-only"),
    (letter("s9", handle="chat-home"), {}, "read-only"),  # a name is not who it is
    (letter(yours=False), {}, "read-only")])  # Home wrote it on its own, woken by another chat or a goal
def test_the_mode_of_a_turn_a_message_starts(sent, kw, mode):
    there = woken(sent, **kw)
    assert there.busy and there.turn_mode == mode


def test_a_turn_of_home_does_not_read_what_others_wrote():
    async def go():
        inbox = Mailbox().inbox
        for message in (letter(), letter("s9", key="2"), letter(yours=False, key="3")):
            await inbox.receive(message)
        mail = Reading(inbox, only=from_home)
        read = await mail.take("run")
        for message in read:
            await mail.acknowledge(message.id)
        await mail.settle()
        await mail.release("run")
        return [m.sender.id for m in read], [m.sender.id for m in await inbox.pending()]

    assert asyncio.run(go()) == (["home"], ["s9", "home"])


@pytest.mark.parametrize("yours", [True, False])
def test_the_app_marks_what_you_had_home_write(yours):
    async def go():
        bridge = Bridge(run=1)
        office = Office(bridge, "home", Path("/x"), yours=yours)
        there = Mailbox()

        async def open_chats():
            return (type("P", (), {"info": type("I", (), {"id": "s2"}), "mail": there, "number": 2}),)

        office._open = open_chats
        await office.send("s2", "go on", key="k")
        return [from_home(m) for m in await there.inbox.pending()]

    assert asyncio.run(go()) == [yours]


def test_a_message_of_home_answers_no_request():
    async def go():
        bridge = Bridge(run=1)
        task = asyncio.ensure_future(bridge.give_secrets("make", ("TOKEN",)))
        ask = await bridge.queue.get()
        there = Talk(number=2, session="s2", busy=True, asks=((1, ask),), mail=Mailbox("s2"))
        assert there.status == NEEDS_INPUT
        m = Chat(others=(Talk(number=HOME, session="home", handed=(("s2", "t"),)), there))
        await there.mail.inbox.receive(letter())
        result = update(m, await look_at_mail(2, there.mail)())
        after = result[0] if isinstance(result, tuple) else result
        done = ask.future.done()
        task.cancel()
        return done, next(t for t in after.talks if t.number == 2).asks

    done, asks = asyncio.run(go())
    assert not done and len(asks) == 1
