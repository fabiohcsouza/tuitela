# Getting started

This page installs tuitela, writes a counter with two buttons and tests it. To see the widgets first, run
`uvx tuitela`: it opens the demo without installing anything.

## Install

=== "uv"

    ```bash
    uv init counter
    cd counter
    uv add tuitela
    ```

=== "pip (Linux and macOS)"

    ```bash
    mkdir counter
    cd counter
    python3 -m venv .venv
    source .venv/bin/activate
    pip install tuitela
    ```

=== "pip (Windows)"

    ```powershell
    mkdir counter
    cd counter
    py -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install tuitela
    ```

tuitela needs Python 3.10 or newer and installs nothing else.

## Write the app

Save this as `counter.py`:

```python title="counter.py"
from tuitela import App, Button, Center, Col, Footer, Model, Panel, Row, markup


class Counter(Model):  # (1)!
    count: int = 0


def inc(m: Counter) -> Counter:
    """add"""  # (2)!
    return m.set(count=m.count + 1)


def dec(m: Counter) -> Counter:
    """subtract"""
    return m.set(count=m.count - 1)


def view(m: Counter):
    color = "$success" if m.count >= 0 else "$error"  # (3)!
    with Center(grow=1), Panel(title="Counter", padding=(1, 3)), Col(gap=1):  # (4)!
        yield markup(f"value: [bold {color}]{m.count}[/]")
        with Row(gap=2):
            yield Button("−", on_click=dec)
            yield Button("+", on_click=inc, variant="primary")
    yield Footer()


if __name__ == "__main__":
    final = App(Counter(), {"+": inc, "-": dec}, view).run()  # (5)!
    print(f"ended at {final.count}")
```

1.  The whole state of the app. A `Model` never changes: `.set(...)` returns a changed copy.
2.  The first line of the docstring is the label of the key in `Footer()`.
3.  Colors that start with `$` come from the theme, so they follow it when it changes.
4.  What is yielded inside a `with` goes into that container: here a column, in a panel, in the center of the screen.
5.  The model to start with, the keys and the view. `run()` returns the last model when the app ends.

## Run it

=== "uv"

    ```bash
    uv run counter.py
    ```

=== "pip (Linux and macOS)"

    ```bash
    python counter.py
    ```

=== "pip (Windows)"

    ```powershell
    python counter.py
    ```

![The counter at 3, with its two buttons and the keys in the footer](../assets/images/counter.svg#gh-dark-mode-only)
![The counter at 3, with its two buttons and the keys in the footer](../assets/images/counter-light.svg#gh-light-mode-only)

| Key                   | What it does                                    |
|-----------------------|-------------------------------------------------|
| ++plus++, ++minus++   | Call `inc` and `dec`                            |
| ++tab++               | Moves between the two buttons                   |
| ++enter++, ++space++  | Presses the button in focus; a click does too   |
| ++ctrl+t++            | Opens the theme picker                          |
| ++q++                 | Quits                                           |

## Test it

`Tester` runs the whole app without a terminal, so a test presses the keys a person would:

```python title="test_counter.py"
from counter import Counter, dec, inc, view

from tuitela import App
from tuitela.testing import Tester


def test_the_keys_and_the_buttons_count():
    t = Tester(App(Counter(), {"+": inc, "-": dec}, view), (60, 15))
    t.press("+", "+", "-")
    assert t.model.count == 1
    t.press("tab", "enter")  # to the "+" button, and press it
    assert "value: 2" in t.screen()
```

=== "uv"

    ```bash
    uv add --dev pytest
    uv run pytest
    ```

=== "pip (Linux and macOS)"

    ```bash
    pip install pytest
    python -m pytest
    ```

=== "pip (Windows)"

    ```powershell
    pip install pytest
    python -m pytest
    ```

## Next

- [A to-do list](tutorials/todo.md): a longer app, with a text field and a saved file.
- [Model, update and view](guides/model-update-view.md): how the pieces of this app work together.
- [Testing](guides/testing.md): what else `Tester` can do.
- [Components](components/button.md): each widget, with pictures and code.
- The [examples](https://github.com/fabiohcsouza/tuitela/tree/main/examples): whole apps, from a to-do list to a code
  editor.
