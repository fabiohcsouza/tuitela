"""The bench: the files of a project beside the conversation. The explorer example shows them and the editor example
opens them; conversations of the same project share one, so a file is never open twice."""

from __future__ import annotations

from pathlib import Path

from editor.model import Buffer, Editor
from explorer.state import Explorer
from explorer.state import start as explore

from tuitela import Model

from ...agent.home import home_dir
from ...agent.library import OWN
from ...agent.notes import memory_dir
from ...agent.store import state_dir


class Bench(Model):
    root: Path  # of the conversations it serves
    files: Explorer
    editor: Editor
    editing: bool = False  # an open file shows, not the tree

    @property
    def open(self) -> tuple[Buffer, ...]:
        """The open files; the editor keeps an unnamed buffer when there is none."""
        return tuple(b for b in self.editor.buffers if b.path is not None)

    @property
    def on_editor(self) -> bool:
        return self.editing and bool(self.open)


def new_bench(root: Path) -> Bench:
    files = explore(root)
    yours = (state_dir() / OWN, memory_dir(root), memory_dir(root, general=True), memory_dir(home_dir()))
    return Bench(root, files, Editor(root=files.root, within=(files.root, *yours)))
