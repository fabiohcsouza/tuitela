---
description: A list of tasks with a field to add them, saved to a file.
---

# A to-do list

This tutorial builds a to-do list in four steps. Each step adds to the same file, `todo.py`: paste the blocks one
after another. A function written again in a later step replaces the earlier one.

You need tuitela installed ([Install](../install.md)). [Getting started](../getting-started.md) explains the model and
the view.

## 1. Show the tasks

A task is a `Model`. The list is a `ListState` in the app's model: it holds the items and the marked row.

```python
from tuitela import App, Field, Footer, Input, List, ListState, Model, Panel, Text, Update, fx


class Task(Model):
    title: str
    done: bool = False


class Todo(Model):
    tasks: ListState = ListState((Task("learn tuitela"), Task("write an app")))
    draft: Field = Field()


def task_row(task: Task) -> Text:
    return Text(task.title, style="strike $muted" if task.done else None)


def view(m: Todo):
    with Panel(title="To do", grow=1):
        yield List(m.tasks, render=task_row, empty="nothing to do")
    yield Footer()
```

## 2. Add a task

`Input` shows the `draft` field. `on_submit` gets what was typed, adds a task and empties the field.

```python
def add(m: Todo, title: str) -> Todo:
    if not title.strip():
        return m
    return m.set(tasks=m.tasks.add(Task(title.strip())), draft=Field())


def view(m: Todo):
    with Panel(title="To do", grow=1):
        yield List(m.tasks, render=task_row, empty="nothing to do")
    with Panel(title="New task"):
        yield Input(m.draft, placeholder="what to do", on_submit=add)
    yield Footer()
```

## 3. Check and remove

++enter++ on a task checks it. To remove one, add a shortcut to an `Update`. While the text field has the focus,
letters are text, so the shortcut uses ++ctrl+d++.

```python
update = Update()


def toggle(m: Todo, task: Task) -> Todo:
    return m.set(tasks=m.tasks.replace(task.set(done=not task.done)))


@update.key("ctrl+d", help="remove")
def remove(m: Todo) -> Todo:
    return m.set(tasks=m.tasks.remove(m.tasks.current))


def view(m: Todo):
    with Panel(title="To do", grow=1):
        yield List(m.tasks, render=task_row, on_pick=toggle, empty="nothing to do")
    with Panel(title="New task"):
        yield Input(m.draft, placeholder="what to do", on_submit=add)
    yield Footer()
```

## 4. Save and load

Reading and writing files is slow work. It goes in `fx.work`, which runs a function in the background. The function
gets plain values and returns a result; a callback then changes the model.

```python
import json
from functools import partial
from pathlib import Path

FILE = Path("todo.json")


def write(rows: list[dict]) -> None:
    FILE.write_text(json.dumps(rows), encoding="utf-8")


def read() -> list[dict]:
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else []


def save(m: Todo):
    rows = [{"title": task.title, "done": task.done} for task in m.tasks.items]
    return m, fx.work(partial(write, rows), name="save")


def loaded(m: Todo, rows: list[dict]) -> Todo:
    if not rows:
        return m
    return m.set(tasks=m.tasks.with_items(tuple(Task(**row) for row in rows)))


def add(m: Todo, title: str):
    if not title.strip():
        return m
    return save(m.set(tasks=m.tasks.add(Task(title.strip())), draft=Field()))


def toggle(m: Todo, task: Task):
    return save(m.set(tasks=m.tasks.replace(task.set(done=not task.done))))


update = Update()


@update.key("ctrl+d", help="remove")
def remove(m: Todo):
    return save(m.set(tasks=m.tasks.remove(m.tasks.current)))
```

Last, make the app. `init` is an effect that runs once at the start: here it loads the file.

```python preview press=tab,m,i,l,k,enter size=50x12
app = App(Todo(), update, view, init=fx.work(read, name="load", on_done=loaded))

if __name__ == "__main__":
    app.run()
```

Run it with `uv run todo.py`, or `python todo.py`.

## Test it

`Tester` presses keys without a terminal. `cmds=True` runs the background work at once.

```python
from tuitela.testing import Tester


def test_a_task_is_added_and_saved():
    t = Tester(App(Todo(), update, view, init=fx.work(read, name="load", on_done=loaded)), (50, 14), cmds=True)
    t.click("draft").type("buy milk").press("enter")
    assert t.model.tasks.items[-1] == Task("buy milk")
    assert "buy milk" in FILE.read_text(encoding="utf-8")
```

The test writes `todo.json` in the current folder. Run it in an empty one.

## Next

- [List](../components/list.md) has checkboxes, groups and a filter.
- [Effects and workers](../guides/effects-and-workers.md).
