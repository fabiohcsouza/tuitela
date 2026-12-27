"""What comes from elsewhere: the skills of a repository, by its address, or your agents, skills and rules of Claude
Code. A list of them, with the whole text of each one. Only the ones you accept are written."""

from __future__ import annotations

from functools import partial

from tuitela import Col, Help, List, ListState, Modal, Model, Text, Update, Viewport, fx
from tuitela.render.text import wrap

from ..agent.fetched import (
    WRONG_ADDRESS,
    Fetched,
    Found,
    address_problem,
    fetch,
    install,
    is_new,
    review_lines,
    warnings,
)
from ..agent.library import AGENTS, PROMPTS, RULES, SKILLS, names_on
from ..agent.mine import MINE, mine
from .changes import COLORS
from .settings.page import changed, failed
from .state import Chat

WIDTH = 100
LINE = WIDTH - 8  # of the text, inside the window and beside its bar
LIST_ROWS, TEXT_ROWS = 6, 16
NAMED = 6  # with more, the notice says only how many
ONE = {AGENTS: "agent", SKILLS: "skill", RULES: "rule", PROMPTS: "prompt"}
KEYS = (("space", "accept"), ("a", "all"), ("tab", "the whole text"), ("enter", "install the accepted ones"),
        ("esc", "none"))
OFF = "They are off: turn each one on in the projects that need it."
ON = "They are on in every project: f2 turns each one off."


class Shelf(Model):
    """What a repository has that you do not. The lines are made once, when it arrives."""

    source: str
    wrong: str = ""  # those that do not load
    options: ListState = ListState()  # the `Found`s; `chosen` holds the accepted ones
    texts: tuple[Col, ...] = ()  # the whole of each one, in the same order


update = Update()


@update.key("enter")
def done(s: Shelf):
    return s, fx.pop(s.options.chosen_items)


def label(one: Found) -> str:
    return f"{ONE[one.kind]} {one.name}{' (changes the one you have)' * (one.name in names_on(one.kind))}"


def whole(one: Found) -> Col:
    """Every line of it, cut to the width so that nothing is out of sight."""
    lines = [Text(f"! {said}", style="$warning") for said in warnings(one)]
    for line in review_lines(one):
        lines += [Text(part, style=COLORS.get(line[:1], "$fg"), wrap=False) for part in wrap(line, LINE) or [""]]
    return Col(*lines)


def view(s: Shelf):
    one = s.options.current
    with Modal(title=f"From {s.source}", width=WIDTH):
        yield List(s.options, multi=True, render=label, max_height=LIST_ROWS)
        yield Text("")
        yield Text(one.about, style="$muted")
        text = s.texts[s.options.items.index(one)]
        yield Viewport(text, max_height=TEXT_ROWS, focusable=True, key=("text", one.kind, one.name))
        yield Text("")
        if s.wrong:
            yield Text(f"not here, they do not load: {s.wrong}", style="$muted")
        yield Text("The agents follow what these say, and run their scripts when you let them. Read them first.",
                   style="$warning")
        yield Help(KEYS)


def ask_address(m: Chat):
    return m, fx.prompt("The repository. Nothing of it runs, and you read each skill before it is kept.",
                        title="Skills from a repository", placeholder="owner/repo", on_submit=asked)


def asked(m: Chat, text: str):
    if address_problem(text):
        return m, fx.toast(address_problem(text) or WRONG_ADDRESS, "error")
    return bring(m, source=text.strip())


def bring(m: Chat, *, source: str, only: str = "", kind: str = ""):
    return m, [fx.toast(f"reading {source}…"), mine(only, kind) if source == MINE else fetch(source, only)]


def bring_mine(m: Chat):
    """Your agents, skills and rules of Claude Code: what you do not have yet, or changed there."""
    return bring(m, source=MINE)


def fetched(m: Chat, msg: Fetched):
    if msg.error:
        return failed(m, f"could not bring anything from {msg.source}: {msg.error}")
    try:
        good = tuple(one for one in msg.found if not one.error and is_new(one))
        texts = tuple(map(whole, good))
    except (OSError, ValueError) as e:
        return failed(m, f"could not read what you have: {e}")
    wrong = "; ".join(f"{one.name} ({one.error})" for one in msg.found if one.error)
    if not good:
        return (failed(m, f"from {msg.source}, these do not load: {wrong}") if wrong
                else (m, fx.toast(f"nothing new in {msg.source}")))
    return m, [fx.push(Shelf(msg.source, wrong, ListState(good), texts), view, update, modal=True,
                       on_close=partial(decided, source=msg.source)), fx.focus("options")]


def decided(m: Chat, accepted: tuple[Found, ...] | None = None, *, source: str):
    if not accepted:
        return m
    after = changed(m, partial(install, source, accepted, on=source == MINE), "what you accepted")
    if after.entries != m.entries:  # it could not write, and said so
        return after
    names = ": " + ", ".join(one.name for one in accepted) if len(accepted) <= NAMED else ""
    return after, fx.toast(f"{len(accepted)} installed{names}. {ON if source == MINE else OFF}")
