"""The terminal under the field: your shell, the commands of the agent that you run in it with ▶, and what the
assistant sees of it."""

from __future__ import annotations

import asyncio
import os
import re
import time
from dataclasses import dataclass
from functools import partial

from tuitela import Panel, Paste, fx
from tuitela.core.pty import SUPPORTED
from tuitela.render.text import char_width
from tuitela.widgets.terminal import Terminal, TerminalState

from ..agent.config import TERMINAL
from ..agent.fetched import readable
from ..agent.guardrails import masked
from ..agent.terminal import LookAtTerminal, Seen
from .chats import autosave, switch
from .config import HOME_KEY, TERMINAL_KEY, TERMINAL_ROWS
from .state import Chat, Entry, counted
from .turns import begin

NOT_HERE = "the terminal pane needs Linux, macOS or Windows 10 1809 or newer"
HIDDEN = "not run: it has characters that do not show. Copy it to an editor to see them."
BUSY = "the terminal is not at its prompt: end what runs there, or copy the command"
ELSEWHERE = "your terminal opened in {there}, and this chat works in {here}: type exit in it, then click ▶ again"
PENDING = "the command you ran before did not end yet"
SLOW = "the shell did not start in time: click ▶ again"
CLEAR_LINE = "\x03"  # ctrl+c: what you had typed at the prompt, or a quote left open, stays out of the command
CLEAR_LIMIT = 0.5  # seconds for the prompt to come back
# the end of a prompt, for a shell that does not say when it takes a paste
PROMPT_SIGN = re.compile(r"^(PS )?[A-Za-z]:\\.*>$" if os.name == "nt" else r"[$#%>❯]$")
LOOK_EVERY = 0.05  # seconds between two looks at a shell that starts
WATCH_EVERY = 0.2  # seconds between two looks at a command that runs
QUIET = 1.0  # seconds without output, at the prompt: the command ended
LONG = 20  # lines: a longer block is not read at a glance, so it asks
LINE = 100  # characters
ENDED = ("The user ran this in the terminal with ▶, and it ended:\n\n{command}\n\nRead the output with "
         "read_terminal and go on: say what it shows and what comes next, if anything.")
PLAIN_START = 1.5  # seconds for a shell that does not say when it is ready
START_LIMIT = 10.0


def terminal_pane(m: Chat):
    """Your shell under the field while it is open (f3 hides it and gives the keys back). Only you type in it; the
    assistant can read it."""
    back = f"{TERMINAL_KEY} back to the chat"
    with Panel(title=m.term.title or "terminal", subtitle=back, padding=0, height=TERMINAL_ROWS):
        yield Terminal(m.term, on_exit=terminal_closed, value=m.number)


def opened(m: Chat):
    """The pane shows, with a shell in the project folder: (model, cmd), None when the shell was already there."""
    if m.term is not None and m.term.running:
        return m.set(term_open=True), None
    term = TerminalState(id=f"chat-terminal-{m.number}", cwd=str(m.folder), escape=(TERMINAL_KEY, HOME_KEY))
    return m.set(term=term, term_open=True), term.start()


def cmd_terminal(m: Chat):
    """f3: show or hide a pane with your own shell, in the project folder. The assistant reads it and cannot type in
    it; its own commands still go through the Shell tool and the permission dialog."""
    if m.term_open:
        return m.set(term_open=False), fx.focus("draft")
    if not SUPPORTED:
        return m.add(Entry("error", NOT_HERE))
    m, start = opened(m)
    return m, [start, fx.focus("term")]


def terminal_closed(m: Chat, number: int):
    """The shell of conversation `number` ended (exit, ctrl+d): close the pane, say so and give the keys back to the
    prompt. The conversation may be another one by now."""
    there = switch(m, number)
    if there.number != number or there.term is None:
        return m
    how = there.term.error or f"status {there.term.status}"
    there = there.set(term=None, term_open=False, played="", over="").add(Entry("info", f"terminal closed ({how})"))
    return (there, fx.focus("draft")) if number == m.number else switch(there, m.number)


# ---------------------------------------------------------------- the commands of the agent


def at_prompt(term: TerminalState) -> bool:
    """The shell waits for a command. It takes pastes only there, not while its own `read` waits for an answer."""
    if term.busy:
        return False
    if term.screen.prompts:
        return term.screen.bracketed_paste
    return PROMPT_SIGN.search(term.screen.text().rpartition("\n")[2].rstrip()) is not None


@dataclass(frozen=True)
class ShellReady:
    """The shell of conversation `number` waits for a command, or did not start in time."""

    number: int
    term: TerminalState
    command: str
    late: bool = False


async def when_ready(number: int, term: TerminalState, command: str) -> ShellReady:
    """A shell that takes pastes says so when it shows its prompt; another gets a moment to start."""
    since = time.monotonic()
    while (waited := time.monotonic() - since) < START_LIMIT:
        if term.running and (term.screen.bracketed_paste or (waited > PLAIN_START and term.screen.text())):
            return ShellReady(number, term, command)
        await asyncio.sleep(LOOK_EVERY)
    return ShellReady(number, term, command, late=True)


async def when_clear(number: int, term: TerminalState, command: str) -> ShellReady:
    """The prompt again, with nothing typed in it."""
    before, since = term.screen.prompts, time.monotonic()
    term.send(CLEAR_LINE)
    while term.screen.prompts == before and time.monotonic() - since < CLEAR_LIMIT:
        await asyncio.sleep(LOOK_EVERY)
    return ShellReady(number, term, command)


def run_here(m: Chat, command: str):
    """The ▶ of a block of commands: it runs in the terminal as it shows, because you clicked it. The keys stay where
    they were, so what you write next does not go to the shell."""
    if not SUPPORTED:
        return m, fx.toast(NOT_HERE, "error")
    if readable(command) != command or any(char_width(c) == 0 for c in command if c not in "\n\t"):
        return m, fx.toast(HIDDEN, "error")
    lines = command.strip().split("\n")
    count = sum(1 + len(line) // LINE for line in lines)
    if count > LONG:
        return m, fx.confirm(f"It has {counted(count, 'line')}. The last one is: {lines[-1][:LINE]}",
                             title="Run it in the terminal?", yes="Run", on_yes=partial(play, command=command))
    return play(m, command=command)


def elsewhere(m: Chat) -> bool:
    """The chat went on in a worktree after its shell started: a command there would act on the work of another."""
    return m.term.cwd is not None and m.term.cwd != str(m.folder)


def play(m: Chat, *, command: str):
    """One command at a time: a second click on the same ▶ does not run it again."""
    if m.played:
        return m, fx.toast(PENDING, "warning")
    if m.term is not None and m.term.running:
        if elsewhere(m):
            return m, fx.toast(ELSEWHERE.format(there=m.term.cwd, here=m.folder), "warning")
        if not at_prompt(m.term):
            return m, fx.toast(BUSY, "warning")
        return m.set(term_open=True, played=command), partial(when_clear, m.number, m.term, command)
    m, start = opened(m)
    return m.set(played=command), [start, partial(when_ready, m.number, m.term, command)]


def shell_ready(m: Chat, msg: ShellReady):
    """The conversation may be another one by now, or its terminal closed."""
    there = switch(m, msg.number)
    if not same_shell(there, msg):
        return m
    there, effect = typed(there, msg.command, late=msg.late)
    return switch(there, m.number), effect


def same_shell(m: Chat, msg: ShellReady | CommandOver) -> bool:
    return m.number == msg.number and m.term is not None and m.term.session is msg.term.session


def typed(m: Chat, command: str, *, late: bool):
    """Side effect on purpose: writes to the shell, as the keys do."""
    if elsewhere(m):  # it moved while the shell started
        return m.set(played=""), fx.toast(ELSEWHERE.format(there=m.term.cwd, here=m.folder), "warning")
    if late or not at_prompt(m.term):
        return m.set(played=""), fx.toast(SLOW if late else BUSY, "warning")
    prompts, shown = m.term.screen.prompts, m.term.screen.text()
    term = m.term.handle(Paste(command))
    term.send("\r")
    return m.set(term=term), partial(until_over, m.number, term, command, prompts, shown)


# ---------------------------------------------------------------- when it ends, the assistant reads it


@dataclass(frozen=True)
class CommandOver:
    """The command you ran with ▶ in the shell of conversation `number` ended."""

    number: int
    term: TerminalState
    command: str


async def until_over(number: int, term: TerminalState, command: str, prompts: int, shown: str) -> CommandOver | None:
    """`prompts` and `shown`: those of the terminal before the command. None when the shell closed."""
    before, last, changed = shown, shown, time.monotonic()
    while term.running:
        await asyncio.sleep(WATCH_EVERY)
        if not at_prompt(term):
            changed = time.monotonic()
            continue
        if term.screen.prompts:
            if term.screen.prompts > prompts:
                return CommandOver(number, term, command)
            continue
        if (now := term.screen.text()) != last:
            last, changed = now, time.monotonic()
        elif now != before and time.monotonic() - changed >= QUIET:
            return CommandOver(number, term, command)
    return None


def command_over(m: Chat, msg: CommandOver):
    """The conversation may be another one by now, or its agent busy: then it reads the output next."""
    there = switch(m, msg.number)
    if not same_shell(there, msg):
        return m
    there, answer = wake(there.set(played="", over=msg.command))
    return switch(there, m.number), [answer, autosave(there) if answer else None]


def wake(m: Chat):
    """(model, cmd): the agent goes on with what the command showed. The turn is yours, for you clicked; the output
    comes only through its tool, which hides the secrets."""
    if not m.over or not m.idle or m.limited:  # after a limit, only you give the task more
        return m, None
    command, m = m.over, m.set(over="")
    if TERMINAL in m.off or m.lack(m.model):  # another agent has no tool to look at it
        return m, None
    m, answer = begin(m, ENDED.format(command=command))
    first = masked(command).strip().split("\n")[0]
    return m.add(Entry("info", f"ended in the terminal: `{first}`")), answer


# ---------------------------------------------------------------- what the assistant sees


def look_at_terminal(m: Chat, msg: LookAtTerminal) -> Chat:
    """Side effect on purpose: answers the agent that waits. A pane that is hidden still has its shell."""
    if not msg.future.done():
        there = m.term is not None and m.term.running
        msg.future.set_result(Seen(m.term.screen.text(), not at_prompt(m.term)) if there else None)
        return m.set(over="")  # it saw the end already
    return m
