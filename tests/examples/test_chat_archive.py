"""Archiving chats and projects in the chat example: out of the lists, back whole, and nothing deleted."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import store
from chat.agent.home import general_dir
from chat.ui.chats import projects
from chat.ui.state import Chat, Entry, Talk
from chat.ui.turns import said
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.testing import Tester


def opened(**fields) -> Tester:
    fields = {"model": TestModel(), "session": "s1", "root": Path("/work/api")} | fields
    app = App(Chat(**fields), update, view, keys=AppKeys(quit=("ctrl+c",)), hover=True, border="square")
    return Tester(app, (120, 40), cmds=True)


def saved(session: str, root: Path, text: str = "old talk") -> None:
    store.save_session(session, "x/y", [{"role": "user", "text": text}], (), root=str(root))()


def pick(t: Tester, option: str, row: str) -> Tester:
    return t.press("ctrl+p").type(option).press("enter").type(row).press("enter")


def test_a_saved_chat_leaves_the_lists_and_comes_back_whole(tmp_path):
    saved("20261123-100000", tmp_path)
    saved("20261123-110000", tmp_path, "newer")
    before = store.session_path("20261123-100000").read_text()
    t = pick(opened(), "archive", "old talk")
    assert store.list_sessions() == [("20261123-110000", "newer")]
    assert store.archived_sessions() == [("20261123-100000", "old talk")]
    assert store.archived_path("20261123-100000").read_text() == before
    assert "Archive" in t.screen() and "newer" in t.screen()  # the list is there again for the next one
    t.press("esc")
    pick(t, "bring back", "old talk")
    assert t.model.session == "20261123-100000" and t.model.entries[0].text == "old talk"
    assert store.archived_sessions() == [] and len(store.list_sessions()) == 2


def test_an_open_chat_is_archived_with_its_last_message(tmp_path):
    t = opened(entries=(Entry("user", "first"),), root=tmp_path)
    saved("s1", tmp_path, "first")
    late = store.save_session("s1", "x/y", [], (), root=str(tmp_path))  # asked for before, runs after
    t.app.model = t.model.set(entries=(Entry("user", "first"), Entry("assistant", "last words")))
    pick(t, "archive", "first")
    late()
    assert store.list_sessions() == [] and "last words" in store.archived_path("s1").read_text()
    assert t.model.session != "s1" and not t.model.entries


def test_a_chat_that_is_working_stays(tmp_path):
    saved("s1", tmp_path)
    t = opened(busy=True, entries=(Entry("user", "old talk"),), root=tmp_path)
    pick(t, "archive", "old talk")
    assert "is working" in t.toasts[-1] and t.model.session == "s1" and store.archived_sessions() == []


def test_the_name_of_an_archived_chat_is_not_given_to_another(tmp_path):
    saved("s1", tmp_path)
    store.archive_session("s1", "old")()
    assert store.session_saved("s1")


def test_a_project_goes_with_its_chats_and_opening_it_brings_all_back(tmp_path):
    web, api = tmp_path / "webshop", tmp_path / "api"
    web.mkdir()
    api.mkdir()
    saved("20261123-100000", web, "about the web")
    saved("20261123-110000", api, "about the api")
    t = opened(root=api, others=(Talk(number=2, root=web, session="s2", entries=(Entry("user", "open one"),)),))
    pick(t, "archive", web.name)
    assert "Its open chats close" in t.screen()
    t.press("left", "enter").press("esc")
    assert [t.number for t in t.model.talks] == [1]
    assert projects(t.model) == (api, general_dir())  # nor can Home hand it a task
    assert store.list_sessions() == [("20261123-110000", "about the api")]
    assert store.archived_projects() == (web,) and store.session_saved("s2")
    pick(t, "bring back", web.name)
    assert t.model.root == web and store.archived_projects() == ()
    assert {title for _, title in store.list_sessions()} == {"about the web", "about the api", "open one"}


def test_the_project_on_the_screen_leaves_an_empty_chat_in_the_general_one(tmp_path):
    t = opened(root=tmp_path, entries=(Entry("user", "hi"),))
    pick(t, "archive", tmp_path.name)
    t.press("left", "enter")
    assert t.model.root == general_dir() and not t.model.entries and store.archived_projects() == (tmp_path,)


def test_a_file_that_cannot_be_moved_is_said_and_stays(tmp_path, monkeypatch):
    saved("s1", tmp_path)
    monkeypatch.setattr(store, "archived_path", lambda name: store.session_path(name) / "x" / "y")
    t = opened(session="s9")
    pick(t, "archive", "old talk")
    assert "could not archive" in t.toasts[-1] and store.list_sessions() == [("s1", "old talk")]


def test_nothing_archived_says_so():
    t = opened()
    t.press("ctrl+p").type("bring back").press("enter")
    assert "nothing is archived" in t.toasts[-1]


def test_a_broken_list_of_projects_archives_none(tmp_path):
    for text in ("{", "3", '{"a": 1}', "[3]"):
        store.state_dir().mkdir(parents=True, exist_ok=True)
        (store.state_dir() / "archived.json").write_text(text)
        assert store.archived_projects() == ()


def test_a_file_changed_by_hand_neither_breaks_the_lists_nor_chooses_where_to_write(tmp_path):
    for n, entries in enumerate(("null", '["x"]', '[{"role": "user", "text": 3}]')):
        path = store.archived_path(f"20261123-10000{n}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'{{"id": "../../../escaped", "entries": {entries}}}')
    assert len(store.archived_sessions()) == 3
    assert store.load_session("20261123-100001")().id == "20261123-100001"


def test_a_saved_message_that_is_not_text_is_read_as_text(tmp_path):
    odd = {"role": "tool", "text": 2, "detail": None, "received": ["a line"]}
    store.save_session("s2", "x/y", [odd], (), root=str(tmp_path))()
    (entry,) = store.entries_of("s2")
    assert (entry["text"], entry["detail"], entry["received"], entry["foot"]) == ("2", "", "['a line']", "")
    assert said((Entry(**{k: entry[k] for k in ("role", "text", "detail", "received")}),))
