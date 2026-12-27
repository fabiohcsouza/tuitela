---
description: Rows and columns with a header, a marked row and sorting.
---

# Table

```python preview
from tuitela import App, Model, Table

ROWS = (("Ada", "London", 36), ("Grace", "New York", 45), ("Linus", "Helsinki", 28))


def view(m: Model):
    yield Table(ROWS, columns=("name", "city", "age"), zebra=True)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A row is a sequence with one value per column. `columns` names them.

```python
from tuitela import Table

Table((("Ada", 36), ("Grace", 45)), columns=("name", "age"))
```

## Examples

### Pick a row

`on_pick` gets the row that was chosen with ++enter++, ++space++ or a click.

```python preview press=down,enter
from tuitela import App, Model, Table, Text

ROWS = (("Ada", "London"), ("Grace", "New York"), ("Linus", "Helsinki"))


class People(Model):
    chosen: str = "nobody"


def pick(m: People, row) -> People:
    return m.set(chosen=row[0])


def view(m: People):
    yield Table(ROWS, columns=("name", "city"), on_pick=pick)
    yield Text(f"chosen: {m.chosen}", style="$muted")


app = App(People(), view)

if __name__ == "__main__":
    app.run()
```

### Alignment and a footer

`align` sets each column. `footer` is a row under the others.

```python preview
from tuitela import App, Model, Table

ROWS = (("apples", 3, "1.50"), ("pears", 12, "8.40"), ("figs", 1, "0.60"))


def view(m: Model):
    yield Table(ROWS, columns=("item", "count", "price"), align=("left", "right", "right"),
                footer=("total", "16", "10.50"), widths=(10, 6, 8))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Cells with color

A cell can be a node, such as a `Text` with a badge or a `Progress`.

```python preview
from tuitela import App, Model, Progress, Table, Text

ROWS = (
    ("api", Text("up", badge="success"), Progress(0.82)),
    ("worker", Text("slow", badge="warning"), Progress(0.47)),
    ("mail", Text("down", badge="error"), Progress(0.0)),
)


def view(m: Model):
    yield Table(ROWS, columns=("service", "state", "load"), widths=(8, 6, 20))


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

### Edit cells

With `editable=True`, ++left++ and ++right++ mark a column and ++enter++ opens a field over the cell. The rows are in a
`TableState`, so the change stays in your model.

```python preview press=right,enter
from tuitela import App, Model, Table, TableState


class Stock(Model):
    table: TableState = TableState(columns=("item", "count"), rows=(("apples", "3"), ("pears", "12")))


def view(m: Stock):
    yield Table(m.table, editable=True, cursor="cell")


app = App(Stock(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

Give plain rows and the App keeps the marked row and the sort order. Put a `TableState` in your model when you need to
read or change them:

| In the state  | What it is                           |
|---------------|--------------------------------------|
| `current`     | The marked row                       |
| `row`         | Its position in the rows you gave    |
| `sort`        | `(column, descending)`, or `None`    |
| `with_rows()` | A copy with other rows               |

`columns` can be given to the state or to the `Table`.

- `on_pick(model, row)`: a row was chosen.
- `on_sort(model, (column, descending))`: a header was clicked.
- `on_edit(model, (row, column, text))`: a cell was saved.

A table scrolls by itself and draws only the rows on screen. Do not put it in a `Viewport`.

## Keys

| Key                              | What it does                                    |
|----------------------------------|-------------------------------------------------|
| ++up++, ++down++ or ++k++, ++j++ | Move the marked row                             |
| ++page-up++, ++page-down++       | Move a screen at a time                         |
| ++home++, ++end++                | Go to the first or the last row                 |
| ++left++, ++right++              | Move the column (cell and column cursor, edit)  |
| ++enter++, ++space++             | Pick the row, or edit the cell                  |
| ++escape++                       | Cancel an edit                                  |

A click on a header sorts by that column. A second click reverses the order.

## API

<!-- api: Table -->

The table takes the layout arguments of every widget, such as `grow` and `height`.
