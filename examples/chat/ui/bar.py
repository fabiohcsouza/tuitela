"""What is around the text field: + at its left, voice and stop at its right, and the row under it, with where the agent
works on one side and what answers on the other. Each part opens a menu by itself."""

from __future__ import annotations

import os

from tuitela import Clickable, Fit, MenuItem, Row, Text, fx

from ..agent.config import EFFORTS, TERMINAL, WEB
from .chats import cmd_project
from .crew import short_model
from .palette import run_option
from .settings.page import TOOLS, open_settings
from .state import Chat
from .tools import on_here, switch_tool
from .voice import can_speak, cmd_voice

PLACE = "Remote" if os.environ.get("SSH_CONNECTION") else "Local"
ROOMY_FROM = 84  # columns from which the row tells everything
FILE, COMMAND, MORE_TOOLS, SPEAK = "Mention a file", "Run a command", "Add tools…", "Speak"
WEB_SEARCH = "Web search"
SEE_TERMINAL = "Read the terminal"
OPENS = " ▾"


def part(text, key: str, tip: str, on_click, **more):
    """One part of the row: a click on it leaves the keys in the field."""
    label = text if isinstance(text, Text) else Text(text, style="$muted", wrap=False)
    return Clickable(label, on_click=on_click, key=key, tip=tip, **more)


# ---------------------------------------------------------------- in the field


def open_add(m: Chat):
    items = [MenuItem(FILE, "@"), MenuItem(COMMAND, "/", disabled=bool(m.draft.value)),
             MenuItem(MORE_TOOLS, "alt+s")]
    return m, fx.menu([*items, *([MenuItem(SPEAK, "alt+r")] if can_speak(m) else [])], on_pick=added, by="add")


def added(m: Chat, label: str):
    if label == MORE_TOOLS:
        return open_settings(m, section=TOOLS)
    if label == SPEAK:
        return cmd_voice(m)
    before = m.draft.value
    gap = " " if before and not before[-1].isspace() else ""
    text = f"{before}{gap}@" if label == FILE else "/"
    return m.set(draft=m.draft.set_text(text), menu=0), fx.focus("draft")


def add_button():
    return part(Text("+ ", style="bold $primary", wrap=False), "add", "a file, a command or a tool", open_add)


def stop(m: Chat):
    return run_option(m, "stop")


def field_buttons(m: Chat):
    if m.voice is not None:
        yield part(Text(" ● stop recording", style="$error", wrap=False), "voice", "write it down (alt+r)", cmd_voice)
    elif m.hearing:
        yield Text(" listening…", style="$muted", wrap=False)
    elif can_speak(m):
        yield part(" mic", "voice", "speak instead of typing (alt+r)", cmd_voice)
    if m.busy:
        yield part(Text(" ■ stop", style="$error", wrap=False), "stop", "stop the answer (esc)", stop)


# ---------------------------------------------------------------- under the field


def open_tools(m: Chat):
    """Each one goes on or off for this conversation, and the menu stays open."""
    items = [MenuItem(WEB_SEARCH, checked=WEB not in m.off),
             MenuItem(SEE_TERMINAL, checked=TERMINAL not in m.off),
             *(MenuItem(s.name, checked=s.name not in m.off) for s in on_here(m))]
    return m, fx.menu([*items, None, MenuItem(MORE_TOOLS, "alt+s")], on_pick=tool_picked, by="tools")


def tool_picked(m: Chat, label: str):
    if label == MORE_TOOLS:
        return open_settings(m, section=TOOLS)
    return switch_tool(m, name={WEB_SEARCH: WEB, SEE_TERMINAL: TERMINAL}.get(label, label))


def open_model(m: Chat):
    return run_option(m, "model")


def open_thinking(m: Chat):
    return m, fx.menu([MenuItem(name, about) for name, about in EFFORTS], on_pick=thinking_picked, by="thinking",
                      current=m.effort)


def thinking_picked(m: Chat, effort: str) -> Chat:
    return m.set(effort=effort)


def under_field(m: Chat):
    return Fit({0: Row(*row(m, roomy=False)), ROOMY_FROM: Row(*row(m, roomy=True))})


def row(m: Chat, *, roomy: bool):
    """While the agent answers, what would change its turn does not open."""
    yield part(m.root.name or str(m.root), "folder", "open another project (alt+p)", cmd_project)
    where = [PLACE] * roomy + [m.branch] * bool(m.branch and not m.home)
    yield Text("".join(f" · {text}" for text in where), style="$muted", wrap=False, grow=1)
    names = [WEB, TERMINAL, *(s.name for s in on_here(m))]
    count = sum(name not in m.off for name in names)
    yield part(f" tools {count}{OPENS}", "tools", "what it can use here", open_tools if m.idle else None)
    model = Text((f"  {short_model(m.model_name)}", "$fg"), (OPENS, "$muted"), wrap=False)
    yield part(model, "model", "the model of this chat (alt+m)", open_model if m.idle else None)
    label = f"  thinking {m.effort}{OPENS}" if roomy else f"  {m.effort}{OPENS}"
    yield part(label, "thinking", "how much it thinks", open_thinking if m.idle else None)
    if roomy and m.known.window:
        yield Text(f"  {m.context / m.known.window:.0%} used", style="$muted", wrap=False)
