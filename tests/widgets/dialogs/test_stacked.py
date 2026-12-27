"""A dialog that opens over another, from a message that the screen under them takes."""

from functools import partial

import pytest

from tuitela import App, Model, Text, Update, fx
from tuitela.testing import Tester


class Asked:
    def __init__(self, n: int) -> None:
        self.n = n


class Answers(Model):
    given: tuple[tuple[int, str], ...] = ()


update = Update()


def answered(m: Answers, option: str, *, n: int) -> Answers:
    return m.set(given=(*m.given, (n, option)))


@update.on(Asked)
def ask(m: Answers, msg: Asked):
    return m, fx.choose(f"question {msg.n}", ("yes", "no"), on_pick=partial(answered, n=msg.n))


@update.key("c")
def sure(m: Answers):
    return m, fx.confirm("sure?")


def view(_m: Answers) -> Text:
    return Text("under")


@pytest.fixture
def t() -> Tester:
    return Tester(App(Answers(), update, view), (60, 30))


def test_the_answer_goes_to_the_question_on_the_screen(t):
    t.send(Asked(1)).send(Asked(2))
    assert "question 2" in t.screen()
    t.press("1")
    assert t.model.given == ((2, "yes"),) and "question 1" in t.screen()
    t.press("2")
    assert t.model.given == ((2, "yes"), (1, "no")) and t.dialog is None


def test_one_opens_over_a_dialog_of_another_kind(t):
    t.press("c").send(Asked(1))
    assert "question 1" in t.screen()
    t.press("1")
    assert t.model.given == ((1, "yes"),) and "sure?" in t.screen()
