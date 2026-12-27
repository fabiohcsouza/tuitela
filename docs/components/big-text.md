---
description: Large letters for a title or a number.
---

# BigText and Logo

```python preview
from tuitela import App, BigText, Model


def view(m: Model):
    yield BigText("12:45")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`BigText` draws digits, letters without accents and `: . - %`.

```python
from tuitela import BigText, Logo

BigText("42%", colors=("$primary", "$success"))
Logo("tuitela", subtitle="terminal UIs")
```

## Examples

### A gradient

```python preview
from tuitela import App, BigText, Model


def view(m: Model):
    yield BigText("READY", colors=("$primary", "$success"))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### A logo

`Logo` appears pixel by pixel on the first screen it is shown on, then stops. `on_done` says when.

```python
from tuitela import App, Logo, Model


def view(m: Model):
    yield Logo("tuitela", subtitle="terminal UIs")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

![The logo page of the demo, with the letters appearing](../../assets/images/pages/visual-logo.gif)

## Keys

They take no keys.

## API

### BigText

<!-- api: BigText -->

### Logo

<!-- api: Logo -->
