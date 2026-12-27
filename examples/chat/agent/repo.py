"""Git as the app itself runs it in a project: as the commands of the agents do, without the state folder in sight and
without your keys, since one of them could have written the settings of the repository. No hook runs."""

from __future__ import annotations

import os
from pathlib import Path

from .fetched import git
from .sandbox import without_state

GIVEN = ("PATH", "HOME", "USER", "LANG", "LC_ALL", "XDG_CONFIG_HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
         "SYSTEMROOT", "PATHEXT")  # of the environment: the rest can have keys


def run_git(root: Path, *words: str, errors: str = "surrogateescape") -> str:
    env = {name: os.environ[name] for name in GIVEN if name in os.environ}
    env |= {"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}
    return git("-C", str(root), *words, env=env, before=without_state(), errors=errors)


def changed_files(root: Path, commit: str = "HEAD") -> set[str]:
    """What git keeps and is not as in the commit, under `root` and named from it."""
    words = ("diff", "--name-only", "--relative", "--no-renames", "--no-ext-diff", "-z", commit)
    return set(run_git(root, *words).split("\0")) - {""}


def new_files(root: Path, *which: str) -> set[str]:
    return set(run_git(root, "ls-files", "--others", "-z", *which).split("\0")) - {""}


def is_gone(root: Path, name: str) -> bool:
    """Not there, or only through a link that took the place of its folder: the link comes under its own name."""
    path = root / name
    on_the_way = path.parents[:len(Path(name).parts) - 1]
    return not os.path.lexists(path) or any(folder.is_symlink() for folder in on_the_way)
