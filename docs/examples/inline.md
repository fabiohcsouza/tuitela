# Inline

Small UIs in the middle of a plain script: each one takes only the rows it needs, stays in the
scrollback when it ends and hands its final model back, so the script goes on with a `print`.

## What it shows

- `run_inline` runs an app under the prompt and returns its final model. Nine small apps, one per
  file: `confirm`, `choose`, `checklist`, `text`, `masked`, `password`, `progress`, `spinner`,
  `table`.
- Buttons for a yes or no, a list to pick one or several from, a field checked on enter, and a
  `Progress` bar and a `Spinner` that follow a job while the script waits for it.
- Masked fields type the fixed characters of a date and a phone number for you. A password is
  shown as dots, checked for length and never printed: only its strength leaves the prompt.

## Run

```bash
uv run python -m examples.inline                            # every one, in a row
uv run python -m examples.inline confirm progress   # the named ones, in that order
```

## Keys

- `confirm`: `y` or `n`, the arrows and `enter`, or a click on a button. `esc`, `q` or `ctrl+c` is a no.
- `choose` and `table`: the arrows and `enter`, or a click on a row (a header sorts). `esc`, `q` or
  `ctrl+c` cancels.
- `checklist`: `space` toggles a mark, `a` marks all, `n` marks none, `enter` confirms; `esc`, `q`
  or `ctrl+c` cancels.
- `text`: `enter` checks the line; the error shows under the field until the text is valid.
- `masked` and `password`: type, `enter` moves on. `ctrl+c` leaves.

![Inline: a question, a choice and a progress bar inside a plain script](../../assets/images/inline-demo.gif)

[Source](../../examples/inline)
