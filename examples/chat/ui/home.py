"""The chat that is always there: opening it with the app, going to it, and the chats its agent opens in projects."""

from __future__ import annotations

from tuitela import Clickable, Row, Text, fx

from ..agent.home import HOME, HomeLoaded, LookAtTasks, NewChat, claim_home, home_dir
from ..agent.mail import look_at_mail
from ..agent.mailbox import Mailbox
from ..agent.project import look
from ..agent.store import HOME_SESSION, TITLE_CHARS, load_session
from .chat_list import COLORS
from .chats import autosave, new_talk, open_chat, restored, switch, with_mail
from .report import how_it_goes, state_text
from .state import GOING, WAITS, Chat, Entry, Talk

ELSEWHERE = "Home is open in another window, or its folder cannot be written"
HANDED_KEPT = 20  # chats it gave a task to, the latest
CLOSED = "Closed"


def home_talk(model: str) -> Talk | None:
    """The conversation before what was said in it is read (`load_home`), or None when another window has it."""
    if not claim_home():
        return None
    root = home_dir()
    return Talk(number=HOME, root=root, model=model, session=HOME_SESSION, mail=Mailbox(HOME_SESSION), loading=True,
                **look(root))


def home_loaded(m: Chat, msg: HomeLoaded):
    """What was said, now that it is read: it comes before what arrived meanwhile."""
    if not any(t.home for t in m.talks):
        return m
    here, m = m.number, switch(m, HOME)
    new, title, cut_turn = m.entries, m.title, (m.history if m.paused in (GOING, WAITS) else None)
    m = m.set(entries=with_mail((), m.mail)) if msg.saved is None else m.set(**restored(m, msg.saved))
    if cut_turn is not None:  # the record was read first: its history is newer than the file
        m = m.set(history=cut_turn)
    came = {e.text for e in new if e.role == "peer"}  # they may be in the file of the messages nobody read too
    before = tuple(e for e in m.entries if e.role != "peer" or e.text not in came)
    m = m.set(entries=before + new, title=title or m.title, loading=False,
              unseen=here != HOME and bool(m.mail.left()))
    if msg.problem:
        m = m.add(Entry("error", msg.problem))
    return switch(m, here), [autosave(m) if new or title else None, look_at_mail(HOME, m.mail) if came else None]


def at_home(m: Chat) -> Chat:
    """The chat opens there, unless another window has it or there is an error to see first."""
    return m if m.entries else switch(m, HOME)


def cmd_home(m: Chat):
    """alt+a: go to the chat that is always there."""
    return open_chat(m, HOME) if any(t.home for t in m.talks) else (m, fx.toast(ELSEWHERE, "warning"))


# ---------------------------------------------------------------- the tasks it handed out


def chat_wanted(m: Chat, msg: NewChat) -> Chat:
    """A chat in a project, for a task. It waits in the list: what is on the screen stays. Side effect on purpose: tells
    the agent its name."""
    if msg.future.done():
        return m
    title = msg.title[:TITLE_CHARS]
    there = new_talk(m, msg.root).set(title=title)
    there = there.set(model=msg.model) if msg.model else there
    msg.future.set_result(there.session)
    back = switch(there, m.number)
    return back.set(menu=m.menu, hist_pos=m.hist_pos, handed=(*m.handed, (there.session, title))[-HANDED_KEPT:])


def look_at_tasks(m: Chat, msg: LookAtTasks) -> Chat:
    """Side effect on purpose: answers the agent that waits. It reads itself how the closed ones ended."""
    if not msg.future.done():
        chats = {t.session: t for t in m.talks}
        msg.future.set_result(tuple(
            (session, title, how_it_goes(chats[session]) if session in chats else "") for session, title in m.handed))
    return m


def open_handed(m: Chat, session: str):
    """The chat with the task; one that was closed comes back from its file."""
    there = next((t for t in m.talks if t.session == session), None)
    return open_chat(m, there.number) if there is not None else (m, load_session(session))


def handed_rows(m: Chat) -> list:
    """The latest first, each with the state of its chat."""
    chats = {t.session: t for t in m.talks}
    rows = []
    for session, title in reversed(m.handed):
        there = chats.get(session)
        status, color = (state_text(there), COLORS[there.status]) if there else (CLOSED, "$muted")
        row = Row(Text(title, wrap=False, grow=1), Text(f" {status}", style=color, wrap=False))
        rows.append(Clickable(row, on_click=open_handed, value=session, key=("handed", session), tip="open the chat"))
    return rows
