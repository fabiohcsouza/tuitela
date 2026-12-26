"""What a command changed in the files of a project: git tells which are not as in the last commit, before and after it.

shortcut: only in a git repository, only what git does not ignore, and what someone else changes in the same folder
meanwhile counts as of the command; watch the writes of the process itself when that matters.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple

from .basic import is_secret
from .preview import COMPARED_BYTES
from .repo import changed_files, is_gone, new_files, run_git

MAX_SHOWN = 50  # files told one by one
MAX_WAITING = 500  # not committed: with more, reading them all would hold each command
NO_COMMIT = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # the empty tree, which git knows in every repository
LOGS = ".pydantic-ai-harness"  # of the commands left running


class Look(NamedTuple):
    """A file at one moment."""

    there: bool = False
    text: str | None = ""  # None: too large, or a secret
    stamp: tuple[int, ...] = ()  # size and time, for one with no text


class Change(NamedTuple):
    name: str
    old: Look
    new: Look


def look(root: Path, name: str) -> Look:
    path = root / name
    try:
        if is_gone(root, name) or stat.S_ISDIR((found := path.lstat()).st_mode):
            return Look()
        if stat.S_ISLNK(found.st_mode):
            return Look(True, str(path.readlink()))
        # reading a pipe would wait for who writes to it
        if not stat.S_ISREG(found.st_mode) or found.st_size > COMPARED_BYTES or is_secret(Path(name).parts):
            return Look(True, None, (found.st_size, found.st_mtime_ns))
        return Look(True, path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return Look()


class Before:
    """The files of a project before a command. Raises OSError outside a repository, and ValueError with too many."""

    def __init__(self, root: Path) -> None:
        self.root, self.commit = root, NO_COMMIT
        with suppress(OSError):  # none yet
            self.commit = run_git(root, "rev-parse", "--verify", "--quiet", "HEAD").strip()
        self.kept = {name: look(root, name) for name in self._names()}

    def _names(self) -> set[str]:
        names = {name for name in changed_files(self.root, self.commit) | new_files(self.root, "--exclude-standard")
                 if LOGS not in Path(name).parts and not self._is_repository(name)}
        if len(names) > MAX_WAITING:
            raise ValueError("too many files not committed to tell what a command changed")
        return names

    def _is_repository(self, name: str) -> bool:
        """Inside this one: git names its folder, and not the files in it."""
        path = self.root / name
        return path.is_dir() and not path.is_symlink() and (path / ".git").exists()

    def _committed(self, name: str) -> Look:
        """As the commit has it: what git did not name before the command."""
        try:
            if is_secret(Path(name).parts):
                run_git(self.root, "cat-file", "-e", f"{self.commit}:./{name}")
                return Look(True, None)
            if int(run_git(self.root, "cat-file", "-s", f"{self.commit}:./{name}")) > COMPARED_BYTES:
                return Look(True, None)
            return Look(True, run_git(self.root, "cat-file", "blob", f"{self.commit}:./{name}", errors="replace"))
        except OSError:
            return Look()

    def changes(self) -> tuple[Iterator[Change], int]:
        """(those to tell, how many more there are)."""
        after = self._names()
        names = [name for name in sorted(after | self.kept.keys())
                 if name not in self.kept or look(self.root, name) != self.kept[name]]
        return (Change(name, self.kept.get(name) or self._committed(name), look(self.root, name))
                for name in names[:MAX_SHOWN]), max(0, len(names) - MAX_SHOWN)


def shown_name(name: str) -> str:
    """A name git gave in bytes that are no text cannot be drawn."""
    return os.fsencode(name).decode(errors="replace")
