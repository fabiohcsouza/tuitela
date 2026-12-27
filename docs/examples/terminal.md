# Terminal

Your shell inside a panel of the app: what you type goes to the shell, and what it prints is drawn
in the panel.

## What it shows

- `Terminal` over a `TerminalState`: the state starts the shell (`init=model.term.start()`), and the
  title of the panel comes from the shell itself (an OSC escape sequence).
- `AppKeys(quit=DEFAULT_ESCAPE, theme="f12")`: every other key belongs to the shell, `ctrl+c` and
  `ctrl+z` included. The theme key is `f12` because few programs use it.
- `Help(((DEFAULT_ESCAPE[0], "quit"),), wrap=False)` in the footer: `?` is not the key of the help,
  since the shell would type it.
- `on_exit`: the app ends when the shell exits, and prints the status of the shell.
- `App(confirm_quit=...)`: quitting asks first, because the shell is closed with the app.

## Run

```bash
uv run python examples/terminal.py
```

On Windows the shell is `cmd.exe`.

## Keys

- `ctrl+\`: quit. It asks first.
- `f12`: switch the theme.
- The wheel, `shift+pgup` and `shift+pgdn`: scroll back through what the shell printed.

![Terminal: a few commands in a shell inside a panel](../../assets/images/terminal-demo.gif)

[Source](../../examples/terminal.py)
