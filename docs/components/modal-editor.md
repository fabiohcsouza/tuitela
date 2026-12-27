---
description: A text editor with Vim keys.
---

# ModalEditor

```python preview size=60x9
from tuitela import App, ModalEditor, ModalEditorState, Model

SOURCE = "def add(a, b):\n    return a + b\n\n\nprint(add(2, 3))\n"


class Code(Model):
    editor: ModalEditorState = ModalEditorState().load(SOURCE)


def view(m: Code):
    yield ModalEditor(m.editor, language="python", grow=1)


app = App(Code(), view)

if __name__ == "__main__":
    app.run()
```

Use it when the person wants Vim keys. Otherwise use a [TextArea](text-area.md).

![The modal editor page of the demo, with keys being typed](../../assets/images/pages/input-modal-editor.gif)

## Usage

The text, the cursor, the registers and the marks are a `ModalEditorState`. `load(text)` puts a text in it.

```python
from tuitela import ModalEditor, ModalEditorState

ModalEditor(ModalEditorState().load("hello"), relative=True)
```

## Examples

### Save with :w

The editor does not touch files. Commands such as `:w` and `:q` call `on_command`, and your code decides.

```python preview size=60x8 press=:,w,enter
from tuitela import App, EditorCommand, ModalEditor, ModalEditorState, Model, Text


class Code(Model):
    editor: ModalEditorState = ModalEditorState().load("first line\nsecond line\n")
    status: str = ""


def run(m: Code, command: EditorCommand) -> Code:
    return m.set(status=f"asked to run :{command.name}")


def view(m: Code):
    yield ModalEditor(m.editor, on_command=run, grow=1)
    yield Text(m.status, style="$muted")


app = App(Code(), view)

if __name__ == "__main__":
    app.run()
```

### Relative line numbers

```python preview size=60x7 press=j,j
from tuitela import App, ModalEditor, ModalEditorState, Model


class Code(Model):
    editor: ModalEditorState = ModalEditorState().load("one\ntwo\nthree\nfour\nfive\n")


def view(m: Code):
    yield ModalEditor(m.editor, relative=True, grow=1)


app = App(Code(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

The usual Vim keys: modes with ++i++, ++a++, ++v++ and ++escape++, motions, operators, text objects, registers,
marks, macros, search with `/` and commands with `:`. ++tab++ indents in insert mode.

## API

<!-- api: ModalEditor -->
