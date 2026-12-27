---
description: A window over a darkened page, drawn by your view.
---

# Modal

```python preview size=60x10
from tuitela import App, Button, Layers, Modal, Model, Row, Text


def view(m: Model):
    yield Layers(
        Text("the page behind", grow=1),
        Modal(Text("Your session ends in one minute."), Row(Button("Stay", variant="primary"), justify="center"),
              title="Session"),
        grow=1,
    )


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`Layers` draws its children on top of each other. A `Modal` darkens what is under it. Show it only while your model
says so.

```python
from tuitela import Layers, Modal, Text

Layers(Text("page"), Modal(Text("hello"), title="Window", width=40))
```

For a question with an answer, use the [dialogs](dialogs.md): they handle focus and ++escape++ for you.

## Examples

### Open and close

```python preview press=enter size=60x10
from tuitela import App, Button, Layers, Modal, Model, Row, Text


class Page(Model):
    open: bool = False


def show(m: Page) -> Page:
    return m.set(open=True)


def hide(m: Page) -> Page:
    return m.set(open=False)


def view(m: Page):
    page = Row(Button("About", on_click=show))
    window = None
    if m.open:
        close = Row(Button("Close", on_click=hide), justify="center")
        window = Modal(Text("tuitela demo"), close, title="About", width=30)
    yield Layers(page, window, grow=1)


app = App(Page(), view)

if __name__ == "__main__":
    app.run()
```

### A dialog of your own

`fx.push` with `modal=True` opens a view with its own model. `fx.pop` closes it and hands a value to `on_close`.

```python preview press=enter size=60x10
from tuitela import App, Button, Modal, Model, Row, Text, fx


class Ask(Model):
    pass


def pick(m: Ask, color: str):
    return m, fx.pop(color)


def ask_view(m: Ask):
    with Modal(title="Color", width=30):
        with Row(gap=2, justify="center"):
            yield Button("red", on_click=pick, value="red")
            yield Button("blue", on_click=pick, value="blue")


class Home(Model):
    color: str = "none"


def chosen(m: Home, color: str) -> Home:
    return m.set(color=color)


def open_colors(m: Home):
    return m, fx.push(Ask(), ask_view, on_close=chosen, modal=True)


def view(m: Home):
    with Row():
        yield Button("Pick a color", on_click=open_colors)
    yield Text(f"color: {m.color}", style="$muted")


app = App(Home(), view)

if __name__ == "__main__":
    app.run()
```

### A tooltip

`Tooltip` shows a short text under a widget while the mouse is over it. The app needs `App(hover=True)`.

```python preview size=60x4
from tuitela import App, Button, Model, Row, Tooltip


def view(m: Model):
    yield Row(Tooltip(Button("Save"), "writes the file", show=True))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

A `Modal` takes no keys by itself. In a dialog opened with `fx.push`, ++escape++ closes it.

## API

### Modal

<!-- api: Modal -->

### Layers

<!-- api: Layers -->

### Tooltip

<!-- api: Tooltip -->
