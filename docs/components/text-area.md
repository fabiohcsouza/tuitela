---
description: Several lines of text.
---

# TextArea

```python preview
from tuitela import App, Field, Model, TextArea


class Note(Model):
    text: Field = Field("Shopping list:\n  apples\n  bread")


def view(m: Note):
    yield TextArea(m.text, height=5)


app = App(Note(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The text is a `Field`, as in [Input](input.md). `height` sets the rows shown; the field scrolls when the text is longer.

```python
from tuitela import Field, TextArea

TextArea(Field(), placeholder="write here", height=8)
```

## Examples

### A code editor

`language` colors the code and `line_numbers` numbers the lines.

```python preview
from tuitela import App, Field, Model, TextArea

SOURCE = "def add(a, b):\n    return a + b\n\n\nprint(add(2, 3))"


class Editor(Model):
    code: Field = Field(SOURCE)


def view(m: Editor):
    yield TextArea(m.code, language="python", line_numbers=True, height=7)


app = App(Editor(), view)

if __name__ == "__main__":
    app.run()
```

### Wrap long lines

`wrap=True` breaks long lines at a space, so nothing scrolls sideways.

```python preview size=40x5
from tuitela import App, Field, Model, TextArea


class Note(Model):
    text: Field = Field("A long sentence that does not fit on one line of a narrow screen goes on below.")


def view(m: Note):
    yield TextArea(m.text, wrap=True, height=5)


app = App(Note(), view)

if __name__ == "__main__":
    app.run()
```

### Follow the changes

`on_change` gets the whole text after each edit.

```python preview press=h,i,space,a,l,l
from tuitela import App, Field, Model, Text, TextArea


class Post(Model):
    text: Field = Field()
    words: int = 0


def count(m: Post, text: str) -> Post:
    return m.set(words=len(text.split()))


def view(m: Post):
    yield TextArea(m.text, placeholder="write here", height=3, on_change=count)
    yield Text(f"{m.words} words", style="$muted")


app = App(Post(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

- `on_change(model, text)`: every edit.
- `on_cancel(model)`: ++escape++.

## Keys

The keys of [Input](input.md), and:

| Key                        | What it does                              |
|----------------------------|-------------------------------------------|
| ++up++, ++down++           | Move between lines                        |
| ++enter++                  | New line, with the same indentation       |
| ++tab++                    | Indent                                    |
| ++shift+tab++              | Leave the field for the previous widget   |

## API

<!-- api: TextArea -->
