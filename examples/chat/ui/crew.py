"""The model of each sub-agent of this conversation, in the settings (/agents). Without one, the assistant chooses."""

from __future__ import annotations

from functools import partial

from tuitela import fx

from ..agent.providers import split_model
from .connect import usable
from .state import Chat, Entry

ANY = ""  # the row that leaves the choice to the assistant
CHOOSES = "the assistant chooses"


def short_model(name: str) -> str:
    """openrouter/anthropic/claude-haiku-5.5 -> claude-haiku-5.5"""
    return split_model(name)[1].rsplit("/", 1)[-1]


def model_of(m: Chat, who: str) -> str:
    return dict(m.crew).get(who, ANY)


def member_model(m: Chat, *, who: str):
    rows = [("The assistant chooses", ANY, "its own model, or the one you name in the conversation"),
            *((name, name, about) for name, about in usable(m, own=True))]
    return m, fx.find(rows, title=f"Model of the {who}", on_pick=partial(picked, who=who))


def picked(m: Chat, name: str, *, who: str) -> Chat:
    m = with_model(m, who, name)
    return m.add(Entry("info", f"model of the {who}: `{name}`" if name else f"model of the {who}: {CHOOSES}"))


def with_model(m: Chat, who: str, name: str) -> Chat:
    kept = {**dict(m.crew), who: name}
    return m.set(crew=tuple((w, model) for w, model in kept.items() if model))
