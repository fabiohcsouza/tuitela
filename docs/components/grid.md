---
description: Cells in columns, filled row by row.
---

# Grid

```python preview
from tuitela import App, Grid, Model, Panel, Text


def view(m: Model):
    with Grid(columns=3):
        for name in ("cpu", "memory", "disk", "network", "jobs", "users"):
            yield Panel(Text("ok"), title=name)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`columns` is a number of equal columns, or a text such as `"20 2fr 1fr"`: a fixed width, then shares of the rest.

```python
from tuitela import Grid, Text

Grid(Text("a"), Text("b"), columns="10 1fr")
```

## Examples

### Fit as many as you can

`min_cell` makes as many columns of that width as fit.

```python preview size=50x9
from tuitela import App, Grid, Model, Panel, Text


def view(m: Model):
    with Grid(min_cell=16):
        for i in range(6):
            yield Panel(Text(f"card {i}"))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### A wide cell

`Span` puts one cell over several columns or rows.

```python preview
from tuitela import App, Grid, Model, Panel, Span, Text


def view(m: Model):
    with Grid(columns=3):
        yield Span(Panel(Text("a chart"), title="traffic"), cols=2)
        yield Panel(Text("12%"), title="errors")
        yield Panel(Text("3"), title="jobs")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Fixed and shared widths

```python preview
from tuitela import App, Grid, Model, Panel, Text


def view(m: Model):
    with Grid(columns="14 2fr 1fr"):
        yield Panel(Text("menu"))
        yield Panel(Text("page"))
        yield Panel(Text("notes"))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

A grid takes no keys.

## API

<!-- api: Grid -->

<!-- api: Span -->
