"""auth.json, the one file with secrets: the keys of the providers and your variables. It is in the chat's state folder,
only your user can read it, and neither the file tools of the agent nor `@` mentions open it."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .store import state_dir

AUTH_FILE = "auth.json"
# shortcut: two chats that save in the same instant can lose one change, lock the file when that is seen
_writing = threading.Lock()


@dataclass(frozen=True)
class Unsaved:
    part: str  # the list that did not change on the disk
    error: str


@dataclass(frozen=True)
class Saved:
    part: str


def read_part(part: str) -> list:
    """One of the lists in the file. Raises ValueError for a file that is not ours."""
    return _part(_read(), part)


def _part(data: dict, part: str) -> list:
    found = data.get(part, [])
    if not isinstance(found, list):
        raise ValueError(f"{part} in {AUTH_FILE} is not a list")
    return found


def _read() -> dict:
    try:
        data = json.loads((state_dir() / AUTH_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{AUTH_FILE} was not written by the chat")
    return data


def _write(data: dict) -> None:
    path = state_dir() / AUTH_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=AUTH_FILE)  # created for your user alone (0600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        Path(tmp).replace(path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def change_part(part: str, change: Callable[[list], list]):
    """Cmd: the file is read again first, since another chat may have written to it. One that cannot be read is left
    as it is: writing over it would lose the secrets in it."""

    def run() -> Saved | Unsaved:
        try:
            with _writing:
                data = _read()
                _write({**data, part: change(_part(data, part))})
        except (OSError, ValueError) as e:
            return Unsaved(part, f"{type(e).__name__}: {e}")
        return Saved(part)

    return run
