---
description: A yes or no value.
---

# Checkbox and Switch

```python preview
from tuitela import App, Checkbox, Model, Switch


def view(m: Model):
    yield Switch(True, "notifications")
    yield Checkbox(False, "I accept the terms")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Both take a plain `bool` from your model and tell you the new value in `on_change`. Without `on_change` they never
change.

```python
from tuitela import Model, Switch


class Settings(Model):
    sound: bool = True


def set_sound(m: Settings, on: bool) -> Settings:
    return m.set(sound=on)


Switch(Settings().sound, "sound", on_change=set_sound)
```

Use a `Switch` for a setting that applies at once. Use a `Checkbox` for an answer in a form.

## Examples

### Change the value

```python preview press=enter,tab,space
from tuitela import App, Checkbox, Model, Switch, Text


class Settings(Model):
    sound: bool = False
    agreed: bool = False


def set_sound(m: Settings, on: bool) -> Settings:
    return m.set(sound=on)


def set_agreed(m: Settings, checked: bool) -> Settings:
    return m.set(agreed=checked)


def view(m: Settings):
    yield Switch(m.sound, "sound", on_change=set_sound)
    yield Checkbox(m.agreed, "I accept", on_change=set_agreed)
    yield Text(f"sound={m.sound} agreed={m.agreed}", style="$muted")


app = App(Settings(), view)

if __name__ == "__main__":
    app.run()
```

### Solid

`solid=True` draws a block of color.

```python preview
from tuitela import App, Checkbox, Model, Switch


def view(m: Model):
    yield Switch(True, "on", solid=True)
    yield Switch(False, "off", solid=True)
    yield Checkbox(True, "checked", solid=True)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### One function for a list

`value=` says which row changed. The function gets it in place of the new value.

```python preview press=space
from tuitela import App, Checkbox, Model, set_at


class Chores(Model):
    done: tuple[bool, ...] = (False, True, False)


NAMES = ("dishes", "plants", "trash")


def check(m: Chores, row: int) -> Chores:
    return m.set(done=set_at(m.done, row, not m.done[row]))


def view(m: Chores):
    for i, name in enumerate(NAMES):
        yield Checkbox(m.done[i], name, on_change=check, value=i)


app = App(Chores(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

| Key                  | What it does                  |
|----------------------|-------------------------------|
| ++enter++, ++space++ | Turn the value on or off      |

A click does the same.

## API

### Checkbox

<!-- api: Checkbox -->

### Switch

<!-- api: Switch -->
