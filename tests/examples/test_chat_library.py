"""The chat example: agents, skills and rules of yours."""

from __future__ import annotations

import subprocess
import sys
from functools import partial
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import library
from chat.agent.bridge import Bridge
from chat.agent.build import build_agent, build_member
from chat.agent.config import DATA, INSTRUCTIONS
from chat.agent.library import AGENTS, RULES, SKILLS, Switch, create, on_in, path_of, set_switch, shelf, with_fields
from chat.agent.project import own_instructions
from chat.agent.roster import ASSISTANT, BUILT_IN, HOME_CHAT, every_member, main_text, models_of, roster, text_of
from chat.agent.sandbox import without_state
from chat.agent.skills import add_file, called, commands_of, files_of, path_problem, skills_for, starter
from chat.ui.settings.page import open_settings
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel

from tuitela import App
from tuitela.testing import Tester


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


def chat(root: Path, model=None, **fields) -> Tester:
    start = Chat(model=model or TestModel(), root=root, session="s1", **fields)
    return Tester(App(start, update, view), (110, 40), cmds=True)


def names(root: Path) -> list[str]:
    return [who.name for who in roster(root)]


def heard(root: Path, make=build_agent, *more) -> str:
    """The instructions that reach the model."""
    said: list[str] = []

    async def answer(_messages, info):
        said.append(info.instructions or "")
        yield "ok"

    model = FunctionModel(stream_function=answer)
    if make is build_member:
        make(*more, Bridge(1), root=root, mode="read-only", remembered=set()).run_sync("hi", model=model)
    else:
        make(model, Bridge(1), mode="read-only", remembered=set(), root=root).run_sync("hi")
    return said[0]


# ---------------------------------------------------------------- agents


def test_a_file_of_yours_takes_the_place_of_an_agent_and_others_join_them(root):
    create(AGENTS, "worker", with_fields({"description": "Only docs", "model": "openai:gpt-9"}, "Write docs."))
    create(AGENTS, "tester", with_fields({"description": "Tests", "writes": True}, "Test it."))
    found = {who.name: who for who in roster(root)}
    assert list(found) == ["explorer", "worker", "reviewer", "tester"]
    assert found["worker"].instructions == "Write docs." and not found["worker"].writes and found["tester"].writes
    assert models_of(root) == (("worker", "openai:gpt-9"),)


def test_an_agent_is_off_in_one_project_and_on_in_the_others(root, tmp_path):
    set_switch(AGENTS, "worker", Switch().flipped(root))
    assert "worker" not in names(root) and "worker" in names(tmp_path)
    set_switch(AGENTS, "worker", library.switch_of(AGENTS, "worker").flipped(root))
    assert "worker" in names(root)


@pytest.mark.parametrize("text", ["no fields", "---\ndescription: x\n---\n", "---\nwrites: true\n---\ndo it",
                                  "---\ndescription: x\nwrites: maybe\n---\ndo it", "---\ndescription: [\n---\nx",
                                  "---\ndescription: x\ndo it"])
def test_an_agent_that_does_not_load_stops_the_turn_and_says_which(root, text):
    create(AGENTS, "worker", text)
    assert next(one for one in every_member() if one.name == "worker").error
    with pytest.raises(ValueError, match="worker does not load"):
        roster(root)
    set_switch(AGENTS, "worker", Switch(every=False))
    assert "worker" not in names(root)


def test_switches_that_cannot_be_read_turn_nothing_back_on(root):
    library.write_own(shelf(library.SWITCHES), '{"agents/worker": 3}')
    with pytest.raises(ValueError, match="was not written by the chat"):
        roster(root)


def test_a_link_among_your_files_stops_the_turn(root, tmp_path):
    (tmp_path / "theirs.md").write_text(text_of(BUILT_IN["worker"]))
    shelf(AGENTS).mkdir(parents=True)
    path_of(AGENTS, "worker").symlink_to(tmp_path / "theirs.md")
    with pytest.raises(ValueError, match="is a link"):
        roster(root)


def test_your_text_takes_the_place_of_the_instructions_but_not_of_the_safety(root):
    create(AGENTS, ASSISTANT, "You are a pirate.")
    said = heard(root)
    assert "You are a pirate." in said and DATA in said and INSTRUCTIONS not in said
    library.remove(AGENTS, ASSISTANT)
    assert INSTRUCTIONS in heard(root) and main_text(HOME_CHAT) != INSTRUCTIONS


def test_a_subagent_of_yours_answers_with_your_rules(root):
    create(AGENTS, "tester", with_fields({"description": "Tests"}, "Test it."))
    create(RULES, "commits", "Commits are in English.")
    said = heard(root, build_member, "tester")
    assert "Test it." in said and "Commits are in English." in said and DATA in said
    set_switch(AGENTS, "tester", Switch(every=False))
    with pytest.raises(ValueError, match="tester is off"):
        heard(root, build_member, "tester")


def test_an_agent_is_made_in_the_settings_and_opens_in_the_editor(root):
    t = chat(root).type("/agents").press("enter", "enter")
    t.type("tester").press("tab").type("Runs the tests").press("ctrl+s")
    assert "Say here what it does" in t.screen() and "‹ Settings" in t.screen()
    t.press("f2")
    assert "tester" in t.screen() and "Runs the tests" in t.screen() and "tester" in names(root)


def test_the_original_comes_back(root):
    t = chat(root).type("/agents").press("enter", "/").type("worker").press("enter", "shift+tab", "enter")
    t.type("worker.md").press("enter", "f2")
    assert path_of(AGENTS, "worker").exists() and names(root).count("worker") == 1
    t.press("shift+tab", "enter").type("original").press("enter").click("yes")
    assert not path_of(AGENTS, "worker").exists() and list(shelf(library.ARCHIVE).iterdir())


# ---------------------------------------------------------------- rules


def test_the_rules_that_are_on_reach_the_agents(root):
    create(RULES, "commits", "Commits are in English.")
    create(RULES, "tests", "Use nox.")
    set_switch(RULES, "tests", Switch(every=False))
    assert own_instructions(root) == ["Rule of the user (commits):\n\nCommits are in English."]


# ---------------------------------------------------------------- skills


def skill(name: str = "notes", body: str = "Write the notes of $ARGUMENTS.", **fields) -> None:
    create(SKILLS, name, with_fields({"name": name, "description": "How to write notes", **fields}, body))


def test_a_skill_is_offered_with_its_files_and_only_where_it_is_on(root, tmp_path):
    skill()
    add_file("notes", "references/style.md").write_text("short")
    assert files_of("notes") == ("SKILL.md", "references/style.md")
    assert "notes" in heard(root) and "How to write notes" in heard(root)
    set_switch(SKILLS, "notes", Switch().flipped(root))
    assert not skills_for(root).ability and skills_for(tmp_path).ability and commands_of(root) == ()


def test_a_skill_that_does_not_load_stops_the_turn(root):
    create(SKILLS, "notes", "nothing")
    with pytest.raises(ValueError, match="notes does not load"):
        skills_for(root)
    assert commands_of(root) == ()


@pytest.mark.parametrize("name", ["", "/etc/x", "../x", "a/../../x", ".git/x", "a/", "a\\b", "a\nb"])
def test_a_file_of_a_skill_stays_in_it(name):
    skill()
    assert path_problem(name)
    with pytest.raises(ValueError):
        add_file("notes", name)


def test_what_you_write_after_the_name_goes_in_the_skill():
    skill()
    assert "Write the notes of 0.3.13." in called("notes", "0.3.13")
    skill("plain", "Do it.")
    assert called("plain", "now").endswith("What the user wrote with it: now")
    assert starter("plain", "x: y").startswith("---\nname: plain\ndescription: 'x: y'\n")


def test_a_skill_is_called_with_its_name(root):
    skill()
    asked: list[str] = []

    async def answer(messages, _info):
        asked.append(str(messages[-1].parts[-1].content))
        yield "done"

    t = chat(root, FunctionModel(stream_function=answer), skills=commands_of(root))
    t.type("/not")
    assert "/notes" in t.screen() and "How to write notes" in t.screen()
    t.press("tab").type("0.3.13").press("enter")
    assert "Write the notes of 0.3.13." in asked[0]
    assert t.model.entries[0].text == "/notes 0.3.13"  # the screen has what you typed


def test_a_command_goes_before_a_skill_of_the_same_name(root):
    skill("tokens")
    t = chat(root, skills=commands_of(root)).type("/tokens").press("enter")
    assert "input tokens" in t.model.entries[-1].text


def test_commands_read_the_skills_that_are_on_and_nothing_else_of_yours(root):

    skill()
    create(RULES, "commits", "private")
    prefix = without_state(shown=skills_for(root).folders)
    if not prefix:
        pytest.skip("bubblewrap does not run here")
    top = shelf(SKILLS)
    run = partial(subprocess.run, capture_output=True, text=True, check=False)
    read = run([*prefix, "cat", str(top / "notes/SKILL.md")])
    other = run([*prefix, "cat", str(path_of(RULES, "commits"))])
    write = run([*prefix, "touch", str(top / "notes/x")])
    assert "How to write notes" in read.stdout and other.returncode and write.returncode
    assert files_of("notes") == ("SKILL.md",)


def test_removing_a_skill_keeps_its_files_in_the_archive(root):
    skill()
    add_file("notes", "a.md")
    set_switch(SKILLS, "notes", Switch(every=False))
    kept = library.remove(SKILLS, "notes")
    assert (kept / "a.md").exists() and on_in(root, SKILLS) == () and library.switches() == {}


def test_the_settings_say_what_is_wrong_with_a_file_of_yours(root):
    create(SKILLS, "notes", "nothing")
    m, _ = open_settings(chat(root).model, section="Skills")
    t = Tester(App(m, update, view), (110, 40))
    assert "does not load" in t.screen()
