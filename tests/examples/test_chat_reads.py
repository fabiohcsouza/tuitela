"""The read rules: what the agents may not read, in every mode, by the file tools and by commands."""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import build
from chat.agent.bridge import Bridge
from chat.agent.grants import Grant, grants_path, save_grant
from chat.agent.reads import ReadRules, rule_error
from chat.ui.draft import Draft, message
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the commands are for a POSIX shell")

HIDDEN = "hidden-value-1234"


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    folder = tmp_path / "api"
    for name in (".env", ".env.local", "server.pem", "sub/.env", ".env.example", "notes.md"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(f"{HIDDEN}\n" if name != ".env.example" else "PORT=\n")
    (tmp_path / "home" / ".ssh").mkdir(parents=True)
    (tmp_path / "home" / ".ssh" / "config").write_text(HIDDEN)
    (folder / "plain.txt").symlink_to(folder / ".env")
    return folder


@pytest.mark.parametrize(("path", "verdict"), [
    (".env", "deny"), (".ENV", "deny"), (".env.local", "deny"), ("sub/.env", "deny"), ("sub/../.env", "deny"),
    ("plain.txt", "deny"), ("server.pem", "deny"), ("~/.ssh/config", "deny"), ("~/.ssh/id_rsa.pub", "deny"),
    (".env.example", "allow"), ("notes.md", "allow"), ("secrets.py", "allow"), ("id_rsa.pub", "allow"),
])
def test_the_rules_you_start_with(root, path, verdict):
    assert ReadRules(root).verdict(path).verdict == verdict


def test_your_rules_come_before_the_ones_you_start_with(root, tmp_path):
    save_grant(Grant(".env", kind="read", verdict="allow"))
    save_grant(Grant("*.md", kind="read", verdict="ask"))
    save_grant(Grant("*.example", project=str(tmp_path / "other"), kind="read", verdict="deny"))
    rules = ReadRules(root)
    assert [rules.verdict(p).verdict for p in (".env", "notes.md", ".env.example")] == ["allow", "ask", "allow"]


def test_rules_that_cannot_be_read_make_every_read_ask(root):
    grants_path().parent.mkdir(parents=True)
    grants_path().write_text("{")
    assert ReadRules(root).verdict("notes.md").verdict == "ask"


def test_what_cannot_be_a_rule():
    assert not rule_error("~/.ssh/**") and rule_error("") and rule_error("a\nb")


def results_of(root: Path, *calls: tuple[str, dict], mode: str = "full", by: str = "") -> str:
    """The agent makes these calls, itself or through a sub-agent: what the tools answered."""
    got: list[str] = []

    async def model(messages: list, info: AgentInfo):
        parts = [p for m in messages for p in m.parts if p.part_kind in ("tool-return", "retry-prompt")]
        if by and "delegate_task" in [t.name for t in info.function_tools]:
            task = {"agent_name": by, "task": "go"}
            yield "done" if parts else {0: DeltaToolCall("delegate_task", json.dumps(task))}
        elif len(parts) < len(calls):
            name, args = calls[len(parts)]
            yield {0: DeltaToolCall(name, json.dumps(args))}
        else:
            got.extend(str(p.content) for p in parts)
            yield "done"

    agent = build.build_agent(FunctionModel(stream_function=model), Bridge(1), mode=mode, root=root, remembered=set())
    asyncio.run(agent.run("go"))
    return "\n".join(got)


def answering(monkeypatch, pick: int) -> list[str]:
    asked: list[str] = []

    async def ask(_bridge, **fields):
        asked.append(fields["subject"])
        return fields["options"][pick]

    monkeypatch.setattr(Bridge, "_ask", ask)
    return asked


@pytest.mark.parametrize("by", ["", "worker", "explorer"])
def test_the_file_tools_neither_read_nor_change_a_denied_file(root, by):
    got = results_of(root, ("read_file", {"path": ".env"}), ("read_file", {"path": "plain.txt"}),
                     ("search_files", {"pattern": "hidden"}), ("file_info", {"path": "server.pem"}), by=by)
    assert got.count("read rule") == 3 and "notes.md" in got
    assert f".env:1:{HIDDEN}" not in got and f"server.pem:1:{HIDDEN}" not in got


def test_a_denied_file_is_not_written(root):
    got = results_of(root, ("edit_file", {"path": ".env", "old_text": HIDDEN, "new_text": "x"}),
                     ("write_file", {"path": ".env", "content": "x"}))
    assert got.count("read rule") == 2 and (root / ".env").read_text() == f"{HIDDEN}\n"


@pytest.mark.parametrize("line", [
    "cat .env", "cat ./sub/../.env", "cd sub && cat .env", "head -n1 plain.txt", "grep x server.pem", "cat .env*",
    "cat ~/.ssh/config", "cat $HOME/.ssh/config", "cat<.env", "sh -c 'cat .env'", "base64 --input=.env",
])
def test_a_command_that_names_a_denied_file_does_not_run(root, line):
    got = results_of(root, ("run_command", {"command": line}))
    assert "read rule" in got and HIDDEN not in got


def test_a_write_to_a_denied_file_shows_no_diff(root, monkeypatch):
    asked = answering(monkeypatch, 0)
    got = results_of(root, ("edit_file", {"path": ".env", "old_text": HIDDEN, "new_text": "x"}), mode="read-only")
    assert "read rule" in got and asked == []


def test_edit_mode_still_asks_or_refuses_where_it_must(root, monkeypatch):
    asked = answering(monkeypatch, -1)  # no
    results_of(root, ("write_file", {"path": "../outside", "content": "x"}), ("write_file", {"path": ".env", "content": "x"}),
               ("run_command", {"command": "git push --force"}), mode="edit")
    assert not (root.parent / "outside").exists() and (root / ".env").read_text() == f"{HIDDEN}\n"
    assert asked == ["git push --force"]


def test_a_command_you_allowed_still_follows_the_rules(root):
    save_grant(Grant("pytest"))
    save_grant(Grant("notes.md", kind="read", verdict="deny"))
    got = results_of(root, ("run_command", {"command": "pytest notes.md"}), mode="read-only")
    assert "read rule" in got and HIDDEN not in got


def test_a_mention_follows_the_rules_and_its_keys_are_masked(root):
    key = "sk-proj-" + "a1B2c3D4" * 6
    (root / "config.txt").write_text(f"key = {key}\n")
    save_grant(Grant("notes.md", kind="read", verdict="deny"))
    sent = message(root, Draft(multiline=True), "see @notes.md and @config.txt")
    assert [name for name, _ in sent.read] == ["config.txt"]
    assert HIDDEN not in sent.files and key not in sent.files


@pytest.mark.parametrize("line", ["ls .env", "cat .env.example", "echo .env"])
def test_a_command_that_shows_no_content_of_one_runs(root, line):
    assert "read rule" not in results_of(root, ("run_command", {"command": line}))


@pytest.mark.parametrize("call", [("read_file", {"path": "notes.md"}), ("run_command", {"command": "cat notes.md"})])
def test_an_ask_rule_asks_in_every_mode(root, monkeypatch, call):
    save_grant(Grant("*.md", kind="read", verdict="ask"))
    asked = answering(monkeypatch, -1)  # no
    assert HIDDEN not in results_of(root, call) and len(asked) == 1
    asked = answering(monkeypatch, 0)  # yes
    assert HIDDEN in results_of(root, call, mode="read-only") and len(asked) == 1
