# Blocks

A falling-blocks puzzle: fill rows across the well to clear them, and the pieces fall faster as you
go.

## What it shows

- A game loop on `@update.every`: one timer per speed, and only the one of the current level runs
  (a `when` made with `functools.partial`), so gravity speeds up with no clock in the model.
- Randomness from a seed kept in the model: the same seed plays the same game, which is what the
  tests use.
- A board drawn from `Text` spans in theme colors.
- Side `Panel`s with the next pieces, the held piece and the score, toasts and a `Footer` with the
  keys.

## Run

```bash
uv run python examples/blocks.py
```

## Keys

The keys of a piece work while a game plays:

- Left and right arrows, `a` and `d`, `h` and `l`: move.
- `up` or `x`: turn clockwise. `z`: turn the other way.
- `down`: soft drop. `space`: hard drop.
- `c`: put the piece aside, once per piece; the one kept before comes back.
- `p`: pause and resume.
- `r`: start a new game, from the next seed.

![Blocks: pieces moved, turned and dropped into the well](../../assets/images/blocks-demo.gif)

[Source](../../examples/blocks.py)
