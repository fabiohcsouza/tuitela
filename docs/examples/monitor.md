# Monitor

A system monitor: CPU (total and per core), memory, swap, disks, network, load, temperatures and
processes, live.

## What it shows

- `@update.every` that reads the machine on a timer, stopped by the pause switch (`unless="paused"`).
- A command in a thread (`probe.py` reads `/proc` and `/sys`; where a number does not exist it is
  simulated) and `update.on(Sample)`, which receives each reading.
- One panel per metric with the chart that fits it: `LineChart`, `Sparkline` and a stacked `Progress`.
- A `Fit` that picks the columns of the panels' `Grid` by the width of the screen.
- A `Table` over a `TableState` with a filter and a tree view of the processes, and confirm dialogs
  before a process gets a signal.

## Run

```bash
uv run python examples/monitor
```

## Keys

- `/`: filter the processes. `s`: change the sort order. `t`: show the process tree.
- `x`: end the process under the cursor. `X`: kill it. Both ask first.
- `p`: pause and resume the readings.
- `+` and `-`: change the interval between two readings.

![Monitor: live readings, the process tree and a filter](../../assets/images/monitor-demo.gif)

[Source](../../examples/monitor)
