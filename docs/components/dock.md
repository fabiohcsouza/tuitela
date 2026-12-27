---
description: A header, a footer and sidebars around a body.
---

# Dock

```python preview size=60x12
from tuitela import App, Dock, Footer, Header, Model, Panel, Text


def view(m: Model):
    yield Dock(
        Panel(Text("the page"), grow=1),
        top=Header("app", "3 tasks"),
        left=Panel(Text("menu"), width=16),
        bottom=Footer((("q", "quit"),)),
        grow=1,
    )


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The body fills what the edges leave. `top` and `bottom` take the whole width. `left` and `right` sit between them.

```python
from tuitela import Dock, Text

Dock(Text("body"), top=Text("title"), bottom=Text("status"))
```

## Examples

### A status line

```python preview size=50x7
from tuitela import App, Dock, Model, Panel, Text


def view(m: Model):
    yield Dock(Panel(Text("editing app.py"), grow=1), bottom=Text("line 12, col 4", style="$muted"), grow=1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Two sidebars

```python preview size=60x7
from tuitela import App, Dock, Model, Panel, Text


def view(m: Model):
    yield Dock(Panel(Text("page"), grow=1), left=Panel(Text("files"), width=14),
               right=Panel(Text("outline"), width=14), gap=(0, 1), grow=1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

A dock takes no keys.

## API

<!-- api: Dock -->
