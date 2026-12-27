---
description: What the App already does for speed, and what you can do for long lists.
---

# Performance

Only the cells that changed are written, inside one synchronized update. When a band of rows scrolls, the terminal
moves it and only the new rows are sent. A flood of messages from a worker is drawn at most 30 times a second, while
keys still draw at once.

## Large data

`List`, `Table`, `Tree` and `Log` draw only the visible rows. The modal editor and `TextArea` read only the lines on
screen, Markdown is parsed by block and cached, and a `Viewport` draws only its window.

## Cache parts of a view

`each(items, fn, *shared)` builds one subtree per item and reuses it while the item (and `shared`) stay equal.
`lazy(fn, *args)` does the same for one expensive part of a view. A built node never changes, which is what makes
these caches safe.

```python
from tuitela import App, Col, Model, Text, Viewport, each, lazy


class Feed(Model):
    lines: tuple[str, ...] = tuple(f"message {i}" for i in range(10_000))
    compact: bool = False


def line_view(line: str, compact: bool):
    return Text(line if compact else f"· {line}")


def summary(count: int):
    return Text(f"{count:,} messages", style="$muted")


def feed_view(m: Feed):
    return Col(lazy(summary, len(m.lines)), Viewport(Col(*each(m.lines, line_view, m.compact)), grow=1))


App(Feed(), feed_view).run()
```

## Measure

Run any app with `TUITELA_PROFILE=1`: it prints per-frame times by phase (view, render, diff, write) when the app
ends. `App(meter=True)` with a `FrameMeter()` in the view shows the same numbers live.

![The stress example: every load at once with the frame meter](../../assets/images/stress.svg)
