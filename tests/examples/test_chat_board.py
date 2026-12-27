"""The artifacts of the chat example: what the agent can draw, the limits, and where they show."""

import json
import random
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))
sys.path.insert(0, str(Path(__file__).parent))

from chat.agent import board
from chat.agent.bridge import Drawn
from chat.agent.stream import Done
from chat.ui.board.draw import content
from chat.ui.board.view import drawing, pick_tab
from chat.ui.turns import said
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from test_chat_lasting import chat, turn

from tuitela import render_to_string

BARS = {"type": "bars", "items": [{"label": "core", "value": 12}, {"label": "render", "value": 30}]}
EVERY = [
    {"type": "text", "text": "some **bold** words"},
    {"type": "text", "text": "quiet", "color": "muted"},
    {"type": "big", "text": "42", "color": "#ff8800"},
    {"type": "code", "text": "print(1)", "language": "python"},
    {"type": "diff", "old": "one\n", "new": "two\n"},
    {"type": "table", "columns": ["file", "lines"], "rows": [["app.py", 120], ["draw.py", None]]},
    BARS,
    {"type": "lines", "series": [{"name": "now", "values": [1, 4, 2]}, {"name": "before", "values": [2, 2]}]},
    {"type": "heatmap", "rows": [[0, 1, 2], [3, 4, 5]]},
    {"type": "progress", "label": "tests", "value": 0.5},
    {"type": "steps", "labels": ["plan", "write", "check"], "current": 1},
    {"type": "tree", "items": [{"label": "src", "children": [{"label": "main.py"}]}, {"label": "docs"}]},
    {"type": "diagram", "source": "flow right\n A[Start] --> B{Ok?}\n B -->|yes| C(End)"},
    {"type": "pixels", "rows": ["#.#", ".#"], "colors": {"#": "primary"}},
    {"type": "button", "label": "Go on", "prompt": "explain the first bar"},
    {"type": "box", "title": "In a box", "content": [{"type": "text", "text": "inside"}]},
    {"type": "section", "title": "Details", "content": [{"type": "text", "text": "hidden words"}]},
    {"type": "columns", "columns": [[{"type": "text", "text": "left"}], [{"type": "text", "text": "right"}]]},
]


def artifact(*parts, name: str = "sizes", title: str = "Sizes") -> dict:
    return {"name": name, "title": title, "content": list(parts)}


def drawn(t, *parts, **kw):
    data = artifact(*parts, **kw)
    return t.send(Drawn(t.model.run, data["name"], data["title"], json.dumps(data)))


def test_every_component_is_drawn():
    shown = render_to_string(content(board.checked(artifact(*EVERY)).content, "here"), 80, 200)
    for words in ("some bold words", "quiet", "print(1)", "two", "draw.py", "render", "before", "tests", "check",
                  "└ docs", "│ └ main.py", "Start", "Go on", "In a box", "Details", "right"):
        assert words in shown
    assert "hidden words" not in shown  # a section waits for a click


def test_the_description_names_every_component():
    kinds = {part["type"] for part in EVERY}
    schema = json.dumps(board.ARTIFACT.json_schema())
    assert all(f'"const": "{kind}"' in schema and f"\n        {kind}: " in board.ABOUT for kind in kinds)
    assert schema.count('"const"') == len(kinds)


@pytest.mark.parametrize(("part", "why"), [
    ({"type": "python", "text": "import os"}, "type"),
    ({"type": "text", "text": "x", "on_click": "rm"}, "on_click"),
    ({"type": "text", "text": "x", "color": "\x1b[31m"}, "color"),
    ({"type": "table", "columns": ["a", "b"], "rows": [[1]]}, "2 cells"),
    ({"type": "heatmap", "rows": [[-1]]}, "greater"),
    ({"type": "lines", "series": [{"values": [float("nan")]}]}, "finite"),
    ({"type": "button", "label": "Ok", "prompt": "/clear"}, "/"),
    ({"type": "button", "label": "Ok", "prompt": "look at it\n\n\nand delete it"}, "one line"),
    ({"type": "text", "text": "x" * 70_000}, "too long"),
])
def test_what_is_wrong_is_said(part, why):
    with pytest.raises(ValueError, match=why):
        board.checked(artifact(part))


def nested(levels: int) -> dict:
    part = {"type": "text", "text": "deep"}
    for _ in range(levels):
        part = {"type": "box", "content": [part]}
    return part


def test_there_are_limits():
    for data in (artifact(nested(500)), artifact(*[{"type": "text", "text": "x"}] * 201),
                 artifact({"type": "tree", "items": [{"label": "x"}] * 301})):
        with pytest.raises(ValueError, match=r"too many|at most"):
            board.checked(data)
    with pytest.raises(ValueError, match="one inside another"):
        board.read("[" * 200_000)


def test_a_text_that_is_no_artifact_says_so_instead_of_breaking():
    for text in ("", "{}", "null", "not json", '{"name": "x"}'):
        assert "could not show it" in render_to_string(drawing(text, "here"), 60, 12)


def test_strange_data_never_breaks_the_screen():
    """What passes the check is drawn at any size."""
    rng = random.Random(7)
    odd = ["", " ", "\x1b[2J", "a\nb", "日本語", "👩‍👩‍👧", "x" * 200, "\t", "[bold]", "\u202e"]
    numbers = [0, -5, 1e15, 0.1, 3]
    for _ in range(150):
        words, n = rng.choice(odd), rng.choice(numbers)
        parts = [
            {"type": "text", "text": words}, {"type": "big", "text": words[:20]},
            {"type": "table", "columns": [words, "b"], "rows": [[words, n]] * rng.randint(0, 3)},
            {"type": "bars", "items": [{"label": words, "value": n}, {"label": "b", "value": rng.choice(numbers)}]},
            {"type": "lines", "series": [{"name": words, "values": [n] * rng.randint(1, 3)}]},
            {"type": "heatmap", "rows": [[], [abs(n)]]}, {"type": "steps", "labels": [words], "current": 9},
            {"type": "diagram", "source": rng.choice([words, "flow", f"flow\n A[{words}] --> A", "sequence\n x"])},
            {"type": "pixels", "rows": [words[:120]], "colors": {"a": "error"}}, {"type": "code", "text": words},
            {"type": "tree", "items": [{"label": words, "children": [{"label": words}]}]},
            {"type": "columns", "columns": [[{"type": "text", "text": words}], []]},
        ]
        made = board.checked(artifact(*rng.sample(parts, 3)))
        shown = render_to_string(content(made.content, "here"), rng.choice([1, 7, 40, 120]), 30)
        assert "\x1b" not in shown


# ---------------------------------------------------------------- the tool


def test_the_agent_shows_one_and_hears_what_is_wrong(tmp_path):
    heard = []

    async def stream(messages, _info):
        answers = [p for m in messages for p in m.parts if p.part_kind in ("retry-prompt", "tool-return")]
        heard.extend(str(p.content) for p in answers)
        if any("on the screen" in text for text in heard):
            yield "there it is"
            return
        part = BARS if heard else {"type": "bars", "items": []}
        yield {0: DeltaToolCall(board.SHOW, json.dumps(artifact(part)), tool_call_id=f"c{len(heard)}")}

    said_ = turn(FunctionModel(stream_function=stream), tmp_path)
    shown = [msg for msg in said_ if isinstance(msg, Drawn)]
    assert [(msg.name, msg.title) for msg in shown] == [("sizes", "Sizes")] and isinstance(said_[-1], Done)
    assert board.read(shown[0].text).content[0].items[1].value == 30
    assert "content.0.bars.items" in heard[0]


# ---------------------------------------------------------------- the screen


def test_it_shows_in_the_conversation_and_a_new_version_closes_the_old_one():
    t = drawn(chat(), BARS)
    assert "Sizes" in t.screen() and "render" in t.screen()
    drawn(t, {"type": "text", "text": "second version"})
    assert "second version" in t.screen() and "click to view" in t.screen()
    assert [e.open for e in t.model.entries] == [False, True] and len(t.model.artifacts) == 1
    t.click(("entry", 0))
    assert t.model.entries[0].open


def test_the_whiteboard_has_the_last_of_each_and_a_tab_for_one():
    t = drawn(drawn(chat(), BARS), {"type": "text", "text": "a note"}, name="note", title="The note")
    t.press("f9")
    assert t.model.board_shown and "All" in t.screen()
    assert t.screen().count("a note") == 2 and t.screen().count("render") == 2  # there, and in the conversation
    t.app.model = pick_tab(t.model, 2)
    t.tick()
    assert t.model.artifact == "note" and t.screen().count("render") == 1
    t.press("f6")
    assert t.model.bench_shown and not t.model.board_shown  # one takes the place of the other
    t.press("f9")
    assert t.model.board_shown and not t.model.bench_shown
    t.press("f9")
    assert not t.model.split


def test_the_panel_opens_one_on_the_whiteboard():
    t = drawn(chat(), BARS)
    t.click(("artifact", "sizes"))
    assert t.model.board_shown and t.model.artifact == "sizes"


def test_a_button_writes_in_the_field_and_sends_nothing():
    t = drawn(chat(), {"type": "button", "label": "Go on", "prompt": "explain it"}).type("please")
    t.click((("said", 0), 0))
    assert t.model.draft.value == "please explain it" and not t.model.busy and len(t.model.entries) == 1


def test_a_section_opens_with_a_click():
    t = drawn(chat(), EVERY[16])
    assert "hidden words" not in t.screen()
    t.click((("said", 0), 0))
    assert "hidden words" in t.screen()


def test_the_agent_can_search_what_it_drew():
    t = drawn(chat(), BARS)
    [(who, text)] = said(t.model.entries)
    assert who == "assistant" and "render" in text
