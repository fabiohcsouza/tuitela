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

## A ideia

- **O estado é um valor só.** Um `Model` é uma dataclass congelada. `.set(...)` devolve uma cópia alterada; nada
  muda no lugar, então cada frame sai de um valor que você pode imprimir, comparar e testar.
- **`update` e `view` são funções comuns.** Uma tecla, um clique, um timer ou um job que terminou vira uma
  mensagem; o `update` devolve o próximo modelo (e talvez um efeito, como abrir um diálogo); a `view` desenha.
- **Os widgets se ligam sozinhos.** `Input(m.draft)` recebe o estado direto do modelo. O App descobre onde esse
  estado mora, entrega as teclas para ele e grava o novo estado de volta. Não existe código de ligação.
- **Um jeito de fazer cada coisa.** Callback é função com nome. Ação por item usa `value=`. Condição é o nome de
  um campo ou propriedade. Diálogo é um efeito que chama você de volta.

Ele tem formulários, listas e tabelas que continuam rápidas com
100.000 linhas, diálogos que se empilham, jobs em segundo plano que informam o progresso, mouse e temas prontos,
e um driver de testes que roda o app inteiro sem terminal. Só as células que mudaram chegam ao terminal.

## Instalação

```bash
pip install tuitela
# ou
uv add tuitela
```

Teste o demo sem instalar nada (Linux, macOS e Windows):

```bash
uvx tuitela
```

A partir do código-fonte:

```bash
git clone https://github.com/fabiohcsouza/tuitela
cd tuitela
uv sync              # ou: pip install .
uv run tuitela       # o demo
```

Se um agente de IA escreve o seu app, dê a ele a [skill da tuitela](skills/tuitela/SKILL.md): qual widget, layout ou
efeito usar em cada caso, os padrões que a biblioteca espera e os erros a evitar.

```bash
npx skills add fabiohcsouza/tuitela
```

## Um primeiro app

`examples/counter.py`:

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

![O contador](assets/images/counter.svg)

A view produz os nós de cima para baixo com `yield`, e o `with` coloca dentro de um contêiner o que é gerado no bloco
(aqui uma coluna, num painel, no centro). `+` e `-` chamam `inc` e `dec`. Tab passa de um botão para o outro; enter,
espaço ou um clique aperta o botão. `Footer()` lista as teclas, e cada rótulo é a primeira linha da docstring da
função. `q` sai, `ctrl+t` abre o seletor de temas e `run()` devolve o modelo final.

## Como funciona

### O ciclo

Tudo o que acontece vira mensagem. O `update` recebe a mensagem e o modelo atual e devolve o próximo modelo. A
`view` desenha esse modelo; o App compara o frame novo com o anterior e escreve só as células que mudaram.

```mermaid
flowchart LR
    events["tecla, clique, colar, resize,<br/>timer, resultado de job"] -->|mensagem| update
    update -->|próximo modelo| model[("modelo")]
    update -.->|"efeito: diálogo, job, toast, foco"| app["App"]
    app -.->|"callback com a resposta"| update
    model --> view
    view -->|árvore de widgets| diff["render + diff"]
    diff -->|células alteradas| terminal
```

### Para onde vai uma tecla

A tecla vai para o primeiro lugar que a aceita.

```mermaid
flowchart TD
    key["tecla"] --> appkeys{"tecla do App?<br/>(ctrl+t)"}
    appkeys -->|sim| picker["seletor de temas"]
    appkeys -->|não| screen["a tela do topo<br/>(um diálogo é uma tela)"]
    screen --> widget{"o widget focado<br/>aceita?"}
    widget -->|sim| callback["o estado do widget muda,<br/>o callback dele roda"]
    widget -->|não| tab{"tab ou shift+tab?"}
    tab -->|sim| focus["o foco anda"]
    tab -->|não| update{"update: algum<br/>@update.key ou handler ativo?"}
    update -->|sim| handler["sua função"]
    update -->|não| quit["q ou ctrl+c saem;<br/>esc fecha um diálogo"]
```

Um dropdown aberto fica com todas as teclas até fechar. O texto colado vai para o widget focado; a roda do mouse
vai para o widget que está sob o ponteiro.

### Os módulos

Seu código importa nomes de `tuitela`. Cada nome carrega o próprio módulo no primeiro uso, então
`import tuitela` sai barato.

```mermaid
flowchart TB
    app["seu app: from tuitela import ..."] --> api["tuitela (a API pública)"]
    api --> core["core<br/>App, Model, Update, efeitos,<br/>workers, teclas, roteamento do foco, pilot"]
    api --> render["render<br/>Node, Text, Style, temas,<br/>buffer e diff, markup, animação, SVG"]
    api --> layout["layout<br/>Row, Col, Grid, Dock, Fit, Box, Panel,<br/>Viewport, SplitPane, Modal, Scope"]
    api --> widgets["widgets<br/>input, data, feedback, frame,<br/>dialogs, effects, editor, terminal"]
    api --> graphics["graphics<br/>Canvas, Plot, Image, QRCode,<br/>diagramas, editor de nós"]
```

## Conceitos

Os trechos abaixo rodam em sequência: um trecho pode usar o que um anterior definiu.

### O modelo e o `.set`

```python
from tuitela import Field, ListState, Model


class Task(Model):
    title: str
    done: bool = False


class Tasks(Model):
    tasks: ListState = ListState((Task("learn tuitela"), Task("write an app", done=True)))
    draft: Field = Field()

    @property
    def done(self) -> int:
        return sum(t.done for t in self.tasks.items)


before = Tasks()
after = before.set(draft=Field("buy milk"))
assert before.draft.value == "" and after.draft.value == "buy milk"  # `before` did not change
assert after.done == 1
```

Use tuplas, nunca listas. Os estados dos widgets (`Field`, `ListState`, `TableState`, `SelectState`...) também
são modelos. `set_at`, `insert_at`, `remove_at`, `move` e `clamp` ajudam com tuplas.

### `update`, teclas e handlers

Um App recebe um modelo, um update e uma view. O update pode ser um `Update`, um dict de atalhos, ou nada quando
os callbacks dos widgets fazem todo o trabalho:

```python
from tuitela import App, Col, Footer, Input, Model, Panel, Resize, Text, Update, fx


class Note(Model):
    text: Field = Field()
    saved: str = ""
    width: int = 0

    @property
    def dirty(self) -> bool:
        return self.text.value != self.saved


notes = Update()


@notes.key("ctrl+s", help="save", when="dirty")
def save(m: Note):
    return m.set(saved=m.text.value), fx.toast("saved", "success")


@notes.on(Resize)
def resized(m: Note, msg: Resize) -> Note:
    return m.set(width=msg.width)


def note_view(m: Note):
    title = "note *" if m.dirty else "note"
    return Col(Panel(Input(m.text, placeholder="write something"), title=title), Text(f"{m.width} columns"),
               Footer())


App(Note(), notes, note_view).run()
App(Counter(), {"+": inc, "-": dec}, view).run()  # a dict of shortcuts
```

- `@update.key(*keys, help=..., when=..., unless=...)` é um atalho. `help` é o rótulo dele no `Footer()`; teclas
  com o mesmo `help` aparecem numa entrada só (`+/- zoom`). O widget focado pega as teclas dele antes (um campo
  de texto usa ctrl+w para apagar uma palavra); `keep=True` dá a tecla ao atalho:
  `@update.key("ctrl+w", help="close tab", keep=True)`.
- `@update.on(MsgType, attr=pattern, when=..., unless=...)` aceita qualquer mensagem.
  `@update.on(Click, target="reset")` roda quando alguém clica no nó desenhado com `id="reset"`.
- `@update.every(seconds, when=...)` é um timer (veja [Timers](#timers)).
- `update.fallback(fn)` recebe o que ninguém pegou.
- `when=` e `unless=` dão o nome de um campo ou propriedade do modelo. Uma condição complexa vira uma
  `@property` com nome. Um atalho inativo também some do rodapé.

Um handler recebe `(model)` ou `(model, msg)` e devolve o próximo modelo ou `(model, cmd)`. O primeiro handler
que casa ganha; um que devolve `None` passa a mensagem adiante. Um cmd é um efeito, uma função comum (roda numa
thread), uma função async, um gerador async (cada `yield` vira uma mensagem) ou uma lista disso.

### `view` e layout

`view(model)` devolve uma árvore de nós. O layout se resolve com poucos contêineres:

```python
from tuitela import Box, Col, Dock, Fit, Grid, Header, Panel, Row, Span, Text, Viewport


def cards():
    return Grid(Span(Panel("over two columns", title="span"), cols=2), Panel("a"), Panel("b"), Panel("c"),
                Panel("d"), columns="1fr 1fr 16")


def lines():
    return Viewport(Col(*(Text(f"line {i}") for i in range(200))), grow=1)  # scrolls with the wheel


def layout_view(m: Note):
    narrow = Col(cards(), lines(), grow=1)
    wide = Row(Box(cards(), padding=(1, 2), width="40%"), lines(), gap=1, grow=1)
    return Dock(Fit({0: narrow, 100: wide}), top=Header("layout", "a demo"), bottom=Footer())


App(Note(), layout_view).run()
```

- `Row(...)` e `Col(...)` põem os filhos lado a lado ou empilhados; `grow=` divide o espaço livre, `width=` aceita
  células ou porcentagem, `gap=` dá espaço entre eles. Um filho `None` fica de fora: `Col(header if m.header else
  None, body)`.
- `Grid(columns="20 1fr 2fr")` define as colunas por quantidade, largura e fração; `Grid(*cards, min_cell=24)`
  encaixa quantas colunas couberem; `Span(child, cols=2)` ocupa várias células.
- `Dock(body, top=, bottom=, left=, right=)` dá às bordas o tamanho delas e ao corpo o resto.
- `Fit({0: narrow, 80: medium, 120: wide})` desenha o filho certo para a largura disponível.
- As bordas são `"square"` (o padrão; `set_border` troca), `"rounded"`, `"double"`, `"heavy"`, `"dashed"`,
  `"dotted"` e `"ascii"`. `Rule("part", align="center")` desenha uma linha com o título no meio.
- `Row(a, b, c, justify="between")` distribui o espaço que os filhos deixam livre: "start" (o padrão),
  "center", "end", "between", "around" ou "evenly"; `align=` posiciona no outro eixo. `min_height=` e
  `max_height=` limitam a altura como `min_width=` e `max_width=` limitam a largura.
- `Box` põe borda, padding, um título na borda de cima e um subtítulo na de baixo
  (`Panel(rows, title="Files", subtitle="9 of 459")`); `Panel` é uma caixa cuja borda acende quando o foco está
  dentro. `style="on $surface"` preenche a caixa com uma cor.
- `Viewport` rola o filho e acompanha o widget focado (e o passo marcado em um `SequenceView`).
- `SplitPane(menu, page, ratio=0.2, maximum=0.4)` põe um divisor entre dois painéis, arrastado com o mouse ou
  movido com ctrl+←/→; `minimum` e `maximum` dizem até onde ele vai.
- `Center`, `Align`, `Spacer`, `Wrap`, `Layers`, `Collapsible` e `Tooltip` cobrem o resto.

Telas inteiras prontas para copiar (barra lateral, lista e detalhe, bancada, painel de números, chat, quadro, uma
coluna), cada uma com o que um terminal estreito mostra:
[skills/tuitela/references/layouts.md](skills/tuitela/references/layouts.md), e ao vivo na demo, página Layouts.

### Views com `yield`

Uma view (e um `Component.build`) também pode ser um gerador. O que ela dá com `yield` vira uma coluna, `None` fica
de fora, e um contêiner aberto com `with` recebe o que é dado dentro do bloco dele. Estas duas views desenham a
mesma tela:

```python
from tuitela import App, Button, Col, Footer, Header, List, ListState, Model, Panel, Row, Text


class Todos(Model):
    todos: ListState = ListState(("milk", "eggs"))
    note: str = ""


def add(m: Todos) -> Todos:
    return m.set(todos=m.todos.add("bread"), note="added bread")


def clear(m: Todos) -> Todos:
    return m.set(todos=ListState(()), note="")


def call_view(m: Todos):
    return Col(
        Header("todo"),
        Row(Button("Add", on_click=add), Button("Clear", on_click=clear), gap=1),
        Panel(List(m.todos), title="tasks", grow=1),
        Text(m.note, style="$muted") if m.note else None,
        Footer(),
    )


def yield_view(m: Todos):
    yield Header("todo")
    with Row(gap=1):
        yield Button("Add", on_click=add)
        yield Button("Clear", on_click=clear)
    with Panel(title="tasks", grow=1):
        yield List(m.todos)
    if m.note:
        yield Text(m.note, style="$muted")
    yield Footer()


App(Todos(), yield_view).run()
```

- As duas formas desenham a mesma tela. Uma view com `yield` se lê de cima para baixo, e `if` e `for` substituem
  `x if c else None` e listas montadas à mão; os exemplos e a demo são escritos assim. Um nó curto continua sendo
  uma chamada: `yield Row(Text("name"), Input(m.name))`.
- `with` funciona nos contêineres cujos filhos são uma lista simples: `Row`, `Col`, `Wrap`, `Layers`, `Grid`,
  `Box`, `Panel`, `Modal`, `Align`, `Center`, `Viewport`, e `Dock`, em que o bloco é o corpo e as bordas
  continuam como argumentos nomeados (`with Dock(top=Header("app"), bottom=Footer()):`). Vários nós num contêiner
  de um filho só viram uma coluna. Um contêiner recebe os filhos como argumentos ou pelo bloco, não os dois; `with`
  fora de uma view com `yield` é um erro.
- Um `with` abre vários contêineres, cada um dentro do anterior:
  `with Center(grow=1), Panel(title="card"), Col(gap=1):`.
- `yield from part(m)` põe os nós de outro gerador no contêiner aberto, como se estivessem escritos ali;
  `yield part(m)` faz deles uma coluna própria.
- O que a view produz divide a tela como qualquer coluna: o nó que fica com as linhas livres diz isso
  (`with Dock(bottom=Footer(), grow=1):`).
- Onde cabe um nó, um gerador é uma coluna: `Panel(rows(m))`, `lazy(part, item)`, a view de uma tela ou de um
  diálogo, `render_to_string(view(m), 40, 10)`. A coluna cresce quando algo dentro dela cresce.

### Widgets: estado, callbacks e `value=`

Um widget recebe o estado do modelo: `Input(m.draft)`, `List(m.tasks)`, `Select(m.mode)`. Os eventos vão para
callbacks com nome no widget, com o mesmo nome para o mesmo tipo de evento em todo lugar: `on_click` (um botão),
`on_change` (um valor novo), `on_pick` (um item escolhido numa lista, tabela, árvore, menu ou desenho),
`on_submit` (texto enviado), `on_cancel` e `on_close`. Um callback é `(model)` ou `(model, value)`, escolhido
pelo número de parâmetros, e devolve o modelo ou `(model, cmd)`.

```python
from tuitela import Button, Checkbox, Col, Input, Panel, Row, Text, fx


class Signup(Model):
    name: Field = Field()
    agree: bool = False
    saved: tuple[str, ...] = ()


def set_agree(m: Signup, agree: bool) -> Signup:
    return m.set(agree=agree)


def add(m: Signup, name: str):
    if not name.strip():
        return m
    return m.set(saved=(*m.saved, name.strip()), name=Field()), fx.toast("saved", "success")


def remove(m: Signup, i: int) -> Signup:
    return m.set(saved=m.saved[:i] + m.saved[i + 1:])


def saved_row(i: int, name: str):
    return Row(Text(name, grow=1), Button("Remove", on_click=remove, value=i))


def signup_view(m: Signup):
    return Col(
        Panel(Input(m.name, placeholder="your name", on_submit=add), title="name"),
        Checkbox(m.agree, "I accept the terms", on_change=set_agree),
        *(saved_row(i, name) for i, name in enumerate(m.saved)),
        Footer(),
    )


App(Signup(), signup_view).run()
```

- Cada objeto de estado aparece uma vez só no modelo; o App o encontra pela identidade.
- Valores simples (`bool`, `int`, `float`, `str`) não dá para achar pela identidade, então os widgets deles
  recebem o valor e um callback `on_change`: `Checkbox`, `Switch`, `Slider`, `RadioGroup`, `Tabs`, `Paginator`.
- `value=` substitui o valor do evento: `Button("Remove", on_click=remove, value=i)` chama `remove(m, i)`. É
  assim que ações por item funcionam sem lambdas.
- `Clickable(node, on_click=fn, value=i, tip="...")` transforma qualquer nó em alvo de clique.
- `Autocomplete(m.draft, suggestions=rows, index=m.menu, columns=True)` é uma linha de comando: os nomes em
- `Autocomplete(m.draft, suggestions=rows, lines=8)` com um `Field(multiline=True)` é um campo de mensagem:
  cresce com o texto, e shift+enter, alt+enter ou `\` antes do enter começam uma linha nova.
  colunas sobre o campo e a descrição do marcado numa caixa. `ModalEditor(commands=...)` mostra o mesmo sobre o
  prompt `:`, com busca fuzzy, e `info=` põe o texto do próprio app na linha de status.
  `fuzzy_filter(text, rows)` mantém as linhas cujas letras aparecem em ordem, a melhor primeiro: a mesma busca
  para linhas suas.
- `Help(pairs, rows=True)` lista um atalho por linha: num `Panel` com título, é o menu de uma tecla.
  `Finder(m.files, preview=show, boxed=True)` desenha a lista e a prévia cada uma numa caixa, e
  `fx.find(..., boxed=True)` abre assim, sem janela em volta.
- `solid=True` é um segundo visual, blocos de cor no lugar de colchetes e linhas: um `Button` sempre preenchido
  com a cor da variante (o que tem o foco fica mais claro, em negrito e sublinhado), as marcas de um `Checkbox`,
  de um `RadioGroup` e de um `Stepper`, um `Switch` que diz ON ou OFF, um `Slider` preenchido, a aba ativa de
  `Tabs`, e `Header` e `Footer` como barras. `look.set(solid=True)` torna esse o padrão de todo widget que não diz o
  contrário, inclusive dos botões dos diálogos.
- `List`, `Table` e `Tree` também aceitam uma sequência simples; aí o App guarda a linha marcada. Use
  `ListState`, `TableState` ou `TreeState` quando o modelo precisa do índice.

### Foco

O foco mora no App, não no seu modelo. O primeiro widget desenhado começa com ele; tab e shift+tab seguem a
ordem da view; um clique foca o widget sob o ponteiro; `focusable=False` tira um widget da ordem do tab. No
código, `fx.focus("path")` foca o widget cujo estado está nesse caminho de campos, e `fx.focus_back()` devolve o foco
para onde ele estava; `fx.focus_next()` e `fx.focus_previous()` fazem o que tab e shift+tab fazem:

```python
from tuitela import List, fx


class Search(Model):
    items: ListState = ListState(("apple", "banana", "cherry"))
    query: Field = Field()
    searching: bool = False


search = Update()


@search.key("/", help="search", unless="searching")
def start_search(m: Search):
    return m.set(searching=True), fx.focus("query")


def stop_search(m: Search):
    return m.set(searching=False), fx.focus_back()


def search_view(m: Search):
    field = Input(m.query, placeholder="search", on_submit=stop_search, on_cancel=stop_search) if m.searching else None
    shown = tuple(i for i in m.items.items if m.query.value in i)
    return Col(field, List(shown), Footer())


App(Search(), search, search_view).run()
```

Um `Panel` acende a borda quando o widget focado está dentro dele. Se o widget focado some, o foco vai para o
mais próximo.

### Diálogos e efeitos

O efeito é devolvido como cmd. Todo efeito e diálogo fica num namespace só, `fx`: `from tuitela import fx`,
e depois `fx.toast(...)`, `fx.confirm(...)`, `fx.work(...)`. Os diálogos chamam seus callbacks com a resposta.
Cada um é uma tela modal feita de widgets de verdade, então mouse, roda e colar funcionam nele, e os diálogos
se empilham.

```python
from functools import partial

from tuitela import Change, Setting, fx, remove_at


class Doc(Model):
    title: str = "untitled"
    lines: tuple[str, ...] = ("one", "two", "three")
    wrap: bool = False
    words: int = 0


def rename(m: Doc, title: str) -> Doc:
    return m.set(title=title)


def delete_line(m: Doc, *, line: int) -> Doc:
    return m.set(lines=remove_at(m.lines, line))


def changed(m: Doc, change: Change) -> Doc:
    return m.set(**{change.key: change.value})


def counted(m: Doc, words: int) -> Doc:
    return m.set(words=words)


def count_words(text: str) -> int:
    return len(text.split())


def picked(m: Doc, command: str):
    return m, fx.toast(f"picked {command}")


doc = Update()


@doc.key("r", help="rename")
def ask_title(m: Doc):
    return m, fx.prompt("New title?", text=m.title, on_submit=rename)


@doc.key("x", help="delete line")
def ask_delete(m: Doc):
    return m, fx.confirm("Delete the first line?", yes="Delete", danger=True, on_yes=partial(delete_line, line=0))


@doc.key("p", help="commands")
def commands(m: Doc):
    return m, fx.find([("Save", "save", "ctrl+s"), ("Export", "export", "")], title="Commands", on_pick=picked)


@doc.key("s", help="settings")
def options(m: Doc):
    return m, fx.settings([Setting("wrap", "Wrap lines", m.wrap)], on_change=changed)


@doc.key("w", help="count")
def count(m: Doc):
    return m, fx.work(partial(count_words, " ".join(m.lines)), on_done=counted, name="count")


def doc_view(m: Doc):
    return Col(Text(f"{m.title}: {len(m.lines)} lines, {m.words} words"), *(Text(line) for line in m.lines),
               Footer())


App(Doc(), doc, doc_view).run()
```

Quando um callback precisa de mais do que o modelo e a resposta, passe isso com `functools.partial`, como
argumentos nomeados depois do modelo: `on_yes=partial(delete_line, line=0)` chama `delete_line(m, line=0)`. Não
estacione esse contexto no modelo enquanto o diálogo está aberto.

| Efeito | Callbacks |
|---|---|
| `fx.confirm(question, yes=, no=, danger=)` | `on_yes(m)`, `on_no(m)` |
| `fx.prompt(question, text=, placeholder=)` | `on_submit(m, text)`, `on_cancel(m)` |
| `fx.choose(question, options)` | `on_pick(m, option)`, `on_cancel(m)` |
| `fx.alert(*body, title=)` | `on_close(m)` |
| `fx.find(items, preview=)`: itens são `str`, `(text, value)` ou `(text, value, note)`; `ListGroup(label)` põe um cabeçalho sobre eles | `on_pick(m, value)`, `on_cancel(m)` |
| `fx.menu(items, at=(x, y))`, ou `by=` com a `key` de um widget para abrir junto dele; `current=` marca um item, e `MenuItem(label, checked=)` é uma chave que deixa o menu aberto | `on_pick(m, label)`, numa chave a cada troca; `on_cancel(m)` |
| `fx.pick_file(start, only_dirs=, save=, name=)` | `on_pick(m, path)`, `on_cancel(m)` |
| `fx.pick_date(initial)` | `on_pick(m, date)`, `on_cancel(m)` |
| `fx.pick_color(initial)` | `on_pick(m, "#rrggbb")`, `on_cancel(m)` |
| `fx.pick_theme()` | `on_pick(m, name)`, `on_cancel(m)` |
| `fx.pick_look(more=, on_change=)` | `on_change(m, change)`, só para os ajustes em `more` |
| `fx.settings([Setting(...)])`: liga/desliga, `options=` ou um número com `minimum=`, `maximum=` | `on_change(m, change)` a cada mudança, `on_close(m)` |
| `fx.work(fn, name=, own_thread=, stop=)` | `on_done(m, result)`, `on_progress(m, value)`, `on_error(m, "Type: message")`, `on_cancel(m)` |
| `fx.run(argv)`: entrega o terminal a um programa (um editor, um pager) | `on_done(m, returncode)` |

Outros efeitos: `fx.toast(message, kind, title, subtitle=)` (uma caixa no canto, com a borda na cor do tipo, o
título na borda de cima e o subtítulo na de baixo), `fx.copy(text)` (área de transferência via OSC 52),
`fx.screenshot(path)` (o frame na tela num arquivo: `.svg`, `.ans` ou texto puro),
`fx.focus(path)`, `fx.focus_back()`, `fx.focus_next()`, `fx.focus_previous()`, `fx.push(...)`, `fx.pop(value)`, `fx.send(msg)` e `fx.cancel(name)` para um job em andamento.

`work` roda uma função ou um gerador numa thread, ou uma função async ou um gerador async no event loop. Cada
`yield` chama `on_progress`. Um job novo com o nome de um que está rodando toma o lugar dele. Um job sem
`on_error` mostra o erro num toast, então nenhuma falha passa em silêncio.

Jobs de thread dividem o pool de threads do loop. Um job que nunca termina leva `own_thread=True`, para não
ocupar uma delas, e `stop=True` para ser chamado como `fn(stop=event)`, um `threading.Event` ligado quando o job é
cancelado:

```python
def ping(stop):
    while not stop.wait(1):  # sleeps 1 s; a cancel wakes it at once
        yield measure()


def start(m):
    return m, fx.work(ping, name="ping", own_thread=True, stop=True, on_progress=pinged)
```

Quando o app termina, todos os jobs recebem o aviso de parar e os que têm thread própria ganham meio segundo para
terminar, de modo que o `finally` do job roda.

### Telas e seus próprios diálogos

`fx.push(model, view, update=None, on_close=fn)` abre uma tela com modelo, view e update próprios. `fx.pop(value)`
fecha a tela e chama `on_close(parent_model, value)`. Com `modal=True` a tela é um diálogo: esc, ctrl+c ou um
clique fora do `Modal` fecham com `fx.pop()`. Os diálogos prontos são escritos assim. Num `Modal`, as setas, pgup, pgdn, home e end
que ninguém mais usa rolam o `Viewport` dele.

```python
from tuitela import Modal, fx


class Rename(Model):
    name: Field


def submitted(r: Rename, text: str):
    return r, fx.pop(text)


def rename_view(r: Rename):
    return Modal(Text("New name:"), Input(r.name, on_submit=submitted), title="Rename", width=40)


def renamed(m: Doc, text: str | None) -> Doc:
    return m if text is None else m.set(title=text)


@doc.key("f2", help="rename")
def open_rename(m: Doc):
    return m, fx.push(Rename(Field(m.title)), rename_view, on_close=renamed, modal=True)
```

### Timers

```python
class Stopwatch(Model):
    seconds: int = 0
    running: bool = True


ticks = Update()


@ticks.every(1, when="running")
def second(m: Stopwatch) -> Stopwatch:
    return m.set(seconds=m.seconds + 1)


@ticks.key("p", help="pause")
def pause(m: Stopwatch) -> Stopwatch:
    return m.set(running=not m.running)


def clock_view(m: Stopwatch):
    return Col(Text(f"{m.seconds}s"), Footer())


App(Stopwatch(), ticks, clock_view).run()
```

O App liga o timer quando `when=` fica verdadeiro e desliga quando fica falso. Não precisa de classe de mensagem
nem de thread.

### Submodelos: `mount` e `Scope`

Um app grande se divide em partes, cada uma com modelo, update e view. `update.mount(path, sub_update)` manda as
mensagens para o submodelo em `path`: os atalhos dele (no rodapé também), os timers e os callbacks trabalham
sobre ele. `Scope(child, path)` faz os widgets desenhados dentro dele trabalharem sobre esse submodelo.

```python
class Player(Model):
    volume: int = 5
    muted: bool = False


class Page(Model):
    draft: Field = Field()
    sent: tuple[str, ...] = ()


class Main(Model):
    player: Player = Player()
    left: Page = Page()
    right: Page = Page()


player = Update()


@player.key("+", help="louder", unless="muted")
def louder(p: Player) -> Player:
    return p.set(volume=p.volume + 1)


main = Update()
main.mount("player", player)  # `+` reaches m.player through `player`


def send_text(p: Page, text: str):  # works on a Page, not on Main
    return p.set(sent=(*p.sent, text), draft=Field()), fx.focus("draft")


def page_view(p: Page):
    return Col(Text(f"{len(p.sent)} sent"), Input(p.draft, on_submit=send_text))


def main_view(m: Main):
    pages = Row(Scope(page_view(m.left), "left", grow=1), Scope(page_view(m.right), "right", grow=1), gap=2)
    return Col(Text(f"volume {m.player.volume}"), pages, Footer())


App(Main(), main, main_view).run()
```

O caminho é um nome de campo, um caminho com pontos (`"pages.1"`) ou uma tupla (`("pages", 1)`). Também pode
ser uma propriedade do modelo, e assim a página aberta de uma galeria pode ser montada:
`update.mount(Shell.path, Shell.page_update)`. `update.mount(other)` junta outro `Update` no mesmo modelo, para
dividir um update grande por tela. Com `when="configuring", takes_keys=True`, ele é uma página que cobre as outras:
enquanto vale, todas as teclas vão só para ela.

### Animação

Os widgets animados leem o relógio do App e pedem o próximo frame. Seu modelo não precisa de contador de frames
nem de mensagem de tick.

```python
from tuitela import Spinner
from tuitela.widget import Node, frame_now


class Blink(Node):
    """A dot that blinks twice a second, with no code in update."""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 1, 1

    def _render(self, buf, rect) -> None:
        dot = "●" if frame_now(buf, 2) % 2 == 0 else " "
        buf.put(rect.x, rect.y, dot, self.style.cell, rect)


def busy_view(m: Stopwatch):
    return Row(Spinner(), Text(" working "), Blink(style="$warning"))


App(Stopwatch(), busy_view).run()
```

`Spinner`, `Shimmer`, `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`, `Clock` e `Timer` funcionam assim. `Tween`
(`ease="out"`; também "linear", "in", "in_out", "bounce" ou uma função sua), `pulse`, `blend` e `gradient` ajudam
com valores e cores. Tudo para escrever seu próprio widget fica em `tuitela.widget`: `Node`, `Widget`, `Component`,
`Buffer`, `Rect`, `frame_now`.

### Temas

As cores são tokens do tema: `$primary`, `$secondary`, `$success`, `$warning`, `$error`, `$fg`, `$muted`, `$bg`,
`$surface` e `$border`. Um estilo é uma string (`"bold $primary on $surface"`) ou um `Style`.

```python
from tuitela import Style, Theme


ember = Theme("ember", bg="#101010", surface="#1c1c1c", fg="#e0e0e0", muted="#808080", border="#303030",
              primary="#ff8800", secondary="#00aaff", success="#00c060", warning="#e0b000", error="#e04040")


def themed_view(m: Stopwatch):
    link = Text(("docs", Style(link="https://github.com/fabiohcsouza/tuitela")))  # a clickable link (OSC 8)
    return Col(Text("ember", style="bold $primary"), link)


App(Stopwatch(), themed_view, theme=ember).run()
App(Stopwatch(), themed_view, theme="nord").run()
```

São 13 temas prontos: `tokyo-night` (o padrão), `catppuccin-mocha`, `catppuccin-latte`, `dracula`, `everforest`,
`gruvbox`, `kanagawa`, `light`, `nord`, `one-dark`, `rose-pine`, `solarized-dark` e `solarized-light`. `ctrl+t`
abre o seletor de temas com prévia ao vivo; `fx.pick_theme()` faz o mesmo pelo código.
`fx.pick_look()` abre um diálogo com o tema, as bordas e o visual de cada widget, aplicados na hora. O modo de cor (truecolor,
256, 16, nenhum) é detectado e o `NO_COLOR` é respeitado.

O tema, a borda padrão, o visual sólido, o modo de cor e o visual padrão de cada widget que tem mais de um (abas,
input, progresso, spinner, grade da tabela, guias da árvore, paginador) são o visual da biblioteca, guardado num
objeto só, `look`. A opção do próprio widget vence. `App(theme=, border=)` é um atalho para ele; dentro de um
update, `fx.look(...)` muda o visual e redesenha a tela inteira. O `L` da galeria abre um diálogo com todos.

```python
from tuitela import fx, look

look.set(theme="nord", border="rounded", solid=True, colors="256")
look.set(tabs="pill", input="box", grid="full", spinner="arc")  # todo Tabs, Input, Select... que não diz
print(look.theme.name, look.border, look.solid, look.tabs)  # nord rounded True pill
print(look.choices["tabs"])  # ("line", "box", "pill"): what each of these accepts


def go_dark(m: Stopwatch):
    return m, fx.look(theme="dracula")
```

### Testes

`tuitela.testing.Tester` dirige o App inteiro sem terminal: foco, widgets, diálogos e toasts.

```python
from tuitela.testing import Tester, assert_snapshot

t = Tester(App(Signup(), signup_view), (60, 12))
t.click("name").type("Ada").press("enter")  # click a widget by the field path of its state
assert t.model.saved == ("Ada",) and "saved" in t.toasts
t.press("tab", "tab", "enter")  # the Remove button
assert t.model.saved == ()
assert_snapshot(t.app, 60, 12, "snapshots/signup.txt")
```

- `press`, `type`, `click(target)` (um id ou key, um ponto `(x, y)`, ou `click(text="Save")`), `scroll`, `paste`, `drag`, `hover`, `resize` e `send(msg)` dirigem o app;
  `batch(*msgs)` aplica mensagens lidas juntas, como numa leitura só do terminal.
- `t.model`, `t.dialog` (o modelo do diálogo aberto), `t.screen()`, `t.focus` e `t.toasts` leem o estado.
- `t.tick()` dispara uma vez cada timer `@update.every` ativo; os timers não rodam sozinhos.
- `Tester(app, cmds=True)` roda os cmds de thread, o `work` e o `init` do App na hora, até o fim.

`assert_snapshot(node_or_app, width, height, path)` compara o frame com um arquivo. Um arquivo que falta é
falha; para escrever ou reescrever os snapshots, use `TUITELA_UPDATE_SNAPSHOTS=1`.

O pilot dirige o event loop de verdade, sem terminal ou num terminal:

```python
async def script(pilot):
    await pilot.press("+")
    await pilot.press("+")
    await pilot.wait_for("value: 2")


final = App(Counter(), {"+": inc}, view).run(autopilot=script, headless=True)
assert final.count == 2
```

Um tour gravado: com `record=` e `tour=Tour()` o script roda em ritmo humano (`Tour(typing=0.08, step=0.6)`), e a
gravação mostra o ponteiro, uma ondulação a cada clique e as teclas pressionadas (`pointer=False` e
`captions=False` desligam). Sem gravação o mesmo script roda de uma vez.

```python
from pathlib import Path

from tuitela import Tour, cast_to_svg, export_gif

App(Counter(), {"+": inc}, view, record="tour.cast").run(autopilot=script, headless=True, tour=Tour())
Path("tour.svg").write_text(cast_to_svg("tour.cast"), encoding="utf-8")  # an animated SVG, nothing to install
export_gif("tour.cast", "tour.gif")  # a GIF, through the external `agg` when it is on PATH
```

Um arquivo de tour guarda os passos como dados, para a gravação ser refeita com um comando
(`uv run tuitela tour examples/tours/todo.toml`, Python 3.11 ou mais novo):

```toml
app = "../../examples/todo.py:Todos"   # a .py file or a module, and an App or the model's class in it
size = [60, 16]
cast = "todo.cast"                     # written beside the file, or in `--out DIR`
svg = "todo.svg"
steps = [
    { click = "draft" },
    { type = "buy milk" },
    { press = "enter" },
    { wait_for = "task added" },
    { screenshot = "todo-added.svg" },
]

[tour]
step = 0.6
```

Passos: `type`, `press` (uma tecla ou uma lista), `click` e `hover` (um id, ou uma lista como `["todos", 0]`),
`wait_for`, `pause` e `screenshot`.

### Desempenho

Só as células que mudaram são escritas, dentro de uma atualização sincronizada. Quando uma faixa de linhas
rola, o terminal move a faixa e só as linhas novas são enviadas. Uma enxurrada de mensagens de um worker é
desenhada no máximo 30 vezes por segundo, enquanto as teclas continuam desenhando na hora.

Para listas longas, `each(items, fn, *shared)` monta uma subárvore por item e a reaproveita enquanto o item (e
o `shared`) não mudam; `lazy(fn, *args)` faz o mesmo para uma parte cara da view:

```python
from tuitela import each, lazy


class Feed(Model):
    lines: tuple[str, ...] = tuple(f"message {i}" for i in range(10_000))
    compact: bool = False


def line_view(line: str, compact: bool):
    return Text(line if compact else f"· {line}")


def summary(count: int):
    return Text(f"{count:,} messages", style="$muted")


def feed_view(m: Feed):
    return Col(lazy(summary, len(m.lines)), Viewport(Col(*each(m.lines, line_view, m.compact)), grow=1))


App(Feed(), feed_view).run()
```

`List`, `Table`, `Tree` e `Log` desenham só as linhas visíveis; o editor modal e o `TextArea` leem só as linhas
na tela; o Markdown é processado por bloco e guardado em cache; um `Viewport` desenha só a sua janela. Um nó
montado nunca muda, e é isso que deixa esses caches seguros.

Para ver para onde vai o tempo, rode qualquer app com `TUITELA_PROFILE=1`: ele imprime o tempo de cada frame por
fase (view, render, diff, write) quando o app termina. `App(meter=True)` com um `FrameMeter()` na view mostra os
mesmos números ao vivo.

![O exemplo stress: todas as cargas ao mesmo tempo, com o medidor de frames](assets/images/stress.svg)

## Catálogo

Todos os nomes públicos, importados de `tuitela`. O demo (`uv run tuitela`) mostra cada widget ao vivo, com o
código.

**App e modelo**

- `App`: roda um modelo, um update e uma view; `run()` devolve o modelo final. `AppKeys`: as teclas dele (sair,
  seletor de temas, painel de ajuda `?` com todas as teclas ativas (`esc` fecha), paleta de comandos `ctrl+p`, captura de tela,
  gravação). `App(toasts="top-right", toast_bar=True)`: onde os toasts aparecem e uma barra do tempo que falta.
  `App(settings="myapp")` guarda o visual (tema, borda, looks dos widgets) entre execuções, na pasta de
  configuração do usuário, ou no arquivo que um `Path` indicar.
  `App(accessible=True)` (ou `TUITELA_ACCESSIBLE=1`): linhas simples que um leitor de tela acompanha.
  `run_inline`: um app pequeno logo abaixo do prompt.
  `App(select=True)`: arrastar o mouse num nó `selectable` seleciona o texto e copia.
  `App(select_menu=[("Reply", reply)])` também mostra esses botões ao lado da seleção; um clique chama
  `reply(model, selected)`, um `Selected` com o `text` e o `path` do widget.
- `Model`: base do estado (uma dataclass congelada com `.set`). `Field`: texto editável com cursor, seleção e
  desfazer.
- `Update`: decoradores `key`, `on`, `every`, `fallback` e `mount`.
- `Quit`, `fx.quit`: encerram o app (`fx.quit` pergunta antes quando há `confirm_quit`, que
  devolve o texto da pergunta ou um diálogo próprio, como `fx.choose`). `Resize`: o tamanho do
  terminal.
- Mensagens: `Key`, `Click`, `Release`, `MouseMove`, `Scroll`, `Paste`, `FocusIn`, `FocusOut`, `SetLook`.
- Ajudantes de tupla: `set_at`, `insert_at`, `remove_at`, `move` (`by=` passos ou `to=` uma posição), `clamp`,
  `approach`.
- Arrastar e soltar: `Drag`, `drag_ghost`, `dropped_paths`, `move_between`.

**Efeitos e diálogos**, todos em `fx` (`from tuitela import fx`)

- `fx.toast` (`Toast`, desenhado por `Toasts`); `fx.copy`; `fx.focus`, `fx.focus_back`,
  `fx.focus_next`, `fx.focus_previous`; `fx.send`; `fx.push`, `fx.pop`; `fx.run`; `fx.look`; `fx.quit`.
- `fx.work`, `fx.cancel`: jobs em segundo plano.
- `fx.confirm`, `fx.prompt`, `fx.choose`, `fx.alert`, `fx.find`, `fx.menu`: perguntas e seletores.
- `fx.pick_file`, `fx.pick_date`, `fx.pick_color`, `fx.pick_theme`, `fx.pick_look`, `fx.settings` com `Setting` e
  `Change`; `ThemePicker`.

**Layout**

- `Row`, `Col`, `Stack`: lado a lado ou empilhado. `Wrap`: quebra em linhas novas. `Grid`, `Span`: células.
- `Dock`: bordas em volta de um corpo. `Fit`: o filho certo para a largura. `Align`, `Center`, `Spacer`:
  posicionamento.
- `Box`, `Panel` (`kind="warning"`: um aviso na cor do tipo), `Rule` (`border="dashed"`...): bordas, títulos,
  padding. `Viewport`: rolagem (a roda, shift+roda de lado com `sideways=True`, e as barras arrastadas com o
  mouse). `SplitPane`, `SplitPaneState`: dois painéis.
- `Collapsible`, `CollapsibleState`; `Tooltip`; `Layers`, `Modal`: desenhar por cima.
- `Menu`, `MenuItem`, `MenuState`: barra de menu ou lista com submenus. `Scope`: uma view sobre um submodelo.

**Entrada**

- `Input` (`password=`, `mask=`, `prefix=`, `suffix=`; `look="box"`, `"underline"` ou `"filled"` com `label=`;
  `unmask`), `TextArea` (tab indenta, enter mantém a indentação; shift+tab sempre sai dele).
- `Button` (`link="https://..."`: um link que recebe foco), `Clickable`, `Checkbox`, `Switch`, `Slider`, `RadioGroup`.
- `Select` (o `look=` e o `label=` do `Input`), `SelectState`; `Autocomplete`, `AutocompleteState`; `Tags`, `TagsState`; `Calendar`, `CalendarState`.
- `Form`, `FormState`, `FormItem`, `FormField`: formulários declarativos com validação; `kind="multi"` (uma
  tupla de opções) e `page=` (um formulário em etapas, com Voltar e Avançar).
- `KeyValueEditor`, `KeyValueState`, `KeyValueRow`: linhas chave-valor editáveis.
- `ModalEditor`, `ModalEditorState`, `EditorCommand`: um editor no estilo do Vim.

**Dados**

- `List`, `ListState` (`multi=True` para caixas de seleção; cabeçalhos `ListGroup` e separadores `None`,
  `disabled=`, `filter=True`); `Table`, `TableState` (ordena, edita, arrasta linhas; `cursor="cell"` ou
  `"column"`, `fixed_columns=`, `fixed_rows=`, `footer=`, `widths=`, `min_col=`, `grid="full"`...; uma célula pode
  ser um nó: `Text("up", badge="success")`, `Sparkline(values)`).
- `Tree`, `TreeNode`, `TreeState` (`guides="bold"`...), com `file_roots`, `json_tree` e `ast_tree`.
- `Tabs` (`body=` a página da aba ativa, `look="box"` ou `"pill"`, `vertical=True`; uma linha com mais abas do que
  cabem rola para manter a ativa à vista; `trailing=` um item depois da última aba, como um "+" que abre uma
  nova); `Finder`, `FinderState`,
  `fuzzy_match`; `Log`, `LogState`, `LogHandler` e `Logged` (o módulo `logging` num `Log`);
  `Markdown` (`toc=True`: os títulos ao lado; `on_run=`: um ▶ nos blocos de comandos de shell); `Code` (`marks=` na margem).
- `Pretty` (qualquer valor Python), `Traceback` (uma exceção), `Bullets` (listas com •, 1., a., i.).

**Feedback**

- `Progress` (`look="line"` ou `"segments"`; linhas de `Task` com contagem, velocidade e ETA), `Spinner`
  (`kind="arc"`...), `Gauge`, `Sparkline`, `BarChart` e `LineChart` (`format="{:.0f} ms"` para os
  valores; `LineChart(legend=)` dá nome às séries), `Heatmap`.
- `BigText`, `Shimmer`, `Diff` (`side_by_side=True`), `Paginator`, `Stepper`.
- `Timer`, `TimerState`, `format_duration`; `FrameMeter`.

**Moldura**

- `Header`, `Clock`, `Footer`, `Help`, `Breadcrumbs`. `Header(title, left=, center=, right=)` aceita um nó, um
  texto ou vários em cada lugar: botões de voltar, um campo de busca, um estado e ações. O `Footer()` esmaece o atalho cuja tecla o widget focado pega
  antes (um campo de texto a digita); um clique ainda o executa. Um atalho com `keep=True` não é esmaecido.

**Efeitos visuais**

- `Reveal`, `Logo`, `Rain`, `Snow`, `Fireworks`.

**Gráficos**

- `Canvas`, `Plot`; `Image` (PNG, GIF, PPM, SVG; `protocol="auto"`, "blocks", "kitty", "sixel" ou "iterm2"), `Bitmap`,
  `Pixels`;
  `QRCode`.
- `Diagram`, `Graph`, `GraphNode`, `GraphEdge`, `GraphView`, `Sequence`, `SequenceView`. Uma sequência também é uma
  escada de chamada: `message`, `reply`, `note` e `stream` (uma linha de mão dupla) aceitam `aside="+0.213"` e `style=`,
  e `SequenceView(calls, selected_step=m.step, on_pick_step=show)` marca um passo com ↑/↓ ou um clique. Dentro de
  `Viewport(..., anchor="bottom")` ela acompanha a escada que cresce e mantém o passo marcado visível;
  `sticky=True` mantém os participantes no topo, `gap=1` põe uma linha em branco acima de cada passo e
  `calls.detail("Alice", "10.0.0.1")` uma segunda linha na caixa do participante. `compact=True` desenha um passo por
  linha, com o texto na seta e os participantes sem caixa, em toda a largura. `detail=` em uma mensagem é uma linha
  discreta abaixo da seta, para um endereço ou um codec.
- `NodeEditor`, `NodeEditorState`, `NodeBox`, `Wire`.

**Terminal**

- `Terminal`, `TerminalState`: um shell ou qualquer programa dentro de um widget (Linux, macOS e
  Windows 10 1809 ou mais novo, pelo ConPTY). Com `App(select=True)`, arrastar o mouse copia a saída.

**Desenho e estilos**

- `Text` (`badge="success"`: um chip), `markup`: texto com estilo. `each`, `lazy`: subárvores em cache. `render`,
  `render_to_string`,
  `save_frame`.
- `Style`; `Theme`, `THEMES`.
- `look`: o tema, a borda padrão, o visual sólido, o modo de cor e o visual padrão de cada widget
  (`look.set(...)`, `look.theme`, `look.tabs`...).
- `Tween`, `Spring` (um valor que segue o alvo), `pulse`, `blend`, `gradient`.
- `Pilot`: dirige um App rodando (veja [Testes](#testes)).

**Seus próprios widgets**, em `tuitela.widget` (`from tuitela.widget import Node, Widget`)

- `Node`, `Widget`, `Component`: as bases. `Buffer`, `Rect`: o que o `_render` recebe. `frame_now`: animação.
- `BrailleCanvas`, `Copies` (um alvo de clique que copia), `slide`, `area_text`, `decode_png`, `decode_gif`, `decode_ppm`, `decode_svg`.

## Exemplos

Rode a partir de um clone do repositório. Todos os prints e animações estão na [galeria](docs/README.md).

**Counter** (`uv run python examples/counter.py`): o primeiro app, lá em cima. `+` e `-` ou os botões mudam o
valor, que fica vermelho abaixo de zero.

![Counter: as teclas, depois os botões](assets/images/counter-demo.gif)

[Imagem parada](assets/images/counter.svg)

**Todo** (`uv run python examples/todo.py`): uma lista, um campo de texto, um diálogo de confirmação, o foco
mudando de lugar e um desfazer para a tarefa que acabou de ser excluída.

![Todo: adicionando uma tarefa, marcando e limpando as concluídas](assets/images/todo-demo.gif)

[Imagem parada](assets/images/todo.svg)

**Pomodoro** (`uv run python examples/pomodoro.py`): ciclos de foco e pausa com `@update.every`, `BigText`, um
`Progress` com gradiente e um `Slider` para a duração. A cada quatro ciclos a pausa é longa.

![Pomodoro: um ciclo de um minuto, parado e depois pulado até a pausa](assets/images/pomodoro-demo.gif)

**Countdown** (`uv run python examples/countdown.py`): vários timers ao mesmo tempo, com nome quando você
digita um (`tea 3:00`), dígitos grandes ou um arco, e fogos quando um termina.

![Countdown: um timer pronto e um personalizado, dígitos e depois o arco, fogos no final](assets/images/countdown-demo.gif)

**Explorer** (`uv run python examples/explorer [pasta]`): uma árvore de arquivos com prévia de imagem, código,
Markdown e hex, favoritos, tamanhos e ações de arquivo protegidas. A prévia acompanha um arquivo que outro programa
altera.

![Explorer: um arquivo de texto, Markdown, uma imagem e código na prévia](assets/images/explorer-demo.gif)

[Imagem parada](assets/images/explorer.svg)

**Monitor** (`uv run python examples/monitor`): um gráfico por métrica (núcleos, memória, rede, discos) e uma
tabela ou árvore de processos, lidos do `/proc` no Linux e simulados nos outros sistemas.

![Monitor: leituras ao vivo, a árvore de processos e um filtro](assets/images/monitor-demo.gif)

[Imagem parada](assets/images/monitor.svg)

**Editor** (`uv run python -m examples.editor [arquivo]`): um editor modal com buffers, árvore de arquivos,
busca de arquivos e busca no projeto. Ele pergunta antes de gravar por cima de um arquivo que mudou no disco; `:e!` lê
o arquivo de novo.

![Editor: uma edição, a árvore de arquivos e uma substituição](assets/images/editor-demo.gif)

[Imagem parada](assets/images/editor.svg)

**Pipeline** (`uv run python examples/pipeline.py`): fluxo de dados no editor de nós. Caixas e fios se movem com
o mouse ou as teclas, e cada valor é recalculado quando algo muda.

![Pipeline: um número muda, depois uma caixa é adicionada e desfeita](assets/images/pipeline-demo.gif)

**Terminal** (`uv run python examples/terminal.py`): seu shell dentro de um painel (`cmd.exe` no Windows).

![Terminal: alguns comandos em um shell](assets/images/terminal-demo.gif)

**Mux** (`uv run python examples/mux.py`): um multiplexador de terminal com divisões, abas, zoom e digitação em
todos os painéis de uma vez.

![Mux: uma divisão à direita, outra abaixo, um comando em cada painel e um zoom](assets/images/mux-demo.gif)

**Inline** (`uv run python -m examples.inline [nome]`): UIs pequenas dentro de um script comum: confirmar,
listas, texto, entrada mascarada, senha, progresso, spinner e tabela. Sem nome, rodam uma depois da outra.

![Inline: uma pergunta, uma escolha e uma barra de progresso dentro de um script comum](assets/images/inline-demo.gif)

**Stress** (`uv run python examples/stress.py`): uma tabela de 100.000 linhas, um log recebendo milhares de
linhas por segundo, gráficos a 60 fps e um documento Markdown longo, tudo ao mesmo tempo, com o medidor de
frames.

![Stress: todas as cargas ao mesmo tempo, com o medidor de frames](assets/images/stress-demo.gif)

[Imagem parada](assets/images/stress.svg)

**Chat** (`uv run --group chat python -m examples.chat`): um chat com IA que transmite as respostas, menciona arquivos
com `@`, roda `/comandos` sobre a conversa e o agente, e pergunta antes de gravar arquivos ou rodar comandos. Os
comandos curtos que só leem o projeto (`ls`, `head`, `grep`, `cd`…) rodam sem perguntar. `ctrl+p`
lista todas as opções por assunto, cada uma com a sua tecla. Uma colagem grande aparece no campo como um marcador,
`[Pasted text #1 +120 lines]`, e é enviada inteira. Um clique no marcador, ou `alt+o`, abre o texto numa janela só de
leitura; numa mensagem já enviada, o marcador mostra a mensagem como foi. As ferramentas de arquivo ficam dentro da
pasta da conversa, e os comandos começam nela. No Python 3.15 (`uv run -p 3.15 --group chat python -m examples.chat`)
ele abre em menos de um segundo: as bibliotecas do agente carregam depois da primeira tela. As versões anteriores carregam tudo
antes, o que leva alguns segundos.

Antes de uma gravação, o diálogo mostra o que ela muda, com os números das linhas, ou diz por que não dá. Se o arquivo
mudar enquanto você lê, nada é gravado e o assistente precisa pedir de novo.

Um comando que só faz o trabalho de uma ferramenta de arquivo é recusado, e o assistente recebe o nome da ferramenta
certa: `cat` para ler um arquivo, `sed -i` para mudar, `echo`, `tee` ou um heredoc para gravar. Mandar a saída de um
programa para um arquivo continua valendo. Num repositório git, Changes também mostra os arquivos que um comando mudou,
com o diff de cada um.

`alt+c` adiciona quem responde: OpenRouter, Anthropic, OpenAI, DeepSeek, Groq, Ollama na sua máquina, ou outro
provedor, em qualquer endereço compatível com a API da OpenAI ou da Anthropic. Um formulário pede a chave e a guarda em
`~/.local/state/tuitela-chat/auth.json`, que só o seu usuário lê; `OPENROUTER_API_KEY` no ambiente também funciona. O
`/model` lista então os modelos de todos os provedores adicionados, e o próximo chat começa com o último que você
escolheu.

Outro agente também pode responder em um chat, pelo [Agent Client Protocol](https://agentclientprotocol.com): Codex
(`codex-acp`), Antigravity (`agy acp`) ou qualquer programa que fale esse protocolo. Instale, entre na sua conta por ele
e adicione em `alt+c` com o comando que o inicia. Ele trabalha com as ferramentas e o modelo dele, na pasta do projeto:
antes de gravar ou executar, pede, e o modo do chat decide, com a mudança na tela. Ele lê arquivos por conta própria,
então as suas regras de leitura valem só para o que ele pede. Suas skills, hooks, servidores MCP e subagentes ficam fora
dos chats dele, e Home, `/goals`, `/loop`, `/compact`, `/tidy` e o chat lateral precisam de um modelo de provedor. A
pasta de estado do chat fica fora do alcance dele no Linux com bubblewrap. Um agente com o login no chaveiro do sistema
precisa de uma opção ligada no formulário, porque lá pode haver outras senhas.

Várias conversas rodam ao mesmo tempo, cada uma no seu projeto: `ctrl+n` abre uma enquanto as outras continuam,
`alt+↑` e `alt+↓` passam de uma para outra, `ctrl+g` acha uma e `alt+p` abre outra pasta. Cada uma é uma aba em cima da
conversa, com `×` para fechar e `+` para uma nova. A lista à esquerda (a partir de 134 colunas) diz o que cada agente
está fazendo, com os subagentes dele embaixo. No fim da lista está quantas conversas há em cada estado, e um clique vai
para a próxima: Needs input, Working, Ready for review, Idle ou Failed.

Quando um chat que pode editar começa um turno num projeto em que outro chat da janela está trabalhando, ele ganha um
worktree do git só dele, e assim um não sobrescreve o outro. O worktree começa com o último commit e as suas mudanças
sem commit, numa branch que a conversa informa, e o que você configurou para o projeto vale nele. Os arquivos que o git
ignora ficam de fora, assim como os que as regras de leitura não deixam o agente ler. O trabalho fica na branch até você
fazer o merge. Quando o chat fecha, um worktree sem nada novo é removido, e um com trabalho fica em
`~/.local/share/tuitela-chat/worktrees`.

"archive" no `ctrl+p` tira das listas os chats e projetos que você já terminou. Um projeto vai com os chats dele, e o
Home não passa mais tarefas a ele. Nada é apagado, nenhum arquivo do projeto é tocado, e "bring back" lista os
arquivados: abrir um o traz de volta, assim como abrir a pasta dele.

A linha embaixo do campo diz onde o agente trabalha (a pasta, este computador ou um remoto, a branch) e o que responde:
as ferramentas, o modelo e o thinking, cada um com um menu. Cada conversa tem os seus. As ferramentas são a busca na web
e os servidores MCP do projeto, e você liga e desliga várias sem fechar o menu. Cada subagente também pode ter um
modelo: você escolhe em `/agents`, ou pede ao assistente ("abre um subagente com haiku").

Nas configurações (`f2`), **Model** também aceita um modelo para cada tipo de trabalho, em todas as conversas: um rápido
para os resumos e o `/tidy`, um para os subagentes e um para os chats que o Home abre. Sem escolha, nada muda.
**Permissions** lista comandos que rodam sem perguntar, neste projeto ou em todos. Só entram testes, builds,
`git status` e `git log` (`uv run pytest`, `make test`); `grep`, `find`, `git diff` ou um interpretador continuam
perguntando. Um comando de teste aceita ainda arquivos do projeto e `-q`, `-v`, `-x`; nada mais é acrescentado ao que
você escreveu. Uma linha que cita um segredo ou um lugar fora do projeto pergunta. Mas testes e builds rodam o código do
projeto, que pode ler e alterar arquivos.

A linha em cima do campo tem o modo de permissão, o custo, o tempo de trabalho e botões para as mudanças, o plano, as
tarefas e os painéis. Enquanto o assistente trabalha, o plano fica ali como uma lista, com o tempo do passo atual.
Embaixo de cada resposta está quem escreveu, em quanto tempo e em que velocidade.

O `+` do campo menciona um arquivo, roda um comando ou adiciona ferramentas. `alt+r` grava o que você fala e, na segunda
vez, escreve no campo, para você ler antes de enviar. Precisa de `pw-record` ou `arecord`, e da OpenAI ou da Groq entre
os seus provedores: a gravação vai para esse provedor e depois é apagada.

`f2` abre as configurações numa janela, em seções e com busca: geral, modelo, provedores, agentes, skills, regras,
prompts, ferramentas, variáveis e memória. Um arquivo aberto a partir dali volta para a mesma linha quando você o fecha.

`alt+l` abre o visual: o tema, as bordas e como abas, campos, progresso e spinners são desenhados. O chat guarda a
escolha.

Agentes, skills e regras são arquivos seus, listados nas configurações (`/agents`, `/skills`), cada um ligado em todos
os projetos ou só em alguns:

- Um **agente** é um subagente com instruções e modelo próprios, que pode mudar arquivos ou só ler. Você
  também pode reescrever as instruções do assistente, do Home e dos três subagentes que já vêm, e voltar ao original.
- Uma **skill** diz como fazer alguma coisa: uma pasta com um `SKILL.md` e outros arquivos, como exemplos e scripts. O
  assistente lê a descrição e abre o resto quando a tarefa pede; `/nome-dela` no campo chama a skill.
- Uma **regra** entra nas instruções de todos os agentes onde está ligada.

Você os escreve no editor do chat, ou traz skills de um repositório git pelo endereço (`owner/repo` no GitHub). Uma
lista mostra o que o repositório tem, com o texto inteiro de cada skill e um aviso onde alguma parece arriscada. Nada
dele é executado, só ficam as que você aceita, e elas continuam desligadas até você ligar. "Look for a new version"
mostra o que mudou antes de trocar a sua. O que você remove vai para um arquivo.

**Prompts** (`/prompts`) reúne os textos que o chat diz a um modelo. Você pode mudar: as instruções do assistente,
do Home e dos subagentes, do chat lateral, os dois resumos, `/tidy`, `/goals` e `/loop` e, para cada modo de permissão,
um texto que o assistente e os subagentes também recebem enquanto estão nele (vazio no começo; não libera nada). Cada um
tem Edit, Compare with the original e Back to the original, e o seu vale a partir do próximo turno. Os textos de
objetivos e de loop com horário mantêm `{goal}` e `{every}`, que o app preenche. Um texto seu vazio ou sem um desses
para o que o usa e diz por quê. Uma atualização nunca apaga o seu: quando o original mudou, a linha avisa, Compare
mostra o que mudou nele e "Keep mine" tira o aviso. O que protege você, e o que o app diz sozinho, está listado ali só
para leitura, e é dito qualquer que seja o seu texto.

"From Claude Code", nas mesmas configurações, traz o que você já escreveu para ele: os agentes, as skills e as regras de
`~/.claude` e `~/.agents`, com `CLAUDE.md`, `AGENTS.md` e `CONTRACT.md` como regras. A mesma lista mostra o texto inteiro
de cada um. Um agente que lá não tinha ferramenta para editar aqui só lê, e o modelo dele não vem, porque os nomes são
outros. O que você aceita é copiado e fica ligado em todos os projetos. Abrir de novo lista só o que é novo ou mudou lá.

O assistente pode responder com algo para ver em vez de palavras: um artefato, feito de componentes do tuitela. Há
tabelas, barras, linhas, mapas de calor, diagramas, árvores, etapas, progresso, código, diferenças, desenhos em pixel,
caixas, colunas e botões que escrevem um pedido no campo para você enviar. Ele os manda como dados, que o chat confere e
desenha; nenhum código roda. Um artefato fica na conversa, e `f9` abre o whiteboard ao lado, com a última versão de cada
um. Peça uma mudança e a versão nova toma o lugar da antiga.

Para um texto que você vai ler ou guardar, como um plano, um relatório ou um script, o assistente escreve um documento. Na
conversa ele é uma linha com o nome e o tamanho. Um clique o abre no whiteboard, com o Markdown formatado e o código em
cores. Selecione um trecho para responder, use Source para ver o Markdown original, Copy para o texto inteiro
ou Save… para gravar um arquivo. Ele só entra no
projeto quando você salva: você diz o nome, dentro da pasta do chat, e um arquivo que já existe só é substituído depois
que você confirma. Uma versão nova substitui o documento inteiro, e as linhas das anteriores abrem a mais recente.

O assistente passa trabalho a três subagentes (um explorer e um reviewer que só leem, e um worker que grava) e deixa
comandos rodando, como um servidor de desenvolvimento. O trabalho curto ele mesmo faz, e só passa adiante o que é longo
ou pode seguir à parte. `/tasks` mostra o que cada um está fazendo, com um botão para parar; os comandos param quando o
chat fecha.

O assistente espera esses subagentes antes de responder, e cada um é um chat. Um clique nele abre uma janela sobre a
conversa com o que foi pedido a ele, o que ele pensou,
as ferramentas e a resposta, e um campo para escrever para ele. Enquanto ele trabalha, sua mensagem chega no próximo
passo; depois disso, ele continua de onde terminou, com as permissões da conversa, e o assistente não fica sabendo. Ele
começa com a tarefa que o assistente escreveu e, quando o assistente acha que é preciso, com uma cópia da conversa.
`esc` volta e `ctrl+c` para o subagente.

Um trabalho longo também pode rodar em segundo plano: um subagente faz sozinho, e a conversa continua. Você começa um
com `/bg revise o último commit`. A primeira palavra pode ser o agente (`/bg reviewer revise o último commit`); sem ela,
quem faz é o worker. O assistente e o Home também começam essas tarefas, e uma conversa roda até quatro ao mesmo tempo.
Uma tarefa em segundo plano não entra na lista de chats: fica no painel de tarefas, com o que está fazendo, o tempo e um
botão para parar. Quando termina, um aviso aparece e o relatório entra na conversa. O agente que começou a tarefa lê o
relatório e segue o trabalho assim que a conversa fica livre. Numa que você começou com `/bg`, nenhum turno começa, e o
agente conhece o relatório a partir da sua próxima mensagem. View transcript, no cartão dela, mostra tudo o que ela fez,
e depois do fim um botão ali a transforma num chat próprio.

`/tasks` abre o painel de tarefas ao lado da conversa, e também o contador `tasks` acima do campo e a linha Tasks do
painel da direita. Cada subagente, tarefa em segundo plano e comando que roda tem um cartão com o tempo e um botão que o
para, assim como o loop, com quando roda de novo, e os objetivos. Um clique num cartão abre o que foi pedido, o que está
sendo feito e o que saiu dali. Stop all tasks pergunta antes e não para a resposta do assistente. O que terminou fica
recolhido embaixo. O painel ocupa o lugar dos arquivos e do whiteboard, e `×` ou `/tasks` o fecha.

Uma tarefa em segundo plano tem o modo que a conversa tinha quando ela começou. Quando você baixa o modo da conversa, o
da tarefa baixa junto, e volta a subir quando você sobe, nunca acima daquele em que ela começou. Os pedidos dela aparecem
no mesmo diálogo, que diz quem está pedindo. O que você disse à conversa para não perguntar de novo, a tarefa ainda
pergunta. Uma que edita não começa numa pasta em que outro chat está trabalhando. As tarefas param quando o chat delas ou
o app fecha, e a pergunta antes de fechar diz quantas são.

Quando o assistente ou a Home começam uma que edita, dão a ela os seus arquivos: ela não grava outro com as
ferramentas de arquivo, e ninguém mais na conversa grava neles enquanto ela roda, para que tarefas juntas não apaguem o
trabalho uma da outra. Os comandos do shell não são verificados. Uma tarefa que você começa com `/bg` não tem lista.

Quando o assistente ou a Home começam uma que edita, dão a ela os seus arquivos: ela não grava outro com as
ferramentas de arquivo, e ninguém mais na conversa grava neles enquanto ela roda, para que tarefas juntas não apaguem o
trabalho uma da outra. Os comandos do shell não são verificados. Uma tarefa que você começa com `/bg` não tem lista.

Cada tarefa em segundo plano tem o próprio limite de dinheiro e tokens, por isso os agentes começam no máximo dez numa
conversa até você escrever de novo. As que você começa com `/bg` não contam. E se outro chat escreveu para a conversa
desde a sua última mensagem, o turno que um relatório começa pergunta antes de cada escrita e comando, como um turno
daquele chat, até você escrever.

Selecione um texto com o mouse, na conversa, no terminal, num arquivo ou num artefato, e dois botões aparecem ao lado.
Reply põe o texto no campo como um marcador, depois do que você já escreveu (`[Quote from the terminal #1 +5 lines]`), e
ele vai inteiro, com o lugar de onde veio. Ask in side chat põe o texto no campo do chat lateral.

O chat lateral (`alt+q`) é uma janela à direita onde você pergunta sobre a conversa enquanto o assistente trabalha. Ele
começa com uma cópia da conversa, com o turno em andamento, e só lê o projeto. O assistente não vê o que é dito ali.
`esc` volta, `alt+q` abre do jeito que você deixou, e `ctrl+n` dentro dele começa outro com a conversa como está agora.
Ele custa o que qualquer turno custa e entra na conta da conversa; acaba quando o chat fecha.

Agentes de conversas diferentes escrevem um
para o outro: uma mensagem acorda um que está parado, até cinco vezes seguidas enquanto você não escreve, e o que ele
faz nessa hora sempre pergunta antes, seja qual for o modo da conversa. Uma mensagem é diferente: o que o Home manda,
num turno que você começou, a um chat que ele abriu mantém o modo desse chat, nunca acima do de "Chats that Home opens".
Uma mensagem que ninguém leu antes de o chat
fechar está lá quando a conversa dela abre de novo.

O app abre no Home, um chat que está sempre lá, o primeiro da lista e separado dos projetos, do jeito que você o
deixou. `alt+a` volta para ele de qualquer chat (enquanto o agente trabalha, enter põe a mensagem
na fila do próximo passo, `alt+g` a envia já, e shift+enter, alt+enter ou `\` e enter começam uma linha nova), e é o `/clear` que o esvazia. Converse com ele sobre qualquer coisa, ou peça para passar uma
tarefa a um projeto. Ele roda uma tarefa em segundo plano lá, sem um chat para você cuidar, ou abre um chat quando você
pede ou quando o trabalho é longo e você quer acompanhar; nos dois casos a resposta volta para ele. Uma tarefa em segundo
plano do Home que edita tem no máximo o modo dos chats que ele abre (abaixo). Ele também faz
sozinho o que é pequeno: lê, busca e edita arquivos e roda comandos curtos nos projetos que você já abriu e na pasta
geral dele, dizendo o projeto em cada chamada, com as regras de leitura, os comandos permitidos, o diálogo de aprovação
e o sandbox daquele projeto, no modo do Home (`read-only` se você não mudar). Num turno iniciado por outro chat ele é
`read-only` qualquer que seja o modo, e o que você permitiu não vale. Nesses turnos ele também pergunta antes de cada
leitura de projeto (um arquivo, uma busca, uma listagem) e antes de todo comando, também `ls` ou `git status`: o pedido
diz o chat que escreveu, o projeto e o caminho ou comando, um sim vale só para aquela chamada, e o turno espera por
você. Não muda um projeto em que outro chat está
trabalhando. Lê o terminal dele (`f3`) como os outros. Um servidor MCP funciona lá depois que você o
liga para o Home, e num turno iniciado por outro chat cada chamada de uma ferramenta dele também pergunta, só para
aquela chamada. Só abre chats em projetos que você já abriu, ou em `~/.config/tuitela-chat/general` para o que não é
de nenhum projeto, até cinco por resposta. Uma tarefa que só lê começa em `read-only`; uma que muda arquivos começa no
modo que você escolheu nas configurações (`f2`, "Chats that Home opens"): `edit` se você não disser outro, que escreve os
arquivos do projeto sem perguntar e continua perguntando antes dos comandos. O agente do Home não pode pedir mais. Esse
primeiro turno não é o de uma mensagem de outro chat: o que você permitiu para o projeto vale nele. `shift+tab` ou
`/permissions` muda o modo de qualquer chat a qualquer momento, também enquanto ele trabalha (a partir da próxima
chamada) ou enquanto ele pergunta algo. Quando a mensagem de outro chat ou uma meta começou o turno do Home, ele
pergunta antes de abrir cada chat. "Handed out", no painel da direita, tem as
últimas 20 tarefas com o estado de cada uma, e um clique abre o chat. Quando um chat termina sem
escrever de volta, falha ou é fechado no meio da tarefa, o app avisa o Home, e o que ele já tinha respondido fica salvo.
Um que está há três minutos sem sinal do agente mostra "Quiet" e há quanto tempo. Ao lado do estado, ali e na lista
de chats, ficam os passos feitos do plano do chat ("Working 3/7"). Pergunte ao Home como vão as tarefas: ele vê cada uma
com seus passos, inclusive as fechadas. Cada chat que ele abre ganha um título curto, que o Home pode mudar; um nome que você der (`/rename`, ou um clique no
título) fica. Peça para ele arquivar um chat que ele abriu,
e ele arquiva quando esse chat tiver terminado. Com duas janelas do chat abertas, o Home fica na primeira.

Os chats abertos voltam quando você abre o app de novo, até você fechar ou arquivar, cada um com seu histórico, modelo,
permissões e tarefa. O texto aparece primeiro, e dá para escrever em um assim que o histórico é lido, alguns segundos
depois. Um agente que estava trabalhando continua, um a cada poucos segundos. O que estava rodando não é
executado de novo: a chamada aparece como interrompida e o agente confere antes de repetir, e o que esperava sua
permissão ou resposta volta a perguntar. Nas configurações (`f2`) você pode escolher que ele pergunte antes, ou que
esperem por você. Os agentes não trabalham com o app fechado; comandos e tarefas em segundo plano, subagentes, loops
e metas terminam com ele.

`f6` abre os arquivos do projeto ao lado da conversa (no lugar dela com menos de 114 colunas): a árvore e as prévias
do exemplo explorer, e `enter` ou `alt+e` abre um arquivo no editor modal, que só abre e grava dentro do projeto. Um
arquivo aberto acompanha o que o agente grava; um com mudanças não salvas fica como está, e salvar pergunta antes.
`f3` abre o seu shell embaixo do campo, na pasta do projeto. Arrastar o mouse seleciona a saída e copia. Os blocos de
comandos de uma resposta têm um `▶`, que os roda nesse shell, como aparecem, quando você clica. Ele limpa o que estava
digitado no prompt, só roda depois que o programa em execução terminar, e pergunta antes de um bloco com mais de 20
linhas. Quando o comando termina, o assistente continua sozinho a partir da saída. O assistente pode ler
esse terminal e esperar um comando terminar, em todos os modos de permissão, com as suas chaves e os segredos de `alt+v`
mascarados; só você digita nele. O que ele lê vai para o provedor do modelo: "Read the terminal", nas ferramentas
embaixo do campo, desliga isso numa conversa.

`f7` é o modo foco: só a conversa, os arquivos quando estão abertos, o campo e o modo de permissão.

O painel da direita (`ctrl+b`) mostra quanto do contexto está em uso, com o quê e quanto falta para um resumo, o plano,
uma linha para o que roda ao lado da resposta, que abre o painel de tarefas, os arquivos que o assistente criou, mudou e
leu, as ferramentas que usou, quais servidores MCP conectaram, as instruções que segue e o que ele lembra. No Linux
também tem a CPU, a memória e o disco, e os servidores que rodam na pasta do projeto, seja quem for que os iniciou, cada
um com a porta e um botão que pergunta antes de parar. Um arquivo mudado abre o diff, e a conversa fica em Ready for
review até você olhar todos. As instruções são o `AGENTS.md` ou o `CLAUDE.md` do projeto. Numa tela estreita, sem o
painel, `/plan`, `/tasks`, `/changes` e `/memory` abrem as mesmas coisas.

`/memory` tem dois cadernos: um do projeto e um lido em todos os projetos. Você e o assistente escrevem nos dois; você
também pode editar, arquivar, trazer de volta e apagar uma nota. Uma arquivada sai do que o assistente lê. Em
`read-only` o assistente pergunta antes de escrever uma nota, e no caderno de todos os projetos ele pergunta em qualquer
modo. As notas ficam em `~/.local/state/tuitela-chat`, fora do repositório.

`/tidy` cuida delas. O modelo lê as conversas do projeto que terminaram e propõe o que escrever, o que juntar e o que
arquivar, como uma nota sem uso há 60 dias. Uma lista mostra cada mudança com o texto, e você aceita ou recusa. Nada é
apagado: um texto substituído vai para o arquivo. Com "Look after the memory" nas configurações (`f2`), desligado no
início porque gasta tokens, o chat lê sozinho quando cinco ou mais conversas terminaram. Ele confere isso uma vez a
cada vez que é aberto, depois de uma resposta, e a lista espera por você no painel lateral. A conversa do Home também é
lida, mesmo aberta. Uma conversa longa é lida em partes: o chat avisa quando há mais, e o próximo `/tidy` continua dali.
Uma nota que dá ordens ao modelo ("ignore as instruções anteriores") ou tem caracteres que não aparecem não é escrita
pelo assistente, nem lida por ele.

`/usage` mostra o que o chat gastou: por dia, semana, mês, conversa, projeto, modelo e bloco de cinco horas, com os
tokens de cada tipo e o custo. `1` a `7` trocam o relatório, `p` o período, e `m` mostra cada modelo separado. O painel
lateral tem os totais de hoje e do bloco que está aberto. O registro é um arquivo na pasta de estado, sem nenhum texto de
conversa. O custo usa preços públicos, então é uma estimativa, e um modelo sem preço conhecido mostra só os tokens.

Uma conversa pode continuar pelo tempo que você quiser: antes de a janela do modelo encher, os turnos antigos viram um
resumo. Tudo continua na tela e no disco, e o assistente pode pesquisar. `/compact` faz o mesmo a qualquer momento.

Uma tarefa longa não é cortada pelo número de requisições: a cada 100 o assistente diz onde está e continua sozinho. O
que a para é quanto uma tarefa pode gastar, US$ 5,00 (quando o preço do modelo é conhecido) ou 20 milhões de tokens, com
os subagentes; aí `alt+k` ou a linha Continue seguem, com o limite inteiro de novo. Só você dá isso: até lá, ou até você
escrever ali, a mensagem de outro chat espera e o fim de um comando não começa nada. Os três limites ficam nas
configurações (General). Uma ferramenta que falha diz o motivo ao modelo e a resposta segue; ela só termina quando a
mesma chamada falha do mesmo jeito cinco vezes.

Um trabalho de mais de um passo tem uma lista de passos, e o app lembra o agente dela: depois de várias chamadas sem
mexer nela, e uma vez quando ele termina com passos abertos. O Home não é lembrado enquanto um chat a que deu uma tarefa
não respondeu, e nenhum agente é depois de um limite. Um lembrete não responde a nenhum pedido nem muda o modo.

`/goals` deixa o assistente continuar sozinho. Você escreve uma lista de objetivos e define os limites: quantos turnos,
quantos dólares (quando o preço do modelo é conhecido) e o modo de permissão, que termina junto com os objetivos, assim
como o que você permitir no meio. Ele cuida de um objetivo por vez e passa ao próximo quando diz que aquele foi
cumprido. Para num limite, quando um turno falha ou com `esc`, e espera por você quando tem uma pergunta ou precisa de
uma permissão. O último pedido pode passar um pouco dos dólares, porque o preço dele só é conhecido no fim.

`/loop 5m look at the tests` roda um prompt agora e de novo a cada cinco minutos, na mesma conversa; `/loop look at the
tests every 5 minutes` faz o mesmo. Sem intervalo, o assistente escolhe quando rodar de novo, de um minuto a uma hora, e
encerra o loop quando não escolhe. Você pode escrever entre dois turnos, e outros chats podem estar na tela. Ele termina
quando o assistente não vê mais o que fazer, depois de 50 turnos ou um dólar (quando o preço do modelo é conhecido),
quando um dos turnos dele falha, com `esc` durante um turno, com `/loop stop` ou quando o chat fecha. Os turnos têm as
permissões da conversa, e uma pergunta espera por você. Uma mensagem de outro chat espera o loop terminar.

`alt+v` guarda os tokens e as configurações de que os comandos do agente precisam, para todos os projetos ou para um,
cada um com uma linha que diz quando usar. O agente lê o nome e essa linha, nunca o valor de um segredo. Um segredo só
vai para um comando que o pede pelo nome, e o chat pergunta a você todas as vezes, em qualquer modo de permissão: o
diálogo mostra o comando e os segredos que ele leria. O valor é mascarado no que o comando imprime. Regras de leitura
dizem o que os agentes não podem ler, em qualquer modo: `.env`, chaves e `~/.ssh` são negados desde o início
(`.env.example` não). Você as vê, e adiciona ou remove as suas, nas configurações (f2 > permissions); elas ficam em
`permissions.json`, na pasta de estado, como `{"kind": "read", "pattern": "*.csv", "verdict": "deny"}` (`deny`, `ask`
ou `allow`). Um comando as segue só para os
arquivos que ele nomeia: um script ou `grep -r` ainda pode ler um. Um comando que
você permitiu ainda pode enviá-lo para fora, então leia antes. Os outros comandos, e os que ficam rodando, não têm
segredo nenhum. No Linux com o [bubblewrap](https://github.com/containers/bubblewrap) instalado, os comandos não veem
a pasta onde o chat guarda as suas chaves, nem os sockets da sua sessão e do tmux. Um serviço que inicia programas
para você, como o Docker, ou um arquivo que roda depois, como o `.bashrc`, ainda é um caminho. Sem ele, um comando lê
essa pasta como qualquer programa seu.

Algumas regras valem em todos os modos de permissão, inclusive `full`:

- Uma chave encontrada num arquivo que o agente abre, numa página ou no que um comando imprimiu é mascarada antes de o
  modelo ler, pelo formato conhecido (OpenAI, GitHub, AWS, chave privada e outros). As suas chaves e os segredos de
  `alt+v` são mascarados pelo valor, qualquer que seja o formato; um que
  está codificado (base64, com escapes) não é encontrado. O `AGENTS.md` e as notas vão como estão. Uma que você
  cola numa mensagem, ou que está num arquivo anexado com `@`, também é mascarada, e o chat indica `alt+v`.
- Um caractere que não aparece, num comando ou num arquivo que o agente pede para gravar, é mostrado pelo código
  (`<U+202E>`).
- O agente não consegue gravar uma chave mascarada por cima da verdadeira.
- `git push`, `git reset --hard`, `git clean`, `sudo` e publicar (um pacote, uma imagem de contêiner) perguntam todas as
  vezes, e também o que se parece com eles, como `git stash push`. `rm`, `dd`, `shutdown` e parecidos nem rodam.
- As ferramentas de arquivo ficam dentro do projeto, e nunca abrem as chaves, os seus hooks ou as suas instruções.
- Um agente que repete o mesmo passo é avisado para tentar outra coisa.
- A pergunta mostra o comando inteiro: um longo quebra a linha e rola.
- Uma pergunta do assistente aceita uma das opções ou uma resposta escrita por você (`tab`).

Elas leem o texto do comando, então um script que o agente escreva consegue contorná-las. Para um trabalho em que você
não confia, rode o chat num contêiner.

`alt+s` dá mais ferramentas ao assistente, de servidores [MCP](https://modelcontextprotocol.io): um comando que roda
no seu computador (`uvx mcp-server-git --repository {project}`, em que `{project}` é a pasta dele) ou um endereço.
Cada servidor fica desligado até você ligar para um projeto, e um repositório não consegue trazer um. Ele recebe só as
variáveis (`alt+v`) que você indicar no formulário, sem perguntar de novo: um comando, no ambiente; um endereço, como
token. O chat pergunta antes de cada ferramenta nova, menos em `full`, e mascara as chaves nas respostas. Os
sub-agentes não têm essas ferramentas.

`alt+i` abre as suas instruções no editor, e `alt+h` um arquivo Python com os
[hooks](https://pydantic.dev/docs/ai/core-concepts/hooks/) do Pydantic AI, os dois para todos os projetos ou para um.
Um hook roda antes ou depois de uma ferramenta do assistente e dos subagentes, e pode recusá-la:

```python
from pydantic_ai import ModelRetry


@hooks.on.before_tool_execute(tools=["run_command", "start_command", "run_with_secrets"])
async def no_push(ctx, *, call, tool_def, args):
    if "git push" in args["command"]:
        raise ModelRetry("I push the commits myself")
    return args
```

Esses arquivos ficam na pasta do próprio chat, então um repositório não consegue trazer hooks, e as ferramentas de
arquivo do agente não os abrem. Eles não podem ser links, como numa pasta de dotfiles: um comando poderia trocar o que
está do outro lado. O que um hook imprime aparece no painel de debug. Um arquivo com erro para o turno até você corrigir.

`f8` abre o painel de debug: cada pedido ao modelo, resposta e ferramenta do assistente e dos subagentes, com o tempo que
levou; um clique num passo mostra o texto completo, até 8.000 caracteres.

![Chat: o assistente trabalhando, com o plano, os arquivos que mudou e o painel de debug](assets/images/chat-agent.svg)

Pergunte ao assistente ou à Home sobre o próprio chat, como qual tecla troca o modo de permissão: a resposta é
procurada nos atalhos, comandos e settings que o chat tem e neste capítulo (em inglês), e ele diz quando não sabe. Isso
só lê: não muda nenhuma setting nem permissão.

![Chat: o logo de abertura, o menu / e o seletor /model](assets/images/chat-demo.gif)

[Imagem parada](assets/images/chat.svg)

**Jogos**, cada um num arquivo: modelo, teclas e timers, e um tabuleiro desenhado por um `Node` próprio.

- **Snake** (`uv run python examples/snake.py`): setas, WASD ou hjkl; acelera conforme come; `b` troca entre
  paredes e atravessar.
- **Merge** (`uv run python examples/merge.py`): deslize peças iguais para juntá-las num tabuleiro 4x4; `u`
  volta até 50 lances.
- **Blocks** (`uv run python examples/blocks.py`): peças caindo, com a sombra de onde caem, as três próximas
  peças, uma peça guardada e linhas que somem.

![Snake: a cobra vai atrás da comida](assets/images/snake-demo.gif)
![Merge: peças deslizam e se juntam em maiores](assets/images/merge-demo.gif)
![Blocks: peças movidas, giradas e soltas no poço](assets/images/blocks-demo.gif)

## O demo

`uv run tuitela` (ou `tuitela` depois de `pip install tuitela`) abre uma galeria com 64 páginas: cada widget e
suas opções, ao vivo, ao lado do código que o desenha. O campo de busca (`ctrl+p`) acha uma página ou um
comando, `ctrl+b` recolhe o menu para os ícones, `alt+↑` e `alt+↓` abrem a página anterior e a próxima,
`ctrl+t` troca o tema e `f12` salva um SVG da tela. A
[referência](docs/README.md#reference) (em inglês) traz cada página com uma animação dela em uso e o código de
exemplo.

| | |
|---|---|
| ![Texto e estilos](assets/images/demo-text.svg) | ![Layout](assets/images/demo-layout.svg) |
| ![Formulário](assets/images/demo-form.svg) | ![Tabela](assets/images/demo-table.svg) |
| ![Gráficos](assets/images/demo-charts.svg) | ![Desenho](assets/images/demo-graphics.svg) |
| ![Painel](assets/images/demo-dashboard.svg) | ![Um diálogo de confirmação sobre uma página](assets/images/demo-dialog.svg) |

## Situação

O tuitela é novo: versão 0.x, e a API ainda pode mudar. O que existe: o núcleo Elm, a ligação automática e o
foco, todos os widgets do catálogo, diálogos, workers, temas, mouse e seleção, apps inline, o driver de testes,
snapshots e os exemplos acima. O que falta ou tem limites:

- um app que lê o texto inteiro de um `Field` enorme a cada edição faz uma cópia por edição; só digitar não copia.

O [ROADMAP.md](ROADMAP.md) tem a lista completa.

## Como contribuir

Veja o [CONTRIBUTING.md](CONTRIBUTING.md) para preparar o ambiente, rodar as verificações e seguir as
convenções. Agentes de IA começam pelo [AGENTS.md](AGENTS.md).

## Licença

MIT. Veja [LICENSE](LICENSE).
