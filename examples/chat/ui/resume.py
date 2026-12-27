"""The chats that were open come back: what is kept of each, and the turns the app cut going on, one at a time."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from tuitela import Update, fx

from ..agent.config import MODES
from ..agent.home import load_home
from ..agent.mail import look_at_mail
from ..agent.mailbox import Mailbox
from ..agent.project import look
from ..agent.resume import Left, OpenLoaded, OpenSeen, Seen, load_open
from ..agent.store import HOME_SESSION
from ..agent.tree.place import project_of
from .chats import TALK_FIELDS, WAITING, read_whole, shown_again, switch
from .queue import synced
from .state import A_CHAT, ASK, GOING, MAIL, OFF, WAITS, WRITERS, Chat, Entry, Talk, counted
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
            "owes": t.owes, "woken": t.woken, "launched": t.launched, "peers": t.peers,
            "busy": t.busy or t.paused in (GOING, WAITS),
            "handed": [list(task) for task in t.handed], "commands": len(t.commands),
            "jobs": len(t.jobs),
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


def open_seen(m: Chat, msg: OpenSeen):
    """What was said in each chat shows at once; what its agent needs to go on is read meanwhile."""
    here, first = m.number, {t.session for t in m.talks}
    for seen in msg.chats:
        m = shown_early(m, seen)
    m = without_blank(switch(m, here), first)
    homes = any(t.home and t.loading for t in m.talks)
    return m, [load_home if homes else None, load_open(m.shelf)]


def shown_early(m: Chat, seen: Seen) -> Chat:
    there = next((t for t in m.talks if t.session == seen.session), None)
    if (there is not None and not there.loading) or (there is None and seen.session == HOME_SESSION):
        return m  # it is here already, or another window has it
    m = switch(m, there.number) if there is not None else joined(m, seen.session, seen.record)
    entries = shown_again(seen.entries)
    return m.set(entries=(*entries, *m.entries), early=len(entries), loading=True)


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
    there = next((t for t in m.talks if t.session == left.session), None)
    if (there is not None and not there.loading) or (there is None and left.session not in m.shelf.locks):
        return m  # it is here already, or was closed while it was read
    m = switch(m, there.number) if there is not None else joined(m, left.session, left.record)
    m = m.set(loading=False, early=0) if left.saved is None else read_whole(m, left.saved)
    model = left.record.get("model")
    if isinstance(model, str) and isinstance(m.model, str) and m.can_use(model):
        m = m.set(model=model)
    m = filled(m, left)
    return m if folder_of(left.record).is_dir() else m.set(mode="read-only")


def folder_of(record: dict) -> Path:
    """Where it worked; its project, when that was a worktree that is gone."""
    root = Path(str(record.get("root", "")))
    return root if root.is_dir() else project_of(root)


def joined(m: Chat, session: str, record: dict) -> Chat:
    """A tab for a chat that comes back, on the screen. Its folder may be gone: then it is where new ones start."""
    here = Talk(**{name: getattr(m, name) for name in TALK_FIELDS})
    root = folder_of(record) if folder_of(record).is_dir() else m.project
    talk = Talk(number=1 + max(t.number for t in m.talks), root=root, model=m.model, session=session,
                title=str(record.get("title", "")), mail=Mailbox(session), **look(root))
    return m.set(**{name: getattr(talk, name) for name in TALK_FIELDS}, others=(*m.others, here))


def filled(m: Chat, left: Left) -> Chat:
    """What the record says, over what the file of the conversation has."""
    kept = left.record
    mode = kept.get("mode") if kept.get("mode") in dict(MODES) else "read-only"
    handed = tuple((str(s), str(task)) for s, task in kept.get("handed", ()))
    m = m.set(mode=mode, title=str(kept.get("title", "")), owes=bool(kept.get("owes")),
              woken=int(kept.get("woken", 0)), launched=int(kept.get("launched", 0)),
              peers=strictest(kept.get("peers", "")), handed=handed or m.handed)
    m = waiting(m, kept.get("queued", ()))
    if left.problem:
        m = m.add(Entry("error", f"could not read what was said: {left.problem}"))
    lost = [f"its {what} ended" for what in kept.get("lost", ())]
    if kept.get("commands"):
        lost.append("its background commands were stopped")
    if kept.get("jobs"):
        lost.append("its background tasks were stopped")
    if lost:
        m = m.add(Entry("info", f"the app closed: {', '.join(lost)}"))
    history = left.history
    if history is None and m.owes and kept.get("jobs"):  # it goes on without them, since Home waits for its answer
        history = m.history
    if history is None:
        if not m.mail.left() or m.failed or m.prefs.resume == OFF:
            return m
        return m.set(paused=MAIL, entries=tuple(e for e in m.entries if e.text != WAITING))
    paused = GOING if m.prefs.resume not in (ASK, OFF) else WAITS
    note = "it goes on in a moment" if paused == GOING else "write here to go on"
    return m.set(history=history, paused=paused, careful=left.guest or left.mode != mode).add(
        Entry("info", f"the app closed while it was working: {note}"))


def strictest(peers: Any) -> str:
    """Who else wrote, as the record says; what is not known counts as another chat."""
    return peers if peers in WRITERS else A_CHAT


def waiting(m: Chat, queued: list) -> Chat:
    """The messages that had not gone. They are held: after a restart nothing of yours goes before you say."""
    for q in queued:
        m.outbox.add(str(q["shown"]), str(q["full"]), tuple((str(name), str(part)) for name, part in q["read"]),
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
