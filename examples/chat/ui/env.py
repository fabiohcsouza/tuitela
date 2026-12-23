"""/env: your variables, each with the description that tells the agent when to use it. The value of a hidden one is
typed as a password and never shows again."""

from __future__ import annotations

from functools import partial

from tuitela import Form, FormItem, FormState, Modal, Model, Viewport, fx

from ..agent.env import MIN_HIDDEN, Variable, name_error, save_variable, value_error, variables
from ..agent.env import forget_variable as forget
from .state import Chat, Entry

FORM_WIDTH = 70
MAX_NAME, MAX_ABOUT = 60, 300
NEW = "new"
THIS, EVERY = "this project", "every project"
CHANGE, REMOVE, LEAVE = "Change", "Remove", "Close"
KEYS = "tab next field · ctrl+s save · esc cancel"


class VariableForm(Model):
    form: FormState
    project: str  # the folder of the conversation
    known: tuple[Variable, ...] = ()
    old: Variable | None = None  # the one being changed


def form_view(c: VariableForm):
    with Modal(title=f"Change {c.old.name}" if c.old else "New variable", subtitle=KEYS, width=FORM_WIDTH):
        yield Viewport(Form(c.form, on_submit=submitted), grow=1)


def items(old: Variable | None) -> tuple[FormItem, ...]:
    hint = "empty keeps the one saved" if old else f"{MIN_HIDDEN} characters or more when hidden"
    v = old or Variable("", "")
    return (
        FormItem("name", "Name", required=True, value=v.name, max_length=MAX_NAME, allowed=r"[A-Za-z0-9_]",
                 validate=name_error, placeholder="GITHUB_TOKEN"),
        FormItem("about", "When to use it", required=True, value=v.about, max_length=MAX_ABOUT,
                 placeholder="read the issues of our repositories with gh", hint="the agent reads this"),
        FormItem("value", "Value", password=True, required=old is None, hint=hint),
        FormItem("hidden", "Hidden from the agent", "switch", value=v.hidden,
                 hint="masked in what the commands print"),
        FormItem("where", "For", "choice", options=(THIS, EVERY), value=EVERY if old and not old.project else THIS),
    )


def submitted(c: VariableForm, values: dict):
    """Close with the variable, or say what is wrong and stay."""
    new = Variable(values["name"], values["about"].strip(), values["value"].strip() or (c.old.value if c.old else ""),
                   values["hidden"], c.project if values["where"] == THIS else "")
    taken = any((v.name, v.project) == (new.name, new.project) for v in c.known if v != c.old)
    error = f"{new.name} already exists for {values['where']}" if taken else value_error(new.value, hidden=new.hidden)
    return c, fx.toast(error, "error") if error else fx.pop(new)


def open_form(m: Chat, known: tuple[Variable, ...], old: Variable | None = None):
    form = VariableForm(FormState(items(old), submit="Save"), str(m.root), known, old)
    return m, [fx.push(form, form_view, on_close=partial(closed, old=old), modal=True), fx.focus("form")]


def closed(m: Chat, new: Variable | None = None, *, old: Variable | None):
    return (m, save_variable(new, old)) if new else m


def row(v: Variable) -> tuple[str, str, str]:
    where = THIS if v.project else EVERY
    return v.name, f"{v.project}:{v.name}", f"{v.about} · {where}{'' if v.hidden else ' · not hidden'}"


def cmd_env(m: Chat, _arg: str = ""):
    """/env: pick a variable to change or remove, or add one."""
    try:
        known = variables(m.root)
    except (OSError, ValueError) as e:
        return m.add(Entry("error", f"could not read the variables: {type(e).__name__}: {e}"))
    rows = [("New variable…", NEW, "a token or a setting for the commands of the agent"), *map(row, known)]
    return m, fx.find(rows, title="Variables", on_pick=partial(picked, known=known))


def picked(m: Chat, key: str, *, known: tuple[Variable, ...]):
    old = next((v for v in known if row(v)[1] == key), None)
    if old is None:
        return open_form(m, known)
    return m, fx.choose(old.about, (CHANGE, REMOVE, LEAVE), title=old.name,
                        on_pick=partial(manage, old=old, known=known))


def manage(m: Chat, option: str, *, old: Variable, known: tuple[Variable, ...]):
    if option == CHANGE:
        return open_form(m, known, old)
    if option == REMOVE:
        return m, fx.confirm(f"Remove {old.name} and its value from this computer?", title="Remove the variable",
                             yes="Remove", danger=True, on_yes=partial(removed, old=old))
    return m


def removed(m: Chat, *, old: Variable):
    return m, forget(old)
