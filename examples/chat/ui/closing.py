"""Running the app so that no command it left in the background outlives it, however it closes."""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import sys

from tuitela import App

from ..agent.background import stop_commands
from ..agent.store import NotSaved, saved_again, session_path
from ..agent.voice import drop_all
from .chats import autosave
from .report import answer_for, cut
from .resume import keep
from .state import Chat, Entry

CLOSED_BY = (signal.SIGTERM,) if os.name == "nt" else (signal.SIGTERM, signal.SIGHUP)  # killed; terminal closed
SIGNALLED = 128  # what a shell adds to the signal in the exit code
STOPPED_HERE = "the app closed here"


def closed(signum: int, _frame: object) -> None:
    """Leave as a normal exit does, so what has to run at the end runs. Once: a second signal must not cut it."""
    for s in CLOSED_BY:
        signal.signal(s, signal.SIG_IGN)
    sys.exit(SIGNALLED + signum)


def save_now(m: Chat) -> None:
    """Save a conversation, and say on the terminal, where the app no longer is, when that failed."""
    saved_again(session_path(m.session).name)  # what was told on the screen is told here again
    save = autosave(m)
    failed = save() if save is not None else None
    if isinstance(failed, NotSaved):
        print(f"{failed.what} was not saved ({failed.session}): {failed.error}", file=sys.stderr)


def keep_open(m: Chat) -> None:
    """The chats come back with the app: their records, and what the busy ones showed."""
    keep(m)
    for talk in m.talks:
        if talk.busy:
            save_now(talk.add(Entry("info", STOPPED_HERE)))


def keep_cut(m: Chat) -> None:
    """The answers that were being written are saved as far as they went, and home finds what became of its tasks.
    With a shelf they are not over: they go on at the next start."""
    if m.shelf is not None:
        keep_open(m)
        return
    for talk in m.talks:
        left, tell = answer_for(m, cut(talk), "The app was closed before it ended the task.")
        with contextlib.suppress(OSError):  # the others are still saved
            if talk.busy:
                save_now(left)
            if tell is not None:
                asyncio.run(tell())


def run(app: App, **how) -> None:
    for s in CLOSED_BY:
        signal.signal(s, closed)
    try:
        app.run(**how)
    finally:
        drop_all()
        stop_commands([(c.root, c.id) for t in app.base_model().talks for c in t.commands])
        keep_cut(app.base_model())
