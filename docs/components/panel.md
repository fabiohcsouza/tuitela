---
description: A border with a title around other things.
---

# Panel, Box and Rule

```python preview
from tuitela import App, Model, Panel, Text


def view(m: Model):
    with Panel(title="Tasks", subtitle="2 of 5"):
        yield Text("write the docs")
        yield Text("answer the issues")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A `Panel` lights up when the focus is inside it. A `Box` does not. Both take one or more children.

```python
from tuitela import Box, Panel, Rule, Text

Panel(Text("disk almost full"), title="Warning", kind="warning")
Box(Text("quiet"), border=True, padding=1)
Rule("part")
```

## Examples

### Callouts

`kind` colors the border and title: `"info"`, `"success"`, `"warning"` or `"error"`.

```python preview
from tuitela import App, Model, Panel, Text


def view(m: Model):
    with Panel(title="Saved", kind="success"):
        yield Text("Your changes are on disk.")
    with Panel(title="Careful", kind="warning"):
        yield Text("The disk is almost full.")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Loading

`loading` fades the content and shows a spinner over it.

```python preview
from tuitela import App, Model, Panel, Text


def view(m: Model):
    with Panel(title="Repositories", loading="fetching…", height=5):
        yield Text("tuitela")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Lines

`Rule` draws a horizontal line, with a title or not.

```python preview
from tuitela import App, Model, Rule, Text


def view(m: Model):
    yield Text("above")
    yield Rule("details", align="center")
    yield Text("below")
    yield Rule(border="heavy")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

They take no keys.

## API

### Panel

<!-- api: Panel -->

Panel also takes the arguments of `Box`.

### Box

<!-- api: Box -->

### Rule

<!-- api: Rule -->
