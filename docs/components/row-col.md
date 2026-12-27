---
description: Put things side by side or one above the other.
---

# Row and Col

```python preview
from tuitela import App, Col, Model, Panel, Row, Text


def view(m: Model):
    with Row(gap=1):
        with Panel(title="left", grow=1):
            yield Text("one")
        with Panel(title="right", grow=2):
            yield Text("two")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A view that yields is already a column. Open a container with `with`, or pass the children as arguments. Not both.

```python
from tuitela import Col, Row, Text

Row(Text("a"), Text("b"), gap=2)
Col(Text("a"), Text("b"))
```

## Examples

### Share the room

`grow` shares what is left, in the given proportion. `width` fixes it.

```python preview
from tuitela import App, Model, Row, Text


def view(m: Model):
    with Row(gap=1):
        yield Text("fixed 12", width=12, style="$bg on $primary")
        yield Text("grow 1", grow=1, style="$bg on $success")
        yield Text("grow 2", grow=2, style="$bg on $warning")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Justify

`justify` places the children along the row: `"start"`, `"center"`, `"end"` or `"between"`.

```python preview
from tuitela import App, Button, Model, Row


def view(m: Model):
    with Row(gap=2, justify="end"):
        yield Button("Cancel")
        yield Button("Save", variant="primary")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Chips that wrap

`Wrap` moves what does not fit to the next line.

```python preview size=40x3
from tuitela import App, Model, Text, Wrap

TAGS = ("python", "terminal", "elm", "widgets", "themes", "tests", "charts", "tables")


def view(m: Model):
    yield Wrap(*(Text(tag, badge="default") for tag in TAGS))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### In the middle

`Center` centers its child. `Align` places it at a side.

```python preview size=40x5
from tuitela import App, Center, Model, Text


def view(m: Model):
    yield Center(Text("in the middle"), grow=1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

Containers take no keys.

## API

### Row

<!-- api: Row -->

### Col

<!-- api: Col -->

### Wrap

<!-- api: Wrap -->

### Center and Align

<!-- api: Center -->

<!-- api: Align -->
