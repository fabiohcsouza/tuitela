"""Agents, skills and rules of yours, which the settings list (/agents). A new one starts from a form and goes on in the
editor; "Edit" beside each one opens its file, says where it is on, and takes it off its shelf."""

from __future__ import annotations

from functools import partial

from tuitela import Form, FormItem, FormState, ListGroup, Modal, Model, Viewport, fx

from ..agent.library import (
    AGENTS,
    MAX_NAME,
    PROMPTS,
    RULES,
    SKILLS,
    Switch,
    create,
    keep_original,
    name_problem,
    path_of,
    remove,
    set_switch,
)
from ..agent.prompts import Prompt, agent_prompt, original_changed, prompt_of
from ..agent.roster import BUILT_IN, MAIN, Member, text_of
from ..agent.skills import add_file, files_of, path_problem, starter
from .bench.update import cmd_edit
from .commands import BY_NAME
from .compare import compare, keep
from .crew import member_model
from .fetched import ONE, bring
from .settings.page import changed, failed
from .state import Chat

FORM_WIDTH = 74
KEYS = "tab next field · ctrl+s create · esc cancel"
MODEL, NEWER, NEW_FILE, REMOVE, RESET = "model", "newer", "new file", "remove", "reset"  # what "Edit" offers
COMPARE, KEEP = "compare", "keep"
ONLY_HERE, EVERYWHERE = "only here", "everywhere"
EXAMPLES = {  # (its name, when to use it)
    AGENTS: ("tester", "Writes and runs the tests of a change"),
    SKILLS: ("release-notes", "How to write the notes of a release. Use when the user asks for one"),
    RULES: ("commits", ""),
}
AGENT_STARTER = "Say here what it does, what it leaves alone, and what its answer to the assistant has."


class NewForm(Model):
    form: FormState
    kind: str
    taken: frozenset[str]


# ---------------------------------------------------------------- a new one


def items(kind: str) -> tuple[FormItem, ...]:
    name, about = EXAMPLES[kind]
    found = [FormItem("name", "Name", required=True, max_length=MAX_NAME, validate=name_problem, placeholder=name)]
    if kind != RULES:
        found.append(FormItem("about", "When to use it", required=True, placeholder=about,
                              hint="the assistant reads this to choose it"))
    if kind == AGENTS:
        found.append(FormItem("writes", "Can change files and run commands", "switch", value=False,
                              hint="it asks first, as the assistant does"))
    return tuple(found)


def form_view(c: NewForm):
    with Modal(title=f"New {ONE[c.kind]}", subtitle=KEYS, width=FORM_WIDTH):
        yield Viewport(Form(c.form, on_submit=submitted), grow=1)


def submitted(c: NewForm, values: dict):
    if values["name"] in c.taken:
        return c, fx.toast(f"{values['name']} is taken", "error")
    return c, fx.pop(values)


def new_one(m: Chat, *, kind: str):
    listed = m.config.rules if kind == RULES else m.config.agents if kind == AGENTS else m.config.skills
    fixed = {AGENTS: (*BUILT_IN, *MAIN), SKILLS: tuple(BY_NAME), RULES: ()}[kind]
    form = NewForm(FormState(items(kind), submit="Create"), kind, frozenset((*fixed, *(one.name for one in listed))))
    return m, [fx.push(form, form_view, on_close=partial(made, kind=kind), modal=True), fx.focus("form")]


def first_text(kind: str, values: dict) -> str:
    if kind == AGENTS:
        return text_of(Member(values["name"], values["about"], AGENT_STARTER, values["writes"]))
    return starter(values["name"], values["about"]) if kind == SKILLS else ""


def made(m: Chat, values: dict | None = None, *, kind: str):
    if values is None:
        return m
    return written(m, kind, values["name"], first_text(kind, values))


def written(m: Chat, kind: str, name: str, text: str, *, original: bool = False):
    """Make the file and open it. `original`: it starts from one of the chat, which is kept beside it."""
    try:
        path = create(kind, name, text)
        if original:
            keep_original(kind, name, text)
    except (OSError, ValueError) as e:
        return failed(m, f"could not make the {ONE[kind]} {name}: {e}")
    return cmd_edit(m, str(path))


# ---------------------------------------------------------------- one that is there


def switch_one(m: Chat, *, kind: str, name: str, switch: Switch):
    return changed(m, partial(set_switch, kind, name, switch.flipped(m.root)), f"the {ONE[kind]}")


def of_the_chat(kind: str, name: str) -> Prompt | None:
    """What the chat starts it with; None for one that is only yours."""
    if kind == PROMPTS:
        return prompt_of(name)
    return agent_prompt(name) if kind == AGENTS and (name in BUILT_IN or name in MAIN) else None


def edit_text(m: Chat, *, kind: str, name: str):
    """Its file in the editor. What comes with the chat gets one the first time, with the text it has now."""
    if path_of(kind, name).exists():
        return cmd_edit(m, str(path_of(kind, name)))
    if found := of_the_chat(kind, name):
        return written(m, kind, name, found.original, original=True)
    return failed(m, f"the {ONE[kind]} {name} is not there any more")


def original_rows(prompt: Prompt) -> list:
    """What can be done with one the chat starts."""
    path = path_of(prompt.kind, prompt.name)
    rows: list = [("Edit", f"/{path.name}", path.name)]
    if not path.exists():
        return [*rows, ("Compare with the original", COMPARE, "")]
    rows.append(("Back to the original", RESET, "yours goes to the archive"))
    rows.append(("Compare with the original", COMPARE, ""))
    try:
        if original_changed(prompt):
            rows.append(("Keep mine", KEEP, "the original changed: say no more about it"))
    except (OSError, ValueError):
        pass  # the row says what is wrong with the file
    return rows


def options(kind: str, name: str, switch: Switch) -> list:
    """What can be done with it: (label, value, help)."""
    found = of_the_chat(kind, name)
    if found is None:
        files = files_of(name) if kind == SKILLS else (path_of(kind, name).name,)
        rows: list = [ListGroup("Files"), *((file, f"/{file}", "") for file in files), ListGroup("This one")]
    else:
        rows = original_rows(found)
    if kind == SKILLS:
        rows.append(("New file", NEW_FILE, "a reference, a template or a script that it names"))
    if kind == AGENTS:
        rows.append(("Model", MODEL, "the one it uses in this conversation"))
    if kind != PROMPTS and not (kind == AGENTS and name in MAIN):
        rows.append(("Turn on only here", ONLY_HERE, "off in the other projects") if switch.every
                    else ("Turn on in every project", EVERYWHERE, ""))
    if switch.source:
        rows.append(("Look for a new version", NEWER, switch.source))
    if found is None:
        rows.append(("Remove", REMOVE, "from every project; its files go to the archive"))
    return rows


def manage_one(m: Chat, *, kind: str, name: str, switch: Switch):
    source = f" · from {switch.source}" if switch.source else ""
    return m, fx.find(options(kind, name, switch), title=f"{name}{source}",
                      on_pick=partial(managed, kind=kind, name=name, switch=switch))


def managed(m: Chat, option: str, *, kind: str, name: str, switch: Switch):
    if option.startswith("/"):
        return edit_text(m, kind=kind, name=name) if kind != SKILLS else cmd_edit(
            m, str(path_of(kind, name).parent / option[1:]))
    match option:
        case _ if option == MODEL:
            return member_model(m, who=name)
        case _ if option == COMPARE:
            return compare(m, prompt=of_the_chat(kind, name))
        case _ if option == KEEP:
            return keep(m, prompt=of_the_chat(kind, name))
        case _ if option == NEWER:
            return bring(m, source=switch.source, only=name, kind=kind)
        case _ if option == NEW_FILE:
            return m, fx.prompt("Its name, with folders if you want them", title=f"New file · {name}",
                                placeholder="references/style.md", on_submit=partial(file_named, name=name))
        case _ if option in (ONLY_HERE, EVERYWHERE):
            everywhere = option == EVERYWHERE
            new = Switch(everywhere, () if everywhere else (str(m.base),), switch.source)
            return changed(m, partial(set_switch, kind, name, new), f"the {ONE[kind]}")
    question = (f"Remove {name} from every project?" if option == REMOVE else f"Go back to the original {name}?")
    return m, fx.confirm(f"{question} Its text goes to the archive, in the folder of the chat.", title=name,
                         yes="Remove" if option == REMOVE else "Go back", danger=True,
                         on_yes=partial(put_out, kind=kind, name=name))


def put_out(m: Chat, *, kind: str, name: str):
    return changed(m, partial(remove, kind, name), f"the {ONE[kind]}")


def file_named(m: Chat, text: str, *, name: str):
    if problem := path_problem(text.strip()):
        return m, fx.toast(problem, "error")
    try:
        path = add_file(name, text.strip())
    except (OSError, ValueError) as e:
        return failed(m, f"could not make the file: {e}")
    return cmd_edit(m, str(path))
