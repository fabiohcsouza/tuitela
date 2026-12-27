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
