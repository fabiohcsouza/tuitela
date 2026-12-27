---
description: How to arrange a screen.
---

# Layout

A view returns a tree. Yielded nodes are stacked from top to bottom. To put things elsewhere, open a container.

```python preview size=60x10
from tuitela import App, Footer, Header, Model, Panel, Row, Text


def view(m: Model):
    yield Header("mail", "3 unread")
    with Row(gap=1, grow=1):
        with Panel(title="Folders", width=18):
            yield Text("inbox\nsent\ndrafts")
        with Panel(title="Inbox", grow=1):
            yield Text("Ada: the meeting moved to Friday")
    yield Footer()


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Size

A widget is as big as its content. Three arguments change that, and every widget takes them:

- `grow=1`: take the room that is left. Give it to the one part that should fill the screen.
- `width=` and `height=`: a fixed number of cells.
- `gap=`, on a container: empty cells between the children.

## Which container

| You want                                      | Use                                            |
|-----------------------------------------------|------------------------------------------------|
| Side by side, or stacked                      | [Row and Col](../components/row-col.md)        |
| A header, a footer or a sidebar around a body | [Dock](../components/dock.md)                  |
| Cards in columns                              | [Grid](../components/grid.md)                  |
| Two panes the person resizes                  | [SplitPane](../components/split-pane.md)       |
| Content taller than the room                  | [Viewport](../components/viewport.md)          |
| A border with a title                         | [Panel](../components/panel.md)                |
| Pages of equal weight                         | [Tabs](../components/tabs.md)                  |
| A window over the page                        | [Modal](../components/modal.md)                |

## Narrow screens

`Fit` draws the child whose minimum width fits the room.

```python
from tuitela import Fit, Text

Fit({0: Text("narrow"), 80: Text("wide, with more detail")})
```

## Split the view

A big view is easier to read as functions. Each takes what it draws.

```python
from tuitela import App, Model, Panel, Text


def sidebar(folders: tuple[str, ...]):
    with Panel(title="Folders", width=18):
        for name in folders:
            yield Text(name)


def view(m: Model):
    yield from sidebar(("inbox", "sent"))


App(Model(), view)
```

Check a screen at 80 by 24: many terminals open at that size. [Testing](testing.md)
shows how to do it in a test.
