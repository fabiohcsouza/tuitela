"""Running the app so that no command it left in the background outlives it, however it closes."""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import sys

from tuitela import App

from ..agent.background import stop_commands
from ..agent.voice import drop_all
from .chats import autosave
from .report import answer_for, cut
from .state import Chat

CLOSED_BY = (signal.SIGTERM,) if os.name == "nt" else (signal.SIGTERM, signal.SIGHUP)  # killed; terminal closed
SIGNALLED = 128  # what a shell adds to the signal in the exit code


def closed(signum: int, _frame: object) -> None:
    """Leave as a normal exit does, so what has to run at the end runs. Once: a second signal must not cut it."""
    for s in CLOSED_BY:
        signal.signal(s, signal.SIG_IGN)
    sys.exit(SIGNALLED + signum)


def keep_cut(m: Chat) -> None:
    """The answers that were being written are saved as far as they went, and home finds what became of its tasks."""
    for talk in m.talks:
        left, tell = answer_for(m, cut(talk), "The app was closed before it ended the task.")
        save = autosave(left) if talk.busy else None
        with contextlib.suppress(OSError):  # the others are still saved
            if save is not None:
                save()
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
