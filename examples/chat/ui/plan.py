"""The steps the assistant wrote for itself, in the side panel and in /plan."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic_ai_harness.planning import PlanItem

from tuitela import Col, Row, Text, Viewport, fx

from ..agent.store import steps_done
from .state import Chat, Entry, Talk

ICONS = {"pending": ("○", "$muted"), "in_progress": ("▸", "$secondary"), "completed": ("✓", "$success"),
         "cancelled": ("×", "$muted"), "blocked": ("■", "$warning")}


def progress(t: Talk) -> str:
    return steps_done([s.status.value for s in t.plan])


def step_row(s: PlanItem):
    icon, color = ICONS[s.status.value]
    now = s.status.value == "in_progress"
    text = (s.active_form if now else "") or s.content
    return Row(Text(f"{icon} ", style=color), Text(text, style="$fg" if now else "$muted", grow=1))


def current_step(plan: Sequence[PlanItem]) -> str:
    """What the agent is doing now; empty between two steps."""
    return next((s.content for s in plan if s.status.value == "in_progress"), "")


def cmd_plan(m: Chat, _arg: str = ""):
    """/plan: the same steps where the side panel does not fit."""
    if not m.plan:
        return m.add(Entry("info", "the assistant wrote no plan in this conversation"))
    return m, fx.alert(Viewport(Col(*map(step_row, m.plan)), grow=1), title=f"Plan {progress(m)}")
