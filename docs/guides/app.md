---
description: Settings that persist, text selection, inline apps, screen readers and the App's own keys.
---

# App options

## Keys of the App

`AppKeys` sets the App's own keys: quit, the theme picker, the `?` panel with every active key (++escape++ closes
it), the ++ctrl+p++ command palette, the screenshot and the recording. None turns one off.

```python
from tuitela import App, AppKeys, Model, Text


def view(m: Model):
    return Text("hello")


App(Model(), view, keys=AppKeys(quit=("ctrl+q",), screenshot="f12", palette=None)).run()
```

`fx.quit` ends the app. With `confirm_quit=`, it asks first: the function returns a question, or a dialog of its own.

## Keep the look between runs

`App(settings="myapp")` keeps the theme, the border and the look of the widgets between runs, in the user's config
folder, or in the file a `Path` names.

## Select and copy text

With `App(select=True)`, a drag in a `selectable` node selects its text and copies it.
`App(select_menu=[("Reply", reply)])` also shows those buttons beside the selection. A click calls
`reply(model, selected)`, where `selected` has the `text` and the `path` of its widget.

## Screen readers

`App(accessible=True)`, or `TUITELA_ACCESSIBLE=1`, writes plain lines that a screen reader can follow.

## Toasts

`App(toasts="top-right", toast_bar=True)` sets where toasts show and adds a bar with the time they have left.

## A small app below the prompt

`run_inline` runs an app right below the prompt, in the scrollback, and returns the final model. Use it for a question,
a picker or a progress bar in the middle of a script; the last frame stays on the screen.

```python
from tuitela import Input, Model, Field, run_inline, fx


class Ask(Model):
    name: Field = Field()


def answered(m: Ask, text: str):
    return m, fx.quit()


def view(m: Ask):
    return Input(m.name, placeholder="your name", on_submit=answered)


def main() -> None:
    print(run_inline(Ask(), {}, view).name.value)
```
