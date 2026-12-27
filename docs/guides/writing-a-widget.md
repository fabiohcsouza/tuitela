---
description: Build your own component, drawing or focusable widget.
---

# Writing a widget

Try an option of an existing widget first. When none fits, there are three kinds, from the simplest:

| Base        | What you write               | For                                     |
|-------------|------------------------------|-----------------------------------------|
| `Component` | `build()`                    | A tree made of nodes you already have   |
| `Node`      | `_measure` and `_render`     | Drawing cells yourself                  |
| `Widget`    | the two above and `react`    | Something with focus and callbacks      |

All of them come from `tuitela.widget`. A node never changes once built: a view returns new ones.

## A component

```python
from tuitela import Panel, Text, render
from tuitela.widget import Component


class Card(Component):
    def __init__(self, title: str, value: str, **layout) -> None:
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold"), title=self.title)


assert "42" in "\n".join(render(Card("users", "42"), 20, 3).lines())
```

## Drawing with a node

`_measure` says how many cells the node wants, given the widest it can be. `_render` puts them in the buffer.
`frame_now(buf, fps)` reads the App's clock and asks for the next frame, so an animation needs nothing in your model.

```python
from tuitela import render
from tuitela.widget import Node, frame_now


class Blink(Node):
    """A dot that blinks."""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf, rect) -> None:
        dot = "●" if frame_now(buf, 2) % 2 == 0 else " "
        buf.put(rect.x, rect.y, dot, self.style.cell, rect)


assert render(Blink(style="$warning"), 1, 1).lines() == ["●"]
```

## A widget with focus and callbacks

A `Widget` passes its callbacks in `on`, says in `handles` which messages it takes, and returns the events in
`react`. The App calls `on_<name>` with each value. Read `self.focused` to draw the focus.

```python
from tuitela import App, Model, Style
from tuitela.testing import Tester
from tuitela.widget import Widget


class Stars(Widget):
    """A rating from 1 to 5: left and right change it."""

    __slots__ = ("count",)

    def __init__(self, count: int, *, on_change=None, **layout) -> None:
        super().__init__(on={"change": on_change}, **layout)
        self.count = count

    def handles(self, msg) -> bool:
        return getattr(msg, "name", None) in ("left", "right")

    def react(self, msg):
        step = 1 if msg.name == "right" else -1
        return None, (("change", max(1, min(5, self.count + step))),)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 5, 1

    def _render(self, buf, rect) -> None:
        style = Style(fg="$primary" if self.focused else "$muted")
        buf.put(rect.x, rect.y, "★" * self.count + "☆" * (5 - self.count), style.cell, rect)


class Review(Model):
    stars: int = 3


def rate(m: Review, stars: int) -> Review:
    return m.set(stars=stars)


def view(m: Review):
    return Stars(m.stars, on_change=rate)


t = Tester(App(Review(), view), (20, 3))
t.press("right", "right", "right")
assert t.model.stars == 5
```

This one keeps no state: its value is in your model, like `Checkbox` and `Switch`. A widget with more to remember
(a cursor, a scroll position) takes a state, a `Model` with `handles(msg)` and `handle(msg)`, that lives in your
model and is passed as `state=`. `List` and `ListState` are the one to read.

## Test it

Test through the whole App with [`Tester`](testing.md), as above. `render` draws a node alone.

The full list of names is in [Writing a widget](../api/widget.md).
