"""/tidy: the assistant reads the conversations that ended and proposes changes to its notes; you accept or refuse them
in a list. With the setting "Look after the memory" it reads them by itself, and the list waits for you."""

from __future__ import annotations

from functools import partial

from tuitela import Col, Help, List, ListState, Modal, Model, Text, Update, Viewport, fx

from ..agent.build import resolve_model
from ..agent.prices import Limits
from ..agent.upkeep import Proposal, Reviewed, left_out, review, settle
from .changes import COLORS
from .config import NO_PROVIDER
from .notes import changed
from .roles import FAST, role_model
from .state import Chat, Entry, counted

ENOUGH = 5  # conversations that ended, before it reads them by itself
WIDTH = 88
LIST_ROWS, DIFF_ROWS = 6, 10
LEFT_OUT = ": left out, a note changed since (/tidy looks again)"
KEYS = (("space", "accept"), ("a", "all"), ("tab", "the text"), ("enter", "done: the rest is refused"),
        ("esc", "later"))


class Tidy(Model):
    project: str = ""
    options: ListState = ListState()  # the `Proposal`s; `chosen` holds the accepted ones


update = Update()


@update.key("enter")
def done(t: Tidy):
    return t, fx.pop(t.options.chosen_items)


def label(p: Proposal) -> str:
    return f"{p.change.action} {p.note.label}"


def whole_line(line: str) -> Text:
    """It wraps, so nothing you accept is out of sight."""
    return Text(line, style=COLORS.get(line[:1], "$muted"))


def view(t: Tidy):
    p = t.options.current
    with Modal(title=f"Changes to the memory · {t.project}", width=WIDTH):
        yield List(t.options, multi=True, render=label, max_height=LIST_ROWS)
        yield Text("")
        yield Text(p.change.why, style="$muted")
        yield Viewport(Col(*map(whole_line, p.diff.split("\n"))), max_height=DIFF_ROWS, focusable=True,
                       key=("diff", t.options.index))  # each text from its first line
        yield Text("")
        yield Text(f"{len(t.options.chosen)} of {len(t.options)} accepted", style="$muted")
        yield Help(KEYS)


def cmd_tidy(m: Chat, _arg: str = ""):
    """/tidy: the changes that wait for you, or a new look at what was said."""
    if m.reviewed is not None:
        return show(m)
    if m.tidying:
        return m, fx.toast("still reading the conversations")
    if not m.ready:
        return m.add(Entry("error", NO_PROVIDER))
    m = m.set(tidying=True).add(Entry("info", "reading the conversations that ended…"))
    return m, look_back(m)


def look_back(m: Chat, *, least: int = 0):
    by = role_model(m, FAST)
    return review(resolve_model(by or m.model, m.providers), m.root, frozenset(t.session for t in m.talks),
                  least=least, by=by)


def tend(m: Chat):
    """(model, cmd) after an answer: with the setting on, once per project while the chat is open."""
    if not m.prefs.upkeep or not m.ready or m.tidying or m.reviewed is not None or m.root in m.tended:
        return m, None
    return m.set(tidying=True, tended=m.tended | {m.root}), look_back(m, least=ENOUGH)


def show(m: Chat):
    dialog = Tidy(m.reviewed.root.name, ListState(m.reviewed.proposals))
    return m, [fx.push(dialog, view, update, on_close=decided, modal=True), fx.focus("options")]


def reviewed(m: Chat, msg: Reviewed):
    price = m.limits.get(msg.by, Limits()) if msg.by else m.known
    m = m.set(tidying=False, cost=m.cost + price.cost(msg.tokens))
    if msg.error:
        return m.add(Entry("error", f"could not look after the memory: {msg.error}"))
    if msg.proposals:
        m = m.set(reviewed=msg)
        waiting = f"{counted(len(msg.proposals), 'change')} to the memory: /tidy"
        return show(m) if msg.asked else (m, fx.toast(waiting))
    m = changed(m, partial(settle, msg, ()))
    return m.add(Entry("info", "the memory needs no change")) if msg.asked else m


def decided(m: Chat, accepted: tuple[Proposal, ...] | None = None) -> Chat:
    if accepted is None or m.reviewed is None:  # esc: they wait
        return m
    refused = len(m.reviewed.proposals) - len(accepted)
    left = left_out(m.reviewed.root, accepted)
    after = changed(m, partial(settle, m.reviewed, accepted))
    if after.entries != m.entries:  # it could not write, and said so: the list waits
        return after
    m = after.set(reviewed=None)
    lines = [f"memory: {counted(len(accepted) - len(left), 'change')} made, {refused} refused"]
    lines += [f"- {label(p)}{LEFT_OUT * (p in left)}" for p in accepted]
    return m.add(Entry("info", "\n".join(lines)))
