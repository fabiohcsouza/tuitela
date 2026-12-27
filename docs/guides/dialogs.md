---
description: Ask, answer and open screens of your own without a flag in your model.
---

# Dialogs and screens

A dialog is an effect. A handler returns it, the dialog opens over your view, and the answer comes back in a
callback. Your model keeps no "is the dialog open" flag. Each dialog is a modal screen made of real widgets, so the
mouse, the wheel and paste work in it, and dialogs stack.

The [Dialogs](../components/dialogs.md) page shows each ready one. This guide is about what goes around them.

## Give a callback its context

A callback gets the model and the answer. When it needs more, bind it with `functools.partial`, as keyword arguments:

```python
from functools import partial

from tuitela import App, Model, Text, Update, fx, remove_at
from tuitela.testing import Tester


class Doc(Model):
    lines: tuple[str, ...] = ("one", "two", "three")


def delete_line(m: Doc, *, line: int) -> Doc:
    return m.set(lines=remove_at(m.lines, line))


update = Update()


@update.key("x", help="delete the first line")
def ask(m: Doc):
    return m, fx.confirm("Delete the first line?", yes="Delete", danger=True, on_yes=partial(delete_line, line=0))


def view(m: Doc):
    return Text("\n".join(m.lines))


t = Tester(App(Doc(), update, view), (40, 12))
t.press("x", "tab", "enter")  # a dangerous question starts on the safe answer
assert t.model.lines == ("two", "three")
```

Do not park that context in the model while the dialog is open.

## A dialog of your own

`fx.push(model, view, update, on_close=fn)` opens a screen with its own model, view and update. `fx.pop(value)`
closes it and calls `on_close(parent_model, value)`. With `modal=True` the screen is a dialog: esc, ctrl+c or a click
outside the [`Modal`](../components/modal.md) closes it with no value.

```python
from tuitela import App, Field, Input, Modal, Model, Text, Update, fx
from tuitela.testing import Tester


class Doc(Model):
    title: str = "untitled"


class Rename(Model):
    name: Field = Field()


def submitted(r: Rename, text: str):
    return r, fx.pop(text)


def rename_view(r: Rename):
    return Modal(Text("New name:"), Input(r.name, on_submit=submitted), title="Rename", width=40)


def renamed(m: Doc, text: str | None) -> Doc:
    return m if text is None else m.set(title=text)


update = Update()


@update.key("r", help="rename")
def open_rename(m: Doc):
    return m, fx.push(Rename(name=Field(m.title)), rename_view, on_close=renamed, modal=True)


def view(m: Doc):
    return Text(m.title)


t = Tester(App(Doc(), update, view), (50, 12))
t.press("r", "!", "enter")
assert t.model.title == "untitled!"
t.press("r", "escape")
assert t.model.title == "untitled!"
```

The built-in dialogs are written this way. In a `Modal`, the arrows, page up, page down, home and end that nothing
else takes scroll its `Viewport`.

## Messages that need no answer

`fx.toast(message, kind)` shows a box in the corner that goes away by itself. See [Toast](../components/toast.md).

## Next

- [Effects and workers](effects-and-workers.md): the other effects.
- [Testing](testing.md): drive a dialog in a test.
