"""The side panel: the conversation, its context, what the agent plans, runs, changed and read, and what it knows
about the project."""

from __future__ import annotations

from collections import Counter

from tuitela import Box, Clickable, Col, Collapsible, Progress, Row, Text, Viewport

from ..agent.notes import Note
from .bench.update import cmd_edit
from .changes import change_row
from .commands import cmd_rename, toggle_section
from .config import PENCIL
from .goals import goal_rows
from .home import handed_rows
from .notes import open_note
from .plan import progress, step_row
from .state import Chat, Entry, counted
from .tasks import running_summary, task_row
from .tidy import cmd_tidy
from .tool_text import arguments

SIDEBAR_WIDTH = 36
BESIDE_BAR = (0, 1, 0, 0)  # the scroll bar never touches the text
CONTEXT_WARN = 0.8  # fraction of the window from which the bar changes color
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
    lines = [Text(used, style="$muted")]
    if window:
        ratio = m.context / window
        lines = [Text((f"{ratio:.0%} used", "bold"), (f"  {compact(m.context)} / {compact(window)}", "$muted")),
                 Progress(ratio, style="$warning" if ratio > CONTEXT_WARN else "$primary", grow=1)]
    i, o = m.tokens
    lines += [fact("↑ input", f"{i:,}"), fact("↓ output", f"{o:,}"), fact("spent", f"${m.cost:.2f}"),
              fact("messages", str(sum(e.role == "user" for e in m.entries)))]
    return side_section(m, "Context", used, *lines)


def compact(n: int) -> str:
    """330300 -> 330.3K, 1000000 -> 1M."""
    for size, unit in ((1_000_000, "M"), (1_000, "K")):
        if n >= size:
            return f"{n / size:.1f}".removesuffix(".0") + unit
    return str(n)


def file_row(name: str):
    return Clickable(Text(name, style="$secondary", wrap=False), on_click=cmd_edit, value=name, key=("file", name),
                     tip="open in the editor")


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
    files = list(dict.fromkeys(filter(None, map(file_read, m.entries))))
    tools = Counter(e.text for e in m.entries if e.role == "tool")
    yield context_section(m)
    if m.quest:
        yield side_section(m, "Goals", f"{m.quest.met}/{len(m.quest.goals)}", *goal_rows(m))
    if m.plan:
        yield side_section(m, "Plan", progress(m), *map(step_row, m.plan))
    if m.handed:
        yield side_section(m, "Handed out", counted(len(m.handed), "task"), *handed_rows(m))
    if m.tasks:
        yield side_section(m, "Tasks", running_summary(m), *(task_row(t) for t in reversed(m.tasks)))
    if m.edits:
        yield side_section(m, "Changes", str(len(m.edits)), *(change_row(e) for e in reversed(m.edits)))
    if files:
        yield side_section(m, "Files", str(len(files)), *map(file_row, files))
    if tools:
        yield side_section(m, "Tools", counted(tools.total(), "call"),
                           *(fact(f"{n}×", name) for name, n in tools.items()))
    if not m.home:
        yield side_section(m, "Instructions", m.instructions or "none",
                           file_row(m.instructions) if m.instructions else Text(NO_INSTRUCTIONS, style="$muted"))
    yield side_section(m, "Memory", counted(len(m.notes), "note"),
                       *(map(note_row, m.notes) if m.notes else [Text("none yet", style="$muted")]),
                       *([changes_row(m)] if m.reviewed else []))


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
            if m.branch:
                yield fact("branch", m.branch)
        yield Viewport(Box(Col(*sections(m), gap=1), padding=BESIDE_BAR), grow=1)
        where = "apart from the projects" if m.home else str(m.root)
        yield Box(Text(where, style="$muted", wrap=False), padding=BESIDE_BAR)
