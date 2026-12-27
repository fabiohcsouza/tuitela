"""The files you write for the agent, in the editor beside the conversation: your instructions (alt+i) and your
hooks (alt+h), for every project or for this one. They are in the chat's own folder, never in the repository."""

from __future__ import annotations

from ..agent.hooks import HOOKS_FILE, TEMPLATE
from ..agent.library import own_path
from .bench.update import cmd_edit
from .settings.page import failed
from .state import Chat

THIS, EVERY = "This project", "Every project"


def open_own(m: Chat, *, where: str, name: str):
    """Open the file, made the first time. New hooks are only examples in comments: nothing runs."""
    path = own_path(m.root if where == THIS else None, name)
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(TEMPLATE.format(where=where.lower()) if name == HOOKS_FILE else "", encoding="utf-8")
    except OSError as e:
        return failed(m, f"could not make {path}: {e}")
    return cmd_edit(m, str(path))
