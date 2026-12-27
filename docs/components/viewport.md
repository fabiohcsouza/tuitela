---
description: Scroll content that is taller than its room.
---

# Viewport

```python preview size=40x6
from tuitela import App, Model, Text, Viewport


def view(m: Model):
    with Viewport(grow=1, focusable=True):
        for i in range(1, 30):
            yield Text(f"line {i}")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Put anything in it. It scrolls by itself and brings the focused widget into view.

```python
from tuitela import Markdown, Viewport

Viewport(Markdown("# A long document"), grow=1)
```

`List`, `Table`, `Tree` and `Log` scroll by themselves. Do not put them in a `Viewport`.

## Examples

### Stay at the bottom

`anchor="bottom"` shows the end, as a chat does.

```python preview size=40x5
from tuitela import App, Model, Text, Viewport


def view(m: Model):
    with Viewport(grow=1, anchor="bottom"):
        for i in range(1, 20):
            yield Text(f"message {i}")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Position in the model

`offset` is the first line shown.

```python preview size=40x5
from tuitela import App, Model, Text, Viewport


class Reader(Model):
    offset: int = 10


def view(m: Reader):
    with Viewport(offset=m.offset, grow=1):
        for i in range(1, 30):
            yield Text(f"line {i}")


app = App(Reader(), view)

if __name__ == "__main__":
    app.run()
```

### Scroll sideways

`sideways=True` lets wide content move left and right.

```python preview size=40x4
from tuitela import App, Model, Text, Viewport

WIDE = "a very long line of a log that does not fit in the room " * 3


def view(m: Model):
    yield Viewport(Text(WIDE, wrap=False), sideways=True, grow=1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

| Key                              | What it does                                              |
|----------------------------------|-----------------------------------------------------------|
| ++page-up++, ++page-down++       | A screen at a time, while the focus is inside             |
| ++home++, ++end++                | Top or bottom                                             |

The wheel scrolls it. With `focusable=True` the viewport takes the focus itself, for content with nothing to focus.

## API

<!-- api: Viewport -->
