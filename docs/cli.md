---
description: The tuitela command opens the demo and records tours of an app.
---

# Command line

Installing tuitela gives one command, `tuitela`. It opens the demo, or records a tour of an app.

## The demo

```bash
tuitela
```

To try it without installing anything, run `uvx tuitela`.

## Record a tour

A tour is a TOML file with the app to run and the steps to take. `tuitela tour` plays the steps and writes the
recording, so a picture in your docs can be made again after the app changes. It needs Python 3.11 or newer.

```bash
tuitela tour examples/tours/todo.toml
```

```text
recording examples/tours/todo.toml...
wrote examples/tours/todo.cast, examples/tours/todo.svg, examples/tours/todo-added.svg in 5.8s
```

With `--out DIR`, the files go to `DIR` instead of the folder of the tour file.

```toml
app = "../../examples/todo.py:Todos"   # a .py file or a module, and a name in it
size = [60, 16]                        # columns and rows of the recorded screen
cast = "todo.cast"                     # outputs, relative to the folder of this file
svg = "todo.svg"
# gif = "todo.gif"                     # needs `agg` on PATH

steps = [
    { click = "draft" },               # an id, a focus key, or a list such as ["todos", 0]
    { type = "buy milk" },
    { press = "enter" },               # a key, or a list of keys
    { wait_for = "task added" },       # a text on the screen
    { pause = 1 },
    { screenshot = "todo-added.svg" },
]

[tour]                                 # the pace
typing = 0.08
step = 0.6
```

The other step is `hover`, with a target like `click`.

The name after the colon in `app` is an `App`, a function that returns one, or the class of the model.

A tour file is checked before anything runs, and nothing in it is evaluated. It does import the app it names, so
trust a tour file as much as the code it points to. Output paths must stay inside the folder of the tour file or
the current folder.
