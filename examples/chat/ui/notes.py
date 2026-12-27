"""The notes the agent keeps for later conversations, about this project and for every one. Read, add, edit, archive,
bring back or delete them. The settings list them (alt+n, /memory)."""

from __future__ import annotations

from functools import partial

from tuitela import Markdown, Viewport, fx

from ..agent.notes import Note, add_note, archive_note, forget_note, note_path, read_note
from .bench.update import cmd_edit
from .draft import cleaner
from .settings.page import changed as change_files
from .state import Chat

THIS, EVERY = "This project", "Every project"
LEAVE_IT, EDIT_IT, FORGET_IT = "Close", "Edit", "Delete"
ARCHIVE_IT, BRING_BACK = "Archive", "Bring back"
NOTE_ROWS = 14  # of a note in its dialog, before it scrolls

changed = partial(change_files, what="the notes")


def where(note: Note) -> str:
    place = EVERY if note.general else THIS
    return f"archived · {place.lower()}" if note.archived else place.lower()


def new_note(m: Chat):
    return m, fx.choose("Who should remember it?", (THIS, EVERY), title="New note", on_pick=ask_text)


def ask_text(m: Chat, place: str):
    return m, fx.prompt("What should the assistant remember?", title=f"New note · {place.lower()}",
                        placeholder="the tests run with nox", on_submit=partial(added, general=place == EVERY))


def added(m: Chat, text: str, *, general: bool):
    text = cleaner()(text).strip()  # the notes go to the model with each message
    return changed(m, partial(add_note, m.root, text, general=general)) if text else m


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


def forget(m: Chat, *, note: Note):
    return changed(m, partial(forget_note, m.root, note))
