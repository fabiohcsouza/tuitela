"""The files you write for the agent, in the editor beside the conversation: your instructions (/instructions) and your
hooks (/hooks), for every project or for this one. They are in the chat's own folder, never in the repository."""

from __future__ import annotations

from functools import partial

from tuitela import fx

from ..agent.hooks import HOOKS_FILE, TEMPLATE
from ..agent.project import OWN_INSTRUCTIONS, own_path
from .bench.update import cmd_edit
from .state import Chat, Entry

THIS, EVERY = "This project", "Every project"
ABOUT = {
    OWN_INSTRUCTIONS: (
        "Your instructions",
        "What the assistant and its sub-agents should know and follow, from your next message on."),
    HOOKS_FILE: (
        "Your hooks",
        "Python that runs around each tool and each turn, as your user, from your next message on."),
}


def ask_where(m: Chat, *, name: str):
    title, about = ABOUT[name]
    return m, fx.choose(about, (THIS, EVERY), title=title, on_pick=partial(open_own, name=name))


def open_own(m: Chat, where: str, *, name: str):
    """Open the file, made the first time. New hooks are only examples in comments: nothing runs."""
    path = own_path(m.root if where == THIS else None, name)
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(TEMPLATE.format(where=where.lower()) if name == HOOKS_FILE else "", encoding="utf-8")
    except OSError as e:
        return m.add(Entry("error", f"could not make {path}: {e}"))
    return cmd_edit(m, str(path))


def cmd_instructions(m: Chat, _arg: str = ""):
    """/instructions: write what the agent should know, for this project or every one."""
    return ask_where(m, name=OWN_INSTRUCTIONS)


def cmd_hooks(m: Chat, _arg: str = ""):
    """/hooks: write what runs around the tools of the agents."""
    return ask_where(m, name=HOOKS_FILE)
