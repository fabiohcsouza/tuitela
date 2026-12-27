---
description: A trend, series over time, amounts side by side and a share of a whole.
---

# Charts

```python preview
from tuitela import App, BarChart, Model, Sparkline


def view(m: Model):
    yield Sparkline((3, 5, 4, 8, 12, 9, 14, 11, 16, 18, 15, 21))
    yield BarChart((("api", 42), ("web", 27), ("jobs", 11)))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Each chart takes its data and draws it in the room it gets. To follow live data, keep the values in your model as a
tuple and add to it.

```python
from tuitela import Sparkline

Sparkline((1, 3, 2, 5))
```

## Examples

### Lines

Several series, each with a color and a name.

```python preview
from tuitela import App, LineChart, Model

CPU = (10, 25, 40, 35, 60, 55, 70, 65, 50, 45, 30, 20)
MEMORY = (30, 32, 35, 37, 40, 41, 43, 44, 46, 47, 48, 50)


def view(m: Model):
    yield LineChart((CPU, MEMORY), colors=("$primary", "$secondary"), legend=("cpu", "memory"), height=10)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Gauge

A share of a whole, now.

```python preview
from tuitela import App, Gauge, Model, Row


def view(m: Model):
    with Row(gap=2):
        yield Gauge(0.72, label="cpu", width=20, height=8)
        yield Gauge(0.35, label="disk", width=20, height=8, style="$success")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Heatmap

A value per day, as on a contributions page, or a grid of rows.

```python preview
from datetime import date, timedelta

from tuitela import App, Heatmap, Model

DAYS = {date(2026, 1, 5) + timedelta(days=i): (i * 7) % 11 for i in range(120)}


def view(m: Model):
    yield Heatmap(DAYS)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

They take no keys.

## API

### Sparkline

<!-- api: Sparkline -->

### BarChart

<!-- api: BarChart -->

### LineChart

<!-- api: LineChart -->

### Gauge

<!-- api: Gauge -->

### Heatmap

<!-- api: Heatmap -->
