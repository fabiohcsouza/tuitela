"""Several conversations at once. One is on the screen (the fields of `Chat`); the others wait in `Chat.others`,
and their agents go on: `elsewhere` gives each message to the conversation it belongs to."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import fields
from pathlib import Path
from typing import Any

from tuitela import fx

from ..agent.background import command_tool
from ..agent.bridge import Ask
from ..agent.home import general_dir
from ..agent.mailbox import Mailbox
from ..agent.project import look
from ..agent.shell import STOP
from ..agent.store import SessionLoaded, new_session_id, saved_projects, session_saved
from ..agent.stream import Compacted, Done, Failed
from .requests import request_dialog, settle
from .state import FAILED, NEEDS_INPUT, WORKING, Chat, Entry, Talk, counted

TALK_FIELDS = tuple(f.name for f in fields(Talk))
TOAST_KINDS = {NEEDS_INPUT: "warning", FAILED: "error"}
SAVED_FIELDS = ("role", "text", "detail", "open", "received")  # what a resumed message brings back
WAITING = "messages from other chats wait here: the agent reads them after it answers your next message"
OTHER_FOLDER = ""  # the row of the project picker that opens a field for a path


def switch(m: Chat, number: int) -> Chat:
    """Put conversation `number` on the screen; the current one takes its place among the others."""
    there = next((t for t in m.others if t.number == number), None)
    if there is None:
        return m
    here = Talk(**{name: getattr(m, name) for name in TALK_FIELDS})
    others = tuple(here if t.number == number else t for t in m.others)
    return m.set(**{name: getattr(there, name) for name in TALK_FIELDS}, others=others)


def new_run(m: Chat) -> Chat:
    """The conversation on the screen gets a run no other has or had: what its old one still sends is dropped."""
    run = 1 + max(m.run_seq, m.run)
    return m.set(run=run, run_seq=run)


def elsewhere(m: Chat, there: Talk, msg: Any, update: Callable[[Chat, Any], Any]):
    """A message of an agent whose conversation is not on the screen: that conversation takes it, and a toast says
    when it needs you or ends. A request waits there: its dialog opens with the conversation."""
    result = update(switch(m, there.number), msg)
    moved, effects = result if isinstance(result, tuple) else (result, None)
    ended = isinstance(msg, (Done, Failed, Compacted)) and not moved.busy  # with goals, the next turn began
    if ended:
        moved = moved.set(unseen=True)
    news = fx.toast(moved.name, TOAST_KINDS.get(moved.status, "success"), moved.status)
    back = switch(moved, m.number)
    tell = isinstance(msg, Ask) or ended
    cmds = [] if isinstance(msg, Ask) else [effects]  # the dialog of a request opens with its conversation
    return back, [*cmds, news] if tell else cmds


def open_chat(m: Chat, number: int):
    """Go to a conversation; what its agent asked while you were away opens now."""
    if number == m.number:
        return m
    m = switch(m, number).set(unseen=False, menu=0, hist_pos=-1)
    return m, [fx.focus("draft"), *(request_dialog(aid, request) for aid, request in m.asks)]


def step(m: Chat, by: int):
    numbers = [t.number for t in m.talks]
    return open_chat(m, numbers[(numbers.index(m.number) + by) % len(numbers)])


def previous_chat(m: Chat):
    """previous chat"""
    return step(m, -1)


def next_chat(m: Chat):
    """next chat"""
    return step(m, 1)


def fresh_session(m: Chat) -> str:
    """The name of the file of a new conversation: two opened in the same second get different ones."""
    taken = {t.session for t in (m, *m.others)}
    base = session = new_session_id()
    n = 1
    while session in taken or session_saved(session):
        n += 1
        session = f"{base}-{n}"
    return session


def new_talk(m: Chat, root: Path) -> Chat:
    """An empty conversation in the folder `root`, on the screen, with the model of the current one. It asks before
    it writes, whatever the current one does."""
    here = Talk(**{name: getattr(m, name) for name in TALK_FIELDS})
    number = 1 + max(t.number for t in (m, *m.others))
    session = fresh_session(m)
    talk = Talk(number=number, root=root, model=m.model, effort=m.effort, session=session, mail=Mailbox(session),
                **look(root))
    return m.set(**{name: getattr(talk, name) for name in TALK_FIELDS}, others=(*m.others, here), menu=0, hist_pos=-1)


def with_mail(entries: tuple[Entry, ...], mail: Mailbox) -> tuple[Entry, ...]:
    """What was said, and the messages that no agent read before the chat closed. They wait for you: opening a
    conversation spends nothing."""
    left = mail.left()
    shown = {e.text for e in entries if e.role == "peer"}
    missed = tuple(Entry("peer", text, who) for who, text in left if text not in shown)
    waits = left and (missed or entries[-1].text != WAITING)
    return (*entries, *missed, *((Entry("info", WAITING),) if waits else ()))


def restored(saved: SessionLoaded) -> dict[str, Any]:
    """The fields of a conversation that come from its file."""
    tokens = saved.usage.get("tokens") or (0, 0)
    entries = tuple(Entry(**{k: e[k] for k in SAVED_FIELDS if k in e}) for e in saved.entries)
    mail = Mailbox(saved.id)
    return {"entries": with_mail(entries, mail), "history": saved.history, "session": saved.id, "title": saved.title,
            "scroll": 0, "mail": mail, "handed": saved.handed,
            "tokens": (int(tokens[0]), int(tokens[1])), "context": int(saved.usage.get("context") or 0),
            "cost": float(saved.usage.get("cost") or 0.0), "plan": saved.plan}


def blank(m: Chat) -> bool:
    """Nothing said yet: the conversation can become another one."""
    return m.idle and not m.entries and not m.history and not m.home


def cmd_new(m: Chat, _arg: str = ""):
    """new chat"""
    return m if blank(m) else (new_talk(m, m.project), fx.focus("draft"))


# ---------------------------------------------------------------- finding and closing


def cmd_chats(m: Chat):
    """find a chat"""
    rows = [(t.name, str(t.number), f"{'every project' if t.home else t.root.name} · {t.status}") for t in m.talks]
    return m, fx.find(rows, title="Chats", on_pick=picked_chat)


def picked_chat(m: Chat, number: str):
    return open_chat(m, int(number))


def cmd_close(m: Chat, _arg: str = ""):
    """/close: take the conversation off the list. It stays saved; what still runs in it is stopped, so it asks."""
    if m.home:
        return m, fx.toast("this chat is always here: /clear empties it")
    if m.idle and not m.commands:
        return close(m)
    lost = [] if m.idle else ["The answer being written is lost."]
    if m.commands:
        lost.append(f"{counted(len(m.commands), 'background command')} will be stopped.")
    return m, fx.confirm(" ".join([*lost, "The rest stays saved in /resume."]), title="Close the chat?",
                         yes="Stop and close", danger=True, on_yes=close)


def close(m: Chat):
    if m.token is not None:
        m.token.cancel()  # side effect on purpose: stops the stream in progress
    for _, request in m.asks:
        settle(request)
    if m.term is not None and m.term.running:
        m.term.hangup()
    stop = [command_tool(c.root, STOP, c.id) for c in m.commands]
    number = m.number
    before = [t.number for t in m.talks if t.number < number] or [t.number for t in m.others]
    m = switch(m, before[-1] if before[-1] < number else before[0]) if before else new_talk(m, m.root)
    m = m.set(others=tuple(t for t in m.others if t.number != number), unseen=False)
    return m, [*stop, fx.focus("draft"), *(request_dialog(aid, request) for aid, request in m.asks)]


# ---------------------------------------------------------------- projects


def projects(m: Chat) -> tuple[Path, ...]:
    """The folders of the open conversations, then those of the saved ones, and the one for what belongs to none."""
    return tuple(dict.fromkeys((*(t.root for t in m.talks if not t.home), *saved_projects(), general_dir())))


def moved_to(m: Chat, root: Path) -> Chat:
    """An empty conversation in another folder. What you allowed was for the folder it leaves."""
    if root == m.root:
        return m
    if m.term is not None and m.term.running:
        m.term.hangup()
    return m.set(root=root, mode="read-only", remembered=set(), term=None, term_open=False, **look(root))


def cmd_project(m: Chat):
    """alt+p: a conversation in another folder, one used before or a path to type."""
    rows = [(p.name or str(p), str(p), str(p)) for p in projects(m)]
    rows.append(("Another folder…", OTHER_FOLDER, "type its path"))
    return m, fx.find(rows, title="Projects", on_pick=picked_project)


def picked_project(m: Chat, path: str):
    if path == OTHER_FOLDER:
        return m, fx.prompt("Folder", title="Open a project", text=str(m.project), on_submit=open_project)
    return open_project(m, path)


def open_project(m: Chat, path: str):
    """The agent's tools work only inside the folder, so an empty conversation moves there and one that has
    started stays where it is: a new one opens."""
    try:
        root = (m.project / Path(path.strip()).expanduser()).resolve()
        found = root.is_dir()
    except (OSError, RuntimeError, ValueError):  # a user that does not exist (~name), a loop of links, a bad name
        found = False
    if not found:
        return m.add(Entry("error", f"not a folder: {path.strip()}"))
    if blank(m):
        return moved_to(m, root), fx.focus("draft")
    return new_talk(m, root), fx.focus("draft")


# ---------------------------------------------------------------- summary


def summary(m: Chat) -> str:
    """"3 chats · 1 needs input · 1 working": what a screen without the list shows."""
    count = Counter(t.status for t in m.talks)
    needs, working = count[NEEDS_INPUT], count[WORKING]
    parts = [counted(len(m.talks), "chat")]
    parts += [f"{needs} {'needs' if needs == 1 else 'need'} input"] if needs else []
    return " · ".join(parts + ([f"{working} working"] if working else []))
