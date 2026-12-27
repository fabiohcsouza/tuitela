---
description: A text field that suggests values while you type.
---

# Autocomplete

```python preview press=P,o size=40x8
from tuitela import App, Autocomplete, AutocompleteState, Model

CITIES = ("Porto", "Porto Alegre", "Portland", "Lisbon", "Recife")


class Trip(Model):
    city: AutocompleteState = AutocompleteState()


def view(m: Trip):
    yield Autocomplete(m.city, CITIES, placeholder="city")


app = App(Trip(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The text and the dropdown are an `AutocompleteState` in your model. The second argument is what can be suggested.

```python
from tuitela import Autocomplete, AutocompleteState

Autocomplete(AutocompleteState(), ("Porto", "Recife"), placeholder="city")
```

## Examples

### Use the picked value

`on_pick` gets the suggestion that was accepted.

```python preview press=R,e,tab
from tuitela import App, Autocomplete, AutocompleteState, Model, Text

CITIES = ("Porto", "Lisbon", "Recife")


class Trip(Model):
    city: AutocompleteState = AutocompleteState()
    target: str = ""


def go(m: Trip, city: str) -> Trip:
    return m.set(target=city)


def view(m: Trip):
    yield Autocomplete(m.city, CITIES, on_pick=go, placeholder="city")
    yield Text(f"going to {m.target}")


app = App(Trip(), view)

if __name__ == "__main__":
    app.run()
```

### Fuzzy search

`fuzzy=True` finds the letters anywhere in the word, in order.

```python preview press=g,c,m size=40x7
from tuitela import App, Autocomplete, AutocompleteState, Model

COMMANDS = ("git commit", "git checkout", "git cherry-pick", "docker compose")


class Shell(Model):
    command: AutocompleteState = AutocompleteState(fuzzy=True)


def view(m: Shell):
    yield Autocomplete(m.command, COMMANDS, placeholder="command")


app = App(Shell(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

`m.city.value` is the text in the field.

- `on_pick(model, text)`: a suggestion was accepted.
- `on_change(model, text)`: every edit.
- `on_submit(model, text)`: ++enter++ with no suggestion shown.

## Keys

| Key                  | What it does                     |
|----------------------|----------------------------------|
| ++up++, ++down++     | Move in the suggestions          |
| ++tab++, ++enter++   | Accept the marked suggestion     |
| ++escape++           | Close the list                   |

The other keys edit the text, as in [Input](input.md).

## API

<!-- api: Autocomplete -->
