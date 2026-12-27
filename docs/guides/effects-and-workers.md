---
description: Dialogs, toasts, timers and slow work.
---

# Effects and workers

A handler returns the next model. It can also return an **effect**: something that happens outside the model.

```python
from tuitela import Model, fx


class Note(Model):
    text: str = ""


def save(m: Note):
    return m, fx.toast("saved", "success")


def copy(m: Note):
    return m, [fx.copy(m.text), fx.toast("copied")]
```

An effect that is not returned does nothing. Several go in a list.

## Slow work

Files, the network and other programs are slow. In a handler or a view they freeze the screen. Run them with
`fx.work`:

```python preview press=r size=40x5
from tuitela import App, Model, Spinner, Text, Update, fx


class Weather(Model):
    loading: bool = False
    report: str = "press r"


def fetch() -> str:
    return "sunny, 21°"  # a slow call would go here


def loaded(m: Weather, report: str) -> Weather:
    return m.set(report=report, loading=False)


def failed(m: Weather, error: str):
    return m.set(loading=False), fx.toast(error, "error")


update = Update()


@update.key("r", help="reload", unless="loading")
def reload(m: Weather):
    return m.set(loading=True), fx.work(fetch, name="weather", on_done=loaded, on_error=failed)


def view(m: Weather):
    if m.loading:
        yield Spinner()
    yield Text(m.report)


app = App(Weather(), update, view)

if __name__ == "__main__":
    app.run()
```

- The function takes plain values and returns a result. Only the callbacks see the model. Use `functools.partial` to
  pass values.
- An `async` function works too.
- A second job with the same `name` replaces the first. Give different jobs different names.
- `fx.cancel("weather")` stops it.
- A generator reports progress: see [Work in the background](../tutorials/background-work.md).

## Timers

`@update.every(seconds)` calls a function again and again, while its condition holds.

```python
from tuitela import Model, Update


class Clock(Model):
    seconds: int = 0
    running: bool = True


update = Update()


@update.every(1.0, when="running")
def tick(m: Clock) -> Clock:
    return m.set(seconds=m.seconds + 1)
```

`Spinner`, `Timer` and `Clock` move by themselves: they need no timer of yours.

## Other effects

See the [dialogs](../components/dialogs.md), the [toasts](../components/toast.md) and the
[Effects reference](../api/fx.md).
