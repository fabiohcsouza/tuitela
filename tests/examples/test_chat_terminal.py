"""The terminal of the chat: the ▶ button of the commands in an answer, and what the assistant sees."""

import asyncio
import os
import shutil
import sys
import time
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import terminal as agent_side
from chat.agent.bridge import Bridge
from chat.agent.build import build_agent
from chat.agent.config import TERMINAL
from chat.agent.env import Variable, save_variable, secrets_of
from chat.agent.guardrails import without_secrets
from chat.agent.providers import PRESETS, save_provider
from chat.agent.stream import STOPPED, Done, Failed
from chat.agent.terminal import (
    CLOSED,
    PROMPT,
    RUNNING,
    LookAtTerminal,
    Seen,
    terminal_tool,
)
from chat.ui import terminal
from chat.ui.chats import new_talk
from chat.ui.state import Chat, Entry
from chat.ui.terminal import (
    CLEAR_LINE,
    LONG,
    CommandOver,
    ShellReady,
    at_prompt,
    run_here,
    shell_ready,
    terminal_closed,
    until_over,
)
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App
from tuitela.core.keys import Click, Release
from tuitela.testing import Tester
from tuitela.widgets.terminal import TerminalState

PASTES = b"\x1b[?2004h"  # a shell at its prompt
KEY = "sk-" + "a1b2c3d4" * 4  # made up
READ = "read_terminal"
PASTED = "\x1b[200~{}\x1b[201~\r"
needs_pty = pytest.mark.skipif(os.name != "posix", reason="the test runs /bin/sh")


class Shell:
    """A process that takes what is written to it, and shows its prompt again after ctrl+c."""

    def __init__(self, term: TerminalState, busy: bool = False) -> None:
        self.screen, self.running, self.busy, self.pending, self.written = term.screen, True, busy, False, ""
        self.screen.feed(PASTES)

    def write(self, data: bytes) -> None:
        self.written += data.decode()
        if data.decode() == CLEAR_LINE:
            self.screen.feed(PASTES)

    def ran(self, output: str) -> None:
        self.screen.feed(b"\x1b[?2004l" + output.encode() + PASTES)


def with_shell(root: Path, *, busy: bool = False, **kw) -> tuple[Chat, Shell]:
    term = TerminalState()
    shell = Shell(term, busy)
    term.session.process = shell  # type: ignore[assignment]  # ty: ignore[invalid-assignment]
    return Chat(root=root, term=term, **kw), shell


def clicked(m: Chat, command: str) -> tuple[Chat, object]:
    """The ▶ of `command`, up to where the shell has it: (model, the cmd that waits for its end)."""
    m, clear = run_here(m, command)
    after = shell_ready(m, asyncio.run(clear()))
    return after if isinstance(after, tuple) else (after, None)


def played(m: Chat, shell: Shell, output: str = "ok") -> CommandOver:
    """The command ran and ended; the model is the one from before."""
    _, until = clicked(m, "make test")
    shell.ran(output)
    return asyncio.run(until())


# ---------------------------------------------------------------- the button


def test_a_click_runs_the_command_in_the_terminal_and_leaves_the_keys_in_the_field(tmp_path):
    m, shell = with_shell(tmp_path, entries=(Entry("assistant", "Run it:\n\n```bash\nmake test\n```"),))
    t = Tester(App(m, update, view), (100, 32)).click(text="▶")
    t.send(ShellReady(t.model.number, t.model.term, "make test"))
    assert shell.written == PASTED.format("make test")
    assert t.model.term_open and t.focus == ("draft",)


def test_only_what_the_assistant_wrote_has_the_button(tmp_path):
    entries = tuple(Entry(role, "```bash\nmake test\n```") for role in ("user", "peer", "info"))
    assert "▶" not in Tester(App(Chat(root=tmp_path, entries=entries), update, view), (100, 32)).screen()


def test_several_lines_go_as_one_paste_after_what_was_typed_is_cleared(tmp_path):
    m, shell = with_shell(tmp_path)
    clicked(m, "cd src\nls")
    assert shell.written == CLEAR_LINE + PASTED.format("cd src\rls")


def test_a_block_still_being_written_has_no_button(tmp_path):
    entries = (Entry("assistant", "```bash\nrm -r build\n```"),)
    assert "▶" not in Tester(App(Chat(root=tmp_path, entries=entries, busy=True), update, view), (100, 32)).screen()


@pytest.mark.parametrize("command", ["ls \u200b", "ls\x1b[201~", "ls \u202e", "echo \u3164", "\u0301# list\necho x"])
def test_what_does_not_show_is_not_run(tmp_path, command):
    m, shell = with_shell(tmp_path)
    after, _ = run_here(m, command)
    assert shell.written == "" and not after.term_open and not after.played


def test_nothing_is_typed_into_a_program_that_runs(tmp_path):
    m, shell = with_shell(tmp_path, busy=True)
    assert not run_here(m, "ls")[0].played and shell.written == ""
    m, shell = with_shell(tmp_path)
    m.term.screen.feed(b"\x1b[?2004l")  # a builtin of the shell, such as read, waits for an answer
    assert not run_here(m, "ls")[0].played and shell.written == ""


def test_a_second_click_does_not_run_it_again(tmp_path):
    m, shell = with_shell(tmp_path)
    m, _ = clicked(m, "make test")
    before = shell.written
    after, _ = run_here(m, "make test")
    assert after is m and shell.written == before


def test_a_long_block_asks_and_shows_how_it_ends(tmp_path):
    m, shell = with_shell(tmp_path, entries=(Entry("assistant", "```sh\n" + "true\n" * LONG + "echo last\n```"),))
    t = Tester(App(m, update, view), (100, 60)).click(text="▶")
    assert "echo last" in t.screen() and t.dialog is not None and not t.model.played
    t.press("y")
    assert t.model.played and shell.written == ""


def test_the_command_goes_to_the_terminal_it_was_for(tmp_path):
    m, shell = with_shell(tmp_path)
    ready = ShellReady(m.number, m.term, "ls")
    elsewhere = new_talk(m, tmp_path)
    after, _ = shell_ready(elsewhere, ready)
    assert "ls" in shell.written and after.number == elsewhere.number
    other, unused = with_shell(tmp_path)  # that shell closed, and this is another one
    assert shell_ready(other, ready) is other and unused.written == ""


# ---------------------------------------------------------------- when it ends


def test_the_agent_goes_on_when_the_command_ends(tmp_path):
    m, shell = with_shell(tmp_path, model=TestModel())
    over = played(m, shell)
    t = Tester(App(m.set(played="make test"), update, view), (100, 32)).send(over)
    assert t.model.busy and not t.model.played and t.model.entries[-1].text == "ended in the terminal: `make test`"
    t.send(over)
    assert sum(e.role == "info" for e in t.model.entries) == 1


def test_it_waits_for_the_answer_being_written(tmp_path):
    m, shell = with_shell(tmp_path, model=TestModel())
    over = played(m, shell)
    t = Tester(App(m.set(busy=True, run=3), update, view), (100, 32)).send(over)
    assert t.model.run == 3 and t.model.over
    t.send(Done(3, (), (1, 1)))
    assert t.model.busy and t.model.run != 3 and not t.model.over


def test_it_does_not_go_on_after_you_stop_it_or_when_it_saw_the_end(tmp_path):
    m, _ = with_shell(tmp_path, model=TestModel(), run=3)
    waiting = m.set(busy=True, over="make test")
    t = Tester(App(waiting, update, view), (100, 32)).send(Failed(3, STOPPED))
    assert not t.model.busy and not t.model.over

    async def looked() -> Chat:
        return terminal.look_at_terminal(waiting, LookAtTerminal(3, asyncio.get_running_loop().create_future()))

    assert not asyncio.run(looked()).over


def test_with_the_terminal_off_it_is_not_called(tmp_path):
    m, shell = with_shell(tmp_path, model=TestModel(), off=(TERMINAL,))
    after, _ = terminal.command_over(m, played(m, shell))
    assert not after.busy and not after.entries and not after.over


def test_a_conversation_out_of_sight_goes_on_there(tmp_path):
    m, shell = with_shell(tmp_path, model=TestModel())
    over = played(m, shell)
    here = new_talk(m, tmp_path)
    after, _ = terminal.command_over(here, over)
    assert after.number == here.number and not after.busy and after.others[0].busy


def test_a_shell_that_closes_ends_the_wait(tmp_path):
    m, shell = with_shell(tmp_path, model=TestModel())
    m, until = clicked(m, "exit")
    shell.running = False
    assert asyncio.run(until()) is None
    m = terminal_closed(m, m.number)[0]
    assert not m.played and not m.busy


def test_a_shell_that_does_not_say_when_it_is_ready(monkeypatch):
    monkeypatch.setattr(terminal, "WATCH_EVERY", 0.01)
    monkeypatch.setattr(terminal, "QUIET", 0.05)
    term = TerminalState()
    term.session.process = shell = SimpleNamespace(running=True, busy=False)  # type: ignore[assignment]
    sign = b"C:\\\\work>" if os.name == "nt" else b"$ "
    term.screen.feed(sign)
    assert at_prompt(term)
    before = term.screen.text()

    async def run() -> CommandOver | None:
        waiting = asyncio.ensure_future(until_over(1, term, "ls", 0, before))
        await asyncio.sleep(0.1)
        assert not waiting.done()  # nothing came out yet
        term.screen.feed(b"ls\r\nName? ")
        assert not at_prompt(term)
        term.screen.feed(b"x\r\n" + sign)
        return await asyncio.wait_for(waiting, 2)

    assert asyncio.run(run()) is not None and shell.running


@needs_pty
def test_the_first_click_starts_the_shell_and_the_assistant_reads_the_output(tmp_path, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/sh")
    monkeypatch.setenv("PS1", "$ ")
    entries = (Entry("assistant", "```sh\necho $((40 + 2)) done\n```"),)
    seen = []

    async def script(pilot):
        x, y = next((line.index("▶"), y) for y, line in enumerate(pilot.screen().split("\n")) if "▶" in line)
        await pilot.send(Click(x, y), Release(x, y))
        await pilot.wait_for("42 done", timeout=10)
        future = asyncio.get_running_loop().create_future()
        await pilot.send(LookAtTerminal(pilot.model.run, future))
        seen.append(await future)

    app = App(Chat(root=tmp_path, entries=entries), update, view)
    app.run(autopilot=script, headless=True, size=(100, 32))
    assert "42 done" in seen[0].text and not seen[0].busy


@needs_pty
@pytest.mark.parametrize("shell", ["/bin/sh", "bash", "zsh"])
def test_the_agent_is_called_by_a_real_shell(tmp_path, monkeypatch, shell):
    """Also with something typed before, and a quote left open: they stay out of the command."""
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell} here")
    monkeypatch.setenv("SHELL", shutil.which(shell))
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".zshrc").write_text("PS1='$ '\n")
    monkeypatch.setenv("PS1", "$ ")
    entries = (Entry("assistant", "```sh\nsleep 0.3; echo $((40 + 2)) done\n```"),)

    async def script(pilot):
        x, y = next((line.index("▶"), y) for y, line in enumerate(pilot.screen().split("\n")) if "▶" in line)
        await pilot.press("f3")
        await pilot.wait_for("$", timeout=10)
        while not at_prompt(pilot.model.term):
            await pilot.pause(0.05)
        pilot.model.term.send("echo 'typed before\r")
        await pilot.pause(0.3)
        await pilot.send(Click(x, y), Release(x, y))
        await pilot.wait_for("ended in the terminal", timeout=10)
        text = pilot.model.term.screen.text()
        assert "\n42 done" in text and "\ntyped before" not in text

    app = App(Chat(root=tmp_path, entries=entries, model=TestModel(call_tools=[])), update, view)
    app.run(autopilot=script, headless=True, size=(100, 40))


# ---------------------------------------------------------------- what the assistant sees


def read(looks: list, secrets: tuple = (), **args) -> str:
    """What the tool answers when the terminal shows `looks`, one after the other."""
    bridge = Bridge(1)
    left = list(looks)

    async def screen() -> None:
        while True:
            asked = await bridge.queue.get()
            asked.future.set_result(left.pop(0) if len(left) > 1 else left[0])

    async def run() -> str:
        answering = asyncio.ensure_future(screen())
        try:
            return await terminal_tool(bridge, secrets).function(**args)
        finally:
            answering.cancel()

    return asyncio.run(run())


def test_it_reads_the_end_of_the_output():
    text = "\n".join(map(str, range(10)))
    assert read([Seen(text, False)], lines=2) == f"8\n9\n{PROMPT}"
    assert read([Seen("building", True)]) == f"building\n{RUNNING}"
    assert read([None]) == CLOSED


def test_it_waits_for_the_command_to_end(monkeypatch):
    monkeypatch.setattr(agent_side, "LOOK_EVERY", 0.01)
    monkeypatch.setattr(agent_side, "QUIET", 0.03)
    looks = [None, Seen("$ make", True), Seen("$ make\nok", True), Seen("$ make\nok\n$", False)]
    since = time.monotonic()
    assert read(looks, wait_seconds=5) == f"$ make\nok\n$\n{PROMPT}" and time.monotonic() - since < 2
    assert read([Seen("$", False)], wait_seconds=0.1) == f"$\n{PROMPT}"  # nothing new: it gives up


def test_a_secret_never_reaches_it():
    out = read([Seen(f"hunter2-hunter2 here\n{KEY}", False)], (("TOKEN", "hunter2-hunter2"),))
    assert out.startswith("[REDACTED:TOKEN] here") and KEY not in out
    half = f"-----BEGIN PRIVATE KEY-----\n{'QUJD' * 16}\n-----END PRIVATE KEY-----"
    assert "QUJD" not in read([Seen(half, False)], lines=2)  # the line that says what it is was cut


@pytest.mark.parametrize("shown", ["hunter2-\nhunter2", "hunter2-  \n  hunter2", "hunter2-hunt", "hunter2-hunter2"])
def test_a_secret_broken_in_lines_or_cut_is_hidden(shown):
    assert without_secrets(f"a {shown} b", (("TOKEN", "hunter2-hunter2"),), screen=True) == "a [REDACTED:TOKEN] b"
    assert without_secrets("a hunter b", (("TOKEN", "hunter2-hunter2"),), screen=True) == "a hunter b"


def test_every_secret_there_is_is_hidden(tmp_path):
    save_variable(Variable("TOKEN", "", "for-every-project"))()
    save_variable(Variable("TOKEN", "", "only-for-this-one", project=str(tmp_path)))()
    save_variable(Variable("PLACE", "", "in-plain-sight", hidden=False))()
    save_provider(replace(PRESETS["openai"], key="no-known-shape"))()
    save_provider(replace(PRESETS["ollama"], key="none"))()
    values = {value for _, value in secrets_of()}
    save_variable(Variable("OTHER", "", "of-another-project", project="/elsewhere"))()
    values |= {value for _, value in secrets_of()}
    assert "of-another-project" in values  # Home works in all of them
    assert {"for-every-project", "only-for-this-one", "no-known-shape"} <= values
    assert not values & {"in-plain-sight", "none"}


def test_who_can_read_the_terminal(tmp_path):
    build = partial(build_agent, TestModel(), Bridge(1), mode="full", remembered=set(), root=tmp_path)
    for home in ({}, {"projects": ()}):
        assert READ in build(**home)._function_toolset.tools, home
    others = SimpleNamespace(only=None, of_home=False)  # the inbox of a turn another chat started
    for without in ({"off": (TERMINAL,)}, {"inbox": others}, {"projects": (), "inbox": others}):
        assert READ not in build(**without)._function_toolset.tools, without


def test_a_turn_already_dropped_is_answered(tmp_path):
    async def ask() -> object:
        future = asyncio.get_running_loop().create_future()
        update(Chat(root=tmp_path, run=5), LookAtTerminal(3, future))
        return await asyncio.wait_for(future, 1)

    assert asyncio.run(ask()) is None
