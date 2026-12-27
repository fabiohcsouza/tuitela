"""The tools of an MCP server on for Home: in a turn another chat started, each call asks you first."""

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent import mcp
from chat.agent.bridge import ALWAYS, NO, YES
from chat.agent.servers import Server
from pydantic_ai import FunctionToolset
from test_chat_guest import letter, project, turn  # noqa: F401 - `project` is a fixture

CALL = ("mcp_notes_look", {})


@pytest.fixture
def ran(project, monkeypatch) -> list:  # noqa: F811
    """The calls that reached a server, on for the folder Home runs in here."""
    calls: list = []

    def look(project: str = "") -> str:
        calls.append(project)
        return "seen"

    monkeypatch.setattr(mcp, "servers", lambda: (Server("notes", "fake", projects=(str(project.parent),)),))
    monkeypatch.setattr(mcp, "_connect", lambda *_: FunctionToolset([look]))
    return calls


@pytest.mark.parametrize("mode", ["read-only", "full"])
def test_each_call_asks_and_a_no_runs_nothing(project, ran, mode):  # noqa: F811
    _, asked = turn(project, [CALL], mail=(letter(),), mode=mode, say=NO)
    assert len(asked) == 1 and asked[0].options == (YES, NO) and asked[0].chats == ("chat-s1",) and not ran


def test_a_yes_holds_for_that_call_alone_and_what_you_allowed_before_does_not(project, ran):  # noqa: F811
    remembered: set = set()
    turn(project, [CALL], say=ALWAYS, guest=False, mode="read-only", remembered=remembered)
    _, asked = turn(project, [CALL, CALL], say=YES, mail=(letter(),), remembered=remembered)
    assert len(asked) == 2 and len(ran) == 3


def test_your_own_turn_asks_as_before(project, ran):  # noqa: F811
    _, asked = turn(project, [CALL, CALL], say=ALWAYS, guest=False, mode="read-only")
    assert len(asked) == 1 and asked[0].options == (YES, ALWAYS, NO)
