"""The commands that run without asking: only what reads, and only inside the project."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build
from chat.agent.basic import is_basic
from chat.agent.bridge import Bridge
from chat.agent.config import COMMANDS
from chat.agent.env import Variable, save_variable
from chat.agent.store import state_dir
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the commands are for a POSIX shell")


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "api" / "state"))
    folder = tmp_path / "api"
    for name in ("src", ".git", "state"):
        (folder / name).mkdir(parents=True)
    for name in ("a.txt", "src/b.py", ".env", ".git/config", "server.pem"):
        (folder / name).write_text("x\n")
    state_dir().mkdir(parents=True)
    (tmp_path / "out.txt").write_text("x")
    (folder / "link").symlink_to(tmp_path / "out.txt")
    (folder / "notes.txt").symlink_to(folder / ".env")
    (folder / "away").symlink_to(tmp_path)
    (folder / "+b").symlink_to(tmp_path / "out.txt")
    (folder / "deep" / "er").mkdir(parents=True)
    (folder / "short").symlink_to(folder / "deep" / "er")
    return folder


@pytest.mark.parametrize("line", [
    "ls", "pwd", "ls -la", "ls -la src", "cd src", "cd src && ls -la && cat b.py", "cat a.txt | grep -n x | wc -l",
    "head -n 5 a.txt; tail -20 a.txt", "grep -n 'a b' src/b.py", "echo 'done: ok'", "cat a.txt 2>/dev/null",
    "cd src && cd .. && ls", "ls missing 2>&1", "tail -n +2 a.txt", "df", "du -sh src", "date", "which python",
])
def test_what_only_reads_the_project_is_basic(root, line):
    assert is_basic(line, root)


def test_going_back_from_a_link_does_not_leave_the_project(root):
    """The shell goes back by the path as written, so `..` after a link is not the folder over its target."""
    line = "cd short && cd .. && cd .. && cat out.txt"
    assert subprocess.run(["sh", "-c", line], cwd=root, capture_output=True, text=True, check=True).stdout == "x"
    assert not is_basic(line, root) and not is_basic("cd short/.. && ls", root)


def own(name: str, value: str) -> None:
    """A variable of `alt+v`, not hidden: every command gets it."""
    save_variable(Variable(name, "for the commands", value, hidden=False))()


def test_a_search_path_for_cd_makes_it_ask(root):
    own("CDPATH", "/etc")
    assert not is_basic("cd src && ls", root) and is_basic("ls src", root)


def test_a_program_of_the_project_with_the_name_of_a_command_asks(root, monkeypatch):
    (root / "bin").mkdir()
    (root / "bin" / "wc").touch()
    monkeypatch.setenv("PATH", f"{root / 'bin'}:{os.environ['PATH']}")
    assert not is_basic("wc a.txt", root) and is_basic("ls", root)
    own("PATH", "bin:/usr/bin")
    assert not is_basic("ls", root)
    own("PATH", "/usr/bin")
    assert is_basic("wc a.txt", root)


@pytest.mark.parametrize("line", ["ls -R", "tree", "du -a .", "ls -R state", "tree -L 9", "du -a -d 9"])
def test_a_listing_that_would_reach_the_state_of_the_chat_asks(root, line, monkeypatch, tmp_path):
    assert not is_basic(line, root) and is_basic("ls -R src", root)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "other"))
    assert is_basic(line, root)


@pytest.mark.parametrize("line", [
    "tree -L +9", "tree -L 0x9", "tree -aL +9", "tree -L9", "tree -L", "tree -L ٩", "tree -LL 9 +9", "tree src -L +9",
    "du -a -d 0x9", "du -a -d +9", "du -ad 0x9", "du -d9", "du -d0x9", "du -da 9", "du -d", "du -d -a", "du src -d 0x9",
    "du --max-depth=0x9", "du --max-depth 0x9", "du --max-depth=9", "du -d 1 -d 0x9",
])
def test_a_depth_that_is_no_plain_number_asks(root, line, monkeypatch, tmp_path):
    """It would be taken for a folder, and the listing, which is of this one, for harmless."""
    assert not is_basic(line, root)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "other"))
    assert not is_basic(line, root)


@pytest.mark.parametrize("line", ["tree -L 2", "tree -aL 2 src", "tree src -L 2", "du -d 1", "du -ad 1 src",
                                  "du -h -d 1 | tail -n 5"])
def test_a_plain_depth_runs_without_asking(root, line, monkeypatch, tmp_path):
    assert is_basic(line, root) == ("src" in line)  # the others list the folder the state is in
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "other"))
    assert is_basic(line, root)


@pytest.mark.parametrize("line", [
    "", "rm a.txt", "touch x", "python x.py", "git status", "find . -delete", "env", "sort -o a.txt a.txt",  # others
    "ls ..", "cat /etc/passwd", "cd ..", "cd", "cd -", "cat link", "cat away/out.txt",
    "cd src && cat ../../out.txt",
    "ls ~", "cd away && ls", "cat state/tuitela-chat/auth.json", "ls state/tuitela-chat",  # outside
    "df /etc", "which /etc/passwd", "cat /proc/self/cwd/a.txt", "cd src && cat /proc/self/cwd/b.py",
    # a cd that does not happen, and the rest runs from another folder
    "ls missing && cd src; cat ../a.txt", "cd .git && ls missing && cd ..; cat config", "cd src; cat ../a.txt",
    "echo x | grep -q y && cd src; grep -n x ../a.txt",
    "cat .env", "cat '.en'v", "cat notes.txt", "cat server.pem", "cat .git/config", "grep x .env",
    "cd .git && cat config", "cat ./.ENV", "cat ſecrets.yaml",  # secrets
    "cat a.txt > b.txt", "cat < .env", "ls >> x", "ls $HOME", "cat `pwd`", "cat *", "cat .en?", "cat .e[n]v",
    "cat {.env,a.txt}", "ls & rm x", "ls || rm x", "ls && rm x", "ls | sh", "ls; rm x", "(ls)", "ls\nrm x",
    "cat \\.env", "A=1 ls", "echo '2>/dev/null' > x", "ls 2>&1x", "ls 2>/dev/nullx",  # the shell
    "tail -f a.txt", "tail +5f a.txt", "grep -v +c .env", "grep + .env", "cat +b",
    "wc --files0-from=.env", "grep -f .env a.txt", "grep -r x .", "grep -e x .env",
    "date -s 0", "date 01010000", "cat -- .env", "tree -o x", "ls --help", "cat 'a.txt",  # options
])
def test_anything_else_asks(root, line):
    assert not is_basic(line, root)


def commands_of(root: Path, *lines: str, by: str = "") -> list[str]:
    """The agent runs these in `read-only`, itself or through a sub-agent: what the models were sent."""
    sent: list[str] = []

    async def model(messages: list, info: AgentInfo):
        sent.append(f"{info.instructions} {messages}")
        done = sum(p.part_kind in ("tool-return", "retry-prompt") for m in messages for p in m.parts)
        if by and "delegate_task" in [t.name for t in info.function_tools]:
            yield "done" if done else {0: DeltaToolCall("delegate_task", json.dumps({"agent_name": by, "task": "go"}))}
        elif done < len(lines):
            yield {0: DeltaToolCall("run_command", json.dumps({"command": lines[done]}))}
        else:
            yield "done"

    agent = build.build_agent(FunctionModel(stream_function=model), Bridge(1), mode="read-only", root=root,
                              remembered=set())
    asyncio.run(agent.run("go"))
    return sent


@pytest.mark.parametrize("by", ["", "worker"])
def test_read_only_asks_for_the_others_alone(root, monkeypatch, by):
    asked = []

    async def ask(_bridge, **fields):
        asked.append(fields["subject"])
        return fields["options"][-1]

    monkeypatch.setattr(Bridge, "_ask", ask)
    sent = commands_of(root, "ls src", "cat .git/config", "touch new", by=by)
    assert asked == ["cat .git/config", "touch new"] and "b.py" in str(sent) and not (root / "new").exists()
    assert COMMANDS in str(sent)
