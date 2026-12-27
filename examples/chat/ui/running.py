"""The tasks pane (/tasks), beside the conversation: what runs now, each with its time and a button that stops it, and
under it what finished. A click on a card opens what it was asked, what it is doing and what came of it."""

from __future__ import annotations

import time
from functools import partial
from math import ceil

from tuitela import Box, Clickable, Col, Row, Spinner, Text, Viewport, fx, lazy

from ..agent.loop import span
from .chats import switch
from .crew import short_model
from .goals import goal_rows, stop_goals
from .loop import how_far, stop_loop
from .state import DONE, MINUTE, RUNNING, STOPPED, Chat, Entry, Loop, Task, counted
from .tasks import ICONS, doing, first_line, open_task, seconds, stop_task
from .tool_text import arguments, plain_args

LOOP, GOALS, FINISHED = "loop", "goals", "finished"  # in `open_cards`, beside the ids of the tasks
REQUEST_ROWS = 6  # of what was asked, or of a command line: a longer one scrolls
LAST_LINES = 8  # of an output
LINE_CHARS = 400  # of one of them: more than a pane is wide
MAIN_ARGUMENTS = ("command", "path")  # of a tool: shown whole
EMPTY = "Nothing runs, and nothing has finished here. Start something with /bg, /loop or /goals."


def cmd_tasks(m: Chat, _arg: str = ""):
    """/tasks: show or hide the pane; it takes the place of the files and of the whiteboard."""
    if m.tasks_shown:
        return m.set(tasks_open=False), fx.focus("draft")
    return m.set(tasks_open=True, board_open=False, bench_open=False), fx.focus("draft")


def going(m: Chat) -> bool:
    """The goals are being gone through."""
    return m.quest is not None and m.quest.going


def running_count(m: Chat) -> int:
    return len(m.running_tasks) + bool(m.loop) + going(m)


def toggle_card(m: Chat, card: str) -> Chat:
    shut = card in m.open_cards
    return m.set(open_cards=tuple(c for c in m.open_cards if c != card) if shut else (*m.open_cards, card))


def ask_stop_all(m: Chat):
    question = f"Stop all that runs here ({counted(running_count(m), 'task')})?"
    return m, fx.confirm(question, title="Stop all tasks", yes="Stop all", danger=True,
                         on_yes=partial(stop_all, number=m.number))


def stop_all(m: Chat, *, number: int):
    """What runs at the yes, in the conversation that was asked about."""
    if all(t.number != number for t in m.talks):
        return m
    here, cmds = m.number, []
    m = switch(m, number)
    stops = [partial(stop_task, task_id=t.id) for t in m.running_tasks]
    stops += [stop_loop] * bool(m.loop) + [stop_goals] * going(m)
    for stop in stops:
        result = stop(m)
        if isinstance(result, tuple):
            m, cmd = result
            cmds.append(cmd)
        else:
            m = result
    return switch(m, here), cmds


# ---------------------------------------------------------------- cards


def asking(m: Chat, task: Task) -> bool:
    """A permission or a question of its waits for you. The sub-agents of the answer share its run: the id of the
    task tells which."""
    if task.state != RUNNING or task.command:
        return False
    if task.token is not None:
        return any(a.run == task.run for _, a in m.asks)
    return any(a.run == m.run and a.task == task.id for _, a in m.asks)


def stop_button(key: str, stop: dict):
    """`stop`: what a `Clickable` takes (on_click, value)."""
    return Clickable(Text(" ■", style="$error", wrap=False), key=("stop", key), tip="stop it", **stop)


def card(m: Chat, key: str, icon, name: str, note: str, line: str, *, stop: dict | None = None, needs: bool = False,
         body=None):
    """The head, which opens it, with the button that stops it. Open, `body` takes the place of `line`."""
    shown = body is not None and key in m.open_cards
    title = Row(icon, Text(" "), Text(name, style="bold", wrap=False, grow=1),
                Text("needs you  " if needs else "", style="$warning", wrap=False),
                Text(note, style="$muted", wrap=False))
    brief = [] if shown else [Text(f"  {line}", style="$muted", wrap=False)]
    head = Clickable(Col(title, *brief), on_click=toggle_card, value=key, key=("task", key), grow=1)
    rows: list = [Row(head, *([stop_button(key, stop)] if stop else []))]
    if shown:
        rows.append(Box(body(), padding=(0, 0, 0, 2)))
    return Box(Col(*rows), style="on $surface", padding=(0, 1))


def task_card(m: Chat, task: Task):
    live = task.state == RUNNING
    icon = Spinner() if live else Text(ICONS[task.state][0], style=ICONS[task.state][1], wrap=False)
    line = (doing(task) if live else "") or first_line(task.title)
    stop = {"on_click": stop_task, "value": task.id} if live else None
    return card(m, task.id, icon, task.name, seconds(task), line, stop=stop, needs=asking(m, task),
                body=partial(lazy, task_details, task, key=("details", task.id)))


def asked(text: str, key: tuple):
    """Whole and wrapped, and never taller than a few rows."""
    return Viewport(Text(text), max_height=REQUEST_ROWS, key=key)


def printed(output: str):
    """The last lines of it. Never wrapped, so they take the same rows whatever they have."""
    if not output.strip():
        return Text("No output yet", style="$muted")
    lines = output.rstrip().rsplit("\n", LAST_LINES)[-LAST_LINES:]
    return Box(Col(*(Text(line[:LINE_CHARS], wrap=False) for line in lines)), style="on $bg", padding=(0, 1))


def tool_in_use(call: Entry, key: tuple):
    """Its name, and the command or the path whole."""
    args = call.detail.partition("\n")[0]
    given = arguments(args) or {}
    main = next((given[name] for name in MAIN_ARGUMENTS if name in given), "") or plain_args(args)
    return Col(Text(call.text, style="bold $secondary"), asked(main, key))


def link(text: str, task_id: str, name: str):
    return Clickable(Text(text, style="$primary", wrap=False), on_click=open_task, value=task_id,
                     key=(name, task_id))


def task_details(task: Task):
    request = asked(task.title, ("request", task.id))
    if task.command:
        return Col(request, printed(task.output), link("All output →", task.id, "output"))
    calls = [e for e in task.entries if e.role == "tool"]
    rows: list = [request]
    if task.files is not None:
        rows.append(Text(f"writes only: {', '.join(task.files) or 'nothing'}", style="$muted"))
    if calls:
        rows.append(tool_in_use(calls[-1], ("argument", task.id)))
    done = sum("\n" in e.detail for e in calls)  # a result goes under the call
    model = f" · {short_model(task.model)}" if task.model else ""
    rows += [printed(calls[-1].received if calls else ""),
             Text(f"{counted(done, 'step')} finished{model}", style="$muted", wrap=False),
             link("View transcript →", task.id, "transcript")]
    return Col(*rows)


def next_run(loop: Loop) -> str:
    """"running", or how long until the next turn."""
    left = loop.due - time.monotonic()
    return "running" if loop.running else f"Next {span(ceil(left / MINUTE) * MINUTE)}" if left > 0 else "Next now"


def turn_asks(m: Chat) -> bool:
    return any(a.run == m.run and not a.who for _, a in m.asks)


def loop_card(m: Chat):
    loop = m.loop
    icon = Spinner() if loop.running else Text("○", style="$muted", wrap=False)
    body = partial(Col, asked(loop.prompt, ("request", LOOP, m.number)), Text(how_far(loop), style="$muted"))
    return card(m, LOOP, icon, "/loop", next_run(loop), first_line(loop.prompt), stop={"on_click": stop_loop},
                needs=loop.running and turn_asks(m), body=body)


def goals_body(m: Chat):
    return Col(*goal_rows(m))


def goals_card(m: Chat):
    """While they go, and after: then with what was met, among what finished."""
    q = m.quest
    mark, color = ICONS[STOPPED if q.left else DONE]
    idle = Text("○", style="$muted", wrap=False) if q.going else Text(mark, style=color, wrap=False)
    goal = q.left[0] if q.left else q.goals[-1]
    stop = {"on_click": stop_goals} if q.going else None
    return card(m, GOALS, Spinner() if q.going and m.busy else idle, "/goals", f"{q.met}/{len(q.goals)}",
                first_line(goal), stop=stop, needs=q.going and turn_asks(m), body=partial(goals_body, m))


# ---------------------------------------------------------------- the pane


def head(m: Chat):
    count = running_count(m)
    stop = [Clickable(Text("Stop all tasks", style="$error", wrap=False), on_click=ask_stop_all, key="stop-all")]
    close = Clickable(Text("×", style="$muted"), on_click=cmd_tasks, key="close-tasks", tip="hide the tasks (/tasks)")
    return Row(Text(f"Running {count}", style="bold", wrap=False, grow=1), *(stop if count else []), close, gap=2)


def finished(m: Chat, done: list[Task], ended: bool):
    """Folded until you click it. `ended`: goals that stopped are one more."""
    shown = FINISHED in m.open_cards
    mark = "▾" if shown else "▸"
    yield Clickable(Text(f"{mark} Finished {len(done) + ended}", style="bold", wrap=False), on_click=toggle_card,
                    value=FINISHED, key=FINISHED)
    if shown:
        yield from [goals_card(m)] if ended else []
        yield from (task_card(m, t) for t in done)


def tasks_view(m: Chat):
    """The latest first."""
    yield head(m)
    cards: list = [loop_card(m)] if m.loop else []
    cards += [goals_card(m)] if going(m) else []
    cards += [task_card(m, t) for t in reversed(m.running_tasks)]
    done = [t for t in reversed(m.tasks) if t.state != RUNNING]
    ended = m.quest is not None and not m.quest.going
    if done or ended:
        cards += finished(m, done, ended)
    body = Col(*cards, gap=1) if cards else Text(EMPTY, style="$muted")
    yield Viewport(body, key=("running", m.number), focusable=True, selectable=True, grow=1)
