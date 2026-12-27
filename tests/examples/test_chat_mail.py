"""What a chat keeps for the next time it opens: messages nobody read, and the tasks Home handed out."""

import asyncio
import json
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai")
pytest.importorskip("pydantic_ai_harness")

from chat.agent import store
from chat.agent.home import HOME
from chat.agent.mail import Mailed
from chat.agent.mailbox import Mailbox, mail_path
from chat.ui.chats import WAITING
from chat.ui.home import handed_rows, open_handed
from chat.ui.mail import peer
from chat.ui.state import Chat, Entry, Talk
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.messages import ModelRequest, ModelSource
from pydantic_ai.models.test import TestModel
from pydantic_ai_harness.memory import MemorySnapshotPart
from pydantic_ai_harness.peers import PeerMessage, PeerSender

from tuitela import App
from tuitela.testing import Tester

WIDE = (150, 40)


def letter(text: str, sender: str = "3") -> PeerMessage:
    return PeerMessage(id=f"m{sender}", sender=PeerSender(id=sender, handle=f"chat-{sender}", workspace="/work/web"),
                       recipient="1", text=text, sent_at=datetime.now(timezone.utc))


def left_in(session: str, *letters: PeerMessage) -> None:
    async def receive() -> None:
        for one in letters:
            await Mailbox(session).inbox.receive(one)

    asyncio.run(receive())


def pending(mail: Mailbox) -> list[Any]:
    return list(asyncio.run(mail.inbox.pending()))


def loaded(session: str) -> Any:
    return store.load_session(session)()


def test_a_message_nobody_read_is_there_when_the_chat_comes_back():
    store.save_session("s2", "m", [{"role": "user", "text": "hello"}], (), root="/")()
    left_in("s2", letter("the port is 8080"))
    m = update(Chat(session="s1", model=TestModel()), loaded("s2"))
    assert [e.role for e in m.entries[:3]] == ["user", "peer", "info"]
    assert m.entries[1].text == "the port is 8080" and m.entries[2].text == WAITING and not m.busy
    assert [p.text for p in pending(m.mail)] == ["the port is 8080"]


def test_a_message_that_was_shown_is_not_shown_twice():
    store.save_session("s2", "m", [{"role": "peer", "text": "the port is 8080"}], (), root="/")()
    left_in("s2", letter("the port is 8080"))
    m = update(Chat(session="s1", model=TestModel()), loaded("s2"))
    assert [e.role for e in m.entries].count("peer") == 1


def test_the_file_of_the_messages_is_only_yours():
    left_in("s2", letter("from the third"))
    if sys.platform != "win32":
        assert stat.S_IMODE(mail_path("s2").stat().st_mode) == 0o600


def test_a_chat_keeps_its_address_when_the_app_opens_again():
    """Its number is of another chat then, and an agent remembers who it wrote to."""
    names = {peer(Talk(number=n, session="s2")).info.handle for n in (2, 5)}
    assert names == {"chat-s2"} and peer(Talk(number=2, session="s3")).info.handle == "chat-s3"


def test_an_older_save_never_replaces_a_later_one():
    older, later = (store.save_session("s2", "m", [{"role": "user", "text": text}], (), root="/")
                    for text in ("one", "two"))
    later()
    older()
    assert loaded("s2").entries[0]["text"] == "two"


def test_saves_at_the_same_time_leave_a_whole_file():
    for _ in range(20):
        saves = [store.save_session("s2", "m", [{"role": "user", "text": "x" * size}], (), root="/")
                 for size in (400_000, 10, 200_000, 7)]
        with ThreadPoolExecutor(4) as pool:
            for done in [pool.submit(save) for save in saves]:
                done.result()
        assert loaded("s2").entries[0]["text"] == "x" * 7


@pytest.mark.parametrize("content", [b"{ not json", b"\xff", b"[]", b'{"messages": [{"text": "x"}]}',
                                     b'{"messages": [{"text": "x", "sender": {"id": "1", "handle": "h"}}]}'])
def test_a_file_that_cannot_be_read_is_put_aside(content):
    path = mail_path("s2")
    path.parent.mkdir(parents=True)
    path.write_bytes(content)
    mail = Mailbox("s2")
    mail.left()
    assert pending(mail) == [] and path.with_suffix(".bad").read_bytes() == content


def test_a_chat_that_only_got_a_message_is_saved():
    there = Talk(number=2, session="s2", title="the api", mail=Mailbox("s2"))
    start = Chat(session="s1", number=1, others=(there,), model=TestModel())
    Tester(App(start, update, view), WIDE, cmds=True).send(Mailed(start.run, 2, "the port is 8080"))
    assert json.loads(store.session_path("s2").read_text(encoding="utf-8"))["entries"][0]["text"] == "the port is 8080"


def test_home_shows_the_tasks_it_handed_out_and_opens_them(tmp_path):
    there = Talk(number=2, session="s2", root=tmp_path, title="fix the login", busy=True)
    m = Chat(number=HOME, session=store.HOME_SESSION, model=TestModel(), others=(there,), entries=(Entry("info", "x"),),
             handed=(("s9", "write the docs"), ("s2", "fix the login")))
    screen = Tester(App(m, update, view), WIDE).screen()
    panel = screen[screen.index("Handed out"):]
    assert panel.index("fix the login") < panel.index("write the docs")  # the latest first
    assert "Working" in panel and "Closed" in panel and len(handed_rows(m)) == 2
    assert open_handed(m, "s2")[0].number == 2 and callable(open_handed(m, "s9")[1])


def test_the_tasks_it_handed_out_come_back_with_it():
    store.save_session("s2", "m", [{"role": "user", "text": "x"}], (), root="/", handed=(("s9", "write the docs"),))()
    assert loaded("s2").handed == (("s9", "write the docs"),)


OPENING = """
import runpy, sys
import tuitela
from tuitela.testing import Tester

HEAVY = {"pydantic_ai", "pydantic_ai_harness", "anthropic", "openai", "fastmcp"}

def opened(app):
    if sys.argv[2:]:  # a conversation to read before anything else
        from chat.agent.store import load_session
        print(type(load_session(sys.argv[2])().history[0].parts[0]).__name__)
        return
    screen = Tester(app, (150, 40)).screen()
    assert not HEAVY & set(sys.modules), HEAVY & set(sys.modules)
    from chat.agent.warm import load_libraries
    load_libraries()
    assert HEAVY <= set(sys.modules), HEAVY - set(sys.modules)

tuitela.App.run = lambda app, *args, **kw: opened(app)
runpy.run_path(sys.argv[1], run_name="__main__")
"""


@pytest.mark.skipif(sys.version_info < (3, 15), reason="lazy imports are of Python 3.15")
def test_the_screen_opens_without_the_libraries_of_the_agent():
    chat = Path(__file__).parents[2] / "examples" / "chat"
    done = subprocess.run([sys.executable, "-c", OPENING, str(chat)], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


PARTS = """
import sys
sys.path.insert(0, sys.argv[1])
sys.set_lazy_imports_filter(lambda importer, _name, _names: importer.split(".", maxsplit=1)[0] in ("chat", "__main__"))
sys.set_lazy_imports("all")
import chat.agent.build, chat.ui.update
from chat.agent import warm
from pydantic_ai import messages

chat.agent.build.__name__, chat.ui.update.__name__
def under(kind):
    return {kind}.union(*map(under, kind.__subclasses__()))

def parts():
    kinds = [k for name, k in vars(messages).items() if name.endswith("Part") and isinstance(k, type)]
    return set().union(*map(under, kinds))

warm.load_parts()
before = parts()
assert "anthropic" not in sys.modules and "fastmcp" not in sys.modules
warm.load_libraries()
assert "anthropic" in sys.modules
assert parts() == before, parts() - before
"""


@pytest.mark.skipif(sys.version_info < (3, 15), reason="lazy imports are of Python 3.15")
def test_every_part_a_conversation_can_have_is_known_before_it_is_read():
    examples = Path(__file__).parents[2] / "examples"
    done = subprocess.run([sys.executable, "-c", PARTS, str(examples)], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


@pytest.mark.skipif(sys.version_info < (3, 15), reason="lazy imports are of Python 3.15")
def test_a_saved_part_of_the_harness_comes_back_as_itself():
    snapshot = MemorySnapshotPart(content="notes", source=ModelSource(author="agent"), scope_hash="a", memory_id="b")
    store.save_session("s2", "m", [{"role": "user", "text": "x"}], (ModelRequest(parts=[snapshot]),), root="/")()
    chat = Path(__file__).parents[2] / "examples" / "chat"
    done = subprocess.run([sys.executable, "-c", OPENING, str(chat), "s2"], capture_output=True, text=True, check=False)
    assert done.stdout.strip() == "MemorySnapshotPart" and "Unknown" not in done.stderr, done.stderr
