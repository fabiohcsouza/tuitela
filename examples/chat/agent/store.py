"""Chat history on disk: prompts (for ↑/↓) and saved conversations (for /resume).

Lives in $XDG_STATE_HOME/tuitela-chat (default ~/.local/state/tuitela-chat). Everything runs as a cmd
(in a thread), so the update never does IO.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache
from itertools import count, islice
from pathlib import Path
from threading import Lock
from typing import Any, NamedTuple

from pydantic_ai.messages import ModelMessagesTypeAdapter
from pydantic_ai_harness.planning import PlanItem

from .config import LIMIT
from .warm import load_parts

MAX_PROMPTS = 500
MAX_SESSIONS_LISTED = 50
ENDING_SHOWN = 200  # characters of the last answer, in a line about a conversation
CUT = "The chat was closed before this answer ended."
TITLE_CHARS = 60
HOME_SESSION = "home"  # the chat that is always there (home.py): never in the lists of the saved ones
CHARS_PER_TOKEN = 4  # rough size of a token, to estimate the context of old sessions

HASH_CHARS = 12  # of the path: two folders with one name keep apart


def named_state_dir() -> Path:
    """The state folder by the name it was given, with its links."""
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state").absolute() / "tuitela-chat"


def state_dir() -> Path:
    return _real(named_state_dir())


@cache
def _real(folder: Path) -> Path:
    """Where the links lead, looked up once: a command of the agent could put another folder in the place of a link."""
    return folder.resolve()


def loose_link(path: Path) -> Path | None:
    """A link on the way to `path` that a command could replace, for the next start to follow the new one."""
    here = Path(path.anchor)
    parts = path.parts[1:]
    for i, part in enumerate(parts):
        step = here / part
        if step.is_symlink():
            on = Path(os.path.normpath(here / step.readlink()))  # `here` has no links, so `..` is the real parent
            return step if os.access(here, os.W_OK) else loose_link(on.joinpath(*parts[i + 1:]))
        here = step
    return None


def project_key(root: Path) -> str:
    """The name of the folder of a project in the chat's own."""
    return f"{root.name or 'root'}-{hashlib.sha256(str(root).encode()).hexdigest()[:HASH_CHARS]}"


def new_session_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


# ---------------------------------------------------------------- prompts


class Prompt(NamedTuple):
    """A message with big pastes; one without them is a plain str."""

    text: str  # with a marker in the place of each paste
    pasted: tuple[tuple[str, str], ...]  # (marker, text)


def _prompt(value: Any) -> str | Prompt | None:
    """A line of the file; None when it is not one of ours."""
    if isinstance(value, str):
        return value
    try:
        pasted = tuple((str(marker), str(text)) for marker, text in value["pasted"])
        return Prompt(str(value["text"]), pasted) if pasted else None
    except (KeyError, TypeError, ValueError):
        return None


def load_prompts() -> tuple[str | Prompt, ...]:
    path = state_dir() / "prompts.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ()
    out = []
    for line in lines[-MAX_PROMPTS:]:
        try:
            value = _prompt(json.loads(line))
        except json.JSONDecodeError:
            continue  # corrupted line: skip it instead of losing the rest
        if value is not None:
            out.append(value)
    return tuple(out)


def load_prefs() -> dict:
    """Saved preferences (switches and names); empty when there is no file."""
    try:
        data = json.loads((state_dir() / "prefs.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, bool | str)} if isinstance(data, dict) else {}


def save_prefs(prefs: dict):
    """Cmd: write the preferences. A disk error does not bring the chat down."""

    def run() -> None:
        path = state_dir() / "prefs.json"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(prefs), encoding="utf-8")
        except OSError:
            return
        return

    return run


def load_model() -> str:
    """The model picked last, empty when none was."""
    try:
        return (state_dir() / "model").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def save_model(model: str):
    """Cmd: the next chat starts with this model. A disk error does not bring the chat down."""

    def run() -> None:
        path = state_dir() / "model"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(model, encoding="utf-8")
        except OSError:
            return
        return

    return run


def save_prompt(prompt: str | Prompt):
    """Cmd: append the prompt to the file. A disk error does not bring the chat down."""

    data = prompt if isinstance(prompt, str) else prompt._asdict()

    def run() -> None:
        path = state_dir() / "prompts.jsonl"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(data, ensure_ascii=False) + "\n")
        except OSError:
            return
        return

    return run


# ---------------------------------------------------------------- conversations


@dataclass(frozen=True)
class SessionLoaded:
    id: str
    model: str
    entries: tuple[dict, ...]
    history: tuple
    title: str = ""  # name given with /rename (empty: the screen shows the first prompt)
    # {"tokens": [in, out], "context": n, "cost": dollars}; context is estimated for sessions saved without it
    usage: dict = field(default_factory=dict)
    root: str = ""  # the project folder (empty in sessions saved without it)
    plan: tuple[PlanItem, ...] = ()
    handed: tuple[tuple[str, str], ...] = ()  # (session, task) of the chats it gave a task to
    # {"effort": how much it thinks, "crew": {sub-agent: model}, "off": [tool]}
    setup: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SessionFailed:
    error: str


@dataclass(frozen=True)
class NotSaved:
    """The disk refused something of this conversation."""

    session: str
    what: str
    error: str


_failing: set[str] = set()  # files whose last write failed


def not_saved(name: str, session: str, what: str, error: OSError) -> NotSaved | None:
    """Told once, until it works again: a conversation is written at every call of a tool."""
    if name in _failing:
        return None
    _failing.add(name)
    return NotSaved(session, what, error.strerror or type(error).__name__)


def saved_again(name: str) -> None:
    _failing.discard(name)


_orders = count()  # of the saves, as the update asked for them
_writing = Lock()
_written: dict[str, int] = {}  # conversation -> the order of the save its file has


def save_session(session_id: str, model: str, entries: list[dict], history: tuple, title: str = "",
                 usage: dict | None = None, root: str = "", plan: tuple[PlanItem, ...] = (),
                 handed: tuple[tuple[str, str], ...] = (), setup: dict | None = None):
    """Cmd: write the conversation (screen entries + messages for the model). Two saves can run at once, each in its
    thread: one that was asked for earlier never replaces a later one."""
    order = next(_orders)

    def run() -> NotSaved | None:
        path = session_path(session_id)
        data = {
            "id": session_id,
            "model": model,
            "title": title,
            "root": root,
            "usage": usage or {},
            "handed": handed,
            "setup": setup or {},
            "plan": [step.model_dump(mode="json") for step in plan],
            "entries": entries,
            "history": json.loads(ModelMessagesTypeAdapter.dump_json(list(history))),
        }
        text = json.dumps(data, ensure_ascii=False)
        with _writing:
            if _written.get(session_id, -1) > order:
                return None
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(f".{os.getpid()}.tmp")  # another window can have the same conversation
                tmp.write_text(text, encoding="utf-8")
                tmp.replace(path)  # atomic swap: never leaves a half-written file
            except OSError as e:
                return not_saved(path.name, session_id, "this conversation", e)
            saved_again(path.name)
            _written[session_id] = order
        return None

    return run


def session_path(session_id: str) -> Path:
    return state_dir() / "sessions" / f"{session_id}.json"


def archived_path(session_id: str) -> Path:
    return session_path(session_id).parent / "archive" / f"{session_id}.json"


def session_saved(session_id: str) -> bool:
    return session_path(session_id).exists() or archived_path(session_id).exists()


def how_it_ended(session_id: str) -> str:
    """One line about a conversation that is not open, from the last thing in its file."""
    archived = not session_path(session_id).exists()
    if (state_dir() / "open" / f"{session_id}.json").exists():  # resume.py: its record
        return "interrupted or open in another window: it goes on there, or when the app opens again"
    try:
        path = archived_path(session_id) if archived else session_path(session_id)
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = [e for e in data["entries"] if e["role"] != "info"]
        last = (entries[-1]["role"], " ".join(entries[-1]["text"].split())[:ENDING_SHOWN]) if entries else ("", "")
        done = steps_done([step.get("status") for step in data.get("plan", [])])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "closed, and its file cannot be read"
    return with_steps(done, _ending("archived" if archived else "closed", last))


def steps_done(states: list[str | None]) -> str:
    """"3/7", of the steps of a plan; empty without one."""
    return f"{states.count('completed')}/{len(states)}" if states else ""


def with_steps(done: str, line: str) -> str:
    """How a chat goes, for another agent. First, so that a long line does not cut it."""
    return f"{done} steps done; {line}" if done else line


def _ending(where: str, last: tuple[str, str]) -> str:
    if last[0] == "assistant":
        return f"{where}. The last it said: {last[1]}"
    if last[0] != "error":
        return f"{where} by the user before it ended"
    if last[1] in ("stopped", CUT):
        return f"{where} by the user before it ended: {last[1]}"
    if last[1].startswith(LIMIT):
        return f"{where}, not finished: it {last[1]}"
    return f"{where} after it failed: {last[1]}"


def _saved() -> list[tuple[str, dict]]:
    """[(id, content)] of the saved conversations, newest first, without those of the archived projects."""
    away = set(map(str, archived_projects()))
    found = ((name, data) for name, data in _read(state_dir() / "sessions") if str(data.get("root")) not in away)
    return list(islice(found, MAX_SESSIONS_LISTED))


def _read(folder: Path) -> Iterator[tuple[str, dict]]:
    """The conversations in a folder, newest first."""
    return ((path.stem, data) for path, data in _files(folder) if path.stem != HOME_SESSION)


def _files(folder: Path) -> Iterator[tuple[Path, dict]]:
    """Each file of a folder, the newest first; one that cannot be read is left out."""
    for path in sorted(folder.glob("*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # not JSON, or not text
            continue
        if isinstance(data, dict):
            yield path, data


def all_sessions() -> Iterator[tuple[Path, dict]]:
    """(file, content) of every saved conversation, with the archived ones and Home."""
    folder = state_dir() / "sessions"
    yield from _files(folder)
    yield from _files(folder / "archive")


def list_sessions() -> list[tuple[str, str]]:
    """[(id, title)] of the saved conversations, newest first."""
    return titled(_saved())


def titled(saved: Iterable[tuple[str, dict]]) -> list[tuple[str, str]]:
    out = []
    for name, data in saved:
        first = next((str(e.get("text", "")) for e in _entries(data) if e.get("role") == "user"), "")
        title = data.get("title") if isinstance(data.get("title"), str) else ""
        out.append((name, (title or first).replace("\n", " ")[:TITLE_CHARS] or "(empty)"))
    return out


def _entries(data: dict) -> tuple[dict, ...]:
    """Its messages, whatever is in the file."""
    entries = data.get("entries")
    return tuple(e for e in entries if isinstance(e, dict)) if isinstance(entries, list) else ()


def ended_sessions(root: Path) -> list[tuple[str, tuple[tuple[str, str], ...]]]:
    """[(id, ((role, text) of each message))] of the saved conversations of a project, newest first, with Home."""
    home = ((path.stem, data) for path, data in _files(state_dir() / "sessions") if path.stem == HOME_SESSION)
    return [(name, tuple((str(e.get("role")), str(e.get("text", ""))) for e in _entries(data)))
            for name, data in (*home, *_saved()) if data.get("root") == str(root)]


def saved_projects() -> tuple[Path, ...]:
    """The folders of the saved conversations that still exist, the latest first."""
    roots = dict.fromkeys(str(data.get("root") or "") for _, data in _saved())
    return tuple(Path(root) for root in roots if root and Path(root).is_dir())


# ---------------------------------------------------------------- the archive: out of the lists, with nothing deleted


@dataclass(frozen=True)
class Archived:
    """A conversation or a project left the lists; `error` when it could not. `future`: the agent that asked waits."""

    what: str
    error: str = ""
    future: asyncio.Future | None = field(default=None, compare=False)


def archived_sessions() -> list[tuple[str, str]]:
    """[(id, title)] of the archived conversations, newest first."""
    found = ((name, data) for name, data in _read(state_dir() / "sessions" / "archive")
             if not session_path(name).exists())  # another window went on with it
    return titled(islice(found, MAX_SESSIONS_LISTED))


def archived_projects() -> tuple[Path, ...]:
    try:
        data = json.loads((state_dir() / "archived.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    return tuple(Path(root) for root in data if isinstance(root, str)) if isinstance(data, list) else ()


def archive_session(session_id: str, title: str):
    """Cmd: a save that was asked for before does not bring it back."""
    order = next(_orders)

    def run() -> Archived:
        target = archived_path(session_id)
        with _writing:
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                session_path(session_id).replace(target)
            except OSError as e:
                return Archived(title, f"{type(e).__name__}: {e}")
            _written[session_id] = order
        return Archived(title)

    return run


def archive_project(root: Path, *, archived: bool = True):
    """Cmd: its conversations leave the lists with it; none of its files is touched. Or it comes back."""

    def run() -> Archived | None:
        with _writing:
            before = archived_projects()
            after = tuple(p for p in before if p != root) + ((root,) if archived else ())
            if set(after) == set(before):
                return None
            path = state_dir() / "archived.json"
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_text(json.dumps([str(p) for p in after]), encoding="utf-8")
                tmp.replace(path)
            except OSError as e:
                return Archived(root.name, f"{type(e).__name__}: {e}")
        return Archived(root.name) if archived else None

    return run


TEXTS = ("role", "text", "detail", "received", "foot")  # the fields of a message that the app reads as text


def _said(data: dict) -> tuple[dict, ...]:
    """The messages the screen can show. A damaged or hand-edited file can hold anything in them: what is not text
    becomes text, so the message is kept and the next save does not lose it."""
    return tuple(
        e | {k: v if isinstance(v, str) else "" if v is None else str(v) for k in TEXTS for v in [e.get(k)]}
        for e in data.get("entries", [])
        if isinstance(e, dict) and "role" in e)


def entries_of(session_id: str) -> tuple[dict, ...]:
    """What was said, without the libraries that its history needs. A file with a problem has nothing to show yet:
    `load_session` tells what it is."""
    try:
        return _said(json.loads(session_path(session_id).read_text(encoding="utf-8")))
    except (OSError, TypeError, ValueError, AttributeError):
        return ()


def _brought_back(session_id: str) -> Path:
    """Its file; opening an archived conversation takes it out of the archive."""
    path, away = session_path(session_id), archived_path(session_id)
    with _writing:
        if not path.exists() and away.exists():
            away.replace(path)
    return path


def load_session(session_id: str):
    """Cmd: read a saved conversation, archived or not, and return SessionLoaded (or SessionFailed)."""

    def run() -> Any:
        try:
            path = _brought_back(Path(session_id).name)  # .name: no ../
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("it is not a conversation")
            load_parts()  # a part whose class is not imported yet is read as unknown: its tool would not find it
            history = tuple(ModelMessagesTypeAdapter.validate_python(data.get("history", [])))
            entries = _said(data)
            plan = tuple(PlanItem.model_validate(step) for step in data.get("plan", []))
            handed = tuple((str(session), str(task)) for session, task in data.get("handed", []))
        except (OSError, TypeError, ValueError) as e:
            return SessionFailed(f"{type(e).__name__}: {e}")
        if data.get("root"):
            archive_project(Path(str(data["root"])), archived=False)()  # what you open is no longer archived
        title = data.get("title") if isinstance(data.get("title"), str) else ""
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        setup = data.get("setup") if isinstance(data.get("setup"), dict) else {}
        if not usage.get("context"):  # saved before usage was stored: estimate from the size of the history
            usage = {**usage, "context": len(json.dumps(data.get("history", []))) // CHARS_PER_TOKEN}
        return SessionLoaded(path.stem, data.get("model", ""), entries, history, title, usage,
                             str(data.get("root") or ""), plan, handed, setup)

    return run
