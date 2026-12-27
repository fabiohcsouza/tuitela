"""Your choice of permissions, from shift+tab, /permissions, the settings or the dialog of a request."""

from __future__ import annotations

from ..agent.config import MODES, lowest
from .state import Chat


def next_mode(m: Chat) -> Chat:
    """shift+tab: move to the next permission mode."""
    names = tuple(dict(MODES))
    return set_mode(m, names[(names.index(m.acting_mode) + 1) % len(names)])


def set_mode(m: Chat, mode: str) -> Chat:
    """It holds for the conversation, for the goals that go on and, from its next call on, for the turn that runs. A
    background task goes with it, never above what it began with."""
    if m.gate is not None:
        m.gate.mode = mode  # side effect on purpose: the agent that runs reads it
    for task in m.tasks:
        if task.background:  # also one that ended: you can go on talking with it
            task.gate.mode = lowest(task.ceiling, mode)
    if m.quest is not None and m.quest.going:
        m = m.set(quest=m.quest.set(mode=mode))
    return m.set(mode=mode, turn_mode=mode)
