"""The commands you allow for good, and the model of each kind of work."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import Ask, Bridge
from chat.agent.build import build_agent
from chat.agent.crew import crew
from chat.agent.grants import Grant, allowed_commands, command_error, is_allowed, load_grants, save_grant
from chat.agent.home import NewChat
from chat.agent.lasting import shortening
from chat.agent.mailbox import Mailbox
from chat.agent.providers import PRESETS, Provider
from chat.agent.request import Request
from chat.agent.stream import ask
from chat.ui.grants import removed
from chat.ui.home import chat_wanted
from chat.ui.roles import FAST, role_model, role_picked
from chat.ui.settings.page import MODEL, PERMISSIONS, open_settings
from chat.ui.state import Chat, Prefs
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai import CancellationToken
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.permissions import PermissionRequest

from tuitela import App
from tuitela.testing import Tester

posix = pytest.mark.skipif(os.name == "nt", reason="no command is allowed on Windows yet")


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


ALLOWED = ("pytest", "uv run pytest", "uv run --group dev pytest", "uv run ruff check", "make test", "git status",
           "git log")


@pytest.fixture
def project(root) -> Path:
    """A repository with a secret, tests and links, one of them out of it."""
    (root / ".git").mkdir()
    (root / "tests").mkdir()
    (root / "tests" / "test_a.py").write_text("")
    (root / ".env").write_text("KEY=1")
    (root / "link").symlink_to(root.parent, target_is_directory=True)
    return root


@posix
@pytest.mark.parametrize("line", [
    "pytest", "pytest -q", "uv run pytest -x tests/test_a.py::test_one", "uv run --group dev pytest -q",
    "uv run ruff check tests", "make test", "git status --short", "git log --oneline -5", "git log -n 3",
    "cd tests && pytest", "pytest | make test", "git status && make test",
])
def test_an_allowed_command_runs(project, line):
    assert is_allowed(line, project, ALLOWED)


@posix
@pytest.mark.parametrize("line", [
    # read a secret, by name, by recursion or through git
    "grep -r KEY .", "grep -r KEY", "grep -f.env x", "grep --file=.env x", "grep -rf.env tests", "rg KEY", "cat .env",
    "git show HEAD:.env", "git diff", "git log -p", "git log -np", "git log --patch", "git log HEAD:.env",
    "git grep KEY", "git status -v", "pytest .env", "pytest @.env", "pytest --env-file=.env",
    # delete or run another program
    "find . -delete", "find . -exec cat .env ;", "find . -execdir ls ;", "find . -ok rm ;", "find . -fprint out",
    "xargs cat", "env cat .env", "sh -c 'cat .env'", "python -c 1", "uv run python x.py", "uv run cat .env",
    # more than what was allowed
    "make", "make test deploy", "make test SHELL=x", "make -f x test", "pytest -p x", "pytest --junitxml=x",
    "pytest missing", "pytest tests; rm a", "pytest > out", "pytest $HOME", 'pytest "cat .env"',
    # out of the project
    "pytest ..", "pytest /etc/passwd", "pytest -c/etc/passwd", "pytest link", "cd .. && pytest",
    "cd link && cd .. && pytest",
])
def test_what_can_reach_further_still_asks(project, line):
    generic = ("grep", "rg", "cat", "git", "git show", "git diff", "git grep", "find", "xargs", "env", "sh -c",
               "python", "uv", "uv run", "make")
    assert not is_allowed(line, project, (*ALLOWED, *generic))


@posix
@pytest.mark.parametrize("pattern", [
    "grep", "rg", "cat", "find", "git", "git show", "git diff", "git grep", "git log -p", "xargs", "env", "bash",
    "sh -c x", "python", "node", "uv", "uv run", "npx", "make", "npm run", "uv run python", "./pytest", "a | b",
    "git push origin",
])
def test_what_runs_anything_or_shows_files_cannot_be_allowed(root, pattern):
    assert command_error(pattern)


@posix
def test_a_cd_asks_when_cdpath_is_set(project, monkeypatch):
    monkeypatch.setenv("CDPATH", str(project.parent))
    assert not is_allowed("cd tests && pytest", project, ALLOWED)


@posix
def test_the_settings_say_that_tests_run_the_code_of_the_project(root):
    save_grant(Grant("uv run pytest"))
    opened, _ = open_settings(Chat(model=TestModel(), root=root, session="s1"), section=PERMISSIONS)
    assert "runs the project's code" in Tester(App(opened, update, view), (110, 40)).screen()


@posix
def test_the_approver_follows_the_list_and_still_asks_about_a_push(project):
    root = project
    bridge = Bridge(1)
    bridge.allowed = ("git status", "git log")

    async def run(command: str):
        request = PermissionRequest(call=None, action="command", subject=command, reason="")
        task = asyncio.ensure_future(bridge.approve(request, mode="read-only", root=root))
        await asyncio.sleep(0)
        if task.done():
            return "ran"
        (await bridge.queue.get()).future.set_result("No")
        await task
        return "asked"

    assert asyncio.run(run("git status")) == "ran"
    assert asyncio.run(run("git push")) == "asked"


def test_a_turn_another_chat_started_has_no_list(root):
    save_grant(Grant("pytest"))
    others, of_home = SimpleNamespace(of_home=False), SimpleNamespace(of_home=True)
    for inbox, allowed in ((None, ("pytest",)), (others, ()), (of_home, ("pytest",))):
        bridge = Bridge(1)
        build_agent(TestModel(), bridge, mode="read-only", remembered=set(), root=root, inbox=inbox)
        assert bridge.allowed == allowed


@pytest.mark.parametrize(("home", "asks"), [(False, True), (True, False)])
def test_a_whole_turn_another_chat_started_asks_before_what_you_allowed(root, home, asks):
    save_grant(Grant("pytest"))

    async def turn() -> bool:
        request = Request(FunctionModel(stream_function=one_command), "go", (), 1, CancellationToken(), root=root,
                          inbox=Mailbox().inbox, home=home)
        asked = False
        async for msg in ask(request)():
            if isinstance(msg, Ask):
                asked = True
                msg.future.set_result("No")
        return asked

    assert asyncio.run(asyncio.wait_for(turn(), 40)) == asks


async def one_command(messages, _info):
    if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
        yield "done"
    else:
        yield {0: DeltaToolCall("run_command", '{"command": "pytest"}', tool_call_id="c1")}


def test_a_permission_of_one_project_does_not_hold_in_another(root):
    save_grant(Grant("pytest", str(root)))
    assert allowed_commands(root) == ("pytest",) and allowed_commands(root.parent) == ()


def test_the_settings_list_and_remove_the_permissions(root):
    save_grant(Grant("git status"))
    start = Chat(model=TestModel(), root=root, session="s1")
    opened, _ = open_settings(start, section=PERMISSIONS)
    t = Tester(App(opened, update, view), (110, 40), cmds=True)
    assert opened.config.grants == (Grant("git status"),) and "git status" in t.screen()
    removed(opened, grant=Grant("git status"))
    assert load_grants() == ()


def test_the_form_adds_a_permission(root):
    start = Chat(model=TestModel(), root=root, session="s1")
    opened, _ = open_settings(start, section=PERMISSIONS)
    t = Tester(App(opened, update, view), (110, 40), cmds=True)
    t.click(("setting", "new command")).type("git status").press("ctrl+s")
    assert load_grants() == (Grant("git status", str(root)),)
    assert "git status" in t.screen()


def test_a_saved_model_nobody_answers_for_is_the_chats(root):
    m = Chat(model=TestModel(), root=root, prefs=Prefs(fast_model="nobody/x"))
    assert role_model(m, FAST) == ""
    opened, _ = open_settings(m, section=MODEL)
    assert "no provider for nobody/x" in Tester(App(opened, update, view), (110, 40)).screen()
    picked, _ = role_picked(m, "", role=FAST)
    assert picked.prefs.fast_model == ""


@pytest.mark.parametrize(("named", "used"), [("", "openai:handed"), ("openai:named", "openai:named")])
def test_a_chat_home_opens_has_the_model_of_the_settings_unless_the_call_names_one(root, named, used):
    mine = (Provider("openai", "OpenAI", PRESETS["openai"].url, "k"),)
    m = Chat(model=TestModel(), root=root, providers=mine, prefs=Prefs(handed_model="openai:handed"))

    async def opened() -> Chat:
        future = asyncio.get_running_loop().create_future()
        return chat_wanted(m, NewChat(m.run, root, "a task", future, named))

    made = asyncio.run(opened())
    assert [talk.model for talk in made.others] == [used]


def test_the_model_of_the_subagents_is_in_the_menu_of_the_crew(root):
    mine = (Provider("openai", "OpenAI", PRESETS["openai"].url, "k"),)
    made = crew((), mine, {}, (), "", rest="openai/some-model", fast="openai/other")
    assert "openai/some-model" in dict(made.menu) and made.fast == "openai/other"


def test_the_summary_of_the_fast_model_falls_back_to_the_one_of_the_chat(root):
    fast = TestModel()
    chain = shortening(Bridge(1), TestModel(), 1000, fast).fallback_chain
    assert [getattr(step, "model", None) for step in chain] == [fast, None, None]
