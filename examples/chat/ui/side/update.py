"""The chat of a sub-agent: what it says goes there, and you write to it, while it works or after. While it does the
work of the assistant, what you write reaches it at its next step; after that, each message is a turn of its own, and
the assistant hears nothing of it."""

from __future__ import annotations

import time

from pydantic_ai import CancellationToken

from tuitela import Click, Scroll, Update, fx
from tuitela.layout.overlay import BACKDROP

from ...agent.build import resolve_model
from ...agent.copied import repaired
from ...agent.guardrails import masked
from ...agent.prices import Limits, turn_cost
from ...agent.request import Request
from ...agent.stream import SAID, Done, Failed, ask
from ...agent.stream import STOPPED as ENDED_BY_YOU
from ..chats import autosave
from ..commands import toggle_entry, toggle_raw
from ..config import HOME_KEY
from ..entries import joined, latest
from ..home import cmd_home
from ..mentions import attach_files
from ..state import BROKEN, DONE, RUNNING, STOPPED, Chat, Entry, Task, counted
from ..tasks import change_task, stop_task

PAGE = 10  # lines of pgup and pgdn
WHEEL = 3  # and of each step of the mouse wheel

side = Update()


@side.key("esc", help="back to the conversation")
@side.on(Click, target=BACKDROP)
def close_side(m: Chat):
    return m.set(aside=None), fx.focus("draft")


side.key(HOME_KEY, help="home")(cmd_home)


@side.key("ctrl+c", when="agent_running")
def stop_agent(m: Chat):
    return stop_task(m, m.agent.id)


@side.key("ctrl+o", "ctrl+r")
def toggle_latest(m: Chat, key) -> Chat:
    """The latest thinking, open or closed; the latest answer, as received or formatted."""
    role, toggle = ("thinking", toggle_entry) if key.name == "ctrl+o" else ("assistant", toggle_raw)
    i = latest(m.agent.entries, role)
    return m if i is None else toggle(m, i)


@side.key("pgup", "pgdn")
def page(m: Chat, key) -> Chat:
    return scrolled(m, PAGE if key.name == "pgup" else -PAGE)


@side.on(Scroll)
def wheel(m: Chat, msg: Scroll) -> Chat:
    return scrolled(m, -msg.delta * WHEEL)


def scrolled(m: Chat, lines: int) -> Chat:
    return m.set(aside=m.aside.set(scroll=max(0, m.aside.scroll + lines)))


# ---------------------------------------------------------------- writing to it


def write(m: Chat, text: str):
    """enter in its field. The message stays there when it cannot go now."""
    task, text = m.agent, masked(text.strip())
    if not text:
        return m
    full, read = attach_files(m.root, text)
    full = masked(full)  # with the files: no agent gets a key
    if task.state == RUNNING:
        if task.token is not None:
            return m, fx.toast("it is still answering: enter again when it ends")
        if task.team is None or not task.team.steer(task.id, full):
            return m, fx.toast("it is ending: enter again in a moment")
        return sent(m, task, text, read)
    if not m.can_use(model_for(m, task)):
        return m, fx.toast(f"no provider for {task.model}: alt+c in the conversation adds one", "warning")
    m, answer = follow(sent(m, task, text, read), task.id, full)
    return m, answer


def sent(m: Chat, task: Task, text: str, read) -> Chat:
    lines = [Entry("read", name, counted(n, "line")) for name, n in read]
    m = change_task(m, task.id, entries=(*task.entries, Entry("user", text), *lines))
    return m.set(aside=m.aside.set(draft=m.aside.draft.clear(), scroll=0))


def model_for(m: Chat, task: Task):
    """The task has the name of its model; a ready Model has only the conversation's."""
    return m.model if task.model == m.model_name else task.model


def follow(m: Chat, task_id: str, prompt: str):
    """A turn of the sub-agent alone, with the permissions of the conversation: you are the one who asks."""
    task = next(t for t in m.tasks if t.id == task_id)
    history = task.history if task.history is not None else past(task)
    run = 1 + max(m.run_seq, m.run)
    req = Request(resolve_model(model_for(m, task), m.providers), prompt, history, run, CancellationToken(), m.effort,
                  m.mode, m.remembered, m.root, f"{m.session}-{task.id}", member=task.name)
    m = change_task(m.set(run_seq=run), task_id, state=RUNNING, run=run, token=req.token, history=history,
                    started=time.monotonic(), ended=0.0)
    return m, ask(req)


def past(task: Task) -> tuple:
    """What it did for the assistant, ready to go on from."""
    return repaired(task.team.history(task.id)) if task.team is not None else ()


# ---------------------------------------------------------------- what comes from it


def follow_up(m: Chat, task: Task, msg):
    """A message of a turn you started here. None: what it asks and changes goes the way of the assistant's."""
    if isinstance(msg, SAID):
        return change_task(m, task.id, entries=joined(task.entries, msg))
    if not isinstance(msg, (Done, Failed)):
        return None
    i, o = msg.tokens[:2]
    known = m.limits.get(task.model, Limits())
    m = m.set(tokens=(m.tokens[0] + i, m.tokens[1] + o),
              cost=m.cost + turn_cost(msg.tokens, known, msg.apart, m.limits))
    state, entries = DONE, task.entries
    if isinstance(msg, Failed):
        state = STOPPED if msg.error == ENDED_BY_YOU else BROKEN
        entries = (*entries, Entry("error", msg.error))
    m = change_task(m, task.id, state=state, entries=entries, token=None, history=msg.history or task.history,
                    ended=time.monotonic())
    return m, autosave(m)
