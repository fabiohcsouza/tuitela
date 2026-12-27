# Merge

Numbered tiles slide on a 4 by 4 board; two equal tiles that meet become their sum. Reach 2048.

## What it shows

- A game in an immutable model: the board is a tuple, and every move builds a new one.
- Randomness that follows a seed and the number of moves: no global `random`, so a test can replay
  a game.
- Undo kept in the model as the boards before each move.
- A `Node` of its own that draws the board: the color of a tile comes from a scale blended from
  theme tokens (`blend`, `gradient`), and a tile that just merged flashes on the clock of the App
  (`Tween`, with no frame counter in the model).
- Toasts for the goal and for the end of the game, and a `Footer` with the keys.

## Run

```bash
uv run python examples/merge.py
```

## Keys

- Arrows, `WASD` or `h j k l`: slide the tiles.
- `u`: take the last move back.
- `r`: start a new game.
- `ctrl+t`: switch the theme.

![Merge: tiles slide and merge into bigger ones](../../assets/images/merge-demo.gif)

[Source](../../examples/merge.py)
