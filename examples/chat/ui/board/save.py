"""Saving a document: the only way its text reaches the disk, by the person, inside the folder of the chat."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path

from editor.files import MAX_BYTES, write
from explorer.files import guarded

from tuitela import fx

from ...agent.guardrails import MASK
from ...agent.store import state_dir
from ..state import Chat


def cmd_save(m: Chat, *, name: str, text: str):
    """The text is the one on the screen now: a new version from the agent meanwhile does not change what is saved."""
    text = text if text.endswith("\n") else f"{text}\n"
    return m, fx.prompt(f"Save as, relative to {m.folder}", title="Save the document", text=name,
                        on_submit=partial(save_as, folder=m.folder, text=text))


def cmd_copy(m: Chat, *, text: str):
    return m, [fx.copy(text), fx.toast("copied to the clipboard", "success")]


def save_as(m: Chat, typed: str, *, folder: Path, text: str):
    if not typed.strip():
        return m, []
    try:
        path = target(folder, typed.strip())
        old = there(path, text)
    except (OSError, ValueError) as e:
        return m, failed(e)
    if old is None:
        return m, put(folder, path, text)
    if old == text:
        return m, fx.toast(f"{path.name} already has this text", "info")
    asked = f"{path.relative_to(folder)} is there with another text. Replace it?"
    return m, fx.confirm(asked, title="Replace the file", yes="Replace", danger=True,
                         on_yes=partial(replace, folder=folder, path=path, text=text))


def replace(m: Chat, *, folder: Path, path: Path, text: str):
    """The yes may come long after the question: all is checked again."""
    try:
        path = target(folder, str(path))
        there(path, text)
    except (OSError, ValueError) as e:
        return m, failed(e)
    return m, put(folder, path, text)


def target(folder: Path, typed: str) -> Path:
    """Where `typed` is, if it may be written: under the folder with no link on the way, not in the state of the chat,
    and no link, pipe or folder itself, which a write would replace or a read would hang on."""
    root = Path(os.path.normpath(folder))
    path = guarded(root, Path(os.path.normpath(folder / typed)))
    home = os.path.realpath(root)
    parent = os.path.realpath(path.parent)
    if parent != os.path.normpath(os.path.join(home, path.parent.relative_to(root))):
        raise ValueError(f"there is a link on the way to {path.name}")
    state = state_dir()  # it has the keys: only a folder that is in it, such as a worktree, is written there
    if Path(parent, path.name).is_relative_to(state) and not Path(home).is_relative_to(state):
        raise ValueError(f"{path.name} is in the state folder of the chat")
    if os.path.lexists(path) and (path.is_symlink() or not path.is_file()):
        raise ValueError(f"{path.name} is not a plain file")
    return path


def there(path: Path, text: str) -> str | None:
    """What the file has now, None when there is none. A masked key is never written over a file without it."""
    if not os.path.lexists(path):
        return None
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is too large to replace")
    old = path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")
    if set(MASK.findall(text)) - set(MASK.findall(old)):
        raise ValueError(f"{path.name} not replaced: the document has a masked key, so the real key would be lost")
    return old


@contextmanager
def pinned(folder: Path, path: Path) -> Iterator[Path]:
    """`path` through a descriptor of its folder, opened from `folder` one name at a time and through no link: a
    folder swapped for a link after the check cannot send the write elsewhere.
    shortcut: needs /proc/self/fd (Linux); elsewhere the race stays, until `write` takes a directory descriptor."""
    root = Path(os.path.normpath(folder))
    if not (os.path.isdir("/proc/self/fd") and path.parent.is_dir()):  # with no folder, `write` says so
        yield path
        return
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in path.parent.relative_to(root).parts:
            outer, fd = fd, os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(outer)
        yield Path(f"/proc/self/fd/{fd}", path.name)
    finally:
        os.close(fd)


def put(folder: Path, path: Path, text: str):
    try:
        with pinned(folder, path) as held:
            write(held, text)
    except (OSError, ValueError) as e:
        return failed(e)
    return fx.toast(f"Saved {path}", "success")


def failed(e: Exception):
    reason = f"{Path(e.filename).name}: {e.strerror.lower()}" if isinstance(e, OSError) and e.filename else str(e)
    return fx.toast(f"Not saved. {reason}", "error")
