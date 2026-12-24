"""Loading the libraries of the agent while you look at the screen."""

from __future__ import annotations

import sys


def load_libraries() -> None:
    """Cmd (runs in a thread): load now all that the chat imports, so the first message does not wait for it. Before
    Python 3.15 there is nothing left to load: the imports were done before the screen opened."""
    seen: set[str] = set()
    while new := [name for name in tuple(sys.modules) if name.startswith("chat.") and name not in seen]:
        seen.update(new)
        for name in new:
            for attribute in tuple(vars(sys.modules[name])):
                getattr(sys.modules[name], attribute)  # reading a lazy name imports it
