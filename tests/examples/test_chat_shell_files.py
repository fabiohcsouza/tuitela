"""The shell is not a file tool: which commands are refused for one, and the files the others changed."""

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
from chat.agent.bridge import Bridge, Changed, Traced
from chat.agent.env import Variable, save_variable
from chat.agent.instead import instead
from chat.agent.trace import MAX_COMPARED, TOO_LARGE
from chat.agent.worked import MAX_SHOWN, MAX_WAITING
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the commands are for a POSIX shell")

HIDDEN = "hidden-value-1234"


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    (folder / "sub").mkdir(parents=True)
    for name in ("app.py", "my notes.md", "sub/b.py", ".env"):
        (folder / name).write_text("one\ntwo\n")
    return folder


def git(root: Path, *words: str) -> None:
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *words], check=True,
                   capture_output=True)


@pytest.fixture
def repo(root) -> Path:
    git(root, "init", "-q")
    git(root, "add", "app.py", "my notes.md", "sub/b.py")
    git(root, "commit", "-qm", "first")
    return root


@pytest.mark.parametrize(("command", "tool"), [
    ("cat app.py", "read_file"), ("cat -n app.py sub/b.py", "read_file"), ("cd sub && cat b.py", "read_file"),
    ("cat 'my notes.md' | head -20", "read_file"), ("cat app.py 2>/dev/null", "read_file"),
    ("pytest -q; cat app.py", "read_file"), ("bash -lc 'cat app.py'", "read_file"),
    ("sed -i 's/one/1/' app.py", "edit_file"), ("sed -i.bak -e 's/one/1/' app.py", "edit_file"),
    ("sed -Ei 's/a|b/>/' sub/*.py", "edit_file"), ("sed --in-place=.b s/a/b/ app.py", "edit_file"),
    ("perl -pi -e 's/one/1/' app.py", "edit_file"),
    ("echo hi > new.txt", "write_file"), ("echo hi>>app.py", "write_file"), ("printf 'a\\n' >| new.txt", "write_file"),
    ("cat > new.py <<'EOF'\nprint('x > y')\nEOF", "write_file"), ("cat <<EOF > sub/new.py\nx\nEOF", "write_file"),
    ("echo hi | tee new.txt", "write_file"), ("cat > new.sh <<'EOF'\necho $1\nEOF", "write_file"),
    ("tee new.py <<< 'x = 1'", "write_file"), ("FOO=1 echo hi &> new.txt", "write_file"),
    ("python3 - <<'EOF'\nopen('a', 'w')\nEOF", "write_file"), ("uv run python <<EOF\n1\nEOF", "write_file"),
    ("bash -s one <<EOF\necho $1\nEOF", "write_file"), ("python3 -u <<< 'print(1)'", "write_file"),
    ("x=$(date); sed -i s/a/b/ app.py", "edit_file"), ("cd sub && bash -c 'cat b.py'", "read_file"),
])
def test_what_a_file_tool_does_is_refused_with_its_name(root, command, tool):
    assert tool in instead(command, root)


@pytest.mark.parametrize("command", [
    "ls", "pwd", "wc -l app.py", "head -5 app.py", "tail -f app.log", "grep -rn one sub", "sed -n 1,5p app.py",
    "cat app.py | grep one", "cat app.py | wc -l", "cat missing.txt", "cat sub", "cat .env", "cat /etc/hostname",
    "cat app.py > /tmp/copy.py",
    "cat app.py sub/b.py > all.py", "cat $FILE", "cat", "pytest -q > out.txt 2>&1", "pytest | tee out.txt",
    "uv export > requirements.txt", "echo hi > /dev/null", "echo hi >&2", "echo hi > /tmp/other.txt",
    "echo hi > $OUT", "echo 'a > b'", "grep '>' app.py", 'echo "x -> y"', "(ls; pwd) > out.txt", "> empty.txt",
    "git commit -m \"$(cat <<'EOF'\ntitle\n\nbody > x\nEOF\n)\"", "git commit -F - <<EOF\ntitle\nEOF",
    "psql <<EOF\nselect 1;\nEOF", "sed 's/-i/x/' app.py", "sed -i s/a/b/ /tmp/other.txt", "echo 'open", "",
    "sort <<< b", "echo ok # cat app.py",
    # what another program is given
    "docker build -t app:$(cat app.py) .", "export V=$(cat app.py) && make", "(cat app.py; echo; cat sub/b.py) | wc -l",
    "python3 -m json.tool <<< '{}'", "python3 manage.py shell <<EOF\n1\nEOF", "python3 -c 'input()' <<< hello",
    "bash deploy.sh <<< yes", "uv run python manage.py shell <<EOF\n1\nEOF", "node -e 'x' <<< hello",
    # a folder nobody knows, or another one
    'cd "$(mktemp -d)" && echo a > a.txt', "cd $TMPDIR && cat > a.py <<EOF\n1\nEOF", "cd $(mktemp -d); echo a > a.txt",
    "pushd /tmp && echo x > a.txt", "cd && echo x >> .bashrc", "cd - && echo x > a.txt",
    "cd /tmp && bash -c 'echo x > a'",
    # a text only the shell, or a program, can make
    'echo "$(git rev-parse HEAD)" > VERSION', 'echo "URL=$URL" > local.cfg', "cat > local.cfg <<EOF\nURL=$URL\nEOF",
    "cat <<EOF > local.cfg && echo done\nURL=$URL\nEOF", "awk '{print $1}' app.py > ids.txt",
    "sed 's/one/1/' app.py > new.py", "perl -mstrict -e 'print 1' app.py", f"cat {'x' * 300}", "cat ~\0/x",
])
def test_what_no_file_tool_does_is_left_alone(root, command):
    assert instead(command, root) == ""


def turn(root: Path, *steps: list[tuple[str, dict]], mode: str = "full", by: str = "") -> tuple[str, list]:
    """The agent makes these calls, those of a step together: what the tools answered, and what the screen gets."""
    got: list[str] = []

    async def model(messages: list, info: AgentInfo):
        parts = [p for m in messages for p in m.parts if p.part_kind in ("tool-return", "retry-prompt")]
        at = next((i for i in range(len(steps) + 1) if sum(map(len, steps[:i])) >= len(parts)), 0)
        if by and "delegate_task" in [t.name for t in info.function_tools]:
            task = {"agent_name": by, "task": "go"}
            yield "done" if parts else {0: DeltaToolCall("delegate_task", json.dumps(task), tool_call_id="d")}
        elif at < len(steps):
            yield {i: DeltaToolCall(name, json.dumps(args), tool_call_id=f"{at}-{i}")
                   for i, (name, args) in enumerate(steps[at])}
        else:
            got.extend(str(p.content) for p in parts)
            yield "done"

    bridge = Bridge(1)
    agent = build.build_agent(FunctionModel(stream_function=model), bridge, mode=mode, root=root, remembered=set())
    asyncio.run(agent.run("go"))
    return "\n".join(got), [bridge.queue.get_nowait() for _ in range(bridge.queue.qsize())]


def run(command: str) -> list[tuple[str, dict]]:
    return [("run_command", {"command": command})]


def changes(steps: list) -> list[Changed]:
    return [s for s in steps if isinstance(s, Changed)]


@pytest.mark.parametrize("by", ["", "worker"])
@pytest.mark.parametrize("tool", ["run_command", "start_command"])
def test_a_refused_command_neither_runs_nor_asks(root, monkeypatch, by, tool):
    if by and tool == "start_command":
        pytest.skip("a sub-agent leaves nothing running")
    asked = []

    async def ask(_bridge, **fields):
        asked.append(fields["subject"])
        return fields["options"][0]

    monkeypatch.setattr(Bridge, "_ask", ask)
    got, _ = turn(root, [(tool, {"command": "echo hi > new.txt"})], mode="read-only", by=by)
    assert "write_file" in got and not (root / "new.txt").exists() and asked == []


@pytest.mark.parametrize("by", ["", "worker"])
def test_what_a_command_changed_is_told_with_its_diff(repo, by):
    (repo / "sub" / "b.py").write_text("one\nmine\n")  # not committed before the command
    command = "touch made.txt; mv 'my notes.md' moved.md; cp app.py sub/b.py; cp /etc/hostname app.py"
    _, steps = turn(repo, run(command), by=by)
    found = {c.path: c for c in changes(steps)}
    assert found.keys() == {"made.txt", "my notes.md", "moved.md", "sub/b.py", "app.py"} and found["made.txt"].made
    assert found["my notes.md"].diff.count("-") >= 2 and not found["my notes.md"].made and found["moved.md"].made
    assert "-mine" in found["sub/b.py"].diff and "+two" in found["sub/b.py"].diff and not found["sub/b.py"].made
    assert "-one" in found["app.py"].diff


def test_a_command_that_changes_nothing_tells_nothing(repo):
    (repo / "app.py").write_text("mine\n")
    git(repo, "add", "app.py")
    for command in ("ls", "true", "git -c user.name=t -c user.email=t@t commit -qm second"):
        assert changes(turn(repo, run(command))[1]) == []


def test_another_commit_checked_out_tells_the_files_that_differ(repo):
    git(repo, "checkout", "-qb", "other")
    (repo / "app.py").write_text("other\n")
    git(repo, "commit", "-qam", "other")
    git(repo, "checkout", "-q", "-")
    [told] = changes(turn(repo, run("git checkout -q other"))[1])
    assert told.path == "app.py" and "+other" in told.diff


def test_a_project_with_no_commit_and_one_inside_a_repository(repo, tmp_path):
    [told] = changes(turn(repo / "sub", run("cp ../app.py c.py"))[1])
    assert told.path == "c.py" and told.made
    new = tmp_path / "new"
    new.mkdir()
    git(new, "init", "-q")
    [told] = changes(turn(new, run("touch a.txt"))[1])
    assert told.path == "a.txt"


def test_outside_git_a_command_runs_as_before(root):
    got, steps = turn(root, run("touch made.txt; echo end"))
    assert "end" in got and changes(steps) == []


def test_a_write_beside_a_command_is_told_once(repo):
    write = ("write_file", {"path": "new.txt", "content": "x\n"})
    _, steps = turn(repo, [("run_command", {"command": "sleep 0.5"}), write])
    assert [c.path for c in changes(steps)] == ["new.txt"]


def test_the_text_of_a_secret_file_and_a_secret_of_yours_are_not_in_what_is_told(repo):
    save_variable(Variable("DB_PASSWORD", "the database", HIDDEN))()
    (repo / "source.txt").write_text(f"login {HIDDEN}\n")
    _, steps = turn(repo, run("cp source.txt secrets.txt; cp source.txt copy.txt"))
    found = {c.path: c.diff for c in changes(steps)}
    assert found.keys() == {"secrets.txt", "copy.txt"} and HIDDEN not in str(found) and "login" in found["copy.txt"]
    assert "login" not in found["secrets.txt"]


def test_a_folder_that_became_a_link_shows_nothing_from_outside(repo, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "b.py").write_text("OUTSIDE\n")
    _, steps = turn(repo, run("mv sub old; ln -s ../elsewhere sub"))
    found = {c.path: c.diff for c in changes(steps)}
    assert found.keys() == {"sub", "sub/b.py", "old/b.py"} and "OUTSIDE" not in str(found)
    assert "-one" in found["sub/b.py"]


def test_a_file_that_became_a_pipe_does_not_hold_the_turn(repo):
    """Reading one waits for who writes to it. In a process of its own, for the test to end if it does."""
    code = ("import sys; from pathlib import Path; from chat.agent.worked import Before; root = Path(sys.argv[1]);"
            "b = Before(root); (root / 'app.py').unlink(); __import__('os').mkfifo(root / 'app.py');"
            "print([c.name for c in b.changes()[0]])")
    done = subprocess.run([sys.executable, "-c", code, str(repo)], capture_output=True, text=True, timeout=30,
                          check=False, env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[2] / "examples")})
    assert done.stdout.strip() == "['app.py']", done.stderr


def test_a_file_only_made_executable_is_not_told(repo):
    assert changes(turn(repo, run("chmod +x app.py"))[1]) == []


def test_the_diffs_of_one_command_have_a_limit_together(repo):
    (repo / "big.txt").write_text("a line of text\n" * 50_000)
    _, steps = turn(repo, run("for i in 1 2 3 4 5 6; do cp big.txt big$i.txt; done"))
    told = changes(steps)
    assert len(told) == 6 and told[0].diff.startswith("@@") and told[-1].diff == TOO_LARGE
    assert sum(len(c.diff) for c in told) < 2 * MAX_COMPARED


def test_many_changed_files_are_counted_and_not_shown_one_by_one(repo):
    _, steps = turn(repo, run(f"for i in $(seq {MAX_SHOWN + 5}); do touch f$i; done"))
    assert len(changes(steps)) == MAX_SHOWN
    assert any("5 more files" in s.title for s in steps if isinstance(s, Traced))
    _, steps = turn(repo, run(f"for i in $(seq {MAX_WAITING + 5}); do touch g$i; done; rm f1"))
    assert any("too many" in s.title for s in steps if isinstance(s, Traced))
