---
description: A month to pick a date from.
---

# Calendar

```python preview
from datetime import date

from tuitela import App, Calendar, CalendarState, Model


class Plan(Model):
    day: CalendarState = CalendarState(date(2026, 3, 14))


def view(m: Plan):
    yield Calendar(m.day)


app = App(Plan(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

A `CalendarState` holds the marked day. `on_pick` gets a `datetime.date`.

```python
from datetime import date

from tuitela import Calendar, CalendarState

Calendar(CalendarState(date(2026, 3, 14)))
```

## Examples

### Pick a day

```python preview press=right,enter
from datetime import date

from tuitela import App, Calendar, CalendarState, Model, Text


class Plan(Model):
    day: CalendarState = CalendarState(date(2026, 3, 14))
    due: str = ""


def set_due(m: Plan, day: date) -> Plan:
    return m.set(due=day.isoformat())


def view(m: Plan):
    yield Calendar(m.day, on_pick=set_due)
    yield Text(f"due {m.due}")


app = App(Plan(), view)

if __name__ == "__main__":
    app.run()
```

### A month to read

With a year and a month it only draws. `selected` marks a day.

```python preview
from tuitela import App, Calendar, Model


def view(m: Model):
    yield Calendar(2026, 12, selected=24)


app = App(Model(), view)

if __name__ == "__main__":
    app.run()
```

## Keys

| Key                              | What it does        |
|----------------------------------|---------------------|
| ++left++, ++right++              | One day             |
| ++up++, ++down++                 | One week            |
| ++page-up++, ++page-down++       | One month           |
| ++brace-left++, ++brace-right++  | One year            |
| ++t++                            | Today               |
| ++enter++, ++space++             | Pick the day        |

The arrows at the top can be clicked. For a date in a dialog, see [Dialogs](dialogs.md).

## API

<!-- api: Calendar -->
