---
description: Lines that keep arriving, with the newest at the bottom.
---

# Log

```python preview size=60x4
from tuitela import App, Log, LogState, Model

LINES = LogState().write("server started").write("disk at 85%", "warning").write("cannot send mail", "error")


class Server(Model):
    log: LogState = LINES


def view(m: Server):
    yield Log(m.log, height=4)


app = App(Server(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The lines are a `LogState` in your model. `write` returns a new state with one more line.

```python
from tuitela import Log, LogState

log = LogState().write("connected").write("lost the connection", "warning")
Log(log, height=5)
```

## Examples

### Add a line

```python preview press=a,a,a size=50x6
from tuitela import App, Log, LogState, Model


class Ping(Model):
    log: LogState = LogState()
    count: int = 0


def ping(m: Ping) -> Ping:
    count = m.count + 1
    return m.set(count=count, log=m.log.write(f"ping {count}"))


def view(m: Ping):
    yield Log(m.log, height=6)


app = App(Ping(), {"a": ping}, view)

if __name__ == "__main__":
    app.run()
```

### Times and levels

`timestamps=True` shows the time of each line. `levels` shows only some of them.

```python preview size=60x3
from tuitela import App, Log, LogState, Model

LINES = LogState().write("started").write("slow request", "warning").write("request failed", "error")


class Server(Model):
    log: LogState = LINES


def view(m: Server):
    yield Log(m.log, levels={"warning", "error"}, height=3)


app = App(Server(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

`max_lines` in the `LogState` limits what is kept (1000 by default). The log follows the end. When the person scrolls
up, it stays there and says how many new lines are below. `LogHandler` sends the records of Python's `logging` module
to the app.

## Keys

| Key                              | What it does       |
|----------------------------------|--------------------|
| ++up++, ++down++ or ++k++, ++j++ | Scroll a line      |
| ++page-up++, ++page-down++       | Scroll ten lines   |
| ++home++, ++end++                | First line, follow |

## API

<!-- api: Log -->

<!-- api: LogState -->
