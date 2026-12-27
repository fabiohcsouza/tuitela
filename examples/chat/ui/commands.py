"""What the options do, the / commands, the / and @ popup, and the help, clear and quit dialogs."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from tuitela import (
    Change,
    Col,
    Key,
    ListState,
    Row,
    Text,
    Viewport,
    fuzzy_filter,
    fx,
    set_at,
)

from ..agent.build import resolve_model
from ..agent.config import EFFORTS, MODES
from ..agent.outbox import Outbox
from ..agent.providers import provider_of
from ..agent.store import list_sessions, load_session, save_prefs
from ..agent.stream import compact
from .bench.update import unsaved
from .changes import cmd_changes
from .chats import autosave, cmd_close, cmd_new, dropped, new_run, stop_asides
from .config import SIDE_CHAT_KEY
from .connect import use_model
from .goals import cmd_goals
from .jobs import cmd_bg
from .loop import cmd_loop
from .mentions import match_files, mention_at_cursor
from .mode import set_mode
from .plan import cmd_plan
from .report import answer_for
from .roles import FAST, role_model
from .running import cmd_tasks
from .settings.page import cmd_agents, cmd_memory, cmd_prompts, cmd_skills
from .state import RESUME, YOU_WROTE, Chat, Entry, counted
from .tasks import change_task
from .tidy import cmd_tidy
from .usage import cmd_usage

SHORTCUTS = (
    ("enter", "send the message"),
    ("esc", "stop the answer"),
    ("↑/↓", "previous prompts (empty field)"),
    ("pgup/pgdn", "scroll the conversation (or mouse wheel)"),
    ("/", "what acts on the conversation and the agent"),
    ("ctrl+p", "find any option, by subject and with its key"),
    ("alt+m", "switch the model"),
    ("alt+k", "continue a task that a limit stopped, with a whole new limit (set in settings, General)"),
    ("alt+c", "add a provider and its API key, or remove one"),
    ("alt+i", "write your own instructions for the agent"),
    ("alt+n", "what the agent remembers"),
    ("alt+p", "open another project"),
    ("alt+a", "the chat that is always there: does the small things, hands out the long ones"),
    (SIDE_CHAT_KEY, "the side chat: ask about the conversation while the assistant works (it hears nothing of it)"),
    ("alt+e", "open a file in the editor"),
    ("alt+v", "tokens and settings the agent can use, each with when to use it"),
    ("alt+s", "MCP servers: more tools, on or off for this project"),
    ("alt+h", "write Python that runs around the tools of the agent"),
    ("alt+r", "speak: it records, and again writes it in the field (needs OpenAI or Groq)"),
    ("alt+o", "see the text behind a pasted or quoted marker (also a click on it, in the field or in a message)"),
    ("@", "mention a file (sent with the message)"),
    ("ctrl+o", "open/close the latest thinking (click opens any)"),
    ("ctrl+r", "show the latest answer as received (click the bullet of any message)"),
    ("ctrl+n", "new chat (the others go on)"),
    ("ctrl+g", "find an open chat"),
    ("shift+enter", "new line in the message (also alt+enter, or \\ and then enter)"),
    ("alt+g", "send now what waits while the agent works (enter queues it)"),
    ("alt+↑/↓", "previous/next chat"),
    ("f2", "open settings (what is shown, permissions, thinking)"),
    ("shift+tab", "switch the permission mode"),
    ("ctrl+b", "show/hide the side panel"),
    ("f4", "show/hide the list of chats"),
    ("f3", "show/hide the terminal: your shell, where ▶ runs a command of an answer (f3 gives the keys back)"),
    ("f6", "show/hide the files of the project (enter edits one, :w saves it, :q closes it)"),
    ("f7", "focus mode: hide what surrounds the conversation"),
    ("f8", "show/hide the debug pane: each request, answer and tool of the agents"),
    ("f9", "show/hide the whiteboard: the charts, drawings and documents of this conversation"),
    ("e", "with a file marked in the files of the project: edit it here"),
    ("ctrl+t", "switch the theme"),
    ("alt+l", "the look: borders, tabs, fields, spinner, colors"),
    ("ctrl+l", "clear the conversation"),
    ("?", "open this help"),
    ("ctrl+c", "stop or quit (asks first)"),
)


MENU_KEYS = (("↑/↓", "move"), ("tab", "complete"), ("enter", "run"), ("esc", "close"))  # of on_menu_key


@dataclass(frozen=True)
class Command:
    name: str
    help: str
    run: Callable[[Chat, str], Any]
    options: Callable[[Chat], list[tuple[str, str]]] | None = None
    anytime: bool = False  # also while the agent answers


def _rows(title: str, pairs) -> list:
    width = max(len(k) for k, _ in pairs) + 5  # a long description wraps under itself, not under the key
    return [Text(title, style="bold"),
            *(Row(Text(f"  {k}", style="bold $primary", width=width), Text(d, style="$muted")) for k, d in pairs)]


def help_dialog():
    body = Col(*_rows("Commands", [(f"/{c.name}", c.help) for c in COMMANDS]), Text(""), *_rows("Shortcuts", SHORTCUTS))
    return fx.alert(Viewport(body, grow=1), title="Help", width=72)  # a short terminal scrolls it with the wheel


def edited(m: Chat, text: str):
    """Each edit of the prompt (typed by the field itself): the popup starts over; a "?" typed in the empty
    field opens the help instead."""
    if text == "?" and not m.busy:
        return m.set(draft=m.draft.clear()), help_dialog()
    return m.set(menu=0, hist_pos=-1)


def exit_question(m: Chat) -> str:
    """`App(confirm_quit=...)`: ctrl+c and exit ask first."""
    working = sum(t.busy or any(not one.background for one in t.turns_aside) for t in m.talks)
    if m.shelf is None:
        lost = (" 1 chat is still working: that answer is lost." if working == 1
                else f" {working} chats are still working: those answers are lost.")
    else:
        lost = (f" {counted(working, 'agent')} working: stopped now, "
                + ("to go on" if m.prefs.resume == RESUME else "kept") + " when you open the chat again.")
    left = sum(len(t.commands) for t in m.talks)
    stops = f" {counted(left, 'background command')} will be stopped." if left else ""
    behind = sum(len(t.jobs) for t in m.talks)
    stops += f" {counted(behind, 'background task')} will be stopped." if behind else ""
    loops = sum(t.loop is not None for t in m.talks)
    stops += f" {counted(loops, 'loop')} will end." if loops else ""
    changed = unsaved(m)
    loses = f" Unsaved changes in {', '.join(changed)} are lost." if changed else ""
    return f"Quit tuitela chat?{lost if working else ''}{stops}{loses} Conversations stay saved."


def cmd_clear(m: Chat, _arg: str):
    if not m.entries:
        return m
    stops = f" {counted(len(m.jobs), 'background task')} will be stopped." if m.jobs else ""
    return m, fx.confirm(f"Delete all messages and the history sent to the model?{stops}", title="Clear conversation",
                      yes="Clear", danger=True, on_yes=do_clear)


def do_clear(m: Chat):
    stop_asides(m)
    m = dropped(m)  # a loop or a message can begin a turn, and a task ask something, while the question is open
    m, told = answer_for(m, m, "The user cleared the chat.")
    # a background command goes on, so it stays in sight
    m = m.set(entries=(), history=(), tokens=(0, 0), context=0, cost=0.0, last_cost=0.0, worked=0.0, shares=(),
              scroll=0, title="", edits=(), failed=False, limited=False, unseen=False, tasks=m.commands,
              plan=(), trace=ListState(), **YOU_WROTE, quest=None, loop=None, handed=(), aside=None, artifact="",
              queued=(), outbox=Outbox(), reports=(), claims={})
    if told is not None:
        return m, told
    return (m, autosave(m)) if m.home else m  # home opens again with what its file has


MAX_TITLE = 60


def cmd_rename(m: Chat, arg: str = ""):
    """/rename name: name the conversation. Without a name, open a field to type one."""
    if not arg:
        return m, fx.prompt("Conversation name", title="Rename", text=m.name, on_submit=renamed)
    return m.set(title=" ".join(arg.split())[:MAX_TITLE])  # a paste can have line breaks


def renamed(m: Chat, name: str):
    """The name typed in the rename dialog; empty goes back to the first prompt."""
    m = cmd_rename(m, name) if name.strip() else m.set(title="")
    return m, autosave(m)


def cmd_compact(m: Chat, _arg: str = ""):
    """/compact: replace the history sent to the model by a summary written by the model."""
    if not m.history:
        return m.add(Entry("info", "nothing to compact yet"))
    by = role_model(m, FAST)
    if why := m.lack(by or m.model):
        return m.add(Entry("error", why))
    m = new_run(m).set(busy=True, failed=False, started=time.monotonic(), token=None, scroll=0,
                       edits=tuple(e.set(seen=True) for e in m.edits))
    return m, compact(resolve_model(by or m.model, m.providers), m.history, m.run, by)


def cmd_focus(m: Chat) -> Chat:
    """f7: hide what surrounds the conversation, or bring it back."""
    return m.set(focused=not m.focused)


def cmd_resume(m: Chat, _arg: str):
    sessions = list_sessions()  # reads only the conversations folder; fast enough for the update
    if not sessions:
        return m.add(Entry("info", "no saved conversations yet"))
    return m, fx.find([(name, name, title) for name, title in sessions], title="Resume conversation", on_pick=resume)


def resume(m: Chat, session: str):
    return m, load_session(session)


def cmd_model(m: Chat, arg: str):
    if not arg:
        return m.add(Entry("info", f"current model: `{m.model_name}`"))
    return use_model(m, arg)


PREFS = (  # (Prefs field, label, help)
    ("markdown", "Markdown", "format answers: headings, lists, tables and code"),
    ("thinking", "Show thinking", "show the model's thinking (collapsed, click to open)"),
    ("tools", "Show tools", "show tool calls and files read"),
    ("header", "Header", "folder, mode, thinking, model and tokens at the top"),
    ("chats", "Chat list", "open conversations and what each one is doing (f4)"),
    ("sidebar", "Side panel", "context, plan, changes, files, tools, instructions and memory (ctrl+b)"),
    ("intro", "Opening animation", "the pixel logo when the chat opens"),
    ("upkeep", "Look after the memory", "read ended conversations and propose changes to the notes (costs tokens)"),
    ("compact", "Compact", "group the agent steps (thinking, tools); the rest stays apart"),
)


def setting_changed(m: Chat, change: Change):
    """What the screen shows: a change applies at once and is saved."""
    prefs = m.prefs.set(**{change.key: change.value})
    return m.set(prefs=prefs), save_prefs(asdict(prefs))


def toggle_entry(m: Chat, i: int) -> Chat:
    """Open or close a thinking entry (a click on its header, ctrl+o for the latest)."""
    return change_entry(m, i, "open")


def toggle_raw(m: Chat, i: int) -> Chat:
    """Show an answer as received, or formatted again (a click on its bullet or ≡, ctrl+r for the latest)."""
    return change_entry(m, i, "raw")


def change_entry(m: Chat, i: int, what: str) -> Chat:
    """Turn a detail of a message on or off, in the chat of a sub-agent while it is open."""
    entries = m.entries if m.agent is None else m.agent.entries
    entries = set_at(entries, i, entries[i].set(**{what: not getattr(entries[i], what)}))
    return m.set(entries=entries) if m.agent is None else change_task(m, m.agent.id, entries=entries)


def toggle_section(m: Chat, name: str) -> Chat:
    """Open or collapse a side panel section (a click on its title)."""
    return m.set(closed=m.closed ^ {name})


def cmd_permissions(m: Chat, arg: str) -> Chat:
    if arg not in dict(MODES):
        return m.add(Entry("error", f"use: {', '.join(dict(MODES))}"))
    return set_mode(m, arg).add(Entry("info", f"permissions: `{arg}`"))


def _choice(field: str, options: tuple[tuple[str, str], ...], label: str):
    def run(m: Chat, arg: str) -> Chat:
        if arg not in dict(options):
            return m.add(Entry("error", f"use: {', '.join(dict(options))}"))
        return m.set(**{field: arg}).add(Entry("info", f"{label}: `{arg}`"))

    return run


def cmd_help(m: Chat):
    return m, help_dialog()


def cmd_exit(m: Chat):
    return m, fx.quit


def _mark(current: str, value: str) -> str:
    return "(current)" if value == current else ""


def model_options(m: Chat) -> list[tuple[str, str]]:
    """Those of the providers you added; before the first one, all that are known."""
    return [(name, f"{desc}  {_mark(m.model_name, name)}") for name, desc in m.models
            if not m.providers or provider_of(name, m.providers)]


def mode_options(m: Chat) -> list[tuple[str, str]]:
    return [(v, f"{d}  {_mark(m.mode, v)}") for v, d in MODES]


def effort_options(m: Chat) -> list[tuple[str, str]]:
    return [(v, f"{d}  {_mark(m.effort, v)}") for v, d in EFFORTS]


# What acts on the conversation and on the agent. The options of the app (configuration, projects, files, panes) are
# in ctrl+p, each with a key (palette.py), which lists these too.
COMMANDS = (
    Command("clear", "clear the conversation", cmd_clear),
    Command("new", "start another conversation (the others go on)", cmd_new, anytime=True),
    Command("resume", "resume a saved conversation", cmd_resume),
    Command("close", "take this conversation off the list (it stays saved)", cmd_close, anytime=True),
    Command("rename", "name the conversation", cmd_rename),
    Command("compact", "summarize the conversation to free context", cmd_compact),
    Command("model", "switch the model (type to filter)", cmd_model,
            model_options),
    Command("agents", "who works here: change them, or add one", cmd_agents, anytime=True),
    Command("skills", "how to do things: write one, or bring them from a repository", cmd_skills, anytime=True),
    Command("prompts", "what the agents are told: read it, change what is yours", cmd_prompts, anytime=True),
    Command("permissions", "when to ask for permission (harness mode)", cmd_permissions,
            mode_options),
    Command("thinking", "how much the model thinks", _choice("effort", EFFORTS, "thinking"),
            effort_options),
    Command("tidy", "read the conversations that ended and look after the memory", cmd_tidy, anytime=True),
    Command("goals", "let the assistant go on by itself through a list of goals", cmd_goals),
    Command("loop", "run a prompt again and again: /loop 5m look at the tests", cmd_loop, anytime=True),
    Command("bg", "run a task in the background: /bg reviewer review the last commit", cmd_bg, anytime=True),
    Command("tasks", "show/hide the tasks: what runs beside the answer, and what finished", cmd_tasks, anytime=True),
    Command("plan", "see the steps the assistant wrote for itself", cmd_plan, anytime=True),
    Command("changes", "see the files the assistant changed", cmd_changes, anytime=True),
    Command("memory", "what the assistant remembers, of this project and of every one", cmd_memory, anytime=True),
    Command("usage", "tokens and cost by day, week, month, conversation, project, model and 5-hour block", cmd_usage,
            anytime=True),
)
BY_NAME = {c.name: c for c in COMMANDS}
COMMANDS_BY_NAME = tuple((c.name, c) for c in COMMANDS)  # (name, command): what the menu matches against
ANYTIME = tuple((name, c) for name, c in COMMANDS_BY_NAME if c.anytime)


# ---------------------------------------------------------------- / and @ popup


@dataclass(frozen=True)
class MenuItem:
    label: str
    help: str
    command: Command | None = None
    value: str | None = None  # None: the command itself; str: one of its options
    file: str | None = None  # mention: file to insert in place of "@..."
    skill: str | None = None  # one of yours, by name


def menu_items(m: Chat) -> list[MenuItem]:
    """Popup items, derived from the text: "/mo" filters commands, "/model " lists options, "@rea" lists files."""
    if m.menu < 0 or (m.busy and not m.draft.value.startswith("/")):
        return []
    mention = mention_at_cursor(m.draft.value, m.draft.cursor)
    if mention:
        return [MenuItem(f"@{f}", "", file=f) for f in match_files(m.root, mention.group(1))[:50]]
    if not m.draft.value.startswith("/"):
        return []
    name, sep, arg = m.draft.value[1:].partition(" ")
    if not sep:
        commands = ANYTIME if m.busy else COMMANDS_BY_NAME
        yours = () if m.busy else tuple((s.name, s) for s in m.skills if s.name not in BY_NAME)
        return [*(MenuItem(f"/{c.name}", c.help, c) for _, c in fuzzy_filter(name.lower(), commands)),
                *(MenuItem(f"/{s.name}", s.about, skill=s.name) for _, s in fuzzy_filter(name.lower(), yours))]
    cmd = BY_NAME.get(name)
    if cmd is None or cmd.options is None or m.busy:
        return []
    return [MenuItem(v, d, cmd, v) for v, d in fuzzy_filter(arg.strip(), list(cmd.options(m)))]


def menu_query(m: Chat) -> str:
    """The part of the text the dropdown rows are matched against (highlighted in each row)."""
    mention = mention_at_cursor(m.draft.value, m.draft.cursor)
    if mention:
        return f"@{mention.group(1)}"
    _name, sep, arg = m.draft.value.partition(" ")
    return arg.strip() if sep else m.draft.value


def pick_option(m: Chat, cmd: Command):
    """Dialog with the options of a command (/model, /permissions, /thinking): type to filter, enter picks."""
    return fx.find([(v, v, about) for v, about in cmd.options(m)], title=f"/{cmd.name}", on_pick=cmd.run)


def skill_asked(m: Chat) -> tuple[str, str] | None:
    """(name, what comes after it) when the field calls a skill: the one marked in the menu, or by its whole name."""
    if not m.draft.value.startswith("/"):
        return None
    items = menu_items(m)
    if items:
        name = items[min(m.menu, len(items) - 1)].skill
        return (name, "") if name else None
    name, _, arguments = m.draft.value.strip()[1:].partition(" ")
    known = {s.name for s in m.skills} - set(BY_NAME)
    return (name, arguments.strip()) if name in known else None


def run_command(m: Chat):
    """Enter with text starting with "/": run the marked item or the typed command."""
    items = menu_items(m)
    name, _, arg = m.draft.value[1:].partition(" ")
    arg = m.draft.whole(arg.strip())
    cleared = m.set(draft=m.draft.clear(), menu=0)
    if items:
        item = items[min(m.menu, len(items) - 1)]
        if item.value is None and item.command.options is not None and not arg:
            return cleared, pick_option(m, item.command)  # a command with options opens a picker
        return item.command.run(cleared, item.value or arg)
    cmd = BY_NAME.get(name)
    if cmd is None:
        return cleared.add(Entry("error", f"unknown command: /{name} (ctrl+p has every option)"))
    if not m.idle and not cmd.anytime:
        return m, fx.toast(f"/{name} waits for the answer to end (esc stops it)", "warning")
    return cmd.run(cleared, arg)


def complete(m: Chat) -> Chat:
    """Tab: complete the marked command, option or file."""
    items = menu_items(m)
    if not items:
        return m
    item = items[min(m.menu, len(items) - 1)]
    if item.file is not None:
        start = mention_at_cursor(m.draft.value, m.draft.cursor).start(1) - 1  # position of the "@"
        text, cursor = m.draft.value, m.draft.cursor
        head = text[:start] + f"@{item.file} "
        return m.set(draft=m.draft.set_text(head + text[cursor:].lstrip(), len(head)), menu=0)
    if item.skill is not None:
        return m.set(draft=m.draft.set_text(f"/{item.skill} "), menu=0)
    draft = f"/{item.command.name} " + (item.value or "")
    if item.value is None and item.command.options is None:
        draft = draft.rstrip()
    return m.set(draft=m.draft.set_text(draft), menu=0)


def on_menu_key(m: Chat, key: Key, items: list[MenuItem]):
    match key.name:
        case "up":
            return m.set(menu=(m.menu - 1) % len(items))
        case "down":
            return m.set(menu=(m.menu + 1) % len(items))
        case "tab":
            return complete(m)
        case "enter" if items[0].file is not None:
            return complete(m)
        case "esc" if items[0].file is not None:
            return m.set(menu=-1)  # closes the file popup without erasing the text
        case "esc":
            return m.set(draft=m.draft.clear(), menu=0)
    return None
