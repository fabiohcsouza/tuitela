"""The commands you allowed for good, which the settings list (Permissions): a form adds one, a click removes it."""

from __future__ import annotations

from functools import partial

from tuitela import Form, FormItem, FormState, Modal, Model, Text, Viewport, fx

from ..agent.grants import Grant, command_error, forget_grant, save_grant
from .env import EVERY, KEYS, THIS
from .settings.page import changed
from .state import Chat

FORM_WIDTH = 70
MAX_COMMAND = 200
ABOUT_CODE = "Tests and builds run the project's code, which can read and change files."


class GrantForm(Model):
    form: FormState
    project: str  # the folder of the conversation


def form_view(c: GrantForm):
    with Modal(title="Allow a command", subtitle=KEYS, width=FORM_WIDTH):
        yield Text(ABOUT_CODE, style="$warning")
        yield Viewport(Form(c.form, on_submit=submitted), grow=1)


def items() -> tuple[FormItem, ...]:
    return (
        FormItem("command", "Command", required=True, max_length=MAX_COMMAND, placeholder="git status",
                 hint="tests, builds, git status or git log; it runs as written"),
        FormItem("where", "For", "choice", options=(THIS, EVERY), value=THIS),
    )


def submitted(c: GrantForm, values: dict):
    """Close with the permission, or say what is wrong and stay."""
    pattern = " ".join(values["command"].split()) if "\n" not in values["command"] else values["command"]
    error = command_error(pattern)
    grant = Grant(pattern, c.project if values["where"] == THIS else "")
    return c, fx.toast(error, "error") if error else fx.pop(grant)


def new_grant(m: Chat):
    form = GrantForm(FormState(items(), submit="Allow"), str(m.root))
    return m, [fx.push(form, form_view, on_close=closed, modal=True), fx.focus("form")]


def closed(m: Chat, grant: Grant | None = None):
    return changed(m, partial(save_grant, grant), "the permissions") if grant else m


def ask_removal(m: Chat, *, grant: Grant):
    return m, fx.confirm(f"Ask again before `{grant.pattern}`?", title="Remove the permission", yes="Remove",
                         on_yes=partial(removed, grant=grant))


def removed(m: Chat, *, grant: Grant):
    return changed(m, partial(forget_grant, grant), "the permissions")
