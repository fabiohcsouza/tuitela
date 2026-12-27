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

## Install

```bash
uv add tuitela       # or: pip install tuitela
```

Try the demo without installing anything:

```bash
uvx tuitela
```

If an AI coding agent writes your app, give it the [tuitela skill](skills/tuitela/SKILL.md):
`npx skills add fabiohcsouza/tuitela`.

## A first app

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

`+` and `-` or the buttons change the value, `ctrl+t` opens the theme picker and `q` quits. `run()` returns the final
model.

## Documentation

Everything else is on the [site](https://fabiohcsouza.github.io/tuitela/):

- [Getting started](https://fabiohcsouza.github.io/tuitela/getting-started/) and the [tutorials](https://fabiohcsouza.github.io/tuitela/tutorials/todo/)
- [Guides](https://fabiohcsouza.github.io/tuitela/guides/model-update-view/): model, update and view, layout, styling, keys, effects, dialogs, testing
- [Components](https://fabiohcsouza.github.io/tuitela/components/button/) and the [API reference](https://fabiohcsouza.github.io/tuitela/api/)
- [Examples](https://fabiohcsouza.github.io/tuitela/examples/), from a counter to an AI chat

tuitela is version 0.x, and the API can still change. [ROADMAP.md](ROADMAP.md) has what is planned.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). AI coding agents start at [AGENTS.md](AGENTS.md).

## License

MIT. See [LICENSE](LICENSE).
