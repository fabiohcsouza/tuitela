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

## Your own theme

```python
from tuitela import App, Col, Model, Style, Text, Theme

ember = Theme("ember", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
              primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")


def view(m: Model):
    link = Text(("docs", Style(link="https://github.com/fabiohcsouza/tuitela")))  # a clickable link (OSC 8)
    return Col(Text("ember", style="bold $primary"), link)


App(Model(), view, theme=ember).run()
```

There are 13 built-in themes: `tokyo-night` (the default), `catppuccin-mocha`, `catppuccin-latte`, `dracula`,
`everforest`, `gruvbox`, `kanagawa`, `light`, `nord`, `one-dark`, `rose-pine`, `solarized-dark` and
`solarized-light`. `ctrl+t` opens the theme picker with a live preview; `fx.pick_theme()` does the same from code.
`fx.pick_look()` opens a dialog with the theme, the borders and the look of each widget, applied as they change. The
color mode (truecolor, 256, 16, none) is detected and `NO_COLOR` is respected.

## The library's look

The theme, the default border, the solid look, the color mode and the default look of each widget with more than one
(tabs, input, progress, spinner, table grid, tree guides, paginator) are kept in one object, `look`. A widget's own
option wins over it. `App(theme=, border=)` is a shortcut for it; from an update, `fx.look(...)` changes it and draws
the whole screen again. The gallery's `L` opens a dialog with all of them.

```python
from tuitela import Model, fx, look

look.set(theme="nord", border="rounded", solid=True, colors="256")
look.set(tabs="pill", input="box", grid="full", spinner="arc")  # every Tabs, Input, Select... that does not say
print(look.theme.name, look.border, look.solid, look.tabs)  # nord rounded True pill
print(look.choices["tabs"])  # ("line", "box", "pill"): what each of these accepts


def go_dark(m: Model):
    return m, fx.look(theme="dracula")
```

## Animation

Animated widgets read the App's clock and ask for their next frame. Your model needs no frame counter and no tick
message. `Spinner`, `Shimmer`, `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`, `Clock` and `Timer` work this way.
`Tween` (`ease="out"`; also "linear", "in", "in_out", "bounce" or your own function), `pulse`, `blend` and `gradient`
help with values and colors. To animate a node of your own, see [Writing a widget](writing-a-widget.md).
