"""Skills from a repository: its address, then a list of what it has, with the whole text of each one. Only the ones
you accept are written."""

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
from ..agent.library import SKILLS, names_on
from .changes import COLORS
from .settings.page import changed, failed
from .state import Chat, counted

WIDTH = 100
LINE = WIDTH - 8  # of the text, inside the window and beside its bar
LIST_ROWS, TEXT_ROWS = 6, 16
KEYS = (("space", "accept"), ("tab", "the whole text"), ("enter", "install the accepted ones"), ("esc", "none"))
OFF = "They are off: turn each one on in the projects that need it."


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
    return f"{one.name}{' (changes the one you have)' * (one.name in names_on(SKILLS))}"


def whole(one: Found) -> Col:
    """Every line of it, cut to the width so that nothing is out of sight."""
    lines = [Text(f"! {said}", style="$warning") for said in warnings(one)]
    for line in review_lines(one):
        lines += [Text(part, style=COLORS.get(line[:1], "$fg"), wrap=False) for part in wrap(line, LINE) or [""]]
    return Col(*lines)


def view(s: Shelf):
    one = s.options.current
    with Modal(title=f"Skills of {s.source}", width=WIDTH):
        yield List(s.options, multi=True, render=label, max_height=LIST_ROWS)
        yield Text("")
        yield Text(one.about, style="$muted")
        text = s.texts[s.options.items.index(one)]
        yield Viewport(text, max_height=TEXT_ROWS, focusable=True, key=("text", one.name))
        yield Text("")
        if s.wrong:
            yield Text(f"not here, they do not load: {s.wrong}", style="$muted")
        yield Text("The agents follow what a skill says, and run its scripts when you let them. Read it first.",
                   style="$warning")
        yield Help(KEYS)


def ask_address(m: Chat):
    return m, fx.prompt("The repository. Nothing of it runs, and you read each skill before it is kept.",
                        title="Skills from a repository", placeholder="owner/repo", on_submit=asked)


def asked(m: Chat, text: str):
    if address_problem(text):
        return m, fx.toast(address_problem(text) or WRONG_ADDRESS, "error")
    return bring(m, source=text.strip())


def bring(m: Chat, *, source: str, only: str = ""):
    return m, [fx.toast(f"reading {source}…"), fetch(source, only)]


def fetched(m: Chat, msg: Fetched):
    if msg.error:
        return failed(m, f"could not bring skills from {msg.source}: {msg.error}")
    try:
        good = tuple(one for one in msg.found if not one.error and is_new(one))
        texts = tuple(map(whole, good))
    except (OSError, ValueError) as e:
        return failed(m, f"could not read your skills: {e}")
    wrong = "; ".join(f"{one.name} ({one.error})" for one in msg.found if one.error)
    if not good:
        return (failed(m, f"skills of {msg.source} that do not load: {wrong}") if wrong
                else (m, fx.toast(f"nothing new in {msg.source}")))
    return m, [fx.push(Shelf(msg.source, wrong, ListState(good), texts), view, update, modal=True,
                       on_close=partial(decided, source=msg.source)), fx.focus("options")]


def decided(m: Chat, accepted: tuple[Found, ...] | None = None, *, source: str):
    if not accepted:
        return m
    after = changed(m, partial(install, source, accepted), "the skills")
    if after.entries != m.entries:  # it could not write, and said so
        return after
    names = ", ".join(one.name for one in accepted)
    return after, fx.toast(f"{counted(len(accepted), 'skill')} installed: {names}. {OFF}")
