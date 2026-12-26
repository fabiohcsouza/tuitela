"""The chat that is always there: opening it with the app, going to it, and the chats its agent opens in projects."""

from __future__ import annotations

from dataclasses import replace

from tuitela import Clickable, Row, Text, fx

from ..agent.bridge import Ask
from ..agent.config import MODES
from ..agent.hands import WhoWorks
from ..agent.home import BRIEF, HOME, HomeLoaded, LookAtTasks, NewChat, RenameChat, claim_home, home_dir
from ..agent.mail import handle, look_at_mail
from ..agent.mailbox import Mailbox
from ..agent.project import look
from ..agent.store import HOME_SESSION, TITLE_CHARS, load_session
from .chat_list import COLORS
from .chats import autosave, new_talk, open_chat, restored, switch, with_mail
from .report import how_it_goes, state_text
from .roles import HANDED_MODEL, role_model
from .state import GOING, WAITS, Chat, Entry, Talk
from .turns import begin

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
    there = new_talk(m, msg.root).set(title=title, mode=handed_mode(m) if msg.edits else "read-only")
    model = msg.model or role_model(m, HANDED_MODEL)  # what the call names goes before the setting
    there = there.set(model=model) if model else there
    there, answer = briefed(there, m.name, msg.brief)
    msg.future.set_result((there.session, answer is not None))
    back = switch(there, m.number)
    handed = (*m.handed, (there.session, title))[-HANDED_KEPT:]
    back = back.set(menu=m.menu, hist_pos=m.hist_pos, handed=handed)
    if answer is None:
        return back
    return back, [autosave(next(t for t in back.talks if t.session == there.session)), answer]


def handed_mode(m: Chat) -> str:
    """The ceiling the user chose; what is not a mode is the strictest one."""
    return m.prefs.handed_mode if m.prefs.handed_mode in dict(MODES) else "read-only"


def briefed(there: Chat, sender: str, brief: str):
    """(conversation, cmd) with its task begun, or cmd None. The turn is not one of a message: your choice of mode and
    what you allowed in the settings hold in it."""
    if not brief or not there.ready:
        return there, None
    note = f"Opened by Home in `{there.mode}` mode: {dict(MODES)[there.mode]}. shift+tab or /permissions changes it."
    there = there.add(Entry("peer", brief, sender)).add(Entry("info", note)).set(owes=True)
    return begin(there, f"{BRIEF}\n\n{brief}", handed=True)


def look_at_tasks(m: Chat, msg: LookAtTasks) -> Chat:
    """Side effect on purpose: answers the agent that waits. It reads itself how the closed ones ended."""
    if not msg.future.done():
        chats = {t.session: t for t in m.talks}
        if msg.waiting:
            msg.future.set_result(any(session in chats and chats[session].owes for session, _ in m.handed))
            return m
        msg.future.set_result(tuple(
            (session, chats[session].name, how_it_goes(chats[session])) if session in chats else (session, title, "")
            for session, title in m.handed))
    return m


def rename_wanted(m: Chat, msg: RenameChat):
    """A chat it opened takes a new name, unless you gave it one. Side effect on purpose: the agent learns why not."""
    if msg.future.done():
        return m
    session, given = next(((s, t) for s, t in m.handed if msg.chat in (handle(s), s)), ("", ""))
    there = next((t for t in m.talks if t.session == session), None)
    problem = "it is not a chat you opened" if not session else "it is closed" if there is None else ""
    if not problem and there.title not in ("", given):
        problem = f"the user named it {there.title!r}"
    if not msg.title:
        problem = "the title is empty"
    msg.future.set_result(problem)
    if problem:
        return m
    named = switch(m, there.number).set(title=msg.title)
    save = autosave(named)
    back = switch(named, m.number)
    handed = tuple((s, msg.title if s == session else t) for s, t in m.handed)
    return back.set(menu=m.menu, hist_pos=m.hist_pos, handed=handed), save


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
        row = Row(Text(there.name if there else title, wrap=False, grow=1), Text(f" {status}", style=color, wrap=False))
        rows.append(Clickable(row, on_click=open_handed, value=session, key=("handed", session), tip="open the chat"))
    return rows


def naming_chats(m: Chat, msg: Ask) -> Ask:
    """The request says which chats started the turn, by the names you see."""
    if not msg.chats:
        return msg
    names = {handle(t.session): t.name for t in m.talks}
    said = ", ".join(f"“{names[c]}” ({c})" if c in names else c for c in msg.chats)
    return replace(msg, reason=f"Asked while answering {said}. {msg.reason}")


def who_works(m: Chat, msg: WhoWorks) -> Chat:
    """The chats at work in the folder, over it or under it. Side effect on purpose: answers the agent that waits.

    shortcut: only the chats of this window; a lock in the folder would see those of another.
    """
    if not msg.future.done():
        msg.future.set_result(tuple(
            t.name for t in m.talks
            if not t.home and (not t.idle or t.running_tasks or t.turns_aside or t.loop or t.paused == GOING)
            and (t.root.is_relative_to(msg.root) or msg.root.is_relative_to(t.root))))
    return m
