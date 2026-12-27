# Model, update and view

An app has three parts. The **model** is all of its state, in one value. **`update`** turns a message and the model into
the next model. **`view`** draws the model.

## The loop

Everything that happens becomes a message: a key, a click, a timer, the result of a job.

```mermaid
%% alt: A message goes to update, the next model to view, and the App writes what changed to the terminal
flowchart TD
    events["key, click, timer, job result"] -->|message| update
    update -->|next model| view
    update -.->|effect| app["App"]
    app -.->|answer| update
    view -->|widgets| app
    app -->|changed cells| terminal
```

The App compares each frame with the last one and writes only the cells that changed.

## The model

A `Model` is a frozen dataclass. `.set(...)` returns a changed copy, so a frame is always drawn from a value that you
can print, compare and test.

```python
from tuitela import Field, ListState, Model


class Task(Model):
    title: str
    done: bool = False


class Tasks(Model):
    tasks: ListState = ListState((Task("learn tuitela"), Task("write an app", done=True)))
    draft: Field = Field()

    @property
    def done(self) -> int:
        return sum(t.done for t in self.tasks.items)


before = Tasks()
after = before.set(draft=Field("buy milk"))
assert before.draft.value == "" and after.draft.value == "buy milk"  # (1)!
assert after.done == 1
```

1.  `before` did not change.

!!! warning "Tuples, never lists"

    A list changed in place is still the same object, and the App draws from new values. `set_at`, `insert_at`,
    `remove_at` and `move` return a changed tuple.

The state of a widget (`Field`, `ListState`, `TableState`, `SelectState`...) is a model too, and lives in yours.

## The update

An App takes a model, an update and a view. For a few keys the update can be a dict, as in
[Getting started](../getting-started.md). An `Update` does more: conditions, timers and any other message.

```python
from tuitela import App, Col, Footer, Input, Panel, Resize, Text, Update, fx


class Note(Model):
    text: Field = Field()
    saved: str = ""
    width: int = 0

    @property
    def dirty(self) -> bool:
        return self.text.value != self.saved


notes = Update()


@notes.key("ctrl+s", help="save", when="dirty")  # (1)!
def save(m: Note):
    return m.set(saved=m.text.value), fx.toast("saved", "success")  # (2)!


@notes.on(Resize)  # (3)!
def resized(m: Note, msg: Resize) -> Note:
    return m.set(width=msg.width)


def note_view(m: Note):
    title = "note *" if m.dirty else "note"
    yield Panel(Input(m.text, placeholder="write something"), title=title)  # (4)!
    yield Text(f"{m.width} columns")
    yield Footer()


App(Note(), notes, note_view).run()
```

1.  `when=` names a field or a property of the model. While it is false the key does nothing and leaves the footer.
2.  The next model and an effect. An effect is what happens outside the model: a toast, a dialog, a job, the focus. See
[Effects and workers](effects-and-workers.md).
3.  Any message, by its type.
4.  The field takes its state from the model. The App finds where `m.text` lives and writes the new text back there.

A handler takes `(model)` or `(model, msg)` and returns the next model, or `(model, effect)`. The first handler that
matches wins; one that returns `None` passes the message on.

## The view

`view(model)` returns a tree of nodes, or yields them from top to bottom. It only reads the model.

A widget tells the app what happened through a callback, a named function. `value=` says which item it is about:

```python
from tuitela import Button, Row


class Names(Model):
    name: Field = Field()
    saved: tuple[str, ...] = ()


def add(m: Names, name: str) -> Names:
    return m.set(saved=(*m.saved, name), name=Field())


def remove(m: Names, i: int) -> Names:
    return m.set(saved=m.saved[:i] + m.saved[i + 1:])


def names_view(m: Names):
    yield Input(m.name, placeholder="a name", on_submit=add)
    for i, name in enumerate(m.saved):
        with Row(gap=1):
            yield Text(name, grow=1)
            yield Button("Remove", on_click=remove, value=i)


App(Names(), names_view).run()  # (1)!
```

1.  No update: the callbacks do all the work.

## Where a key goes

A key goes to the first place that takes it, on the screen on top (a dialog is a screen). A widget that takes a key
changes its state and runs its callback. Your shortcut is an `@update.key` or a handler that is active. A key nobody
takes does what the App does with it: `q` or `ctrl+c` quit, and `esc` closes a dialog.

```mermaid
%% alt: A key goes to the App, then to the focused widget, then to tab, then to your update
flowchart TD
    key["key"] --> appkeys{"App key?<br/>(ctrl+t)"}
    appkeys -->|yes| picker["themes"]
    appkeys -->|no| widget{"widget<br/>takes it?"}
    widget -->|yes| callback["its callback"]
    widget -->|no| tab{"tab?"}
    tab -->|yes| focus["focus moves"]
    tab -->|no| update{"your<br/>shortcut?"}
    update -->|yes| handler["your code"]
    update -->|no| quit["quit: q<br/>close: esc"]
```

!!! tip "A shortcut that wins over the widget"

    A text field uses ++ctrl+w++ to delete a word. `keep=True` gives the key to your shortcut instead:
    `@notes.key("ctrl+w", help="close", keep=True)`.
