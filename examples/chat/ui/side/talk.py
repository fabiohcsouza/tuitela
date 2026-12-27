"""The side chat: you talk about the conversation, or anything in it, while the assistant works. It starts with a copy
of the conversation, only reads, and the assistant hears nothing of it."""

from __future__ import annotations

import time

from tuitela import fx

from ...agent.roster import SIDE
from ..state import DONE, Chat, Task
from ..tasks import add_task, opened

SIDE_ID = "side-"  # how the id of its task begins


def cmd_side(m: Chat):
    """alt+q: the side chat of this conversation, as you left it."""
    return open_side(m)


def new_side(m: Chat):
    """ctrl+n in the side chat: another one, which knows the conversation as it is now."""
    return m if m.agent_running else open_side(m, new=True)


def open_side(m: Chat, *, new: bool = False):
    found = [t for t in m.tasks if t.name == SIDE.name]
    if new or not found:
        now = time.monotonic()
        number = 1 + max((int(t.id.removeprefix(SIDE_ID)) for t in found), default=0)
        task = Task(id=f"{SIDE_ID}{number}", name=SIDE.name, title="", model=m.model_name, state=DONE, root=m.root,
                    started=now, ended=now)
        m = add_task(m, task)
    else:
        task = found[-1]
    return opened(m, task), fx.focus(("aside", "draft"))
