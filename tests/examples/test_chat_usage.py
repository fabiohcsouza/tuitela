"""The usage report of the chat: what each turn adds to it, how it is summed and how it shows."""

import json
import os
import time
from datetime import datetime

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent import usage
from chat.agent.prices import Limits, shared_out, turn_cost
from chat.agent.resume import Shelf
from chat.agent.store import NotSaved, save_session, session_path, state_dir
from chat.agent.stream import Done, Failed
from chat.agent.usage import BLOCK, LEDGER, Use, UsedNow, blocks, grouped, load_usage, look_now, rate, record, used_now
from chat.ui import closing
from chat.ui.state import Chat, Talk
from chat.ui.update import update
from chat.ui.usage import PERIODS, TABS, Usage, made
from chat.ui.view import view

from tuitela import App
from tuitela.testing import Tester

PRICE = Limits(100_000, 1e-6, 2e-6, 1e-7, 1.25e-6)
CHEAP = Limits(100_000, 1e-7, 2e-7)
NOON = datetime(2026, 12, 23, 12, 10).timestamp()  # a Wednesday
HOUR = 3600


def use(at=NOON, session="a", root="/p/api", model="x/big", tokens=(100, 10, 0, 0), cost=1.0, **more) -> Use:
    return Use(at, session, root, model, tokens, cost, **more)


def written(*uses: Use) -> None:
    state_dir().mkdir(parents=True, exist_ok=True)
    (state_dir() / LEDGER).write_text("".join(map(usage._line, uses)))


def chat(**fields) -> Chat:
    return Chat(**{"model": "x/big", "session": "now", "limits": {"x/big": PRICE, "x/small": CHEAP}, "busy": True,
                   "started": time.monotonic(), **fields})


def lines(shown: str, word: str) -> list[str]:
    return [line for line in shown.splitlines() if word in line]


# ---------------------------------------------------------------- what is written


def test_a_turn_is_shared_out_among_its_models_and_costs_the_same():
    tokens, apart = (1000, 100, 200, 50), (("x/small", (300, 20, 0, 0)), ("x/unknown", (100, 10, 0, 0)))
    known = {"x/big": PRICE, "x/small": CHEAP}
    big, small, unknown = shared_out("x/big", tokens, PRICE, apart, known)
    assert (big.model, big.tokens) == ("x/big", (600, 70, 200, 50))
    assert small.priced and small.cost == CHEAP.cost((300, 20, 0, 0))
    assert not unknown.priced and unknown.cost == PRICE.cost((100, 10, 0, 0))
    assert big.cost + small.cost + unknown.cost == pytest.approx(turn_cost(tokens, PRICE, apart, known))


@pytest.mark.parametrize("end", [Done(0, (), (1000, 100, 0, 0), apart=(("x/small", (300, 20, 0, 0)),)),
                                 Failed(0, "it broke", tokens=(1000, 100, 0, 0),
                                        apart=(("x/small", (300, 20, 0, 0)),))])
def test_a_turn_that_ends_or_fails_is_in_the_report(end):
    look_now()  # as when the chat opens
    t = Tester(App(chat(), update, view), (150, 40), cmds=True).send(end)
    found = load_usage().uses
    assert [(u.model, u.tokens, u.session) for u in found] == [
        ("x/big", (700, 80, 0, 0), "now"), ("x/small", (300, 20, 0, 0), "now")]
    assert sum(u.cost for u in found) == pytest.approx(t.model.cost)
    assert t.model.used.today == pytest.approx(t.model.cost)


def test_a_turn_of_another_conversation_counts_there():
    look_now()  # as when the chat opens
    there = Talk(number=2, run=7, session="other", busy=True, model="x/small", started=time.monotonic())
    Tester(App(chat(busy=False, others=(there,)), update, view), (150, 40), cmds=True).send(
        Done(7, (), (500, 50, 0, 0)))
    assert [(u.model, u.session) for u in load_usage().uses] == [("x/small", "other")]


def test_the_report_begins_with_the_conversations_already_saved():
    save_session("old", "x/big", [{"role": "user", "text": "fix the login"}], (),
                 usage={"tokens": [900, 90], "cost": 0.5}, root="/p/api")()
    save_session("home", "x/big", [], (), usage={"tokens": [10, 1], "cost": 0.0})()
    save_session("empty", "x/big", [], (), usage={"tokens": [0, 0]})()
    os.utime(session_path("old"), (NOON, NOON))
    record("now", "/p/api", shared_out("x/big", (100, 10), PRICE, (), {}))()
    loaded = load_usage()
    assert [(u.session, u.whole) for u in loaded.uses] == [("old", True), ("home", True), ("now", False)]
    assert loaded.uses[0].at == NOON and dict(loaded.titles)["old"] == "fix the login"
    save_session("old", "x/big", [], (), usage={"tokens": [5000, 90], "cost": 9.0})()
    assert load_usage().uses[0].cost == 0.5  # its later turns are lines of their own


@pytest.mark.parametrize("bad", ["", "{", "[]", "3", '{"at": 1}', json.dumps({
    "at": 1e40, "session": "", "root": "", "model": "", "tokens": [1, 1, 0, 0], "cost": 0, "priced": True,
    "whole": False}), "[" * 100_000, usage._line(use(cost=float("nan"))), usage._line(use(tokens=(10**400, 0, 0, 0))),
    usage._line(use())[:40], usage._line(use(at=253402300000.0))], ids=range(11))
def test_a_line_that_is_not_ours_is_left_out(bad):
    written(use())
    with (state_dir() / LEDGER).open("a") as f:
        f.write(bad + "\n" + usage._line(use(cost=2.0)))
    assert [u.cost for u in load_usage().uses] == [1.0, 2.0]


def test_a_line_cut_by_a_crash_does_not_take_the_next_one():
    written(use())
    with (state_dir() / LEDGER).open("a") as f:
        f.write(usage._line(use())[:40])
    record("now", "/a\u2028b", shared_out("x/big", (100, 10), PRICE, (), {}))()
    assert [u.root for u in load_usage().uses] == ["/p/api", "/a\u2028b"]


def test_a_use_of_the_future_is_not_the_open_block():
    now = usage.used_now((use(at=NOON), use(at=NOON + 9 * usage.BLOCK, cost=50.0)), NOON + 60)
    assert now.block == 1.0
    u = made(Usage((use(at=NOON), use(at=NOON + 9 * usage.BLOCK)), now=NOON + 60, tab=TABS.index("5-hour blocks")))
    assert "open until" in u.notes[0] and len(u.table.rows) == 1


def test_a_disk_that_refuses_is_told_once_until_it_works_again():
    (state_dir() / LEDGER).mkdir(parents=True)
    shares = shared_out("x/big", (100, 10), PRICE, (), {})
    first = record("now", "", shares)()
    assert isinstance(first, NotSaved) and "turn" in first.what
    assert record("now", "", shares)() is None
    (state_dir() / LEDGER).rmdir()
    assert isinstance(record("now", "", shares)(), UsedNow)


# ---------------------------------------------------------------- the sums


def test_input_is_what_the_cache_did_not_have():
    line = usage.line_of("all", [use(tokens=(1000, 50, 600, 100))])
    assert line.total[:4] == (300, 50, 100, 600) and line.total.tokens == 1050


def test_days_weeks_and_months_are_local():
    assert (usage.day(use()), usage.week(use()), usage.month(use())) == ("2026-12-23", "2026-12-21", "2026-12")
    found = grouped([use(), use(at=NOON + 24 * HOUR), use(model="x/small", cost=3.0)], usage.day)
    assert {line.name: line.total.cost for line in found} == {"2026-12-23": 4.0, "2026-12-24": 1.0}
    assert [one.name for one in found[0].models] == ["x/small", "x/big"]  # the most expensive first


def test_a_block_begins_at_the_hour_and_never_over_the_one_before():
    first, second = blocks([use(), use(at=NOON + 4 * HOUR), use(at=NOON + 5 * HOUR)])
    assert (first.start, first.end) == (NOON - 600, NOON - 600 + BLOCK) and len(first.uses) == 2
    assert second.start == first.end
    overlapped = blocks([use(), use(at=NOON), use(at=NOON + BLOCK - 600 + 60)])
    assert overlapped[1].start == overlapped[0].end
    assert blocks([use(whole=True)]) == []


def test_the_pace_of_a_block_goes_on_until_its_end():
    block = blocks([use(tokens=(900, 100, 0, 0), cost=1.0)])[0]
    pace = rate(block, NOON + HOUR)
    assert pace.per_minute == pytest.approx(1000 / 60) and pace.per_hour == pytest.approx(1.0)
    left = (block.end - NOON - HOUR) / HOUR
    assert pace.cost == pytest.approx(1 + left) and pace.tokens == round(1000 * (1 + left))
    assert rate(block, NOON).per_minute == 1000  # just begun: as one minute


def test_today_and_the_open_block():
    uses = [use(at=NOON - 24 * HOUR), use(whole=True), use(cost=0.25), use(at=NOON + 60, cost=0.5)]
    now = used_now(uses, NOON + HOUR)
    assert (now.day, now.today, now.block, now.until) == ("2026-12-23", 0.75, 0.75, NOON - 600 + BLOCK)
    assert used_now(uses, NOON + 6 * HOUR).until == 0


# ---------------------------------------------------------------- the window


def report(size=(150, 45)) -> Tester:
    now = time.time()
    written(use(at=now - 40 * 24 * HOUR, session="old", cost=5.0), use(at=now - 60, cost=1.0),
            use(at=now - 50, session="b", root="/p/web", model="x/small", cost=0.25, priced=False),
            use(at=now - 40, session="b", root="/p/web", cost=0.5))
    save_session("b", "x/big", [{"role": "user", "text": "the menu is slow"}], ())()
    t = Tester(App(Chat(model="x/big"), update, view), size, cmds=True)
    return t.type("/usage").press("enter")


def test_usage_opens_the_report_by_day_with_the_total():
    t = report()
    shown = t.screen()
    today = datetime.now().strftime("%Y-%m-%d")
    assert "$1.75" in lines(shown, today)[-1] and "small" in lines(shown, today)[-1]
    assert "$6.75" in lines(shown, "Total")[-1]
    assert "no price known for small" in shown
    t.press("esc")
    assert t.dialog is None


def test_the_arrows_go_through_the_reports():
    t = report()
    said = {}
    for name in TABS:
        assert TABS[t.dialog.tab] == name
        said[name] = t.screen()
        t.press("right")
    assert t.dialog.tab == 0
    assert "$0.75" in lines(said["Conversations"], "the menu is slow")[0]
    assert "$0.75" in lines(said["Projects"], "web")[0] and "$6.00" in lines(said["Projects"], "api")[0]
    assert "tokens/min" in said["5-hour blocks"] and "without use" in said["5-hour blocks"]
    assert t.press("left").dialog.tab == len(TABS) - 1


def test_the_period_and_the_models_of_each_row():
    t = report().press("p")
    assert PERIODS[t.dialog.period][0] == "today" and "$1.75" in lines(t.screen(), "Total")[-1]
    before = len(t.dialog.table)
    assert len(t.press("m").dialog.table) == before + 2
    assert "2 models" in t.screen()


def test_an_empty_report_and_a_narrow_terminal():
    t = Tester(App(Chat(model="x/big"), update, view), (60, 24), cmds=True).type("/usage").press("enter")
    assert "nothing used" in t.screen()
    for i, _ in enumerate(TABS):
        t.press(str(i + 1))
        assert t.dialog.tab == i and "esc close" in t.screen()


def test_the_table_of_a_long_history_is_made_once():
    u = made(Usage(tuple(use(at=NOON + i * HOUR) for i in range(500)), now=NOON))
    assert len(u.table) and u.set(period=0).table is u.table


def test_the_side_panel_tells_the_day_and_the_block():
    now = time.time()
    today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    t = Tester(App(Chat(model="x/big", used=UsedNow(today, 1.5, 0.75, now + HOUR)), update, view), (150, 45))
    assert "today $1.50" in t.screen() and "5 hours $0.75 until" in t.screen()
    t = Tester(App(Chat(model="x/big", used=UsedNow("2020-01-01", 1.5, 0.75, now - 1)), update, view), (150, 45))
    assert "today $" not in t.screen() and "5 hours" not in t.screen()


def test_a_conversation_the_disk_refused_says_so():
    t = Tester(App(chat(busy=False), update, view), (150, 45), cmds=True)
    session_path("now").parent.parent.mkdir(parents=True)
    session_path("now").parent.write_text("a file in the way")
    said = save_session("now", "x/big", [], ())()
    assert isinstance(said, NotSaved)
    assert "could not save this conversation" in t.send(said).model.entries[-1].text
    assert save_session("now", "x/big", [], ())() is None  # told once
    session_path("now").parent.unlink()
    save_session("now", "x/big", [], ())()
    assert json.loads(session_path("now").read_text())["id"] == "now"


@pytest.mark.parametrize("shelf", [None, Shelf()])
def test_a_save_that_fails_on_closing_is_told(shelf, monkeypatch, capsys):
    failed = NotSaved("20261226-090000", "this conversation", "No space left on device")
    monkeypatch.setattr(closing, "autosave", lambda m: lambda: failed)
    closing.keep_cut(Chat(busy=True, shelf=shelf))
    assert "this conversation was not saved (20261226-090000): No space left on device" in capsys.readouterr().err
