---
description: Text with colors and styles, and Markdown-like markup.
---

# Text

```python preview
from tuitela import App, Model, Text, markup


def view(m: Model):
    yield Text(("tuitela", "bold $primary"), " tasks", style="$muted")
    yield markup("value: [bold $success]42[/]")
    yield Text("new", badge="success")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A part is a string, or a `(string, style)` pair. A style is words such as `"bold"`, `"italic"`, `"underline"`, a color
and `on` a color. A color that starts with `$` comes from the theme. See [Styling and themes](../guides/styling.md).

```python
from tuitela import Text, markup

Text("saved", style="bold $success")
markup("[italic]draft[/]")
```

## Examples

### Alignment and wrapping

Long text wraps. `align` places it and `wrap=False` cuts it.

```python preview size=40x5
from tuitela import App, Model, Text


def view(m: Model):
    yield Text("A sentence that is too long for one line goes on the next one.")
    yield Text("to the right", align="right")
    yield Text("This one is cut at the edge instead of wrapping onto a new line.", wrap=False)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Badges

```python preview
from tuitela import App, Model, Row, Text


def view(m: Model):
    with Row(gap=1):
        yield Text("default", badge="default")
        yield Text("primary", badge="primary")
        yield Text("warning", badge="warning")
        yield Text("error", badge="error")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### A bulleted list

```python preview
from tuitela import App, Bullets, Model


def view(m: Model):
    yield Bullets(("install", "write the view", ("state", "widgets"), "run"), marker="1.")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

Text takes no keys.

## API

<!-- api: Text -->

<!-- api: Bullets -->
