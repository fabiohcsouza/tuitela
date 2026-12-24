"""The names of the chats that Home opens: given with the task, changed by Home, and yours above all."""

import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.home import RenameChat, title_of
from chat.agent.mail import handle
from chat.ui.state import Chat, Entry, Talk
from chat.ui.update import update


@pytest.mark.parametrize(("title", "task", "shown"), [
    ("Approval diff", "BEFORE EDITING: make a worktree", "Approval diff"),
    ("", "BEFORE EDITING: make a worktree.\n\nTASK, asked by the user: show the diff.", "show the diff."),
    ("", "Antes de editar, leia.\n\nTAREFA:\nmostrar o diff", "mostrar o diff"),
    ("", "fix the login\nit fails", "fix the login"),
    ("  two\nlines  ", "x", "two lines")])
def test_the_title_of_a_task(title, task, shown):
    assert title_of(title, task) == shown


def renamed(there: Talk, title: str = "New name", given: str = "Old name"):
    """(model, what the agent hears) of a rename of the chat Home opened as `given`."""

    async def go():
        future = asyncio.get_running_loop().create_future()
        m = Chat(others=(there,), handed=((there.session, given),), entries=(Entry("info", "x"),))
        result = update(m, RenameChat(m.run, handle(there.session), title, future))
        return result[0] if isinstance(result, tuple) else result, future.result()

    return asyncio.run(go())


def test_home_renames_a_chat_it_opened():
    m, problem = renamed(Talk(number=2, session="s2", title="Old name"))
    assert problem == "" and m.others[0].name == "New name" and m.handed == (("s2", "New name"),)


def test_a_name_you_gave_stays():
    m, problem = renamed(Talk(number=2, session="s2", title="Mine"))
    assert "user" in problem and m.others[0].name == "Mine"


def test_home_renames_no_chat_it_did_not_open():
    async def go():
        future = asyncio.get_running_loop().create_future()
        m = Chat(others=(Talk(number=2, session="s2", title="Theirs"),))
        update(m, RenameChat(m.run, handle("s2"), "x", future))
        return future.result()

    assert "not a chat you opened" in asyncio.run(go())
