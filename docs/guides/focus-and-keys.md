---
description: Where a key goes, and how to bind your own.
---

# Focus and keys

One widget has the focus. It gets each key first. ++tab++ and ++shift+tab++ move the focus, and a click does too. The
App keeps it: it is not part of your model.

## Shortcuts

An `Update` binds keys to functions. `help=` puts a key in the `Footer()`.

```python preview press=+,+ size=40x4
from tuitela import App, Footer, Model, Text, Update


class Count(Model):
    n: int = 0

    @property
    def positive(self) -> bool:
        return self.n > 0


update = Update()


@update.key("+", help="add")
def add(m: Count) -> Count:
    return m.set(n=m.n + 1)


@update.key("-", help="subtract", when="positive")
def subtract(m: Count) -> Count:
    return m.set(n=m.n - 1)


def view(m: Count):
    yield Text(f"{m.n}")
    yield Footer()


app = App(Count(), update, view)

if __name__ == "__main__":
    app.run()
```

`when=` and `unless=` take the name of a field or a property. While the shortcut is off, the footer hides it.

## A widget takes its keys first

While a text field has the focus, letters are text, so a shortcut on `d` does not run. Two ways out:

- Use a `ctrl+` key.
- Pass `keep=True`, and the shortcut wins over the widget.

```python
from tuitela import Model, Update

update = Update()


@update.key("ctrl+w", help="close", keep=True)
def close(m: Model) -> Model:
    return m
```

## Keys of the App

| Key        | What it does                                      |
|------------|---------------------------------------------------|
| ++q++, ++ctrl+c++ | Quit, when nothing else takes them         |
| ++ctrl+t++ | Pick a theme                                      |
| ++ctrl+p++ | Search and run a shortcut                         |
| ++question++ | Show all the shortcuts                          |

Change or turn them off with `AppKeys`.

```python
from tuitela import App, AppKeys, Model, Text


def view(m: Model):
    yield Text("press ctrl+q to quit")


App(Model(), view, keys=AppKeys(quit=("ctrl+q",), palette=None))
```

## Move the focus from code

Return `fx.focus("draft")`, with the name of the model field whose widget should take it, or `fx.focus_next()`.

```python
from tuitela import Model, fx


def new_task(m: Model):
    return m, fx.focus("draft")
```
