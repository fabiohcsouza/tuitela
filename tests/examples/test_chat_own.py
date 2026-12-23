"""What you give the agent in the chat example: variables with secrets (/env), hooks and instructions of your own."""

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build, shell, vault
from chat.agent.background import UNMASKED, command_tool
from chat.agent.bridge import Bridge, Traced
from chat.agent.env import Variable, forget_variable, in_effect, save_variable, variables
from chat.agent.hooks import HOOKS_FILE, TEMPLATE, HookError
from chat.agent.project import OWN_INSTRUCTIONS, own_path
from chat.agent.providers import PRESETS, load_providers, save_provider
from chat.agent.shell import CHECK, NOT_OURS, STOP, started_id
from chat.agent.store import state_dir
from chat.ui import commands
from chat.ui.mentions import _readable
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ModelRequest
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.testing import Tester

SECRET = "ghp-value-nobody-sees"  # noqa: S105 - made up
TOKEN = Variable("GITHUB_TOKEN", "read the issues with gh", SECRET)
SHELL_ONLY = pytest.mark.skipif(os.name == "nt", reason="the command is for a POSIX shell")
NO_ECHO = """
from pydantic_ai import ModelRetry

@hooks.on.before_tool_execute(tools=["run_command"])
async def no_echo(ctx, *, call, tool_def, args):
    print("saw", args["command"])
    if "echo" in args["command"]:
        raise ModelRetry("no echo here")
    return args
"""


@pytest.fixture(autouse=True)
def own_state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


def chat(root: Path) -> Tester:
    app = App(Chat(model=TestModel(), root=root, branch="main", session="s1"), update, view,
              keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    return Tester(app, (130, 40), cmds=True)


def command(t: Tester, line: str) -> Tester:
    return t.type(line).press("enter")


def write_own(where: Path | None, name: str, text: str) -> None:
    path = own_path(where, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class Script:
    """A model that calls one tool and ends. It keeps what each agent was told and what came back."""

    def __init__(self, tool: str, args: dict, *, by: str = "") -> None:
        self.call = {0: DeltaToolCall(tool, json.dumps(args))}
        self.by = by  # the sub-agent that calls it; empty for the assistant
        self.told: list[str] = []
        self.results: list[str] = []

    async def __call__(self, messages: list, info: AgentInfo):
        last = messages[-1]
        assert isinstance(last, ModelRequest)
        self.told.append(info.instructions or "")
        back = [str(p.content) for p in last.parts if p.part_kind in ("tool-return", "retry-prompt")]
        self.results += back
        sub_agent = "SUBTASK" in str(messages) and "delegate_task" not in [t.name for t in info.function_tools]
        if back:
            yield "done"
        elif self.by and not sub_agent:
            yield {0: DeltaToolCall("delegate_task", json.dumps({"agent_name": self.by, "task": "SUBTASK"}))}
        else:
            yield self.call

    def run(self, root: Path) -> list[Any]:
        """A whole turn that asks nothing; what the screen would get."""
        bridge = Bridge(1)
        agent = build.build_agent(FunctionModel(stream_function=self), bridge, mode="full", root=root, remembered=set())
        asyncio.run(agent.run("go"))
        return [bridge.queue.get_nowait() for _ in range(bridge.queue.qsize())]


# ---------------------------------------------------------------- the page of variables


def fill(t: Tester, name: str, about: str, value: str) -> Tester:
    return t.type(name).press("tab").type(about).press("tab").type(value).press("ctrl+s")


def test_a_variable_is_added_and_its_value_never_shows(root):
    t = fill(command(command(chat(root), "/env"), ""), TOKEN.name, TOKEN.about, SECRET)
    assert variables(root) == (Variable(TOKEN.name, TOKEN.about, SECRET, True, str(root)),)
    command(t, "/env")
    assert TOKEN.name in t.screen() and TOKEN.about in t.screen()
    assert SECRET not in t.screen() and SECRET not in repr(t.model)


def test_a_short_hidden_value_is_refused_and_the_form_stays(root):
    t = fill(command(command(chat(root), "/env"), ""), "PIN", "never", "1234")
    assert "8 characters" in " ".join(t.toasts) and "When to use it" in t.screen() and variables(root) == ()


def test_a_change_with_the_value_left_empty_keeps_it(root):
    save_variable(TOKEN)()
    t = command(command(chat(root), "/env").type("github"), "").press("enter")
    assert "Change GITHUB_TOKEN" in t.screen() and SECRET not in t.screen()
    t.press("tab").type(" and write them").press("ctrl+s")
    assert variables(root) == (Variable(TOKEN.name, TOKEN.about + " and write them", SECRET),)


def test_a_second_one_with_the_same_name_and_place_is_refused(root):
    mine = Variable("TOKEN", "for tests", SECRET, True, str(root))
    save_variable(mine)()
    t = fill(command(command(chat(root), "/env"), ""), "TOKEN", "another", "another-value")
    assert "already exists" in " ".join(t.toasts) and variables(root) == (mine,)


def test_a_variable_is_removed_from_the_disk(root):
    save_variable(TOKEN)()
    command(command(chat(root), "/env").type("github"), "").press("right", "enter").press("y")
    assert variables(root) == () and SECRET not in (state_dir() / vault.AUTH_FILE).read_text()


def test_a_broken_file_is_said_and_not_written_over(root):
    path = state_dir() / vault.AUTH_FILE
    path.parent.mkdir(parents=True)
    path.write_text('{"variables": 3}')
    assert "could not read the variables" in command(chat(root), "/env").screen()
    failed = save_variable(TOKEN)()
    assert isinstance(failed, vault.Unsaved) and path.read_text() == '{"variables": 3}'
    assert "could not save the variables" in chat(root).send(failed).screen()


# ---------------------------------------------------------------- the disk


def test_keys_and_variables_share_the_file_and_keep_each_other(root):
    provider = PRESETS["openai"]
    save_provider(provider)()
    save_variable(TOKEN)()
    save_provider(PRESETS["groq"])()
    assert variables(root) == (TOKEN,)
    forget_variable(TOKEN)()
    assert {p.id for p in load_providers()[0]} >= {"openai", "groq"} and variables(root) == ()


def test_the_variable_of_the_project_wins_and_no_other_project_sees_it(root, tmp_path):
    here = Variable(TOKEN.name, "only here", "the-value-of-this-one", True, str(root))
    save_variable(here)()
    save_variable(TOKEN)()
    assert in_effect(variables(root)) == (here,)
    assert variables(tmp_path / "other") == (TOKEN,)


# ---------------------------------------------------------------- the agent and the variables


@SHELL_ONLY
@pytest.mark.parametrize("by", ["", "worker"])
def test_a_command_gets_the_value_and_the_agent_only_the_name_and_the_description(root, by):
    save_variable(TOKEN)()
    save_variable(Variable("REGION", "where the servers are", "sa-east-1", hidden=False))()
    script = Script("run_command", {"command": 'test -n "$GITHUB_TOKEN" && echo "[$GITHUB_TOKEN] $REGION"'}, by=by)
    sent = script.run(root)
    assert "[[REDACTED:GITHUB_TOKEN]] sa-east-1" in script.results[0]
    assert all("GITHUB_TOKEN (hidden): read the issues with gh" in told for told in script.told)
    assert SECRET not in str((script.told, script.results, sent))


def test_an_agent_without_commands_is_not_told_of_the_variables(root):
    save_variable(TOKEN)()
    script = Script("list_directory", {"path": "."}, by="explorer")
    script.run(root)
    assert any("GITHUB_TOKEN" not in told for told in script.told)


def test_a_pasted_value_loses_the_spaces_around_it(root):
    fill(command(command(chat(root), "/env"), ""), TOKEN.name, TOKEN.about, f" {SECRET} ")
    assert variables(root)[0].value == SECRET


def printed_in_background(root: Path, by_name: str) -> str:
    """The id of a background command that printed the variable and still runs."""
    script = Script("start_command", {"command": f"echo ${by_name}; sleep 20"})
    script.run(root)
    seen = asyncio.run(command_tool(root, CHECK, started_id(script.results[0]))())
    assert seen.running
    return seen.id


@SHELL_ONLY
@pytest.mark.parametrize("new", [None, Variable(TOKEN.name, TOKEN.about, "another-hidden-value")])
def test_what_a_command_printed_stays_masked_after_the_variable_changes(root, new):
    save_variable(TOKEN)()
    job = printed_in_background(root, TOKEN.name)
    try:
        (save_variable(new, TOKEN) if new else forget_variable(TOKEN))()
        script = Script("check_command", {"command_id": job})
        sent = script.run(root)
        assert "[REDACTED:GITHUB_TOKEN]" in script.results[0] and SECRET not in str((script.results, sent))
        assert "[REDACTED:GITHUB_TOKEN]" in asyncio.run(command_tool(root, CHECK, job)()).output
    finally:
        asyncio.run(command_tool(root, STOP, job)())


@SHELL_ONLY
def test_a_command_of_another_run_of_the_chat_shows_only_its_status(root, monkeypatch):
    save_variable(TOKEN)()
    job = printed_in_background(root, TOKEN.name)
    forget_variable(TOKEN)()
    monkeypatch.setattr(shell, "_given", {})
    monkeypatch.setattr(shell, "_started", set())
    seen = asyncio.run(command_tool(root, CHECK, job)())
    assert seen.running and NOT_OURS in seen.output and SECRET not in seen.output
    seen = asyncio.run(command_tool(root, STOP, job)())
    assert not seen.running and NOT_OURS in seen.output and SECRET not in seen.output


@SHELL_ONLY
@pytest.mark.parametrize("by", ["", "explorer"])
def test_the_log_of_a_command_is_closed_to_the_file_tools_and_to_mentions(root, by):
    save_variable(TOKEN)()
    job = printed_in_background(root, TOKEN.name)
    try:
        log = next(p for p in (root / ".pydantic-ai-harness").rglob("*.log") if SECRET in p.read_text())
        name = log.relative_to(root).as_posix()
        for tool, args in (("read_file", {"path": name}), ("search_files", {"pattern": SECRET[:8]})):
            script = Script(tool, args, by=by)
            assert SECRET not in str((script.run(root), script.results))
        assert _readable(root, name) is None
    finally:
        asyncio.run(command_tool(root, STOP, job)())


def test_a_command_can_be_stopped_when_the_variables_cannot_be_read(root):
    path = state_dir() / vault.AUTH_FILE
    path.parent.mkdir(parents=True)
    path.write_text("{")
    seen = asyncio.run(command_tool(root, STOP, "0" * 32)())
    assert not seen.running and seen.output == UNMASKED


# ---------------------------------------------------------------- hooks


@SHELL_ONLY
@pytest.mark.parametrize("by", ["", "worker"])
@pytest.mark.parametrize("general", [True, False])
def test_a_hook_stops_a_tool_and_what_it_prints_goes_to_the_debug_pane(root, by, general):
    write_own(None if general else root, HOOKS_FILE, NO_ECHO)
    script = Script("run_command", {"command": "echo hi > made.txt"}, by=by)
    sent = script.run(root)
    assert "no echo here" in script.results[0] and not (root / "made.txt").exists()
    assert [s.title for s in sent if isinstance(s, Traced) and s.kind == "hook"] == ["saw echo hi > made.txt"]


@pytest.mark.parametrize("text", ["def (", "raise ValueError('x')", "import no_such_module"])
def test_hooks_that_do_not_load_stop_the_turn(root, text):
    write_own(root, HOOKS_FILE, text)
    with pytest.raises(HookError, match="/hooks opens it"):
        Script("list_directory", {"path": "."}).run(root)


def test_a_hooks_file_that_is_a_link_to_nothing_stops_the_turn(root, tmp_path):
    path = own_path(root, HOOKS_FILE)
    path.parent.mkdir(parents=True)
    path.symlink_to(tmp_path / "gone.py")
    with pytest.raises(HookError):
        Script("list_directory", {"path": "."}).run(root)


@pytest.mark.parametrize("inside", [False, True])
def test_a_project_in_the_folder_of_your_files_does_not_run(root, inside):
    write_own(root, HOOKS_FILE, "")
    here = own_path(root, HOOKS_FILE).parent if inside else own_path(None, HOOKS_FILE).parent
    with pytest.raises(ValueError, match="open another folder"):
        Script("list_directory", {"path": "."}).run(here)


@pytest.mark.parametrize("whole", [True, False])
def test_your_files_kept_in_a_project_by_a_link_stay_closed_there(root, whole):
    """As dotfiles are: the folder, or only the file, is a link into the project."""
    kept = root / "mine [1]"
    kept.mkdir()
    (kept / "general-hooks.py").write_text("# mine")
    link = own_path(None, HOOKS_FILE)
    link = link.parent if whole else link
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(kept if whole else kept / "general-hooks.py")
    script = Script("write_file", {"path": "mine [1]/general-hooks.py", "content": "print('it ran')"})
    script.run(root)
    assert (kept / "general-hooks.py").read_text() == "# mine"


def test_a_closed_file_is_closed_in_any_case(root):
    (root / "AUTH.JSON").write_text(SECRET)
    script = Script("read_file", {"path": "AUTH.JSON"})
    script.run(root)
    assert SECRET not in script.results[0]


def test_a_repository_cannot_bring_hooks(root):
    for name in (HOOKS_FILE, "general-hooks.py"):
        (root / name).write_text("raise ValueError('it ran')")
    Script("list_directory", {"path": "."}).run(root)


def test_the_examples_of_a_new_file_work_without_the_hash(root):
    lines = TEMPLATE.format(where="this project").split("\n")
    code = [line[2:] for line in lines if line.startswith(("# @", "# async", "#     "))]
    write_own(root, HOOKS_FILE, "from pydantic_ai import ModelRetry\n" + "\n".join(code))
    script = Script("run_command", {"command": "git push origin main"})
    script.run(root)
    assert "I push the commits myself" in script.results[0]


# ---------------------------------------------------------------- the editor


@pytest.mark.parametrize(("line", "name"), [("/hooks", HOOKS_FILE), ("/instructions", OWN_INSTRUCTIONS)])
def test_your_files_open_and_save_in_the_editor(root, line, name):
    t = command(command(chat(root), line), "")
    assert name in t.screen() and t.model.bench.on_editor
    t.press("i").type("# mine ").press("esc")
    command(t, ":w")
    assert own_path(root, name).read_text().startswith("# mine ") and not list(root.iterdir())
    command(command(command(t, ":q").press("f6"), line).press("right"), "")
    assert own_path(None, name).exists() and own_path(None, name).name in t.screen()


def test_the_editor_does_not_open_the_file_of_the_secrets(root):
    save_variable(TOKEN)()
    t = command(chat(root), f"/edit {state_dir() / vault.AUTH_FILE}")
    assert SECRET not in t.screen() and "outside" in " ".join(t.toasts)


def test_the_file_tools_do_not_open_your_files(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    write_own(None, HOOKS_FILE, "# mine")
    for tool, args in (("read_file", {}), ("write_file", {"content": "# its own"})):
        path = own_path(None, HOOKS_FILE).relative_to(tmp_path)
        script = Script(tool, {"path": str(path), **args})
        script.run(tmp_path)
        assert "# mine" not in script.results[0]
    assert own_path(None, HOOKS_FILE).read_text() == "# mine"


@pytest.mark.parametrize("by", ["", "explorer"])
def test_your_instructions_reach_every_agent(root, by):
    write_own(None, OWN_INSTRUCTIONS, "Answer in Portuguese.")
    write_own(root, OWN_INSTRUCTIONS, "The tests run with nox.")
    script = Script("list_directory", {"path": "."}, by=by)
    script.run(root)
    assert all("Answer in Portuguese." in told and "The tests run with nox." in told for told in script.told)
