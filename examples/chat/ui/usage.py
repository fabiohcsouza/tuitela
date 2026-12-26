"""/usage: what the chat used, by day, week, month, conversation, project, model and block of five hours, with the pace
of the block that is open. The charge of each turn, too: what it adds to its conversation and to the reports."""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from tuitela import Clickable, Help, Modal, Model, Row, Table, TableState, Tabs, Text, Update, fx, set_at

from ..agent.prices import Apart, Limits, shared_out
from ..agent.store import NotSaved
from ..agent.usage import (
    Block,
    Line,
    Total,
    UsageLoaded,
    Use,
    UsedNow,
    blocks,
    by_cost,
    day,
    grouped,
    line_of,
    load_usage,
    model,
    month,
    rate,
    record,
    total,
    week,
)
from .crew import short_model
from .state import Chat, Entry, compact, counted, lasted

WIDTH = 112
MIN_ROWS, ROWS = 6, 20  # of the table, with its header and its total
HOUR = 3600
TABS = ("Days", "Weeks", "Months", "Conversations", "Projects", "Models", "5-hour blocks")
BY_TIME = {"Days": day, "Weeks": week, "Months": month}
FIRST_COLUMN = ("Day", "Week of", "Month", "Conversation", "Project", "Model", "Block")
NUMBERS = ("Cost", "Total", "Input", "Output", "Cache write", "Cache read")  # the first ones fit in any terminal
ALIGN = ("left", *("right" for _ in NUMBERS), "left")
PERIODS = (("all time", 0), ("today", 1), ("7 days", 7), ("30 days", 30))  # days, with today
KEYS = ((f"1-{len(TABS)} or ←/→", "report"), ("p", "period"), ("m", "each model"), ("↑/↓", "move"), ("esc", "close"))


class Usage(Model):
    uses: tuple[Use, ...]
    titles: tuple[tuple[str, str], ...] = ()
    now: float = 0.0
    tab: int = 0
    period: int = 0
    split: bool = False  # a row for each model
    table: TableState = TableState()  # made when one of the above changes
    whole: Total = Total()
    notes: tuple[str, ...] = ()


update = Update()


# ---------------------------------------------------------------- the rows


def money(total: Total) -> str:
    return f"${total.cost:,.2f}"


def cells(name: str, models: str, t: Total) -> tuple[str, ...]:
    return (name, money(t), *map(compact, (t.tokens, t.given, t.answered, t.written, t.read)), models)


def rows_of(line: Line, *, split: bool) -> list[tuple[str, ...]]:
    several = len(line.models) > 1
    names = ", ".join(short_model(one.name) for one in line.models)
    first = cells(line.name, names, line.total)
    if not (split and several):
        return [first]
    return [cells(line.name, counted(len(line.models), "model"), line.total),
            *(cells("", short_model(one.name), one.total) for one in line.models)]


def since(u: Usage) -> float:
    days = PERIODS[u.period][1]
    if not days:
        return 0.0
    midnight = datetime.fromtimestamp(u.now).replace(hour=0, minute=0, second=0, microsecond=0)
    return (midnight - timedelta(days=days - 1)).timestamp()


def lines(u: Usage, uses: Sequence[Use]) -> list[Line]:
    """The latest first; what is not a time, the most expensive first."""
    tab = TABS[u.tab]
    if tab in BY_TIME:
        return sorted(grouped(uses, BY_TIME[tab]), reverse=True)
    if tab == "Models":
        return sorted((one._replace(models=()) for one in grouped(uses, model)), key=by_cost, reverse=True)
    names = dict(u.titles) if tab == "Conversations" else {}
    found = grouped(uses, session if tab == "Conversations" else root)
    return sorted((one._replace(name=names.get(one.name) or Path(one.name).name or "(no project)") for one in found),
                  key=by_cost, reverse=True)


def session(use: Use) -> str:
    return use.session


def root(use: Use) -> str:
    return use.root


def clock(at: float) -> str:
    return datetime.fromtimestamp(at).strftime("%H:%M")


def block_rows(u: Usage, found: Sequence[Block]) -> Iterable[tuple[str, ...]]:
    """The latest first, with the time nobody used it between two of them."""
    after = None
    for block in reversed(found):
        idle = after.start - block.end if after else 0
        if idle >= HOUR:
            yield (f"  {lasted(idle)} without use", *("" for _ in ALIGN[1:]))
        when = datetime.fromtimestamp(block.start).strftime("%Y-%m-%d %H:%M")
        yield from rows_of(line_of(f"{when} – {clock(block.end)}", block.uses), split=u.split)
        after = block


def pace(u: Usage, found: Sequence[Block]) -> tuple[str, ...]:
    """What the open block does, and where it gets."""
    if not found or found[-1].end <= u.now:
        return ("no block is open: the next message begins one",)
    now, goes = found[-1], rate(found[-1], u.now)
    said = [(f"open until {clock(now.end)} ({lasted(now.end - u.now)} left): {compact(round(goes.per_minute))} "
            f"tokens/min, ${goes.per_hour:,.2f}/hour"),
            f"at this pace it ends with {compact(goes.tokens)} tokens and ${goes.cost:,.2f}"]
    if most := max((block.total.tokens for block in found[:-1]), default=0):
        said.append(f"now at {now.total.tokens / most:.0%} of your biggest block ({compact(most)} tokens)")
    return tuple(said)


def notes(uses: Sequence[Use]) -> tuple[str, ...]:
    said = []
    if unknown := sorted({short_model(use.model) or "unknown" for use in uses if not use.priced}):
        said.append(f"no price known for {', '.join(unknown)}")
    if any(use.whole for use in uses):
        said.append("conversations from before this report count whole, on the day they were last saved")
    return tuple(said)


def made(u: Usage) -> Usage:
    """With the table of the report, the period and the detail it has now."""
    start = since(u)
    uses = tuple(use for use in u.uses if use.at >= start)
    if TABS[u.tab] == "5-hour blocks":
        every = blocks(u.uses, u.now)
        shown = [block for block in every if block.start >= start]
        rows, below = tuple(block_rows(u, shown)), pace(u, every)
        uses = tuple(use for block in shown for use in block.uses)
    else:
        rows, below = tuple(row for line in lines(u, uses) for row in rows_of(line, split=u.split)), ()
    columns = (FIRST_COLUMN[u.tab], *NUMBERS, "Models")
    return u.set(table=TableState(columns, rows), whole=total(uses), notes=(*below, *notes(uses)))


# ---------------------------------------------------------------- the window


def to_tab(u: Usage, i: int) -> Usage:
    return made(u.set(tab=i % len(TABS)))


@update.key("left")
def previous(u: Usage) -> Usage:
    return to_tab(u, u.tab - 1)


@update.key("right")
def following(u: Usage) -> Usage:
    return to_tab(u, u.tab + 1)


@update.key(*map(str, range(1, len(TABS) + 1)))
def numbered(u: Usage, key) -> Usage:
    """The table takes the arrows when it does not fit in the terminal."""
    return to_tab(u, int(key.name) - 1)


@update.key("p")
def next_period(u: Usage) -> Usage:
    return made(u.set(period=(u.period + 1) % len(PERIODS)))


@update.key("m")
def switch_split(u: Usage) -> Usage:
    return made(u.set(split=not u.split))


def view(u: Usage):
    period = PERIODS[u.period][0]
    with Modal(title="Usage", width=WIDTH):
        yield Row(Tabs(TABS, u.tab, on_change=to_tab, look="pill", focusable=False, grow=1),
                  Clickable(Text(f" {period} ▾", style="$primary", wrap=False), on_click=next_period, key="period",
                            tip="another period (p)"))
        yield Text("")
        yield Table(u.table, align=ALIGN, grow=1, min_height=MIN_ROWS, max_height=ROWS,
                    empty="nothing used in this period", footer=cells("Total", "", u.whole))
        yield Text("")
        for note in u.notes:
            yield Text(note, style="$muted")
        yield Help(KEYS)


def cmd_usage(m: Chat, _arg: str = ""):
    return m, load_usage


def usage_loaded(m: Chat, msg: UsageLoaded):
    if msg.error:
        return m.add(Entry("error", f"could not read what was used: {msg.error}"))
    return m, fx.push(made(Usage(msg.uses, msg.titles, time.time())), view, update, modal=True)


# ---------------------------------------------------------------- what a turn adds


def charge(m: Chat, name: str, tokens: tuple[int, ...], apart: Apart = ()):
    """(model, cmd): the conversation pays for the tokens of the model `name`, and they go to the reports."""
    shares = shared_out(name, tokens, m.limits.get(name, Limits()), apart, m.limits)
    m = m.set(cost=m.cost + sum(share.cost for share in shares))
    return m, record(m.session, str(m.root), shares) if m.session and shares else None


def used(m: Chat, msg: UsedNow) -> Chat:
    return m.set(used=msg)


def not_saved(m: Chat, msg: NotSaved) -> Chat:
    """In the conversation it is about: what is on the screen can be lost."""
    said = Entry("error", f"could not save {msg.what} on the disk: {msg.error}. It is tried again at each answer")
    others = [talk.session for talk in m.others]
    if msg.session == m.session or msg.session not in others:
        return m.add(said)
    i = others.index(msg.session)
    return m.set(others=set_at(m.others, i, m.others[i].add(said)))
