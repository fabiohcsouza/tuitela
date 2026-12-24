"""Your MCP servers, which the settings list (alt+s). Each one is on or off for the project of the conversation."""

from __future__ import annotations

from functools import partial
from pathlib import Path

from tuitela import Form, FormItem, FormState, Modal, Model, Viewport, fx

from ..agent.env import NAME
from ..agent.providers import provider_id
from ..agent.servers import PROJECT, Server, forget_server, save_server, switched, target_error
from .state import Chat

FORM_WIDTH = 70
MAX_NAME = 30
CHANGE, REMOVE, LEAVE = "Change", "Remove", "Close"
KEYS = "tab next field · ctrl+s save · esc cancel"
SUGGESTED = (  # ready to fill the form: nothing is added, downloaded or run before you save it
    (Server("Browser", "npx -y @playwright/mcp@latest"), "opens pages, clicks and fills them, with Playwright"),
    (Server("Fetch", "uvx mcp-server-fetch"), "reads a page of the web as text"),
)


class ServerForm(Model):
    form: FormState
    root: Path
    known: tuple[Server, ...] = ()
    old: Server | None = None  # the one being changed


def form_view(c: ServerForm):
    with Modal(title=f"Change {c.old.name}" if c.old else "New MCP server", subtitle=KEYS, width=FORM_WIDTH):
        yield Viewport(Form(c.form, on_submit=submitted), grow=1)


def names(text: str) -> tuple[str, ...]:
    return tuple(text.replace(",", " ").split())


def name_error(name: str) -> str | None:
    return None if provider_id(name) else "use letters or numbers"


def uses_error(text: str) -> str | None:
    return None if all(NAME.fullmatch(n) for n in names(text)) else "names of variables, with a comma between them"


def items(old: Server | None, root: Path, like: Server | None = None) -> tuple[FormItem, ...]:
    s = old or like or Server("", "")
    return (
        FormItem("name", "Name", required=True, value=s.name, max_length=MAX_NAME, validate=name_error,
                 placeholder="GitHub"),
        FormItem("target", "Command or address", required=True, value=s.target, validate=target_error,
                 placeholder=f"uvx mcp-server-git --repository {PROJECT}",
                 hint=f"{PROJECT} is the folder of the project"),
        FormItem("uses", "Variables it gets", value=", ".join(s.uses), validate=uses_error,
                 placeholder="GITHUB_TOKEN", hint="from alt+v; for an address, the one with its token"),
        FormItem("on", "On for this project", "switch", value=old is None or str(root) in s.projects),
    )


def submitted(c: ServerForm, values: dict):
    """Close with the server, or say what is wrong and stay."""
    new = Server(values["name"].strip(), values["target"].strip(), names(values["uses"]),
                 c.old.projects if c.old else ())
    if any(provider_id(s.name) == provider_id(new.name) for s in c.known if s != c.old):
        return c, fx.toast(f"there is already a server {new.name}", "error")
    if new.is_address and len(new.uses) > 1:
        return c, fx.toast("an address takes one variable: its token", "error")
    return c, fx.pop(switched(new, c.root, on=values["on"]))


def open_form(m: Chat, known: tuple[Server, ...], old: Server | None = None, like: Server | None = None):
    form = ServerForm(FormState(items(old, m.root, like), submit="Save"), m.root, known, old)
    return m, [fx.push(form, form_view, on_close=partial(closed, old=old), modal=True), fx.focus("form")]


def closed(m: Chat, new: Server | None = None, *, old: Server | None):
    return (m, save_server(new, old)) if new else m


def new_server(m: Chat, *, known: tuple[Server, ...], like: Server | None = None):
    return open_form(m, known, like=like)


def manage_server(m: Chat, *, old: Server, known: tuple[Server, ...]):
    return m, fx.choose(old.target, (CHANGE, REMOVE, LEAVE), title=old.name,
                        on_pick=partial(manage, old=old, known=known))


def manage(m: Chat, option: str, *, old: Server, known: tuple[Server, ...]):
    if option == CHANGE:
        return open_form(m, known, old)
    if option == REMOVE:
        return m, fx.confirm(f"Remove {old.name} from every project?", title="Remove the server", yes="Remove",
                             danger=True, on_yes=partial(removed, old=old))
    return m


def removed(m: Chat, *, old: Server):
    return m, forget_server(old)
