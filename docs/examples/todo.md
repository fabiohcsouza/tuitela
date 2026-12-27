# Todo

A task list: add, rename, check and delete tasks, clear the ones that are done, with a mouse and with keys.

## What it shows

- `ListState` over items of a `Model` (`Todo`), changed through `replace`, `add`, `with_items`,
  `insert_at` and `remove_at`: the list is never changed in place.
- `Field` for the text being typed, and a `renaming` field that tells whether the input adds a task
  or renames the one under the cursor.
- `Input` with `on_submit` and `on_cancel`; `fx.focus` moves the focus from the list to the field and back.
- `List` with `on_pick`: enter on a task, or a click on it, toggles it. The empty list shows a hint.
- `fx.toast` after an add or a delete, and `fx.confirm` with `danger=True` before the done tasks are removed.
- Undo kept in the model: the last task deleted, and its place, come back with `u`.

## Run

```bash
uv run python examples/todo.py
```

## Keys

- `n`: new task. Type it, `enter` adds it, `esc` leaves the field.
- `e`: rename the task under the cursor.
- `x`: delete the task under the cursor; `u` brings it back.
- `c`: remove the done tasks, after a question.
- `ctrl+t`: switch the theme. `q`: quit.

![Todo: adding a task, checking it, and clearing the done ones after a question](../../assets/images/todo-demo.gif)

[Source](../../examples/todo.py)
