---
description: How far a job is, or that it is still going.
---

# Progress, Spinner and Stepper

```python preview
from tuitela import App, Model, Progress, Spinner, Stepper


def view(m: Model):
    yield Progress(0.62, label=True)
    yield Spinner()
    yield Stepper(("Account", "Address", "Payment"), 1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Use `Progress` when the length of the work is known, and `Spinner` when it is not.

```python
from tuitela import Progress, Spinner

Progress(0.4, label=True)
Spinner()
```

A spinner turns by itself. Show it only while something runs: see [Effects and workers](../guides/effects-and-workers.md).

## Examples

### Stacked and colored

`stack` adds parts after the filled one. `gradient` colors it.

```python preview
from tuitela import App, Model, Progress


def view(m: Model):
    yield Progress(0.5, stack=((0.2, "$warning"), (0.1, "$error")))
    yield Progress(0.8, gradient=("$primary", "$success"))
    yield Progress(0.3, look="line", label=True)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Several tasks

A `Task` has a name, what is done and the total. `columns` picks what each row shows.

```python preview
from tuitela import App, Model, Progress, Task


def view(m: Model):
    tasks = (Task("download", 7, 10), Task("extract", 2, 8))
    yield Progress(tasks, columns=("name", "bar", "count", "percent"))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Steps

With `on_change`, a click or ++left++ and ++right++ move between steps.

```python preview press=right
from tuitela import App, Model, Stepper


class Order(Model):
    step: int = 0


def go_to(m: Order, step: int) -> Order:
    return m.set(step=step)


def view(m: Order):
    yield Stepper(("Cart", "Address", "Payment"), m.step, on_change=go_to)


app = App(Order(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

`Progress` and `Spinner` take no keys. `Stepper` with `on_change` takes ++left++, ++right++ or ++h++, ++l++.

## API

### Progress

<!-- api: Progress -->

### Spinner

<!-- api: Spinner -->

### Stepper

<!-- api: Stepper -->
