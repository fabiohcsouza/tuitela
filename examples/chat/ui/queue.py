"""The messages that wait while the agent works: shown over the field, edited, removed, or sent now."""

from __future__ import annotations

from functools import partial

from tuitela import Clickable, Col, Row, Text, fx

from ..agent.bridge import Delivered
from ..agent.guardrails import masked
from .chats import autosave
from .draft import message, used_pastes
from .state import Chat, Entry, counted
from .turns import begin

SEND_KEY = "alt+g"  # go now
SHOWN = 80  # characters of a waiting message
LATER = "a tool is running: it is not cut, and your message goes as soon as it ends"
GONE = "the agent already has it"


def synced(m: Chat) -> Chat:
    return m.set(queued=m.outbox.waiting)


def told(m: Chat, items) -> Chat:
    """The messages the agent got, in the conversation."""
    for q in items:
        m = m.add(Entry("user", q.shown, received=q.received))
        for name, lines in q.read:
            m = m.add(Entry("read", name, counted(lines, "line")))
    return synced(m).set(woken=0, scroll=0)


def delivered(m: Chat, msg: Delivered):
    m = told(m, msg.items)
    return m, autosave(m)


def flush(m: Chat):
    """(model, cmd): the waiting messages start a turn, when nothing else is going on and you did not stop it."""
    if not m.queued or m.outbox.held or not m.idle or not m.ready:
        return m, None
    items = m.outbox.take()
    m, answer = begin(m, "\n\n".join(q.full for q in items))
    return told(m, items), answer


def send_now(m: Chat):
    """send the waiting messages now"""
    if not m.queued:
        return None
    m.outbox.held = False
    if m.idle:
        m, answer = flush(m)
        return m, [answer, autosave(m)]
    if m.token is None:
        return m, fx.toast("it goes when the conversation is compacted")
    if m.asks or m.outbox.tools or any(not t.command for t in m.running_tasks):
        return m, fx.toast(LATER)
    m.outbox.interrupted = True
    m.token.cancel()  # side effect on purpose: the turn ends, and its end sends them
    return m


def remove(m: Chat, id: int):
    found = m.outbox.remove(id)
    return synced(m) if found else (synced(m), fx.toast(GONE))


def edit(m: Chat, id: int):
    q = next((q for q in m.queued if q.id == id), None)
    if q is None:
        return m, fx.toast(GONE)
    return m, fx.prompt("Message", title="Edit the waiting message", text=q.shown,
                        on_submit=partial(edited, id=id))


def edited(m: Chat, text: str, *, id: int):
    typed = text.strip()
    if not typed:
        return remove(m, id)
    q = next((q for q in m.queued if q.id == id), None)
    draft = m.draft.set(pasted=(*m.draft.pasted, *(q.pasted if q else ())))  # its markers win
    sent = message(m.root, draft, typed)
    if m.outbox.change(id, shown=sent.shown, full=sent.whole + sent.files, read=tuple(sent.read),
                       received=sent.received, pasted=used_pastes(draft, typed)):
        return synced(m)
    gone = synced(m).set(draft=draft.set_text(masked(typed)))
    return gone, fx.toast(f"{GONE}: your new text is in the field")


def link(label: str, on_click, **click) -> Col:
    return Col(Clickable(Text(label, style="$primary", wrap=False), on_click=on_click, **click))


def queue_rows(m: Chat):
    """Over the field, the first to go on top."""
    why = "waiting: you stopped the answer" if m.outbox.held else "goes at the next step of the agent"
    with Col():
        with Row(gap=2):
            yield Text(f"{counted(len(m.queued), 'message')} {why}", style="$muted", wrap=False)
            yield link(f"Send now ({SEND_KEY})", send_now, key="send-now")
        for q in m.queued:
            with Row(gap=2):
                first = q.shown.split("\n")[0][:SHOWN]
                yield Text(f"  {first}", wrap=False, grow=1)
                yield link("edit", edit, value=q.id, key=("edit", q.id))
                yield link("remove", remove, value=q.id, key=("remove", q.id))
