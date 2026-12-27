---
description: A list of commands, with submenus.
---

# Menu

```python preview
from tuitela import App, Menu, MenuItem, Model

ITEMS = (MenuItem("Open", "ctrl+o"), MenuItem("Save", "ctrl+s"), None, MenuItem("Delete", disabled=True))


def view(m: Model):
    yield Menu(ITEMS, width=24)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

For a menu the person moves in, keep a `MenuState` in the model. `on_pick` gets the label.

```python
from tuitela import Menu, MenuState

Menu(MenuState(items=("Open", "Save", None, "Quit")))
```

## Examples

### Pick an item

```python preview press=down,enter
from tuitela import App, Menu, MenuState, Model, Text


class Editor(Model):
    menu: MenuState = MenuState(items=("Open", "Save", None, "Quit"))
    last: str = ""


def run(m: Editor, label: str) -> Editor:
    return m.set(last=label)


def view(m: Editor):
    yield Menu(m.menu, on_pick=run, width=20)
    yield Text(f"picked: {m.last}", style="$muted")


app = App(Editor(), view)

if __name__ == "__main__":
    app.run()
```

### A menu bar

`horizontal=True` draws one line. A submenu opens below.

```python preview press=enter size=40x8
from tuitela import App, Menu, MenuState, Model


class Editor(Model):
    bar: MenuState = MenuState(items=(("File", ("Open", "Save")), ("Help", ("About",))), horizontal=True)


def view(m: Editor):
    yield Menu(m.bar)


app = App(Editor(), view)

if __name__ == "__main__":
    app.run()
```

### A menu on demand

`fx.menu` opens one over the screen, next to a widget or at a point.

```python preview press=enter size=40x9
from tuitela import App, Button, MenuItem, Model, Row, fx


def options(m: Model):
    return m, fx.menu((MenuItem("Rename"), MenuItem("Duplicate"), MenuItem("Delete")), at=(0, 1))


def view(m: Model):
    with Row():
        yield Button("Options", on_click=options)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

| Key                                 | What it does                   |
|-------------------------------------|--------------------------------|
| ++up++, ++down++ or ++k++, ++j++    | Move                           |
| ++enter++, ++right++                | Open a submenu or pick         |
| ++escape++, ++left++                | Close the submenu              |

In a horizontal bar, ++left++ and ++right++ move and ++down++ opens.

## API

<!-- api: Menu -->

<!-- api: MenuItem -->
