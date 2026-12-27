---
description: Draw your own shapes, or a chart with axes.
---

# Canvas and Plot

```python preview
from tuitela import App, Model, Plot

XS = (0, 1, 2, 3, 4, 5, 6)


def view(m: Model):
    plot = Plot(title="requests", height=12).line(XS, (2, 5, 4, 8, 7, 11, 10), label="today")
    yield plot.line(XS, (1, 2, 4, 4, 6, 6, 8), label="yesterday", color="$warning")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Each method of a `Canvas` or a `Plot` returns a new one, so calls chain.

```python
from tuitela import Canvas, Plot

Canvas(20, 5).line(0, 0, 39, 19, "$primary")
Plot(title="cpu").line((0, 1, 2), (10, 40, 30), label="cpu")
```

A `Canvas` of 20 by 5 cells has 40 by 20 dots: each cell holds 2 by 4 braille dots.

## Examples

### Shapes

```python preview
from tuitela import App, Canvas, Model


def view(m: Model):
    yield Canvas(40, 8).line(0, 0, 79, 31, "$primary").circle(40, 16, 14, "$warning")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Blocks

`mode="block"` draws half blocks instead of braille.

```python preview
from tuitela import App, Canvas, Model


def view(m: Model):
    yield Canvas(20, 4, mode="block").fill_rect(0, 0, 8, 8, "$success").fill_rect(10, 2, 8, 6, "$error")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Points

```python preview
from tuitela import App, Model, Plot

XS = tuple(range(20))


def view(m: Model):
    yield Plot(title="latency", height=10).scatter(XS, tuple((x * 13) % 17 for x in XS))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

They take no keys.

## API

### Canvas

<!-- api: Canvas -->

### Plot

<!-- api: Plot -->
