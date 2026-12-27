---
description: A section that opens and closes.
---

# Collapsible

```python preview
from tuitela import App, Collapsible, Model, Text


def view(m: Model):
    yield Collapsible("Details", Text("Built at 10:42, 3 warnings."), open=True)
    yield Collapsible("Environment", Text("PATH=/usr/bin"))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The first argument is the title, the others the content. The App keeps it open or closed.

```python
from tuitela import Collapsible, Text

Collapsible("Details", Text("more"))
```

## Examples

### State in the model

With a `bool` and `on_toggle`, your code knows what is open.

```python preview press=enter
from tuitela import App, Collapsible, Model, Text


class Help(Model):
    shown: bool = False


def show(m: Help, is_open: bool) -> Help:
    return m.set(shown=is_open)


def view(m: Help):
    yield Collapsible("What is this?", Text("A demo of a section."), open=m.shown, on_toggle=show)
    yield Text(f"shown: {m.shown}", style="$muted")


app = App(Help(), view)

if __name__ == "__main__":
    app.run()
```

### A summary

`summary` says what is inside while it is closed.

```python preview
from tuitela import App, Collapsible, Model, Text


def view(m: Model):
    yield Collapsible("Tests", Text("all 128 passed"), summary="128 passed")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

`on_toggle(model, is_open)` is called after each change. Two sections with the same title need different `key=`.

## Keys

| Key                  | What it does      |
|----------------------|-------------------|
| ++enter++, ++space++ | Open or close     |

A click on the title does the same.

## API

<!-- api: Collapsible -->
