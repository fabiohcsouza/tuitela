"""The window with the chat of a sub-agent."""

from __future__ import annotations

from tuitela import Clickable, Input, Modal, Panel, Row, Spacer, Spinner, Text
from tuitela.widget import Node

from ..crew import short_model
from ..state import RUNNING, Chat
from ..tasks import ICONS, seconds, stop_task
from .update import close_side, write

WIDTH = 110
TALL = 200  # rows: more than a terminal has, so it takes them all
KEYS = "enter sends · esc back · pgup/pgdn scroll · ctrl+o thinking"


def side_view(m: Chat, talk: Node) -> Node:
    """What it said, how it goes, and the field to write to it. `talk` comes from view.py, as in the conversation."""
    task = m.agent
    title = " · ".join(part for part in (task.name, short_model(task.model) if task.model else "") if part)
    field = Input(m.aside.draft, placeholder=f"write to {task.name}…", on_submit=write, grow=1)
    return Modal(talk, Text(""), how_it_goes(m), Panel(field, border_style="$border", padding=(0, 1)),
                 title=title, subtitle=KEYS, width=WIDTH, height=TALL, shadow=False)


def how_it_goes(m: Chat):
    task = m.agent
    icon, color = ICONS.get(task.state, ("", ""))
    working = task.state == RUNNING
    with Row():
        yield Spinner() if working else Text(icon, style=color, wrap=False)
        yield Text(f" {'Waiting for you…' if working and m.asks else task.state} · {seconds(task)} · {m.mode}",
                   style="$muted", wrap=False)
        yield Spacer()
        if working:
            yield Clickable(Text("■ stop", style="$error", wrap=False), on_click=stop_task, value=task.id,
                            key="stop-agent", tip="stop it (ctrl+c)")
        yield Text("  ")
        yield Clickable(Text("× close", style="$muted", wrap=False), on_click=close_side, key="close-agent")
