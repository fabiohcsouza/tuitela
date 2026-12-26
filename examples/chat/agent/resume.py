"""What brings the open chats back after the app closes or dies: a record of each, the messages of the turn it was in
(written at each step), and a lock so that two windows never have the same chat."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic_ai.messages import (
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai_harness.peers import PeerMessagePart

from .mailbox import Mailbox
from .store import HOME_SESSION, SessionLoaded, entries_of, load_session, session_saved, state_dir

if os.name == "nt":
    import msvcrt
else:
    import fcntl

INTERRUPTED = ("interrupted: the app closed before the result of this call was saved. It may or may not have happened: "
               "check the state before you do it again. If it was waiting for a permission or an answer, it did not "
               "happen: call it again to ask.")


def open_dir() -> Path:
    return state_dir() / "open"


def record_path(session: str) -> Path:
    return open_dir() / f"{Path(session).name}.json"


def run_path(session: str) -> Path:
    return open_dir() / f"{Path(session).name}.run"


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict) -> bool:
    """Atomic; a disk error does not bring the chat down."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        return False
    return True


def interrupted(messages: tuple) -> tuple:
    """A history cut in the middle of a turn, valid again: each call without a result says it was interrupted."""
    last = next((m for m in reversed(messages) if isinstance(m, ModelResponse)), None)
    if last is None:
        return messages
    answered = {p.tool_call_id for m in messages if isinstance(m, ModelRequest) for p in m.parts
                if isinstance(p, ToolReturnPart | RetryPromptPart)}
    missing = [ToolReturnPart(p.tool_name, INTERRUPTED, p.tool_call_id) for p in last.parts
               if isinstance(p, ToolCallPart) and p.tool_call_id not in answered]
    return (*messages, ModelRequest(parts=missing)) if missing else messages


class Shelf:
    """The records of the chats this window has open."""

    def __init__(self) -> None:
        self.locks: dict[str, Any] = {}
        self.written: dict[str, dict] = {}
        self.closed: set[str] = set()  # while the others were still being read
        self.loaded = True  # False from `load_open` until the chats it read are back

    def claim(self, session: str) -> bool:
        """Whether this window has the chat; False while another one does."""
        if session in self.locks:
            return True
        file = None
        try:
            open_dir().mkdir(parents=True, exist_ok=True)
            file = record_path(session).with_suffix(".lock").open("a+b")
            if os.name == "nt":
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if file is not None:
                file.close()
            return False
        self.locks[session] = file
        return True

    def keep(self, session: str, record: dict) -> None:
        self.closed.discard(session)  # opened again
        if self.written.get(session) != record and self.claim(session) and write_json(record_path(session), record):
            self.written[session] = record

    def forget(self, session: str) -> None:
        """The chat was closed: it does not come back."""
        self.closed.add(session)
        if self.claim(session):
            record_path(session).unlink(missing_ok=True)
            run_path(session).unlink(missing_ok=True)
            self.locks.pop(session).close()
        self.written.pop(session, None)


@dataclass(frozen=True)
class Left:
    """A chat that was open: its record, what its file has, and the turn it was in, if any."""

    session: str
    record: dict
    saved: SessionLoaded | None
    history: tuple | None = None
    guest: bool = True
    mode: str = "read-only"
    problem: str = ""


@dataclass(frozen=True)
class OpenLoaded:
    chats: tuple[Left, ...]


@dataclass(frozen=True)
class Seen:
    """What the screen shows of a chat while the rest of it is read."""

    session: str
    record: dict
    entries: tuple[dict, ...]


@dataclass(frozen=True)
class OpenSeen:
    chats: tuple[Seen, ...]


def read_left(session: str, record: dict) -> Left:
    saved, problem = None, ""
    if session != HOME_SESSION and session_saved(session):  # home reads its own file (home.py)
        loaded = load_session(session)()
        if isinstance(loaded, SessionLoaded):
            saved = loaded
        else:
            problem = loaded.error
    run = read_json(run_path(session)) if record.get("busy") else {}
    try:
        history = tuple(ModelMessagesTypeAdapter.validate_python(run["history"])) if run else None
    except (KeyError, ValueError):
        history = None
    if history is not None:
        read_already(session, history)
    return Left(session, record, saved, None if history is None else interrupted(history),
                bool(run.get("guest", True)), str(run.get("mode", "read-only")), problem)


def read_already(session: str, history: tuple) -> None:
    """The messages of other chats that the cut turn had read are in its history: they leave the inbox."""
    ids = [p.id for m in history if isinstance(m, ModelRequest) for p in m.parts if isinstance(p, PeerMessagePart)]
    mail = Mailbox(session)
    if ids and mail.used:
        async def acknowledge() -> None:
            for message_id in ids:
                await mail.inbox.acknowledge(message_id)

        asyncio.run(acknowledge())


def records() -> list[tuple[str, dict]]:
    """The chats that were open, in the order of their tabs."""
    found = [(p.stem, read_json(p)) for p in open_dir().glob("*.json")]
    return sorted(((session, record) for session, record in found if record), key=lambda item: number_of(item[1]))


def see_open(shelf: Shelf):
    """Cmd: what was said in the chats that come back, before the libraries that read their history are there.
    `load_open` follows it."""

    shelf.loaded = False

    def run() -> OpenSeen:
        kept = dict(records())
        kept.setdefault(HOME_SESSION, {})
        return OpenSeen(tuple(Seen(session, record, entries_of(session)) for session, record in kept.items()
                              if session == HOME_SESSION or shelf.claim(session)))

    return run


def load_open(shelf: Shelf):
    """Cmd: the chats that were open and no other window has, in the order of their tabs."""

    shelf.loaded = False

    def run() -> OpenLoaded:
        chats = []
        for session, record in records():
            if session not in shelf.closed and shelf.claim(session):
                try:
                    chats.append(read_left(session, record))
                except Exception as e:  # noqa: BLE001 - one broken chat must not keep the others from coming back
                    chats.append(Left(session, record, None, problem=f"{type(e).__name__}: {e}"))
        return OpenLoaded(tuple(chats))

    return run


def number_of(record: dict) -> int:
    number = record.get("number")
    return number if isinstance(number, int) else 0
