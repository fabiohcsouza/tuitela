"""Several conversations at once. One is on the screen (the fields of `Chat`); the others wait in `Chat.others`,
and their agents go on: `elsewhere` gives each message to the conversation it belongs to."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from tuitela import fx

from ..agent.background import command_tool
from ..agent.bridge import Ask
from ..agent.config import EFFORTS, LIMIT
from ..agent.home import general_dir
from ..agent.mailbox import Mailbox
from ..agent.project import look
from ..agent.shell import STOP
from ..agent.store import (
    SessionLoaded,
    archive_project,
    new_session_id,
    save_session,
    saved_projects,
    session_saved,
)
from ..agent.stream import Compacted, Done, Failed
from ..agent.tree.make import leave
from ..agent.tree.place import TreeKept, TreeMade
from .report import answer_for, cut, state_text
from .requests import request_dialog, settle
from .state import FAILED, NEEDS_INPUT, Chat, Entry, Talk, counted

TALK_FIELDS = tuple(f.name for f in fields(Talk))
TOAST_KINDS = {NEEDS_INPUT: "warning", FAILED: "error"}
SAVED_FIELDS = ("role", "text", "detail", "open", "received", "foot")  # what a resumed message brings back
WAITING = "messages from other chats wait here: the agent reads them after it answers your next message"
KEPT_SECONDS = 12.0  # to read where the work of a chat that closed is
OTHER_FOLDER = ""  # the row of the project picker that opens a field for a path


def autosave(m: Talk):
    if not m.session or m.loading:
        return None
    usage = {"tokens": list(m.tokens), "context": m.context, "cost": m.cost, "worked": m.worked}
    setup = {"effort": m.effort, "crew": dict(m.crew), "off": list(m.off)}
    if m.root != m.base:
        setup["tree"] = str(m.root)
    return save_session(m.session, m.model_name, [asdict(e) for e in m.entries], m.history, m.title, usage,
                        str(m.base), m.plan, m.handed, setup)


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
    # with goals, the next turn began; the report of a background task is told by itself
    behind = any(t.background and t.run == msg.run for t in there.tasks)
    ended = isinstance(msg, (Done, Failed, Compacted)) and not moved.busy and not behind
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
    return m, [fx.focus("draft"), *(request_dialog(m, aid, request) for aid, request in m.asks)]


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
    talk = Talk(number=number, root=root, model=m.model, effort=m.effort, crew=m.crew, off=m.off, session=session,
                mail=Mailbox(session), **look(root))
    return m.set(**{name: getattr(talk, name) for name in TALK_FIELDS}, others=(*m.others, here), menu=0, hist_pos=-1)


def with_mail(entries: tuple[Entry, ...], mail: Mailbox) -> tuple[Entry, ...]:
    """What was said, and the messages that no agent read before the chat closed. They wait for you: opening a
    conversation spends nothing."""
    left = mail.left()
    shown = {e.text for e in entries if e.role == "peer"}
    missed = tuple(Entry("peer", text, who) for who, text in left if text not in shown)
    waits = left and (missed or entries[-1].text != WAITING)
    return (*entries, *missed, *((Entry("info", WAITING),) if waits else ()))


def stopped_at_limit(entries: tuple[Entry, ...]) -> bool:
    """Whether the last thing that happened was a limit: closing the chat does not give the task a new one."""
    last = next((e for e in reversed(entries) if e.role in ("user", "assistant", "error")), None)
    return last is not None and last.role == "error" and last.text.startswith(LIMIT)


def shown_again(saved: tuple[dict, ...]) -> tuple[Entry, ...]:
    return tuple(Entry(**{k: e[k] for k in SAVED_FIELDS if k in e}) for e in saved)


def read_whole(m: Chat, saved: SessionLoaded | None) -> Chat:
    """The conversation on the screen, now that all of it is read: what arrived meanwhile comes after."""
    new, scroll = m.entries[m.early:], m.scroll
    m = m.set(entries=with_mail((), m.mail)) if saved is None else m.set(**restored(m, saved))
    came = {e.text for e in new if e.role == "peer"}  # they may be in the file of the messages nobody read too
    before = tuple(e for e in m.entries if e.role != "peer" or e.text not in came)
    return m.set(entries=before + new, scroll=scroll, loading=False, early=0)


def restored(m: Chat, saved: SessionLoaded) -> dict[str, Any]:
    """The fields of a conversation that come from its file."""
    tokens = saved.usage.get("tokens") or (0, 0)
    entries = shown_again(saved.entries)
    mail = Mailbox(saved.id)
    return {"entries": with_mail(entries, mail), "history": saved.history, "session": saved.id, "title": saved.title,
            "scroll": 0, "mail": mail, "handed": saved.handed,
            "tokens": (int(tokens[0]), int(tokens[1])), "context": int(saved.usage.get("context") or 0),
            "cost": float(saved.usage.get("cost") or 0.0), "worked": float(saved.usage.get("worked") or 0.0),
            "plan": saved.plan, "limited": stopped_at_limit(entries), **setup(m, saved)}


def setup(m: Chat, saved: SessionLoaded) -> dict[str, Any]:
    """The model of the conversation, when a provider still answers for it, and its other choices."""
    effort, own = saved.setup.get("effort"), saved.setup.get("crew")
    found: dict[str, Any] = {"effort": effort} if effort in dict(EFFORTS) else {}
    if isinstance(own, dict):
        found["crew"] = tuple((str(who), str(model)) for who, model in own.items())
    off = saved.setup.get("off")
    if isinstance(off, list):
        found["off"] = tuple(map(str, off))
    if isinstance(m.model, str) and saved.model and m.can_use(saved.model):
        found["model"] = saved.model
    return found


def blank(m: Chat) -> bool:
    """Nothing said yet: the conversation can become another one."""
    return m.idle and not m.entries and not m.history and not m.home and m.root == m.base


def cmd_new(m: Chat, _arg: str = ""):
    """new chat"""
    return m if blank(m) else (new_talk(m, m.project), fx.focus("draft"))


# ---------------------------------------------------------------- finding and closing


def cmd_chats(m: Chat):
    """find a chat"""
    # the state first: beside a long name, the end of the note is cut
    rows = [(t.name, str(t.number), f"{state_text(t)} · {'every project' if t.home else t.base.name}")
            for t in m.talks]
    return m, fx.find(rows, title="Chats", on_pick=picked_chat)


def picked_chat(m: Chat, number: str):
    return open_chat(m, int(number))


def cmd_close(m: Chat, _arg: str = ""):
    """/close: take the conversation off the list. It stays saved; what still runs in it is stopped, so it asks."""
    if m.home:
        return m, fx.toast("this chat is always here: /clear empties it")
    typed = unsaved_in(m, m)
    if m.idle and not m.commands and not m.turns_aside and not m.loop and not m.queued and not typed:
        return close(m)
    writing = not m.idle or any(not t.background for t in m.turns_aside)
    lost = ["The answer being written stops there."] if writing else []
    if m.jobs:
        lost.append(f"{counted(len(m.jobs), 'background task')} will be stopped.")
    if m.commands:
        lost.append(f"{counted(len(m.commands), 'background command')} will be stopped.")
    if m.loop:
        lost.append("Its loop ends.")
    if m.queued:
        lost.append(f"{counted(len(m.queued), 'waiting message')} will be lost.")
    if typed:
        lost.append(f"What you did not save in {', '.join(typed)} will be lost.")
    return m, fx.confirm(" ".join([*lost, "The rest stays saved in /resume."]), title="Close the chat?",
                         yes="Stop and close", danger=True, on_yes=close)


def close_tab(m: Chat, i: int):
    """The × of a tab. One that is not on the screen and has nothing going on leaves without being shown."""
    there = m.talks[i]
    if there.number == m.number or there.home or not there.idle or there.commands or there.turns_aside or there.loop\
            or there.owes or there.queued or unsaved_in(m, there):
        moved = open_chat(m, there.number)
        if not isinstance(moved, tuple):
            return cmd_close(m)
        shown, effects = moved
        closing = cmd_close(shown)
        closed, more = closing if isinstance(closing, tuple) else (closing, None)
        return closed, [*effects, *(more if isinstance(more, list) else [more])]
    if there.term is not None and there.term.running:
        there.term.hangup()
    forget(m, there.session)
    tree = left_behind(m, there)
    return without_files(m, there).set(others=tuple(t for t in m.others if t is not there)), [tree]


def last_in_tree(m: Chat, t: Talk, leaving: tuple[int, ...] = ()) -> bool:
    """Whether it works in a worktree, and no other open chat does there. `leaving`: those that close with it."""
    return t.root != t.base and not any(o.root == t.root for o in m.talks if o.number not in (t.number, *leaving))


def unsaved_in(m: Chat, t: Talk, leaving: tuple[int, ...] = ()) -> list[str]:
    """The files of the worktree of this chat with changes in the editor: no other chat shows them after it closes."""
    if not last_in_tree(m, t, leaving):
        return []
    return [b.name for bench in m.benches if bench.root == t.root for b in bench.editor.dirty]


def without_files(m: Chat, t: Talk) -> Chat:
    """The open files of its worktree leave with it. Those of the project stay for its other chats."""
    return m.set(benches=tuple(b for b in m.benches if b.root != t.root)) if last_in_tree(m, t) else m


def left_behind(m: Chat, t: Talk):
    """Cmd: the worktree of a chat that closes goes away, unless there is work in it."""
    if not last_in_tree(m, t):
        return None
    ran = not t.idle or t.running_tasks or t.turns_aside or (t.term is not None and t.term.running)
    return leave(t.root, quiet=not ran)


def forget(m: Chat, session: str) -> None:
    """Side effect on purpose: a chat you closed does not come back with the app."""
    if m.shelf is not None and session:
        m.shelf.forget(session)


def stop_asides(m: Chat) -> None:
    """The conversation leaves: what its sub-agents were answering you is dropped."""
    for task in m.turns_aside:
        task.token.cancel()


def dropped(m: Chat) -> Chat:
    """The answer being written stops, and nothing it still sends is taken."""
    if m.token is not None:
        m.token.cancel()  # side effect on purpose: stops the stream in progress
    for _, request in m.asks:
        settle(request)
    return new_run(m).set(busy=False, token=None, asks=())


def close(m: Chat):
    left, told = answer_for(m, cut(m), "The user closed the chat before it ended the task.")
    save = autosave(left) if m.busy else None
    forget(m, m.session)
    tree = left_behind(m, m)
    m = without_files(dropped(m), m)
    stop_asides(m)
    if m.term is not None and m.term.running:
        m.term.hangup()
    stop = [command_tool(c.root, STOP, c.id) for c in m.commands]
    number = m.number
    before = [t.number for t in m.talks if t.number < number] or [t.number for t in m.others]
    m = switch(m, before[-1] if before[-1] < number else before[0]) if before else new_talk(m, m.base)
    m = m.set(others=tuple(t for t in m.others if t.number != number), unseen=False)
    again = (request_dialog(m, aid, request) for aid, request in m.asks)
    return m, [save, told, *stop, tree, fx.focus("draft"), *again]


# ---------------------------------------------------------------- a worktree of its own


def tree_made(m: Chat, msg: TreeMade) -> Chat:
    """The chat goes on in it, in this turn and the next ones."""
    if msg.problem:
        return m.add(Entry("info", f"another chat works in this folder too: no worktree was made ({msg.problem})"))
    left = f" Not copied: {', '.join(msg.left)}." if msg.left else ""
    note = (f"another chat works in this project, so this one goes on in a git worktree, on the branch `{msg.branch}`, "
            f"with the changes that were not committed.{left}\n\n`{msg.root}`")
    return m.set(root=msg.root, **look(msg.root)).add(Entry("info", note))


def tree_kept(m: Chat, msg: TreeKept):
    return m, fx.toast(f"the work of the chat is on the branch {msg.branch}, in {msg.root}", title="Worktree kept",
                       seconds=KEPT_SECONDS)


# ---------------------------------------------------------------- projects


def projects(m: Chat) -> tuple[Path, ...]:
    """The folders of the open conversations, then those of the saved ones, and the one for what belongs to none."""
    return tuple(dict.fromkeys((*(t.base for t in m.talks if not t.home), *saved_projects(), general_dir())))


def moved_to(m: Chat, root: Path) -> Chat:
    """An empty conversation in another folder. What you allowed was for the folder it leaves."""
    if root == m.root:
        return m
    if m.term is not None and m.term.running:
        m.term.hangup()
    return m.set(root=root, mode="read-only", remembered=set(), claims={}, term=None,
                 term_open=False, **look(root))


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
    back = archive_project(root, archived=False)  # what you open is no longer archived
    if blank(m):
        return moved_to(m, root), [back, fx.focus("draft")]
    return new_talk(m, root), [back, fx.focus("draft")]
