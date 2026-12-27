"""What runs beside the answer: the sub-agents, the background tasks and commands. How each message changes
them, and how they show."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Sequence
from pathlib import Path

from tuitela import Col, Text, Viewport, fx

from ..agent.background import CommandSeen, command_tool
from ..agent.bridge import Traced
from ..agent.roster import models_of
from ..agent.shell import CHECK, START, STOP, is_over, started_id
from ..agent.tasks import DELEGATE, TaskAssigned, TaskEnded, TaskSaid
from .chats import switch
from .crew import model_of
from .debug import traced
from .draft import Draft
from .entries import joined, latest
from .roles import AGENTS_MODEL, role_model
from .state import BROKEN, DONE, RUNNING, STOPPED, Aside, Chat, Entry, Task, lasted
from .tool_text import arguments, plain_args

TASKS_KEPT = 30  # of the conversation, the latest; one still running is never dropped
ICONS = {DONE: ("✓", "$success"), BROKEN: ("×", "$error"), STOPPED: ("■", "$muted")}
TASK_WIDTH = 80


def claim(m: Chat, task: Task) -> None:
    """Its files are its own while it runs. Side effect on purpose: the tools of the other agents read them."""
    if task.state == RUNNING and task.files:
        m.claims[task.id] = (task.root, task.files)
    else:
        m.claims.pop(task.id, None)


def add_task(m: Chat, task: Task) -> Chat:
    claim(m, task)
    tasks = (*m.tasks, task)
    old = [t.id for t in tasks if t.state != RUNNING][:max(0, len(tasks) - TASKS_KEPT)]
    return m.set(tasks=tuple(t for t in tasks if t.id not in old))


def change_task(m: Chat, task_id: str, **changes) -> Chat:
    tasks = tuple(t.set(**changes) if t.id == task_id else t for t in m.tasks)
    for t in tasks:
        if t.id == task_id:
            claim(m, t)
    return m.set(tasks=tasks)


def find_task(m: Chat, task_id: str) -> Task | None:
    return next((t for t in m.tasks if t.id == task_id), None)


# ---------------------------------------------------------------- sub-agents


def assigned(m: Chat, msg: TaskAssigned) -> Chat:
    return add_task(m, Task(id=msg.id, name=msg.agent, title=msg.prompt, root=m.root, started=time.monotonic(),
                            model=picked_model(m, msg), team=m.team,
                            entries=(Entry("peer", msg.prompt, "the assistant"),)))


def picked_model(m: Chat, msg: TaskAssigned) -> str:
    """The news of the harness do not tell the model: the call that made the task does, else it is the one you picked
    for this sub-agent, or that of the assistant."""
    calls = (arguments(e.detail) or {} for e in reversed(m.entries) if e.role == "tool" and e.text == DELEGATE)
    call = next((args for args in calls if args.get("task") == msg.prompt), {})
    asked = call.get("model", "None")  # the text of a null
    if asked not in ("", "None"):
        return asked
    return model_of(m, msg.agent) or unpicked_model(m, msg.agent) or m.model_name


def unpicked_model(m: Chat, who: str, root: Path | None = None) -> str:
    """That of the file of the agent, else that of the settings; one no provider answers for does not count. `root`:
    of the project it works in, when it is not that of the conversation."""
    filed = dict(models_of(root or m.root)).get(who, "")
    return filed if filed and not m.lack(filed) else role_model(m, AGENTS_MODEL)


def agent_said(m: Chat, msg: TaskSaid) -> Chat:
    task = find_task(m, msg.id)
    return m if task is None else change_task(m, msg.id, entries=joined(task.entries, msg.said))


def ended(m: Chat, msg: TaskEnded) -> Chat:
    """It needs no line of its own: its report is the result of the call that is already there."""
    task = find_task(m, msg.id)
    if task is None:
        return m
    m = change_task(m, msg.id, state=msg.outcome, output=msg.output, ended=time.monotonic(),
                    entries=with_end(task.entries, msg))
    if msg.outcome == "failed":
        m = traced(m, Traced(msg.run, "error", "it failed", msg.output, who=task.name))
    return m


def with_end(entries: tuple[Entry, ...], msg: TaskEnded) -> tuple[Entry, ...]:
    """Its report is its last answer, which is there already when it came as it was written."""
    if msg.outcome == DONE:
        return entries if not msg.output or entries[-1].role == "assistant" else (*entries,
                                                                                  Entry("assistant", msg.output))
    return (*entries, Entry("error", msg.output or msg.outcome))


def settle_agents(m: Chat) -> Chat:
    """The answer ended: a sub-agent that had not finished was stopped with it."""
    now = time.monotonic()
    return m.set(tasks=tuple(t.set(state=STOPPED, ended=now) if t.state == RUNNING and not t.command and t.token is None
                             else t for t in m.tasks))


# ---------------------------------------------------------------- commands in the background


def follow_command(m: Chat, call: Entry, result: str) -> Chat:
    """What the tools for background commands returned: one started, one looked at, one stopped."""
    args = arguments(call.detail) or {}
    if call.text == START:
        command_id = started_id(result)
        if not command_id:
            return m
        return add_task(m, Task(id=command_id, name="command", title=args.get("command", ""), command=True,
                                root=m.root, started=time.monotonic()))
    task = find_task(m, args.get("command_id", "")) if call.text == STOP else None
    if task is None or task.state != RUNNING or not is_over(result):  # a denied stop leaves it running
        return m
    return change_task(m, task.id, state=STOPPED, output=result, ended=time.monotonic())


def look_at_commands(m: Chat):
    """Cmds that look at every command still running, in any conversation."""
    return m, [command_tool(c.root, CHECK, c.id) for t in m.talks for c in t.commands]


def command_seen(m: Chat, msg: CommandSeen):
    """Commands outlive the answer that started them, so the news goes by the command, not by the run."""
    there = next((t for t in m.talks if any(c.id == msg.id for c in t.commands)), None)
    if there is None:
        return m
    task = next(c for c in there.commands if c.id == msg.id)
    if msg.running and task.output == msg.output:
        return m
    changes: dict = {"output": msg.output}
    if not msg.running:
        changes |= {"state": STOPPED if msg.stopped else DONE, "ended": time.monotonic()}
    back = switch(change_task(switch(m, there.number), msg.id, **changes), m.number)
    return back if msg.running or msg.stopped else (back, fx.toast(task.title, "info", "Command ended"))


def stop_task(m: Chat, task_id: str):
    """Stop a sub-agent or a command; the assistant hears of it from the harness."""
    task = find_task(m, task_id)
    if task is None or task.state != RUNNING:
        return m
    if task.command:
        return m, command_tool(task.root, STOP, task.id)  # it leaves the list once it really stopped
    if task.token is not None:
        task.token.cancel()  # side effect on purpose: stops the stream in progress
        return m
    team = task.team

    async def cancel() -> None:
        await asyncio.shield(team.cancel(task_id))

    return (m, cancel) if team is not None else m


# ---------------------------------------------------------------- what shows


def seconds(task: Task) -> str:
    return lasted((task.ended or time.monotonic()) - task.started)


def doing(task: Task) -> str:
    """The last tool a sub-agent called, with what for."""
    i = latest(task.entries, "tool")
    return "" if i is None else f"{task.entries[i].text} {plain_args(first_line(task.entries[i].detail))}"


def first_line(text: str) -> str:
    return text.strip().split("\n")[0]


def tally(tasks: Sequence[Task]) -> str:
    """"1 running · 3 done · 1 failed": those there are."""
    states = [t.state for t in tasks]
    counted = ((states.count(RUNNING), "running"), (states.count(DONE) + states.count(STOPPED), "done"),
               (states.count(BROKEN), "failed"))
    return " · ".join(f"{n} {name}" for n, name in counted if n)


def opened(m: Chat, task: Task) -> Chat:
    """With its chat over the conversation, and what you were writing there. One that is open already stays as it is."""
    if m.aside is not None and m.aside.id == task.id:
        return m
    if m.aside is not None:
        m = change_task(m, m.aside.id, draft=m.aside.draft)
    return change_task(m, task.id, draft=None).set(aside=Aside(task.id, task.draft or Draft()))


def open_task(m: Chat, task_id: str):
    """The chat of a sub-agent; of a command, a dialog with all it printed, as it is now."""
    task = find_task(m, task_id)
    if task is None:
        return m
    if not task.command:
        return opened(m, task), fx.focus(("aside", "draft"))
    lines = [Text(task.title), Text(""), *(Text(line) for line in task.output.split("\n") if task.output)]
    title = " · ".join((task.name, task.state, seconds(task)))
    return m, fx.alert(Viewport(Col(*lines), grow=1), title=title, width=TASK_WIDTH)
