"""A model for each kind of work, picked in the settings and kept for every conversation. Without one, each does what
it did before: the model of the conversation."""

from __future__ import annotations

from dataclasses import asdict
from functools import partial

from tuitela import fx

from ..agent.store import save_prefs
from .connect import usable
from .state import Chat

FAST, AGENTS_MODEL, HANDED_MODEL = "fast_model", "agents_model", "handed_model"
ROLES = (  # (Prefs field, label, what it is used for)
    (FAST, "Fast model", "summaries (/compact and the automatic one) and /tidy"),
    (AGENTS_MODEL, "Sub-agents", "those without a model of their own; the assistant can still name another"),
    (HANDED_MODEL, "Chats Home opens", "when the task names no model"),
)
SAME = "same as the chat"


def role_model(m: Chat, role: str) -> str:
    """The model picked for this work; empty without one, or when no provider answers for it now."""
    name = getattr(m.prefs, role)
    serves = isinstance(name, str) and name and (m.can_use(name) if role == HANDED_MODEL else not m.lack(name))
    return name if serves else ""


def role_problem(m: Chat, role: str) -> str:
    name = getattr(m.prefs, role)
    if not name:
        return ""
    if not role_model(m, role):
        return f"no provider for {name}: the chat's model is used"
    return "" if name in dict(m.models) else f"{name} is not in the list of its provider"


def pick_role(m: Chat, *, role: str):
    label = next(label for key, label, _ in ROLES if key == role)
    rows = [("Same as the chat", "", "as without this setting"),
            *((name, name, about) for name, about in usable(m, own=role != HANDED_MODEL))]
    return m, fx.find(rows, title=label, on_pick=partial(role_picked, role=role))


def role_picked(m: Chat, name: str, *, role: str):
    prefs = m.prefs.set(**{role: name})  # not by commands.py, which imports what imports this module
    return m.set(prefs=prefs), save_prefs(asdict(prefs))
