---
description: A stopwatch, a countdown and the time of day.
---

# Timer and Clock

```python preview
from tuitela import App, Model, Timer, TimerState


class Pomodoro(Model):
    timer: TimerState = TimerState(length=25 * 60)


def view(m: Pomodoro):
    yield Timer(m.timer, big=True)


app = App(Pomodoro(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A `TimerState` with a `length` counts down; without one it counts up. The App draws it again while it runs, so there
is nothing to tick.

```python
from tuitela import Clock, Timer, TimerState

Timer(TimerState(length=60).start())
Clock("%H:%M")
```

## Examples

### Start and pause

```python preview press=space
from tuitela import App, Model, Text, Timer, TimerState


class Watch(Model):
    timer: TimerState = TimerState()


def toggle(m: Watch) -> Watch:
    return m.set(timer=m.timer.toggle())


def view(m: Watch):
    yield Timer(m.timer)
    yield Text("space starts and pauses", style="$muted")


app = App(Watch(), {"space": toggle}, view)

if __name__ == "__main__":
    app.run()
```

### When time is up

`on_done` is called once, when a countdown reaches zero.

```python preview
from tuitela import App, Model, Timer, TimerState, fx


class Egg(Model):
    timer: TimerState = TimerState(length=180).start()


def ring(m: Egg):
    return m.set(timer=m.timer.reset()), fx.toast("the egg is ready", "success")


def view(m: Egg):
    yield Timer(m.timer, on_done=ring)


app = App(Egg(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

`start()`, `pause()`, `toggle()` and `reset()` return a new state. `elapsed`, `left`, `ratio` and `finished` tell
where it is.

## Keys

They take no keys: bind your own, as above.

## API

### Timer

<!-- api: Timer -->

### Clock

<!-- api: Clock -->
