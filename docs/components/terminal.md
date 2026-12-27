---
description: A shell or another program inside a panel of your app.
---

# Terminal

## Usage

A `TerminalState` runs a program: your shell, or the `argv` you give. The program starts when your code returns
`m.term.start()`, usually as the `init` of the App.

```python
from tuitela import App, Model, Panel, Terminal, TerminalState


class Shell(Model):
    term: TerminalState = TerminalState()


def view(m: Shell):
    with Panel(title="shell", grow=1):
        yield Terminal(m.term, grow=1)


model = Shell()
app = App(model, view, init=model.term.start(), suspend=False)

if __name__ == "__main__":
    app.run()
```

`suspend=False` lets ++ctrl+z++ reach the program and not the app.

## Examples

### Run one program

```python
from tuitela import Terminal, TerminalState

Terminal(TerminalState(argv=("python3", "-i")), grow=1)
```

### Know when it ends

`on_exit` gets the exit status. `None` means the program could not start.

```python
from tuitela import Model, Terminal, TerminalState


class Job(Model):
    term: TerminalState = TerminalState(argv=("make", "build"))
    status: int | None = None


def ended(m: Job, status: int | None) -> Job:
    return m.set(status=status)


Terminal(Job().term, on_exit=ended)
```

### Leave the terminal

While it has the focus, every key goes to the program. The `escape` keys, ++ctrl+backslash++ by default, go to your
update: bind one to move the focus.

```python
from tuitela import App, Button, Model, Row, Terminal, TerminalState, Update, fx


class Shell(Model):
    term: TerminalState = TerminalState()


update = Update()


@update.key("ctrl+\\", help="leave the shell")
def leave(m: Shell):
    return m, fx.focus_next()


def view(m: Shell):
    yield Terminal(m.term, grow=1)
    with Row():
        yield Button("Outside")


model = Shell()
app = App(model, update, view, init=model.term.start(), suspend=False)
```

## State and callbacks

- `on_exit(model, status)`: the program ended.
- `on_title(model, title)`: the program set its window title.

The state has `running`, `title` and `send()` to type into the program. For a program that takes the whole screen,
such as an editor, return `fx.run(argv)` instead.

## Keys

Every key goes to the program while the terminal has the focus, ++tab++ included, except the `escape` keys.
++shift+page-up++ and ++shift+page-down++ scroll back.

## API

<!-- api: Terminal -->

<!-- api: TerminalState -->
