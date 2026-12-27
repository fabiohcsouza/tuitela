"""Above the field: the steps of the plan while they last, and one row with the permissions, the cost, the time and the
ways into what the agent did."""

from __future__ import annotations

import time

from tuitela import Clickable, Fit, MenuItem, Panel, Row, Spinner, Text, fx

from .changes import cmd_changes, counts
from .config import BOARD_KEY, DEBUG_KEY, FILES_KEY, FOCUS_KEY, TERMINAL_KEY
from .mode import next_mode
from .palette import run_option
from .plan import cmd_plan, progress, step_row
from .running import cmd_tasks, running_count
from .state import Chat, lasted

MODE_COLORS = {"read-only": "$success", "edit": "$primary", "auto": "$warning", "full": "$error"}
PLAN_ROWS = 5  # of the box: the steps around the current one
DONE_STATES = ("completed", "cancelled")
NOW = "in_progress"
ROOMY_FROM = 72  # columns from which the row tells the cost of the last answer and the time
PANES = (("Changes", "changes", ""), ("Files", "files", FILES_KEY),
         ("Whiteboard", "whiteboard", BOARD_KEY), ("Terminal", "terminal", TERMINAL_KEY),
         ("Tasks", "tasks", ""), ("Home chat", "home", "alt+a"), ("Debug", "debug", DEBUG_KEY),
         ("Side panel", "panel", "ctrl+b"), ("Chat list", "list", "f4"), ("Focus", "focus", FOCUS_KEY))


def mode_badge(m: Chat):
    color = MODE_COLORS.get(m.acting_mode, "$muted")
    badge = Text(("● ", color), (m.acting_mode, f"bold {color}"), wrap=False)
    return Clickable(badge, on_click=next_mode, key="mode",
                     tip="permission mode: click or shift+tab to switch")


def worked(m: Chat) -> float:
    """Seconds the agent spent on this conversation, with the answer it writes now."""
    return m.worked + (time.monotonic() - m.started if m.busy else 0)


def open_panes(m: Chat):
    return m, fx.menu([MenuItem(label, key) for label, _, key in PANES], on_pick=pane_picked, by="panes")


def pane_picked(m: Chat, label: str):
    return run_option(m, next(name for shown, name, _ in PANES if shown == label))


def link(text, key: str, tip: str, on_click):
    label = text if isinstance(text, Text) else Text(text, style="$muted", wrap=False)
    return Clickable(label, on_click=on_click, key=key, tip=tip)


def status_row(m: Chat):
    return Fit({0: Row(*row(m, roomy=False)), ROOMY_FROM: Row(*row(m, roomy=True))})


def row(m: Chat, *, roomy: bool):
    yield mode_badge(m)
    facts = [f"${m.cost:.2f}"] * bool(m.cost)
    if roomy:
        facts += [f"last ${m.last_cost:.2f}"] * bool(m.last_cost)
        facts += [lasted(worked(m))] * (worked(m) >= 1)
    yield Text("".join(f" · {fact}" for fact in facts), style="$muted", wrap=False, grow=1)
    if m.edits:
        added, removed = (sum(n) for n in zip(*(counts(e.diff) for e in m.edits), strict=True))
        yield link(Text(("  changes ", "$muted"), (f"+{added}", "$success"), (f" -{removed}", "$error"), wrap=False),
                   "review", "the files it changed (/changes)", cmd_changes)
    if m.plan:
        yield link(f"  plan {progress(m)}", "plan", "every step (/plan)", cmd_plan)
    if m.tasks or m.loop or m.quest:
        yield link(f"  tasks {running_count(m) or len(m.tasks)}", "tasks", "what runs beside the answer (/tasks)",
                   cmd_tasks)
    yield link("  panels ▾", "panes", "open a panel", open_panes)


def plan_box(m: Chat):
    """The steps while some are left: the ones done, the one it is on, with its time, and what comes next."""
    states = [s.status.value for s in m.plan]
    if not m.busy or all(state in DONE_STATES for state in states):
        return
    at = next((i for i, state in enumerate(states) if state not in DONE_STATES), 0)
    first = max(0, min(at - 1, len(m.plan) - PLAN_ROWS))
    left = len(m.plan) - first - PLAN_ROWS
    with Panel(title=f"Plan {progress(m)}", subtitle=f"{left} more" if left > 0 else "", border_style="$border",
               padding=(0, 1)):
        for step in m.plan[first:first + PLAN_ROWS]:
            if step.status.value == NOW:
                yield Row(Spinner(), Text(" "), Text(step.active_form or step.content, wrap=False, grow=1),
                          Text(f" {lasted(time.monotonic() - m.step_at)}", style="$muted", wrap=False))
            else:
                yield step_row(step)
