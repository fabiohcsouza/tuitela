"""What is around the field of the chat, the tabs over the conversation and the side panel."""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import voice
from chat.agent.bridge import Changed, ServerSeen, Traced
from chat.agent.config import WEB
from chat.agent.machine import Listening, Machine, listening, stop_server
from chat.agent.prices import Limits
from chat.agent.providers import Provider
from chat.agent.servers import Server
from chat.agent.store import state_dir
from chat.agent.stream import Done, Planned
from chat.agent.trace import shares_of
from chat.agent.voice import Heard, Recording
from chat.ui.state import Chat, Entry, Prefs, Talk
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ModelRequest, SystemPromptPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.planning import PlanItem

from tuitela import App
from tuitela.testing import Tester

ROOT = Path("/work/project")
OPENAI = Provider("openai", "OpenAI", "https://api.openai.com/v1", "sk-not-a-real-key", "openai")
PLAN = tuple(PlanItem(content=c, status=s) for c, s in (("Read it", "completed"), ("Fix it", "in_progress"),
                                                        ("Test it", "pending")))


def opened(size=(140, 60), **fields) -> Tester:
    given = {"root": ROOT, "branch": "main", "model": TestModel(), "prefs": Prefs(chats=False), **fields}
    return Tester(App(Chat(**given), update, view), size)


# ---------------------------------------------------------------- under the field


def test_the_thinking_is_picked_in_its_menu_and_the_keys_go_back_to_the_field():
    t = opened()
    t.click("thinking")
    t.press("down", "enter").type("hi")
    assert t.model.effort != "low" and f"thinking {t.model.effort} ▾" in t.screen() and t.model.draft.value == "hi"


def test_several_tools_are_switched_without_leaving_the_menu():
    here = Server("GitHub", "x", projects=(str(ROOT),))
    t = opened(servers=(here, Server("Elsewhere", "y")))
    assert "tools 3 ▾" in t.screen()
    t.click("tools")
    assert "✓ GitHub" in t.screen() and "Elsewhere" not in t.screen()
    t.press("enter", "down", "down", "enter", "esc")
    assert set(t.model.off) == {WEB, "GitHub"} and "tools 1 ▾" in t.screen()


def test_plus_adds_a_file_to_what_is_written():
    t = opened().type("see")
    t.click("add")
    t.press("enter")
    assert t.model.draft.value == "see @"


def test_what_would_change_the_turn_waits_for_the_answer_and_stop_ends_it():
    t = opened().type("go").press("enter")
    with pytest.raises(AssertionError, match="not on screen"):
        t.click("thinking")
    t.click("stop")
    assert t.model.token.cancelled  # the stream then ends the turn


# ---------------------------------------------------------------- over the field


def test_the_step_in_progress_shows_its_time_and_the_box_leaves_with_the_answer(monkeypatch):
    now = 1000.0  # a whole number: from the real clock, +65 is not always 65.0
    monkeypatch.setattr(time, "monotonic", lambda: now)
    t = opened().type("go").press("enter")
    run = t.model.run
    t.send(Planned(run, PLAN))
    now += 65
    t.send(Planned(run, PLAN))  # the same step: its time goes on
    assert "Plan 1/3" in t.screen() and "1m05s" in t.screen()
    t.send(Done(run, (), (1, 1)))
    assert "─ Plan 1/3" not in t.screen() and "plan 1/3" in t.screen() and t.model.worked == 65


def test_an_answer_says_who_wrote_it_and_how_fast(monkeypatch):
    now = 1000.0  # a whole number: from the real clock, +3 is not always 3.0
    monkeypatch.setattr(time, "monotonic", lambda: now)
    t = opened().type("go").press("enter")
    run = t.model.run
    t.app.model = t.model.add(Entry("assistant", "done"))
    t.send(Traced(run, "answer", "", seconds=2.0, context=500, wrote=100))
    now += 3
    t.send(Done(run, (), (1, 1)))
    assert t.model.entries[-1].foot == "read-only · TestModel · 3s · 50 tok/s"
    assert t.model.entries[-1].foot in t.screen()


def test_the_panels_menu_opens_one():
    t = opened()
    t.click("panes")
    t.press(*["down"] * 7, "enter")
    assert not t.model.prefs.sidebar


# ---------------------------------------------------------------- tabs


def test_a_tab_goes_to_its_chat_and_plus_opens_one():
    said = (Entry("user", "hi"),)
    t = opened((120, 40), entries=said, others=(Talk(number=5, root=ROOT, title="Other", entries=said),))
    t.click(text="Other")
    assert t.model.number == 5
    t.click("new-tab")
    assert len(t.model.talks) == 3 and t.model.number not in (1, 5)


def close_second(t: Tester) -> None:
    t.click(next((r.x, r.y) for tag, r in t.app._last.regions if isinstance(tag, tuple) and tag[1:] == ("close", 1)))


def test_closing_a_tab_out_of_sight_keeps_the_one_on_the_screen():
    said = (Entry("user", "hi"),)
    t = opened((120, 40), entries=said, others=(Talk(number=5, root=ROOT, title="Other", entries=said),
                                                Talk(number=6, root=ROOT, title="Busy", entries=said, busy=True)))
    close_second(t)
    assert t.model.number == 1 and [o.number for o in t.model.talks] == [1, 6]
    close_second(t)  # one that answers comes to the screen and asks
    assert t.model.number == 6 and "Close" in t.screen() and len(t.model.talks) == 2


# ---------------------------------------------------------------- speaking


class FakeProcess:
    def __init__(self):
        self.signals = []

    def poll(self):
        return 0 if self.signals else None

    def send_signal(self, which):
        self.signals.append(which)

    def wait(self, _seconds=None):
        return 0


def recorded(tmp_path: Path) -> Recording:
    folder = tmp_path / "speech"
    folder.mkdir()
    (folder / "speech.wav").write_bytes(b"RIFF-sound")
    return Recording(FakeProcess(), folder / "speech.wav")


def test_what_you_say_joins_the_field_and_is_not_sent(monkeypatch, tmp_path):
    monkeypatch.setattr("chat.ui.voice.recorder", lambda: ("arecord",))
    t = opened(providers=(OPENAI,)).type("please")
    t.click("voice")
    assert t.model.hearing
    t.send(recorded(tmp_path))
    assert "stop recording" in t.screen()
    t.click("voice")
    t.send(Heard("fix the parser"))
    assert t.model.draft.value == "please fix the parser" and not t.model.entries and not t.model.hearing


def test_without_a_provider_that_writes_speech_there_is_no_button_and_the_key_says_why(monkeypatch):
    monkeypatch.setattr("chat.ui.voice.recorder", lambda: ("arecord",))
    t = opened()
    assert " mic" not in t.screen()
    t.press("alt+r")
    assert "OpenAI or Groq" in t.toasts[-1] and not t.model.hearing


@pytest.mark.parametrize("status", [200, 401])
def test_the_recording_goes_to_the_provider_and_is_deleted_whatever_happens(tmp_path, status):
    got = SimpleNamespace(path="", headers=None, body=b"")

    class Service(BaseHTTPRequestHandler):
        def do_POST(self):
            got.path, got.headers = self.path, self.headers
            got.body = self.rfile.read(int(self.headers["Content-Length"]))
            answer = json.dumps({"text": " hello "}).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, *_):
            pass

    service = HTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=service.serve_forever, daemon=True).start()
    recording = recorded(tmp_path)
    provider = Provider("openai", "OpenAI", f"http://127.0.0.1:{service.server_port}/v1", OPENAI.key, "openai")
    try:
        heard = voice.write_down(recording, provider)()
    finally:
        service.shutdown()
        service.server_close()
    assert got.path == "/v1/audio/transcriptions" and got.headers["Authorization"] == f"Bearer {OPENAI.key}"
    assert b"RIFF-sound" in got.body and voice.WRITERS["openai"].encode() in got.body
    assert not recording.path.parent.exists() and OPENAI.key not in heard.error
    assert heard == Heard("hello") if status == 200 else "401" in heard.error


def test_closing_the_chat_ends_a_recording_the_screen_did_not_know_of(monkeypatch):
    monkeypatch.setattr(voice, "recorder", lambda: (sys.executable, "-c", "import time; time.sleep(60)"))
    recording = voice.record()
    folder = recording.path.parent
    try:
        assert folder.parent == state_dir() and recording.process.poll() is None
        (folder / "other").write_text("x")  # whatever is there, closing goes on
    finally:
        voice.drop_all()
    assert recording.process.poll() is not None and not folder.exists()


# ---------------------------------------------------------------- the side panel


def test_the_panel_tells_the_servers_that_started_and_the_ones_that_did_not():
    names = ("GitHub", "Browser", "Fetch")
    t = opened(servers=tuple(Server(n, "x", projects=(str(ROOT),)) for n in names), off=("Fetch",), run=4)
    t.send(ServerSeen(4, "GitHub")).send(ServerSeen(4, "Browser", "OSError: no npx"))
    lines = t.screen().splitlines()
    for name, state in (("GitHub", "connected"), ("Browser", "did not start"), ("Fetch", "off here")):
        assert any(f"● {name}" in line and state in line for line in lines), name


def test_a_file_the_agent_made_is_an_output_also_after_it_changes_again():
    t = opened(run=4)
    t.send(Changed(4, "new.py", "+x", made=True)).send(Changed(4, "new.py", "-x")).send(Changed(4, "old.py", "+y"))
    assert [e.path for e in t.model.edits if e.made] == ["new.py"] and "▾ Outputs" in t.screen()


def test_the_context_is_split_by_what_fills_it():
    part = SimpleNamespace(content="i" * 100)
    tool = SimpleNamespace(description="d" * 50, parameters_json_schema={})
    params = SimpleNamespace(instruction_parts=[part], function_tools=[tool])
    asked = ModelRequest(parts=[SystemPromptPart("s"), UserPromptPart("u" * 10),
                                ToolReturnPart("read_file", "r" * 500, "1")])
    shares = dict(shares_of(SimpleNamespace(model_request_parameters=params, messages=[asked])))
    assert set(shares) == {"setup", "you", "tools"} and shares["tools"] > shares["setup"] > shares["you"]


def test_stopping_a_server_asks_first_and_another_project_has_its_own():
    server = Listening(os.getpid(), "not when this one was born", "uvicorn", 8000)
    t = opened()
    t.send(Machine(root=ROOT, servers=(server,)))
    assert "localhost:8000" in t.screen()
    t.click(("stop server", 8000))
    assert "Stop uvicorn" in t.screen()
    t.press("esc").send(Machine(root=Path("/work/other"), servers=(server,)))
    assert "localhost:8000" not in t.screen()


@pytest.mark.skipif(not Path("/proc/net/tcp").exists(), reason="needs /proc")
def test_a_server_of_the_folder_is_found_and_only_the_same_program_is_stopped(tmp_path):
    code = ("import socket, time; s = socket.create_server(('127.0.0.1', 0)); print(s.getsockname()[1], flush=True);"
            "time.sleep(60)")
    server = subprocess.Popen([sys.executable, "-c", code], cwd=tmp_path, stdout=subprocess.PIPE, text=True)
    try:
        port = int(server.stdout.readline())
        found = listening(tmp_path)
        assert [(s.pid, s.port) for s in found] == [(server.pid, port)] and listening(tmp_path / "other") == ()
        another = Listening(server.pid, "0", "python", port)
        assert not stop_server(another)().error and server.poll() is None
        assert not stop_server(found[0])().error and server.wait(10) != 0
    finally:
        server.kill()
        server.wait()
        server.stdout.close()


def test_the_shares_of_the_context_are_one_under_the_other(tmp_path):
    m = Chat(root=tmp_path, model="m", context=500, limits={"m": Limits(1000)}, entries=(Entry("user", "oi"),),
             shares=(("setup", 44), ("you", 19), ("answers", 20), ("tools", 17)))
    lines = Tester(App(m, update, view), (150, 40)).screen().splitlines()
    first = next(i for i, line in enumerate(lines) if "setup " in line)
    assert [line.split()[-2:] for line in lines[first : first + 4]] == [
        ["setup", "44%"], ["you", "19%"], ["answers", "20%"], ["tools", "17%"]]
