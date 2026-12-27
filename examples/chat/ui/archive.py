"""Chats and projects you are done with, out of the lists and back (ctrl+p: archive, bring back). Nothing is deleted: a
chat goes to another folder of the state of the app, and of a project only its path is written down."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path

from tuitela import ListGroup, fx

from ..agent.home import ArchiveChat, general_dir
from ..agent.mail import handle
from ..agent.store import (
    Archived,
    archive_project,
    archive_session,
    archived_projects,
    archived_sessions,
    list_sessions,
    load_session,
)
from .chats import autosave, close_tab, moved_to, open_project, projects, unsaved_in
from .state import Chat, Talk

CHAT, PROJECT = "chat:", "project:"  # what a row of the lists stands for
WORKING = "is working: stop it, or wait for it, then archive it"
UNSAVED = "has a file open with changes you did not save: save it, then archive it"


def rows(chats: list[tuple[str, str]], folders: tuple[Path, ...]) -> list:
    found: list = []
    if chats:
        found += [ListGroup("Chats"), *((title, CHAT + name, name) for name, title in chats)]
    if folders:
        found += [ListGroup("Projects"), *((p.name or str(p), f"{PROJECT}{p}", str(p)) for p in folders)]
    return found


def cmd_archive(m: Chat):
    """ctrl+p, archive: take chats and projects off the lists, one after another."""
    found = rows(list_sessions(), tuple(p for p in projects(m) if p != general_dir()))
    if not found:
        return m, fx.toast("nothing to archive yet")
    return m, fx.find(found, title="Archive", on_pick=put_away)


def cmd_archived(m: Chat):
    """ctrl+p, bring back: what was put away. Opening one brings it back."""
    found = rows(archived_sessions(), archived_projects())
    if not found:
        return m, fx.toast("nothing is archived")
    return m, fx.find(found, title="Archived: pick one to bring it back", on_pick=bring_back)


def bring_back(m: Chat, what: str):
    if what.startswith(CHAT):
        return m, load_session(what.removeprefix(CHAT))
    return open_project(m, what.removeprefix(PROJECT))


def put_away(m: Chat, what: str):
    if what.startswith(CHAT):
        session = what.removeprefix(CHAT)
        title = dict(list_sessions()).get(session, session)
        return put_off(m, [t for t in m.talks if t.session == session], archive_session, session, title)
    root = Path(what.removeprefix(PROJECT))
    there = [t for t in m.talks if t.base == root and not t.home]
    if not there:
        return m, archive_project(root)
    return m, fx.confirm("Its open chats close, saved. Your files stay as they are.", title=f"Archive {root.name}?",
                         yes="Archive", on_yes=partial(put_project_away, root=root))


def put_project_away(m: Chat, *, root: Path):
    after, effects = put_off(m, [t for t in m.talks if t.base == root and not t.home], archive_project, root)
    if after is m:  # refused: the chat stays where what stopped it is
        return m, effects
    # with no other chat open, closing the last one leaves an empty one in the same folder
    return (moved_to(after, general_dir()) if after.base == root and not after.home else after), effects


def working(t: Talk) -> bool:
    return bool(not t.idle or t.commands or t.turns_aside or t.loop or t.running_tasks or t.reports or t.queued)


def put_off(m: Chat, open_ones: list[Talk], archive, *what):
    """Close the chats, unless one is working, and archive after their last save."""
    busy = next((t for t in open_ones if working(t)), None)
    if busy is not None:
        return m, fx.toast(f"{busy.name} {WORKING}", "warning")
    leaving = tuple(t.number for t in open_ones)
    typed = next((t for t in open_ones if unsaved_in(m, t, leaving)), None)
    if typed is not None:
        return m, fx.toast(f"{typed.name} {UNSAVED}", "warning")
    saves, effects = [autosave(t) for t in open_ones if t.entries or t.history], []
    for talk in open_ones:
        closed = close_tab(m, next(i for i, t in enumerate(m.talks) if t.number == talk.number))
        m, more = closed if isinstance(closed, tuple) else (closed, [])
        effects += more
    return m, [*effects, partial(after_saves, saves, archive(*what))]


def after_saves(saves: list, archive):
    """Cmd: in this order, so the file that goes away has the last message."""
    for save in saves:
        save()
    return archive()


def archive_wanted(m: Chat, msg: ArchiveChat):
    """The agent of home puts away a chat it gave a task to, and no other. Side effect on purpose: it learns why when
    that cannot be."""
    if msg.future.done():
        return m
    session, title = next(((s, t) for s, t in m.handed if msg.chat in (handle(s), s)), ("", ""))
    there = [t for t in m.talks if t.session == session]
    problem = "" if session else "it is not a chat you opened"
    if any(working(t) or t.mail.left() for t in there):
        problem = "it did not end its task"
    elif any(t.draft.value or unsaved_in(m, t) for t in there):
        problem = "the user is writing in it"
    if problem:
        msg.future.set_result(problem)
        return m
    return put_off(m, there, partial(archive_for, msg.future), session, title)


def archive_for(future, session: str, title: str):
    """Cmd: as `archive_session`, for the agent that waits."""
    archive = archive_session(session, title)

    def run() -> Archived:
        return replace(archive(), future=future)

    return run


def archived(m: Chat, msg: Archived):
    """It left: the list is there again for the next one."""
    if msg.future is not None:
        if not msg.future.done():
            msg.future.set_result(msg.error)
        return m if msg.error else (m, fx.toast(f"archived: {msg.what}", "success"))
    if msg.error:
        return m, fx.toast(f"could not archive {msg.what}: {msg.error}", "error")
    m, again = cmd_archive(m)
    return m, [fx.toast(f"archived: {msg.what}", "success"), again]
