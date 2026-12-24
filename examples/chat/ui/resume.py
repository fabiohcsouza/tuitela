"""The chats that were open come back: what is kept of each, and the turns the app cut going on, one at a time."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from tuitela import Update, fx

from ..agent.config import MODES
from ..agent.mail import look_at_mail
from ..agent.mailbox import Mailbox
from ..agent.project import look
from ..agent.resume import Left, OpenLoaded
from ..agent.store import HOME_SESSION
from .chats import TALK_FIELDS, WAITING, restored, switch
from .queue import synced
from .state import ASK, GOING, MAIL, OFF, WAITS, Chat, Entry, Talk, counted
from .turns import begin

RESUME_EVERY = 3.0  # seconds between two agents that go on, so they do not all call their models at once
KEEP_EVERY = 2.0  # seconds: what a callback changed without a message is recorded by then
RESUME_PROMPT = (
    "The app was closed or died while you were working, and it is open again. Go on from where you were. A call marked "
    "interrupted may or may not have happened: check the state before you repeat a command or a write. What waited for "
    "a permission or an answer has to be asked again. Background commands and sub-agents were stopped. If you had "
    "already finished, just say so.")


def record(t: Talk) -> dict[str, Any] | None:
    """What brings the chat back; None for an empty one."""
    if not (t.home or t.entries or t.history or t.title or t.owes or t.paused or t.queued or t.mail.used):
        return None
    return {"number": t.number, "root": str(t.root), "title": t.title, "model": t.model_name, "mode": t.mode,
            "owes": t.owes, "woken": t.woken, "busy": t.busy or t.paused in (GOING, WAITS),
            "handed": [list(task) for task in t.handed], "commands": len(t.commands),
            "lost": [what for what, there in (("loop", t.loop), ("goals", t.quest)) if there],
            "queued": [asdict(q) for q in t.queued]}


def keep(m: Chat) -> None:
    """Side effect on purpose: the records on disk follow the chats that are open."""
    if m.shelf is None or not m.shelf.loaded:  # a write now could replace a record not read yet
        return
    open_now = set()
    for t in m.talks:
        found = record(t) if t.session and not t.loading else None
        if found is not None:
            m.shelf.keep(t.session, found)
        if found is not None or t.loading:
            open_now.add(t.session)
    for session in [s for s in m.shelf.written if s not in open_now]:
        m.shelf.forget(session)


class Keeping(Update):
    """The update of the chat: after each message, what is open is on disk."""

    def __call__(self, model: Any, msg: Any) -> Any:
        result = super().__call__(model, msg)
        keep(result[0] if isinstance(result, tuple) else result)
        return result


def keep_now(m: Chat) -> Chat:
    keep(m)
    return m


def open_loaded(m: Chat, msg: OpenLoaded):
    """The chats come back, each with what it had. Those that were working wait their turn, or for you."""
    here, first = m.number, {t.session for t in m.talks}
    for left in msg.chats:
        m = back(m, left)
    m = without_blank(switch(m, here), first)
    m.shelf.loaded = True
    going = sum(t.paused == GOING for t in m.talks)
    waiting = tuple(t for t in m.talks if t.paused == WAITS)
    said = [fx.toast(f"{counted(len(msg.chats), 'chat')} open again"
                     + (f", {going} going on" if going else ""), "success")] if msg.chats else []
    if waiting and m.prefs.resume == ASK:
        said.append(fx.confirm(f"{counted(len(waiting), 'agent')} stopped when the app closed. Continue?",
                               title="Resume work", yes="Continue", on_yes=go_on))
    return m, said


def without_blank(m: Chat, first: set[str]) -> Chat:
    """The empty chat the app opened with leaves when others came back."""
    came = next((t for t in m.talks if t.session not in first), None)
    empty = next((t for t in m.talks if t.session in first and not t.home and not t.draft.value
                  and record(t) is None), None)
    if came is None or empty is None:
        return m
    if empty.number == m.number:
        m = switch(m, came.number)
    return m.set(others=tuple(t for t in m.others if t.session != empty.session))


def back(m: Chat, left: Left) -> Chat:
    """One chat, on the screen while it is filled; what was there waits among the others."""
    if left.session == HOME_SESSION:
        there = next((t for t in m.talks if t.home), None)
        return m if there is None else filled(switch(m, there.number), left)
    if any(t.session == left.session for t in m.talks):
        return m
    here = Talk(**{name: getattr(m, name) for name in TALK_FIELDS})
    root = Path(str(left.record.get("root", "")))
    moved = not root.is_dir()
    root = m.project if moved else root
    number = 1 + max(t.number for t in m.talks)
    talk = Talk(number=number, root=root, model=m.model, session=left.session, mail=Mailbox(left.session), **look(root))
    m = m.set(**{name: getattr(talk, name) for name in TALK_FIELDS}, others=(*m.others, here))
    if left.saved is not None:
        m = m.set(**restored(m, left.saved))
    model = left.record.get("model")
    if isinstance(model, str) and isinstance(m.model, str) and m.can_use(model):
        m = m.set(model=model)
    m = filled(m, left)
    return m.set(mode="read-only") if moved else m


def filled(m: Chat, left: Left) -> Chat:
    """What the record says, over what the file of the conversation has."""
    kept = left.record
    mode = kept.get("mode") if kept.get("mode") in dict(MODES) else "read-only"
    handed = tuple((str(s), str(task)) for s, task in kept.get("handed", ()))
    m = m.set(mode=mode, title=str(kept.get("title", "")), owes=bool(kept.get("owes")),
              woken=int(kept.get("woken", 0)), handed=handed or m.handed)
    m = waiting(m, kept.get("queued", ()))
    if left.problem:
        m = m.add(Entry("error", f"could not read what was said: {left.problem}"))
    lost = [f"its {what} ended" for what in kept.get("lost", ())]
    if kept.get("commands"):
        lost.append("its background commands were stopped")
    if lost:
        m = m.add(Entry("info", f"the app closed: {', '.join(lost)}"))
    if left.history is None:
        if not m.mail.left() or m.failed or m.prefs.resume == OFF:
            return m
        return m.set(paused=MAIL, entries=tuple(e for e in m.entries if e.text != WAITING))
    paused = GOING if m.prefs.resume not in (ASK, OFF) else WAITS
    note = "it goes on in a moment" if paused == GOING else "write here to go on"
    return m.set(history=left.history, paused=paused, careful=left.guest or left.mode != mode).add(
        Entry("info", f"the app closed while it was working: {note}"))


def waiting(m: Chat, queued: list) -> Chat:
    """The messages that had not gone. They are held: after a restart nothing of yours goes before you say."""
    for q in queued:
        m.outbox.add(str(q["shown"]), str(q["full"]), tuple((str(name), int(lines)) for name, lines in q["read"]),
                     str(q["received"]), tuple((str(marker), str(text)) for marker, text in q["pasted"]))
    m.outbox.held = m.outbox.held or bool(queued)
    return synced(m)


def go_on(m: Chat) -> Chat:
    """You said to continue those that stopped."""
    def going(t: Talk) -> Talk:
        return t.set(paused=GOING) if t.paused == WAITS else t

    return going(m).set(others=tuple(map(going, m.others)))


def resume_next(m: Chat):
    """The next one that waits its turn: it goes on, or reads what was written to it."""
    there = next((t for t in m.talks if t.paused in (GOING, MAIL) and not t.loading), None)
    if there is None:
        return m
    here, m = m.number, switch(m, there.number)
    if m.paused == MAIL:
        return switch(m.set(paused=""), here), look_at_mail(there.number, there.mail)
    if not m.ready:
        return switch(m.set(paused=WAITS).add(Entry("error", "no provider for its model: it did not go on")), here)
    m, answer = begin(m, RESUME_PROMPT, guest=m.careful)
    return switch(m, here), answer
