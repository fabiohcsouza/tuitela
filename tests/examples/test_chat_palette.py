"""ctrl+p in the chat: every option, by subject."""

import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.ui import palette
from chat.ui.commands import BY_NAME, exit_question
from chat.ui.draft import Draft
from chat.ui.state import Chat, Entry
from chat.ui.update import update
from chat.ui.view import view

from tuitela import App, AppKeys
from tuitela.testing import Tester

NAMES = [name for _, options in palette.OPTIONS for name, _, _ in options]


def make_tester(cmds=False, **kw):
    chat = Chat(**{"root": Path("/work/project"), "branch": "main", **kw})
    app = App(chat, update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=exit_question)
    return Tester(app, (100, 60), cmds=cmds)


def shown(t):
    """What an option can change. The panes hold objects of their own (a shell, a clock), so only whether they show.
    A task has the time it began."""
    m = t.model
    tasks = tuple(task.set(started=0.0, ended=0.0) for task in m.tasks)
    return m.set(term=None, benches=(), tasks=tasks), m.term_open, m.bench_open, type(t.dialog)


def test_every_command_is_in_the_list_once_and_what_is_not_one_has_a_key():
    assert set(BY_NAME) <= set(NAMES)
    assert len(NAMES) == len(set(NAMES))
    assert all(palette.KEYS.values())


def test_the_slash_menu_has_only_what_acts_on_the_conversation_and_the_agent():
    assert not {"project", "connect", "instructions", "files", "terminal", "theme", "settings"} & set(BY_NAME)
    t = make_tester()
    t.type("/project").press("enter")
    assert "ctrl+p has every option" in t.model.entries[-1].text


@pytest.mark.parametrize("name", NAMES)
def test_every_option_fits_and_can_be_found_by_its_name(name):
    t = make_tester()
    t.press("ctrl+p")
    t.type(name)
    about = next(about for _, options in palette.OPTIONS for n, about, _ in options if n == name)
    marked = next(line for line in t.screen().splitlines() if "›" in line and about in line)
    assert name in marked


def test_an_option_runs_and_the_prompt_stays():
    t = make_tester(draft=Draft("half a question"))
    t.press("ctrl+p")
    assert "Configuration" in t.screen()
    t.type("debug").press("enter")
    assert t.dialog is None and t.model.debugging
    assert t.model.draft.value == "half a question"


def test_an_option_with_choices_opens_them():
    t = make_tester()
    t.press("ctrl+p").type("permissions").press("enter", *"full", "enter")
    assert t.model.mode == "full"


@pytest.mark.parametrize("name", [name for name in palette.KEYS if name != "stop"])  # only while it answers
def test_an_option_without_a_command_does_what_its_key_does(name):
    entries = (Entry("thinking", "hm"), Entry("assistant", "**hi**"))
    chosen, pressed = make_tester(entries=entries), make_tester(entries=entries)
    chosen.press("ctrl+p").type(name).press("enter")
    pressed.press(palette.KEYS[name])
    assert shown(chosen) == shown(pressed)


@pytest.mark.parametrize("name", ["last answer", "last thinking"])
def test_an_option_acts_on_the_chat_when_the_editor_has_the_focus(tmp_path, name):
    (tmp_path / "a.py").write_text("one\n")
    t = make_tester(cmds=True, root=tmp_path, entries=(Entry("thinking", "hm"), Entry("assistant", "**hi**")))
    t.press("alt+e").type("a.py").press("enter", "x", "u")  # ctrl+r in the editor would delete the letter again
    t.press("ctrl+p").type(name).press("enter")
    assert t.model.bench.editor.current.editor.text == "one\n"
    assert t.model.entries[1].raw is (name == "last answer")
    assert t.model.entries[0].open is (name == "last thinking")


def test_help_opens_and_exit_asks_also_while_the_agent_answers():
    t = make_tester(busy=True)
    t.press("ctrl+p").type("help").press("enter")
    assert "/permissions" in t.screen()
    t.press("esc", "ctrl+p").type("exit").press("enter")
    assert t.dialog is not None and t.model.busy


CLOCK = re.compile(r"\d\d:\d\d:\d\d")  # in the header: the second can change between two screens


@pytest.mark.parametrize("name", ["model", "memory"])
def test_a_command_with_a_key_does_the_same_as_the_key(name):
    key = next(key for _, options in palette.OPTIONS for n, _, key in options if n == name)
    chosen, pressed = make_tester(), make_tester()
    chosen.press("ctrl+p").type(name).press("enter")
    before = CLOCK.sub("", pressed.screen())
    assert CLOCK.sub("", pressed.press(key).screen()) == CLOCK.sub("", chosen.screen()) != before


def test_while_the_agent_answers_the_list_has_stop_and_leaves_out_what_waits():
    t = make_tester(busy=True, entries=(Entry("assistant", "so"),))
    t.press("ctrl+p")
    assert "stop the answer" in t.screen()
    assert "switch the model" not in t.type("model").screen()
    t.press("esc", "ctrl+p").type("stop").press("enter")
    assert not t.model.busy


def test_the_look_opens_from_its_key_and_from_the_settings():
    t = make_tester().press("alt+l")
    assert t.dialog is not None and "Spinner" in t.screen() and "Border" in t.screen()
