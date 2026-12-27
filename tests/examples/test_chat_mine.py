"""Your agents, skills and rules of Claude Code, brought to the chat."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.fetched import install, is_new, review_lines, warnings
from chat.agent.library import AGENTS, RULES, SKILLS, Switch, create, own_text, path_of, rules_of, set_switch, switch_of
from chat.agent.mine import MINE, mine
from chat.agent.roster import read_member
from chat.agent.skills import files_of, skills_of
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App
from tuitela.testing import Tester

AGENT = "---\nname: {name}\ndescription: {about}\n{more}---\n\nDo it.\n"


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    """A home folder as dotfiles make it: the files are links."""
    home, kept = tmp_path / "me", tmp_path / "dotfiles"
    for path, text in {
        "agents/deep.md": AGENT.format(name="deep", about="Hard work", more="model: opus\n"),
        "agents/reviewer.md": AGENT.format(name="reviewer", about="Reads", more="tools: Read, Grep, Bash\n"),
        "agents/home.md": AGENT.format(name="home", about="Mine", more=""),
        "skills/lint/SKILL.md": "---\nname: lint\ndescription: How to lint\n---\nRun it.\n",
        "skills/lint/refs/style.md": "style\n",
        "rules/ecc/testing.md": "Test it.\n",
        "CLAUDE.md": "Be brief.\n",
    }.items():
        file, link = kept / path, home / ".claude" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        link.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        link.symlink_to(file)
    (home / ".agents/skills").mkdir(parents=True)
    (home / ".agents/skills/lint").symlink_to(kept / "skills/lint")
    monkeypatch.setattr(Path, "home", lambda: home)
    return home


def found(name: str, kind: str):
    return next(one for one in mine()().found if (one.kind, one.name) == (kind, name))


def test_it_reads_agents_skills_and_rules_through_links(home):
    every = {(one.kind, one.name): one for one in mine()().found}
    assert set(every) == {(AGENTS, "deep"), (AGENTS, "reviewer"), (AGENTS, "home"), (SKILLS, "lint"),
                          (RULES, "claude"), (RULES, "testing")}
    assert every[AGENTS, "home"].error  # one you talk with has that name
    assert [path for path, _ in every[SKILLS, "lint"].files] == ["SKILL.md", "refs/style.md"]


def test_nothing_there_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert "no agent, skill or rule" in mine()().error


def test_an_agent_that_only_reads_there_only_reads_here(home):
    install(MINE, [found("deep", AGENTS), found("reviewer", AGENTS)], on=True)
    assert read_member("deep").writes and not read_member("reviewer").writes
    assert read_member("deep").instructions == "Do it." and not read_member("deep").model
    said = " ".join(warnings(found("reviewer", AGENTS)))
    assert "only reads" in said and "takes the place" in said


def test_what_you_accept_is_on_everywhere_and_a_change_shows(home, tmp_path):
    install(MINE, [found("lint", SKILLS), found("testing", RULES)], on=True)
    assert [s.name for s in skills_of(tmp_path)] == ["lint"] and files_of("lint") == ("SKILL.md", "refs/style.md")
    assert switch_of(RULES, "testing") == Switch(source=MINE) and not is_new(found("testing", RULES))
    (home / ".claude/rules/ecc/testing.md").write_text("Test it well.\n")
    assert "+Test it well." in review_lines(found("testing", RULES))
    set_switch(RULES, "testing", Switch(every=False, source=MINE))
    install(MINE, [found("testing", RULES)], on=True)
    assert own_text(path_of(RULES, "testing")) == "Test it well.\n" and not switch_of(RULES, "testing").every


def test_a_link_to_a_secret_is_not_read(home, tmp_path):
    secret = tmp_path / ".env"
    secret.write_text("TOKEN=abcdef")
    (home / ".claude/skills/lint/token.md").symlink_to(secret)
    (home / ".claude/rules/token.md").symlink_to(secret)
    assert found("lint", SKILLS).left == ("token.md",)
    assert next(one for one in mine()().found if one.name == "token").error


def test_a_linked_folder_of_secrets_is_not_read(home, tmp_path):
    kept = tmp_path / ".ssh"
    kept.mkdir()
    (kept / "notes.md").write_text("x")
    (kept / "SKILL.md").write_text("---\nname: keys\ndescription: x\n---\nx")
    (home / ".claude/rules/keys").symlink_to(kept)
    (home / ".claude/skills/keys").symlink_to(kept)
    assert all(one.error for one in mine()().found if one.name in ("keys", "notes"))


@pytest.mark.parametrize(("more", "writes"), [
    ("tools: Read, Edit(src/**)\n", True), ("tools: '*'\n", True), ("tools: []\n", False), ("tools: [Bash]\n", False),
    ("tools: Bash(echo Edit)\n", False), ("permissionMode: plan\n", False), ("disallowedTools: Edit\n", False),
    ("disallowedTools: Write, Edit\n", False), ("disallowedTools: Bash\n", True), ("tools:\n", False),
    ("permissionMode: [plan]\n", False),
    ("disallowedTools: Write, Edit, MultiEdit, NotebookEdit\n", False), ("tools: 1\n", None)])
def test_what_an_agent_could_edit_there(home, more, writes):
    (home / ".claude/agents/deep.md").write_text(AGENT.format(name="deep", about="x", more=more))
    one = found("deep", AGENTS)
    assert bool(one.error) == (writes is None)
    assert one.error or f"writes: {str(writes).lower()}" in one.files[0][1].decode()


def test_two_rules_with_the_same_file_name_both_come(home):
    (home / ".claude/rules/testing.md").write_text("One.\n")
    (home / ".claude/rules/python").mkdir()
    (home / ".claude/rules/python/testing.md").write_text("Two.\n")
    assert {one.name for one in mine()().found if one.kind == RULES} == {
        "claude", "testing", "ecc-testing", "python-testing"}


def test_a_name_in_both_folders_comes_once_and_the_other_says_so(home):
    (home / ".agents/rules/ecc").mkdir(parents=True)
    (home / ".agents/rules/ecc/testing.md").write_text("Another.\n")
    (home / ".agents/CLAUDE.md").write_text("Be brief.\n")  # the same text: nothing to say
    (home / ".agents/agents").mkdir()
    (home / ".agents/agents/deep.md").write_text(AGENT.format(name="deep", about="x", more=""))
    (home / ".claude/agents/deep.md").write_text("no fields")
    every = [(one.kind, one.name, bool(one.error)) for one in mine()().found]
    assert every.count((RULES, "testing", False)) == every.count((RULES, "testing", True)) == 1
    assert [one for one in every if one[1] == "claude"] == [(RULES, "claude", False)]
    assert (AGENTS, "deep", False) in every and (AGENTS, "deep", True) in every


def test_in_the_settings_you_see_them_and_keep_the_accepted_ones(home, tmp_path):
    create(RULES, "claude", "Be brief.\n")
    t = Tester(App(Chat(model=TestModel(), root=tmp_path, session="s1"), update, view), (120, 44), cmds=True)
    t.type("/agents").press("enter").click(("setting", "agents mine"))
    screen = t.screen()
    assert "From your Claude Code" in screen and "agent deep" in screen and "rule testing" in screen
    assert "rule claude" not in screen and "home (" in screen
    t.press("a", "enter")
    assert "4 installed" in t.screen() and rules_of(tmp_path)
    assert {a.name for a in t.model.config.agents} >= {"deep", "reviewer"}
