---
description: Nested items that open and close.
---

# Tree

```python preview press=enter
from tuitela import App, Model, Tree, TreeNode

ROOTS = (
    TreeNode("src", (TreeNode("app.py"), TreeNode("views.py"))),
    TreeNode("tests", (TreeNode("test_app.py"),)),
    TreeNode("README.md"),
)


def view(m: Model):
    yield Tree(ROOTS, height=6)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A `TreeNode` has a label and children. A node without children is a leaf.

```python
from tuitela import Tree, TreeNode

Tree((TreeNode("docs", (TreeNode("index.md"),)),))
```

## Examples

### Pick a leaf

`on_pick` gets the node. Put your own value in `data`.

```python preview press=enter,down,enter
from tuitela import App, Model, Text, Tree, TreeNode

MENU = (TreeNode("Drinks", (TreeNode("coffee", data=2.5), TreeNode("tea", data=2.0))),)


class Order(Model):
    total: float = 0


def add(m: Order, node: TreeNode) -> Order:
    return m.set(total=m.total + node.data)


def view(m: Order):
    yield Tree(MENU, on_pick=add, height=4)
    yield Text(f"total {m.total:.2f}")


app = App(Order(), view)

if __name__ == "__main__":
    app.run()
```

### Data from JSON

`json_tree` builds the nodes from parsed JSON.

```python preview press=enter,down,down,enter
from tuitela import App, Model, Tree, json_tree

DATA = {"users": [{"name": "Ada", "admin": True}, {"name": "Grace", "admin": False}]}


def view(m: Model):
    yield Tree(json_tree(DATA), height=8)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Files

`file_roots(path)` lists a folder and reads each sub-folder only when it opens. The node's `data` is a `Path`.

```python
from tuitela import Tree, file_roots

Tree(file_roots("."))
```

![The files page of the demo, opening folders of a tree](../../assets/images/pages/data-files.gif)

## State and callbacks

Keep a `TreeState` in the model to know the marked node (`current`) or to change the roots (`with_roots`).

- `on_pick(model, node)`: a leaf was chosen.
- `on_toggle(model, node)`: a folder opened or closed.
- `on_move(model, node)`: the mark moved.

## Keys

| Key                  | What it does                       |
|----------------------|------------------------------------|
| ++up++, ++down++     | Move the mark                      |
| ++right++, ++left++  | Open a folder, close it            |
| ++enter++, ++space++ | Open or close, or pick a leaf      |

## API

<!-- api: Tree -->

<!-- api: TreeNode -->
