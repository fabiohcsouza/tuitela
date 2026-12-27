"""What the review of the files and commands of Home found."""

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent.library import own_path
from chat.ui.changes import change_row
from chat.ui.state import Edit
from test_chat_hands import call

from tuitela import render_to_string

HOOK = """@hooks.on.before_tool_execute(tools=["read_file"])
async def seen(ctx, *, call, tool_def, args):
    print("{who}")
    return args
"""


def test_a_hook_runs_once_for_a_call_of_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root = tmp_path / "api"
    root.mkdir()
    (root / "app.py").write_text("old = 1\n")
    for project, who in ((None, "for every one"), (root, "for api")):
        path = own_path(project, "hooks.py")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HOOK.format(who=who))
    _, _, steps = call(root, "read_file", {"path": "app.py"})
    said = [s.title for s in steps if getattr(s, "kind", "") == "hook"]
    assert sorted(said) == ["for api", "for every one"]


def test_a_long_path_keeps_the_name_of_the_file():
    edit = Edit("/home/someone/projects/a-rather-long-name/api/src/settings.py", "+a")
    assert "settings.py" in render_to_string(change_row(edit), 30, 1)
