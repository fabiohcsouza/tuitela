"""A chat that edits while another works in the project gets a git worktree of its own, with what was not committed."""

import asyncio
import os
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent.acp.session import Chosen
from chat.agent.acp.turn import Turn
from chat.agent.basic import given_variables
from chat.agent.env import Variable, save_variable
from chat.agent.grants import Grant, allowed_commands, save_grant
from chat.agent.library import Switch
from chat.agent.notes import memory_dir
from chat.agent.project import own_instructions
from chat.agent.providers import ACP, Provider
from chat.agent.reads import DENY, READ, ReadRules
from chat.agent.request import Request
from chat.agent.store import archive_session, load_session
from chat.agent.stream import Delta, Done
from chat.agent.tree import make as make_module
from chat.agent.tree.make import in_tree, leave, make
from chat.agent.tree.place import TreeKept, TreeMade, project_of, tree_of, trees_dir
from chat.ui import commands
from chat.ui.archive import put_off, put_project_away
from chat.ui.bench.update import OpenFile, unsaved
from chat.ui.chats import autosave, close, close_tab, cmd_close, left_behind, unsaved_in
from chat.ui.home import who_works
from chat.ui.resume import folder_of, record
from chat.ui.state import Chat
from chat.ui.terminal import play
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai import CancellationToken
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.testing import Tester
from tuitela.widgets.terminal import TerminalState


def git(root: Path, *words: str) -> str:
    who = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
    return subprocess.run(["git", *who, "-C", str(root), *words], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def project(tmp_path) -> Path:
    root = tmp_path / "api"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / ".gitignore").write_text("*.log\n__pycache__/\n")
    for name in ("app.py", "old.py", "same.py"):
        (root / name).write_text(f"# {name}\n")
    git(root, "add", ".gitignore", "app.py", "old.py", "same.py")
    git(root, "commit", "-q", "-m", "first")
    return root


def changed(root: Path) -> Path:
    """The project with work that nobody committed."""
    (root / "app.py").write_text("# changed\n")
    (root / "old.py").unlink()
    (root / "new dir").mkdir()
    (root / "new dir" / "é.py").write_text("# new\n")
    (root / "staged.py").write_text("# staged\n")
    git(root, "add", "staged.py")
    (root / "build.log").write_text("ignored")
    (root / ".env").write_text("TOKEN=fake-secret-value\n")
    return root


# ---------------------------------------------------------------- making and leaving it


def test_it_brings_what_was_not_committed_and_leaves_the_project_as_it_was(project):
    before = git(changed(project), "status", "--porcelain")
    tree = make(project, "s1")
    assert tree.root.is_relative_to(trees_dir()) and not tree.root.is_relative_to(project)
    assert (tree.root / "app.py").read_text() == "# changed\n" and not (tree.root / "old.py").exists()
    assert (tree.root / "new dir" / "é.py").exists() and (tree.root / "staged.py").exists()
    assert (tree.root / "same.py").exists() and not (tree.root / "build.log").exists()
    assert git(project, "status", "--porcelain") == before and git(project, "branch", "--show-current") == "main\n"
    assert git(tree.root, "branch", "--show-current").strip() == tree.branch
    assert git(tree.root, "rev-parse", "HEAD") == git(project, "rev-parse", "HEAD")


def test_a_secret_stays_behind_and_the_agent_hears_of_it(project):
    tree = make(changed(project), "s1")
    assert not (tree.root / ".env").exists() and tree.left == (".env",)
    told = own_instructions(tree.root)[-1]
    assert ".env" in told and tree.branch in told and str(project) in told and "fake-secret-value" not in told


def test_what_your_rules_deny_stays_behind(project):
    save_grant(Grant("private/**", str(project), READ, DENY))
    (project / "private").mkdir()
    (project / "private" / "plan.md").write_text("no")
    assert make(project, "s1").left == ("private/plan.md",)


def test_a_folder_that_became_a_link_is_not_written_through(project, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / "lib").symlink_to(outside)
    git(project, "add", "lib")
    git(project, "commit", "-q", "-m", "link")
    (project / "lib").unlink()
    (project / "lib").mkdir()
    (project / "lib" / "a.py").write_text("# mine\n")
    tree = make(project, "s1")
    assert (tree.root / "lib" / "a.py").read_text() == "# mine\n" and not list(outside.iterdir())


def test_a_folder_that_became_a_link_to_another_of_the_project_comes_as_the_link(project):
    (project / "lib").mkdir()
    (project / "lib" / "a.py").write_text("# a\n")
    git(project, "add", "lib/a.py")
    git(project, "commit", "-q", "-m", "lib")
    (project / "lib").rename(project / "src")
    (project / "lib").symlink_to("src")
    tree = make(project, "s1")
    assert (tree.root / "lib").readlink() == Path("src") and (tree.root / "lib" / "a.py").read_text() == "# a\n"


def test_no_hook_of_the_project_runs(project, tmp_path):
    hook = project / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {tmp_path}/ran\n")
    hook.chmod(0o755)
    make(project, "s1")
    assert not (tmp_path / "ran").exists()


def test_too_much_to_copy_makes_none_and_leaves_nothing(project, monkeypatch):
    monkeypatch.setattr(make_module, "MAX_COPY", 3)
    with pytest.raises(OSError, match="uncommitted"):
        make(changed(project), "s1")
    assert git(project, "branch", "--format=%(refname:short)") == "main\n"
    assert len(git(project, "worktree", "list").splitlines()) == 1 and not list(trees_dir().iterdir())


def test_two_for_the_same_conversation_have_two_names(project):
    first, second = make(project, "s1"), make(project, "s1")
    assert first.root != second.root and first.branch != second.branch


def test_one_with_nothing_new_goes_away_with_its_branch(project):
    tree = make(changed(project), "s1")
    (tree.root / "__pycache__").mkdir()
    (tree.root / "__pycache__" / "app.pyc").write_text("cache")
    assert leave(tree.root)() is None
    assert not tree.root.exists() and git(project, "branch", "--format=%(refname:short)") == "main\n"
    assert (project / "app.py").read_text() == "# changed\n" and project_of(tree.root) == project


def edit(root: Path) -> None:
    (root / "app.py").write_text("# by the agent\n")


def add_new(root: Path) -> None:
    (root / "more.py").write_text("")


def add_ignored(root: Path) -> None:
    (root / "result.log").write_text("hours of work")


def commit(root: Path) -> None:
    git(root, "commit", "-q", "--allow-empty", "-m", "work")


def commit_elsewhere(root: Path) -> None:
    git(root, "switch", "-q", "-c", "other")


def only_stage(root: Path) -> None:
    (root / "same.py").write_text("# staged\n")
    git(root, "add", "same.py")
    (root / "same.py").write_text("# same.py\n")


def patch_a_kept_module(root: Path) -> None:
    (root / "node_modules" / "patched.js").write_text("// by the agent\n")


def add_a_kept_module(root: Path) -> None:
    (root / "node_modules" / "new.js").write_text("// by the agent\n")


def let_it_run(root: Path) -> None:
    (root / "app.py").chmod(0o755)


@pytest.mark.parametrize("work", [edit, add_new, add_ignored, commit, commit_elsewhere, only_stage,
                                  patch_a_kept_module, add_a_kept_module,
                                  pytest.param(let_it_run, marks=pytest.mark.skipif(os.name == "nt", reason="modes"))])
def test_one_with_work_in_it_stays(project, work):
    (project / "node_modules").mkdir()
    (project / "node_modules" / "patched.js").write_text("// kept in git\n")
    git(project, "add", "node_modules/patched.js")
    git(project, "commit", "-q", "-m", "patch")
    tree = make(changed(project), "s1")
    work(tree.root)
    assert leave(tree.root)() == TreeKept(tree.root, tree.branch) and tree.root.is_dir()


def test_one_where_something_still_ran_stays(project):
    tree = make(project, "s1")
    assert leave(tree.root, quiet=False)() == TreeKept(tree.root, tree.branch) and tree.root.is_dir()


def test_a_folder_that_is_not_one_is_never_removed(project):
    assert leave(project)() is None and project.is_dir() and tree_of(project) is None


# ---------------------------------------------------------------- what is of the project


def test_what_you_set_for_the_project_holds_in_it(project):
    save_variable(Variable("PORT", "", "8000", False, str(project)))()
    save_grant(Grant("pytest", str(project)))
    save_grant(Grant("same.py", str(project), READ, DENY))
    save_grant(Grant(f"{project}/app.py", "", READ, DENY))
    root = make(project, "s1").root
    assert given_variables(root) == {"PORT": "8000"} and allowed_commands(root) == ("pytest",)
    assert ReadRules(root).verdict("same.py").verdict == DENY
    assert ReadRules(root).verdict("app.py").verdict == DENY  # a whole path of the project
    assert ReadRules(root).verdict("old.py").verdict != DENY
    assert not Switch(True, (str(project),)).on(root) and Switch().flipped(root).but == (str(project),)
    assert memory_dir(root) == memory_dir(project)


# ---------------------------------------------------------------- the chat


def opened(root: Path, **kw) -> Tester:
    start = {"model": TestModel(), "root": root, "branch": "main", "session": "s1", "mode": "edit", **kw}
    return Tester(App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)),
                      confirm_quit=commands.exit_question), (150, 36))


def heard(cmd) -> list:
    async def run():
        return [msg async for msg in cmd()]

    return asyncio.run(run())


def in_mode(t: Tester, mode: str) -> Tester:
    while t.model.acting_mode != mode:
        t.press("shift+tab")
    return t


def request(root: Path) -> Request:
    return Request(TestModel(), "go", (), 7, CancellationToken(), root=root, session="s2")


def asks(seen: list):
    def ask(req):
        async def stream():
            seen.append(req)
            yield Delta(req.run, "done")

        return stream

    return ask


def test_the_turn_goes_on_in_the_worktree(project):
    seen: list = []
    made, said = heard(in_tree(request(project), asks(seen)))
    assert isinstance(made, TreeMade) and made.root.is_dir() and said == Delta(7, "done")
    assert seen[0].root == made.root and seen[0].moved


def test_without_one_the_turn_goes_on_in_the_project_and_says_why(project, monkeypatch):
    def broken(*_args):
        raise OSError("no space left")

    monkeypatch.setattr(make_module, "make", broken)
    seen: list = []
    made, _ = heard(in_tree(request(project), asks(seen)))
    assert made.problem == "no space left" and seen[0].root == project and not seen[0].moved


def turn_of(t: Tester, monkeypatch) -> list[bool]:
    """Whether each turn begins in a worktree of its own."""
    found = []

    def noted(req, ask):
        found.append(True)
        return ask(req)

    monkeypatch.setattr("chat.ui.turns.in_tree", noted)
    before = t.model.run
    t.type("add a test").press("enter")
    assert t.model.run != before
    return found


def test_a_chat_that_edits_beside_another_gets_one(project, monkeypatch):
    t = in_mode(opened(project).type("fix").press("enter").press("ctrl+n"), "edit")
    assert turn_of(t, monkeypatch) == [True]


def test_one_that_is_alone_or_only_reads_does_not(project, monkeypatch):
    assert turn_of(opened(project), monkeypatch) == []
    assert turn_of(opened(project).type("fix").press("enter").press("ctrl+n"), monkeypatch) == []


def test_a_folder_without_git_goes_on_as_it_was(tmp_path, monkeypatch):
    t = in_mode(opened(tmp_path).type("fix").press("enter").press("ctrl+n"), "edit")
    assert turn_of(t, monkeypatch) == []


def in_its_tree(project: Path) -> tuple[Tester, Path]:
    t = in_mode(opened(project).type("fix").press("enter").press("ctrl+n"), "edit")
    t.type("add a test").press("enter")
    tree = make(project, t.model.session)
    return t.send(TreeMade(t.model.run, tree.root, tree.branch, tree.left)), tree.root


def test_the_chat_shows_where_it_works_and_stays_in_its_project(project):
    t, root = in_its_tree(project)
    m = t.model
    assert m.root == root and m.project == project and m.branch == tree_of(root).branch
    assert m.branch in t.screen() and m.branch in m.entries[-1].text and "api" in t.screen()
    assert t.screen().count(root.name) <= 2  # the list of chats has one group, by the project
    t.press("ctrl+n")
    assert t.model.root == project


def test_a_chat_with_its_own_does_not_occupy_the_project(project):
    t, root = in_its_tree(project)

    def busy_in(folder: Path) -> tuple:
        future = asyncio.new_event_loop().create_future()
        who_works(t.model, type("Asked", (), {"root": folder, "future": future}))
        return future.result()

    assert len(busy_in(project)) == 1 and len(busy_in(root)) == 1


def test_a_second_turn_stays_in_it(project, monkeypatch):
    t, _ = in_its_tree(project)
    t.send(Done(t.model.run, (), (1, 1)))
    assert turn_of(t, monkeypatch) == []


def test_it_comes_back_in_it_while_it_is_there(project):
    t, root = in_its_tree(project)
    kept = record(t.model)
    assert folder_of(kept) == root
    autosave(t.model)()
    saved = load_session(t.model.session)()
    assert saved.root == str(project) and saved.setup["tree"] == str(root)
    fresh = opened(project, session="new").send(saved)
    assert fresh.model.root == root and fresh.model.project == project
    leave(root)()
    assert folder_of(kept) == project
    assert opened(project, session="new").send(saved).model.root == project


def test_closing_the_chat_tells_where_its_work_stays(project):
    t, root = in_its_tree(project)
    t.send(TreeKept(root, tree_of(root).branch))
    assert tree_of(root).branch in t.toasts[-1]


def test_one_made_for_a_chat_that_closed_meanwhile_is_removed(project):
    t = opened(project)
    tree = make(project, "gone")
    t = Tester(App(t.model, update, view), (150, 36), cmds=True)
    t.send(TreeMade(99, tree.root, tree.branch, ()))
    assert not tree.root.exists() and t.model.root == project


def test_closing_removes_one_with_nothing_new(project):
    t, root = in_its_tree(project)
    m = t.model
    done = Tester(App(m.set(busy=False, token=None), update, view), (150, 36), cmds=True)
    done.type("/close").press("enter")
    assert not root.exists() and done.model.root == project


def test_a_worktree_you_removed_yourself_gives_the_project_back(project, monkeypatch):
    t, root = in_its_tree(project)
    t.send(Done(t.model.run, (), (1, 1)))
    git(project, "worktree", "remove", "--force", str(root))
    turn_of(t, monkeypatch)
    assert t.model.root == project and t.model.branch == "main"


def test_the_agent_that_goes_on_in_a_session_hears_of_the_move(project):
    tree = make(project, "s1")
    req = replace(request(tree.root), model=Chosen(Provider("x", "X", "x", api=ACP), "m"))
    assert Turn(req).moved() == [] and tree.branch in Turn(replace(req, moved=True)).moved()[0]


def with_typed(project: Path) -> tuple[Tester, Path]:
    """The chat ended its turn, and a file of its worktree is open with a change nobody saved."""
    t, root = in_its_tree(project)
    m = t.send(Done(t.model.run, (), (1, 1))).model
    t = Tester(App(m, update, view), (150, 36), cmds=True).send(OpenFile("app.py")).press("x")
    assert [b.name for b in t.model.bench.editor.dirty] == ["app.py"]
    return t, root


def test_closing_asks_before_it_loses_what_you_typed_in_a_file_of_it(project):
    t, root = with_typed(project)
    chats = len(t.model.talks)
    closed = close_tab(t.model, next(i for i, talk in enumerate(t.model.talks) if talk.number == t.model.number))
    assert closed[0].number == t.model.number  # the × of the tab asks too
    assert cmd_close(t.model)[0] is t.model and len(t.model.talks) == chats and root.is_dir()
    left = close(t.model)[0]
    assert unsaved(left) == [] and len(left.talks) == chats - 1


def test_a_chat_with_a_change_in_the_editor_is_not_archived(project):
    t, root = with_typed(project)
    m, _ = put_off(t.model, [t.model.set(others=())], archive_session, "s2", "x")
    assert m is t.model and root.is_dir()


def test_archiving_the_project_leaves_the_chat_in_its_place_when_it_is_refused(project):
    t, _ = with_typed(project)
    idle = t.model.set(others=tuple(o.set(busy=False, token=None) for o in t.model.others))
    m, _ = put_project_away(idle, root=project)
    assert m is idle and unsaved_in(m, m) == ["app.py"]


def test_the_worktree_stays_while_another_chat_is_in_it(project):
    t, root = with_typed(project)
    beside = t.model.others[0].set(root=root, busy=False, token=None)
    m = t.model.set(others=(beside,))
    assert unsaved_in(m, m) == [] and left_behind(m, m) is None and unsaved(close(m)[0]) == ["app.py"]
    assert put_project_away(m, root=project)[0] is m  # both would close, and the change with them


def test_a_chat_with_a_message_that_waits_is_not_archived(project):
    m = opened(project).model.set(queued=("later",))
    assert put_project_away(m, root=project)[0] is m


def test_a_command_of_the_agent_does_not_run_in_the_terminal_of_the_other_folder(project):
    t, root = in_its_tree(project)
    term = TerminalState(cwd=str(project))
    term.session.process = SimpleNamespace(running=True, busy=False)
    m, said = play(t.model.set(term=term), command="git checkout .")
    assert m.played == "" and str(project) in str(said)
    assert play(t.model, command="git status")[0].term.cwd == str(root)
