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

## Sub-models

A large app splits into parts that each have a model, an update and a view. `update.mount(path, sub_update)` sends
messages to the sub-model at `path`: its shortcuts (also in the footer), timers and callbacks work on it.
`Scope(child, path)` makes the widgets drawn inside it work on that sub-model.

```python
from tuitela import App, Col, Field, Footer, Input, Model, Row, Scope, Text, Update, fx


class Player(Model):
    volume: int = 5
    muted: bool = False


class Page(Model):
    draft: Field = Field()
    sent: tuple[str, ...] = ()


class Main(Model):
    player: Player = Player()
    left: Page = Page()
    right: Page = Page()


player = Update()


@player.key("+", help="louder", unless="muted")
def louder(p: Player) -> Player:
    return p.set(volume=p.volume + 1)


main = Update()
main.mount("player", player)  # `+` reaches m.player through `player`


def send_text(p: Page, text: str):  # works on a Page, not on Main
    return p.set(sent=(*p.sent, text), draft=Field()), fx.focus("draft")


def page_view(p: Page):
    return Col(Text(f"{len(p.sent)} sent"), Input(p.draft, on_submit=send_text))


def main_view(m: Main):
    pages = Row(Scope(page_view(m.left), "left", grow=1), Scope(page_view(m.right), "right", grow=1), gap=2)
    return Col(Text(f"volume {m.player.volume}"), pages, Footer())


App(Main(), main, main_view).run()
```

The path is a field name, a dotted path (`"pages.1"`) or a tuple (`("pages", 1)`). It can also be a property of the
model, so the open page of a gallery can be mounted: `update.mount(Shell.path, Shell.page_update)`.
`update.mount(other)` adds another `Update` on the same model, to split a big update by screen. With
`when="configuring", takes_keys=True`, it is a page that covers the others: while it applies, every key goes to it
alone.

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

## The modules

Your code imports names from `tuitela`. Each name loads its module on first use, so `import tuitela` is cheap.

```mermaid
%% alt: your app imports from tuitela, which loads core, render, layout, widgets and graphics
flowchart TB
    app["your app: from tuitela import ..."] --> api["tuitela (the public API)"]
    api --> core["core<br/>App, Model, Update, effects,<br/>workers, keys, focus routing, pilot"]
    api --> render["render<br/>Node, Text, Style, themes,<br/>buffer and diff, markup, animation, SVG"]
    api --> layout["layout<br/>Row, Col, Grid, Dock, Fit, Box, Panel,<br/>Viewport, SplitPane, Modal, Scope"]
    api --> widgets["widgets<br/>input, data, feedback, frame,<br/>dialogs, effects, editor, terminal"]
    api --> graphics["graphics<br/>Canvas, Plot, Image, QRCode,<br/>diagrams, node editor"]
```
