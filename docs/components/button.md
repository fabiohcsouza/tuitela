---
description: A label that runs a function when it is pressed.
---

# Button

```python preview
from tuitela import App, Button, Model, Row


class Draft(Model):
    saved: int = 0


def save(m: Draft) -> Draft:
    return m.set(saved=m.saved + 1)


def view(m: Draft):
    with Row(gap=2):
        yield Button("Save", variant="primary", on_click=save)
        yield Button("Cancel")


app = App(Draft(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`on_click` takes a named function. It gets the model and returns the next one.

```python
from tuitela import Button, Model


class Draft(Model):
    saved: bool = False


def save(m: Draft) -> Draft:
    return m.set(saved=True)


Button("Save", on_click=save)
```

## Examples

### Variants

`variant` picks the color: `"default"`, `"primary"`, `"success"`, `"warning"` or `"error"`.

```python preview
from tuitela import App, Button, Model, Row


def view(m: Model):
    with Row(gap=1):
        yield Button("default")
        yield Button("primary", variant="primary")
        yield Button("success", variant="success")
        yield Button("warning", variant="warning")
        yield Button("error", variant="error")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Solid

A button without focus is text between brackets. `solid=True` makes it a block of color.

```python preview
from tuitela import App, Button, Model, Row


def view(m: Model):
    with Row(gap=2):
        yield Button("Save", variant="primary", solid=True)
        yield Button("Delete", variant="error", solid=True)
        yield Button("Later", solid=True)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### One function for many buttons

`value=` is passed to the function, so one function serves a whole list.

```python preview
from tuitela import App, Button, Model, Row, Text, remove_at


class Basket(Model):
    items: tuple[str, ...] = ("apples", "pears", "figs")


def remove(m: Basket, i: int) -> Basket:
    return m.set(items=remove_at(m.items, i))


def view(m: Basket):
    for i, name in enumerate(m.items):
        with Row(gap=2):
            yield Text(name, width=10)
            yield Button("Remove", on_click=remove, value=i)


app = App(Basket(), view)

if __name__ == "__main__":
    app.run()
```

### A link

`link=` makes a link that the terminal opens itself. Only `http`, `https` and `mailto` addresses are accepted.

```python preview
from tuitela import App, Button, Model


def view(m: Model):
    yield Button("tuitela on GitHub", link="https://github.com/fabiohcsouza/tuitela")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

| Key                  | What it does                        |
|----------------------|-------------------------------------|
| ++enter++, ++space++ | Press the button that has the focus |
| ++tab++              | Move to the next widget             |

A click presses it too.

## API

<!-- api: Button -->

`**layout` is what every widget takes: `width`, `height`, `grow`, `id` and the like. See [Layout](../api/layout.md)
for containers and the [Button reference](../api/input.md) for the docstring.
