"""/memory: the notes the agent keeps for later conversations, about this project and for every one. Read, add, edit,
archive, bring back or delete them."""

from __future__ import annotations

from functools import partial

from tuitela import Markdown, Viewport, fx

from ..agent.notes import Note, add_note, archive_note, forget_note, note_path, notes_of, read_note
from ..agent.project import look
from .bench.update import cmd_edit
from .state import Chat, Entry

THIS, EVERY = "This project", "Every project"
LEAVE_IT, EDIT_IT, FORGET_IT = "Close", "Edit", "Delete"
ARCHIVE_IT, BRING_BACK = "Archive", "Bring back"
NEW = "new"
NOTE_ROWS = 14  # of a note in its dialog, before it scrolls


def cmd_memory(m: Chat, _arg: str = ""):
    """/memory: find a note, or write one."""
    m = m.set(**look(m.root))
    rows = [("New note…", NEW, "what the assistant should remember")]
    rows += [(note.label, note, where(note)) for note in (*m.notes, *notes_of(m.root, archived=True))]
    return m, fx.find(rows, title="Memory", on_pick=picked)


def where(note: Note) -> str:
    place = EVERY if note.general else THIS
    return f"archived · {place.lower()}" if note.archived else place.lower()


def picked(m: Chat, note: Note | str):
    if isinstance(note, Note):
        return open_note(m, note)
    return m, fx.choose("Who should remember it?", (THIS, EVERY), title="New note", on_pick=ask_text)


def ask_text(m: Chat, place: str):
    return m, fx.prompt("What should the assistant remember?", title=f"New note · {place.lower()}",
                        placeholder="the tests run with nox", on_submit=partial(added, general=place == EVERY))


def added(m: Chat, text: str, *, general: bool):
    return changed(m, partial(add_note, m.root, text.strip(), general=general)) if text.strip() else m


def open_note(m: Chat, note: Note):
    body = Viewport(Markdown(read_note(m.root, note)), max_height=NOTE_ROWS, focusable=True)
    move = BRING_BACK if note.archived else ARCHIVE_IT
    return m, fx.choose("", (LEAVE_IT, EDIT_IT, move, FORGET_IT), title=f"{note.name} · {where(note)}", body=[body],
                        on_pick=partial(manage, note=note))


def manage(m: Chat, option: str, *, note: Note):
    match option:
        case _ if option == EDIT_IT:
            return cmd_edit(m, str(note_path(m.root, note)))
        case _ if option in (ARCHIVE_IT, BRING_BACK):
            return changed(m, partial(archive_note, m.root, note, archived=option == ARCHIVE_IT))
        case _ if option == FORGET_IT:
            return m, fx.confirm(f"Delete {note.name}? The assistant forgets what it says, in every conversation of "
                                 f"{'every' if note.general else 'this'} project.", title="Delete the note",
                                 yes="Delete", danger=True, on_yes=partial(forget, note=note))
    return m


def forget(m: Chat, *, note: Note) -> Chat:
    return changed(m, partial(forget_note, m.root, note))


def changed(m: Chat, change) -> Chat:
    """The conversation after a change to the notes. They are a few lines: fast enough for the update."""
    try:
        change()
    except (OSError, UnicodeError) as e:
        return m.add(Entry("error", f"could not change the notes: {type(e).__name__}: {e}"))
    return m.set(**look(m.root))
