"""Starting a turn of the agent, whoever asked for it: you, or a message of another conversation."""

from __future__ import annotations

import time
from functools import partial

from pydantic_ai import CancellationToken
from pydantic_ai.messages import ModelRequest, UserPromptPart

from ..agent.acp.session import Chosen
from ..agent.acp.turn import ask as ask_agent
from ..agent.build import resolve_model
from ..agent.checkpoint import Checkpoint
from ..agent.config import TASK_DOLLARS, TASK_TOKENS, TURN_REQUESTS, Gate, TaskLimits
from ..agent.crew import crew
from ..agent.goals import Work
from ..agent.owned import Owner
from ..agent.project import look
from ..agent.request import Request
from ..agent.roster import models_of
from ..agent.stream import ask
from ..agent.tree.make import in_tree
from ..agent.tree.place import tree_of
from .chats import new_run, projects
from .draft import cleaner
from .roles import AGENTS_MODEL, FAST, role_model
from .state import A_CHAT, ARTIFACT, ONLY_HOME, Chat, Entry

SPOKEN = {"user": "user", "assistant": "assistant", "tool": "tool", ARTIFACT: "assistant", "peer": "another agent"}


def said(entries: tuple[Entry, ...]) -> tuple[tuple[str, str], ...]:
    """(who, text) of what was said, with the whole results of the tools."""
    return tuple((SPOKEN[e.role], "\n".join(part for part in (e.text, e.detail, e.received) if part))
                 for e in entries if e.role in SPOKEN)


def yours(entries: tuple[Entry, ...]) -> str:
    return "\n".join(e.text for e in entries if e.role == "user")


CONTINUE = "Continue the task from where it stopped. Check what is already done before doing it again."


def task_limits(m: Chat) -> TaskLimits:
    """Those of the settings; one the file has wrong counts as the default."""
    p = m.prefs
    requests = p.turn_requests if isinstance(p.turn_requests, int) and p.turn_requests > 1 else TURN_REQUESTS
    dollars = p.task_dollars if isinstance(p.task_dollars, int | float) and p.task_dollars >= 0 else TASK_DOLLARS
    tokens = p.task_tokens if isinstance(p.task_tokens, int) and p.task_tokens > 0 else TASK_TOKENS
    return TaskLimits(requests, dollars, tokens, m.known, m.limits)


def keep_going(m: Chat):
    """alt+k, or the button: a task that a limit stopped goes on, with the limits anew."""
    if not m.limited or m.busy or not m.ready:
        return m
    return begin(m.add(Entry("user", "Continue")), CONTINUE)


def begin(m: Chat, prompt: str, *, guest: bool = False, work: Work | None = None, home: str = "",
          handed: bool = False, unasked: bool = False):
    """(model, cmd) of the conversation on the screen answering `prompt`. With `guest`, what started it did not come
    from you, so it asks before every write and command, whatever you allowed in this conversation. Only these turns
    read the messages: one that came in the middle of your own turn would act with the permissions you gave it. With
    `work`, it goes on alone towards a goal, in the mode you chose for that. `home`, with `guest`: the mode of a turn
    that a message of Home starts, which reads no other message. `handed`: the task Home opened this chat with.
    `unasked`: reports of background tasks start it; in Home it asks before each chat and task, as one of a goal
    does."""
    if tree_of(m.root) is not None and not m.root.is_dir():
        m = m.set(root=m.base, **look(m.base)).add(Entry("info", f"its worktree is gone: it works in {m.base} again"))
    mode, remembered = (home or "read-only", set()) if guest else (m.acting_mode, m.allowed)
    gate = Gate(mode)
    m, prompt = new_run(m), cleaner()(prompt)
    m.outbox.begin()
    models = {**dict(models_of(m.root)), **dict(m.crew)}  # what you picked here goes before the file of the agent
    checkpoint = None
    if m.shelf is not None and m.session:
        checkpoint = Checkpoint(m.session, guest or handed or unasked, mode)  # what you did not start comes back asking
        # before anything runs: the app can die before the first request
        checkpoint.write((*m.history, ModelRequest(parts=[UserPromptPart(content=prompt)])))
    req = Request(resolve_model(m.model, m.providers), prompt, m.history, m.run, CancellationToken(), m.effort,
                  mode, remembered, m.root, m.session, m.mail.inbox if guest else None, m.plan,
                  said(m.entries), m.known.window, work, projects(m) if m.home else None,
                  crew(m.models, m.providers, m.limits, tuple(models.items()), yours(m.entries),
                       rest=role_model(m, AGENTS_MODEL), fast=role_model(m, FAST)), m.off,
                  outbox=m.outbox, steered=not guest, gate=gate, home=bool(home), checkpoint=checkpoint,
                  manual=partial(m.manual, m) if m.manual else None, limits=task_limits(m), unasked=unasked,
                  owner=Owner(m.claims))
    m = m.set(busy=True, paused="", careful=False, gate=gate, turn_mode=mode, started=time.monotonic(), heard=0.0,
              token=req.token, team=req.tasks, failed=False, limited=False,
              wrote=(0, 0.0),
              edits=tuple(e.set(seen=True) for e in m.edits))  # going on means they were seen
    m = m.heard_from(writer(guest, home, handed))  # what they wrote is in the history from now on
    answer = ask_agent if isinstance(req.model, Chosen) else ask
    return m, in_tree(req, answer) if mode != "read-only" and beside(m) else answer(req)


def writer(guest: bool, home: str, handed: bool) -> str:
    """Who else wrote what starts a turn (`Talk.peers`), as `begin` knows it."""
    if guest and not home:
        return A_CHAT
    return ONLY_HOME if home or handed else ""


def beside(m: Chat) -> bool:
    """Whether another chat is at work in this folder, and git can give this one a worktree.

    shortcut: seen as the turn starts, among the chats of this window. What stays in the folder: a turn that goes from
    read-only to another mode or whose writes you allow one by one, one beside another window, and what this chat left
    running before it moved. A lock in the folder would tell of all of them.
    """
    return bool(not m.home and m.branch and tree_of(m.root) is None and any(t.works_in(m.root) for t in m.others))
