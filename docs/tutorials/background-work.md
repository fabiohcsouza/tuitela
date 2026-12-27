---
description: Do slow work without freezing the screen, with progress and errors.
---

# Work in the background

This tutorial builds an app that counts the lines of the Python files in a folder. Counting can take a while, so it
runs in the background and the screen keeps answering. Paste the blocks one after another into `count.py`.

## 1. The slow function

A job is a plain function. It takes plain values, not the model. A generator can report progress: each `yield` goes to
`on_progress`, and what it returns goes to `on_done`.

```python
from functools import partial
from pathlib import Path

from tuitela import App, Footer, Model, Panel, Progress, Spinner, Table, Text, Update, fx

Row = tuple[str, int]


def count(folder: str):
    files = sorted(Path(folder).glob("*.py"))
    rows = []
    for done, file in enumerate(files, 1):
        rows.append((file.name, len(file.read_text(encoding="utf-8").splitlines())))
        yield done / len(files)
    return tuple(rows)
```

## 2. The model and the job

The model knows whether a job is running and how far it is. `fx.work` starts it. Every callback gets the model and
returns the next one.

```python
class Lines(Model):
    folder: str = "."
    rows: tuple[Row, ...] = ()
    running: bool = False
    ratio: float = 0
    error: str = ""


update = Update()


def progressed(m: Lines, ratio: float) -> Lines:
    return m.set(ratio=ratio)


def counted(m: Lines, rows: tuple[Row, ...]) -> Lines:
    return m.set(rows=rows, running=False)


def failed(m: Lines, error: str) -> Lines:
    return m.set(error=error, running=False)


@update.key("r", help="count", unless="running")
def start(m: Lines):
    job = fx.work(partial(count, m.folder), name="count", on_progress=progressed, on_done=counted, on_error=failed)
    return m.set(running=True, ratio=0, error=""), job
```

`unless="running"` turns the key off, and hides it from the footer, while a job runs.

## 3. Show what happens

Show something for each state: running, failed, empty and done.

```python
def view(m: Lines):
    with Panel(title=f"Python files in {m.folder}", grow=1):
        if m.running:
            yield Spinner()
            yield Progress(m.ratio, label=True)
        elif m.error:
            yield Text(m.error, style="$error")
        else:
            yield Table(m.rows, columns=("file", "lines"), empty="press r to count", grow=1)
    yield Footer()
```

Make the app:

```python preview size=50x8
app = App(Lines(), update, view)

if __name__ == "__main__":
    app.run()
```

## Test it

`cmds=True` runs the job at once, so the test does not wait.

```python
from tuitela.testing import Tester


def test_the_files_are_counted():
    Path("one.py").write_text("a = 1\nb = 2\n", encoding="utf-8")
    t = Tester(App(Lines(), update, view), (50, 10), cmds=True)
    t.press("r")
    assert ("one.py", 2) in t.model.rows and not t.model.running
```

Run it in an empty folder: it writes `one.py`.

## Next

- [Effects and workers](../guides/effects-and-workers.md): cancel a job, run it again, timers.
