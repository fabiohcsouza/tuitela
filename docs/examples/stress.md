# Stress

Every load at once, with the frame meter on screen: a table of 100 000 rows, a log fed by a thread,
four charts at 60 frames a second and a long document, each one on or off with a key.

## What it shows

- `App(meter=True)` and `FrameMeter`: frame time, frames, messages and the kB written per second,
  in the header.
- `@update.every(1/60, when="animating")`: one tick drives the charts that move.
- `work(...)` with `on_progress`, which streams the lines of the log, and `cancel` to stop the job:
  the log going off cancels it, and a new job replaces the running one under the same name.
- `LogState` for the log, a big `TableState` for the table, and `Viewport(Markdown(...), offset)`
  for the document.
- `LineChart`, `BarChart`, `Sparkline` and `Gauge`, and a `Fit` that arranges the charts by the
  width of their panel.
- The keys answer at once under every load.

## Run

```bash
uv run python examples/stress.py
```

## Keys

- `1` to `4`: turn one load on or off (table, log, charts, document).
- `a`: all of them on, or all off.
- `+` and `-`: change the rate of the log.
- `?`: every key. `q`: quit.

![Stress: every load at once, with the frame meter](../../assets/images/stress-demo.gif)

[Source](../../examples/stress.py)
