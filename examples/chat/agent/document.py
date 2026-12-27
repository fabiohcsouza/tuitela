"""A document: a whole text file the agent writes for the person to read, select and save. It is data in the
conversation, as an artifact is (board.py): nothing goes to the disk until the person saves it (ui/board/save.py)."""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from typing import Annotated, Any

from pydantic import Field, ValidationError, field_validator
from pydantic_ai import ModelRetry, Tool

from . import board
from .bridge import Bridge, Drawn
from .fetched import UNSEEN

WRITE = "write_document"
MAX_TEXT = 100_000  # characters
JOINER, AS_EMOJI, KEYCAP = "\u200d", "\ufe0f", "\u20e3"
PUNCTUATION_EMOJI = "\u203c\u2049\u2194\u2934\u2935\u3030\u303d"  # emoji that Unicode does not call symbols


def is_emoji(c: str) -> bool:
    if not c or UNSEEN.match(c):
        return False
    skin = "\U0001f3fb" <= c <= "\U0001f3ff"
    return skin or unicodedata.category(c) == "So" or c in PUNCTUATION_EMOJI


def in_emoji(text: str, i: int) -> bool:
    """A joiner or a "draw as emoji" mark where an emoji has one: at most one of each after its character."""
    before, after = text[max(i - 2, 0):i], text[i + 1:i + 2]
    last = before[-1:]
    if text[i] == AS_EMOJI:
        return is_emoji(last) or after == KEYCAP
    if text[i] != JOINER or not is_emoji(after):
        return False
    return is_emoji(last) or (last == AS_EMOJI and is_emoji(before[:-1]))


def unseen_at(text: str) -> int | None:
    """Where the first character is that the person would not see: nothing is saved that was not read."""
    for i, c in enumerate(text):
        if c in "\n\t" or (c.isprintable() and not UNSEEN.match(c)):
            continue
        if not in_emoji(text, i):
            return i
    return None


class Document(board.Part):
    name: Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,59}$")]  # a file name: no folder, no dot first
    title: board.Title
    text: Annotated[str, Field(min_length=1, max_length=MAX_TEXT)]

    @field_validator("text", mode="before")
    @classmethod
    def lines(cls, text: Any) -> Any:
        return text.replace("\r\n", "\n") if isinstance(text, str) else text

    @field_validator("text")
    @classmethod
    def plain(cls, text: str) -> str:
        if (i := unseen_at(text)) is not None:
            line = text.count("\n", 0, i) + 1
            raise ValueError(f"U+{ord(text[i]):04X} on line {line} does not show: the user must see all they save")
        return text


ABOUT = """Write a whole text file for the user to read, comment on or keep: a plan, a report, a draft, a script to \
look at. It shows on the whiteboard, where the user can select it, copy it and save it. It is not a file of the \
project: to change one, use the file tools instead.

Args:
    name: a file name with its extension, as "plan.md", with no folder. The same name again replaces it, whole.
    title: what it is, in a few words.
    text: all of the file."""


def checked(data: Any) -> Document:
    """The document, or a ValueError that says what is wrong with it."""
    try:
        return Document.model_validate(data)
    except ValidationError as e:
        wrong = e.errors(include_url=False, include_input=False, include_context=False)
        raise ValueError("\n".join(f"{'.'.join(map(str, one['loc']))}: {one['msg']}"
                                   for one in wrong[:board.ERRORS_TOLD])) from None


@lru_cache(maxsize=board.READ_CACHE)
def read(text: str) -> board.Artifact | Document:
    """What a message of the conversation keeps, checked again: a document has a "text" and no "content"."""
    data = board.parsed(text)
    if isinstance(data, dict) and "text" in data and "content" not in data:
        return checked(data)
    return board.checked(data)


def document_tool(bridge: Bridge) -> Tool:
    async def write_document(name: str, title: str, text: str) -> str:
        try:
            made = checked({"name": name, "title": title, "text": text})
        except ValueError as e:
            raise ModelRetry(f"not written:\n{e}") from None
        bridge.note(Drawn(bridge.run, made.name, made.title, json.dumps(made.model_dump(), ensure_ascii=False)))
        return (f"{made.name} is on the whiteboard. It is not a file of the project until the user saves it. "
                "Do not repeat its text in your answer.")

    return Tool(write_document, name=WRITE, description=ABOUT, max_retries=3)
