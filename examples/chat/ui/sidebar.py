"""The side panel: the conversation, its context, what the agent plans, runs, changed and read, and what it knows
about the project."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from tuitela import Box, Clickable, Col, Collapsible, Progress, Row, Text, Viewport

from ..agent.config import ANSWERS, FULL, SETUP, TOOLS, YOU
from ..agent.loop import span
from ..agent.notes import Note
from ..agent.usage import DAY
from .bar import PLACE
from .bench.update import cmd_edit
from .board.view import open_artifact
from .changes import change_row, cmd_changes
from .commands import cmd_rename, toggle_section
from .config import PENCIL
from .goals import goal_rows
from .home import handed_rows
from .loop import loop_rows
from .machine import machine_rows, server_row, servers_here
from .notes import open_note
from .plan import progress, step_row
from .settings.page import TOOLS as TOOLS_SECTION
from .settings.page import open_settings
from .state import Chat, Entry, compact, counted
from .tasks import tally, task_row
from .tidy import cmd_tidy
from .tool_text import arguments
from .tools import on_here
from .usage import cmd_usage

SIDEBAR_WIDTH = 36
BESIDE_BAR = (0, 1, 0, 0)  # the scroll bar never touches the text
CONTEXT_WARN = 0.7  # fraction of the window from which the way to the summary warns
BAR_WIDTH = 29  # what is left inside a section
KIND_COLORS = {SETUP: "$muted", YOU: "$primary", ANSWERS: "$success", TOOLS: "$secondary"}
OUTPUTS_SHOWN = 5
NO_INSTRUCTIONS = "none: AGENTS.md or CLAUDE.md"


def fact(label: str, value: str) -> Text:
    return Text((f"{label} ", "$muted"), value, wrap=False)


def side_section(m: Chat, name: str, summary: str, *lines):
    """Panel section that opens and closes with a click on its title."""
    return Collapsible(Text(name, style="bold"), *lines, open=name not in m.closed, summary=summary,
                       on_toggle=toggle_section, value=name, focusable=False, id=("side", name))


def context_section(m: Chat):
    """How much of the model's window the conversation takes, the tokens spent and the cost."""
    window = m.known.window
    used = f"{m.context:,} tokens"
    lines: list = [Text(used, style="$muted")]
    if window:
        ratio = m.context / window
        lines = [Text((f"{ratio:.0%} used", "bold"), (f"  {compact(m.context)} / {compact(window)}", "$muted")),
                 *(shares_rows(m, ratio) or [Progress(ratio, style="$primary", grow=1)]),
                 Text(f"{max(0.0, FULL - ratio):.0%} left before a summary",
                      style="$muted" if ratio < CONTEXT_WARN else "$warning")]
    i, o = m.tokens
    lines += [fact("↑ input", f"{i:,}"), fact("↓ output", f"{o:,}"), fact("spent", f"${m.cost:.2f}"),
              fact("messages", str(sum(e.role == "user" for e in m.entries)))]
    return side_section(m, "Context", used, *lines, *used_rows(m))


def used_rows(m: Chat) -> list:
    """Of every chat: today, and the block of five hours that is open."""
    now, found = datetime.now(), []
    if m.used.today and m.used.day == now.strftime(DAY):
        found.append(fact("today", f"${m.used.today:.2f}"))
    if m.used.block and m.used.until > now.timestamp():
        until = datetime.fromtimestamp(m.used.until)
        found.append(fact("5 hours", f"${m.used.block:.2f} until {until:%H:%M}"))
    return [Clickable(Col(*found), on_click=cmd_usage, key="usage", tip="see every report (/usage)")] if found else []


def shares_rows(m: Chat, ratio: float) -> list:
    """The bar with a color for each kind of text, and what the colors are. By characters, so about right."""
    total = sum(size for _, size in m.shares)
    if not total:
        return []
    full = min(1.0, ratio) * BAR_WIDTH
    parts, past, drawn = [], 0, 0
    for kind, size in m.shares:
        past += size
        end = round(full * past / total)
        parts.append(("━" * (end - drawn), KIND_COLORS[kind]))
        drawn = end
    width = max(len(kind) for kind, _ in m.shares)
    names = [Text(f"{kind:<{width}} {size / total:>4.0%}", style=KIND_COLORS[kind], wrap=False)
             for kind, size in m.shares]
    return [Text(*parts, ("─" * (BAR_WIDTH - drawn), "$border"), wrap=False), *names]


def file_row(name: str):
    return Clickable(Text(name, style="$secondary", wrap=False), on_click=cmd_edit, value=name, key=("file", name),
                     tip="open in the editor")


def artifact_row(e: Entry):
    return Clickable(Text(e.detail, style="$secondary", wrap=False), on_click=open_artifact, value=e.text,
                     key=("artifact", e.text), tip="show it on the whiteboard")


def note_row(note: Note):
    return Clickable(Text(note.label, style="$secondary", wrap=False), on_click=open_note, value=note,
                     key=("note", note.label), tip="read, edit, archive or delete the note")


def file_read(e: Entry) -> str:
    """The file a message put in the context: one you mentioned, or one the assistant read."""
    if e.role == "read":
        return e.text
    if e.role == "tool" and e.text == "read_file":
        return (arguments(e.detail.split("\n")[0]) or {}).get("path", "")
    return ""


def sections(m: Chat):
    """Those with nothing to say stay out, except the ones that tell what the agent knows about the project."""
    yield context_section(m)
    yield from at_work(m)
    yield from results(m)
    yield from known(m)
    if rows := machine_rows(m):
        yield side_section(m, "System", "", *rows)


def at_work(m: Chat):
    """What the agent is on, and what runs beside it."""
    if m.quest:
        yield side_section(m, "Goals", f"{m.quest.met}/{len(m.quest.goals)}", *goal_rows(m))
    if m.loop:
        yield side_section(m, "Loop", span(m.loop.every) if m.loop.every else "its own pace", *loop_rows(m.loop))
    if m.plan:
        yield side_section(m, "Plan", progress(m), *map(step_row, m.plan))
    if m.handed:
        yield side_section(m, "Handed out", counted(len(m.handed), "task"), *handed_rows(m))
    if m.tasks:
        agents, behind = ([t for t in reversed(m.tasks) if (t.command or t.background) == one] for one in (False, True))
        if agents:
            yield side_section(m, "Sub-agents", tally(agents), *map(task_row, agents))
        if behind:
            yield side_section(m, "Background", tally(behind), *map(task_row, behind))
    if servers := servers_here(m):
        yield side_section(m, "Servers", str(len(servers)), *map(server_row, servers))


def results(m: Chat):
    """What it drew, the files it made, changed and read, and the tools it used."""
    files = list(dict.fromkeys(filter(None, map(file_read, m.entries))))
    tools = Counter(e.text for e in m.entries if e.role == "tool")
    if shown := m.artifacts:
        yield side_section(m, "Artifacts", str(len(shown)), *map(artifact_row, reversed(shown)))
    if made := [e.path for e in reversed(m.edits) if e.made]:
        more = [link_row(f"{len(made) - OUTPUTS_SHOWN} more", cmd_changes, "outputs")] * (len(made) > OUTPUTS_SHOWN)
        yield side_section(m, "Outputs", str(len(made)), *map(file_row, made[:OUTPUTS_SHOWN]), *more)
    if m.edits:
        yield side_section(m, "Changes", str(len(m.edits)), *(change_row(e) for e in reversed(m.edits)))
    if files:
        yield side_section(m, "Files", str(len(files)), *map(file_row, files))
    if tools:
        yield side_section(m, "Tools", counted(tools.total(), "call"),
                           *(fact(f"{n}×", name) for name, n in tools.items()))


def known(m: Chat):
    """What it can count on: the servers, the instructions and the memory."""
    if here := on_here(m):
        yield side_section(m, "MCP", str(len(here)), *(mcp_row(m, s.name) for s in here))
    if not m.home:
        yield side_section(m, "Instructions", m.instructions or "none",
                           file_row(m.instructions) if m.instructions else Text(NO_INSTRUCTIONS, style="$muted"))
    yield side_section(m, "Memory", counted(len(m.notes), "note"),
                       *(map(note_row, m.notes) if m.notes else [Text("none yet", style="$muted")]),
                       *([changes_row(m)] if m.reviewed else []))


def mcp_row(m: Chat, name: str):
    """They start with each answer: until the first one, nobody knows."""
    known = dict(m.seen)
    if name in m.off:
        color, state = "$muted", "off here"
    elif name not in known:
        color, state = "$muted", "on"
    else:
        color, state = ("$error", "did not start") if known[name] else ("$success", "connected")
    row = Row(Text("● ", style=color, wrap=False), Text(name, wrap=False, grow=1), Text(f" {state}", style=color,
                                                                                       wrap=False))
    return Clickable(row, on_click=open_servers, key=("mcp", name), tip=known.get(name) or "see the servers (alt+s)")


def open_servers(m: Chat):
    return open_settings(m, section=TOOLS_SECTION)


def link_row(text: str, on_click, key: str):
    return Clickable(Text(text, style="$muted", wrap=False), on_click=on_click, key=key)


def changes_row(m: Chat):
    text = f"{counted(len(m.reviewed.proposals), 'change')} to look at"
    return Clickable(Text(text, style="$secondary"), on_click=cmd_tidy, key="tidy", tip="accept or refuse them (/tidy)")


def sidebar(m: Chat):
    """Name (click to rename), environment, and sections that collapse with a click. The wheel scrolls them when they
    are taller than the screen."""
    with Box(style="on $surface", padding=(1, 1, 1, 2), width=SIDEBAR_WIDTH, grow=1), Col(gap=1):
        with Box(padding=BESIDE_BAR), Col():
            yield Clickable(Row(Text(m.name, style="bold", wrap=False, grow=1), Text(f" {PENCIL}", style="$muted")),
                            on_click=cmd_rename, key="title", tip="click to rename the conversation (/rename)")
            yield fact(PLACE, f"· branch {m.branch}" if m.branch else "")
        yield Viewport(Box(Col(*sections(m), gap=1), padding=BESIDE_BAR), grow=1)
        where = "apart from the projects" if m.home else str(m.root)
        yield Box(Text(where, style="$muted", wrap=False), padding=BESIDE_BAR)
