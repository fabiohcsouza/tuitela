"""MCP servers: programs or addresses that give the assistant more tools. One is yours for every project, and off until
you turn it on for that project. A repository cannot bring one: nothing here reads a file of the project."""

from __future__ import annotations

import os
import shlex
from dataclasses import asdict, dataclass, replace
from functools import partial
from pathlib import Path

from .providers import url_error
from .vault import AUTH_FILE, change_part, read_part

PART = "servers"  # of the vault
PROJECT = "{project}"  # in a command: the folder of the project


@dataclass(frozen=True)
class Server:
    name: str
    target: str  # a command line, or an address
    uses: tuple[str, ...] = ()  # names of your variables: its environment, or the token of an address
    projects: tuple[str, ...] = ()  # the folders where it is on

    @property
    def is_address(self) -> bool:
        return self.target.startswith(("http://", "https://"))


def target_error(target: str) -> str | None:
    if target.strip().startswith(("http://", "https://")):
        return url_error(target)
    try:
        return None if command_words(target) else "a command or an address"
    except ValueError as e:
        return f"not a command line: {e}"


def command_words(target: str) -> list[str]:
    return shlex.split(target, posix=os.name == "posix")  # a Windows path keeps its backslashes


def _parse(saved: list) -> list[Server]:
    try:
        return [Server(str(s["name"]), str(s["target"]), tuple(map(str, s["uses"])), tuple(map(str, s["projects"])))
                for s in saved]
    except (KeyError, TypeError) as e:
        raise ValueError(f"{AUTH_FILE} has a server that was not written by the chat") from e


def servers() -> tuple[Server, ...]:
    """Raises OSError or ValueError when they cannot be read."""
    return tuple(_parse(read_part(PART)))


def _put(saved: list, *, old: Server | None, new: Server | None) -> list:
    gone = {s.name for s in (old, new) if s is not None}
    return [asdict(s) for s in (*(s for s in _parse(saved) if s.name not in gone), *([new] if new else ()))]


def save_server(new: Server, old: Server | None = None):
    """Cmd: add it, or put it in the place of `old`."""
    return change_part(PART, partial(_put, old=old, new=new))


def forget_server(old: Server):
    return change_part(PART, partial(_put, old=old, new=None))


def switched(server: Server, root: Path, *, on: bool) -> Server:
    """The same server, on or off for this project."""
    others = tuple(p for p in server.projects if p != str(root))
    return replace(server, projects=(*others, str(root)) if on else others)
