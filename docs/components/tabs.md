---
description: Pages of equal weight, one shown at a time.
---

# Tabs

```python preview
from tuitela import App, Model, Tabs, Text


def view(m: Model):
    yield Tabs(("Summary", "Notes", "History"), 0, body=Text("All is well."))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`active` is the position of the open tab. It lives in your model and changes in `on_change`.

```python
from tuitela import Model, Tabs


class Page(Model):
    tab: int = 0


def open_tab(m: Page, tab: int) -> Page:
    return m.set(tab=tab)


Tabs(("Summary", "Notes"), Page().tab, on_change=open_tab)
```

## Examples

### A page per tab

Build the body of the open tab in the view.

```python preview press=right
from tuitela import App, Model, Tabs, Text


class Page(Model):
    tab: int = 0


PAGES = ("Name and email.", "Theme and language.")


def open_tab(m: Page, tab: int) -> Page:
    return m.set(tab=tab)


def view(m: Page):
    yield Tabs(("Account", "Look"), m.tab, on_change=open_tab, body=Text(PAGES[m.tab]))


app = App(Page(), view)

if __name__ == "__main__":
    app.run()
```

### Looks

`look` is `"line"`, `"box"` or `"pill"`.

```python preview
from tuitela import App, Model, Tabs


def view(m: Model):
    yield Tabs(("One", "Two"), 0, look="line")
    yield Tabs(("One", "Two"), 0, look="box")
    yield Tabs(("One", "Two"), 0, look="pill")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### On the side

`vertical=True` stacks the tabs.

```python preview
from tuitela import App, Model, Tabs, Text


def view(m: Model):
    yield Tabs(("General", "Keys", "About"), 0, vertical=True, body=Text("Settings of the app."))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

- `on_change(model, index)`: another tab was chosen.
- `on_close(model, index)`: the close mark of a tab was clicked, with `closable=True`.

## Keys

| Key                                  | What it does                  |
|--------------------------------------|-------------------------------|
| ++left++, ++right++ or ++h++, ++l++  | Previous or next tab          |
| ++up++, ++down++ or ++k++, ++j++     | The same, with `vertical`     |

## API

<!-- api: Tabs -->
