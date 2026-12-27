"""ctrl+p: every option of the chat in one list, by subject, with its key. Type to filter, enter runs it."""

from __future__ import annotations

from dataclasses import dataclass

from tuitela import ListGroup, fx

from .archive import cmd_archive, cmd_archived
from .commands import ANYTIME, BY_NAME, cmd_exit, cmd_help, pick_option
from .config import BOARD_KEY, DEBUG_KEY, FILES_KEY, FOCUS_KEY, SIDE_CHAT_KEY, TERMINAL_KEY
from .settings.rows import cmd_theme
from .state import Chat

NAME_WIDTH = 14  # column of the names, so what each one does lines up
WHILE_BUSY = frozenset(name for name, _ in ANYTIME)
STOP = ("stop", "stop the answer", "esc")


# no key, or one that does something else while you type or the agent answers, or that is of the App
DIRECT = {"help": cmd_help, "exit": cmd_exit, "theme": cmd_theme, "archive": cmd_archive, "bring back": cmd_archived}

# subject: (name, what it does, key). A name that is not a / command is run by its key.
OPTIONS = (
    ("Configuration", (
        ("connect", "add providers and API keys", "alt+c"),
        ("instructions", "yours, and your rules", "alt+i"),
        ("env", "tokens and settings", "alt+v"),
        ("mcp", "servers with more tools", "alt+s"),
        ("hooks", "Python around its tools", "alt+h"),
        ("settings", "everything there is to configure", "f2"),
        ("theme", "switch the theme", "ctrl+t"),
        ("look", "borders, tabs, fields, spinner", "alt+l"),
    )),
    ("Agent", (
        ("model", "switch the model", "alt+m"),
        ("agents", "change them, or add one", ""),
        ("skills", "how to do things", ""),
        ("prompts", "what the agents are told", ""),
        ("memory", "what it remembers", "alt+n"),
        ("permissions", "when it asks first", "shift+tab"),
        ("thinking", "how much it thinks", ""),
        ("goals", "let it go on by itself", ""),
        ("loop", "run a prompt again and again", ""),
        ("plan", "the steps it wrote", ""),
        ("bg", "run a task in the background", ""),
        ("changes", "the files it changed", ""),
        ("tidy", "look after its memory", ""),
    )),
    ("Conversation", (
        ("new", "start another one", "ctrl+n"),
        ("home", "always here, does and hands out", "alt+a"),
        ("side chat", "ask while the assistant works", SIDE_CHAT_KEY),
        ("chats", "go to an open one", "ctrl+g"),
        ("previous", "go to the one above", "alt+up"),
        ("next", "go to the one below", "alt+down"),
        ("resume", "bring back a saved one", ""),
        ("rename", "give it a name", ""),
        ("compact", "summarize it to free context", ""),
        ("clear", "delete its messages", "ctrl+l"),
        ("close", "take it off the list", ""),
        ("project", "open another folder", "alt+p"),
        ("archive", "put chats or projects away", ""),
        ("bring back", "what you archived", ""),
        ("usage", "tokens and cost, by day and more", ""),
        ("pasted", "what is behind a marker", "alt+o"),
    )),
    ("View", (
        ("files", "the files of the project", FILES_KEY),
        ("edit", "open a file in the editor", "alt+e"),
        ("whiteboard", "what the assistant drew and wrote", BOARD_KEY),
        ("tasks", "what runs, and what finished", ""),
        ("terminal", "a pane with your shell", TERMINAL_KEY),
        ("debug", "each step of the agents", DEBUG_KEY),
        ("focus", "only the conversation", FOCUS_KEY),
        ("panel", "the side panel", "ctrl+b"),
        ("list", "the list of chats", "f4"),
        ("speak", "record, then write it down", "alt+r"),
        ("last thinking", "open or close it", "ctrl+o"),
        ("last answer", "as received, or formatted", "ctrl+r"),
    )),
    ("Chat", (
        ("help", "commands and shortcuts", "?"),
        ("exit", "quit the chat", "ctrl+c"),
    )),
)
KEYS = {name: key for _, options in OPTIONS for name, _, key in (*options, STOP) if key and name not in BY_NAME}


@dataclass(frozen=True)
class Chosen:
    """An option that a key runs. As a `Key` it would go to what has the focus: ctrl+r in the editor redoes an edit."""

    key: str


def row(name: str, about: str, key: str) -> tuple[str, str, str]:
    return f"{name:<{NAME_WIDTH}}{about}", name, key


def open_palette(m: Chat):
    """The options that work now: while the agent answers, stopping it comes first and the ones that would change its
    turn are left out."""
    items: list = [row(*STOP)] if m.busy else []
    for subject, options in OPTIONS:
        shown = [o for o in options if not m.busy or o[0] in WHILE_BUSY or o[0] in KEYS or o[0] in DIRECT]
        items += [ListGroup(subject), *(row(*o) for o in shown)]
    return m, fx.find(items, title="Commands", on_pick=run_option)


def run_option(m: Chat, name: str):
    """What was typed in the prompt stays there, unlike with a /command."""
    if name in DIRECT:
        return DIRECT[name](m)
    if name in KEYS:
        return m, fx.send(Chosen(KEYS[name]))
    command = BY_NAME[name]
    if not m.idle and not command.anytime:  # an answer began with the list open
        return m, fx.toast(f"{name} waits for the answer to end (esc stops it)", "warning")
    if command.options is not None:
        return m, pick_option(m, command)
    return command.run(m, "")
