# Pomodoro

A clock for focus and break cycles, with big digits, a gradient bar and a long break after every fourth cycle.

## What it shows

- `@update.every(1, when="running")`: the timer ticks once a second while the clock runs, and nothing
  runs while it is stopped.
- `BigText` for the minutes and seconds, `Progress` with a gradient for the time left, and a row of
  dots for the cycles of this round.
- A `Slider` that sets the length of a focus cycle; the model takes the new length only before the
  clock starts.
- `fx.toast` at the end of each cycle, shown at the top right with a line that runs down with its
  time (`App(toasts="top-right", toast_bar=True)`).
- `App(confirm_quit=...)`: quitting while the clock runs asks first.

## Run

```bash
uv run python examples/pomodoro.py
```

## Keys

- `space` or `enter`: start and pause.
- `r`: start the cycle again.
- `s`: end the break. It works only during a break.
- `q`: quit. While the clock runs, it asks first.

![Pomodoro: a one-minute focus cycle, from the start to the break](../../assets/images/pomodoro-demo.gif)

[Source](../../examples/pomodoro.py)
