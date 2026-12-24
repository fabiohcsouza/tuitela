"""A big paste in the field of the chat: a marker on the screen, the whole text for the model."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.skills import Skill
from chat.agent.store import Prompt, load_prompts, state_dir
from chat.agent.stream import Done
from chat.ui import mentions
from chat.ui.commands import exit_question
from chat.ui.draft import BIG_CHARS, BIG_LINES, Draft
from chat.ui.state import Aside, Chat, Task
from chat.ui.turns import said
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.testing import Tester

LOG = "\n".join(f"line {i}" for i in range(120))
CODE = "\n".join(f"  step({i})" for i in range(5))
FIRST, SECOND = "[Pasted text #1 +120 lines]", "[Pasted text #2 +5 lines]"
KEY = "sk-" + "a1b2c3d4" * 4  # made up


@pytest.fixture
def sent(monkeypatch) -> list[str]:
    """What the models are asked, in the conversation and in the chats of the sub-agents."""
    prompts: list[str] = []

    def ask(req):
        prompts.append(req.prompt)

    monkeypatch.setattr("chat.ui.turns.ask", ask)
    monkeypatch.setattr("chat.ui.side.update.ask", ask)
    return prompts


def chat(root: Path = Path("/work/project"), **kw: Any) -> Tester:
    model = Chat(root=root, model=TestModel(), **kw)
    app = App(model, update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=exit_question)
    return Tester(app, (100, 32), cmds=True)


def answered(t: Tester) -> Tester:
    return t.send(Done(t.model.run, (), (1, 1)))


def test_a_big_paste_is_a_marker_and_goes_whole(sent):
    t = chat().type("why? ").paste(LOG).type(" thanks")
    assert t.model.draft.value == f"why? {FIRST} thanks" and FIRST in t.screen()
    t.press("enter")
    assert sent == [f"why? {LOG} thanks"]
    assert t.model.entries[0].text == f"why? {FIRST} thanks" and FIRST in t.screen()
    assert LOG in said(t.model.entries)[0][1]  # the assistant can search it


def test_a_small_paste_is_text():
    for text in ("one line", "\n".join("x" * BIG_LINES), "x" * BIG_CHARS):
        assert chat().paste(text).model.draft.value == text
    assert chat().paste("\n".join("x" * (BIG_LINES + 1))).model.draft.value == "[Pasted text #1 +4 lines]"
    assert chat().paste("x" * (BIG_CHARS + 1)).model.draft.value == "[Pasted text #1 +801 characters]"


def test_each_paste_has_its_number(sent):
    t = chat().paste(LOG).type(" and ").paste(CODE).type(" and ").paste(CODE)
    assert t.model.draft.value == f"{FIRST} and {SECOND} and [Pasted text #3 +5 lines]"
    t.press("enter")
    assert sent == [f"{LOG} and {CODE} and {CODE}"]


def test_a_marker_inside_a_paste_is_text(sent):
    chat().paste(LOG).paste(f"{CODE}\n{FIRST}").press("enter")
    assert sent == [f"{LOG}{CODE}\n{FIRST}"]


def test_a_marker_you_type_is_text(sent):
    t = chat().type(FIRST + " ").paste(LOG)
    assert t.model.draft.value == f"{FIRST} [Pasted text #2 +120 lines]"
    t.press("enter")
    assert sent == [f"{FIRST} {LOG}"]


@pytest.mark.parametrize("keys", [
    ("backspace",), ("ctrl+w",), ("alt+backspace",), ("left", "left", "backspace"), ("left", "delete"),
    ("shift+left", "backspace"), ("left", "ctrl+u"), ("left", "ctrl+delete"),
])
def test_what_deletes_a_part_of_a_marker_deletes_the_paste_and_undo_brings_it_back(sent, keys):
    t = chat().paste(LOG).press(*keys)
    assert t.model.draft.value == ""
    t.press("ctrl+z")
    assert t.model.draft.value == FIRST
    t.press("enter")
    assert sent == [LOG]


def test_deleting_beside_a_marker_leaves_it():
    t = chat().type("ab").paste(LOG).type("cd").press("backspace", "backspace")
    assert t.model.draft.value == f"ab{FIRST}"
    assert t.press("home", "delete").model.draft.value == f"b{FIRST}"
    assert t.press("ctrl+a", "backspace").model.draft.value == ""


def test_text_typed_or_pasted_in_a_marker_goes_after_it():
    t = chat().paste(LOG).press("left", "left").type("xy")
    assert t.model.draft.value == f"{FIRST}xy"
    t.press("home", "right").paste("z")
    assert t.model.draft.value == f"{FIRST}zxy"


def test_a_marker_deleted_is_not_sent(sent):
    chat().type("hi ").paste(LOG).press("backspace", "enter")
    assert sent == ["hi"]


def test_undo_after_sending_brings_the_paste_back(sent):
    t = answered(chat().paste(LOG).press("enter")).press("ctrl+z")
    assert t.model.draft.value == FIRST
    t.press("enter")
    assert sent == [LOG, LOG]


def test_the_message_waits_whole_while_the_agent_answers(sent):
    t = chat().type("one").press("enter").paste(LOG).press("enter")
    assert t.model.busy and t.model.draft.value == "" and sent == ["one"]
    assert [q.shown for q in t.model.queued] == [FIRST]
    answered(t)
    assert sent == ["one", LOG] and t.model.entries[-1].text == FIRST
    assert LOG in said(t.model.entries)[-1][1]


def test_a_waiting_message_edited_keeps_its_paste(sent):
    t = chat().type("one").press("enter").paste(LOG).press("enter")
    t.click(("edit", t.model.queued[0].id)).press("end").type(" now").press("enter")
    assert [q.shown for q in t.model.queued] == [f"{FIRST} now"]
    answered(t)
    assert sent[-1] == f"{LOG} now"


def test_each_conversation_keeps_its_draft(sent):
    t = answered(chat().type("one").press("enter")).paste(LOG).press("ctrl+n").paste(CODE)
    assert t.model.draft.value == "[Pasted text #1 +5 lines]"
    t.press("alt+up")
    assert t.model.draft.value == FIRST
    t.press("enter")
    assert sent == ["one", LOG]


def test_the_history_of_the_field_has_the_paste_also_in_another_run(sent):
    t = answered(chat().type("see ").paste(LOG).press("enter"))
    assert t.press("up").model.draft.value == f"see {FIRST}"
    answered(t.press("enter"))
    later = chat(prompts=load_prompts()).paste(CODE).press("ctrl+u", "up")
    assert later.model.draft.value == "see [Pasted text #2 +120 lines]"  # 1 is of the other paste
    assert later.press("up").model.draft.value == "see [Pasted text #2 +120 lines]"  # the same paste, not again
    later.press("enter")
    assert sent == [f"see {LOG}"] * 3


def test_a_line_of_the_history_that_is_not_ours_is_skipped():
    path = state_dir() / "prompts.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    good = {"text": "[a]", "pasted": [["[a]", "x"]]}
    lines = ["old", {"text": "x"}, {"text": "x", "pasted": [1]}, 3, None, [], {"text": "x", "pasted": []}, good]
    path.write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
    assert load_prompts() == ("old", Prompt("[a]", (("[a]", "x"),)))


def test_a_key_in_a_paste_is_masked_everywhere(sent):
    t = chat().paste(f"{LOG}\n{KEY}").press("enter")
    kept = (state_dir() / "prompts.jsonl").read_text(encoding="utf-8")
    assert "line 119" in sent[0] and "line 119" in kept
    assert KEY not in sent[0] + kept + repr(t.model.entries) + repr(t.model.prompts)
    assert "had a key" in t.screen()


def test_a_paste_mentions_no_file_and_the_text_does(sent, tmp_path):
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text(f"content of {name}", encoding="utf-8")
    mentions.refresh_files()
    chat(tmp_path).type("@a.txt ").paste(f"{LOG}\n@b.txt").press("enter")
    assert "content of a.txt" in sent[0] and "content of b.txt" not in sent[0] and LOG in sent[0]


def test_a_command_gets_the_paste():
    t = chat().type("/rename ").paste(CODE).press("enter")
    assert t.model.title == " ".join(CODE.split())


def test_a_skill_gets_the_paste(sent, monkeypatch):
    monkeypatch.setattr("chat.ui.update.called", lambda name, given: f"<{name}>{given}")
    chat(skills=(Skill("check", "looks at it"),)).type("/check this ").paste(LOG).press("enter")
    assert sent == [f"<check>this {LOG}"]


def test_a_paste_to_a_subagent_goes_whole(sent, monkeypatch):
    monkeypatch.setattr("chat.ui.side.update.past", lambda _task: ())
    task = Task(id="t1", name="helper", title="look", state="done", model="TestModel")
    t = chat(tasks=(task,), aside=Aside("t1")).paste(LOG)
    assert t.model.aside.draft.value == FIRST
    t.press("enter")
    assert sent == [LOG] and t.model.agent.entries[-1].text == FIRST and t.model.aside.draft.value == ""


def test_a_big_paste_over_a_selection_takes_its_place():
    draft = Draft("one two").select_all().paste(LOG)
    assert draft.value == FIRST and draft.whole(draft.value) == LOG
