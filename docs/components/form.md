---
description: Several fields with validation and a submit button, as one widget.
---

# Form

```python preview
from tuitela import App, Form, FormItem, FormState, Model

FIELDS = (
    FormItem("name", "Name", required=True),
    FormItem("plan", "Plan", "choice", options=("free", "pro")),
    FormItem("news", "Send me news", "check"),
)


class Signup(Model):
    form: FormState = FormState(FIELDS, submit="Sign up")


def view(m: Signup):
    yield Form(m.form)


app = App(Signup(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A `FormState` holds the fields and what was typed. `on_submit` gets the values as a dict, only when all are valid.

```python
from tuitela import Form, FormItem, FormState, Model


class Signup(Model):
    form: FormState = FormState((FormItem("email", "E-mail", required=True),))


def send(m: Signup, values: dict) -> Signup:
    return m.set(form=m.form.reset())


Form(Signup().form, on_submit=send)
```

## Examples

### Validation

`validate` returns an error text, or `None`. `required` is checked for you.

```python preview press=a,n,a,ctrl+s
from tuitela import App, Form, FormItem, FormState, Model


def check_email(value: str) -> str | None:
    return None if "@" in value else "needs an @"


class Signup(Model):
    form: FormState = FormState((
        FormItem("email", "E-mail", required=True, validate=check_email),
        FormItem("name", "Name", required=True),
    ))


def view(m: Signup):
    yield Form(m.form)


app = App(Signup(), view)

if __name__ == "__main__":
    app.run()
```

### Kinds of field

`kind` is `"text"`, `"textarea"`, `"check"`, `"switch"`, `"choice"`, `"multi"` or `"number"`.

```python preview
from tuitela import App, Form, FormItem, FormState, Model


class Server(Model):
    form: FormState = FormState((
        FormItem("cpus", "CPUs", "number", minimum=1, maximum=16, value=4),
        FormItem("backup", "Daily backup", "switch"),
        FormItem("extras", "Extras", "multi", options=("monitoring", "support")),
    ), submit="Create")


def view(m: Server):
    yield Form(m.form)


app = App(Server(), view)

if __name__ == "__main__":
    app.run()
```

### Steps

Give each field a `page`. The form shows one page at a time, with Back and Next.

```python preview
from tuitela import App, Form, FormItem, FormState, Model


class Signup(Model):
    form: FormState = FormState((
        FormItem("email", "E-mail", required=True, page="Account"),
        FormItem("plan", "Plan", "choice", options=("free", "pro"), page="Plan"),
    ))


def view(m: Signup):
    yield Form(m.form)


app = App(Signup(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

| In the state | What it is                                  |
|--------------|---------------------------------------------|
| `values()`   | What was typed, one entry per field         |
| `errors()`   | The errors, per field                       |
| `valid`      | True when there is no error                 |
| `reset()`    | A copy with the starting values             |

`on_submit(model, values)` is called only for a valid form. An invalid one shows its errors instead.

## Keys

| Key                         | What it does                          |
|-----------------------------|---------------------------------------|
| ++tab++, ++shift+tab++      | Next or previous field                |
| ++enter++                   | Next field, or press the button       |
| ++ctrl+s++                  | Submit                                |

Each field also takes the keys of its own kind.

## API

### Form

<!-- api: Form -->

### FormItem

<!-- api: FormItem -->

### FormState

<!-- api: FormState -->

For a field with a hint and an error in a layout of your own, see [FormField](../api/input.md).
