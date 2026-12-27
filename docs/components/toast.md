---
description: A short message that goes away by itself.
---

# Toast

```python preview press=enter size=60x8
from tuitela import App, Button, Model, Row, fx


def save(m: Model):
    return m, fx.toast("saved", "success")


def view(m: Model):
    with Row():
        yield Button("Save", on_click=save)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Return `fx.toast` from a handler. A call that is not returned shows nothing.

```python
from tuitela import Model, fx


def save(m: Model):
    return m, fx.toast("saved", "success")
```

## Examples

### Kinds and titles

`kind` is `"info"`, `"success"`, `"warning"` or `"error"`.

```python preview press=enter size=60x14
from tuitela import App, Button, Model, Row, fx


def notify(m: Model):
    return m, [
        fx.toast("build finished", "success", title="CI"),
        fx.toast("disk at 90%", "warning"),
        fx.toast("cannot reach the server", "error"),
    ]


def view(m: Model):
    with Row():
        yield Button("Notify", on_click=notify)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Stay longer

`seconds` is how long it is shown. The default is 3.

```python preview press=enter size=60x8
from tuitela import App, Button, Model, Row, fx


def warn(m: Model):
    return m, fx.toast("read this before you go on", "warning", seconds=10)


def view(m: Model):
    with Row():
        yield Button("Continue", on_click=warn)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

To check a toast in a test, look at `t.toasts`: see [Testing](../guides/testing.md).

## Keys

A toast takes no keys.

## API

<!-- api: fx.toast -->
