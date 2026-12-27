---
description: One line of text.
---

# Input

```python preview
from tuitela import App, Field, Input, Model


class Login(Model):
    name: Field = Field()
    password: Field = Field("secret")


def view(m: Login):
    yield Input(m.name, placeholder="your name")
    yield Input(m.password, password=True)


app = App(Login(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The text lives in a `Field` in your model. The App writes what is typed back into it.

```python
from tuitela import Field, Input, Model


class Draft(Model):
    title: Field = Field()


Input(Draft().title, placeholder="title")
```

Read the text with `m.title.value`. Empty the field with `m.set(title=Field())`.

## Examples

### Submit

`on_submit` gets the text when ++enter++ is pressed.

```python preview press=A,d,a,enter
from tuitela import App, Field, Input, Model, Text


class Guest(Model):
    name: Field = Field()
    greeting: str = ""


def greet(m: Guest, name: str) -> Guest:
    return m.set(greeting=f"Hello, {name}", name=Field())


def view(m: Guest):
    yield Input(m.name, placeholder="your name", on_submit=greet)
    yield Text(m.greeting, style="$success")


app = App(Guest(), view)

if __name__ == "__main__":
    app.run()
```

### Boxed, underlined, filled

`look` changes how the field is drawn. `label` is the title of the box, or a text before the field.

```python preview
from tuitela import App, Field, Input, Model


class Shell(Model):
    command: Field = Field("ls -la")


def view(m: Shell):
    yield Input(m.command, look="box", label="Command")
    yield Input(m.command, look="underline", label="Command")
    yield Input(m.command, look="filled", label="Command")


app = App(Shell(), view)

if __name__ == "__main__":
    app.run()
```

### Masks and fixed text

In a `mask`, `0` is a digit, `a` a letter and `*` anything. The rest is written for you. `prefix` and `suffix` stay
beside the text.

```python preview
from tuitela import App, Field, Input, Model


class Order(Model):
    phone: Field = Field("(11) 98765-4321")
    price: Field = Field("42")


def view(m: Order):
    yield Input(m.phone, mask="(00) 00000-0000", look="box", label="Phone")
    yield Input(m.price, prefix="$ ", suffix=" USD", look="box", label="Price")


app = App(Order(), view)

if __name__ == "__main__":
    app.run()
```

### Limit what can be typed

The `Field` can refuse characters and cap the length.

```python preview
from tuitela import App, Field, Input, Model


class Address(Model):
    code: Field = Field("123", allowed=r"[0-9]", max_length=8)


def view(m: Address):
    yield Input(m.code, look="box", label="Postal code, 8 digits")


app = App(Address(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

- `on_submit(model, text)`: ++enter++.
- `on_change(model, text)`: every edit.
- `on_cancel(model)`: ++escape++.

Keep the value in a `Field`. A plain `str` is drawn but does not change when the person types.

## Keys

| Key                                   | What it does                        |
|---------------------------------------|-------------------------------------|
| ++left++, ++right++                   | Move the cursor                     |
| ++ctrl+left++, ++ctrl+right++         | Move by word                        |
| ++home++, ++end++                     | Go to the start or the end          |
| ++shift+left++, ++shift+right++       | Select                              |
| ++ctrl+a++                            | Select all                          |
| ++backspace++, ++delete++             | Delete a character                  |
| ++ctrl+w++                            | Delete the word before the cursor   |
| ++ctrl+u++                            | Delete to the start of the line     |
| ++ctrl+z++, ++ctrl+y++                | Undo, redo                          |

While a field has the focus, letters are text. A shortcut on a letter does not run: see
[Focus and keys](../guides/focus-and-keys.md).

## API

<!-- api: Input -->
