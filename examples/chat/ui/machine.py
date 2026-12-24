"""The computer in the side panel: how busy it is, and the servers of the project, each with a button that stops it."""

from __future__ import annotations

from functools import partial

from monitor.state import usage

from tuitela import Clickable, Progress, Row, Text, fx

from ..agent.machine import Listening, Machine, ServerStopped, look_at_machine, stop_server
from .state import Chat

LOOK_EVERY = 3.0  # seconds
GB = 1024**3
LABEL_WIDTH = 7
BUSY, FULL = 0.7, 0.9  # shares from which a bar warns


def look_again(m: Chat):
    return m, look_at_machine(None if m.home else m.root)


def looked(m: Chat, msg: Machine) -> Chat:
    before = m.machine.cpu if m.machine else (0, 0)
    return m.set(machine=msg, cpu=usage(msg.cpu, before))


def bar(label: str, share: float, value: str):
    color = "$error" if share >= FULL else "$warning" if share >= BUSY else "$success"
    return Row(Text(label.ljust(LABEL_WIDTH), style="$muted", wrap=False), Progress(share, style=color, grow=1),
               Text(f" {value}", wrap=False))


def machine_rows(m: Chat) -> list:
    """What this system does not tell stays out."""
    now, rows = m.machine, []
    if now is None:
        return rows
    if now.cpu[1]:
        rows.append(bar("CPU", m.cpu, f"{m.cpu:.0%} load {now.load:.1f}"))
    if now.memory.total:
        share = now.memory.used / now.memory.total
        rows.append(bar("Memory", share, f"{now.memory.used / GB:.1f}/{now.memory.total / GB:.0f} GB"))
    rows += [bar("Disk", d.used / d.total, f"{(d.total - d.used) / GB:.0f} GB free") for d in now.disk]
    return rows


def servers_here(m: Chat) -> tuple[Listening, ...]:
    """Empty while what was read is of another project."""
    return m.machine.servers if m.machine and m.machine.root == m.root and not m.home else ()


def server_row(server: Listening):
    stop = Clickable(Text(" ■", style="$error", wrap=False), on_click=ask_to_stop, value=server,
                     key=("stop server", server.port), tip="stop it")
    return Row(Text("● ", style="$success", wrap=False), Text(server.name, wrap=False, grow=1),
               Text(f" localhost:{server.port}", style="$muted", wrap=False), stop)


def ask_to_stop(m: Chat, server: Listening):
    """It may be one you started yourself, in a terminal."""
    return m, fx.confirm(f"Stop {server.name} (process {server.pid}), on port {server.port}?", title="Stop the server",
                         yes="Stop", danger=True, on_yes=partial(stop_it, server=server))


def stop_it(m: Chat, *, server: Listening):
    return m, stop_server(server)


def server_stopped(m: Chat, msg: ServerStopped):
    if msg.error:
        return m, fx.toast(f"could not stop {msg.name}: {msg.error}", "error")
    return look_again(m)
