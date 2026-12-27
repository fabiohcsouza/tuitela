"""The window with the chat of a sub-agent."""

from __future__ import annotations

from tuitela import Clickable, Modal, Panel, Row, Spacer, Spinner, Text
from tuitela.widget import Node

from ..crew import short_model
from ..jobs import to_chat
from ..pasted import SideField
from ..state import RUNNING, Chat
from ..tasks import ICONS, seconds, stop_task
from .update import close_side, write

WIDTH = 110
TALL = 200  # rows: more than a terminal has, so it takes them all
KEYS = "enter sends · esc back · pgup/pgdn scroll · ctrl+o thinking"
SIDE_WIDTH = 72  # of the side chat, at the right: the conversation goes on in sight
SIDE_KEYS = "enter sends · esc back · ctrl+n new · pgup/pgdn scroll"


def side_view(m: Chat, talk: Node) -> Node:
    """What it said, how it goes, and the field to write to it. `talk` comes from view.py, as in the conversation."""
    task = m.agent
    title = " · ".join(part for part in (task.name, short_model(task.model) if task.model else "") if part)
    field = SideField(m.aside.draft, placeholder=f"write to {task.name}…", on_submit=write, grow=1)
    keys, width, edge = (SIDE_KEYS, SIDE_WIDTH, "right") if m.aside_mine else (KEYS, WIDTH, "center")
    return Modal(talk, Text(""), how_it_goes(m), Panel(field, border_style="$border", padding=(0, 1)),
                 title=title, subtitle=keys, width=width, height=TALL, side=edge, shadow=False)


def state_line(m: Chat) -> str:
    task = m.agent
    if m.aside_mine and not task.entries:
        return "knows this conversation · only reads"
    state = "Waiting for you…" if task.state == RUNNING and m.asks else task.state
    mode = task.gate.mode if task.background else "only reads" if m.aside_mine else m.mode
    return f"{state} · {seconds(task)} · {mode}"


def how_it_goes(m: Chat):
    task = m.agent
    icon, color = ICONS.get(task.state, ("", "")) if task.entries else ("○", "$muted")
    working = task.state == RUNNING
    with Row():
        yield Spinner() if working else Text(icon, style=color, wrap=False)
        yield Text(f" {state_line(m)}", style="$muted", wrap=False)
        yield Spacer()
        if working:
            yield Clickable(Text("■ stop", style="$error", wrap=False), on_click=stop_task, value=task.id,
                            key="stop-agent", tip="stop it (ctrl+c)")
        elif task.background:
            yield Clickable(Text("→ a chat of its own", style="$primary", wrap=False), on_click=to_chat, value=task.id,
                            key="to-chat", tip="go on with it as a chat")
        yield Text("  ")
        yield Clickable(Text("× close", style="$muted", wrap=False), on_click=close_side, key="close-agent")
