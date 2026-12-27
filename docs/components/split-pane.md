---
description: Two panes with a divider the person can move.
---

# SplitPane

```python preview size=60x7
from tuitela import App, Model, Panel, SplitPane, Text


def view(m: Model):
    yield SplitPane(Panel(Text("files"), grow=1), Panel(Text("editor"), grow=1), ratio=0.3, grow=1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`ratio` is the share of the first pane. The App keeps it while the person drags the divider.

```python
from tuitela import SplitPane, Text

SplitPane(Text("list"), Text("detail"), ratio=0.4)
```

## Examples

### Top and bottom

```python preview size=50x10
from tuitela import App, Model, Panel, SplitPane, Text


def view(m: Model):
    yield SplitPane(Panel(Text("code"), grow=1), Panel(Text("output"), grow=1), vertical=True, ratio=0.6, grow=1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Ratio in the model

With a `SplitPaneState` your code can read and set the ratio, and save it.

```python preview size=60x6
from tuitela import App, Model, Panel, SplitPane, SplitPaneState, Text


class Layout(Model):
    split: SplitPaneState = SplitPaneState(ratio=0.25, minimum=0.2, maximum=0.6)


def view(m: Layout):
    yield SplitPane(Panel(Text("menu"), grow=1), Panel(Text(f"ratio {m.split.ratio}"), grow=1), m.split, grow=1)


app = App(Layout(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

| Key                                 | What it does                                |
|-------------------------------------|---------------------------------------------|
| ++ctrl+left++, ++ctrl+right++       | Move the divider, while the focus is inside |
| ++ctrl+up++, ++ctrl+down++          | The same, with `vertical`                   |

The divider can be dragged with the mouse.

## API

<!-- api: SplitPane -->

<!-- api: SplitPaneState -->
