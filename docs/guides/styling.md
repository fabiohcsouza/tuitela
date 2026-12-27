---
description: Colors, text styles and themes.
---

# Styling and themes

## Styles

A style is a short text: `"bold"`, `"italic"`, `"underline"`, `"strike"`, a color, and `on` a background color. Most
widgets take `style=`.

```python preview
from tuitela import App, Model, Text


def view(m: Model):
    yield Text("saved", style="bold $success")
    yield Text("removed", style="strike $muted")
    yield Text(" 3 new ", style="$bg on $primary")
    yield Text("any color", style="#ff8800")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Theme colors

A color that starts with `$` comes from the theme: `$primary`, `$secondary`, `$success`, `$warning`, `$error`,
`$muted`, `$fg`, `$bg`, `$surface` and `$border`. Use them instead of fixed colors, so your app works in every theme.

## Choose a theme

The person presses ++ctrl+t++ to pick one. You choose the first one:

```python
from tuitela import THEMES, App, Model, Text


def view(m: Model):
    yield Text(", ".join(THEMES))


App(Model(), view, theme="nord")
```

## Borders

Borders are square. `App(border="rounded")` changes them for the whole app; `"heavy"`, `"double"` and `"dashed"` are
others.

```python preview size=40x3
from tuitela import App, Model, Panel


def view(m: Model):
    yield Panel(title="Notes")


app = App(Model(), view, border="rounded")

if __name__ == "__main__":
    app.run()
```

## Markup

`markup` reads styles written inside the text.

```python
from tuitela import markup

markup("value: [bold $success]42[/]")
```

Text that comes from a person or a file should go in `Text`, which shows it as it is.
