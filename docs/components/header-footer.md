---
description: The bars at the top and bottom of an app.
---

# Header and Footer

```python preview size=60x5
from tuitela import App, Footer, Header, Model, Text, fx


def save(m: Model):
    return m, fx.toast("saved")


def view(m: Model):
    yield Header("notes", "3 files", clock="%H:%M")
    yield Text("the page", grow=1)
    yield Footer()


app = App(Model(), {"s": save}, view)

if __name__ == "__main__":
    app.run()
```

## Usage

`Footer()` lists the active shortcuts and the keys of the focused widget. End the main view with it.

```python
from tuitela import Footer, Header

Header("app", "3 tasks", right="v1.2")
Footer()
```

## Examples

### Actions in the header

`left`, `center` and `right` take a text, a node or several.

```python preview size=60x3
from tuitela import App, Button, Header, Model, Text


def view(m: Model):
    yield Header("app", right=(Text("online", badge="success"), Button("Help")))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Solid

```python preview size=60x3
from tuitela import App, Header, Model


def view(m: Model):
    yield Header("dashboard", "production", solid=True)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Your own keys

Pass pairs of key and label to show them instead.

```python preview size=60x1
from tuitela import App, Footer, Model


def view(m: Model):
    yield Footer((("ctrl+s", "send"), ("esc", "cancel")), "draft")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### A trail

`Breadcrumbs` shows where the person is.

```python preview
from tuitela import App, Breadcrumbs, Model


def view(m: Model):
    yield Breadcrumbs(("home", "docs", "guide"))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

`Header` and `Footer` take no keys. `Breadcrumbs` with `on_pick` takes ++left++, ++right++ and ++enter++.

## API

### Header

<!-- api: Header -->

### Footer

<!-- api: Footer -->

### Breadcrumbs

<!-- api: Breadcrumbs -->
