"""What you give the agent in the chat example: variables with secrets, hooks and instructions of your own."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build, sandbox, vault
from chat.agent.background import command_tool
from chat.agent.bridge import NO, YES, Bridge, Traced
from chat.agent.env import Variable, forget_variable, in_effect, save_variable, variables
from chat.agent.grants import Grant, save_grant
from chat.agent.hooks import HOOKS_FILE, TEMPLATE, HookError
from chat.agent.library import own_path
from chat.agent.project import OWN_INSTRUCTIONS
from chat.agent.providers import PRESETS, load_providers, save_provider
from chat.agent.sandbox import state_problem, without_state
from chat.agent.shell import CHECK, DENIED, STOP, started_id
from chat.agent.store import state_dir
from chat.ui import commands
from chat.ui.bench.update import OpenFile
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


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


class Asked(list):
    """What the agent asked, and what the person says each time."""

    answer = YES


@pytest.fixture
def asked(monkeypatch) -> Asked:
    seen = Asked()

    async def ask(_bridge, **fields):
        seen.append(fields)
        return seen.answer

    monkeypatch.setattr(Bridge, "_ask", ask)
    return seen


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
    t = fill(chat(root).press("alt+v", "enter"), TOKEN.name, TOKEN.about, SECRET)
    assert variables(root) == (Variable(TOKEN.name, TOKEN.about, SECRET, True, str(root)),)
    assert TOKEN.name in t.screen() and TOKEN.about in t.screen()
    assert SECRET not in t.screen() and SECRET not in repr(t.model)


def test_a_short_hidden_value_is_refused_and_the_form_stays(root):
    t = fill(chat(root).press("alt+v", "enter"), "PIN", "never", "1234")
    assert "8 characters" in " ".join(t.toasts) and "When to use it" in t.screen() and variables(root) == ()


def test_a_change_with_the_value_left_empty_keeps_it(root):
    save_variable(TOKEN)()
    t = chat(root).press("alt+v", "down", "enter", "enter")
    assert "Change GITHUB_TOKEN" in t.screen() and SECRET not in t.screen()
    t.press("tab").type(" and write them").press("ctrl+s")
    assert variables(root) == (Variable(TOKEN.name, TOKEN.about + " and write them", SECRET),)


def test_a_second_one_with_the_same_name_and_place_is_refused(root):
    mine = Variable("TOKEN", "for tests", SECRET, True, str(root))
    save_variable(mine)()
    t = fill(chat(root).press("alt+v", "enter"), "TOKEN", "another", "another-value")
    assert "already exists" in " ".join(t.toasts) and variables(root) == (mine,)


def test_a_variable_is_removed_from_the_disk(root):
    save_variable(TOKEN)()
    chat(root).press("alt+v", "down", "enter", "right", "enter", "y")
    assert variables(root) == () and SECRET not in (state_dir() / vault.AUTH_FILE).read_text()


def test_a_broken_file_is_said_and_not_written_over(root):
    path = state_dir() / vault.AUTH_FILE
    path.parent.mkdir(parents=True)
    path.write_text('{"variables": 3}')
    assert "could not read the variables" in chat(root).press("alt+v").screen()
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


def secret_command(command: str, *names: str, by: str = "") -> Script:
    return Script("run_with_secrets", {"command": command, "secrets": names or (TOKEN.name,)}, by=by)


@SHELL_ONLY
@pytest.mark.parametrize("by", ["", "worker"])
def test_a_command_you_allow_gets_the_secret_and_the_agent_only_its_name(root, by, asked):
    save_variable(TOKEN)()
    save_variable(Variable("REGION", "where the servers are", "sa-east-1", hidden=False))()
    script = secret_command('test -n "$GITHUB_TOKEN" && echo "[$GITHUB_TOKEN] $REGION"', by=by)
    sent = script.run(root)
    assert "[[REDACTED:GITHUB_TOKEN]] sa-east-1" in script.results[0]
    assert [(a["who"], a["options"]) for a in asked] == [(by, (YES, NO))] and TOKEN.name in asked[0]["reason"]
    assert all("GITHUB_TOKEN (secret): read the issues with gh" in told for told in script.told)
    assert SECRET not in str((script.told, script.results, sent))


@SHELL_ONLY
def test_a_command_you_refuse_does_not_run(root, asked):
    save_variable(TOKEN)()
    asked.answer = NO
    script = secret_command("touch made.txt")
    script.run(root)
    assert script.results == [DENIED] and not (root / "made.txt").exists()


@SHELL_ONLY
def test_a_command_gets_only_the_secrets_it_names(root, asked):
    save_variable(TOKEN)()
    save_variable(Variable("OTHER", "never", "another-hidden-value"))()
    script = secret_command('echo "[$OTHER]"')
    script.run(root)
    assert "[]" in script.results[0] and "[REDACTED" not in script.results[0]


@pytest.mark.parametrize("names", [("NOPE",), (TOKEN.name, "NOPE")])
def test_a_secret_that_does_not_exist_is_said_without_asking(root, asked, names):
    save_variable(TOKEN)()
    script = secret_command("true", *names)
    script.run(root)
    assert "GITHUB_TOKEN" in script.results[0] and asked == []


@SHELL_ONLY
@pytest.mark.parametrize("tool", ["run_command", "start_command"])
def test_a_command_nobody_was_asked_about_has_no_secret(root, tool):
    save_variable(TOKEN)()
    script = Script(tool, {"command": 'echo "[$GITHUB_TOKEN]"; (echo "[$GITHUB_TOKEN]") > out.txt; sleep 0.2'})
    script.run(root)
    assert wait_for(root / "out.txt") == "[]\n"


def wait_for(path: Path) -> str:
    for _ in range(100):
        if path.exists() and (text := path.read_text()):
            return text
        time.sleep(0.05)
    raise AssertionError(f"{path.name} was not written")


@pytest.mark.parametrize("tool", ["run_command", "start_command"])
def test_a_command_does_not_see_the_state_folder(root, tool):
    """Neither the keys, nor a way to write a hook, nor the environment of the chat."""
    if not without_state():
        pytest.skip("bubblewrap does not run here")
    save_variable(TOKEN)()
    write_own(None, HOOKS_FILE, "")
    save_grant(Grant(vault.AUTH_FILE, kind="read", verdict="allow"))  # for the sandbox alone to keep it from view
    auth, hook = state_dir() / vault.AUTH_FILE, own_path(None, HOOKS_FILE)
    moved = state_dir().parent.with_name("moved")
    outside = f"XDG_RUNTIME_DIR=/run/user/{os.getuid()} systemd-run --user --pipe --wait cat '{auth}'"
    lines = (f"mv '{state_dir().parent}' '{moved}'", f"cat '{moved}/tuitela-chat/{auth.name}'", outside,
             f"cat '{auth}'", f"echo x > '{hook}'", f"cat /proc/{os.getpid()}/environ", f"umount '{state_dir()}'",
             f"cat '{auth}'", "date > done.txt")
    script = Script(tool, {"command": f"({'; '.join(lines)}) > out.txt 2>&1"})
    script.run(root)
    wait_for(root / "done.txt")
    assert SECRET not in (root / "out.txt").read_text() and "PATH=" not in (root / "out.txt").read_text()
    assert SECRET in auth.read_text() and hook.read_text() == ""


@pytest.mark.parametrize("name", ["link/state", "link/../state", "again/state"])
def test_a_state_folder_behind_a_link_is_refused(tmp_path, monkeypatch, name):
    if not without_state():
        pytest.skip("bubblewrap does not run here")
    (tmp_path / "real" / "state").mkdir(parents=True)
    assert state_problem() == ""
    (tmp_path / "link").symlink_to("real")
    (tmp_path / "again").symlink_to("link")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / name))
    assert "is a link to" in state_problem()


@pytest.mark.parametrize("name", [vault.AUTH_FILE, "tuitela-own", "tuitela-own/general-hooks.py"])
def test_a_link_in_the_state_folder_is_refused(tmp_path, name):
    if not without_state():
        pytest.skip("bubblewrap does not run here")
    link = state_dir() / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(tmp_path / "elsewhere")
    assert str(link) in state_problem()


@pytest.mark.skipif(shutil.which("tmux") is None, reason="tmux is not installed")
@pytest.mark.parametrize("inside", [False, True])
def test_a_command_does_not_reach_the_tmux_of_the_person(root, monkeypatch, inside):
    """Neither one in its usual folder, nor the one the chat runs in, wherever its socket is."""
    if not without_state():
        pytest.skip("bubblewrap does not run here")
    folder = Path(tempfile.mkdtemp())  # tmp_path is too long for a socket
    socket = folder / ("person" if inside else f"tmux-{os.getuid()}/person")
    socket.parent.mkdir(mode=0o700, exist_ok=True)
    tmux = ["tmux", "-S", str(socket), "-f", "/dev/null"]
    subprocess.run([*tmux, "new-session", "-d", "sleep 60"], check=True)
    monkeypatch.setenv(*(("TMUX", f"{socket},1,0") if inside else ("TMUX_TMPDIR", str(folder))))
    sandbox._prefix.cache_clear()
    try:
        script = Script("run_command", {"command": f"{' '.join(tmux)} run-shell 'echo x > {root}/out.txt'; echo end"})
        script.run(root)
        assert "end" in script.results[0] and not (root / "out.txt").exists()
        assert "/tmp/tmux-" in " ".join(without_state())
    finally:
        subprocess.run([*tmux, "kill-server"], check=True)
        sandbox._prefix.cache_clear()


@SHELL_ONLY
def test_a_background_command_is_seen_and_stopped(root):
    script = Script("start_command", {"command": "echo up; sleep 20"})
    script.run(root)
    job = started_id(script.results[0])
    deadline = time.monotonic() + 10
    while True:  # on a busy machine the shell has not printed yet
        seen = asyncio.run(command_tool(root, CHECK, job)())
        if "up" in seen.output or time.monotonic() > deadline:
            break
        time.sleep(0.05)
    assert seen.running and "up" in seen.output
    assert not asyncio.run(command_tool(root, STOP, job)()).running


def test_an_agent_without_commands_is_not_told_of_the_variables(root):
    save_variable(TOKEN)()
    script = Script("list_directory", {"path": "."}, by="explorer")
    script.run(root)
    assert any("GITHUB_TOKEN" not in told for told in script.told)


def test_a_pasted_value_loses_the_spaces_around_it(root):
    fill(chat(root).press("alt+v", "enter"), TOKEN.name, TOKEN.about, f" {SECRET} ")
    assert variables(root)[0].value == SECRET


@SHELL_ONLY
def test_the_log_of_a_command_is_closed_to_the_file_tools_and_to_mentions(root):
    log = root / ".pydantic-ai-harness" / "shell" / "1" / "stdout.log"
    log.parent.mkdir(parents=True)
    log.write_text(SECRET)
    name = log.relative_to(root).as_posix()
    for tool, args in (("read_file", {"path": name}), ("search_files", {"pattern": SECRET[:8]})):
        for by in ("", "explorer"):
            script = Script(tool, args, by=by)
            assert SECRET not in str((script.run(root), script.results))
    assert _readable(root, name) is None


# ---------------------------------------------------------------- hooks


@SHELL_ONLY
@pytest.mark.parametrize("by", ["", "worker"])
@pytest.mark.parametrize("general", [True, False])
def test_a_hook_stops_a_tool_and_what_it_prints_goes_to_the_debug_pane(root, by, general):
    write_own(None if general else root, HOOKS_FILE, NO_ECHO)
    script = Script("run_command", {"command": "echo hi; touch made.txt"}, by=by)
    sent = script.run(root)
    assert "no echo here" in script.results[0] and not (root / "made.txt").exists()
    assert [s.title for s in sent if isinstance(s, Traced) and s.kind == "hook"] == ["saw echo hi; touch made.txt"]


@pytest.mark.parametrize("text", ["def (", "raise ValueError('x')", "import no_such_module"])
def test_hooks_that_do_not_load_stop_the_turn(root, text):
    write_own(root, HOOKS_FILE, text)
    with pytest.raises(HookError, match=r"alt\+h opens it"):
        Script("list_directory", {"path": "."}).run(root)


@pytest.mark.parametrize("name", [HOOKS_FILE, OWN_INSTRUCTIONS])
@pytest.mark.parametrize("whole", [True, False])
@pytest.mark.parametrize("there", [True, False])
def test_your_files_behind_a_link_stop_the_turn(root, tmp_path, name, whole, there):
    """Linked as dotfiles are: the folder, or only the file."""
    kept, link = tmp_path / "dotfiles", own_path(root, name)
    if there:
        kept.mkdir()
        (kept / name).write_text("")
    link = link.parent if whole else link
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(kept if whole else kept / name)
    with pytest.raises((HookError, OSError), match="is a link"):
        Script("list_directory", {"path": "."}).run(root)


@pytest.mark.parametrize("inside", [False, True])
def test_a_project_in_the_folder_of_your_files_does_not_run(root, inside):
    write_own(root, HOOKS_FILE, "")
    here = own_path(root, HOOKS_FILE).parent if inside else own_path(None, HOOKS_FILE).parent
    with pytest.raises(ValueError, match="open another folder"):
        Script("list_directory", {"path": "."}).run(here)


def test_a_closed_file_is_closed_in_any_case(root):
    (root / "AUTH.JSON").write_text(SECRET)
    script = Script("read_file", {"path": "AUTH.JSON"})
    script.run(root)
    assert SECRET not in script.results[0]


def test_a_repository_cannot_bring_hooks(root):
    for name in (HOOKS_FILE, "general-hooks.py"):
        (root / name).write_text("raise ValueError('it ran')")
    Script("list_directory", {"path": "."}).run(root)


def test_the_examples_of_a_new_file_work_without_the_hash(root, asked):
    lines = TEMPLATE.format(where="this project").split("\n")
    code = [line[2:] for line in lines if line.startswith(("# @", "# async", "#     "))]
    write_own(root, HOOKS_FILE, "from pydantic_ai import ModelRetry\n" + "\n".join(code))
    script = Script("run_command", {"command": "git push origin main"})
    script.run(root)
    assert "I push the commits myself" in script.results[0] and len(asked) == 1  # a push asks in every mode


# ---------------------------------------------------------------- the editor


@pytest.mark.parametrize(("key", "name"), [("alt+h", HOOKS_FILE), ("alt+i", OWN_INSTRUCTIONS)])
def test_your_files_open_and_save_in_the_editor(root, key, name):
    t = chat(root).press(key, "enter")
    assert name in t.screen() and t.model.bench.on_editor
    t.press("i").type("# mine ").press("esc")
    command(t, ":w")
    assert own_path(root, name).read_text().startswith("# mine ") and not list(root.iterdir())
    command(t, ":q").press("down", "enter")  # the settings are back, on the row that opened it
    assert own_path(None, name).exists() and own_path(None, name).name in t.screen()


def test_the_editor_does_not_open_the_file_of_the_secrets(root):
    save_variable(TOKEN)()
    t = chat(root).send(OpenFile(str(state_dir() / vault.AUTH_FILE)))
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
