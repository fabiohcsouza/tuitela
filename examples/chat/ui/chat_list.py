"""The list of open conversations, by project, each with the state of its agent and, under it, its sub-agents; and how
many conversations are in each state."""

from __future__ import annotations

from collections import Counter
from operator import attrgetter

from tuitela import Box, Clickable, Col, Row, Spinner, Text, Viewport

from .chats import cmd_new, open_chat
from .report import state_text
from .state import FAILED, IDLE, NEEDS_INPUT, REVIEW, RUNNING, WORKING, Chat, Talk, Task
from .tasks import ICONS as TASK_ICONS
from .tasks import open_task, seconds

LIST_WIDTH = 30
AGENTS_SHOWN = 4  # sub-agents under a conversation, the latest: the tasks pane has them all
STATES = (NEEDS_INPUT, WORKING, REVIEW, IDLE, FAILED)
PAD = (0, 1)  # on each row and not on the panel, so the color of the current chat reaches past its text
ICONS = {IDLE: "○", NEEDS_INPUT: "?", REVIEW: "✓", FAILED: "×"}  # a working one has a spinner
COLORS = {WORKING: "$secondary", IDLE: "$muted", NEEDS_INPUT: "$warning", REVIEW: "$success", FAILED: "$error"}


def open_agent(m: Chat, which: tuple[int, str]):
    """The work of a sub-agent, over the conversation it belongs to."""
    number, task_id = which
    moved = open_chat(m, number)
    shown, effects = moved if isinstance(moved, tuple) else (moved, [])
    opened = open_task(shown, task_id)
    return (opened[0], [*effects, opened[1]]) if isinstance(opened, tuple) else (shown, effects)


def agent_row(t: Talk, task: Task):
    mark, color = TASK_ICONS.get(task.state, ("", ""))
    icon = Spinner() if task.state == RUNNING else Text(mark, style=color, wrap=False)
    row = Row(Text("  └ ", style="$border"), icon, Text(f" {task.name}", wrap=False, grow=1),
              Text(seconds(task), style="$muted", wrap=False))
    return Clickable(Box(row, padding=PAD), on_click=open_agent, value=(t.number, task.id),
                     key=("agent", t.number, task.id), tip=task.title.split("\n")[0])


def with_agents(t: Talk, current: bool):
    """A conversation and its sub-agents, set in under it. What runs in the background shows only in the tasks pane."""
    agents = [task for task in t.tasks if not (task.command or task.background)]
    yield chat_row(t, current)
    yield from (agent_row(t, task) for task in agents[-AGENTS_SHOWN:])
    if len(agents) > AGENTS_SHOWN:
        yield Box(Text(f"    {len(agents) - AGENTS_SHOWN} earlier", style="$muted"), padding=PAD)


def next_in(m: Chat, state: str):
    """The next conversation in this state, after the one on the screen."""
    numbers = [t.number for t in m.talks]
    here = numbers.index(m.number) + 1
    after = (*m.talks[here:], *m.talks[:here])
    return next((open_chat(m, t.number) for t in after if t.status == state), m)


def state_row(state: str, count: int):
    color = COLORS[state] if count else "$muted"
    row = Row(Text(f"{ICONS.get(state, '●')} ", style=color), Text(state, style=color, wrap=False, grow=1),
              Text(str(count), style=color))
    return Clickable(Box(row, padding=PAD), on_click=next_in, value=state, key=("state", state))


def chat_row(t: Talk, current: bool):
    color = COLORS[t.status]
    icon = Spinner() if t.status == WORKING else Text(ICONS[t.status], style=color, wrap=False)
    name = Text(t.name, style="bold $fg" if current else "$fg", wrap=False, grow=1)
    row = Col(Row(icon, Text(" "), name), Text(f"  {state_text(t)}", style=color, wrap=False))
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
        home = [Col(*with_agents(t, t.number == m.number)) for t in m.talks if t.home]
        groups = [Col(Box(Text(root.name or str(root), style="$muted", wrap=False), padding=PAD),
                      *(row for t in talks if t.base == root for row in with_agents(t, t.number == m.number)))
                  for root in dict.fromkeys(map(attrgetter("base"), talks))]
        yield Viewport(Col(*home, *groups, gap=1), grow=1)
        states = Counter(t.status for t in m.talks)
        yield Col(Box(Text("Status", style="bold"), padding=PAD), *(state_row(s, states[s]) for s in STATES))
