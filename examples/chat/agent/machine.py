"""How busy this computer is, and the servers that run in the folder of a project: read from /proc, so elsewhere
there is less to tell, never an error."""

from __future__ import annotations

import os
import signal
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from monitor.probe import PROC, Memory, Mount, load_average, read_cpu, read_memory, root_mount, safe

TABLES = ("tcp", "tcp6")
LISTEN = "0A"  # the state of a socket that waits for connections, in /proc/net/tcp
LOCAL, STATE, INODE = 1, 3, 9  # columns there
AFTER_NAME = 2  # /proc/<pid>/stat: what follows "(name)" starts at the state
BORN = 19  # position of the start time there


@dataclass(frozen=True)
class Listening:
    """A program of yours that waits for connections. With `born`, a number the system gave again is another program."""

    pid: int
    born: str
    name: str
    port: int


@dataclass(frozen=True)
class Machine:
    cpu: tuple[int, int] = (0, 0)  # (busy, total) since the start of the system
    load: float = 0.0
    memory: Memory = Memory()
    disk: tuple[Mount, ...] = ()
    root: Path | None = None  # the project of `servers`
    servers: tuple[Listening, ...] = ()


@dataclass(frozen=True)
class ServerStopped:
    name: str
    error: str = ""


def _ports() -> dict[str, int]:
    """The sockets that wait for connections: the link a program holds -> its port."""
    found = {}
    for table in TABLES:
        for line in safe((PROC / "net" / table).read_text, "").splitlines()[1:]:
            words = line.split()
            if words[STATE] == LISTEN:
                found[f"socket:[{words[INODE]}]"] = int(words[LOCAL].rpartition(":")[2], 16)
    return found


def _known(pid: int) -> tuple[str, str]:
    """(name, start time) of a program."""
    stat = (PROC / str(pid) / "stat").read_text()
    name = stat[stat.index("(") + 1 : stat.rindex(")")]
    return name, stat[stat.rindex(")") + AFTER_NAME :].split()[BORN]


def _links(entry: Path) -> set[str]:
    return {safe(partial(os.readlink, fd), "") for fd in (entry / "fd").iterdir()}


def listening(root: Path) -> tuple[Listening, ...]:
    """The servers in the folder of a project, whoever started them: the agent, or you in a terminal."""
    ports = _ports()
    found: dict[int, Listening] = {}
    if not ports:
        return ()
    for pid in sorted(int(name) for name in os.listdir(PROC) if name.isdigit()):
        entry = PROC / str(pid)
        folder = safe(partial(os.readlink, entry / "cwd"), "")  # empty for the programs of other users
        if not folder or pid == os.getpid() or not Path(folder).is_relative_to(root):
            continue
        for link in safe(partial(_links, entry), set()) & ports.keys():
            name, born = safe(partial(_known, pid), ("", ""))
            if born:  # the workers of a server hold its socket too: the first one is the server
                found.setdefault(ports[link], Listening(pid, born, name, ports[link]))
    return tuple(found.values())


def look_at_machine(root: Path | None):
    """Cmd: read it all. Without `root`, no servers."""

    def run() -> Machine:
        servers = safe(partial(listening, root.resolve()), ()) if root else ()
        return Machine(safe(read_cpu, ((0, 0), ()))[0], safe(load_average, (0.0, 0.0, 0.0))[0],
                       safe(read_memory, Memory()), safe(root_mount, ()), root, servers)

    return run


def stop_server(server: Listening):
    """Cmd: ask it to end, as `kill` does, if it is still the same program."""

    def run() -> ServerStopped:
        try:
            if _known(server.pid)[1] == server.born:
                os.kill(server.pid, signal.SIGTERM)
        except FileNotFoundError:  # it ended meanwhile
            pass
        except OSError as e:
            return ServerStopped(server.name, f"{type(e).__name__}: {e}")
        return ServerStopped(server.name)

    return run
