"""The permissions you keep between conversations.

They are in your own folder (library.py), which the file tools of an agent refuse, or it could allow itself.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from .library import OWN
from .store import state_dir

COMMAND, ALLOW = "command", "allow"


@dataclass(frozen=True)
class Grant:
    pattern: str  # for a command, its first words
    project: str = ""  # the folder it holds in; empty: every project
    kind: str = COMMAND
    verdict: str = ALLOW


def grants_path() -> Path:
    return state_dir() / OWN / "permissions.json"


def load_grants() -> tuple[Grant, ...]:
    """All that are saved, of every kind and project. Raises OSError or ValueError."""
    try:
        text = grants_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()
    try:
        return tuple(Grant(**{key: str(value) for key, value in item.items()}) for item in json.loads(text))
    except (TypeError, AttributeError) as e:
        raise ValueError(f"{grants_path()} is not a list of permissions") from e


def _write(grants: tuple[Grant, ...]) -> None:
    path = grants_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps([asdict(g) for g in grants], ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def save_grant(new: Grant) -> None:
    kept = load_grants()
    if new not in kept:
        _write((*kept, new))


def forget_grant(old: Grant) -> None:
    _write(tuple(g for g in load_grants() if g != old))
