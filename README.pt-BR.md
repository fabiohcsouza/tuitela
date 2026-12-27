# tuitela

![tuitela](assets/images/banner.gif)

[![lint](https://github.com/fabiohcsouza/tuitela/actions/workflows/lint.yml/badge.svg)](https://github.com/fabiohcsouza/tuitela/actions/workflows/lint.yml)
[![test](https://github.com/fabiohcsouza/tuitela/actions/workflows/test.yml/badge.svg)](https://github.com/fabiohcsouza/tuitela/actions/workflows/test.yml)
[![release](https://img.shields.io/github/v/release/fabiohcsouza/tuitela)](https://github.com/fabiohcsouza/tuitela/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/tuitela.svg)](https://pypi.org/project/tuitela/)
[![Python](https://img.shields.io/pypi/pyversions/tuitela.svg)](https://pypi.org/project/tuitela/)
[![PyPI downloads](https://img.shields.io/pypi/dm/tuitela)](https://pypistats.org/packages/tuitela)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](README.md) · Português (Brasil) · [Documentação](https://fabiohcsouza.github.io/tuitela/) (em inglês)

Interfaces de terminal em Python puro. Seu app é um modelo imutável, um `update` que transforma mensagens no
próximo modelo e uma `view` que desenha o modelo como uma árvore de widgets. Python 3.10+, sem dependências,
Linux, macOS e Windows 10+.

![O demo: passando pelas páginas e abrindo um diálogo](assets/images/demo.gif)

## Instalação

```bash
uv add tuitela       # ou: pip install tuitela
```

Para testar o demo sem instalar nada:

```bash
uvx tuitela
```

Se um agente de IA escreve seu app, dê a ele a [skill do tuitela](skills/tuitela/SKILL.md):
`npx skills add fabiohcsouza/tuitela`.

## Um primeiro app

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

`+` e `-` ou os botões mudam o valor, `ctrl+t` abre a escolha de tema e `q` sai. `run()` devolve o modelo final.

## Documentação

O resto está no [site](https://fabiohcsouza.github.io/tuitela/), em inglês:

- [Primeiros passos](https://fabiohcsouza.github.io/tuitela/getting-started/) e os [tutoriais](https://fabiohcsouza.github.io/tuitela/tutorials/todo/)
- [Guias](https://fabiohcsouza.github.io/tuitela/guides/model-update-view/): model, update e view, layout, estilos, teclas, efeitos, diálogos, testes
- [Componentes](https://fabiohcsouza.github.io/tuitela/components/button/) e a [referência da API](https://fabiohcsouza.github.io/tuitela/api/)
- [Exemplos](https://fabiohcsouza.github.io/tuitela/examples/), de um contador a um chat com IA

O tuitela está na versão 0.x, e a API ainda pode mudar. O [ROADMAP.md](ROADMAP.md) tem o que está planejado.

## Como contribuir

Veja o [CONTRIBUTING.md](CONTRIBUTING.md). Agentes de IA começam pelo [AGENTS.md](AGENTS.md).

## Licença

MIT. Veja [LICENSE](LICENSE).
