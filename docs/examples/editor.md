# Editor

A modal editor in the style of Vim: buffers, a file tree, a fuzzy finder, a search over the project
and safe saving.

## What it shows

- A model with the buffers, the tree, the search results and the view options (`model.py`), and
  the callbacks that change them (`commands.py`): open, save, close, quit, jump, undo, the `:`
  commands.
- Modal keys: `update` in `keys.py` holds the shortcuts of the editor, and the keys of each mode
  are listed by `f1`. The file work (the index, reads, the search and the write) runs in background
  jobs (`files.py`).
- A write goes to a temporary file that then replaces the target, so a crash never leaves half a
  file. Writing over another existing file asks first.
- `App(confirm_quit=...)`: quitting with unsaved changes offers to save them.

## Run

```bash
uv run python -m examples.editor [file]   # the project is the current folder
```

## Keys

- `i`, `a`, `I`, `A`, `o`, `O`: insert mode. `esc`: back to normal mode.
- `h j k l`, `w b e`, `0 ^ $`: move. `gg`, `G`, `{` and `}`: jump. `u` and `ctrl+r`: undo and redo.
- `d`, `c`, `y` with a motion (`dd`, `cc`, `yy`). `v`, `V`, `ctrl+v`: visual, line and block selection.
- `ctrl+p` or `space f`: find a file by name. `ctrl+f` or `:grep text`: search the project.
- `ctrl+b`: file tree. `ctrl+g` or `:42`: go to a line. `f3`: history. `f4`: search results. `f5`:
  wrap. `ctrl+s`: save every changed buffer. `ctrl+q` or `ctrl+c`: quit.

![Editor: a change, the file tree, and a substitution](../../assets/images/editor-demo.gif)

[Source](../../examples/editor)
