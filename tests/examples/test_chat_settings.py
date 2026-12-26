"""The settings of the chat example: one page for all of them, which keeps your place."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import vault
from chat.agent.bridge import Bridge
from chat.agent.build import SEARCH_TOOL, build_agent
from chat.agent.config import WEB
from chat.agent.env import Variable, save_variable
from chat.agent.store import state_dir
from chat.ui.chats import new_talk
from chat.ui.settings.page import FIRST, RULES, SECTIONS, TOOLS, VARIABLES, cmd_settings, open_settings
from chat.ui.settings.rows import BUILD
from chat.ui.state import Chat, Entry
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App
from tuitela.layout.overlay import BACKDROP
from tuitela.testing import Tester

KEPT = Variable("REGION", "where the servers are", "sa-east-1", hidden=False)


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    (folder / "AGENTS.md").write_text("use nox")
    return folder


def chat(root: Path, **fields) -> Tester:
    start = Chat(model=TestModel(), root=root, branch="main", session="s1", instructions="AGENTS.md", **fields)
    return Tester(App(start, update, view), (110, 40), cmds=True)


def test_each_section_opens_on_a_row_it_has(root):
    m = chat(root).model
    for section in SECTIONS:
        opened, _ = open_settings(m, section=section)
        assert FIRST[section] in [line.key for group in BUILD[section](opened) for line in group.lines]


def test_the_rows_have_names_of_their_own(root):
    m, _ = cmd_settings(chat(root).model)
    keys = [line.key for build in BUILD.values() for group in build(m) for line in group.lines]
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize("back", ["f2", "f6", ":q"])
def test_the_editor_comes_back_to_the_row_that_opened_it(root, back):
    t = chat(root).press("alt+i", "down", "down", "down", "down", "enter")
    assert "use nox" in t.screen() and "‹ Settings" in t.screen()
    if back == ":q":
        t.type(back).press("enter")
    else:
        t.press(back)
    assert t.model.config.section == RULES and not t.model.bench_open and "Hooks" in t.screen()
    t.press("enter")
    assert "use nox" in t.screen()


def test_a_form_comes_back_to_the_row_that_opened_it(root):
    save_variable(KEPT)()
    t = chat(root).press("alt+v", "down", "enter", "enter")
    assert "Change REGION" in t.screen()
    t.press("esc")
    assert t.model.config.section == VARIABLES
    t.press("enter")
    assert KEPT.about in t.screen() and "Remove" in t.screen()


def test_no_key_reaches_the_conversation_behind(root):
    t = chat(root).press("f2").type("x").press("alt+p", "ctrl+n")
    assert t.model.draft.value == "" and t.model.others == () and t.model.configuring
    t.press("esc").type("x")
    assert t.model.draft.value == "x"


def test_the_search_finds_rows_of_every_section(root):
    t = chat(root).press("f2", "/").type("hooks every")
    assert "wherever you open the chat" in t.screen() and "Markdown" not in t.screen()
    t.press("esc")
    assert "Markdown" in t.screen()


def test_the_model_waits_for_the_answer_but_the_screen_does_not(root):
    t = chat(root, busy=True).press("f2", "/").type("web search").press("enter", " ")
    assert t.model.off == () and "waits" in " ".join(t.toasts)
    t.press("esc", "/").type("markdown").press("enter", " ")
    assert not t.model.prefs.markdown


def test_the_settings_are_a_window_over_the_conversation(root):
    t = chat(root, entries=(Entry("user", "hello there"),)).press("f2")
    assert "Settings" in t.screen() and "tuitela chat" in t.screen()
    t.click(BACKDROP)
    assert not t.model.configuring and t.focus == ("draft",)


def test_a_tool_is_off_for_one_conversation(root):
    t = chat(root).press("alt+s", "/").type("web search").press("enter", " ")
    assert t.model.off == (WEB,) and new_talk(t.model, root).off == (WEB,)
    names = [build_agent(TestModel(), Bridge(1), mode="full", remembered=set(), root=root, off=off)
             ._function_toolset.tools for off in ((), (WEB,))]
    assert SEARCH_TOOL in names[0] and SEARCH_TOOL not in names[1]


def test_a_file_that_cannot_be_read_is_said_in_its_section(root):
    path = state_dir() / vault.AUTH_FILE
    path.parent.mkdir(parents=True)
    path.write_text('{"servers": 3}')
    t = chat(root).press("alt+s")
    assert t.model.config.section == TOOLS and "could not read the servers" in t.screen()
