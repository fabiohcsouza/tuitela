"""The open conversations as tabs over the one on the screen: a click goes to one, × closes it, + opens another."""

from __future__ import annotations

from tuitela import Clickable, Tabs, Text

from .chat_list import ICONS
from .chats import close_tab, cmd_new, open_chat
from .state import WORKING, Chat, Talk

NAME_ROOM = 18  # columns of a name


def label(t: Talk) -> str:
    name = t.name if len(t.name) <= NAME_ROOM else f"{t.name[:NAME_ROOM - 1]}…"
    return f"{'●' if t.status == WORKING else ICONS[t.status]} {name}"


def go(m: Chat, i: int):
    return open_chat(m, m.talks[i].number)


def tabs(m: Chat):
    new = Clickable(Text("+", style="$muted"), on_click=cmd_new, key="new-tab", tip="new chat (ctrl+n)")
    numbers = [t.number for t in m.talks]
    return Tabs(tuple(map(label, m.talks)), numbers.index(m.number), on_change=go, on_close=close_tab, look="pill",
                trailing=new, key="tabs", focusable=False)
