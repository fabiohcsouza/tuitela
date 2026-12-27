---
description: Search a long list by typing a few letters.
---

# Finder

```python preview press=p,y size=60x10
from tuitela import App, Finder, FinderState, Model

FILES = ("app.py", "views.py", "models.py", "README.md", "pyproject.toml", "tests/test_app.py")


class Open(Model):
    files: FinderState = FinderState(FILES)


def view(m: Open):
    yield Finder(m.files, height=10)


app = App(Open(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The items, the query and the mark are a `FinderState`. `on_pick` gets the chosen item.

```python
from tuitela import Finder, FinderState

Finder(FinderState(("app.py", "views.py")), height=6)
```

## Examples

### Pick and preview

`preview` builds what is shown beside the marked item.

```python preview press=down size=60x8
from tuitela import App, Finder, FinderState, Model, Text

NOTES = {"groceries": "apples, bread", "trip": "book the train", "ideas": "a terminal game"}


class Notes(Model):
    notes: FinderState = FinderState(tuple(NOTES))


def show(title: str) -> Text:
    return Text(NOTES[title])


def view(m: Notes):
    yield Finder(m.notes, preview=show, height=8)


app = App(Notes(), view)

if __name__ == "__main__":
    app.run()
```

### In a box

```python preview size=50x9
from tuitela import App, Finder, FinderState, Model


class Run(Model):
    commands: FinderState = FinderState(("save", "save as", "open", "close", "quit"))


def view(m: Run):
    yield Finder(m.commands, boxed=True, placeholder="run a command…", height=9)


app = App(Run(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

`on_pick(model, value)` is called by ++enter++ or a click on the marked row. To change the items, use
`m.files.with_items(items)`.

For a finder in a dialog, use `fx.find`, in [Dialogs](dialogs.md).

## Keys

| Key                                    | What it does       |
|----------------------------------------|--------------------|
| letters                                | Filter             |
| ++up++, ++down++ or ++ctrl+p++, ++ctrl+n++ | Move the mark  |
| ++page-up++, ++page-down++             | Move a screen      |
| ++enter++                              | Pick               |

## API

<!-- api: Finder -->
