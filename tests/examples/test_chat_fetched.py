"""The chat example: skills from a repository, which you read before they are kept."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import fetched
from chat.agent.fetched import address, fetch, install, is_new, review_lines, warnings
from chat.agent.library import ARCHIVE, SKILLS, Switch, create, path_of, set_switch, shelf, switch_of
from chat.agent.skills import files_of, skills_of
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App
from tuitela.testing import Tester

SOURCE = "them/skills"
TEXT = "---\nname: {name}\ndescription: How to {name}\n---\n\nDo it well.\n"


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    """A repository on this disk, in the place of the one of the address."""
    folder = tmp_path / "theirs"
    (folder / "skills/lint/scripts").mkdir(parents=True)
    (folder / "skills/lint/SKILL.md").write_text(TEXT.format(name="lint"))
    script = folder / "skills/lint/scripts/run.sh"
    script.write_text("echo lint\n")
    script.chmod(0o755)
    (folder / "skills/lint/.hidden").write_text("x")
    (folder / "skills/lint/passwd").symlink_to("/etc/passwd")
    (folder / ".claude/skills/tidy").mkdir(parents=True)
    (folder / ".claude/skills/tidy/SKILL.md").write_text(TEXT.format(name="tidy"))
    (folder / "bad").mkdir()
    (folder / "bad/SKILL.md").write_text("nothing")
    git(folder, "init", "-q")
    commit(folder)
    monkeypatch.setattr(fetched, "PROTOCOLS", "file")
    monkeypatch.setattr(fetched, "address", lambda _text: f"file://{folder}")
    return folder


def git(folder: Path, *words: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *words], cwd=folder, check=True)


def commit(folder: Path) -> None:
    git(folder, "add", ".")
    git(folder, "-c", "commit.gpgsign=false", "commit", "-qm", "x")


def chat(root: Path) -> Tester:
    return Tester(App(Chat(model=TestModel(), root=root, session="s1"), update, view), (120, 44), cmds=True)


@pytest.mark.parametrize(("text", "url"), [
    ("a/b", "https://github.com/a/b"), (" https://host.com/a/b.git/ ", "https://host.com/a/b.git"),
    ("git@host.com:a/b.git", "git@host.com:a/b.git"), ("ssh://git@host.com:22/a/b", "ssh://git@host.com:22/a/b")])
def test_the_addresses_it_takes(text, url):
    assert address(text) == url


@pytest.mark.parametrize("text", ["", "a", "-a/b", "../b", "--upload-pack=x/y", "https://me:key@host.com/a/b",
                                  "ext::sh -c x", "file:///etc", "/etc/x", "http://host.com/a/b", "a/b c",
                                  "git@-oProxyCommand=x:a/b", "ssh://-oProxyCommand=x/a",
                                  "https://github.com/a/b/tree/main/skills"])
def test_what_is_not_an_address(text):
    with pytest.raises(ValueError):
        address(text)


def test_it_reads_the_skills_without_links_nor_hidden_files(repo):
    done = fetch(SOURCE)()
    found = {one.name: one for one in done.found}
    assert set(found) == {"lint", "tidy", "bad"} and found["bad"].error
    assert [path for path, _ in found["lint"].files] == ["SKILL.md", "scripts/run.sh"]
    assert set(found["lint"].left) == {".hidden", "passwd"}
    assert "\n".join(review_lines(found["lint"])).count("echo lint") == 1


def test_a_repository_that_is_not_there_says_so(repo, monkeypatch):
    monkeypatch.setattr(fetched, "address", lambda _text: "file:///nowhere")
    assert "nowhere" in fetch(SOURCE)().error


def test_a_skill_too_big_to_be_read_is_not_offered(repo, monkeypatch):
    monkeypatch.setattr(fetched, "MAX_BYTES", 10)
    assert all(one.error for one in fetch(SOURCE)().found)


def test_what_does_not_show_is_written_as_its_code(repo):
    (repo / "skills/lint/SKILL.md").write_text(TEXT.format(name="lint") + "hi\u200bthere\x1b[2J\n")
    commit(repo)
    one = next(one for one in fetch(SOURCE)().found if one.name == "lint")
    lines = "\n".join(review_lines(one))
    assert "hi<U+200B>there<U+001B>[2J" in lines and warnings(one)


def test_installed_it_is_off_and_does_not_run(repo, root):
    done = fetch(SOURCE, "lint")()
    install(SOURCE, done.found)
    assert files_of("lint") == ("SKILL.md", "scripts/run.sh") and skills_of(root) == ()
    assert not (shelf(SKILLS) / "lint/scripts/run.sh").stat().st_mode & 0o111
    assert switch_of(SKILLS, "lint").source == SOURCE and not is_new(done.found[0])


def test_a_new_version_shows_what_changed_and_stays_on_where_it_was(repo, root):
    install(SOURCE, fetch(SOURCE, "lint")().found)
    set_switch(SKILLS, "lint", switch_of(SKILLS, "lint").flipped(root))
    (repo / "skills/lint/SKILL.md").write_text(TEXT.format(name="lint").replace("well", "fast"))
    (repo / "skills/lint/scripts/run.sh").unlink()
    commit(repo)
    done = fetch(SOURCE, "lint")()
    lines = review_lines(done.found[0])
    assert "-Do it well." in lines and "+Do it fast." in lines and "- scripts/run.sh goes away" in lines
    install(SOURCE, done.found)
    assert [s.name for s in skills_of(root)] == ["lint"] and files_of("lint") == ("SKILL.md",)
    assert len(list(shelf(ARCHIVE).iterdir())) == 1


def test_one_that_takes_the_place_of_yours_starts_off(repo, root):
    create(SKILLS, "lint", TEXT.format(name="lint"))
    set_switch(SKILLS, "lint", Switch())
    install(SOURCE, fetch(SOURCE, "lint")().found)
    assert skills_of(root) == () and not switch_of(SKILLS, "lint").every


def test_you_read_them_and_only_the_accepted_ones_are_kept(repo, root):
    t = chat(root).type("/skills").press("enter", "down", "enter").type(SOURCE).press("enter")
    assert "Skills of them/skills" in t.screen() and "Do it well." in t.screen()
    t.press("enter")  # none accepted
    assert not shelf(SKILLS).exists() or not list(shelf(SKILLS).iterdir())
    t.press("enter").type(SOURCE).press("enter", " ", "enter")
    assert len(list(shelf(SKILLS).iterdir())) == 1 and "off" in " ".join(t.toasts)
    assert path_of(SKILLS, "tidy").exists() != path_of(SKILLS, "lint").exists()


@pytest.mark.parametrize("fields", [
    "a: &a [x,x]\nb: &b [*a,*a]\ndescription: *b", "x: !!timestamp zz", "x: !!bool zz", "x: " + "[" * 3000])
def test_fields_made_to_break_it_only_leave_that_skill_out(repo, fields):
    (repo / "bad/SKILL.md").write_text(f"---\n{fields}\n---\nx")
    commit(repo)
    found = {one.name: one for one in fetch(SOURCE)().found}
    assert found["bad"].error and not found["lint"].error


def test_a_repository_with_too_much_is_not_written_to_the_disk(repo, monkeypatch):
    monkeypatch.setattr(fetched, "MAX_COPY", 50)
    assert "more than" in fetch(SOURCE)().error


@pytest.mark.parametrize("char", ["\u115f", "\u1160", "\u034f", "\u2800", "\u3164", "\ufe0f", "\U000e0100", "\u202e"])
def test_what_draws_as_nothing_is_written_as_its_code(repo, char):
    text = TEXT.format(name="lint").replace("How", f"How{char}")
    (repo / "skills/lint/SKILL.md").write_text(text)
    commit(repo)
    one = next(one for one in fetch(SOURCE)().found if one.name == "lint")
    code = f"<U+{ord(char):04X}>"
    assert code in one.about and code in "\n".join(review_lines(one))
