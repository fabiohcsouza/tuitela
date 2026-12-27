"""A chat that was given a task answers for it: when it ends, fails or is closed without having written to home, the app
writes in its place. And how each of them is doing, for the agent of home and for the lists."""

from __future__ import annotations

import time

from ..agent.guardrails import masked
from ..agent.mail import report
from ..agent.store import CUT, with_steps
from .plan import progress
from .state import FAILED, GOING, MINUTE, NEEDS_INPUT, WAITS, Chat, Entry, Talk, lasted

FROM_APP = "(Written by the app, not by the agent of this chat.)"
ANSWER_SHOWN = 1500  # characters of the last answer that go to home
LINE_SHOWN = 200  # and of a line about a chat


def cut(t: Talk) -> Talk:
    """The conversation as it is saved when it closes: an answer that was being written says that it did not end."""
    return t.add(Entry("error", CUT)) if t.busy else t


def last_said(t: Talk, role: str) -> str:
    return next((e.text for e in reversed(t.entries) if e.role == role), "")


def answer_for(m: Chat, t: Talk, how: str):
    """(conversation, cmd): home hears how the task ended, unless the agent wrote to it already."""
    home = next((x for x in m.talks if x.home), None)
    if not t.owes or home is None:
        return t, None
    said = last_said(t, "assistant")
    text = f"{FROM_APP} {how}" + (f"\n\nThe last it said:\n\n{said[-ANSWER_SHOWN:]}" if said else "")
    return t.set(owes=False), report(home.mail, t.session, t.root, t.name, masked(text))


def state_text(t: Talk) -> str:
    """The status, or for how many minutes an agent at work gave no sign, and the steps done of its plan."""
    state = f"Quiet {int(t.quiet) // MINUTE}m" if t.quiet else t.status
    return f"{state} {progress(t)}".rstrip()


def how_it_goes(t: Talk) -> str:
    """One line for the agent that gave it the task."""
    return with_steps(progress(t), _going(t))


def _going(t: Talk) -> str:
    if t.status == NEEDS_INPUT:
        return f"waits for the user: {t.asks[0][1].title}"[:LINE_SHOWN]
    if t.busy:
        quiet = f", and nothing came from it for {lasted(t.quiet)}: it may be stuck" if t.quiet else ""
        return f"working for {lasted(time.monotonic() - t.started)}{quiet}"
    if t.paused == GOING:
        return "interrupted when the app closed: it goes on in a moment"
    if t.paused == WAITS:
        return "interrupted when the app closed: it waits for the user to go on"
    if t.limited:
        return f"not finished, it {last_said(t, 'error')}"[:LINE_SHOWN]
    if t.status == FAILED:
        return f"failed: {last_said(t, 'error')}"[:LINE_SHOWN]
    if t.mail.left():
        return "has a message it did not read: it goes on when the user writes there"
    said = " ".join(last_said(t, "assistant").split())
    return f"ended. The last it said: {said}"[:LINE_SHOWN] if said else "did not begin"
