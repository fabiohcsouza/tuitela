---
description: A Markdown document, drawn with headings, lists, tables and code.
---

# Markdown

```python preview
from tuitela import App, Markdown, Model

DOC = """# Release notes

- **Faster** start
- A `--verbose` option

| file   | lines |
|--------|-------|
| app.py | 120   |
"""


def view(m: Model):
    yield Markdown(DOC)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

Pass the text. For a long one, put it in a [Viewport](viewport.md), which scrolls it.

```python
from tuitela import Markdown, Viewport

Viewport(Markdown("# Title\n\nSome text."), grow=1)
```

## Examples

### Table of contents

`toc=True` shows the headings beside the text. The document then scrolls by itself.

```python preview size=60x10
from tuitela import App, Markdown, Model

DOC = "# Guide\n\nRead this first.\n\n## Install\n\nOne command.\n\n## Use\n\nTwo steps."


def view(m: Model):
    yield Markdown(DOC, toc=True, grow=1)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Copy the code

`copy=True` gives each code block a button that copies it.

```python preview
from tuitela import App, Markdown, Model

DOC = "Install it:\n\n```bash\nuv add tuitela\n```"


def view(m: Model):
    yield Markdown(DOC, copy=True)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

A plain document takes no keys. With `toc=True`, ++up++, ++down++ and ++enter++ go to a heading.

## API

<!-- api: Markdown -->
