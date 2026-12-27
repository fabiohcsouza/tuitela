"""Where bubblewrap runs (Linux), the commands of the agents do not see the state folder of the chat: a command that
nobody was asked about cannot read your keys, or write a hook."""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path

from .store import loose_link, named_state_dir, state_dir

PROBE_SECONDS = 5
ENDS = ("--die-with-parent", "--unshare-pid", "--proc", "/proc")  # what a command started ends with it
TMP = "/tmp"  # noqa: S108  # nosec B108 - where tmux keeps its sockets
SESSIONS = Path("/run/user")  # one folder per user, with the sockets of the programs that run for them


def _sockets() -> tuple[list[Path], list[Path], list[Path]]:
    """Where systemd, the window manager or tmux would start a program outside: the folders to hide, the socket of a
    tmux that is somewhere else, and what stays in sight, the agents of ssh and gpg."""
    session = SESSIONS / str(os.getuid())
    tmux = [Path(place) / f"tmux-{os.getuid()}" for place in {TMP, os.environ.get("TMUX_TMPDIR") or TMP}]
    if shutil.which("tmux"):  # as tmux does: one started later must be hidden too
        for folder in tmux:
            with contextlib.suppress(OSError):
                folder.mkdir(mode=0o700, exist_ok=True)
    folders = [p.resolve() for p in (session, *tmux) if p.is_dir()]
    around = Path(os.environ.get("TMUX", "").partition(",")[0]).resolve()  # the tmux the chat runs in
    alone = [around] if around.is_socket() and not any(around.is_relative_to(p) for p in folders) else []
    kept = [session / "gnupg", Path(os.environ.get("SSH_AUTH_SOCK") or session / "none")]
    return folders, alone, [p for p in kept if p.is_relative_to(session)]


def _hidden(folder: Path) -> tuple[str, ...]:
    """The options that show everything but the folder and the sockets. The parents of each are mounted too, or a
    command could give one another name, to find what is in it or to put its own in the place."""
    folders, alone, kept = _sockets()
    parents = {p for place in (folder, *folders, *alone) for p in place.parents if p != p.parent}
    binds = [("--dev-bind", p, p) for p in sorted(parents, key=lambda p: len(p.parts))]
    binds += [("--perms", "0700", "--tmpfs", p) for p in (*folders, folder)]
    binds += [("--ro-bind", os.devnull, p) for p in alone]
    binds += [("--dev-bind-try", p, p) for p in kept]
    drop = ("--unshare-user", "--cap-drop", "ALL") if os.getuid() == 0 else ()  # root could take the mounts away
    return ("--dev-bind", "/", "/", *(str(word) for bind in binds for word in bind), *drop)


@cache
def _prefix(folder: Path, more: tuple[str, ...] = ()) -> tuple[str, ...]:
    path = shutil.which("bwrap") if sys.platform == "linux" else None
    if path is None:
        return ()
    folder.mkdir(parents=True, exist_ok=True)
    prefix = (path, *_hidden(folder), *more, "--")
    try:  # some systems and containers do not let a user make a namespace
        probe = subprocess.run([*prefix, "true"], capture_output=True, check=False,  # noqa: S603
                               timeout=PROBE_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return ()
    return prefix if probe.returncode == 0 else ()


def without_state(*, ends: bool = False, shown: tuple[Path, ...] = ()) -> tuple[str, ...]:
    """What goes before a command for it to see the state folder empty; nothing where bubblewrap does not run. With
    `ends`, the programs it started end with it, where the system allows a list of processes of its own. `shown`:
    folders in there that it can read all the same, but not change."""
    more = tuple(word for folder in shown for word in ("--ro-bind-try", str(folder), str(folder)))
    return (_prefix(state_dir(), (*more, *ENDS)) if ends else ()) or _prefix(state_dir(), more) or _prefix(state_dir())


def session_bus() -> Path:
    """Where the programs of the desktop, the keyring among them, are talked to."""
    return SESSIONS / str(os.getuid()) / "bus"


def with_bus(prefix: tuple[str, ...], socket: Path) -> tuple[str, ...]:
    """The prefix, with `socket` in the place of the hidden bus of the session."""
    return (*prefix[:-1], "--ro-bind", str(socket), str(session_bus()), prefix[-1])


def state_problem() -> str:
    """Why the chat cannot keep its state where it is told to; empty when it can. Only the state folder itself is out of
    the reach of commands: through a link they could change your hooks, or read your keys."""
    if not without_state():
        return ""
    link = loose_link(named_state_dir()) or next((p for p in state_dir().rglob("*") if p.is_symlink()), None)
    return "" if link is None else (
        f"{link} is a link to {link.resolve()}, and a command of the assistant could change what is there. Put the "
        "real one in its place, or set XDG_STATE_HOME to a folder with no link on the way.")
