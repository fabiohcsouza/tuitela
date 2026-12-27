---
description: A table that filters as you type and shows the chosen row.
---

# A table with search

This tutorial builds a table of people with a search field. Paste the blocks one after another into `people.py`.

## 1. The data and the table

Rows are tuples. The table takes them and names the columns.

```python
from tuitela import App, Field, Footer, Input, Model, Panel, Table, Text

PEOPLE = (
    ("Ada Lovelace", "London", "analyst"),
    ("Grace Hopper", "New York", "admiral"),
    ("Linus Torvalds", "Portland", "maintainer"),
    ("Barbara Liskov", "Boston", "professor"),
    ("Margaret Hamilton", "Boston", "engineer"),
)
COLUMNS = ("name", "city", "role")


class Directory(Model):
    query: Field = Field()
    chosen: tuple[str, ...] = ()


def view(m: Directory):
    with Panel(title="People", grow=1):
        yield Table(PEOPLE, columns=COLUMNS, grow=1)
    yield Footer()
```

Click a column header to sort by it.

## 2. Search

What matches is worked out from the query. Do not store it: make it a `@property`, so it can never be stale.

```python
class Directory(Model):
    query: Field = Field()
    chosen: tuple[str, ...] = ()

    @property
    def found(self) -> tuple[tuple[str, ...], ...]:
        wanted = self.query.value.lower()
        return tuple(row for row in PEOPLE if wanted in " ".join(row).lower())


def view(m: Directory):
    yield Input(m.query, placeholder="search", look="box", label="Search")
    with Panel(title=f"People ({len(m.found)})", grow=1):
        yield Table(m.found, columns=COLUMNS, empty="nobody matches", grow=1)
    yield Footer()
```

## 3. Pick a row

`on_pick` gets the row chosen with ++enter++ or a click. The view shows it.

```python
def pick(m: Directory, row: tuple[str, ...]) -> Directory:
    return m.set(chosen=row)


def view(m: Directory):
    yield Input(m.query, placeholder="search", look="box", label="Search")
    with Panel(title=f"People ({len(m.found)})", grow=1):
        yield Table(m.found, columns=COLUMNS, on_pick=pick, empty="nobody matches", grow=1)
    if m.chosen:
        name, city, role = m.chosen
        yield Text(f"{name} is a {role} in {city}.")
    yield Footer()
```

The last step makes the app.

```python preview press=b,o,s,tab,enter size=60x14
app = App(Directory(), view)

if __name__ == "__main__":
    app.run()
```

## Test it

```python
from tuitela.testing import Tester


def test_the_search_filters_and_a_row_is_picked():
    t = Tester(App(Directory(), view), (60, 16))
    t.type("boston")
    assert len(t.model.found) == 2
    t.press("tab", "enter")
    assert t.model.chosen[0] == "Barbara Liskov"
```

## Next

- [Table](../components/table.md): editing cells, cells with color, a footer row.
- [Finder](../components/finder.md): a search that ranks matches.
