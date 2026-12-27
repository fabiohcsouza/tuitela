"""The tasks pane of the chat example: what runs, each with a button that stops it, and what finished."""

import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent.bridge import NO, YES, Ask
from chat.agent.stream import ToolCall, ToolResult
from chat.agent.tasks import TaskEnded, TaskSaid
from chat.ui.running import EMPTY, asking
from chat.ui.state import RUNNING, Loop, Quest, Task
from test_chat_team import COMMAND_ID, delegating, no_disk_writes, opened

from tuitela.testing import Tester

__all__ = ["no_disk_writes"]  # a fixture of the other file, for these tests too
FAST = 1.0  # seconds a frame of a long list takes at most, on a busy machine


def put(t: Tester, **fields) -> Tester:
    """The model with `fields`, drawn."""
    t.app.model = t.model.set(**fields)
    return t.tick()


def shown(t: Tester) -> Tester:
    return t if t.model.tasks_shown else t.type("/tasks").press("enter")


def busy_chat() -> tuple[Tester, int]:
    """A sub-agent, a command, a loop and goals at once."""
    t, run = delegating()
    now = time.monotonic()
    command = Task(id=COMMAND_ID, name="command", title="npm run dev", command=True, started=now,
                   output="listening on 3000")
    loop = Loop(prompt="look at the tests", every=1800, dollars=None, due=now + 1380)
    goals = Quest(goals=("one", "two", "three"), turns=20, dollars=None, mode="read-only", met=1)
    return shown(put(t, tasks=(*t.model.tasks, command), loop=loop, quest=goals)), run


def finished(task_id: str = "d1", **kw) -> Task:
    start = {"name": "explorer", "title": "map the code", "state": "done", "started": 10.0, "ended": 90.0}
    return Task(id=task_id, **{**start, **kw})


@pytest.mark.parametrize("how", ["command", "counter", "palette", "side line"])
def test_it_opens_and_closes(how):
    t, _ = delegating()
    if how == "command":
        shown(t)
    elif how == "counter":
        t.click("tasks")
    elif how == "palette":
        t.press("ctrl+p").type("tasks").press("enter")
    else:
        t.click(("side", "Tasks"))
    assert t.model.tasks_shown and "Running 1" in t.screen() and t.focus == ("draft",)
    t.click("close-tasks")
    assert not t.model.split and "Running 1" not in t.screen()
    assert not shown(t).click("tasks").model.tasks_shown


def test_a_click_counts_when_the_model_changed_since_the_last_frame():
    t, _ = delegating()
    t.app.model = t.model.set()  # as after a message that changed nothing on the screen
    assert t.click("tasks").model.tasks_shown


def test_one_pane_at_a_time():
    t, _ = delegating()
    shown(t).press("f9")
    assert t.model.board_shown and not t.model.tasks_shown
    shown(t)
    assert t.model.tasks_shown and not t.model.board_open
    t.press("f6")
    assert t.model.bench_shown and not t.model.tasks_shown
    t.click("tasks")  # the keys are with the tree of the files
    assert t.model.tasks_shown and not t.model.bench_open


def test_each_thing_that_runs_has_a_card():
    t, _ = busy_chat()
    screen = t.screen()
    for part in ("Running 4", "Stop all tasks", "worker", "fix the parser", "command", "npm run dev", "/loop",
                 "Next 23m", "look at the tests", "/goals", "1/3", "two"):
        assert part in screen
    assert put(t, loop=t.model.loop.set(running=True)).screen().count("running") >= 1


def test_a_card_opens_what_its_agent_does():
    t, run = delegating()
    long = "\n".join(f"step {n}" for n in range(40))
    t.send(TaskSaid(run, "t1", ToolCall(run, "run_command", '{"command": "pytest -q tests/parser.py"}', "s1")))
    screen = shown(t).click(("task", "t1")).screen()
    assert "pytest -q tests/parser.py" in screen and "No output yet" in screen and "0 steps finished" in screen
    t.send(TaskSaid(run, "t1", ToolResult(run, long, "s1")))
    screen = t.screen()
    assert "step 39" in screen and "step 31" not in screen and "1 step finished" in screen and "TestModel" in screen
    assert "View transcript →" not in t.click(("task", "t1")).screen()


def test_the_other_cards_open_too():
    t, _ = busy_chat()
    t.resize(150, 60)
    for card in (COMMAND_ID, "loop", "goals"):
        t.click(("task", card))
    screen = t.screen()
    for part in ("listening on 3000", "turn 0 of 50", "turn 0 of 20", "three"):
        assert part in screen
    t.click(("output", COMMAND_ID))
    assert type(t.dialog).__name__ != "NoneType" and "listening on 3000" in t.screen()


def test_the_transcript_is_the_chat_of_the_sub_agent():
    t, _ = delegating()
    shown(t).click(("task", "t1")).click(("transcript", "t1"))
    assert t.model.agent.id == "t1" and t.focus == ("aside", "draft")


def test_each_card_stops_its_own():
    t, _ = busy_chat()
    t.click(("stop", "loop"))
    assert t.model.loop is None and t.model.quest.going and len(t.model.running_tasks) == 2
    token = t.model.token
    t.click(("stop", "goals"))
    assert not t.model.quest.going and token.cancelled
    t.click(("stop", COMMAND_ID))  # the harness says when it stopped
    assert t.model.commands


def test_stop_all_asks_and_a_no_stops_nothing():
    t, _ = busy_chat()
    token = t.model.token
    t.click("stop-all")
    assert "(4 tasks)" in t.screen()
    t.press("esc")
    assert t.model.loop and t.model.quest.going and not token.cancelled
    t.click("stop-all").click("yes")
    assert t.model.loop is None and not t.model.quest.going and token.cancelled


def test_stop_all_stops_what_runs_at_the_yes():
    t, run = busy_chat()
    t.click("stop-all")
    t.send(TaskEnded(run, "t1", "done", "fine"))
    t.click("yes")
    assert t.model.tasks[0].state == "done" and t.model.loop is None


def test_what_finished_is_folded_at_the_bottom():
    failed = finished("d2", state="failed", name="reviewer")
    t = shown(put(opened(), tasks=(finished(), failed)))
    screen = t.screen()
    assert "Running 0" in screen and "Finished 2" in screen and "map the code" not in screen
    assert "Stop all" not in screen
    screen = t.click("finished").screen()
    assert screen.index("reviewer") < screen.index("explorer") and "1m20s" in screen and "✓" in screen
    assert ("stop", "d1") not in [r[0] for r in t.app._last.regions]
    t.click(("task", "d1")).click(("transcript", "d1"))
    assert t.model.agent.id == "d1"


def test_goals_that_stopped_are_among_what_finished():
    t, _ = busy_chat()
    screen = t.click(("stop", "goals")).click("finished").screen()
    assert "Finished 1" in screen and "1/3" in screen
    assert "three" in t.click(("task", "goals")).screen()


def test_with_nothing_it_says_how_to_start():
    assert EMPTY.split(".")[0] in shown(opened()).screen()


def test_a_task_that_waits_for_you_says_so():
    t, run = delegating()
    request = Ask(run, "permission", "Run command?", "ls", "", (YES, NO), who="worker", task="t1")
    task = t.model.tasks[0]
    assert not asking(t.model, task)
    t.app.model = t.model.set(asks=((1, request),))
    assert asking(t.model, task) and "needs you" in shown(t.tick()).screen()


def test_each_conversation_has_its_own():
    t, _ = delegating()
    shown(t).click(("task", "t1"))
    t.press("ctrl+n")
    assert "fix the parser" not in t.screen() and "Running 0" in t.screen() and not t.model.open_cards
    t.press("alt+up")
    assert "View transcript" in t.screen()


@pytest.mark.parametrize("width", [60, 100, 160])
def test_many_long_ones_stay_in_the_width_and_draw_fast(width):
    printed = "\n".join("x" * 500 for _ in range(5000))
    tasks = tuple(Task(id=f"c{n}", name="command", title="run " * 500, command=True, output=printed,
                       started=time.monotonic(), state=RUNNING) for n in range(30))
    t = shown(opened(size=(width, 40)))
    start = time.perf_counter()
    put(t, tasks=tasks, open_cards=tuple(task.id for task in tasks))  # the first frame builds every card
    assert time.perf_counter() - start < FAST
    lines = t.screen().split("\n")
    assert all(len(line) <= width for line in lines)
    assert "■" in t.screen() and "×" in t.screen()


def test_the_side_panel_has_one_line_and_no_list():
    t, _ = busy_chat()
    screen = t.click("close-tasks").screen()
    assert screen.count("Tasks  2 running") == 1 and "npm run dev" not in screen and "look at the tests" not in screen
    assert not any(title in screen for title in ("Sub-agents", "Background", "Goals"))
