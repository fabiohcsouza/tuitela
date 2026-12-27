"""The chat of a sub-agent: what it says goes there, and you write to it, while it works or after. While it does the
work of the assistant, what you write reaches it at its next step; after that, each message is a turn of its own, and
the assistant hears nothing of it."""

from __future__ import annotations

import time
from dataclasses import replace

from pydantic_ai import CancellationToken

from tuitela import Click, Update, fx
from tuitela.layout.overlay import BACKDROP

from ...agent.build import resolve_model
from ...agent.copied import lent, repaired
from ...agent.prices import Limits
from ...agent.request import Request
from ...agent.roster import SIDE
from ...agent.stream import SAID, Done, Failed, ask
from ...agent.stream import STOPPED as ENDED_BY_YOU
from ..chats import autosave
from ..commands import toggle_entry, toggle_raw
from ..config import HOME_KEY
from ..draft import Message, cleaner, message
from ..entries import joined, latest
from ..home import cmd_home
from ..pasted import show_pasted
from ..roles import AGENTS_MODEL, role_model
from ..state import BROKEN, DONE, RUNNING, STOPPED, Chat, Entry, Task
from ..tasks import change_task, stop_task
from ..turns import said as spoken
from ..turns import task_limits
from ..usage import charge
from .talk import new_side

side = Update()


@side.key("esc", help="back to the conversation")
@side.on(Click, target=BACKDROP)
def close_side(m: Chat):
    """What you were writing stays for when you open it again."""
    return change_task(m, m.aside.id, draft=m.aside.draft).set(aside=None), fx.focus_back()


side.key(HOME_KEY, help="home")(cmd_home)
side.key("ctrl+n", when="aside_mine")(new_side)
side.key("alt+o")(show_pasted)


@side.key("ctrl+c", when="agent_running")
def stop_agent(m: Chat):
    return stop_task(m, m.agent.id)


@side.key("ctrl+o", "ctrl+r")
def toggle_latest(m: Chat, key) -> Chat:
    """The latest thinking, open or closed; the latest answer, as received or formatted."""
    role, toggle = ("thinking", toggle_entry) if key.name == "ctrl+o" else ("assistant", toggle_raw)
    i = latest(m.agent.entries, role)
    return m if i is None else toggle(m, i)


# ---------------------------------------------------------------- writing to it


def write(m: Chat, text: str):
    """enter in its field. The message stays there when it cannot go now."""
    task, said = m.agent, message(m.root, m.aside.draft, text.strip())
    if not said.shown:
        return m
    full = said.whole + said.files
    if task.state == RUNNING:
        if task.token is not None:
            return m, fx.toast("it is still answering: enter again when it ends")
        if task.team is None or not task.team.steer(task.id, full):
            return m, fx.toast("it is ending: enter again in a moment")
        return sent(m, task, said)
    if m.lack(model_for(m, task)) and (spare := role_model(m, AGENTS_MODEL)):
        m = change_task(m, task.id, model=spare)
        task = m.agent
    if why := m.lack(model_for(m, task)):
        return m, fx.toast(why, "warning")
    m, answer = follow(sent(m, task, said), task.id, full)
    return m, answer


def sent(m: Chat, task: Task, said: Message) -> Chat:
    lines = [Entry("read", name, part) for name, part in said.read]
    wrote = Entry("user", said.shown, received=said.received)
    m = change_task(m, task.id, entries=(*task.entries, wrote, *lines), title=task.title or said.shown)
    return m.set(aside=m.aside.set(draft=m.aside.draft.clear()))


def model_for(m: Chat, task: Task):
    """The task has the name of its model; a ready Model has only the conversation's."""
    return m.model if task.model == m.model_name else task.model


def follow(m: Chat, task_id: str, prompt: str):
    """A turn of the sub-agent alone, with the permissions of the conversation: you are the one who asks."""
    task = next(t for t in m.tasks if t.id == task_id)
    history = task.history
    if history is None:
        history = lent(m.history, turn_so_far(m)) if task.name == SIDE.name else past(task)
    run = 1 + max(m.run_seq, m.run)
    req = Request(resolve_model(model_for(m, task), m.providers), prompt, history, run, CancellationToken(), m.effort,
                  m.mode, m.remembered, m.root, f"{m.session}-{task.id}", member=task.name,
                  limits=replace(task_limits(m), price=m.limits.get(task.model, Limits())))
    m = change_task(m.set(run_seq=run), task_id, state=RUNNING, run=run, token=req.token, history=history,
                    started=time.monotonic(), ended=0.0)
    return m, ask(req)


def past(task: Task) -> tuple:
    """What it did for the assistant, ready to go on from."""
    return repaired(task.team.history(task.id)) if task.team is not None else ()


def turn_so_far(m: Chat) -> str:
    """What was said since you last wrote, while the assistant works."""
    if not m.busy:
        return ""
    since = latest(m.entries, "user") or 0
    return cleaner()("\n\n".join(f"{who}: {text}" for who, text in spoken(m.entries[since:])))


# ---------------------------------------------------------------- what comes from it


def follow_up(m: Chat, task: Task, msg):
    """A message of a turn you started here. None: what it asks and changes goes the way of the assistant's."""
    if isinstance(msg, SAID):
        return change_task(m, task.id, entries=joined(task.entries, msg))
    if not isinstance(msg, (Done, Failed)):
        return None
    i, o = msg.tokens[:2]
    m, paid = charge(m.set(tokens=(m.tokens[0] + i, m.tokens[1] + o)), task.model, msg.tokens, msg.apart)
    state, entries = DONE, task.entries
    if isinstance(msg, Failed):
        state = STOPPED if msg.error == ENDED_BY_YOU else BROKEN
        entries = (*entries, Entry("error", msg.error))
    m = change_task(m, task.id, state=state, entries=entries, token=None, history=msg.history or task.history,
                    ended=time.monotonic())
    return m, [paid, autosave(m)]
