"""What a write would change, for the person to see before allowing it. It only reads: the same patterns that stop the
file tools stop it, the keys are masked, and the edits are applied by the function of the harness that writes them."""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic_ai.exceptions import ModelRetry
from pydantic_ai_harness import FileSystem
from pydantic_ai_harness.file_system._access import AccessPatterns
from pydantic_ai_harness.file_system._content import (
    Replacement,
    apply_replacements,
    bytes_hash,
    check_expected_hash,
    is_binary,
    normalize_replacements,
)

from .guardrails import masked

COMPARED_BYTES = 1_000_000  # a larger file is not compared
SHOWN_LINES = 1_000  # of a diff: more would slow every frame of the dialog
SHOWN_CHARS = 2_000  # of one line
CONTEXT = 3
ABSENT = "<absent>"  # the hash of a file that is not there


@dataclass(frozen=True)
class Preview:
    """A write as the person is asked about it. `path`, `base` and `after` say what it was computed from and what it
    leaves there, so that nothing else is written without them knowing."""

    summary: str = ""
    note: str = ""  # what the lines cannot say, such as why there are none
    lines: tuple[tuple[str, str], ...] = ()  # (sign, the line with its number); "@" heads a block
    path: str = ""  # empty: nothing to check when it runs
    base: str = ""
    after: bytes | None = None


def digest(path: Path) -> str:
    try:
        return bytes_hash(path.read_bytes())
    except FileNotFoundError:
        return ABSENT


def writable(path: str, root: Path, closed: tuple[str, ...]) -> Path:
    """Where an agent may write `path`; ValueError or PermissionError outside the project and for what is protected."""
    root = root.resolve()
    found = (root / path).resolve()
    patterns = FileSystem(denied_patterns=closed)
    AccessPatterns((), tuple(patterns.denied_patterns), tuple(patterns.read_only_patterns)).check(
        found.relative_to(root).as_posix(), write=True)
    return found


def preview(tool: str, args: dict[str, Any], root: Path, closed: tuple[str, ...],
            pending: Mapping[str, bytes]) -> Preview:
    """`closed`: the files no agent opens. `pending`: what calls already allowed, and not yet run, will leave in each
    file; a later call of the same answer changes that, not what is on the disk now."""
    if tool == "create_directory":
        return Preview(summary="new folder")
    try:
        path = writable(str(args.get("path", "")), root, closed)
    except (ValueError, PermissionError):
        return Preview(note="No diff: the file tools refuse this path (outside the project, or protected).")
    try:
        old = pending.get(str(path))
        if old is None and path.exists():
            if not path.is_file():
                return Preview(note="No diff: this is not a regular file.")
            if path.stat().st_size > COMPARED_BYTES:
                return Preview(note=f"No diff: the file is too large to compare ({path.stat().st_size:,} bytes).",
                               path=str(path), base=digest(path))
            old = path.read_bytes()
    except OSError as e:
        return Preview(note=f"No diff: the file cannot be read ({e.strerror}).")
    return _compared(tool, args, str(path), old)


def _written(tool: str, args: dict[str, Any], name: str, old: bytes | None) -> bytes:
    """The bytes the call would leave in the file; ValueError or ModelRetry when the tool would refuse it."""
    if args.get("expected_hash") is not None and old is not None:
        check_expected_hash(name, bytes_hash(old), str(args["expected_hash"]))
    if tool == "write_file":
        return str(args.get("content", "")).encode("utf-8")
    if old is None:
        raise ValueError(f"file not found: {name}")
    if is_binary(old):
        raise ValueError(f"{name} is a binary file, which edit_file does not edit.")
    given = args.get("replacements")
    replacements = normalize_replacements(args.get("old_text"), args.get("new_text"), None if given is None else [
        r if isinstance(r, Replacement) else Replacement(**r) for r in given])
    text = old.decode("utf-8", errors="surrogateescape")
    return apply_replacements(text, replacements, name).encode("utf-8", errors="surrogateescape")


def _compared(tool: str, args: dict[str, Any], path: str, old: bytes | None) -> Preview:
    base = ABSENT if old is None else bytes_hash(old)
    try:
        new = _written(tool, args, str(args.get("path", "")), old)
    except (ValueError, TypeError, ModelRetry) as e:
        return Preview(note=f"No diff, the change cannot be applied: {e}", path=path, base=base)
    kept = {"path": path, "base": base, "after": new}
    if len(new) > COMPARED_BYTES:
        return Preview(note=f"No diff: the new content is too large to compare ({len(new):,} bytes).", **kept)
    if old is not None and is_binary(old):
        return Preview(note=f"No diff: a binary file of {len(old):,} bytes will be replaced.", **kept)
    if is_binary(new):
        return Preview(note=f"No diff: the new content is binary ({len(new):,} bytes).", **kept)
    before = "" if old is None else masked(old.decode("utf-8", errors="replace"))
    after = masked(new.decode("utf-8", errors="replace"))
    lines = _numbered(_lines(before), _lines(after))
    added, removed = (sum(sign == s for sign, _ in lines) for s in "+-")
    summary = f"{'new file · ' if old is None else ''}+{added} -{removed}"
    return Preview(summary=summary, note=_unseen(old, new, lines), lines=_cut(lines), **kept)


def told(changes: Iterable[tuple[str, str | None, str]]) -> Preview:
    """The changes (path, old text, new text) another agent says it will make, the keys in them masked."""
    rows: list[tuple[str, str]] = []
    for path, old, new in changes:
        rows.append(("@", path if old is not None else f"{path} (new file)"))
        rows += _numbered(_lines(masked(old or "")), _lines(masked(new)))
    added, removed = (sum(sign == s for sign, _ in rows) for s in "+-")
    return Preview(summary=f"+{added} -{removed}", lines=_cut(rows)) if rows else Preview(
        note="No diff: the agent did not say what it changes.")


def _lines(text: str) -> list[str]:
    return text.removesuffix("\n").split("\n") if text else []


def _unseen(old: bytes | None, new: bytes, lines: list[tuple[str, str]]) -> str:
    """What changes and does not show in the lines."""
    if old == new:
        return "Nothing changes."
    notes = []
    if old and new and old.endswith(b"\n") != new.endswith(b"\n"):
        notes.append("The newline at the end of the file changes.")
    if old is not None and old.count(b"\r\n") != new.count(b"\r\n"):
        notes.append("Line endings change (CRLF).")
    if not lines and not notes:
        notes.append("What changes is masked here (a key) or is not text." if old is not None else "An empty file.")
    return " ".join(notes)


def _numbered(old: list[str], new: list[str]) -> list[tuple[str, str]]:
    """The blocks that differ, each line with its number: of the old text for what leaves, else of the new one."""
    width = len(str(max(len(old), len(new), 1)))
    rows: list[tuple[str, str]] = []
    for group in difflib.SequenceMatcher(None, old, new).get_grouped_opcodes(CONTEXT):
        rows.append(("@", f"@@ line {group[0][3] + 1} @@"))
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                rows += [(" ", f"{j + 1:>{width}}   {new[j]}") for j in range(j1, j2)]
                continue
            rows += [("-", f"{i + 1:>{width}} - {old[i]}") for i in range(i1, i2)]
            rows += [("+", f"{j + 1:>{width}} + {new[j]}") for j in range(j1, j2)]
    return rows


def _cut(lines: list[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    shown = [(sign, text if len(text) <= SHOWN_CHARS else
              f"{text[:SHOWN_CHARS]}… {len(text) - SHOWN_CHARS:,} more characters not shown")
             for sign, text in lines[:SHOWN_LINES]]
    if len(lines) > SHOWN_LINES:
        shown.append(("@", f"… {len(lines) - SHOWN_LINES:,} more lines of this diff not shown"))
    return tuple(shown)
