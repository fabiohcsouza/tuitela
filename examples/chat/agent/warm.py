"""Loading the libraries of the agent while you look at the screen."""

from __future__ import annotations

import sys
from importlib import import_module

# The modules of the harness that define a part of a saved conversation: one read before its class is there is unknown.
PARTS = ("_background_completion", "_task_report", "compaction", "detect_loops", "file_system", "memory", "peers",
         "planning", "repo_context", "system_reminders", "wrap_up_at_limits")


def load_parts() -> None:
    """What reading a saved conversation needs, a fifth of all the libraries: the chats do not wait for the others."""
    for name in PARTS:
        import_module(f"pydantic_ai_harness.{name}")


def load_libraries() -> None:
    """Cmd (runs in a thread): load now all that the chat imports, so the first message does not wait for it. Before
    Python 3.15 there is nothing left to load: the imports were done before the screen opened."""
    load_parts()  # first: the chats that come back wait for these
    seen: set[str] = set()
    while new := [name for name in tuple(sys.modules) if name.startswith("chat.") and name not in seen]:
        seen.update(new)
        for name in new:
            for attribute in tuple(vars(sys.modules[name])):
                getattr(sys.modules[name], attribute)  # reading a lazy name imports it
