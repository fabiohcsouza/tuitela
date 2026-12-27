# tuitela

![tuitela](assets/images/banner.gif)

[![lint](https://github.com/fabiohcsouza/tuitela/actions/workflows/lint.yml/badge.svg)](https://github.com/fabiohcsouza/tuitela/actions/workflows/lint.yml)
[![test](https://github.com/fabiohcsouza/tuitela/actions/workflows/test.yml/badge.svg)](https://github.com/fabiohcsouza/tuitela/actions/workflows/test.yml)
[![release](https://img.shields.io/github/v/release/fabiohcsouza/tuitela)](https://github.com/fabiohcsouza/tuitela/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/tuitela.svg)](https://pypi.org/project/tuitela/)
[![Python](https://img.shields.io/pypi/pyversions/tuitela.svg)](https://pypi.org/project/tuitela/)
[![PyPI downloads](https://img.shields.io/pypi/dm/tuitela)](https://pypistats.org/packages/tuitela)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

English · [Português (Brasil)](README.pt-BR.md) · [Documentation](https://fabiohcsouza.github.io/tuitela/)

Terminal UIs in pure Python. Your app is one immutable model, an `update` that turns messages into a new
model, and a `view` that draws the model as a tree of widgets. Python 3.10+, no dependencies, Linux, macOS and
Windows 10+.

![The demo: moving through the pages and opening a dialog](assets/images/demo.gif)

## The idea

- **The state is one value.** A `Model` is a frozen dataclass. `.set(...)` returns a changed copy; nothing
  changes in place, so every frame is drawn from a value you can print, compare and test.
- **`update` and `view` are plain functions.** A key, a click, a timer or a finished job becomes a message;
  `update` returns the next model (and maybe an effect, like opening a dialog); `view` draws it.
- **Widgets wire themselves.** `Input(m.draft)` receives its state straight from the model. The App finds where
  that state lives, sends it the keys and writes the new state back. There is no binding code.
- **One way to do each thing.** A callback is a named function. A per-item action passes `value=`. A condition
  is a field or property name. A dialog is an effect that calls you back.

It has forms, lists and tables that stay fast with 100,000
rows, dialogs that stack, background jobs that report progress, mouse and themes out of the box, and a test
driver that runs the whole app without a terminal. Only the cells that changed reach the terminal.

## Install

```bash
pip install tuitela
# or
uv add tuitela
```

Try the demo without installing anything (Linux, macOS and Windows):

```bash
uvx tuitela
```

From source:

```bash
git clone https://github.com/fabiohcsouza/tuitela
cd tuitela
uv sync              # or: pip install .
uv run tuitela       # the demo
```

If an AI coding agent writes your app, give it the [tuitela skill](skills/tuitela/SKILL.md): which widget, layout or
effect to use for each case, the patterns the library expects and the mistakes to avoid.

```bash
npx skills add fabiohcsouza/tuitela
```

## A first app

`examples/counter.py`:

```python
"""Counter: the smallest tuitela app. + and - (or the buttons) change the value; ctrl+t themes; q quits."""

from tuitela import App, Button, Center, Col, Footer, Model, Panel, Row, markup


class Counter(Model):
    count: int = 0


def inc(m: Counter) -> Counter:
    """add"""
    return m.set(count=m.count + 1)


def dec(m: Counter) -> Counter:
    """subtract"""
    return m.set(count=m.count - 1)


def view(m: Counter):
    color = "$success" if m.count >= 0 else "$error"
    with Center(grow=1), Panel(title="Counter", padding=(1, 3)), Col(gap=1):
        yield markup(f"value: [bold {color}]{m.count}[/]")
        with Row(gap=2):
            yield Button("−", on_click=dec)
            yield Button("+", on_click=inc, variant="primary")
    yield Footer()


if __name__ == "__main__":
    final = App(Counter(), {"+": inc, "-": dec}, view).run()
    print(f"ended at {final.count}")
```

![The counter](assets/images/counter.svg)

The view yields its nodes from top to bottom, and `with` puts what is yielded in its block inside a container
(here a column, in a panel, in the center). `+` and `-` call `inc` and `dec`. Tab moves between the two buttons;
enter, space or a click presses one. `Footer()` lists the keys, and each label is the first line of the function's
docstring. `q` quits, `ctrl+t` opens the theme picker, and `run()` returns the final model.

## How it works

### The loop

Everything that happens becomes a message. `update` turns the message and the current model into the next
model. `view` draws that model; the App compares the new frame with the last one and writes only the cells that
changed.

```mermaid
flowchart LR
    events["key, click, paste, resize,<br/>timer, job result"] -->|message| update
    update -->|next model| model[("model")]
    update -.->|"effect: dialog, job, toast, focus"| app["App"]
    app -.->|"callback with the answer"| update
    model --> view
    view -->|widget tree| diff["render + diff"]
    diff -->|changed cells| terminal
```

### Where a key goes

A key goes to the first place that takes it.

```mermaid
flowchart TD
    key["key"] --> appkeys{"an App key?<br/>(ctrl+t)"}
    appkeys -->|yes| picker["theme picker"]
    appkeys -->|no| screen["the screen on top<br/>(a dialog is a screen)"]
    screen --> widget{"focused widget<br/>takes it?"}
    widget -->|yes| callback["widget state changes,<br/>its callback runs"]
    widget -->|no| tab{"tab or shift+tab?"}
    tab -->|yes| focus["focus moves"]
    tab -->|no| update{"update: an active<br/>@update.key or handler?"}
    update -->|yes| handler["your function"]
    update -->|no| quit["q or ctrl+c quit;<br/>esc closes a dialog"]
```

An open dropdown takes every key until it closes. A paste goes to the focused widget; the wheel goes to the
widget under the pointer.

### The modules

Your code imports names from `tuitela`. Each name loads its module on first use, so `import tuitela` is cheap.

```mermaid
flowchart TB
    app["your app: from tuitela import ..."] --> api["tuitela (the public API)"]
    api --> core["core<br/>App, Model, Update, effects,<br/>workers, keys, focus routing, pilot"]
    api --> render["render<br/>Node, Text, Style, themes,<br/>buffer and diff, markup, animation, SVG"]
    api --> layout["layout<br/>Row, Col, Grid, Dock, Fit, Box, Panel,<br/>Viewport, SplitPane, Modal, Scope"]
    api --> widgets["widgets<br/>input, data, feedback, frame,<br/>dialogs, effects, editor, terminal"]
    api --> graphics["graphics<br/>Canvas, Plot, Image, QRCode,<br/>diagrams, node editor"]
```

## Concepts

The snippets below run in order: a later one can use what an earlier one defined.

### Model and `.set`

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
assert before.draft.value == "" and after.draft.value == "buy milk"  # `before` did not change
assert after.done == 1
```

Use tuples, never lists. Widget states (`Field`, `ListState`, `TableState`, `SelectState`...) are models too.
`set_at`, `insert_at`, `remove_at`, `move` and `clamp` help with tuples.

### `update`, keys and handlers

An App takes a model, an update and a view. The update can be an `Update`, a dict of shortcuts, or nothing
when the widgets' callbacks do all the work:

```python
from tuitela import App, Col, Footer, Input, Model, Panel, Resize, Text, Update, fx


class Note(Model):
    text: Field = Field()
    saved: str = ""
    width: int = 0

    @property
    def dirty(self) -> bool:
        return self.text.value != self.saved


notes = Update()


@notes.key("ctrl+s", help="save", when="dirty")
def save(m: Note):
    return m.set(saved=m.text.value), fx.toast("saved", "success")


@notes.on(Resize)
def resized(m: Note, msg: Resize) -> Note:
    return m.set(width=msg.width)


def note_view(m: Note):
    title = "note *" if m.dirty else "note"
    return Col(Panel(Input(m.text, placeholder="write something"), title=title), Text(f"{m.width} columns"),
               Footer())


App(Note(), notes, note_view).run()
App(Counter(), {"+": inc, "-": dec}, view).run()  # a dict of shortcuts
```

- `@update.key(*keys, help=..., when=..., unless=...)` is a shortcut. `help` is its label in `Footer()`; keys
  that share a `help` show as one entry (`+/- zoom`). The focused widget takes its keys first (a text field uses
  ctrl+w to delete a word); `keep=True` gives the key to the shortcut instead:
  `@update.key("ctrl+w", help="close tab", keep=True)`.
- `@update.on(MsgType, attr=pattern, when=..., unless=...)` takes any message. `@update.on(Click, target="reset")`
  runs when the node drawn with `id="reset"` is clicked.
- `@update.every(seconds, when=...)` is a timer (see [Timers](#timers)).
- `update.fallback(fn)` gets what nothing else took.
- `when=` and `unless=` name a field or property of the model. A complex condition becomes a named
  `@property`. A shortcut that is not active also leaves the footer.

A handler takes `(model)` or `(model, msg)` and returns the next model or `(model, cmd)`. The first handler
that matches wins; one that returns `None` passes the message on. A cmd is an effect, a plain function (runs in
a thread), an async function, an async generator (each `yield` becomes a message) or a list of these.

### `view` and layout

`view(model)` returns a tree of nodes. Layout is a few containers:

```python
from tuitela import Box, Col, Dock, Fit, Grid, Header, Panel, Row, Span, Text, Viewport


def cards():
    return Grid(Span(Panel("over two columns", title="span"), cols=2), Panel("a"), Panel("b"), Panel("c"),
                Panel("d"), columns="1fr 1fr 16")


def lines():
    return Viewport(Col(*(Text(f"line {i}") for i in range(200))), grow=1)  # scrolls with the wheel


def layout_view(m: Note):
    narrow = Col(cards(), lines(), grow=1)
    wide = Row(Box(cards(), padding=(1, 2), width="40%"), lines(), gap=1, grow=1)
    return Dock(Fit({0: narrow, 100: wide}), top=Header("layout", "a demo"), bottom=Footer())


App(Note(), layout_view).run()
```

- `Row(...)` and `Col(...)` place children side by side or stacked; `grow=` shares the free space, `width=`
  takes cells or a percentage, `gap=` spaces them. A `None` child is left out: `Col(header if m.header else
  None, body)`.
- `Grid(columns="20 1fr 2fr")` sizes columns by count, width and share; `Grid(*cards, min_cell=24)` fits as many
  columns as it can; `Span(child, cols=2)` spans cells.
- `Dock(body, top=, bottom=, left=, right=)` gives the edges their own size and the body the rest.
- `Fit({0: narrow, 80: medium, 120: wide})` draws the child for the width it gets.
- Borders are `"square"` (the default; `set_border` changes it), `"rounded"`, `"double"`, `"heavy"`, `"dashed"`,
  `"dotted"` and `"ascii"`. `Rule("part", align="center")` draws a line with its title in the middle.
- `Row(a, b, c, justify="between")` places the room its children leave free: "start" (the default), "center",
  "end", "between", "around" or "evenly"; `align=` places them on the other axis. `min_height=` and
  `max_height=` limit a height as `min_width=` and `max_width=` limit a width.
- `Box` adds a border, padding, a title on the top border and a subtitle on the bottom one
  (`Panel(rows, title="Files", subtitle="9 of 459")`); `Panel` is a box whose border lights up when the focus is
  inside. `style="on $surface"` fills it with a color.
- `Viewport` scrolls its child and follows the focused widget (and the step marked in a `SequenceView`).
- `SplitPane(menu, page, ratio=0.2, maximum=0.4)` puts a divider between two panes, dragged with the mouse or
  moved with ctrl+←/→; `minimum` and `maximum` say how far it goes.
- `Center`, `Align`, `Spacer`, `Wrap`, `Layers`, `Collapsible` and `Tooltip` cover the rest.

Whole screens ready to copy (sidebar, list and detail, workbench, dashboard, chat, board, one column), each with what
a narrow terminal shows: [skills/tuitela/references/layouts.md](skills/tuitela/references/layouts.md), and live in the
demo, page Layouts.

### Views that yield

A view (and a `Component.build`) can also be a generator. What it yields makes a column, `None` is left out, and a
container opened with `with` takes what is yielded inside its block. These two views draw the same screen:

```python
from tuitela import App, Button, Col, Footer, Header, List, ListState, Model, Panel, Row, Text


class Todos(Model):
    todos: ListState = ListState(("milk", "eggs"))
    note: str = ""


def add(m: Todos) -> Todos:
    return m.set(todos=m.todos.add("bread"), note="added bread")


def clear(m: Todos) -> Todos:
    return m.set(todos=ListState(()), note="")


def call_view(m: Todos):
    return Col(
        Header("todo"),
        Row(Button("Add", on_click=add), Button("Clear", on_click=clear), gap=1),
        Panel(List(m.todos), title="tasks", grow=1),
        Text(m.note, style="$muted") if m.note else None,
        Footer(),
    )


def yield_view(m: Todos):
    yield Header("todo")
    with Row(gap=1):
        yield Button("Add", on_click=add)
        yield Button("Clear", on_click=clear)
    with Panel(title="tasks", grow=1):
        yield List(m.todos)
    if m.note:
        yield Text(m.note, style="$muted")
    yield Footer()


App(Todos(), yield_view).run()
```

- Both forms draw the same screen. A view that yields reads top to bottom, and `if` and `for` replace
  `x if c else None` and building lists; the examples and the demo are written this way. A short node is still a
  call: `yield Row(Text("name"), Input(m.name))`.
- `with` works on the containers whose children are a plain list: `Row`, `Col`, `Wrap`, `Layers`, `Grid`, `Box`,
  `Panel`, `Modal`, `Align`, `Center`, `Viewport`, and `Dock`, where the block is the body and the edges stay
  keywords (`with Dock(top=Header("app"), bottom=Footer()):`). Several nodes in a one-child container make a
  column. A container takes its children as arguments or from its block, not both; `with` outside a view that
  yields is an error.
- One `with` opens several containers, each inside the one before it:
  `with Center(grow=1), Panel(title="card"), Col(gap=1):`.
- `yield from part(m)` puts the nodes of another generator in the open container, as if they were written there;
  `yield part(m)` makes them a column of their own.
- What a view yields shares the screen like any column: the node that takes the free rows says so
  (`with Dock(bottom=Footer(), grow=1):`).
- Wherever a node goes, a generator is a column: `Panel(rows(m))`, `lazy(part, item)`, a screen's or a dialog's
  view, `render_to_string(view(m), 40, 10)`. The column grows when something in it grows.

### Widgets: state, callbacks and `value=`

A widget receives its state from the model: `Input(m.draft)`, `List(m.tasks)`, `Select(m.mode)`. Events go to
named callbacks on the widget, with the same name for the same kind of event everywhere: `on_click` (a button),
`on_change` (a new value), `on_pick` (an item chosen in a list, table, tree, menu or drawing), `on_submit` (text
sent), `on_cancel` and `on_close`. A callback is `(model)` or `(model, value)`, chosen by its arity, and returns
the model or `(model, cmd)`.

```python
from tuitela import Button, Checkbox, Col, Input, Panel, Row, Text, fx


class Signup(Model):
    name: Field = Field()
    agree: bool = False
    saved: tuple[str, ...] = ()


def set_agree(m: Signup, agree: bool) -> Signup:
    return m.set(agree=agree)


def add(m: Signup, name: str):
    if not name.strip():
        return m
    return m.set(saved=(*m.saved, name.strip()), name=Field()), fx.toast("saved", "success")


def remove(m: Signup, i: int) -> Signup:
    return m.set(saved=m.saved[:i] + m.saved[i + 1:])


def saved_row(i: int, name: str):
    return Row(Text(name, grow=1), Button("Remove", on_click=remove, value=i))


def signup_view(m: Signup):
    return Col(
        Panel(Input(m.name, placeholder="your name", on_submit=add), title="name"),
        Checkbox(m.agree, "I accept the terms", on_change=set_agree),
        *(saved_row(i, name) for i, name in enumerate(m.saved)),
        Footer(),
    )


App(Signup(), signup_view).run()
```

- Each state object appears once in the model; the App finds it by identity.
- Plain values (`bool`, `int`, `float`, `str`) cannot be found by identity, so their widgets take the value and
  an `on_change` callback: `Checkbox`, `Switch`, `Slider`, `RadioGroup`, `Tabs`, `Paginator`.
- `value=` replaces the event's value: `Button("Remove", on_click=remove, value=i)` calls `remove(m, i)`. This
  is how per-item actions work without lambdas.
- `Clickable(node, on_click=fn, value=i, tip="...")` makes any node a click target.
- `Autocomplete(m.draft, suggestions=rows, index=m.menu, columns=True)` is a command line: the names in columns
- `Autocomplete(m.draft, suggestions=rows, lines=8)` with a `Field(multiline=True)` is a message field: it grows
  with the text, and shift+enter, alt+enter or `\` before enter start a new line.
  over the field and the description of the marked one in a box. `ModalEditor(commands=...)` shows the same
  over its `:` prompt, with a fuzzy match, and `info=` puts the app's own text on its status line.
  `fuzzy_filter(text, rows)` keeps the rows whose letters appear in order, best first: the same match for rows
  of your own.
- `Help(pairs, rows=True)` lists a shortcut per line: in a `Panel` with a title, the menu of a key.
  `Finder(m.files, preview=show, boxed=True)` draws the list and the preview in a box each, and
  `fx.find(..., boxed=True)` opens it that way, with no window around it.
- `solid=True` is a second look, blocks of color instead of brackets and lines: a `Button` always filled with
  its variant's color (the focused one is lighter, bold and underlined), the marks of a `Checkbox`, a
  `RadioGroup` and a `Stepper`, a `Switch` that says ON or OFF, a filled `Slider`, the active tab of `Tabs`, and
  `Header` and `Footer` as bars. `look.set(solid=True)` makes it the default of every widget that does not say, the
  buttons of the dialogs included.
- `List`, `Table` and `Tree` also take a plain sequence; the App then keeps the marked row. Use `ListState`,
  `TableState` or `TreeState` when the model needs the index.

### Focus

Focus lives in the App, not in your model. The first widget drawn starts with it; tab and shift+tab follow the
order of the view; a click focuses the widget under the pointer; `focusable=False` keeps a widget out of the
tab order. From code, `fx.focus("path")` focuses the widget whose state is at that field path, and `fx.focus_back()`
returns to where the focus was; `fx.focus_next()` and `fx.focus_previous()` do what tab and shift+tab do:

```python
from tuitela import List, fx


class Search(Model):
    items: ListState = ListState(("apple", "banana", "cherry"))
    query: Field = Field()
    searching: bool = False


search = Update()


@search.key("/", help="search", unless="searching")
def start_search(m: Search):
    return m.set(searching=True), fx.focus("query")


def stop_search(m: Search):
    return m.set(searching=False), fx.focus_back()


def search_view(m: Search):
    field = Input(m.query, placeholder="search", on_submit=stop_search, on_cancel=stop_search) if m.searching else None
    shown = tuple(i for i in m.items.items if m.query.value in i)
    return Col(field, List(shown), Footer())


App(Search(), search, search_view).run()
```

A `Panel` lights its border when the focused widget is inside it. If the focused widget disappears, the focus
moves to the nearest one.

### Dialogs and effects

An effect is returned as the cmd. Every effect and dialog lives in one namespace, `fx`: `from tuitela import fx`,
then `fx.toast(...)`, `fx.confirm(...)`, `fx.work(...)`. Dialogs call your callbacks with the answer. Each one is a
modal screen made of real widgets, so the mouse, the wheel and paste work in it, and dialogs stack.

```python
from functools import partial

from tuitela import Change, Setting, fx, remove_at


class Doc(Model):
    title: str = "untitled"
    lines: tuple[str, ...] = ("one", "two", "three")
    wrap: bool = False
    words: int = 0


def rename(m: Doc, title: str) -> Doc:
    return m.set(title=title)


def delete_line(m: Doc, *, line: int) -> Doc:
    return m.set(lines=remove_at(m.lines, line))


def changed(m: Doc, change: Change) -> Doc:
    return m.set(**{change.key: change.value})


def counted(m: Doc, words: int) -> Doc:
    return m.set(words=words)


def count_words(text: str) -> int:
    return len(text.split())


def picked(m: Doc, command: str):
    return m, fx.toast(f"picked {command}")


doc = Update()


@doc.key("r", help="rename")
def ask_title(m: Doc):
    return m, fx.prompt("New title?", text=m.title, on_submit=rename)


@doc.key("x", help="delete line")
def ask_delete(m: Doc):
    return m, fx.confirm("Delete the first line?", yes="Delete", danger=True, on_yes=partial(delete_line, line=0))


@doc.key("p", help="commands")
def commands(m: Doc):
    return m, fx.find([("Save", "save", "ctrl+s"), ("Export", "export", "")], title="Commands", on_pick=picked)


@doc.key("s", help="settings")
def options(m: Doc):
    return m, fx.settings([Setting("wrap", "Wrap lines", m.wrap)], on_change=changed)


@doc.key("w", help="count")
def count(m: Doc):
    return m, fx.work(partial(count_words, " ".join(m.lines)), on_done=counted, name="count")


def doc_view(m: Doc):
    return Col(Text(f"{m.title}: {len(m.lines)} lines, {m.words} words"), *(Text(line) for line in m.lines),
               Footer())


App(Doc(), doc, doc_view).run()
```

When a callback needs more than the model and the answer, give it with `functools.partial`, as keyword
arguments after the model: `on_yes=partial(delete_line, line=0)` calls `delete_line(m, line=0)`. Do not park
that context in the model while the dialog is open.

| Effect | Callbacks |
|---|---|
| `fx.confirm(question, yes=, no=, danger=)` | `on_yes(m)`, `on_no(m)` |
| `fx.prompt(question, text=, placeholder=)` | `on_submit(m, text)`, `on_cancel(m)` |
| `fx.choose(question, options)` | `on_pick(m, option)`, `on_cancel(m)` |
| `fx.alert(*body, title=)` | `on_close(m)` |
| `fx.find(items, preview=)`: items are `str`, `(text, value)` or `(text, value, note)`; `ListGroup(label)` puts a header over them | `on_pick(m, value)`, `on_cancel(m)` |
| `fx.menu(items, at=(x, y))`, or `by=` the `key` of a widget to open next to it; `current=` marks one item, and `MenuItem(label, checked=)` is a switch that leaves the menu open | `on_pick(m, label)`, for a switch at each flip; `on_cancel(m)` |
| `fx.pick_file(start, only_dirs=, save=, name=)` | `on_pick(m, path)`, `on_cancel(m)` |
| `fx.pick_date(initial)` | `on_pick(m, date)`, `on_cancel(m)` |
| `fx.pick_color(initial)` | `on_pick(m, "#rrggbb")`, `on_cancel(m)` |
| `fx.pick_theme()` | `on_pick(m, name)`, `on_cancel(m)` |
| `fx.pick_look(more=, on_change=)` | `on_change(m, change)`, only for the settings in `more` |
| `fx.settings([Setting(...)])`: on/off, `options=` or a number with `minimum=`, `maximum=` | `on_change(m, change)` on each change, `on_close(m)` |
| `fx.work(fn, name=, own_thread=, stop=)` | `on_done(m, result)`, `on_progress(m, value)`, `on_error(m, "Type: message")`, `on_cancel(m)` |
| `fx.run(argv)`: hands the terminal to a program (an editor, a pager) | `on_done(m, returncode)` |

Other effects: `fx.toast(message, kind, title, subtitle=)` (a box in the corner, its border in the color of the
kind, the title on the top border and the subtitle on the bottom one), `fx.copy(text)` (clipboard over OSC 52),
`fx.screenshot(path)` (the frame on screen to a file: `.svg`, `.ans` or plain text),
`fx.focus(path)`, `fx.focus_back()`, `fx.focus_next()`, `fx.focus_previous()`, `fx.push(...)`, `fx.pop(value)`, `fx.send(msg)` and `fx.cancel(name)` for a running job.

`work` runs a function or a generator in a thread, or an async function or async generator on the event loop.
Each `yield` calls `on_progress`. A new job with a running job's name replaces it. A job with no `on_error`
shows its error in a toast, so a failure is never silent.

Thread jobs share the loop's pool of threads. A job that never ends takes `own_thread=True`, so it does not hold
one of them, and `stop=True` to be called as `fn(stop=event)`, a `threading.Event` set when the job is cancelled:

```python
def ping(stop):
    while not stop.wait(1):  # sleeps 1 s; a cancel wakes it at once
        yield measure()


def start(m):
    return m, fx.work(ping, name="ping", own_thread=True, stop=True, on_progress=pinged)
```

As the app ends, every job is told to stop and the ones on threads of their own get half a second to finish, so a
job's `finally` runs.

### Screens and your own dialogs

`fx.push(model, view, update=None, on_close=fn)` opens a screen with its own model, view and update. `fx.pop(value)`
closes it and calls `on_close(parent_model, value)`. With `modal=True` the screen is a dialog: esc, ctrl+c or a
click outside the `Modal` closes it with `fx.pop()`. The built-in dialogs are written this way. In a `Modal`, the arrows, pgup, pgdn, home and
end that nothing else takes scroll its `Viewport`.

```python
from tuitela import Modal, fx


class Rename(Model):
    name: Field


def submitted(r: Rename, text: str):
    return r, fx.pop(text)


def rename_view(r: Rename):
    return Modal(Text("New name:"), Input(r.name, on_submit=submitted), title="Rename", width=40)


def renamed(m: Doc, text: str | None) -> Doc:
    return m if text is None else m.set(title=text)


@doc.key("f2", help="rename")
def open_rename(m: Doc):
    return m, fx.push(Rename(Field(m.title)), rename_view, on_close=renamed, modal=True)
```

### Timers

```python
class Stopwatch(Model):
    seconds: int = 0
    running: bool = True


ticks = Update()


@ticks.every(1, when="running")
def second(m: Stopwatch) -> Stopwatch:
    return m.set(seconds=m.seconds + 1)


@ticks.key("p", help="pause")
def pause(m: Stopwatch) -> Stopwatch:
    return m.set(running=not m.running)


def clock_view(m: Stopwatch):
    return Col(Text(f"{m.seconds}s"), Footer())


App(Stopwatch(), ticks, clock_view).run()
```

The App starts the timer when `when=` turns true and stops it when it turns false. No message class and no
thread are needed.

### Sub-models: `mount` and `Scope`

A large app splits into parts that each have a model, an update and a view. `update.mount(path, sub_update)`
sends messages to the sub-model at `path`: its shortcuts (also in the footer), timers and callbacks work on
it. `Scope(child, path)` makes the widgets drawn inside it work on that sub-model.

```python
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

The path is a field name, a dotted path (`"pages.1"`) or a tuple (`("pages", 1)`). It can also be a property of
the model, so the open page of a gallery can be mounted: `update.mount(Shell.path, Shell.page_update)`.
`update.mount(other)` adds another `Update` on the same model, to split a big update by screen. With
`when="configuring", takes_keys=True`, it is a page that covers the others: while it applies, every key goes to it alone.

### Animation

Animated widgets read the App's clock and ask for their next frame. Your model needs no frame counter and no
tick message.

```python
from tuitela import Spinner
from tuitela.widget import Node, frame_now


class Blink(Node):
    """A dot that blinks twice a second, with no code in update."""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf, rect) -> None:
        dot = "●" if frame_now(buf, 2) % 2 == 0 else " "
        buf.put(rect.x, rect.y, dot, self.style.cell, rect)


def busy_view(m: Stopwatch):
    return Row(Spinner(), Text(" working "), Blink(style="$warning"))


App(Stopwatch(), busy_view).run()
```

`Spinner`, `Shimmer`, `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`, `Clock` and `Timer` work this way.
`Tween` (`ease="out"`; also "linear", "in", "in_out", "bounce" or your own function), `pulse`, `blend` and
`gradient` help with values and colors. Everything to write your own widget is in `tuitela.widget`: `Node`,
`Widget`, `Component`, `Buffer`, `Rect`, `frame_now`.

### Themes

Colors are theme tokens: `$primary`, `$secondary`, `$success`, `$warning`, `$error`, `$fg`, `$muted`, `$bg`,
`$surface` and `$border`. A style is a string (`"bold $primary on $surface"`) or a `Style`.

```python
from tuitela import Style, Theme


ember = Theme("ember", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
              primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")


def themed_view(m: Stopwatch):
    link = Text(("docs", Style(link="https://github.com/fabiohcsouza/tuitela")))  # a clickable link (OSC 8)
    return Col(Text("ember", style="bold $primary"), link)


App(Stopwatch(), themed_view, theme=ember).run()
App(Stopwatch(), themed_view, theme="nord").run()
```

There are 13 built-in themes: `tokyo-night` (the default), `catppuccin-mocha`, `catppuccin-latte`, `dracula`,
`everforest`, `gruvbox`, `kanagawa`, `light`, `nord`, `one-dark`, `rose-pine`, `solarized-dark` and
`solarized-light`. `ctrl+t` opens the theme picker with a live preview; `fx.pick_theme()` does the same from code.
`fx.pick_look()` opens a dialog with the theme, the borders and the look of each widget, applied as they change.
The color mode (truecolor, 256, 16, none) is detected and `NO_COLOR` is respected.

The theme, the default border, the solid look, the color mode and the default look of each widget with more than
one (tabs, input, progress, spinner, table grid, tree guides, paginator) are the library's look, kept in one object,
`look`. A widget's own option wins over it. `App(theme=, border=)` is a shortcut for it; from an update,
`fx.look(...)` changes it and draws the whole screen again. The gallery's `L` opens a dialog with all of them.

```python
from tuitela import fx, look

look.set(theme="nord", border="rounded", solid=True, colors="256")
look.set(tabs="pill", input="box", grid="full", spinner="arc")  # every Tabs, Input, Select... that does not say
print(look.theme.name, look.border, look.solid, look.tabs)  # nord rounded True pill
print(look.choices["tabs"])  # ("line", "box", "pill"): what each of these accepts


def go_dark(m: Stopwatch):
    return m, fx.look(theme="dracula")
```

### Testing

`tuitela.testing.Tester` drives the whole App without a terminal: focus, widgets, dialogs and toasts.

```python
from tuitela.testing import Tester, assert_snapshot

t = Tester(App(Signup(), signup_view), (60, 12))
t.click("name").type("Ada").press("enter")  # click a widget by the field path of its state
assert t.model.saved == ("Ada",) and "saved" in t.toasts
t.press("tab", "tab", "enter")  # the Remove button
assert t.model.saved == ()
assert_snapshot(t.app, 60, 12, "snapshots/signup.txt")
```

- `press`, `type`, `click(target)` (an id or key, a point `(x, y)`, or `click(text="Save")`), `scroll`, `paste`, `drag`, `hover`, `resize` and `send(msg)` drive it;
  `batch(*msgs)` applies messages read together, as one terminal read.
- `t.model`, `t.dialog` (the open dialog's model), `t.screen()`, `t.focus` and `t.toasts` read it.
- `t.tick()` fires each active `@update.every` timer once; timers do not run on their own.
- `Tester(app, cmds=True)` runs thread cmds, `work` and the App's `init` inline, to the end.

`assert_snapshot(node_or_app, width, height, path)` compares the frame with a file. A missing file fails; write
or rewrite snapshots with `TUITELA_UPDATE_SNAPSHOTS=1`.

The pilot drives the real event loop, headless or in a terminal:

```python
async def script(pilot):
    await pilot.press("+")
    await pilot.press("+")
    await pilot.wait_for("value: 2")


final = App(Counter(), {"+": inc}, view).run(autopilot=script, headless=True)
assert final.count == 2
```

A recorded tour: with `record=` and `tour=Tour()` the script runs at a human pace (`Tour(typing=0.08, step=0.6)`),
and the recording shows the pointer, a ripple on each click and the keys pressed (`pointer=False`,
`captions=False` turn them off). Without a recording the same script runs at once.

```python
from pathlib import Path

from tuitela import Tour, cast_to_svg, export_gif

App(Counter(), {"+": inc}, view, record="tour.cast").run(autopilot=script, headless=True, tour=Tour())
Path("tour.svg").write_text(cast_to_svg("tour.cast"), encoding="utf-8")  # an animated SVG, nothing to install
export_gif("tour.cast", "tour.gif")  # a GIF, through the external `agg` when it is on PATH
```

A tour file keeps the steps as data, so the recording can be made again with one command
(`uv run tuitela tour examples/tours/todo.toml`, Python 3.11 or newer):

```toml
app = "../../examples/todo.py:Todos"   # a .py file or a module, and an App or the model's class in it
size = [60, 16]
cast = "todo.cast"                     # written beside the file, or in `--out DIR`
svg = "todo.svg"
steps = [
    { click = "draft" },
    { type = "buy milk" },
    { press = "enter" },
    { wait_for = "task added" },
    { screenshot = "todo-added.svg" },
]

[tour]
step = 0.6
```

Steps: `type`, `press` (a key or a list), `click` and `hover` (an id, or a list such as `["todos", 0]`), `wait_for`,
`pause` and `screenshot`.

### Performance

Only the cells that changed are written, inside one synchronized update. When a band of rows scrolls, the
terminal moves it and only the new rows are sent. A flood of messages from a worker is drawn at most 30 times a
second, while keys still draw at once.

For long lists, `each(items, fn, *shared)` builds one subtree per item and reuses it while the item (and
`shared`) stay equal; `lazy(fn, *args)` does the same for one expensive part of a view:

```python
from tuitela import each, lazy


class Feed(Model):
    lines: tuple[str, ...] = tuple(f"message {i}" for i in range(10_000))
    compact: bool = False


def line_view(line: str, compact: bool):
    return Text(line if compact else f"· {line}")


def summary(count: int):
    return Text(f"{count:,} messages", style="$muted")


def feed_view(m: Feed):
    return Col(lazy(summary, len(m.lines)), Viewport(Col(*each(m.lines, line_view, m.compact)), grow=1))


App(Feed(), feed_view).run()
```

`List`, `Table`, `Tree` and `Log` draw only the visible rows; the modal editor and `TextArea` read only the lines
on screen; Markdown is parsed by block and cached; a `Viewport` draws only its window. A built node never
changes, which is what makes these caches safe.

To see where the time goes, run any app with `TUITELA_PROFILE=1`: it prints per-frame times by phase (view,
render, diff, write) when the app ends. `App(meter=True)` with a `FrameMeter()` in the view shows the same
numbers live.

![The stress example: every load at once with the frame meter](assets/images/stress.svg)

## Catalog

Every public name, from `tuitela`. The demo (`uv run tuitela`) shows each widget live, with its code.

**App and model**

- `App`: runs a model, an update and a view; `run()` returns the final model. `AppKeys`: its own keys (quit,
  theme picker, `?` help panel with every active key (`esc` closes it), `ctrl+p` command palette, screenshot, recording).
  `App(toasts="top-right", toast_bar=True)`: where toasts show and a bar of their time left.
  `App(settings="myapp")` keeps the look (theme, border, widget looks) between runs, in the user's config
  folder, or in the file a `Path` names.
  `App(accessible=True)` (or `TUITELA_ACCESSIBLE=1`): plain lines a screen reader can follow. `run_inline`: a
  small app below the prompt.
  `App(select=True)`: a drag in a `selectable` node selects its text and copies it. `App(select_menu=[("Reply", reply)])`
  also shows those buttons beside the selection; a click calls `reply(model, selected)`, a `Selected` with the `text` and
  the `path` of its widget.
- `Model`: base of the state (a frozen dataclass with `.set`). `Field`: editable text with cursor, selection
  and undo.
- `Update`: decorators `key`, `on`, `every`, `fallback` and `mount`.
- `Quit`, `fx.quit`: end the app (`fx.quit` asks first with `confirm_quit`, which
  returns a question text or a dialog of its own, such as `fx.choose`). `Resize`: the terminal size.
- Messages: `Key`, `Click`, `Release`, `MouseMove`, `Scroll`, `Paste`, `FocusIn`, `FocusOut`, `SetLook`.
- Tuple helpers: `set_at`, `insert_at`, `remove_at`, `move` (`by=` steps or `to=` a position), `clamp`, `approach`.
- Drag and drop: `Drag`, `drag_ghost`, `dropped_paths`, `move_between`.

**Effects and dialogs**, all in `fx` (`from tuitela import fx`)

- `fx.toast` (`Toast`, drawn by `Toasts`); `fx.copy`; `fx.focus`, `fx.focus_back`,
  `fx.focus_next`, `fx.focus_previous`; `fx.send`; `fx.push`, `fx.pop`; `fx.run`; `fx.look`; `fx.quit`.
- `fx.work`, `fx.cancel`: background jobs.
- `fx.confirm`, `fx.prompt`, `fx.choose`, `fx.alert`, `fx.find`, `fx.menu`: questions and pickers.
- `fx.pick_file`, `fx.pick_date`, `fx.pick_color`, `fx.pick_theme`, `fx.pick_look`, `fx.settings` with `Setting` and
  `Change`; `ThemePicker`.

**Layout**

- `Row`, `Col`, `Stack`: side by side or stacked. `Wrap`: breaks onto new lines. `Grid`, `Span`: cells.
- `Dock`: edges around a body. `Fit`: the child for the width. `Align`, `Center`, `Spacer`: placement.
- `Box`, `Panel` (`kind="warning"`: a callout in the kind's color), `Rule` (`border="dashed"`...): borders,
  titles, padding. `Viewport`: scrolling (the wheel, shift+wheel sideways with `sideways=True`, and its
  scrollbars dragged with the mouse). `SplitPane`, `SplitPaneState`: two panes.
- `Collapsible`, `CollapsibleState`; `Tooltip`; `Layers`, `Modal`: drawing on top.
- `Menu`, `MenuItem`, `MenuState`: menu bar or list with submenus. `Scope`: a view over a sub-model.

**Input**

- `Input` (`password=`, `mask=`, `prefix=`, `suffix=`; `look="box"`, `"underline"` or `"filled"` with a `label=`;
  `unmask`), `TextArea` (tab indents, enter keeps the indentation; shift+tab always leaves it).
- `Button` (`link="https://..."`: a focusable link), `Clickable`, `Checkbox`, `Switch`, `Slider`, `RadioGroup`.
- `Select` (the `look=` and `label=` of `Input`), `SelectState`; `Autocomplete`, `AutocompleteState`; `Tags`, `TagsState`; `Calendar`, `CalendarState`.
- `Form`, `FormState`, `FormItem`, `FormField`: declarative forms with validation; `kind="multi"` (a tuple of
  options) and `page=` (a form in steps, with Back and Next).
- `KeyValueEditor`, `KeyValueState`, `KeyValueRow`: editable key-value rows.
- `ModalEditor`, `ModalEditorState`, `EditorCommand`: a Vim-like editor.

**Data**

- `List`, `ListState` (`multi=True` for checkboxes; `ListGroup` headers and `None` separators, `disabled=`,
  `filter=True`); `Table`, `TableState` (sort, edit, drag rows; `cursor="cell"` or `"column"`, `fixed_columns=`,
  `fixed_rows=`, `footer=`, `widths=`, `min_col=`, `grid="full"`...; a cell may be a node:
  `Text("up", badge="success")`, `Sparkline(values)`).
- `Tree`, `TreeNode`, `TreeState` (`guides="bold"`...), with `file_roots`, `json_tree` and `ast_tree`.
- `Tabs` (`body=` the active tab's page, `look="box"` or `"pill"`, `vertical=True`; a row with more tabs than fit
  scrolls to keep the active one in sight; `trailing=` an item after the last tab, such as a "+" that opens a new
  one); `Finder`, `FinderState`,
  `fuzzy_match`; `Log`, `LogState`, `LogHandler` and `Logged` (the `logging` module into a
  `Log`); `Markdown` (`toc=True`: its headings beside it; `on_run=`:
  a ▶ on the blocks of shell commands); `Code` (`marks=` in the gutter).
- `Pretty` (any Python value), `Traceback` (an exception), `Bullets` (•, 1., a., i. lists).

**Feedback**

- `Progress` (`look="line"` or `"segments"`; `Task` rows with count, rate and ETA), `Spinner` (`kind="arc"`...),
  `Gauge`, `Sparkline`, `BarChart` and `LineChart` (`format="{:.0f} ms"` for the values; `LineChart(legend=)`
  names its series), `Heatmap`.
- `BigText`, `Shimmer`, `Diff` (`side_by_side=True`), `Paginator`, `Stepper`.
- `Timer`, `TimerState`, `format_duration`; `FrameMeter`.

**Frame**

- `Header`, `Clock`, `Footer`, `Help`, `Breadcrumbs`. `Header(title, left=, center=, right=)` takes a node, a
  text or several in each place: buttons to go back, a search field, a status and actions. `Footer()` dims a shortcut whose key the focused widget takes
  first (a text field types it); a click still runs it. A shortcut given `keep=True` is not dimmed.

**Effects**

- `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`.

**Graphics**

- `Canvas`, `Plot`; `Image` (PNG, GIF, PPM, SVG; `protocol="auto"`, "blocks", "kitty", "sixel" or "iterm2"), `Bitmap`,
  `Pixels`;
  `QRCode`.
- `Diagram`, `Graph`, `GraphNode`, `GraphEdge`, `GraphView`, `Sequence`, `SequenceView`. A sequence is also a call
  ladder: `message`, `reply`, `note` and `stream` (a two-way line) take `aside="+0.213"` and `style=`, and
  `SequenceView(calls, selected_step=m.step, on_pick_step=show)` marks a step with ↑/↓ or a click. Inside
  `Viewport(..., anchor="bottom")` it follows a ladder that grows and keeps the marked step in view;
  `sticky=True` keeps the participants on top, `gap=1` puts a blank row above each step and
  `calls.detail("Alice", "10.0.0.1")` a second line in a participant's box. `compact=True` draws a step per row,
  with the text in the arrow and the participants without boxes, across the whole width. `detail=` in a message is a
  muted line under its arrow, for an address or a codec.
- `NodeEditor`, `NodeEditorState`, `NodeBox`, `Wire`.

**Terminal**

- `Terminal`, `TerminalState`: a shell or any program inside a widget (Linux, macOS and
  Windows 10 1809 or newer, through ConPTY). With `App(select=True)` a drag copies its output.

**Drawing and styles**

- `Text` (`badge="success"`: a chip), `markup`: styled text. `each`, `lazy`: cached subtrees. `render`,
  `render_to_string`, `save_frame`.
- `Style`; `Theme`, `THEMES`.
- `look`: the theme, the default border, the solid look, the color mode and each widget's default look
  (`look.set(...)`, `look.theme`, `look.tabs`...).
- `Tween`, `Spring` (a value that follows its target), `pulse`, `blend`, `gradient`.
- `Pilot`: drives a running App (see [Testing](#testing)).

**Your own widgets**, in `tuitela.widget` (`from tuitela.widget import Node, Widget`)

- `Node`, `Widget`, `Component`: the bases. `Buffer`, `Rect`: what `_render` gets. `frame_now`: animation.
- `BrailleCanvas`, `Copies` (a click target that copies), `slide`, `area_text`, `decode_png`, `decode_gif`,
  `decode_ppm`.

## Examples

Run them from a clone of the repository. Every screenshot and animation is in the [gallery](docs/README.md).

**Counter** (`uv run python examples/counter.py`): the first app above. `+` and `-` or the buttons change the value,
which turns red below zero.

![Counter: the keys, then the buttons](assets/images/counter-demo.gif)

[Still image](assets/images/counter.svg)

**Todo** (`uv run python examples/todo.py`): a list, a text field, a confirm dialog, focus moves and an undo
for the task just deleted.

![Todo: adding a task, checking it and clearing the done ones](assets/images/todo-demo.gif)

[Still image](assets/images/todo.svg)

**Pomodoro** (`uv run python examples/pomodoro.py`): focus and break cycles with `@update.every`, `BigText`, a
gradient `Progress` and a `Slider` for the length. Every fourth break is a long one.

![Pomodoro: a one-minute cycle, paused, then skipped to the break](assets/images/pomodoro-demo.gif)

**Countdown** (`uv run python examples/countdown.py`): several timers at once, with a name when you type one
(`tea 3:00`), big digits or an arc, and fireworks when one ends.

![Countdown: a preset and a custom timer, digits then the arc, fireworks at the end](assets/images/countdown-demo.gif)

**Explorer** (`uv run python examples/explorer [folder]`): a file tree with image, code, Markdown and hex
previews, bookmarks, sizes and guarded file actions. The preview follows a file that another program changes.

![Explorer: a text file, Markdown, an image and code in the preview](assets/images/explorer-demo.gif)

[Still image](assets/images/explorer.svg)

**Monitor** (`uv run python examples/monitor`): a chart per metric (cores, memory, network, disks) and a process
table or tree, read from `/proc` on Linux and simulated elsewhere.

![Monitor: live readings, the process tree and a filter](assets/images/monitor-demo.gif)

[Still image](assets/images/monitor.svg)

**Editor** (`uv run python -m examples.editor [file]`): a modal editor with buffers, a file tree, a finder and
project search. It asks before saving over a file that changed on disk; `:e!` reads it again.

![Editor: a change, the file tree and a substitution](assets/images/editor-demo.gif)

[Still image](assets/images/editor.svg)

**Pipeline** (`uv run python examples/pipeline.py`): dataflow on the node editor. Boxes and wires move with the
mouse or the keys, and every value is recomputed when something changes.

![Pipeline: a number changes, then a box is added and undone](assets/images/pipeline-demo.gif)

**Terminal** (`uv run python examples/terminal.py`): your shell inside a panel (`cmd.exe` on Windows).

![Terminal: a few commands in a shell](assets/images/terminal-demo.gif)

**Mux** (`uv run python examples/mux.py`): a terminal multiplexer with splits, tabs, zoom and typing into every
pane at once.

![Mux: a split to the right, one below, a command in each pane and a zoom](assets/images/mux-demo.gif)

**Inline** (`uv run python -m examples.inline [name]`): small UIs inside a plain script: confirm, lists, text,
masked input, password, progress, spinner and table. Without a name they run one after the other.

![Inline: a question, a choice and a progress bar inside a plain script](assets/images/inline-demo.gif)

**Stress** (`uv run python examples/stress.py`): a 100,000-row table, a log fed thousands of lines a second,
charts at 60 fps and a long Markdown document, all at once, with the frame meter.

![Stress: every load at once, with the frame meter](assets/images/stress-demo.gif)

[Still image](assets/images/stress.svg)

**Chat** (`uv run --group chat python -m examples.chat`): an AI chat that streams answers, mentions files with `@`, runs
`/commands` on the conversation and the agent, and asks before writing files or running commands. Short commands that
only read the project (`ls`, `head`, `grep`, `cd`…) run without asking. `ctrl+p` lists every option by subject, each with
its key. A big paste shows in the field as a marker, `[Pasted text #1 +120 lines]`, and is sent whole. A click on the
marker, or `alt+o`, opens its text in a window that only reads; in a message you sent, the marker shows it as it
was sent. The file tools stay inside the folder of the conversation, and commands start there. On Python 3.15
(`uv run -p 3.15 --group chat python -m examples.chat`) it opens in under a second: the libraries of the agent load
after the first screen. Older versions load them first, which takes a few seconds.

Before a write, the dialog shows what it changes, with line numbers, or says why it cannot. If the file changes while
you read, nothing is written and the assistant has to ask again.

A command that only does the work of a file tool is refused, and the assistant is told which tool to use: `cat` to read
a file, `sed -i` to change one, `echo`, `tee` or a heredoc to write one. Sending the output of a program to a file is
still fine. In a git repository, Changes also shows the files a command changed, with the diff of each one.

`alt+c` adds who answers: OpenRouter, Anthropic, OpenAI, DeepSeek, Groq, Ollama on your machine, or another provider,
at any address compatible with the API of OpenAI or of Anthropic. A form asks for the key and keeps it in
`~/.local/state/tuitela-chat/auth.json`, which only your user can read; `OPENROUTER_API_KEY` in the environment works
too. `/model` then lists the models of every provider you added, and the next chat starts with the one you picked last.

Another agent can also answer in a chat, over the [Agent Client Protocol](https://agentclientprotocol.com): Codex
(`codex-acp`), Antigravity (`agy acp`) or any program that speaks it. Install it and sign in to it, then add it in
`alt+c` with the command that starts it. It works with its own tools and model, in the folder of the project: before it
writes or runs, it asks, and the mode of the chat decides, with the change on the screen. It reads files by itself, so
your read rules hold only for what it asks. Your skills, hooks, MCP servers and sub-agents stay out of its chats, and
Home, `/goals`, `/loop`, `/compact`, `/tidy` and the side chat need a model of a provider. The state folder of the chat
is out of its reach on Linux with bubblewrap. An agent whose login is in the keyring of the system needs a switch in its
form, since other passwords may be there.

Several conversations run at once, each in its own project: `ctrl+n` opens one while the others go on, `alt+↑` and
`alt+↓` move between them, `ctrl+g` finds one and `alt+p` opens another folder. Each one is a tab over the conversation,
with `×` to close it and `+` for a new one. The list on the left (from 134 columns) says what each agent is doing,
with its sub-agents under it. Under the list is how many conversations are in each state, and a click goes to the next
one: Needs input, Working, Ready for review, Idle or Failed.

When a chat that may edit starts a turn in a project where another chat of the window is working, it gets a git worktree
of its own, so neither overwrites the other. It begins with the last commit and your uncommitted changes, on a branch
named in the conversation, and what you set for the project holds in it. Files that git ignores stay behind, and so do
those the read rules do not let the agent read. The work stays on the branch until you merge it. When the chat closes, a
worktree with nothing new is removed, and one with work is kept in `~/.local/share/tuitela-chat/worktrees`.

"archive" in `ctrl+p` takes chats and projects you are done with off the lists. A project goes with its chats, and Home
no longer hands it tasks. Nothing is deleted, no file of the project is touched, and "bring back" lists them: opening one
brings it back, as opening its folder does.

The row under the field tells where the agent works (the folder, this computer or a remote one, the branch) and what
answers: the tools, the model and the thinking, each with a menu. Every conversation has its own. The tools are the web
search and the MCP servers of the project, and you switch several without closing the menu. Each sub-agent can have a
model too: you pick it in `/agents`, or ask the assistant for one ("open a sub-agent with haiku").

In the settings (`f2`), **Model** also takes a model for each kind of work, in every conversation: a fast one for the
summaries and `/tidy`, one for the sub-agents and one for the chats Home opens. Without one, nothing changes.
**Permissions** lists commands that run without asking, for this project or every project. Only tests, builds,
`git status` and `git log` can be on it (`uv run pytest`, `make test`); `grep`, `find`, `git diff` or an interpreter
keep asking. A test command also takes files of the project and `-q`, `-v`, `-x`; nothing else is added to what you
wrote. A line that names a secret or a place out of the project asks. Tests and builds run the project's code, though,
which can read and change files.

The row over the field has the permission mode, the cost, the time worked, and buttons for the changes, the plan, the
tasks and the panels. While the assistant works, its plan is a list there, with the time of the current step. Under
each answer is who wrote it, in how long and how fast.

`+` in the field mentions a file, runs a command or adds tools. `alt+r` records what you say, and again writes it in
the field, for you to read before it goes. It needs `pw-record` or `arecord`, and OpenAI or Groq among your providers:
the recording goes to that provider and is then deleted.

`f2` opens the settings in a window, in sections with a search: general, model, providers, agents, skills, rules,
prompts, tools, variables and memory. A file opened from there comes back to the same row when you close it.

`alt+l` opens the look: the theme, the borders and how tabs, fields, progress and spinners are drawn. The chat keeps it.

Agents, skills and rules are files of yours, listed in the settings (`/agents`, `/skills`), each one on in every project
or only in some:

- An **agent** is a sub-agent with its own instructions and model, and may change files or only read. You can
  also rewrite the instructions of the assistant, of Home and of the three sub-agents it starts with, and
  go back to the original.
- A **skill** says how to do something: a folder with a `SKILL.md` and other files, such as examples and scripts. The
  assistant reads its description and opens the rest when the task calls for it; `/its-name` in the field asks for it.
- A **rule** goes in the instructions of every agent where it is on.

You write them in the editor of the chat, or bring skills from a git repository by its address (`owner/repo` on GitHub).
A list shows what the repository has, with the whole text of each skill and a warning where one looks risky. Nothing in
it runs, only the ones you accept are kept, and they stay off until you turn them on. "Look for a new version" shows
what changed before it takes the place of yours. What you remove goes to an archive.

**Prompts** (`/prompts`) holds the texts the chat tells a model. Yours to change: the instructions of the assistant, of
Home and of the sub-agents, of the side chat, both summaries, `/tidy`, `/goals` and `/loop`, and, for each permission
mode, a text the assistant and its sub-agents are also told while in it (empty at first; it allows nothing more). Each
one has Edit, Compare with the original and Back to the original, and yours is used from the next turn. The texts for
goals and for a loop at a set time keep `{goal}` and `{every}`, which the app fills in. A text of yours that is empty
or lost one of these stops what uses it and says why. An update never erases yours: when the original changed, the row
says so, Compare shows what changed in it, and "Keep mine" clears the notice. What protects you, and what the app says
by itself, is listed there to read only, and is said whatever your texts say.

"From Claude Code", in the same settings, brings what you already wrote for it: the agents, the skills and the rules of
`~/.claude` and `~/.agents`, with `CLAUDE.md`, `AGENTS.md` and `CONTRACT.md` as rules. The same list shows the whole text
of each one. An agent that had no tool to edit there only reads here, and its model is not kept, since the names differ.
What you accept is copied and is on in every project. Opening it again lists only what is new or changed there.

The assistant can answer with something to look at instead of words: an artifact, made of components of tuitela. It has
tables, bars, lines, heatmaps, diagrams, trees, steps, progress, code, differences, pixel drawings, boxes, columns and
buttons that write a request in the field for you to send. It sends them as data, which the chat checks and draws; no
code runs. An artifact stays in the conversation, and `f9` opens the whiteboard beside it, with the last version of
each one. Ask for a change and the new version takes the place of the old.

For a text to read or keep, such as a plan, a report or a script, the assistant writes a document. In the conversation
it is one line with its name and size. A click opens it on the whiteboard, with Markdown formatted and code in colors.
Select a part of it to answer, use Source to see the Markdown as written, Copy for the whole text, or Save… to write it
as a file. It is not in the project
until you save it: you say the name, inside the folder of the chat, and a file that is already there is replaced only
after you confirm. A new version replaces the whole document, and the lines of the earlier ones open the latest.

The assistant hands work to three sub-agents (an explorer and a reviewer that only read, and a worker that writes), and
leaves commands such as a development server running. It does the short work itself, and hands out only what is long or
can go on apart. `/tasks` shows what each one is doing, with a button to stop it; the commands stop when the chat
closes.

The assistant waits for these sub-agents before it answers, and each one is a chat. A click on it opens a window over
the conversation with what it was asked, its thinking, its
tools and its answer, and a field to write to it. While it works, your message reaches it at its next step; after that,
it goes on from where it ended, with the permissions of the conversation, and the assistant is not told. It starts with
the task the assistant wrote and, when the assistant finds that it needs it, with a copy of the conversation. `esc`
goes back and `ctrl+c` stops it.

Long work can also run in the background: a sub-agent does it alone, and the conversation goes on. You start one with
`/bg review the last commit`. The first word can be the agent (`/bg reviewer review the last commit`); without one it is
the worker. The assistant and Home start them too, and a conversation runs up to four at once. A background task is not
in the list of chats: it is in the tasks pane, with what it is doing, its time and a button to stop it. When it ends, a
notice says so and its report enters the conversation. The agent that started it reads the report and goes on, as soon
as the conversation is idle. For one you started with `/bg` no turn begins, and the agent knows the report from your
next message on. View transcript, on its card, shows all it did, and after it ends a button there turns it into a chat
of its own.

`/tasks` opens the tasks pane beside the conversation, and so do the `tasks` count above the field and the Tasks line of
the panel on the right. Each sub-agent, background task and command that runs has a card with its time and a button that
stops it, as do the loop, with when it runs next, and the goals. A click on a card opens what was asked, what it is
doing and what came of it. Stop all tasks asks first and does not stop the answer of the assistant. What finished is
folded at the bottom. The pane takes the place of the files and of the whiteboard, and `×` or `/tasks` closes it.

A background task has the mode the conversation had when it started. When you lower the mode of the conversation, that of
the task goes down too, and it comes back up when you raise it, never above the one it started with. Its requests show
in the same dialog, which says who asks. What you told the conversation not to ask again, a task still asks. One that
edits does not start in a folder where another chat is working. The tasks stop when their chat or the app closes, and
the question before closing says how many there are.

When the assistant or Home start one that edits, they give it its files: it writes no other with the file tools, and
nobody else in the conversation writes them while it runs, so tasks that run together do not overwrite each other. It
does not check commands of the shell. A task you start with `/bg` has no list.

Each background task has its own limit of money and tokens, so the agents start at most ten in a conversation until you
write again. Those you start with `/bg` do not count. And if another chat wrote to the conversation since your last
message, the turn that a report starts asks before each write and command, as a turn of that chat does, until you write.

Select a text with the mouse, in the conversation, the terminal, a file or an artifact, and two buttons show beside it.
Reply puts it in the field as a marker, after what you already wrote (`[Quote from the terminal #1 +5 lines]`), and it
is sent whole, with where it came from. Ask in side chat puts it in the field of the side chat.

The side chat (`alt+q`) is a window at the right where you ask about the conversation while the assistant works. It
starts with a copy of the conversation, with the turn going on, and only reads the project. The assistant does not see
what is said there. `esc` goes back, `alt+q` opens it as you left it, and `ctrl+n` in it starts another one with the
conversation as it is now. It costs what any turn costs, and counts in the conversation; it ends when the chat closes.

Agents of different conversations
write to each other: a message wakes an idle one, up to five times in a row until you write again, and what it does
then always asks first, whatever the mode of its conversation. One message is different: what Home sends, in a turn you
started, to a chat it opened keeps the mode of that chat, never above the one of "Chats that Home opens". A message nobody read before the chat closed is there
when its conversation opens again.

The app opens in Home, a chat that is always there, first in the list and apart from the projects, as you left it.
`alt+a` goes back to it from any chat (while the agent works, enter queues your message
for its next step, `alt+g` sends it now, and shift+enter, alt+enter or `\` and enter start a new line), and `/clear` is
what empties it. Talk to it about anything, or ask it to hand a task to a project. It
runs a background task there, with no chat to look after, or opens a chat when you ask for one or the work is long and
you want to follow it; the answer comes back to it either way. A background task of Home that edits has at most the mode
of the chats it opens (below). It also does the small things
itself: it reads, searches and edits files and runs short commands in the projects you have opened and in its general
folder, naming the project in each call, under that project's read rules, allowed commands, approval dialog and sandbox,
in the mode of Home (`read-only` unless you change it). In a turn another chat started it is `read-only` whatever that
mode, and what you allowed does not count. In such a turn it also asks you before each read of a project (a file, a
search, a listing) and before every command, also `ls` or `git status`: the request names the chat that wrote, the
project and the path or command, a yes is for that call alone, and the turn waits for you. It does not change a project where another chat is working. It reads its
terminal (`f3`) as the others do. An MCP server works there once you turn it on for Home, and in a turn another chat
started each call of its tools asks you too, for that call alone. It
only opens chats in projects you have opened before, or in `~/.config/tuitela-chat/general` for what belongs to no
project, up to five in one answer. A task that only reads starts in `read-only`; one that changes files starts in the
mode you chose in the settings (`f2`, "Chats that Home opens"): `edit` unless you say otherwise, which writes the files
of the project without asking and still asks before commands. The agent of Home cannot ask for more. That first turn is
not one of a message from another chat: what you allowed for the project holds in it. `shift+tab` or `/permissions`
changes the mode of any chat at any time, also while it works (from its next call on) or while it asks you something.
When a message of another chat or a goal started its turn, Home asks before each chat. "Handed out", in the panel on the right, has the last 20 tasks with the state
of each, and a click opens the chat. A chat that ends without writing back, fails, or is closed in the middle of the
task makes the app tell Home, and what it had answered is saved. One with no sign from its agent for three minutes shows
"Quiet" and for how long. Beside the state, there and in the list of chats, are the steps done of the plan of the chat
("Working 3/7"). Ask Home how the tasks are going, and it sees each of them with its steps, closed ones too. Each chat it opens gets a short title, which Home can change; a name you give (`/rename`, or a click on the title)
stays. Ask it to archive a chat it opened, and it does once that chat is
done. With two windows of the chat open, Home is in the first.

The chats you have open come back when you open the app again, until you close or archive them, each with its history,
model, permissions and task. Their text shows first, and you can write in one as soon as its history is read, a few
seconds later. An agent that was working goes on, one every few seconds. What it was running is not run
again: the call shows as interrupted and the agent checks before it repeats it, and what waited for your permission or
answer is asked again. In the settings (`f2`) you can be asked first, or have them wait for you. Agents do not work
while the app is closed; background commands and tasks, sub-agents, loops and goals end with it.

`f6` opens the files of the project beside the conversation (in its place under 114 columns): the tree and the
previews of the explorer example, and `enter` or `alt+e` opens a file in the modal editor, which opens and saves only
inside the project. An open file follows what the agent writes; one with unsaved changes is kept, and saving it asks
first. `f7` is focus mode: only the conversation, the files when they are open, the field and the permission mode.

`f3` opens your own shell under the field, in the folder of the project. A drag selects its output and copies it. Blocks
of commands in an answer have a `▶`, which runs them in that shell, as they show, when you click. It clears what was
typed at the prompt, waits for a program that is running to end first, and asks before a block of more than 20 lines.
When the command ends, the assistant goes on by itself from its output. The assistant can read
this terminal and wait for a command to end, in every permission mode, with your keys and the secrets of `alt+v` masked;
only you type in it. What it reads goes to the provider of the model: "Read the terminal", in the tools under the field,
turns that off for a conversation.

The panel on the right (`ctrl+b`) shows how full the context is, with what and how much is left before a summary, the
plan, one line for what runs beside the answer, which opens the tasks pane, the files the assistant made, changed and
read, the tools it used, which MCP servers connected, the instructions it follows and what it remembers. On Linux it
also has the CPU, the memory and the disk, and the servers running in the folder of the project, whoever started them,
each with its port and a button that asks before it stops it. A changed file opens its diff, and a conversation stays
Ready for review until you have looked at them all. The instructions are the project's `AGENTS.md` or `CLAUDE.md`. On a
narrow terminal, which has no panel, `/plan`, `/tasks`, `/changes` and `/memory` open the same things.

`/memory` has two notebooks: one of the project, and one read in every project. You and the assistant write in both; you
can also edit, archive, bring back and delete a note. An archived one leaves what the assistant reads. In `read-only`
the assistant asks before it writes a note, and for the notebook of every project it asks in every mode. The notes are
in `~/.local/state/tuitela-chat`, outside the repository.

`/tidy` looks after them. The model reads the conversations of the project that ended and proposes what to write, what
to merge and what to archive, such as a note not used in 60 days. A list shows each change with its text, and you
accept or refuse them. Nothing is deleted: a text that is replaced goes to the archive. With "Look after the memory"
in the settings (`f2`), off at first because it costs tokens, the chat reads them by itself when five or more have
ended. It checks that once each time it is open, after an answer, and the list waits for you in the side panel. The
conversation of Home is read too, while it is open. A long conversation is read in parts: the chat says when there is
more, and the next `/tidy` goes on from there. A note that gives orders to the model ("ignore the previous
instructions") or has characters that do not show is not written by the assistant, nor read by it.

`/usage` shows what the chat spent: by day, week, month, conversation, project, model and block of five hours, with the
tokens of each kind and the cost. `1` to `7` change the report, `p` the period, and `m` shows each model apart. The side
panel has the totals of today and of the block that is open. The record is a file in the state folder, with no text of a
conversation. The cost uses public prices, so it is an estimate, and a model with no known price has only its tokens.

A conversation can go on for as long as you want: before the window of the model is full, its old turns become a
summary. All of it stays on the screen and on disk, and the assistant can search it. `/compact` does the same at any
time.

A long task is not cut short by the number of requests: after 100 of them the assistant says where it is and goes on by
itself. What ends it is what one task may spend, $5.00 (when the price of the model is known) or 20 million tokens, with
its sub-agents; then `alt+k` or the Continue line goes on, with the whole limit again. Only you give it that: until you
do, or write there, a message of another chat waits and the end of a command starts nothing. All three limits are in the
settings (General). A tool that fails tells the model why and the answer goes on; it ends only when the same call fails
the same way five times.

Work of more than one step has a list of steps, and the app reminds the agent of it: after several calls without
touching it, and once when it ends with steps open. Home is not reminded while a chat it gave a task to has not answered,
and no agent is after a limit. A reminder answers no request and changes no mode.

`/goals` lets the assistant go on by itself. You write a list of goals and set the limits: how many turns, how many
dollars (when the price of the model is known) and the permission mode, which ends with the goals, as does what you
allow meanwhile. It takes one goal at a time and goes to the next when it says that one is met. It stops at a limit,
when a turn fails or with `esc`, and waits for you when it has a question or needs a permission. The last request can go
a little over the dollars, since its price is known when it ends.

`/loop 5m look at the tests` runs a prompt now and again every five minutes, in the same conversation; `/loop look at the
tests every 5 minutes` is the same. Without an interval the assistant chooses when to go again, from a minute to an
hour, and ends the loop by not choosing. You can write between two turns, and other chats can be on the screen. It ends
when the assistant finds nothing left to do, after 50 turns or one dollar (when the price of the model is known), when
one of its turns fails, with `esc` during a turn, with `/loop stop`, or when the chat closes. Its turns have the
permissions of the conversation, and a question waits for you. A message of another chat waits until the loop ends.

`alt+v` keeps the tokens and settings the commands of the agent need, for every project or for one, each with a line
that says when to use it. The agent reads the name and that line, never the value of a secret. A secret goes only to a
command that asks for it by name, and the chat asks you each time, whatever the permission mode: the dialog shows the
command and the secrets it would read. Its value is masked in what the command prints. Read rules say what the agents
may not read, in every mode: `.env`, keys and `~/.ssh` are denied from the start (`.env.example` is not). You see them
and add or remove yours in the settings (f2 > permissions); they are kept in `permissions.json`, in the state folder, as
`{"kind": "read", "pattern": "*.csv", "verdict": "deny"}` (`deny`, `ask` or `allow`). A command follows them only for the files it names: a script or `grep -r` can still read one. A command you allow can still
send it away, so read it first. The other commands, and those left running, have no secret. On Linux with
[bubblewrap](https://github.com/containers/bubblewrap) installed, commands do not see the folder where the chat keeps
your keys, nor the sockets of your session and of tmux. A service that starts programs for you, such as Docker, or a
file that runs later, such as `.bashrc`, is still a way around. Without it, a command can read that folder as any
program of yours can.

Some rules hold in every permission mode, `full` included:

- A key found in a file the agent opens, in a page or in what a command printed is masked before the model reads it, by
  its known shape (OpenAI, GitHub, AWS, a private key and others). Your own keys and the secrets of `alt+v` are masked
  by their value, whatever their shape; one that is encoded (base64, escaped) is not found. `AGENTS.md` and the notes go as they are. One you paste in a message, or in a
  file you attach with `@`, is masked too, and `alt+v` is offered.
- A character that does not show, in a command or a file the agent asks to write, is shown as its code (`<U+202E>`).
- The agent cannot write a masked key over the real one.
- `git push`, `git reset --hard`, `git clean`, `sudo` and publishing (a package, a container image) ask every time, and
  so does what looks like them, such as `git stash push`. `rm`, `dd`, `shutdown` and the like do not run at all.
- The file tools stay inside the project, and never open the keys, your hooks or your instructions.
- An agent that repeats the same step is told to try something else.
- The question shows the whole command: a long one wraps and scrolls.
- A question of the assistant takes one of its options or an answer you write (`tab`).

They read the text of a command, so a script the agent writes can get around them. For work you do not trust, run the
chat in a container.

`alt+s` gives the assistant more tools, from [MCP](https://modelcontextprotocol.io) servers: a command that runs on
your computer (`uvx mcp-server-git --repository {project}`, where `{project}` is its folder) or an address. Each
server is off until you turn it on for a project, and a repository cannot bring one. It gets only the variables
(`alt+v`) you name in its form, without asking again: a command as its environment, an address as its token. The chat
asks before each new tool, except in `full`, and masks keys in the answers. Sub-agents do not have these tools.

`alt+i` opens your own instructions in the editor, and `alt+h` a Python file with the
[hooks](https://pydantic.dev/docs/ai/core-concepts/hooks/) of Pydantic AI, both for every project or for one. A hook
runs before or after a tool of the assistant and its sub-agents, and can refuse it:

```python
from pydantic_ai import ModelRetry


@hooks.on.before_tool_execute(tools=["run_command", "start_command", "run_with_secrets"])
async def no_push(ctx, *, call, tool_def, args):
    if "git push" in args["command"]:
        raise ModelRetry("I push the commits myself")
    return args
```

These files stay in the chat's own folder, so a repository cannot bring hooks, and the agent's file tools do not open
them. They cannot be links, as in a folder of dotfiles: a command could change what is behind one. What a hook prints
shows in the debug pane. A file with an error stops the turn until you fix it.

`f8` opens the debug pane: each request to the model, answer and tool of the assistant and its sub-agents, with how long
it took; a click on a step shows its full text, up to 8,000 characters.

![Chat: the assistant at work, with its plan, the files it changed and the debug pane](assets/images/chat-agent.svg)

Ask the assistant or Home about the chat itself, such as which key switches the permission mode: it looks the answer up
in the shortcuts, commands and settings the chat has, and in this chapter, and says when it does not know. That only
reads: it changes no setting and no permission.

![Chat: the opening logo, the / menu and the /model picker](assets/images/chat-demo.gif)

[Still image](assets/images/chat.svg)

**Games**, each one file: models, keys and timers, and a board drawn by a small `Node` of its own.

- **Snake** (`uv run python examples/snake.py`): arrows, WASD or hjkl; it speeds up as it eats; `b` switches
  walls and wrap.
- **Merge** (`uv run python examples/merge.py`): slide equal tiles together on a 4x4 board; `u` takes back up to
  50 moves.
- **Blocks** (`uv run python examples/blocks.py`): falling pieces with a landing shadow, the next three pieces, a
  hold slot and rows that clear.

![Snake: the snake goes after the food](assets/images/snake-demo.gif)
![Merge: tiles slide and merge into bigger ones](assets/images/merge-demo.gif)
![Blocks: pieces moved, turned and dropped into the well](assets/images/blocks-demo.gif)

## The demo

`uv run tuitela` (or `tuitela` after `pip install tuitela`) opens a gallery of 64 pages: every widget and its
options, live, next to the code that draws it. The search field (`ctrl+p`) finds a page or a command,
`ctrl+b` folds the menu to its icons, `alt+↑` and `alt+↓` open the previous and the next page, `ctrl+t` changes the
theme and `f12` saves an SVG of the screen. The
[reference](docs/README.md#reference) has every page with an animation of it in use and its sample code.

| | |
|---|---|
| ![Text and styles](assets/images/demo-text.svg) | ![Layout](assets/images/demo-layout.svg) |
| ![Form](assets/images/demo-form.svg) | ![Table](assets/images/demo-table.svg) |
| ![Charts](assets/images/demo-charts.svg) | ![Graphics](assets/images/demo-graphics.svg) |
| ![Dashboard](assets/images/demo-dashboard.svg) | ![A confirm dialog over a page](assets/images/demo-dialog.svg) |

## Status

tuitela is young: version 0.x, and the API can still change. What exists: the Elm core, automatic wiring
and focus, every widget in the catalog, dialogs, workers, themes, mouse and selection, inline apps, the test
driver, snapshots and the examples above. What is missing or limited:

- an app that reads the whole text of a huge `Field` on each edit copies it once per edit; typing alone does not.

[ROADMAP.md](ROADMAP.md) has the full list.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the setup, the checks and the conventions. AI coding agents start
at [AGENTS.md](AGENTS.md).

## License

MIT. See [LICENSE](LICENSE).
