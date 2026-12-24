"""/loop: a prompt that runs now and again, every so often or when the assistant thinks it is time, until the assistant
ends it, a limit is reached, a turn fails or you stop it. Between two runs you can write in the conversation."""

from __future__ import annotations

import time

from tuitela import Clickable, Text, fx

from ..agent.bridge import LoopSaid
from ..agent.goals import Work
from ..agent.guardrails import masked
from ..agent.loop import span, split_prompt, told
from ..agent.mail import look_at_mail
from .chats import switch
from .mentions import attach_files
from .state import Chat, Entry, Loop, counted
from .turns import begin

LOOK = 1.0  # seconds between two looks at the clock
TURNS, DOLLARS = 50, 1.0  # a loop at most
STOP = "stop"
USAGE = ("/loop [interval] prompt runs the prompt now and then again: /loop 5m look at the tests, /loop look at the "
         "tests every 5 minutes. Without an interval the assistant chooses when. /loop stop ends it")

FIRST = "What to run again and again, with how often if you want: 5m look at the tests"


def cmd_loop(m: Chat, arg: str = ""):
    """/loop 5m prompt, /loop prompt, /loop stop; alone it says how it is going."""
    if arg.lower() == STOP:
        return stop_loop(m) if m.loop else m.add(Entry("info", "no loop is going"))
    if not arg:
        return (m.add(Entry("info", f"{m.loop.prompt}\n\n{how_far(m.loop)}")) if m.loop
                else (m, fx.prompt(FIRST, title="Loop", on_submit=cmd_loop)))
    every, prompt = split_prompt(masked(arg))
    if not prompt:
        return m.add(Entry("info", USAGE))
    if prompt.startswith("/"):
        return m.add(Entry("error", "a loop runs a prompt, not a / command"))
    if not m.ready:
        return m.add(Entry("error", "choose a provider first: alt+c"))
    if m.loop and m.loop.running:
        return m, fx.toast("a turn of the loop is going: stop it first with /loop stop", "warning")
    m = ended(m, "another one takes its place")
    dollars = DOLLARS if m.known.priced else None
    money = "" if dollars is None else f" or ${dollars:.2f}"
    pace = f"every {span(every)}" if every else "when the assistant thinks it is time"
    m = m.add(Entry("info", f"loop: {pace}, for {TURNS} turns{money} at most. /loop stop ends it"))
    return look_at_loops(m.set(loop=Loop(prompt=prompt, every=every, dollars=dollars), scroll=0, woken=0))


def look_at_loops(m: Chat):
    """Every second while there is a loop: starts those whose time has come, also in the conversations out of sight."""
    now, answers = time.monotonic(), []
    for talk in m.talks:
        if talk.loop is not None and talk.idle and talk.loop.due <= now:
            there, answer = run(switch(m, talk.number))
            m = switch(there, m.number)
            answers.append(answer)
    return (m, answers) if answers else m


def run(m: Chat):
    if not m.ready:  # removed with alt+c meanwhile
        return ended(m, "the model has no provider now"), None
    if m.loop.dollars is not None and not m.known.priced:
        return ended(m, "the model has no price here now, so its limit of money cannot hold"), None
    p = m.loop.set(used=m.loop.used + 1, running=True, wait=None, why="", cost_before=m.cost)
    full, read = attach_files(m.root, p.prompt)
    left = None if p.dollars is None else p.dollars - p.spent
    m, answer = begin(m.set(loop=p), full, work=Work(told(p.every), left, m.known, m.limits, loop=p.every))
    m = m.add(Entry("info", f"loop · turn {p.used} of {TURNS}")).add(Entry("user", p.prompt))
    for name, lines in read:
        m = m.add(Entry("read", name, counted(lines, "line")))
    return m, answer


def loop_said(m: Chat, msg: LoopSaid) -> Chat:
    """When the assistant wants to go again, or that it does not (`wait` None)."""
    if m.loop is None or not m.loop.running:
        return m
    return m.set(loop=m.loop.set(wait=msg.wait, why=msg.reason, over=msg.wait is None))


def after_run(m: Chat) -> Chat:
    """A turn ended well. If it was of the loop, says when the next one is, or why there is none."""
    p = m.loop
    if p is None or not p.running:
        return m
    p = p.set(running=False, spent=p.spent + m.cost - p.cost_before)
    m = m.set(loop=p)
    if p.over or not (p.every or p.wait):
        return ended(m, p.why or "the assistant has no more to do")
    if p.used >= TURNS:
        return ended(m, f"{counted(TURNS, 'turn')} used")
    if p.dollars is not None and p.spent >= p.dollars:
        return ended(m, f"${p.dollars:.2f} spent")
    wait = p.wait or p.every - (time.monotonic() - m.started) % p.every  # a time that passed during the turn is skipped
    p = p.set(due=time.monotonic() + wait, at=time.strftime("%H:%M", time.localtime(time.time() + wait)))
    return m.set(loop=p).add(Entry("info", f"loop · again at {p.at}{': ' + p.why if p.why else ''}"))


def ended(m: Chat, why: str) -> Chat:
    return m if m.loop is None else m.set(loop=None).add(Entry("info", f"loop ended: {why}"))


def run_stopped(m: Chat, why: str) -> Chat:
    """The turn failed or you pressed esc: if it was yours, the loop goes on."""
    return ended(m, why) if m.loop is not None and m.loop.running else m


def how_far(p: Loop) -> str:
    money = "" if p.dollars is None else f" · ${p.spent:.2f} of ${p.dollars:.2f}"
    return f"{'running' if p.running or not p.at else f'again at {p.at}'} · turn {p.used} of {TURNS}{money}"


def stop_loop(m: Chat):
    """The turn of the loop stops too. The messages of other chats were waiting for this."""
    if m.loop.running and m.token is not None:
        m.token.cancel()  # side effect on purpose: stops the stream in progress
    return ended(m, "you stopped it"), look_at_mail(m.number, m.mail)


def loop_rows(p: Loop) -> tuple:
    return (Text(p.prompt, wrap=False), Text(how_far(p), style="$muted"),
            Clickable(Text("■ stop the loop", style="$muted"), on_click=stop_loop, key="stop-loop"))
