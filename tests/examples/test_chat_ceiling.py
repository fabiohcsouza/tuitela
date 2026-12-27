"""What a task may spend: sub-agents count in it, a model without a price is held by the tokens, and only you give a
task that reached it another."""

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent.config import LIMIT, TaskLimits
from chat.agent.mail import MailWaiting
from chat.agent.prices import Limits
from chat.agent.stream import Failed
from chat.ui.chats import stopped_at_limit
from chat.ui.mail import HELD, mail_waiting
from chat.ui.state import Chat, Entry
from chat.ui.terminal import wake
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel
from test_chat_limits import call, results, turn, worker

from tuitela import App
from tuitela.testing import Tester

ERROR = f"{LIMIT} of 1,000 tokens for one task"


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


def test_a_sub_agent_spends_from_the_same_limit(tmp_path):
    child: list = []

    async def model(messages, info):
        if "delegate_task" not in [t.name for t in info.function_tools]:
            child.append(1)
            yield call("file_info", path=f"c{len(child)}")  # it never ends by itself
        elif results(messages):
            yield "all done"
        else:
            yield call("delegate_task", agent_name="explorer", task="go")

    stopped = turn(model, tmp_path, tokens=2000)[-1]
    assert isinstance(stopped, Failed) and stopped.limit and 0 < len(child) < 100


@pytest.mark.parametrize("price", [None, Limits()])
def test_a_model_without_a_price_is_held_by_the_tokens(tmp_path, price):
    stopped = turn(worker(10_000, []), tmp_path, dollars=0.01, price=price, tokens=1500)[-1]
    assert isinstance(stopped, Failed) and stopped.limit and "tokens" in stopped.error
    assert TaskLimits().tokens > 0


def limited(**fields) -> Chat:
    return Chat(model=TestModel(), limited=True, entries=(Entry("user", "go"), Entry("error", ERROR)), **fields)


def test_a_message_of_another_chat_does_not_give_the_task_a_new_limit():
    m = limited()
    after = mail_waiting(m, MailWaiting(m.number))
    assert after.limited and not after.busy and after.entries[-1].text == HELD
    assert mail_waiting(after, MailWaiting(m.number)).entries == after.entries  # said once


def test_the_end_of_a_command_does_not_either():
    m = limited(over="ls")
    assert wake(m) == (m, None)


def test_the_limit_is_still_there_after_the_chat_is_closed_and_opened():
    entries = (Entry("user", "go"), Entry("error", ERROR), Entry("peer", "hello", "chat-s2"), Entry("info", HELD))
    assert stopped_at_limit(entries)
    assert not stopped_at_limit((*entries, Entry("user", "Continue")))
    assert not stopped_at_limit((Entry("error", "it failed"),))


def test_the_screen_says_continue_gives_the_whole_limit_again():
    assert "Continue (alt+k): the whole limit again" in Tester(App(limited(), update, view), (100, 30)).screen()
