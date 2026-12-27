# Mux

A small terminal multiplexer, in the spirit of tmux and zellij: split panes and tabs of shells.

## What it shows

- A `Terminal` per pane, over a `TerminalState`: the state starts the shell, and `on_exit` closes
  a pane whose shell has ended.
- `SplitPane` to split a pane to the right or below, and `Tabs` for the tabs: the layout of each tab
  is a value in the model.
- `update.on(Key, when="prefix")`: the prefix `ctrl+b` waits for one more key, and a table of
  functions turns that key into an action (`functools.partial` for the ones that take an argument).
- The focus of the App follows the model (`fx.focus`): the focused shell gets the keys, and nobody
  does while `ctrl+b` waits or while sync is on. With sync on, `update.on((Key, Paste))` sends what
  you type to every pane of the tab.
- Clicks on a pane and on a tab (`update.on(Click, target=...)`), and a question before quitting
  with shells running.

## Run

```bash
uv run python examples/mux.py
```

## Keys

- Every command starts with `ctrl+b`. `|`: split right. `-`: split below. `x`: close. `z`: zoom, and back.
- Arrows or `h j k l`: move to the pane beside. A click on a pane focuses it.
- `c`: new tab. `n` and `p`: next and previous tab. `1` to `9`: go to that tab.
- `s`: sync on and off: what you type goes to every pane of the tab where it was turned on.
- `t`: theme. `?`: every key. `d` or `q`: quit, after a question. `ctrl+b ctrl+b`: send `ctrl+b` to the shell.

![Mux: a split, a command in each pane and a zoom](../../assets/images/mux-demo.gif)

[Source](../../examples/mux.py)
