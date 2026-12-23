"""The list of open conversations, by project, each with the state of its agent."""

from __future__ import annotations

from operator import attrgetter

from tuitela import Box, Clickable, Col, Row, Spinner, Text, Viewport

from .chats import cmd_new, open_chat
from .state import FAILED, IDLE, NEEDS_INPUT, REVIEW, WORKING, Chat, Talk

LIST_WIDTH = 30
PAD = (0, 1)  # on each row and not on the panel, so the color of the current chat reaches past its text
ICONS = {IDLE: "○", NEEDS_INPUT: "?", REVIEW: "✓", FAILED: "×"}  # a working one has a spinner
COLORS = {WORKING: "$secondary", IDLE: "$muted", NEEDS_INPUT: "$warning", REVIEW: "$success", FAILED: "$error"}


def chat_row(t: Talk, current: bool):
    color = COLORS[t.status]
    icon = Spinner() if t.status == WORKING else Text(ICONS[t.status], style=color, wrap=False)
    name = Text(t.name, style="bold $fg" if current else "$fg", wrap=False, grow=1)
    row = Col(Row(icon, Text(" "), name), Text(f"  {t.status}", style=color, wrap=False))
    return Clickable(Box(row, style="on $bg" if current else None, padding=PAD), on_click=open_chat, value=t.number,
                     key=("chat", t.number))


def chat_list(m: Chat):
    """The chat that is always there, then the projects in the order they were opened, with their conversations."""
    with Box(style="on $surface", padding=(1, 1), width=LIST_WIDTH, grow=1), Col(gap=1):
        with Box(padding=PAD), Row():
            yield Text("Chats", style="bold", grow=1)
            yield Clickable(Text("+ new", style="$muted", wrap=False), on_click=cmd_new, key="new-chat",
                            tip="new chat in this project (ctrl+n)")
        talks = tuple(t for t in m.talks if not t.home)
        home = [chat_row(t, t.number == m.number) for t in m.talks if t.home]
        groups = [Col(Box(Text(root.name or str(root), style="$muted", wrap=False), padding=PAD),
                      *(chat_row(t, t.number == m.number) for t in talks if t.root == root))
                  for root in dict.fromkeys(map(attrgetter("root"), talks))]
        yield Viewport(Col(*home, *groups, gap=1), grow=1)
