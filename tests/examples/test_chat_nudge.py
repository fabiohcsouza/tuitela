"""The list of steps stays current: ids the model sees, and the reminders of the app."""

import asyncio
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")

from chat.agent.nudge import CLOSING, NO_LIST, QUIET, QUIET_ROUNDS, NumberedPlanStore
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelRequest, UserPromptPart
from pydantic_ai_harness.planning import PlanItem, Planning
from test_chat_project import calls, chat_app, opened, talk

LOOK = ("list_directory", {})
TWO = ("write_plan", {"items": [{"content": "read it"}, {"content": "fix it"}]})
DONE = ("update_task_statuses", {"updates": [{"task_id": "1", "status": "completed"},
                                             {"task_id": "2", "status": "completed"}]})


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


def said(app) -> str:
    return repr(app.model.history)


def test_a_step_is_updated_by_the_number_the_model_sees_and_the_screen_follows(root):
    model, _ = calls(TWO, ("update_task_status", {"task_id": "1", "status": "completed"}),
                     ("add_task", {"content": "test it"}), ("update_task_status", {"task_id": "3",
                                                                                  "status": "in_progress"}))
    app = chat_app(root, model=model)
    talk(app)
    assert [(s.id, s.status.value) for s in app.model.plan] == [
        ("1", "completed"), ("2", "pending"), ("3", "in_progress")]
    assert "✓ read it" in opened(root, plan=app.model.plan).screen()


def test_the_harness_alone_refuses_the_number_its_list_shows():
    """Why the list stood still: the model is shown `1. [ ] read it`, and the id is one it never saw."""
    model, seen = calls(TWO, ("update_task_status", {"task_id": "1", "status": "completed"}))

    async def go():  # the scripted model only streams
        async with Agent(model, capabilities=[Planning()]).run_stream_events("go") as events:
            async for _ in events:
                pass

    asyncio.run(go())
    assert "1. [ ] read it" in seen[1] and "Step with id '1' not found." in seen[2]


def test_after_a_step_is_removed_the_numbers_shown_are_still_the_ids(root):
    three = ("write_plan", {"items": [{"content": "a"}, {"content": "b"}, {"content": "c"}]})
    model, _ = calls(three, ("remove_task", {"task_id": "1"}),
                        ("update_task_status", {"task_id": "2", "status": "completed"}),
                        ("add_task", {"content": "d"}), ("update_task_status", {"task_id": "3",
                                                                                "status": "in_progress"}))
    app = chat_app(root, model=model)
    talk(app)
    assert [(s.id, s.content, s.status.value) for s in app.model.plan] == [
        ("1", "b", "pending"), ("2", "c", "completed"), ("3", "d", "in_progress")]


def test_a_list_written_again_in_another_order_is_numbered_as_shown():
    store = NumberedPlanStore()
    asyncio.run(store.set_items([PlanItem(id="2", content="b"), PlanItem(id="1", content="a")]))
    assert [(s.id, s.content) for s in asyncio.run(store.get_items())] == [("1", "b"), ("2", "a")]


def test_an_id_of_the_model_stays():
    store = NumberedPlanStore()
    asyncio.run(store.set_items([PlanItem(id="tests", content="a"), PlanItem(content="b")]))
    assert [s.id for s in asyncio.run(store.get_items())] == ["tests", "2"]


def test_quiet_work_is_reminded_once_in_a_while_and_not_as_a_message_of_the_person(root):
    model, seen = calls(TWO, *[LOOK] * QUIET_ROUNDS, DONE)
    app = chat_app(root, model=model)
    talk(app)
    assert [QUIET in one for one in seen].index(True) == QUIET_ROUNDS + 1
    assert said(app).count(QUIET) == 1 and CLOSING not in said(app)
    typed = [p for m in app.model.history if isinstance(m, ModelRequest)
             for p in m.parts if isinstance(p, UserPromptPart)]
    assert len(typed) == 1 and QUIET not in opened(root, entries=app.model.entries).screen()
    saved = ModelMessagesTypeAdapter.dump_json(list(app.model.history))
    assert QUIET in repr(ModelMessagesTypeAdapter.validate_json(saved))


def test_work_without_a_list_is_reminded_only_once(root):
    model, _ = calls(*[LOOK] * (QUIET_ROUNDS * 3))
    app = chat_app(root, model=model)
    talk(app)
    assert said(app).count(NO_LIST) == 1


def test_an_answer_with_open_steps_is_reminded_once_and_the_turn_ends(root):
    model, seen = calls(TWO)
    app = chat_app(root, model=model)
    talk(app)
    assert len(seen) == 3 and said(app).count(CLOSING) == 1


def test_a_list_left_open_before_does_not_disturb_a_plain_answer(root):
    model, seen = calls()
    app = chat_app(root, model=model, plan=(PlanItem(id="1", content="later"),))
    talk(app)
    assert len(seen) == 1
