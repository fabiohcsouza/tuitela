"""kill -9 with several agents at work: nothing runs at the exit, and all of them come back."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.resume import Shelf, load_open
from chat.ui.state import GOING, Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App
from tuitela.testing import Tester

SCRIPT = Path(__file__).with_name("killed_chat.py")
SOON = 60.0


@pytest.mark.skipif(os.name == "nt", reason="there is no kill -9")
def test_every_agent_comes_back_after_the_app_is_killed(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root, ready = tmp_path / "api", tmp_path / "ready"
    root.mkdir()
    app = subprocess.Popen([sys.executable, str(SCRIPT), str(root), str(ready)], stdout=subprocess.DEVNULL)
    try:
        end = time.monotonic() + SOON
        while not ready.exists():
            assert app.poll() is None and time.monotonic() < end, "the chat did not get to work"
            time.sleep(0.05)
    finally:
        app.kill()
        app.wait()
    shelf = Shelf()
    start = Chat(model=TestModel(), root=root, session="new", shelf=shelf)
    t = Tester(App(start, update, view), (150, 40)).send(load_open(shelf)())
    back = t.model.talks
    assert len(back) == 3 and all(talk.paused == GOING for talk in back)
    assert [talk.history[0].parts[0].content for talk in back] == ["first", "second", "third"]
    paste = "\n".join(f"line {n}" for n in range(9))
    assert [[q.full for q in talk.queued] for talk in back] == [[], [], [paste]]
    assert back[2].outbox.held
