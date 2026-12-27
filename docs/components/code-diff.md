---
description: Source code with colors, and the difference between two texts.
---

# Code and Diff

```python preview
from tuitela import App, Code, Model

SOURCE = "def greet(name: str) -> str:\n    return f'hello, {name}'"


def view(m: Model):
    yield Code(SOURCE)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`Code` only reads. To edit, use a [TextArea](text-area.md) with `language=`.

```python
from tuitela import Code, Diff

Code("x = 1", language="python")
Diff("x = 1\n", "x = 2\n")
```

## Examples

### Point at lines

`highlight_lines` marks lines, and `marks` puts a sign beside them.

```python preview
from tuitela import App, Code, Model

SOURCE = "total = 0\nfor price in prices:\n    total += price\nprint(totl)"


def view(m: Model):
    yield Code(SOURCE, highlight_lines={3}, marks={4: "error"})


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Difference

```python preview
from tuitela import App, Diff, Model

OLD = "name = 'app'\nport = 80\ndebug = True\n"
NEW = "name = 'app'\nport = 8080\ndebug = True\n"


def view(m: Model):
    yield Diff(OLD, NEW)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Side by side

```python preview
from tuitela import App, Diff, Model

OLD = "def area(r):\n    return 3.14 * r * r\n"
NEW = "from math import pi\n\ndef area(r):\n    return pi * r ** 2\n"


def view(m: Model):
    yield Diff(OLD, NEW, side_by_side=True)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

They take no keys. Put a long one in a [Viewport](viewport.md) to scroll it.

## API

### Code

<!-- api: Code -->

### Diff

<!-- api: Diff -->
