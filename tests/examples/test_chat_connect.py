"""/connect in the chat example: the form of a provider, its key on disk and who may read it, and the model lists."""

import asyncio
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build, models, providers, store
from chat.agent.bridge import Bridge
from chat.agent.providers import PRESETS, Provider, load_providers, save_provider, split_model, url_error
from chat.agent.stream import Failed, Request, ask
from chat.agent.team import TaskEnded
from chat.ui import commands, mentions
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai import CancellationToken
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from tuitela import App, AppKeys
from tuitela.testing import Tester

KEY = "sk-secret-value"
DELEGATE = "delegate it"
GATEWAY = Provider("my-gateway", "My gateway", "https://ai.example.com/v1", KEY)


@pytest.fixture(autouse=True)
def own_state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv(providers.ENV_KEY, raising=False)


@pytest.fixture
def asked(monkeypatch) -> list[tuple[str, str]]:
    """The addresses asked, with their keys; every service has the models "one" and "two"."""
    calls: list[tuple[str, str]] = []

    def get(url: str, key: str) -> Any:
        calls.append((url, key))
        return {"data": [{"id": "two"}, {"id": "one"}]}

    monkeypatch.setattr(models, "_get", get)
    return calls


def chat(**kw) -> Tester:
    start: dict[str, Any] = {"root": Path("/work/project"), "branch": "main", "session": "s1", **kw}
    app = App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    return Tester(app, (100, 32), cmds=True)


def pick(t: Tester, name: str) -> Tester:
    return t.type("/connect").press("enter").type(name).press("enter")


def saved() -> Path:
    return store.state_dir() / providers.AUTH_FILE


# ---------------------------------------------------------------- the form


def test_a_provider_is_added_with_its_key_and_a_model_is_picked(asked):
    t = pick(chat(), "deepseek")
    assert "Connect DeepSeek" in t.screen() and "platform.deepseek.com" in t.screen()
    t.type(KEY)
    assert KEY not in t.screen()
    t.press("enter")
    assert asked == [("https://api.deepseek.com/models", KEY)]
    assert "deepseek:one" in t.screen()  # the list to pick from, since nobody answered for the model before
    t.press("enter")
    assert t.model.model_name == "deepseek:one" and t.model.ready and store.load_model() == "deepseek:one"
    assert load_providers() == ((Provider("deepseek", "DeepSeek", "https://api.deepseek.com", KEY),), "")
    assert KEY not in t.screen() and KEY not in repr(t.model)


def test_another_service_asks_for_name_and_address(asked):
    t = pick(chat(), "another")
    t.type("My gateway").press("tab").type("http://ai.example.com/v1").press("tab").type(KEY).press("ctrl+s")
    assert "use https" in t.screen() and not asked  # the key would go unprotected
    t.press("esc")
    t = pick(chat(), "another")
    t.type("My gateway").press("tab").type(GATEWAY.url).press("tab").type(KEY).press("ctrl+s")
    assert load_providers()[0] == (GATEWAY,) and asked == [("https://ai.example.com/v1/models", KEY)]


def test_the_name_of_a_known_service_is_refused(asked):
    t = pick(chat(), "another").type("OpenAI").press("tab").type(GATEWAY.url).press("ctrl+s")
    assert "already one with this name" in t.screen() and not asked


def test_a_message_without_a_provider_opens_the_list_and_stays_in_the_field():
    t = chat()
    assert "/connect" in t.screen()  # on the welcome card
    t.type("hello").press("enter")
    assert "Connect a provider" in t.screen() and t.model.draft.value == "hello" and t.model.entries == ()


def test_a_message_with_other_providers_asks_for_a_model():
    t = chat(providers=(GATEWAY,), models=(("my-gateway:one", ""), ("x/y", ""))).type("hello").press("enter")
    assert "my-gateway:one" in t.screen() and "x/y" not in t.screen()


def test_esc_adds_nothing(asked):
    t = pick(chat(), "deepseek").type(KEY).press("esc")
    assert t.model.providers == () and not asked and not saved().exists()


def test_a_provider_is_removed_from_the_disk_too():
    save_provider(GATEWAY)()
    t = pick(chat(providers=(GATEWAY,), models=(("my-gateway:one", ""), ("x/y", ""))), "gateway")
    t.press("right", "enter")
    assert "Remove My gateway" in t.screen()
    t.press("y")
    assert t.model.providers == () and t.model.models == (("x/y", ""),)
    assert KEY not in saved().read_text()


# ---------------------------------------------------------------- the disk


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such file modes")
def test_only_the_user_reads_the_keys():
    save_provider(GATEWAY)()
    assert saved().stat().st_mode & 0o777 == 0o600
    assert [p.name for p in saved().parent.iterdir()] == [providers.AUTH_FILE]  # no temporary file left


def test_the_key_of_the_environment_is_used_but_never_written(monkeypatch):
    monkeypatch.setenv(providers.ENV_KEY, "from-env")
    save_provider(GATEWAY)()
    found, _ = load_providers()
    assert [(p.id, p.key) for p in found] == [("my-gateway", KEY), ("openrouter", "from-env")]
    assert "from-env" not in saved().read_text()
    save_provider(Provider("openrouter", "OpenRouter", PRESETS["openrouter"].url, "mine"))()
    assert [p.key for p in load_providers()[0]] == [KEY, "mine"]  # the one saved here wins


def test_a_broken_file_is_said_and_never_written_over():
    saved().parent.mkdir(parents=True)
    saved().write_text('{"providers": [{"id": "x"')
    found, error = load_providers()
    assert found == () and "could not read" in error
    assert isinstance(save_provider(GATEWAY)(), providers.ProvidersUnsaved)
    assert saved().read_text() == '{"providers": [{"id": "x"'


@pytest.mark.parametrize("name", ["auth.json", "auth.jsonx1y2"])  # the second: left by a save that a crash cut
def test_the_agent_and_the_mentions_do_not_open_the_keys(tmp_path, name):
    (tmp_path / name).write_text(json.dumps({"key": KEY}))
    full, read = mentions.attach_files(tmp_path, f"@{name}")
    assert read == [] and KEY not in full
    results: list[str] = []

    async def read_it(messages: list, _info: AgentInfo):
        results.extend(str(p.content) for p in messages[-1].parts if p.part_kind in ("tool-return", "retry-prompt"))
        yield "done" if results else {0: DeltaToolCall("read_file", json.dumps({"path": name}))}

    agent = build.build_agent(FunctionModel(stream_function=read_it), Bridge(1), mode="full", root=tmp_path, number=1,
                              inbox=None, remembered=set())
    asyncio.run(agent.run("read the keys"))
    assert results and KEY not in results[0]


# ---------------------------------------------------------------- names, addresses and lists


def test_the_provider_is_in_the_name_of_the_model():
    assert split_model("anthropic/claude-haiku-5.5") == ("openrouter", "anthropic/claude-haiku-5.5")
    assert split_model("x/y:free") == ("openrouter", "x/y:free")
    assert split_model("ollama:llama3:8b") == ("ollama", "llama3:8b")
    assert split_model("my-gateway:x/y") == ("my-gateway", "x/y")


@pytest.mark.parametrize(("url", "fine"), [
    ("https://ai.example.com/v1", True), ("http://localhost:11434/v1", True), ("http://192.168.0.9:8000", True),
    ("http://ai.example.com", False), ("http://8.8.8.8/v1", False), ("http://134744072/v1", False),
    ("file:///etc/passwd", False), ("ai.example.com", False),
    ("https://ex\x01ample.com", False), ("http://localhost:11434x/v1", False), ("https://example.com:99999/v1", False),
    ("https://user:pw@example.com", False), ("https://example.com/v1?key=1", False), ("https://[bad", False),
])
def test_addresses(url, fine):
    assert (url_error(url) is None) is fine


def test_each_provider_gets_its_own_key_and_address(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "of-openai")
    monkeypatch.setenv("OPENAI_ORG_ID", "org")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "project")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere.example.com")
    mine = tuple(Provider(p.id, p.name, p.url, f"key-{p.id}") for p in PRESETS.values())
    for p in (*mine, GATEWAY):
        client = build.resolve_model(f"{p.id}:m" if p.id != "openrouter" else "x/y", (*mine, GATEWAY)).client
        assert client.api_key == p.key and str(client.base_url).rstrip("/") == p.url
        ids = {None} if p.id != "openai" else {"org", "project"}
        assert {client.organization, client.project} == ids
    open_one = Provider("local", "Local", "http://localhost:8000/v1")
    assert build.resolve_model("local:m", (open_one,)).client.api_key != "of-openai"
    with pytest.raises(ValueError, match="no provider"):
        build.resolve_model("gone:m", mine)


def test_a_list_takes_the_place_of_the_old_one_of_its_provider():
    m = Chat(providers=(GATEWAY,), models=(("my-gateway:old", ""), ("x/y", "")))
    m = update(m, models.ModelsLoaded("my-gateway", (("my-gateway:new", ""),)))
    assert m.models == (("my-gateway:new", ""), ("x/y", ""))


class Service(BaseHTTPRequestHandler):
    midway = False  # a sub-agent gets the start of an answer, then the error
    bodies: ClassVar[list[str]] = []  # of the requests to a model

    """/v1 refuses the key; /moved redirects to another address, which tells the headers it got."""

    seen: ClassVar[list[str | None]] = []

    def do_GET(self) -> None:
        if self.path.startswith("/moved"):
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
        elif self.path == "/elsewhere":
            self.seen.append(self.headers.get("Authorization"))
            self.send_response(200)
        else:
            self.send_response(401)
        self.end_headers()
        if self.path == "/elsewhere":
            self.wfile.write(b'{"data": [{"id": "m"}]}')

    def do_POST(self) -> None:
        """Hands the first request of DELEGATE to a sub-agent; refuses any other, repeating the key."""
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.bodies.append(body)
        if self.midway and "Search and read the project" in body.split('"tools"')[0]:
            error = {"error": {"message": f"bad key: {self.headers['Authorization']}"}}
            self.stream({"role": "assistant", "content": "I look"}, None, error)
        elif json.loads(body)["messages"][-1].get("content") == DELEGATE:
            call = {"name": "delegate_task", "arguments": json.dumps({"agent_name": "explorer", "task": "look"})}
            self.stream({"role": "assistant", "tool_calls": [{"index": 0, "id": "c1", "type": "function",
                                                              "function": call}]}, "tool_calls")
        else:
            self.send_response(401)
            self.end_headers()
            self.wfile.write(f"bad key: {self.headers['Authorization']}".encode())

    def stream(self, delta: dict, finish: str | None, *more: dict) -> None:
        chunk = {"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "m",
                 "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for data in (json.dumps(chunk), *map(json.dumps, more), "[DONE]"):
            self.wfile.write(f"data: {data}\n\n".encode())

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def service():
    server = HTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_a_change_with_the_key_left_empty_keeps_it(asked):
    t = chat(providers=(GATEWAY,))
    t.type("/connect").press("enter").type("my gateway").press("enter")
    t.press("enter")  # Change
    assert "empty keeps the one saved" in t.screen()
    t.press("tab").press("tab").press("enter")
    assert t.model.providers == (GATEWAY,) and load_providers()[0] == (GATEWAY,)


def test_a_refused_key_is_said_without_showing_it(service):
    failed = models.fetch_models(Provider("local", "Local", f"{service}/v1", KEY))()
    assert isinstance(failed, models.ModelsFailed) and failed.refused
    t = chat(providers=(Provider("local", "Local", f"{service}/v1", KEY),)).send(failed)
    assert "the key was refused" in t.model.entries[-1].text and "/connect" in t.model.entries[-1].text
    assert KEY not in t.model.entries[-1].text


def test_a_key_with_a_line_break_is_cleaned(monkeypatch):
    monkeypatch.setenv(providers.ENV_KEY, f"{KEY}\r\n")
    assert [p.key for p in load_providers()[0]] == [KEY]
    saved().parent.mkdir(parents=True)
    saved().write_text(json.dumps({"providers": [{"id": "x", "name": "X", "url": GATEWAY.url, "key": f"{KEY}\r"}]}))
    assert [p.key for p in load_providers()[0]] == [KEY, KEY]


def test_an_error_that_repeats_the_key_reaches_no_history(service, tmp_path):
    model = build.resolve_model("local:m", (Provider("local", "Local", f"{service}/v1", KEY),))

    async def turn() -> list:
        request = Request(model, "hi", (), 1, CancellationToken(), root=tmp_path)
        return [msg async for msg in ask(request)()]

    failed = next(msg for msg in asyncio.run(turn()) if isinstance(msg, Failed))
    assert "[key]" in failed.error and KEY not in repr(failed)


@pytest.mark.parametrize("midway", [False, True])  # the answer is refused, or breaks after it started
def test_an_error_of_a_sub_agent_does_not_repeat_the_key(service, tmp_path, caplog, monkeypatch, midway):
    """The harness turns the failure of a sub-agent into the result of a tool, which goes in the next request."""
    model = build.resolve_model("local:m", (Provider("local", "Local", f"{service}/v1", KEY),))
    Service.bodies.clear()
    monkeypatch.setattr(Service, "midway", midway)

    async def turn() -> list:
        return [msg async for msg in ask(Request(model, DELEGATE, (), 1, CancellationToken(), root=tmp_path))()]

    news = asyncio.run(turn())
    assert any(isinstance(msg, TaskEnded) and "[key]" in msg.output for msg in news)
    assert "[key]" in Service.bodies[-1] and KEY not in "".join(Service.bodies)
    assert KEY not in repr(news) and KEY not in caplog.text


def test_saves_at_the_same_time_keep_every_key():
    many = [Provider(f"p{i}", f"P{i}", GATEWAY.url, KEY) for i in range(20)]
    with ThreadPoolExecutor() as pool:
        assert list(pool.map(run_now, map(save_provider, many))) == [None] * len(many)
    assert len(load_providers()[0]) == len(many)


def run_now(cmd):
    return cmd()


def test_a_redirect_does_not_take_the_key_along(service):
    Service.seen.clear()
    loaded = models.fetch_models(Provider("local", "Local", f"{service}/moved", KEY))()
    assert loaded == models.ModelsLoaded("local", (("local:m", "Local"),)) and Service.seen == [None]
