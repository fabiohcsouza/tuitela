"""/goals: the assistant goes on by itself through a list of goals, one turn after the other, until they are met, a
limit is reached, a turn fails or you press esc. A question or a permission makes it wait for you."""

from __future__ import annotations

from functools import partial

from tuitela import Form, FormItem, FormState, Modal, Model, Row, Text, Viewport, fx

from ..agent.bridge import GoalMet
from ..agent.config import MODES
from ..agent.goals import Work
from ..agent.mail import look_at_mail
from ..agent.prompts import goal_text
from .draft import cleaner
from .state import YOU_WROTE, Chat, Entry, Quest, counted
from .turns import begin

FORM_WIDTH = 72
MAX_TEXT = 4_000
TURNS, DOLLARS = 20, "1"  # what the form offers
MAX_TURNS = 500
KEYS = "tab next field · ctrl+s start · esc cancel"
NO_PRICE = "this model has no price here: leave the dollars empty, and the turns are the limit"
GO_ON = "Go on with the goal: {goal}"


class GoalsForm(Model):
    form: FormState
    priced: bool  # the price of the model is known


def turns_error(text: str) -> str | None:
    return None if text.isdecimal() and 1 <= int(text) <= MAX_TURNS else f"a number from 1 to {MAX_TURNS}"


def dollars_error(text: str) -> str | None:
    try:
        return None if float(text) > 0 else "more than zero, or empty for no limit"
    except ValueError:
        return "a number, such as 0.50"


def items(m: Chat) -> tuple[FormItem, ...]:
    left = m.quest.left if m.quest else ()
    return (
        FormItem("goals", "Goals, one per line", "textarea", required=True, value="\n".join(left), max_length=MAX_TEXT,
                 placeholder="the tests of tests/api pass", hint="the assistant takes them in this order"),
        FormItem("turns", "Turns at most", required=True, value=str(TURNS), allowed=r"\d", validate=turns_error),
        FormItem("dollars", "Dollars at most", value=DOLLARS if m.known.priced else "", allowed=r"[\d.]",
                 validate=dollars_error, hint="empty: no limit but the turns"),
        FormItem("mode", "Permissions", "choice", options=tuple(dict(MODES)), value=m.mode,
                 hint="read-only asks before each write and command, and waits for you"),
    )


def form_view(c: GoalsForm):
    with Modal(title="Goals", subtitle=KEYS, width=FORM_WIDTH):
        yield Viewport(Form(c.form, on_submit=submitted), grow=1)


def submitted(c: GoalsForm, values: dict):
    if values["dollars"].strip() and not c.priced:
        return c, fx.toast(NO_PRICE, "error")
    return c, fx.pop(values)


def cmd_goals(m: Chat, _arg: str = ""):
    """/goals: what to do, and how far it may go alone."""
    if why := m.lack(m.model):
        return m.add(Entry("error", why))
    form = GoalsForm(FormState(items(m), submit="Start"), m.known.priced)
    return m, [fx.push(form, form_view, on_close=start, modal=True), fx.focus("form")]


def start(m: Chat, values: dict | None = None):
    if not values or not m.idle:
        return m
    goals = tuple(line.strip() for line in cleaner()(values["goals"]).splitlines() if line.strip())
    dollars = values["dollars"].strip()
    m = m.add(Entry("user", "\n".join(goals)))
    return next_turn(m.set(**YOU_WROTE, scroll=0, quest=Quest(
        goals=goals, turns=int(values["turns"]), dollars=float(dollars) if dollars else None, cost_before=m.cost,
        mode=values["mode"])))


def next_turn(m: Chat):
    q = m.quest.set(used=m.quest.used + 1)
    goal = q.left[0]
    left = None if q.dollars is None else q.dollars - q.spent(m.cost)
    try:
        work = Work(goal_text(goal), left, m.known, m.limits)
    except (OSError, ValueError) as e:  # your text of /goals cannot be used: nothing runs with another
        return ended(m, str(e))
    m, answer = begin(m.set(quest=q), GO_ON.format(goal=goal), work=work)
    return m.add(Entry("info", f"turn {q.used} of {q.turns} · goal {q.met + 1} of {len(q.goals)}: {goal}")), answer


def after_turn(m: Chat):
    """What comes after a turn that ended well: the next one, or the end. None when no goals are going."""
    q = m.quest
    if q is None or not q.going:
        return None
    if not q.left:
        return ended(m, "all goals are met")
    if why := m.lack(m.model):  # removed with alt+c meanwhile, or another took its place
        return ended(m, why)
    if q.used >= q.turns:
        return ended(m, f"{counted(q.turns, 'turn')} used")
    if q.dollars is not None and q.spent(m.cost) >= q.dollars:
        return ended(m, f"${q.dollars:.2f} spent")
    return next_turn(m)


def ended(m: Chat, why: str) -> Chat:
    """The goals left wait in the form of /goals."""
    q = m.quest
    if q is None or not q.going:
        return m
    left = f", {counted(len(q.left), 'goal')} left: /goals goes on" if q.left else ""
    return m.set(quest=q.set(going=False)).add(Entry("info", f"goals stopped: {why}{left}" if left else why))


def stop_goals(m: Chat):
    """Their turn stops too. The messages of other chats were waiting for this."""
    if m.busy and m.token is not None:
        m.token.cancel()  # side effect on purpose: stops the stream in progress
    return ended(m, "you stopped them"), look_at_mail(m.number, m.mail)


def goal_met(m: Chat, msg: GoalMet) -> Chat:
    """One per turn: the agent was told only the first of those left."""
    q = m.quest
    if q is None or not q.going or q.met_in == q.used:
        return m
    return m.add(Entry("info", f"goal met: {q.left[0]}\n\n{msg.report}")).set(quest=q.set(met=q.met + 1, met_in=q.used))


def goal_row(q: Quest, i: int):
    icon, color = ("✓", "$success") if i < q.met else ("▸", "$secondary") if i == q.met and q.going else ("○", "$muted")
    return Row(Text(f"{icon} ", style=color), Text(q.goals[i], style="$fg" if i == q.met else "$muted", grow=1))


def limits(m: Chat) -> Text:
    q = m.quest
    money = "" if q.dollars is None else f" · ${q.spent(m.cost):.2f} of ${q.dollars:.2f}"
    return Text(f"turn {q.used} of {q.turns}{money}", style="$muted")


def goal_rows(m: Chat) -> tuple:
    return (*map(partial(goal_row, m.quest), range(len(m.quest.goals))), limits(m))
