---
description: Ask a question, show a message or let the person pick something.
---

# Dialogs

A dialog is an effect: return it from a handler. The answer comes back in a callback.

```python preview press=enter size=60x14
from tuitela import App, Button, Model, Row, Text, fx


class Files(Model):
    deleted: bool = False


def delete(m: Files) -> Files:
    return m.set(deleted=True)


def ask(m: Files):
    return m, fx.confirm("Delete report.txt?", yes="Delete", danger=True, on_yes=delete)


def view(m: Files):
    with Row():
        yield Button("Delete", variant="error", on_click=ask)
    yield Text(f"deleted: {m.deleted}", style="$muted")


app = App(Files(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`fx.confirm`, `fx.alert`, `fx.prompt` and `fx.choose` cover most questions. An effect does nothing until a handler
returns it.

```python
from tuitela import Model, fx


class Note(Model):
    title: str = ""


def rename(m: Note, title: str) -> Note:
    return m.set(title=title)


def ask_name(m: Note):
    return m, fx.prompt("New title?", text=m.title, on_submit=rename)
```

## Examples

### Ask for a text

```python preview press=enter size=60x12
from tuitela import App, Button, Model, Row, fx


def ask(m: Model):
    return m, fx.prompt("Name of the project?", placeholder="my-app")


def view(m: Model):
    with Row():
        yield Button("New project", on_click=ask)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### One of a few

`fx.choose` calls `on_pick` with the chosen option.

```python preview press=enter size=60x12
from tuitela import App, Button, Model, Row, fx


class Close(Model):
    answer: str = ""


def answer(m: Close, option: str) -> Close:
    return m.set(answer=option)


def ask(m: Close):
    return m, fx.choose("The file changed. What now?", ("Save", "Discard", "Keep editing"), on_pick=answer)


def view(m: Close):
    with Row():
        yield Button("Close", on_click=ask)


app = App(Close(), view)

if __name__ == "__main__":
    app.run()
```

### A command palette

`fx.find` searches a list in a dialog.

```python preview press=enter size=60x14
from tuitela import App, Button, Model, Row, fx

COMMANDS = ("open file", "save all", "close tab", "reload")


def palette(m: Model):
    return m, fx.find(COMMANDS, title="Commands")


def view(m: Model):
    with Row():
        yield Button("Commands", on_click=palette)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Ready dialogs

| Effect                              | For                                    |
|-------------------------------------|----------------------------------------|
| `fx.confirm`                        | Yes or no                              |
| `fx.alert`                          | A message to read                      |
| `fx.prompt`                         | One line of text                       |
| `fx.choose`                         | One of a few answers                   |
| `fx.find`                           | One of many, with search               |
| `fx.pick_file`, `fx.pick_date`      | A file, a date                         |
| `fx.pick_color`, `fx.pick_theme`    | A color, a theme                       |
| `fx.settings`                       | Preferences, with `Setting`            |
| `fx.push`                           | A screen or dialog of your own         |

For a dialog drawn by your own view, see [Modal](modal.md).

## Keys

| Key        | What it does                            |
|------------|-----------------------------------------|
| ++escape++ | Close the dialog without an answer      |
| ++tab++    | Move between the buttons and fields     |
| ++enter++  | Press the button that has the focus     |

## API

### confirm

<!-- api: fx.confirm -->

### prompt

<!-- api: fx.prompt -->

### choose

<!-- api: fx.choose -->

### alert

<!-- api: fx.alert -->

The others are in the [Effects reference](../api/fx.md).
