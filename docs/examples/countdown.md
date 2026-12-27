# Countdown

Several named timers at once, with big digits or an arc, and fireworks when one of them ends.

## What it shows

- `Timer` and `TimerState` on the clock of the App, and a `List` over a `ListState` with one `Alarm`
  per timer.
- `@update.every` that runs only while a timer moves (`when="running"`).
- Two faces for the time left: `BigText` digits with a `Progress` in a gradient, or the arc of the
  `Gauge`. A field of the model chooses one.
- `fx.prompt` for a custom duration, with a placeholder: the answer can carry a name (`tea 3:00`),
  and one that is not a duration gives an error toast.
- The `Fireworks` effect behind the clock for a while after a timer ends.
- Buttons and footer keys that can be clicked, and `App(confirm_quit=...)`: quitting while a timer
  runs asks first.

## Run

```bash
uv run python examples/countdown.py
```

## Keys

- `1` to `4`: add a preset timer.
- `n`: type a duration, with a name if you like.
- `space`: start or pause the timer under the cursor; one that ended starts again from the top.
- `r`: put the timer under the cursor back to its full time. `x`: delete it.
- `v`: switch between the digits and the arc.
- `ctrl+t`: switch the theme. `q`: quit, after a question if a timer runs.

![Countdown: a preset and a custom timer, big digits then the arc, fireworks](../../assets/images/countdown-demo.gif)

[Source](../../examples/countdown.py)
