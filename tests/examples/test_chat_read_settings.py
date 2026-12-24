import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent.grants import Grant, load_grants, save_grant
from chat.agent.reads import ReadRules
from chat.ui.grants import removed
from chat.ui.settings.page import PERMISSIONS, open_settings
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App
from tuitela.testing import Tester


@pytest.fixture
def root(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    return project


def permissions(root) -> Tester:
    opened, _ = open_settings(Chat(model=TestModel(), root=root, session="s1"), section=PERMISSIONS)
    return Tester(App(opened, update, view), (110, 60), cmds=True)


def test_the_form_adds_a_read_rule(root):
    t = permissions(root)
    t.click(("setting", "new read rule")).type("notes/**").press("ctrl+s")
    assert load_grants() == (Grant("notes/**", str(root), "read", "deny"),)
    assert ReadRules(root).verdict("notes/a.txt").verdict == "deny"
    assert "notes/**" in t.screen()


def test_an_empty_read_rule_is_not_saved(root):
    t = permissions(root)
    t.click(("setting", "new read rule")).type("   ").press("ctrl+s")
    assert load_grants() == ()


def test_the_settings_list_yours_and_the_default_rules_and_remove_yours(root):
    rule = Grant("docs/private.md", "", "read", "ask")
    save_grant(rule)
    t = permissions(root)
    screen = t.screen()
    assert "docs/private.md" in screen and "ask" in screen
    assert ".env" in screen and ".env.example" in screen
    removed(t.model, grant=rule)
    assert load_grants() == ()
