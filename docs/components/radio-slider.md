---
description: One of a few options that stay in sight, or a number in a range.
---

# RadioGroup and Slider

```python preview
from tuitela import App, Model, RadioGroup, Slider


def view(m: Model):
    yield RadioGroup(("card", "transfer", "invoice"), "transfer", height=3)
    yield Slider(40)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Both take a plain value from your model and tell you the new one in `on_change`.

```python
from tuitela import Model, Slider


class Player(Model):
    volume: float = 50


def set_volume(m: Player, volume: float) -> Player:
    return m.set(volume=volume)


Slider(Player().volume, on_change=set_volume)
```

## Examples

### Choose an option

```python preview press=down
from tuitela import App, Model, RadioGroup, Text


class Order(Model):
    payment: str = "card"


def pay_with(m: Order, option: str) -> Order:
    return m.set(payment=option)


def view(m: Order):
    yield RadioGroup(("card", "transfer", "invoice"), m.payment, on_change=pay_with, height=3)
    yield Text(f"paying by {m.payment}", style="$muted")


app = App(Order(), view)

if __name__ == "__main__":
    app.run()
```

### Range and step

```python preview press=right,right
from tuitela import App, Model, Slider


class Room(Model):
    temperature: float = 20


def set_temperature(m: Room, temperature: float) -> Room:
    return m.set(temperature=temperature)


def view(m: Room):
    yield Slider(m.temperature, minimum=10, maximum=30, step=0.5, on_change=set_temperature)


app = App(Room(), view)

if __name__ == "__main__":
    app.run()
```

### Solid bar

```python preview
from tuitela import App, Model, Slider


def view(m: Model):
    yield Slider(70, solid=True)
    yield Slider(30, label=False)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

| Widget       | Key                                  | What it does          |
|--------------|--------------------------------------|-----------------------|
| `RadioGroup` | ++up++, ++down++ or ++k++, ++j++     | Choose another option |
| `Slider`     | ++left++, ++right++ or ++h++, ++l++  | One step              |
| `Slider`     | ++page-up++, ++page-down++           | Ten steps             |
| `Slider`     | ++home++, ++end++                    | Minimum or maximum    |

A click chooses too.

## API

### RadioGroup

<!-- api: RadioGroup -->

### Slider

<!-- api: Slider -->
