---
description: Drive an app in a test, without a terminal.
---

# Testing

`Tester` runs the whole app: keys, focus, widgets, dialogs and toasts. Your test presses keys and checks the model or
the screen.

```python
from tuitela import App, Field, Input, Model, Text, fx
from tuitela.testing import Tester


class Guest(Model):
    name: Field = Field()
    greeting: str = ""


def greet(m: Guest, name: str):
    return m.set(greeting=f"Hello, {name}"), fx.toast("welcome")


def view(m: Guest):
    yield Input(m.name, placeholder="your name", on_submit=greet)
    yield Text(m.greeting)


def test_the_guest_is_greeted():
    t = Tester(App(Guest(), view), (40, 8))
    t.type("Ada").press("enter")
    assert t.model.greeting == "Hello, Ada"
    assert "Hello, Ada" in t.screen()
    assert "welcome" in t.toasts
```

Run it with `pytest`.

## What a test can do

| Call                    | What it does                                                     |
|-------------------------|------------------------------------------------------------------|
| `press("tab", "enter")` | Presses keys                                                     |
| `type("Ada")`           | Types text                                                       |
| `click("name")`         | Clicks the widget of that model field; `click(text="Save")` too  |
| `paste`, `scroll`, `drag`, `resize` | Does what the name says                              |
| `tick()`                | Fires each active timer once                                     |
| `model`, `screen()`     | The model, and the screen as text                                |
| `dialog`, `toasts`      | The model of the open dialog, and the messages shown             |

`Tester(app, cmds=True)` runs `fx.work` at once, inside the test.

## Snapshots

`assert_snapshot` compares a whole screen with a file. Run `TUITELA_UPDATE_SNAPSHOTS=1 pytest` to write it, and read
the file before you trust it.

```python
from pathlib import Path

from tuitela import App, Model, Text
from tuitela.testing import assert_snapshot


def view(m: Model):
    yield Text("ready")


def test_the_first_screen():
    assert_snapshot(App(Model(), view), 20, 3, Path("snapshots") / "first.txt")
```

The [Testing reference](../api/testing.md) lists every method.

## The pilot

The pilot drives the real event loop, headless or in a terminal:

```python
from tuitela import App, Model, Text


class Counter(Model):
    count: int = 0


def inc(m: Counter) -> Counter:
    return m.set(count=m.count + 1)


def view(m: Counter):
    return Text(f"value: {m.count}")


async def script(pilot):
    await pilot.press("+")
    await pilot.press("+")
    await pilot.wait_for("value: 2")


App(Counter(), {"+": inc}, view).run(autopilot=script, headless=True)  # run() returns the final model
```

## Record a tour

With `record=` and `tour=Tour()` the script runs at a human pace (`Tour(typing=0.08, step=0.6)`), and the recording
shows the pointer, a ripple on each click and the keys pressed (`pointer=False`, `captions=False` turn them off).
Without a recording the same script runs at once.

```python
from pathlib import Path

from tuitela import App, Model, Text, Tour, cast_to_svg, export_gif


def view(m: Model):
    return Text("hello")


async def script(pilot):
    await pilot.wait_for("hello")


def record() -> None:
    App(Model(), view, record="tour.cast").run(autopilot=script, headless=True, tour=Tour())
    Path("tour.svg").write_text(cast_to_svg("tour.cast"), encoding="utf-8")  # an animated SVG, nothing to install
    export_gif("tour.cast", "tour.gif")  # a GIF, through the external `agg` when it is on PATH
```

A tour file keeps the steps as data, so the recording can be made again with one command
(`uv run tuitela tour examples/tours/todo.toml`, Python 3.11 or newer):

```toml
app = "../todo.py:Todos"   # a .py file or a module, and an App or the model's class in it
size = [60, 16]
cast = "todo.cast"         # written beside the file, or in `--out DIR`
svg = "todo.svg"
steps = [
    { click = "draft" },
    { type = "buy milk" },
    { press = "enter" },
    { wait_for = "task added" },
    { screenshot = "todo-added.svg" },
]

[tour]
step = 0.6
```

Steps: `type`, `press` (a key or a list), `click` and `hover` (an id, or a list such as `["todos", 0]`), `wait_for`,
`pause` and `screenshot`.
