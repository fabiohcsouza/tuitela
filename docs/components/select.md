---
description: Pick one of several options from a dropdown.
---

# Select

```python preview press=enter size=40x8
from tuitela import App, Model, Select, SelectState


class Setup(Model):
    mode: SelectState = SelectState(("read", "write", "admin"))


def view(m: Setup):
    yield Select(m.mode, width=20)


app = App(Setup(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The options and the choice are a `SelectState` in your model. `value` is the chosen option.

```python
from tuitela import Model, Select, SelectState


class Setup(Model):
    mode: SelectState = SelectState(("read", "write"), index=1)


assert Setup().mode.value == "write"
Select(Setup().mode)
```

## Examples

### React to a choice

`on_change` gets the option that was picked.

```python preview press=enter,down,enter
from tuitela import App, Model, Select, SelectState, Text


class Shop(Model):
    size: SelectState = SelectState(("small", "medium", "large"))
    price: int = 8


PRICES = {"small": 8, "medium": 11, "large": 14}


def resize(m: Shop, size: str) -> Shop:
    return m.set(price=PRICES[size])


def view(m: Shop):
    yield Select(m.size, on_change=resize, width=20)
    yield Text(f"price: {m.price}")


app = App(Shop(), view)

if __name__ == "__main__":
    app.run()
```

### In a panel

A `Panel` gives the field a border and a title.

```python preview
from tuitela import App, Model, Panel, Select, SelectState


class Setup(Model):
    region: SelectState = SelectState(("eu-west", "us-east", "ap-south"))


def view(m: Setup):
    with Panel(title="Region", width=24):
        yield Select(m.region)


app = App(Setup(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

`m.mode.value` is the chosen option, `m.mode.index` its position and `m.mode.open` whether the list is open.
`on_change(model, option)` is called when an option is picked.

## Keys

| Key                  | What it does                                |
|----------------------|---------------------------------------------|
| ++enter++, ++space++ | Open the list, or pick the marked option    |
| ++up++, ++down++     | Move in the open list                       |
| ++escape++, ++tab++  | Close the list without picking              |

## API

<!-- api: Select -->
