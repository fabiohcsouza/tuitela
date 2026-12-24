"""Starting a turn of the agent, whoever asked for it: you, or a message of another conversation."""

from __future__ import annotations

import time

from pydantic_ai import CancellationToken
from pydantic_ai.messages import ModelRequest, UserPromptPart

from ..agent.build import resolve_model
from ..agent.checkpoint import Checkpoint
from ..agent.crew import crew
from ..agent.goals import Work
from ..agent.guardrails import masked
from ..agent.request import Request
from ..agent.roster import models_of
from ..agent.stream import ask
from .chats import new_run, projects
from .state import ARTIFACT, Chat, Entry

SPOKEN = {"user": "user", "assistant": "assistant", "tool": "tool", ARTIFACT: "assistant", "peer": "another agent"}


def said(entries: tuple[Entry, ...]) -> tuple[tuple[str, str], ...]:
    """(who, text) of what was said, with the whole results of the tools."""
    return tuple((SPOKEN[e.role], "\n".join(part for part in (e.text, e.detail, e.received) if part))
                 for e in entries if e.role in SPOKEN)


def yours(entries: tuple[Entry, ...]) -> str:
    return "\n".join(e.text for e in entries if e.role == "user")


def begin(m: Chat, prompt: str, *, guest: bool = False, work: Work | None = None):
    """(model, cmd) of the conversation on the screen answering `prompt`. With `guest`, what started it did not come
    from you, so it asks before every write and command, whatever you allowed in this conversation. Only these turns
    read the messages: one that came in the middle of your own turn would act with the permissions you gave it. With
    `work`, it goes on alone towards a goal, in the mode you chose for that."""
    mode, remembered = ("read-only", set()) if guest else (m.acting_mode, m.allowed)
    m = new_run(m)
    models = {**dict(models_of(m.root)), **dict(m.crew)}  # what you picked here goes before the file of the agent
    checkpoint = None
    if m.shelf is not None and m.session:
        checkpoint = Checkpoint(m.session, guest, mode)
        # before anything runs: the app can die before the first request
        checkpoint.write((*m.history, ModelRequest(parts=[UserPromptPart(content=masked(prompt))])))
    req = Request(resolve_model(m.model, m.providers), masked(prompt), m.history, m.run, CancellationToken(), m.effort,
                  mode, remembered, m.root, m.session, m.mail.inbox if guest else None, m.plan,
                  said(m.entries), m.known.window, work, projects(m) if m.home else None,
                  crew(m.models, m.providers, m.limits, tuple(models.items()), yours(m.entries)), m.off,
                  checkpoint=checkpoint)
    m = m.set(busy=True, paused="", careful=False, started=time.monotonic(), heard=0.0, token=req.token,
              team=req.tasks, failed=False,
              wrote=(0, 0.0),
              edits=tuple(e.set(seen=True) for e in m.edits))  # going on means they were seen
    return m, ask(req)
