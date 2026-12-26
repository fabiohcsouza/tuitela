"""Messages between the open conversations: who can be written to, what arrived, and waking the one that got it."""

from __future__ import annotations

from ..agent.config import MODES
from ..agent.home import HOME
from ..agent.mail import Mailed, MailWaiting, Peer, PeerInfo, Reported, WhoIsOpen, handle, look_at_mail
from .chats import WAITING, autosave, switch
from .home import handed_mode
from .state import NEEDS_INPUT, Chat, Entry, Talk
from .turns import begin

WAKE_LIMIT = 5  # turns in a row that messages can start in a conversation, so two agents never go on forever
WAKE_PROMPT = "Another agent wrote to you: read the message, do what makes sense, and answer it if it needs an answer."


HELD = "a limit stopped the task: what arrived waits, and is read after you press alt+k or write here"


def peer(t: Talk) -> Peer:
    status = "waiting" if t.status == NEEDS_INPUT else "running" if t.busy else "idle"
    info = PeerInfo(id=t.session, handle=handle(t.session), title=t.name, workspace=str(t.root), branch=t.branch,
                    status=status, waiting_for=t.asks[0][1].title if t.asks else "")
    return Peer(info, t.mail, t.number)


def who_is_open(m: Chat, msg: WhoIsOpen) -> Chat:
    """Side effect on purpose: answers the agent that waits for the list."""
    if not msg.future.done():
        msg.future.set_result(tuple(peer(t) for t in m.talks if t.number != m.number))
    return m


def mailed(m: Chat, msg: Mailed):
    """The message shows in the conversation it was sent to, which is not the one on the screen."""
    there = next((t for t in m.others if t.number == msg.to), None)
    if there is None:
        return m
    given = m.home and any(session == there.session for session, _ in m.handed)
    got = there.add(Entry("peer", msg.text, m.name)).set(owes=there.owes or given)
    m = m.set(others=tuple(got if t is there else t for t in m.others), owes=m.owes and msg.to != HOME)
    # saved now: a conversation that never answered would not come back with its message
    kept = next(t for t in m.others if t.number == msg.to)
    return m, [autosave(kept), look_at_mail(there.number, there.mail)]


def reported(m: Chat, msg: Reported):
    """Home hears of a task from the app: the chat that had it did not write."""
    home = switch(m, HOME)
    if not home.home:
        return m
    home = home.add(Entry("peer", msg.text, msg.who))
    return switch(home, m.number), [autosave(home), look_at_mail(HOME, home.mail)]


def mail_waiting(m: Chat, msg: MailWaiting):
    """An idle agent wakes to read its messages; one that is working does it when its answer ends. Between
    two turns of a loop they wait: what another agent wrote must not be in what goes on alone with your permissions."""
    there = switch(m, msg.number)
    if there.number != msg.number or not there.idle or not there.ready or there.loop:
        return m
    # a turn has the whole limit of a task again, and only you give it that
    if held := HELD if there.limited else WAITING if there.woken >= WAKE_LIMIT else "":
        said = bool(there.entries) and there.entries[-1].text == held
        return m if said else switch(there.add(Entry("info", held)), m.number)
    mode = home_turn(m, there) if msg.home else ""
    there, answer = begin(there.set(woken=there.woken + 1), WAKE_PROMPT, guest=True, home=mode)
    return switch(there, m.number), answer


def home_turn(m: Chat, there: Chat) -> str:
    """The mode of a turn that Home's message starts in a chat it opened: that of the chat, never above the ceiling you
    chose. "" for a chat it did not open: by what Home keeps, not by what the message says."""
    home = next((t for t in m.talks if t.home), None)
    if home is None or all(session != there.session for session, _ in home.handed):
        return ""
    names = tuple(dict(MODES))  # from the one that asks most to the one that asks least
    return min(there.acting_mode, handed_mode(m), key=names.index)
