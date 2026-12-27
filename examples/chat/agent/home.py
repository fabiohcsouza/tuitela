"""The chat that is always there, apart from the projects. It talks, searches, remembers, does small things in your
projects (hands.py), and hands the long ones to chats there, which write back to it.

It is one conversation, in one file, and only one window of the chat has it at a time: two would write over each other.
"""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai import Tool

from .bridge import Bridge
from .crew import Menu
from .mail import Office, handle
from .store import (
    HOME_SESSION,
    TITLE_CHARS,
    SessionLoaded,
    how_it_ended,
    load_session,
    new_session_id,
    session_path,
    session_saved,
    state_dir,
)

if os.name == "nt":
    import msvcrt
else:
    import fcntl

HOME = 0  # its number: it comes before every other
MAX_STARTED = 5  # chats one answer may open: each one spends tokens on its own
REPORT = ("When it is done, or you cannot go on, write to {me} with send_message: what you did, how you checked it and "
          "what is left.")
OWN_TREE = "If you make a git worktree, put it inside the project folder: your file tools reach nothing outside."
BRIEF = "A task from the Home chat, written by its agent and not typed by the user:"


@dataclass(frozen=True)
class NewChat:
    """The agent of `run` wants a chat in the project `root`: `future` receives the name of its session, or None."""

    run: int
    root: Path
    title: str
    future: asyncio.Future = field(compare=False)
    model: str = ""  # empty: the one of the chat that asks
    brief: str = ""  # all the task: the chat that opens begins with it
    edits: bool = False  # it writes files: the mode is the one the user chose for that


@dataclass(frozen=True)
class ArchiveChat:
    """The agent of `run` puts away a chat it opened: `future` receives why it could not, "" when it did, or None."""

    run: int
    chat: str
    future: asyncio.Future = field(compare=False)


@dataclass(frozen=True)
class RenameChat:
    """The agent of `run` renames a chat it opened: `future` receives why it could not, "" when it did, or None."""

    run: int
    chat: str
    title: str
    future: asyncio.Future = field(compare=False)


@dataclass(frozen=True)
class LookAtTasks:
    """The agent of `run` asks about the chats it gave a task to: `future` receives (session, task, how it goes) of
    each, with an empty text for one that is closed, or None. With `waiting`, only whether one of them, or a background
    task of the conversation, still owes its answer."""

    run: int
    future: asyncio.Future = field(compare=False)
    waiting: bool = False


async def waits_on_chats(bridge: Bridge) -> bool:
    """Whether a chat that was given a task, or a background task, has not answered for it yet."""
    future = asyncio.get_running_loop().create_future()
    await bridge.queue.put(LookAtTasks(bridge.run, future, True))
    return bool(await future)


def home_dir() -> Path:
    """Its folder, which stays empty: only its notes and instructions are kept by it, as those of a project are."""
    return state_dir() / HOME_SESSION


def general_dir() -> Path:
    """The project for what belongs to none: Home can always hand a task there, and what you open from Home starts in
    it. It is apart from the state of the chat, which no agent sees, and it is not your home folder: the file tools of
    an agent reach all that is in its project, and there they would find your keys."""
    return (Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tuitela-chat" / "general").resolve()


_claimed: list[Any] = []  # the open lock file: the system lets it go when the process ends, however it ends


def claim_home() -> bool:
    """Whether this window has the chat; False while another one does, or when nothing can be written there."""
    file = None
    try:
        for folder in (home_dir(), general_dir()):
            folder.mkdir(parents=True, exist_ok=True)
        file = (state_dir() / f"{HOME_SESSION}.lock").open("a+b")
        if os.name == "nt":
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if file is not None:
            file.close()
        return False
    _claimed.append(file)
    return True


@dataclass(frozen=True)
class HomeLoaded:
    saved: SessionLoaded | None
    problem: str = ""


def load_home() -> HomeLoaded:
    """Cmd: what was said. A file that cannot be read is put aside, never written over.

    shortcut: one file, read at the start and written whole after each answer; split it by month when that takes long.
    """
    if not session_saved(HOME_SESSION):
        return HomeLoaded(None)
    loaded = load_session(HOME_SESSION)()
    if isinstance(loaded, SessionLoaded):
        return HomeLoaded(loaded)
    aside = session_path(f"{HOME_SESSION}-{new_session_id()}").with_suffix(".bad")  # no longer a conversation to list
    os.replace(session_path(HOME_SESSION), aside)
    return HomeLoaded(None, f"could not read this chat, so it starts again ({loaded.error}). "
                            f"What was said is in {aside}")


def projects_text(projects: tuple[Path, ...]) -> str:
    """The projects it can hand a task to: those you opened and the general one. Another is yours to open first."""
    head = (f"Projects for run_in_background, start_chat and your files and commands ({general_dir()} is for what "
            "belongs to no project; for another one, the user opens it once with alt+p):")
    return "\n".join([head, *(f"- {p}" for p in projects)])


def menu_text(menu: Menu) -> str:
    if not menu:
        return ""
    return "\n".join(["Models a chat can have:", *(f"- {name}: {about}".removesuffix(": ") for name, about in menu)])


def unfit(task: str, model: str, menu: Menu) -> str:
    """Why a chat cannot start with this task and model, or ""."""
    if model and model not in dict(menu):
        return f"no such model. {menu_text(menu)}"
    return "" if task.strip() else "the task is empty"


def title_of(title: str, task: str) -> str:
    """The one given or, without it, what the task says it is: tasks often open with how to work, not what to do."""
    named = re.search(r"^(?:task|tarefa)\b[^:\n]*:\s*(.+)", task, re.IGNORECASE | re.MULTILINE)
    text = title.strip() or (named[1] if named else task.strip().partition("\n")[0])
    return " ".join(text.split())[:TITLE_CHARS]


async def hand_over(bridge: Bridge, office: Office, root: Path, task: str, title: str, model: str,
                    edits: bool) -> str:
    """Opens the chat and gives it the task: what the agent of Home hears."""
    future = asyncio.get_running_loop().create_future()
    brief = f"{task.strip()}\n\n{REPORT.format(me=office.me.handle)}" + (f" {OWN_TREE}" if edits else "")
    title = title_of(title, task)
    await bridge.queue.put(NewChat(bridge.run, root, title, future, model, brief, edits))
    opened = await future
    if opened is None:
        return "the chat was not opened"
    session, began = opened
    if not began:  # no provider for its model: the task waits there as a message
        sent = await office.send(session, brief, key=f"start-{bridge.run}-{session}")
        if sent.status == "refused":
            return f"{handle(session)} was opened, but did not take the task"
    return f"{handle(session)} has the task, in {root}. Its answer comes later, as a message"


def start_tool(bridge: Bridge, office: Office, projects: tuple[Path, ...], menu: Menu, *, asks: bool) -> Tool:
    """`asks`: the turn did not begin with a message of yours (another chat wrote, or a goal goes on), so you are asked
    before each chat. `menu`: the models a chat can have."""
    started: list[int] = []

    async def start_chat(project: str, task: str, title: str = "", model: str = "", edits: bool = False) -> str:
        """Open a chat in a project and give its agent a task. It works on its own and writes back when it ends.

        Args:
            project: the folder, or its name when only one project has it.
            task: all it needs to know, since it sees nothing of this conversation.
            title: two to five words that tell this chat from the others, in the language of the user.
            model: one of the listed models, when the user names one or the task asks for another than yours.
            edits: true when the task changes files, false when it only reads. It does not say how much the chat may
                do: the user chose that.
        """
        found = [p for p in projects if project in (str(p), p.name)]
        if len(found) != 1:
            return f"{'which one' if found else 'no such project'}? {projects_text(tuple(found) or projects)}"
        if wrong := unfit(task, model, menu):
            return wrong
        if len(started) >= MAX_STARTED:
            return f"{MAX_STARTED} chats were started in this answer: ask the user before more"
        started.append(1)  # before the wait: calls can run side by side
        return await hand_over(bridge, office, found[0], task, title, model, edits)

    return Tool(start_chat, requires_approval=asks)


def archive_tool(bridge: Bridge, *, asks: bool) -> Tool:
    """`asks`: as in `start_tool`."""

    async def archive_chat(chat: str) -> str:
        """Take off the lists a chat that you opened, when the user asks for it. Nothing is deleted: the user finds it
        in ctrl+p, bring back.

        Args:
            chat: its name, as start_chat gave it.
        """
        future = asyncio.get_running_loop().create_future()
        await bridge.queue.put(ArchiveChat(bridge.run, chat, future))
        problem = await future
        if problem is None:
            return "nothing was archived"
        return f"not archived: {problem}" if problem else f"{chat} is archived"

    return Tool(archive_chat, requires_approval=asks)


def rename_tool(bridge: Bridge, *, asks: bool) -> Tool:
    """`asks`: as in `start_tool`."""

    async def rename_chat(chat: str, title: str) -> str:
        """Change the name of a chat that you opened. A name the user gave stays.

        Args:
            chat: its name, as start_chat gave it.
            title: two to five words.
        """
        future = asyncio.get_running_loop().create_future()
        await bridge.queue.put(RenameChat(bridge.run, chat, title_of(title, title), future))
        problem = await future
        if problem is None:
            return "nothing was renamed"
        return f"not renamed: {problem}" if problem else f"{chat} is renamed"

    return Tool(rename_chat, requires_approval=asks)


def tasks_tool(bridge: Bridge) -> Tool:
    async def task_status() -> str:
        """How each chat you gave a task to is doing: working and for how long, waiting for the user, failed and why,
        ended, or closed before it ended; and how many steps of its last plan are done."""
        future = asyncio.get_running_loop().create_future()
        await bridge.queue.put(LookAtTasks(bridge.run, future))
        found = await future
        if not found:
            return "you gave no task to a chat"
        lines = [f"- {handle(session)} ({task}): {how or await asyncio.to_thread(how_it_ended, session)}"
                 for session, task, how in found]
        return "\n".join(lines)

    return Tool(task_status)
