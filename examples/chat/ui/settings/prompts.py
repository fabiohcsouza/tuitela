"""The Prompts section: every text the chat tells a model. Yours to change first, then what you want said in each
permission mode, then what is always said, which you only read."""

from __future__ import annotations

from collections.abc import Iterator
from functools import partial

from ...agent.library import AGENTS, Switch
from ...agent.prompts import Listed
from ..library import manage_one
from ..state import Chat
from .fixed import FIXED, read_fixed
from .line import Group, Line

FIRST_WORDS = 60  # of your text of a mode, shown on its row


def status(one: Listed) -> str:
    """What to say of your text: nothing when you have none."""
    if one.error:
        return f"not used: {one.error}"
    if not one.yours:
        return ""
    return "with your text · the original changed" if one.changed else "with your text"


def yours(m: Chat, kind: str, name: str) -> str:
    one = next((p for p in m.config.prompts if (p.prompt.kind, p.prompt.name) == (kind, name)), None)
    return "" if one is None else status(one)


def switch_for(m: Chat, kind: str, name: str) -> Switch:
    return next((a.switch for a in m.config.agents if kind == AGENTS and a.name == name), Switch())


def line(m: Chat, one: Listed, about: str) -> Line:
    kind, name = one.prompt.kind, one.prompt.name
    return Line(f"prompt {kind} {name}", one.prompt.label, about,
                partial(manage_one, kind=kind, name=name, switch=switch_for(m, kind, name)), button="Edit")


def mode_about(one: Listed) -> str:
    """What the mode allows, which stays as it is, and what you added."""
    text = status(one) if one.error or one.changed else "your text is said too" if one.yours else "nothing added"
    return f"{one.prompt.about} · {text}"


def prompts(m: Chat) -> Iterator[Group]:
    texts = [p for p in m.config.prompts if not p.prompt.optional]
    yield Group("Yours to change, from the next turn on", tuple(
        line(m, p, " · ".join(filter(None, (p.prompt.about, status(p))))) for p in texts))
    yield Group("Said too in a permission mode, to the assistant and its sub-agents; it allows nothing more", tuple(
        line(m, p, mode_about(p)) for p in m.config.prompts if p.prompt.optional))
    yield Group("Said whatever your texts say, to read only", tuple(
        Line(f"fixed {one.label}", one.label, one.why, partial(read_fixed, one=one), button="Read") for one in FIXED))
