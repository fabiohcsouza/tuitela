---
description: A picture file or a QR code, in the terminal.
---

# Image and QRCode

```python preview size=40x17
from tuitela import App, Model, QRCode


def view(m: Model):
    yield QRCode("https://pypi.org/project/tuitela/")


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`Image` reads PNG, GIF and PPM files, or bytes, and fits them in the room it gets without stretching them.

```python
from tuitela import Image, QRCode

QRCode("https://example.com", level="Q")
```

## Examples

### A picture from pixels

`Bitmap` is a picture you build yourself. It needs no file.

```python preview size=40x8
from tuitela import App, Bitmap, Image, Model

PIXELS = bytes(value for y in range(16) for x in range(32) for value in (x * 8, y * 16, 160, 255))


def view(m: Model):
    yield Image(Bitmap(32, 16, PIXELS), height=8)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### A file

```python
from tuitela import Image

Image("photo.png", protocol="auto")
```

`protocol="auto"` uses real pixels in terminals that can (kitty, sixel or iTerm2 graphics), and half blocks in the
others.

![The graphics page of the demo, with a picture and a QR code](../../assets/images/pages/visual-graphics.gif)

## Keys

They take no keys.

## API

### Image

<!-- api: Image -->

### QRCode

<!-- api: QRCode -->
