"""The rows of the settings, as each section gives them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..state import Chat


@dataclass(frozen=True)
class Line:
    """One setting. `on` draws a switch, `button` a button with its text; `run(m)` is what either does. A switch can
    have a button of its own beside it (`more`, "Edit")."""

    key: str
    label: str
    help: str = ""
    run: Callable[[Chat], Any] | None = None
    on: bool | None = None
    button: str = ""
    more: Callable[[Chat], Any] | None = None
    waits: bool = False  # not while the agent answers


@dataclass(frozen=True)
class Group:
    title: str
    lines: tuple[Line, ...]
