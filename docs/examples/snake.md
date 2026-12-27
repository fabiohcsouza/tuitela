# Snake

The game: eat, grow and speed up on a board that draws two rows per terminal row.

## What it shows

- A `Node` of its own (`Board`) that draws the board with half blocks: each character is a `▀` with
  a foreground and a background color, so one terminal row holds two rows of the board.
- One `@update.every` timer per speed level; a `when` made with `functools.partial` lets only the
  timer of the current level run.
- A turn queue: two quick keys between two moves both count.
- Food from a seeded `random.Random`: the same seed gives the same game, which is what the tests
  use.
- A toast on a new best score, and a side `Panel` with a `Progress` to the next speed.

## Run

```bash
uv run python examples/snake.py
```

## Keys

- Arrows, `WASD` or `h j k l`: turn.
- `space` or `p`: pause. It works until the game is over.
- `b`: switch between walls and wrap.
- `r`: start again. `q`: quit.

![Snake: the snake goes after the food and grows](../../assets/images/snake-demo.gif)

[Source](../../examples/snake.py)
