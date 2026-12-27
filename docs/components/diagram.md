---
description: Flow charts, graphs and sequence diagrams.
---

# Diagrams

```python preview size=60x12
from tuitela import App, Diagram, Model

SOURCE = """
flow right
  A[Start] --> B{Valid?}
  B -->|yes| C(Save)
  B -->|no| D((Stop))
"""


def view(m: Model):
    yield Diagram(SOURCE)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

`Diagram` reads a short text. `Sequence` builds a sequence diagram in code, and `SequenceView` draws it.

```python
from tuitela import Diagram, Sequence, SequenceView

Diagram("flow down\n  A[one] --> B[two]")
SequenceView(Sequence().message("Client", "API", "GET /users").reply("API", "Client", "200"))
```

A mistake in the text is shown in red in its place; it does not raise.

## Examples

### Calls between parties

```python preview size=60x14
from tuitela import App, Model, Sequence, SequenceView

CALLS = (
    Sequence(("Client", "API", "Database"))
    .message("Client", "API", "GET /users")
    .message("API", "Database", "select")
    .reply("Database", "API", "3 rows")
    .reply("API", "Client", "200 OK")
)


def view(m: Model):
    yield SequenceView(CALLS)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Pick a node

With `on_pick`, a click or ++left++, ++right++ and ++enter++ choose a node.

```python preview press=right,enter size=60x8
from tuitela import App, Diagram, Model, Text

SOURCE = "flow right\n  build[Build] --> test[Test] --> ship[Ship]"


class Pipeline(Model):
    step: str | None = None


def show(m: Pipeline, node: str) -> Pipeline:
    return m.set(step=node)


def view(m: Pipeline):
    yield Diagram(SOURCE, selected=m.step, on_pick=show)
    yield Text(f"selected: {m.step}", style="$muted")


app = App(Pipeline(), view)

if __name__ == "__main__":
    app.run()
```

### A graph from data

`Graph` holds nodes and edges; `GraphView` draws them.

```python preview size=60x16
from tuitela import App, Graph, GraphEdge, GraphNode, GraphView, Model

GRAPH = Graph(
    (GraphNode("web", "web"), GraphNode("api", "api"), GraphNode("db", "database")),
    (GraphEdge("web", "api"), GraphEdge("api", "db")),
)


def view(m: Model):
    yield GraphView(GRAPH)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

With `on_pick`: ++left++, ++right++ and ++enter++. A large diagram does not scroll by itself: put it in a
[Viewport](viewport.md).

## API

### Diagram

<!-- api: Diagram -->

### SequenceView

<!-- api: SequenceView -->

### GraphView

<!-- api: GraphView -->
