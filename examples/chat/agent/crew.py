"""The models of the sub-agents. You pick one for each of them, or say in the conversation which one to use; without
that the assistant may pick another than its own, from a short menu with the prices."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .config import MODELS
from .prices import PER_MILLION, Limits
from .providers import Provider, provider_of, split_model

Menu = tuple[tuple[str, str], ...]  # (name, what it costs)

MENU_SIZE = 12  # models the assistant chooses from: each one is in the prompt of every request
MIN_WORD = 3  # letters of a part of a name ("gpt", "opus") that tell which model you mean
DATE = re.compile(r"\d{6,}")


@dataclass(frozen=True)
class Crew:
    menu: Menu = ()  # the models the assistant can pick
    own: tuple[tuple[str, str], ...] = ()  # (sub-agent, name): what you picked for it
    providers: tuple[Provider, ...] = ()
    rest: str = ""  # of the sub-agents without one of their own (settings); empty: that of the assistant
    fast: str = ""  # of the summaries (settings); empty: that of the conversation

    def models(self, make: Any) -> dict[str, Any]:
        """name -> a ready model, made by `make(name, providers)`."""
        return {name: make(name, self.providers) for name, _ in self.menu}


NO_CHOICE = Crew()  # every sub-agent uses the model of the assistant


def parts(name: str) -> list[str]:
    return re.findall(r"[a-z]+|\d+", split_model(name)[1].lower())


def version(name: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", DATE.sub("", split_model(name)[1])))


def named(names: Iterable[str], said: str) -> list[str]:
    """The models that a text names ("use haiku"), those with more of their name in it first, then the newest."""
    words = set(re.findall(r"[a-z]+|\d+", said.lower()))
    found = []
    for name in names:
        hits = [part for part in dict.fromkeys(parts(name)) if part in words]
        if any(len(hit) >= MIN_WORD and hit.isalpha() for hit in hits):
            found.append((len(hits), version(name), name))
    return [name for *_, name in sorted(found, reverse=True)]


def newest(names: Iterable[str]) -> list[str]:
    """One of each family: claude-opus-5-6 and not claude-opus-4-8."""
    best: dict[str, str] = {}
    for name in names:
        family = re.sub(r"[\d.]+", "", DATE.sub("", name))
        if family not in best or version(name) > version(best[family]):
            best[family] = name
    return list(best.values())


def price(limits: Limits) -> str:
    if not limits.priced:
        return ""
    return f"${limits.given * PER_MILLION:g} in, ${limits.answered * PER_MILLION:g} out per million tokens"


def crew(models: Iterable[tuple[str, str]], providers: tuple[Provider, ...], limits: Mapping[str, Limits],
         own: tuple[tuple[str, str], ...], said: str, *, rest: str = "", fast: str = "") -> Crew:
    """Those you picked, those the conversation names, the ones the chat knows and the newest of your providers.
    `said`: all you wrote in the conversation, so the menu grows but does not change at each message, which would
    throw away what the service keeps in its cache."""
    providers = tuple(p for p in providers if not p.is_agent)  # another agent does not work under this one
    about = {name: text for name, text in (*MODELS, *models) if provider_of(name, providers)}
    own = tuple((who, name) for who, name in own if provider_of(name, providers))
    # shortcut: OpenRouter has hundreds and no order among them, so only the known ones; add favorites if asked
    listed = [name for name in about if split_model(name)[0] != "openrouter"]
    if rest:
        about.setdefault(rest, "")
    picked = dict.fromkeys((*(name for _, name in own), *filter(None, [rest]), *named(about, said),
                            *(name for name, _ in MODELS if name in about), *newest(listed)))
    menu = [(name, price(limits.get(name, Limits())) or about.get(name, "")) for name in list(picked)[:MENU_SIZE]]
    return Crew(tuple(sorted(menu)), own, providers, rest, fast)
