"""The chat screen: header, conversation, side panel, text field, popup and footer."""

from __future__ import annotations

import time
from functools import partial
from operator import itemgetter

from tuitela import (
    Autocomplete,
    Box,
    Clickable,
    Code,
    Col,
    Collapsible,
    Dock,
    Fit,
    Footer,
    Header,
    Layers,
    Markdown,
    Panel,
    Row,
    Spacer,
    Spinner,
    Text,
    Viewport,
    each,
    markup,
)
from tuitela.widget import Copies, Node

from .bar import add_button, field_buttons, under_field
from .bench.view import bench_view
from .board.view import artifact_view, board_view
from .chat_list import chat_list
from .commands import (
    edited,
    menu_items,
    menu_query,
    toggle_entry,
    toggle_raw,
)
from .config import (
    BOARD_KEY,
    BULLET,
    CONTINUE_KEY,
    COPY_ICON,
    DEBUG_KEY,
    FILES_KEY,
    FOCUS_KEY,
    HOME_KEY,
    ICON_ROOM,
    LOGO,
    MENU_ROWS,
    RAW_ICON,
    RESULT,
    THINK_PREVIEW,
)
from .debug import debug_pane
from .intro import intro_view
from .mentions import MENTIONED
from .queue import queue_rows
from .settings.view import settings_view
from .side.view import side_view
from .sidebar import sidebar
from .state import ARTIFACT, RUNNING, Chat, Entry, compact, counted
from .status import plan_box, status_row
from .tabs import tabs
from .talk import Talk
from .terminal import run_here, terminal_pane
from .tool_text import arguments, plain_args
from .turns import keep_going

FIELD_LINES = 8  # the message field grows up to these
NEW_LINE_HINT = "ask something…  (\\ enter: new line)"
FOOTER_KEYS = (("enter", "send"), ("ctrl+p", "commands"), ("@", "file"), ("?", "help"), ("ctrl+c", "quit"),
               ("/", "agent"), ("ctrl+t", "theme"), ("shift+tab", "mode"), ("f2", "settings"), ("ctrl+n", "new chat"),
               ("ctrl+g", "chats"), (HOME_KEY, "home"), (FILES_KEY, "files"), (BOARD_KEY, "whiteboard"),
               ("f3", "terminal"), (FOCUS_KEY, "focus"), (DEBUG_KEY, "debug"), ("ctrl+b", "panel"),
               ("pgup/pgdn", "scroll"))  # esc: the line of a running answer shows it
ALL_FROM = 130  # columns from which the list of chats fits beside the conversation and the side panel
BESIDE_FROM = 110  # columns from which the files fit beside the conversation; under it they take its place
FOCUS_WIDTH = 100  # columns of the conversation in focus mode, in the middle of a wider terminal
TALK_SHARE, BENCH_SHARE = 2, 3  # how the conversation and the files share the width
WIDE_FROM = 90  # columns (inside the margins) from which the header tells more and the side panel shows
HIDDEN_BY = {"thinking": "thinking", "tool": "tools", "read": "tools"}  # message role: the preference that hides it
HOME_WELCOME = "This chat is always here, apart from your projects. Ask it to hand a task to one of them."
SCROLL_BAR = 1  # column the conversation keeps for it: what is under the messages ends where they do
STEPS = ("thinking", "tool", "read")  # agent steps: in compact mode they have no blank line between them


def welcome(m: Chat):
    with Row(), Panel(border_style="$secondary", padding=(0, 1), grow=1):
        yield markup(f"[bold $secondary]{LOGO}[/] Welcome to [bold]tuitela chat[/]!")
        with Box(padding=(1, 0, 0, 2)), Col():
            yield markup("ctrl+p [$muted]every option ·[/] / [$muted]chat and agent ·[/] ? [$muted]help")
            yield Text(HOME_WELCOME if m.home else f"folder: {m.root}", style="$muted")
            if not m.ready:
                yield Text(m.lack(m.model), style="$warning")


def thinking_view(e: Entry, i: int, live: bool):
    """While thinking: the last lines. Afterwards: collapsed; a click (or ctrl+o for the latest) opens it."""
    lines = e.text.strip().split("\n")
    if live:
        body = Text("\n".join(lines[-THINK_PREVIEW:]), style="italic $muted")
        return Collapsible(Text("Thinking…", style="italic $muted"), body, open=True)
    summary = f"{counted(len(lines), 'line')} · click to view"
    return Collapsible(Text("Thinking", style="italic $muted"), Text(e.text.strip(), style="italic $muted"),
                       open=e.open, summary=summary, on_toggle=toggle_entry, value=i, focusable=False,
                       id=("entry", i))


def user_view(e: Entry):
    parts, pos = [("> ", "$muted")], 0
    for mt in MENTIONED.finditer(e.text):
        parts += [e.text[pos : mt.start()], (mt.group(0), "$secondary")]
        pos = mt.end()
    return Box(Text(*parts, e.text[pos:]), style="on $surface", padding=(0, 1))


def bullet(color: str, i: int):
    """The bullet of a message; clicking it shows the content as received (the "raw" link says so)."""
    return Col(Clickable(Text(f"{BULLET} ", style=color), on_click=toggle_raw, value=i))  # one row tall


def icon(symbol: str, tip: str, *, on: bool = False, **click):
    """A one-character button: muted, lit while active; the App lights it under the mouse and shows `tip`.
    `click`: what a `Clickable` takes (on_click, value, key)."""
    button = Clickable(Text(symbol, style="bold $primary" if on else "$muted", wrap=False), tip=tip, **click)
    return Col(button)  # one row tall: in a row it would stretch, and the whole side of the answer would be the button


def raw_icon(e: Entry, i: int, tip: str = "click to view raw (ctrl+r)"):
    """Next to the bullet: switches between the formatted answer and the content as received."""
    tip = "click to view the formatted answer" if e.raw else tip
    return icon(RAW_ICON, tip, on=e.raw, on_click=toggle_raw, value=i, key=("raw", i))


def raw_box(text: str):
    """Content exactly as received: no markdown, numbered lines."""
    title = Text(f"raw · {len(text):,} chars", style="$muted")
    return Box(Col(title, Code(text, None, line_numbers=True)), style="on $surface", padding=(0, 1), grow=1)


def full_call(e: Entry) -> str:
    """A tool call as it was: every argument whole, then the result."""
    args = e.detail.split("\n")[0]
    given = arguments(args)
    lines = [args] if given is None else [f"{name}: {value}" for name, value in given.items()]
    return "\n".join([*lines, "", e.received] if e.received else lines)


def tool_view(e: Entry, i: int):
    with Row():
        yield bullet("$success", i)
        if e.received:
            yield raw_icon(e, i, "click to view the full call and result")
            yield Text(" ")
        yield Text((e.text, "bold"), (f"({plain_args(e.detail.split(chr(10))[0])})", "$muted"))
    if e.raw:
        with Row():
            yield Text("  ")
            yield raw_box(full_call(e))
        return
    for result in e.detail.split("\n")[1:]:
        if result:
            yield Text((f"  {RESULT} ", "$muted"), (result, "$muted"))


def entry_view(e: Entry, i: int = 0, live: bool = False, markdown: bool = True):
    match e.role:
        case "user":
            return user_view(e)
        case "thinking":
            return thinking_view(e, i, live)
        case "read":
            return Text((f"{BULLET} ", "$success"), ("Read ", "bold"), (e.text, "$secondary"),
                        (f"  ({e.detail})", "$muted"))
        case "assistant":
            content = raw_box(e.text) if e.raw else body(e.text, markdown, run=not live)
            if live:
                return Row(bullet("$fg", i), content)
            copied = Copies(e.text, "answer copied to the clipboard", "click to copy this answer")
            copy_icon = Col(Text(COPY_ICON, style="$muted", id=copied, wrap=False))  # the App copies on a click
            answer = Row(bullet("$fg", i), raw_icon(e, i), Text(" "), content, Text(" "), copy_icon, Text(ICON_ROOM))
            return Col(answer, Text(f"    {e.foot}", style="$muted", wrap=False)) if e.foot else answer
        case "peer":
            return Box(Col(Text(("from ", "$muted"), (e.detail, "$secondary")), body(e.text, markdown)),
                       style="on $surface", padding=(0, 1))
        case "info":
            return Row(Text(f"  {RESULT} ", style="$muted"), body(e.text, markdown))
        case "tool":
            return tool_view(e, i)
        case role if role == ARTIFACT:
            return artifact_view(e, i)
        case _:
            return Text((f"{BULLET} ", "$error"), (e.text, "$error"))


def body(text: str, markdown: bool, run: bool = False):
    """`run`: the blocks of commands have a button that runs them in your terminal."""
    return Markdown(text, copy=True, on_run=run_here if run else None, grow=1) if markdown else Text(text, grow=1)


def header(m: Chat, wide: bool):
    """The rows around the field have what is in effect."""
    return Header(f"{LOGO} tuitela chat", m.base.name, busy=m.busy, clock=True if wide else "%H:%M")


def status(m: Chat):
    secs = time.monotonic() - m.started  # the spinner draws again on its own, so the seconds go on
    with Row():
        yield Spinner()
        yield Text(f" {'Waiting for you…' if m.asks else 'Thinking…'} ", style="$secondary")
        beside = f"{counted(len(m.running_tasks), 'task')} running (/tasks) · " if m.running_tasks else ""
        yield Text(f"({secs:.0f}s · {beside}esc to stop)", style="$muted")


def prompt_field(m: Chat):
    """The text field. While typing "/" or "@", the suggestions float next to it (the lib's Autocomplete)."""
    items = menu_items(m)
    rows = [(i.label, i.help) for i in items]
    return Autocomplete(m.draft, suggestions=rows, index=min(m.menu, max(0, len(rows) - 1)), query=menu_query(m),
                        placeholder=NEW_LINE_HINT, lines=FIELD_LINES, on_change=edited, keeps=("tab",),
                        max_rows=MENU_ROWS, columns=True, id="menu", grow=1)


def aside_view(m: Chat):
    """The chat of a sub-agent: the same messages, in a window over the conversation."""
    said = messages(m, m.agent.entries, m.agent.state == RUNNING, key=aside_slot)
    wrote = sum(e.role == "user" for e in m.agent.entries)  # what you send takes you back to the end
    return side_view(m, Viewport(Col(*said), anchor="bottom", selectable=True, grow=1,
                                 key=("aside", m.agent.id, wrote)))


def aside_slot(shown: tuple):
    """Apart from the places of the conversation, drawn in the same frame."""
    return "aside", shown[0]


def log(m: Chat):
    """The welcome card, until the first message; then the messages."""
    if not m.entries:
        yield from welcome(m)
    yield from messages(m, m.entries, m.busy)


def messages(m: Chat, entries: tuple[Entry, ...], busy: bool, key=itemgetter(0)):
    """Each with a blank line before it. In compact mode only the agent steps (thinking, tools, files read) stay
    together; prompts and answers remain apart. `each` builds a message again only when it changed, so a long
    conversation costs little per frame."""
    last = len(entries) - 1
    shown: list = []
    before = None
    for i, e in enumerate(entries):
        if not getattr(m.prefs, HIDDEN_BY.get(e.role, ""), True):
            continue
        glued = m.prefs.compact and before in STEPS and e.role in STEPS
        shown.append((i, e, busy and i == last, not glued))
        before = e.role
    return each(shown, message, m.prefs.markdown, key=key)


def message(shown: tuple[int, Entry, bool, bool], markdown: bool):
    """One message: (index, entry, live, blank line before it)."""
    i, e, live, gap = shown
    node = entry_view(e, i, live, markdown)
    return Col(Text(""), node) if gap else node


def view(m: Chat):
    if m.playing_intro:
        yield from intro_view()
        return
    if m.configuring:
        yield Layers(chat_view(m), settings_view(m), grow=1)
    elif m.beside:
        yield Layers(chat_view(m), aside_view(m), grow=1)
    else:
        yield from chat_view(m)


def chat_view(m: Chat):
    talk = Talk(log(m), m.scroll, anchor="bottom", selectable=True, grow=TALK_SHARE)
    with Box(padding=(1, 2), grow=1):
        if m.focused:
            yield Fit({0: partial(focus, m, talk), FOCUS_WIDTH: partial(focus, m, talk, True)})
        else:
            yield Fit({0: partial(screen, m, talk), WIDE_FROM: partial(screen, m, talk, wide=True),
                       BESIDE_FROM: partial(screen, m, talk, wide=True, beside=True),
                       ALL_FROM: partial(screen, m, talk, wide=True, beside=True, chats=m.prefs.chats)})


def focus(m: Chat, talk: Node, room: bool = False):
    """Focus mode: the conversation and the field, in a column that is easy to read. The permissions stay in sight."""
    note = f"{m.acting_mode} · {FOCUS_KEY} ends focus"
    if m.split or not room:
        with Col(gap=1, grow=1):
            yield from middle(m, talk, beside=room, note=note)
        return
    with Row(grow=1):
        yield Spacer()
        with Col(gap=1, width=FOCUS_WIDTH):
            yield from middle(m, talk, note=note)
        yield Spacer()


def screen(m: Chat, talk: Node, *, wide: bool = False, beside: bool = False, chats: bool = False):
    """The conversation, with the side panel when it is on and the terminal is wide enough for it. Without the
    panel, which has the tokens, the footer shows them. The files and the whiteboard take the room of the panel and of
    the list."""
    side = wide and m.prefs.sidebar and not m.split
    chats = chats and not m.split
    i, o = m.tokens
    footer = Footer(FOOTER_KEYS, f"↑ {compact(i)} ↓ {compact(o)}" if (i or o) and not side else None)
    top = header(m, wide) if m.prefs.header else None
    with Dock(top=top, left=chat_list(m) if chats else None, right=sidebar(m) if side else None,
              bottom=footer, gap=1, grow=1), Col(gap=1):
        yield from middle(m, talk, beside=beside)


def middle(m: Chat, talk: Node, *, beside: bool = False, note: str = ""):
    """What is said, the files or the whiteboard when they are open, the field, and under it the terminal or the
    debug pane. With `note` (focus mode) the tabs and the rows around the field stay out."""
    if not note:
        yield tabs(m)
    pane = bench_view(m) if m.bench_shown else board_view(m)
    if not m.split:
        yield talk
    elif beside:
        yield Row(talk, Col(*pane, grow=BENCH_SHARE), gap=2, grow=1)
    else:
        yield Col(*pane, grow=1)
    if m.busy:
        yield from status(m)
        yield from plan_box(m)
    elif m.limited:
        label = Text(f"▶ Continue ({CONTINUE_KEY}): the whole limit again (stopped before the end)", style="$warning")
        yield Clickable(label, on_click=keep_going)
    with Box(padding=(0, 0 if m.split else SCROLL_BAR, 0, 0)), Col(gap=1):
        field = Panel(Row(add_button(), prompt_field(m), *field_buttons(m)), subtitle=note, border_style="$border",
                      padding=(0, 1))
        if m.queued:
            yield from queue_rows(m)
        yield field if note else Col(status_row(m), field, under_field(m))
        if m.term_open and m.term is not None:
            yield from terminal_pane(m)
        elif m.debugging:
            yield from debug_pane(m)
