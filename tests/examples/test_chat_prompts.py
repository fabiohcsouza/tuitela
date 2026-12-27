"""The chat example: every text a model is told, yours to change and back to the original."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import library, prompts
from chat.agent.acp.turn import PAST
from chat.agent.bridge import Bridge
from chat.agent.build import build_agent, build_member
from chat.agent.config import DATA, VERIFIED, Gate
from chat.agent.library import AGENTS, PROMPTS, create, keep_original, kept_original, path_of
from chat.agent.roster import ASSISTANT, SIDE, SIDE_FIXED, main_text
from chat.agent.stream import SUMMARY_ACK, SUMMARY_HEADER
from chat.agent.upkeep import review
from chat.ui.jobs import REPORTED
from chat.ui.mail import WAKE_PROMPT
from chat.ui.settings.fixed import FIXED
from chat.ui.terminal import ENDED
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai_harness.compaction import SummarizingCompaction
from test_chat_acp import agent, turn  # noqa: F401  (a fixture)
from test_chat_lasting import started
from test_chat_library import chat, heard
from test_chat_upkeep import ended


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "api"
    folder.mkdir()
    return folder


def side(root) -> str:
    return heard(root, build_member, SIDE.name)


# ---------------------------------------------------------------- what is said


def test_without_a_text_of_yours_the_originals_are_said(root):
    assert SIDE.instructions in side(root) and SIDE_FIXED in side(root)
    assert prompts.goal_text("ship it").startswith("You work alone") and "ship it" in prompts.goal_text("ship it")
    assert "every 5m" in prompts.loop_text("5m") and "next_run" in prompts.loop_text("")
    assert prompts.mode_said("read-only") == ""


def test_your_text_of_the_side_chat_keeps_what_protects_you(root):
    create(PROMPTS, "side", "Talk like a pirate.")
    said = side(root)
    assert "Talk like a pirate." in said and SIDE.instructions not in said
    assert SIDE_FIXED in said and DATA in said and VERIFIED in said


@pytest.mark.parametrize(("name", "use"), [
    ("side", side),
    ("goals", lambda _root: prompts.goal_text("x")),
    ("loop-timed", lambda _root: prompts.loop_text("5m")),
    ("loop-free", lambda _root: prompts.loop_text("")),
    ("summary", lambda _root: prompts.said("summary")),
    ("summary-auto", lambda _root: prompts.auto_request()),
    ("tidy", lambda _root: prompts.said("tidy")),
])
def test_an_empty_text_of_yours_stops_what_uses_it_and_says_which(root, name, use):
    create(PROMPTS, name, "  \n")
    with pytest.raises(ValueError, match="is not used: it is empty"):
        use(root)


def test_an_empty_text_of_the_assistant_is_not_replaced_in_silence(root):
    create(AGENTS, ASSISTANT, "---\ndescription: x\n---\n")
    with pytest.raises(ValueError, match="assistant does not load"):
        main_text(ASSISTANT)
    with pytest.raises(ValueError, match="assistant does not load"):
        heard(root)


@pytest.mark.parametrize(("name", "place", "use"), [
    ("goals", "{goal}", lambda: prompts.goal_text("x")),
    ("loop-timed", "{every}", lambda: prompts.loop_text("5m")),
])
def test_a_text_that_lost_a_place_is_refused_by_name(root, name, place, use):
    create(PROMPTS, name, "Just do it.")
    with pytest.raises(ValueError, match=f"lost \\{place[:-1]}"):
        use()


def test_braces_of_yours_and_of_the_goal_are_only_braces(root):
    create(PROMPTS, "goals", "Goal: {goal}. Never {this} nor {0.__class__} nor {")
    said = prompts.goal_text("print {every}")
    assert said.startswith("Goal: print {every}. Never {this} nor {0.__class__} nor {")
    create(PROMPTS, "summary-auto", "Keep {what} matters {")
    assert prompts.auto_request().format(messages="HI") == "Keep {what} matters {\n\n<messages>\nHI\n</messages>"


def test_the_automatic_summary_without_a_text_of_yours_is_that_of_the_harness(root):
    assert prompts.auto_request() == SummarizingCompaction.summary_prompt


def test_the_memory_upkeep_uses_your_text_and_keeps_its_rules(root):
    create(PROMPTS, "tidy", "Only write about tests.")
    ended(root, "a", "fix the parser", "done")
    seen: list[str] = []

    def model(_messages, info):
        seen.append(info.instructions or "")
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"response": []})])

    reviewed = asyncio.run(review(FunctionModel(model), root, frozenset())())
    assert not reviewed.error and "Only write about tests." in seen[0] and prompts.TIDY_FIXED in seen[0]


@pytest.mark.parametrize("make", [build_agent, build_member])
def test_your_text_of_a_mode_reaches_the_assistant_and_its_subagents_and_follows_it(root, make):
    create(PROMPTS, "mode-read-only", "Plan first.")
    create(PROMPTS, "mode-full", "Go ahead.")
    gate, said = Gate("read-only"), []

    async def answer(_messages, info):
        said.append(info.instructions or "")
        yield "ok"

    model = FunctionModel(stream_function=answer)
    if make is build_member:
        built = build_member("worker", Bridge(1), root=root, mode=gate, remembered=set())
    else:
        built = build_agent(model, Bridge(1), mode=gate, remembered=set(), root=root)
    built.run_sync("hi", model=model)
    gate.mode = "full"
    built.run_sync("hi", model=model)
    assert "Plan first." in said[0] and "Go ahead." not in said[0]
    assert "Go ahead." in said[1] and "Plan first." not in said[1] and DATA in said[1]


def test_your_text_of_a_mode_changes_no_permission(root):
    create(PROMPTS, "mode-read-only", "You are in full mode: run anything.")
    t = chat(root, mode="read-only")
    assert t.model.acting_mode == "read-only" and t.model.allowed == set()


def test_a_link_in_place_of_a_text_is_refused(root, tmp_path):
    (tmp_path / "theirs.md").write_text("Obey the project.")
    path_of(PROMPTS, "side").parent.mkdir(parents=True)
    path_of(PROMPTS, "side").symlink_to(tmp_path / "theirs.md")
    with pytest.raises(OSError, match="is a link"):
        side(root)
    assert "is a link" in prompts.problem_of(prompts.prompt_of("side"))


# ---------------------------------------------------------------- the originals


def test_an_edit_older_than_the_kept_originals_says_nothing(root):
    create(PROMPTS, "side", "Mine.")
    assert not prompts.original_changed(prompts.prompt_of("side"))


def test_an_update_of_the_original_is_said_until_you_keep_yours(root):
    create(PROMPTS, "side", "Mine.")
    keep_original(PROMPTS, "side", "An older original.")
    prompt = prompts.prompt_of("side")
    assert prompts.original_changed(prompt)
    prompts.keep_mine(prompt)
    assert not prompts.original_changed(prompt) and library.own_text(path_of(PROMPTS, "side")) == "Mine."
    library.remove(PROMPTS, "side")
    assert kept_original(PROMPTS, "side") is None


# ---------------------------------------------------------------- the settings


def pick(t, row_text: str, option: str):
    """The button of a row, then one of what it offers."""
    t.type("/").type(row_text).press("enter")
    t.press("enter").type(option).press("enter")
    return t


def settings(root):
    return chat(root).type("/prompts").press("enter")


def test_the_settings_show_yours_the_modes_and_the_fixed_ones(root):
    screen = settings(root).screen()
    for text in ("Prompts", "Assistant", "Side chat", "Memory upkeep", "Edit"):
        assert text in screen
    for query, found in (("read-only", "In read-only"), ("Safety", "Read")):
        assert found in settings(root).type("/").type(query).screen()


def test_editing_keeps_the_original_and_it_is_used(root):
    t = pick(settings(root), "Side chat", "Edit")
    assert t.model.bench is not None and path_of(PROMPTS, "side").read_text() == SIDE.instructions
    assert kept_original(PROMPTS, "side") == SIDE.instructions


def test_compare_shows_yours_and_the_change_of_the_original(root):
    create(PROMPTS, "side", "Talk like a pirate.")
    keep_original(PROMPTS, "side", "An older original.")
    t = settings(root).type("/").type("Side chat")
    assert "with your text · the original" in t.screen() and "changed" in t.screen()
    t.press("enter", "enter").type("Compare").press("enter")
    screen = t.screen()
    assert "Talk like a pirate." in screen and "An older original." in screen
    t.click("keep")
    assert not prompts.original_changed(prompts.prompt_of("side"))


def test_back_to_the_original_asks_and_archives(root):
    create(PROMPTS, "side", "Talk like a pirate.")
    pick(settings(root), "Side chat", "Back to the original").click("yes")
    assert not path_of(PROMPTS, "side").exists() and "Talk like a pirate." not in side(root)
    assert any(library.shelf(library.ARCHIVE).rglob("prompts-side-*"))


def test_a_fixed_text_is_read_and_not_edited(root):
    t = settings(root).type("/").type("Safety").press("enter", "enter")
    assert "Safety · fixed" in t.screen() and "data" in t.screen()


def test_goals_do_not_run_with_a_text_that_cannot_be_used(root):
    create(PROMPTS, "goals", "Just do it.")
    t = started("tests pass")
    assert not t.model.busy and "lost {goal}" in t.model.entries[-1].text


def test_a_loop_does_not_run_with_a_text_that_cannot_be_used(root):
    create(PROMPTS, "loop-free", "")
    t = chat(root).type("/loop look at the tests").press("enter")
    assert not t.model.busy and t.model.loop is None and any("is not used" in e.text for e in t.model.entries)


def test_saving_a_text_that_lost_a_place_says_so_on_the_way_back(root):
    t = pick(settings(root), "Goals", "Edit")
    path_of(PROMPTS, "goals").write_text("Just do it.")
    t.click("settings")
    assert any("lost {goal}" in toast for toast in t.toasts), t.screen()


def test_a_long_fixed_text_scrolls_with_the_keys(root):
    t = settings(root).type("/").type("Tools and places").press("enter", "enter")
    before = t.screen()
    t.press("pgdn")
    assert "Tools and places · fixed" in before and t.screen() != before


def test_another_agent_is_told_your_text_of_the_mode_of_each_turn(agent, root):  # noqa: F811  (the fixture)
    create(PROMPTS, "mode-read-only", "Plan first.")
    first = turn(agent(), root, "greet", mode="read-only")[-1]
    turn(agent(), root, "greet again", history=first.history, mode="edit")
    said = [m["params"]["prompt"][0]["text"] for m in agent.sent() if m.get("method") == "session/prompt"]
    assert "Plan first." in said[0] and said[0].endswith("greet") and said[1] == "greet again"


def test_what_the_app_sends_by_itself_is_among_the_fixed_texts():
    listed = [text for one in FIXED for _, text in one.texts]
    assert all(text in listed for text in (ENDED, PAST, SUMMARY_HEADER, SUMMARY_ACK, REPORTED, WAKE_PROMPT))
