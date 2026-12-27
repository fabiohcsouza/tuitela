"""The field you write in. A big paste shows there as a marker, `[Pasted text #1 +120 lines]`, and is sent whole.
So does what you selected with the mouse to reply to: `[Quote from the terminal #2 +5 lines]`."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import field
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from tuitela import Field, Paste

from ..agent.env import secrets_of
from ..agent.guardrails import masked, without_secrets
from ..agent.store import Prompt
from .mentions import attach_files

BIG_LINES = 3  # a paste of more lines than this, or of more characters, shows as a marker
BIG_CHARS = 800
PASTED, QUOTE = "Pasted text", "Quote from "  # how a marker begins
# any marker, to split a sent message at them: its pastes are not kept apart there
MARKER = re.compile(rf"(\[(?:{PASTED}|{QUOTE}[^\n]*?) #\d+ \+[\d,]+ (?:lines|characters)\])")
DELETES = ("backspace", "delete", "ctrl+w", "ctrl+backspace", "alt+backspace", "ctrl+delete", "ctrl+u")


class Draft(Field):
    """A field that keeps its big pastes apart from the text, which has their markers. They stay after the message is
    sent, for undo. A marker goes whole: what deletes a part of it deletes all of it."""

    pasted: tuple[tuple[str, str], ...] = field(default=(), compare=False, repr=False)  # (marker, text)
    last: int = field(default=0, compare=False, repr=False)  # number of the last marker

    def paste(self, text: str) -> Draft:
        out = self._outside()
        lines = len(text.splitlines())
        if lines <= BIG_LINES and len(text) <= BIG_CHARS:
            return super(Draft, out).paste(text)
        kept, marker = out._keep(text)
        return super(Draft, kept).paste(marker)

    def handle(self, key: Any) -> Draft:
        if isinstance(key, Paste):
            return self.paste(key.text)
        if len(key.name) == 1:
            return super(Draft, self._outside()).handle(key)
        after = super().handle(key)
        cut = len(self.value) - len(after.value)
        if key.name not in DELETES or cut <= 0:
            return after
        start, end = self._around(after.cursor, after.cursor + cut)
        return after if end - start == cut else self.set(anchor=start, cursor=end).cut()[0]

    def quote(self, origin: str, text: str) -> Draft:
        """A text selected in the chat, at the end of what is written, as a marker with where it was."""
        kept, marker = self.set(cursor=len(self.value), anchor=None)._keep(text, QUOTE + origin)
        space = "" if not self.value or self.value[-1].isspace() else " "
        return super(Draft, kept).paste(f"{space}{marker} ")

    def whole(self, text: str) -> str:
        """`text`, a part of this field, with each marker replaced by what was pasted, or by the quote."""
        texts = dict(self.pasted)
        return _markers(texts).sub(lambda found: _sent(found[0], texts[found[0]]), text) if texts else text

    def prompt(self, text: str, clean: Callable[[str], str]) -> str | Prompt:
        """`text` for the history of the field, with the pastes it has. No key goes there."""
        used = used_pastes(self, text, clean)
        return Prompt(clean(text), used) if used else clean(text)

    def recall(self, prompt: str | Prompt) -> Draft:
        """A message of the history back in the field. Its markers get numbers of this field."""
        if isinstance(prompt, str):
            return self.set_text(prompt)
        out, here = self, {}
        for marker, text in prompt.pasted:
            known = next((mine for mine, its in out.pasted if (_label(mine), its) == (_label(marker), text)), None)
            out, here[marker] = (out, known) if known else out._keep(text, _label(marker))
        return out.set_text(_markers(here).sub(lambda found: here[found[0]], prompt.text))

    def _keep(self, text: str, label: str = PASTED) -> tuple[Draft, str]:
        """(the field with the paste, its marker): one that is not in the text, where you can have typed it."""
        lines, number = len(text.splitlines()), self.last + 1
        size = f"{lines:,} lines" if lines > 1 else f"{len(text):,} characters"
        while f"[{label} #{number} +{size}]" in self.value:
            number += 1
        marker = f"[{label} #{number} +{size}]"
        return self.set(pasted=(*self.pasted, (marker, text)), last=number), marker

    def markers(self) -> list[re.Match[str]]:
        """The markers of its pastes that are in the text, in their order."""
        return list(_markers(dict(self.pasted)).finditer(self.value)) if self.pasted else []

    def _around(self, start: int, end: int) -> tuple[int, int]:
        """The span, with the whole of the markers it cuts."""
        for found in self.markers():
            if found.start() < end and start < found.end():
                start, end = min(start, found.start()), max(end, found.end())
        return start, end

    def _outside(self) -> Draft:
        """Ready for new text: it goes after the marker the cursor is in, or in the place of all a selection cuts."""
        span = self.selection or (self.cursor, self.cursor)
        start, end = self._around(*span)
        if (start, end) == span:
            return self
        return self.set(anchor=start if self.selection else None, cursor=end)


def _markers(texts: dict[str, str]) -> re.Pattern[str]:
    return re.compile("|".join(map(re.escape, texts)))


def _label(marker: str) -> str:
    return marker[1:].rpartition(" #")[0]


def _sent(marker: str, text: str) -> str:
    """What goes in the place of a marker: a paste as it is, a quote with where it came from."""
    label = _label(marker)
    if not label.startswith(QUOTE):
        return text
    quoted = "\n".join(f"> {line}".rstrip() for line in text.splitlines())
    return f"\n\nThe user selected this in {label.removeprefix(QUOTE)}:\n{quoted}\n\n"


class Message(NamedTuple):
    """What enter sends."""

    shown: str  # on the screen, with the markers
    whole: str  # with what was pasted
    files: str  # those mentioned with @, as they follow the text; a paste mentions none
    read: list[tuple[str, str]]  # (file, how much of it)

    @property
    def received(self) -> str:
        """For the entry: the whole text, when the screen does not have it."""
        return self.whole if self.whole != self.shown else ""


def used_pastes(draft: Draft, text: str, clean: Callable[[str], str]) -> tuple[tuple[str, str], ...]:
    """The pastes whose markers `text` has, with no key in them."""
    return tuple((marker, clean(pasted)) for marker, pasted in draft.pasted if marker in text)


def message(root: Path, draft: Draft, text: str) -> Message:
    """`text` of the field ready to go: no key is in it."""
    clean = cleaner()
    shown = clean(text)
    full, read = attach_files(root, shown, clean)
    # the files too: one that waits goes to the model as it is here
    return Message(shown, clean(draft.whole(text)), clean(full.removeprefix(shown)), read)


def cleaner(*, screen: bool = False) -> Callable[[str], str]:
    """Takes out the keys, and your secrets by their value; `screen` as in `without_secrets`."""
    try:
        return partial(without_secrets, secrets=secrets_of(), screen=screen)
    except (OSError, ValueError):  # no agent starts while they cannot be read, and the answer says so
        return masked
