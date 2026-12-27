---
description: A column of items with one marked, that scrolls by itself.
---

# List

```python preview
from tuitela import App, List, Model


def view(m: Model):
    yield List(("apples", "bread", "coffee"), height=3)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`on_pick` gets the chosen item. With a plain tuple the App keeps the marked row.

```python
from tuitela import List, Model


class Shop(Model):
    last: str = ""


def pick(m: Shop, item: str) -> Shop:
    return m.set(last=item)


List(("apples", "bread"), on_pick=pick)
```

## Examples

### Your own items

Keep a `ListState` in the model to add, remove and change items. `render` returns the line of an item.

```python preview press=enter
from tuitela import App, List, ListState, Model, Text


class Task(Model):
    title: str
    done: bool = False


class Tasks(Model):
    tasks: ListState = ListState((Task("write the docs"), Task("ship it")))


def toggle(m: Tasks, task: Task) -> Tasks:
    return m.set(tasks=m.tasks.replace(task.set(done=not task.done)))


def row(task: Task) -> Text:
    mark = "✓" if task.done else " "
    return Text(f"{mark} {task.title}")


def view(m: Tasks):
    yield List(m.tasks, render=row, on_pick=toggle, height=4)


app = App(Tasks(), view)

if __name__ == "__main__":
    app.run()
```

### Check several

`multi=True` puts a box on each item.

```python preview press=space,down,down,space
from tuitela import App, List, Model, Text


class Setup(Model):
    chosen: tuple[str, ...] = ()


def choose(m: Setup, items: tuple[str, ...]) -> Setup:
    return m.set(chosen=items)


def view(m: Setup):
    yield List(("python", "rust", "go"), multi=True, on_change=choose, height=3)
    yield Text(f"chosen: {', '.join(m.chosen)}", style="$muted")


app = App(Setup(), view)

if __name__ == "__main__":
    app.run()
```

### Groups and a filter

A `ListGroup` is a header and `None` a line. `filter=True` adds a line to type in.

```python preview size=40x9
from tuitela import App, List, ListGroup, Model

FOOD = (ListGroup("Fruit"), "apple", "pear", None, ListGroup("Roots"), "carrot", "leek")


def view(m: Model):
    yield List(FOOD, filter=True, height=9)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Nothing to show

```python preview size=40x3
from tuitela import App, List, Model


def view(m: Model):
    yield List((), empty="nothing to do", height=3)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

| In the `ListState` | What it is                      |
|--------------------|---------------------------------|
| `items`            | All the items                   |
| `current`          | The marked item                 |
| `chosen_items`     | The checked ones, with `multi`  |

`add`, `remove`, `replace` and `with_items` return a changed state. `on_pick(model, item)` is for a choice and
`on_change(model, items)` for the boxes.

A list draws only the rows on screen. Do not put it in a `Viewport`.

## Keys

| Key                              | What it does                     |
|----------------------------------|----------------------------------|
| ++up++, ++down++ or ++k++, ++j++ | Move the mark                    |
| ++page-up++, ++page-down++       | Move ten rows                    |
| ++home++, ++end++                | First or last item               |
| ++enter++, ++space++             | Pick (space checks with `multi`) |
| ++a++, ++n++                     | Check all or none, with `multi`  |
| ++escape++                       | Clear the filter                 |

## API

<!-- api: List -->
