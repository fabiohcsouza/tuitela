# Counter

The smallest tuitela app: one number, two buttons and the keys that change it.

## What it shows

- A model (`Counter`, a `Model` with one field) and an `update` made of two functions, `inc` and `dec`,
  that return the next model with `.set()`.
- A view built with `with`: `Center`, `Panel` and `Col` take their children from the block; `Row` holds
  the two `Button`s.
- `markup` with theme tokens (`$success`, `$error`): the value is green at zero or above and red below.
- `Button("−", on_click=dec)`: a click runs the same function as the key.

## Run

```bash
uv run python examples/counter.py
```

## Keys

- `+` and `-`: add and subtract.
- `ctrl+t`: switch the theme.
- `q`: quit. The final count is printed when the app ends.

![Counter: `+` and `-`, then the buttons; below zero the value turns red](../../assets/images/counter-demo.gif)

[Source](../../examples/counter.py)
