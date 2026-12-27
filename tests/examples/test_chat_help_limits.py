"""app_help tells of alt+k, the limits, what Home does and the reminder of the list."""

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.ui.manual import app_help
from chat.ui.state import Chat


@pytest.mark.parametrize(("topic", "told"), [
    ("alt+k", "whole new limit"),
    ("settings", "Limits of a task"),
    ("reminds", "Home is not reminded"),
    ("whole limit again", "message of another chat waits"),
    ("MCP server", "each call of its tools asks you"),
])
def test_the_help_of_the_app_tells(tmp_path, monkeypatch, topic, told):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert told in app_help(Chat(root=tmp_path), topic)
