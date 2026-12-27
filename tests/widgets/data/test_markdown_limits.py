"""Text from a model or a file can be large and hostile: no shape of it may freeze the screen."""

import time

import pytest

from tuitela import Markdown, render_to_string
from tuitela.widgets.data.markdown import inline

SIZE = 100_000
SECONDS = 2  # generous: each takes well under half of it, and took from 6 to 80 before


def filled(piece: str) -> str:
    return (piece * (SIZE // len(piece) + 1))[:SIZE]


HOSTILE = {
    "open brackets": filled("["),
    "open images": filled("!["),
    "half links": filled("[a]("),
    "open parens": "[a](" + filled("("),
    "open bold": filled("**a "),
    "one open bold": "**" + filled("a"),
    "stars": filled("*"),
    "open strike": filled("~~"),
    "backtick": "`" + filled("a"),
    "open italic": filled(" *a"),
    "open underscore": filled(" _a"),
    "one long word": filled("a"),
    "one wide cell": f"| a | b |\n|---|---|\n| {filled('word ')} | y |",
    "one long cell": f"| a | b |\n|---|---|\n| {filled('a')} | y |",
    "cell backticks": f"| a |\n|---|\n|{filled('`|')}",
    "almost a table rule": f"a|b\n{filled('|-')}x",
    "dashes": f"a|b\n|{filled('-')}x",
    "spaced bullet": "- " + filled(" "),
    "indented bullet": filled(" ") + "- a",
    "number": filled("1"),
    "wide and empty table": "|a" * 15_000 + "\n" + "|-" * 15_000 + "\n" + "|x\n" * 13_000,
    "many empty tables": filled("|a" * 60 + "\n" + "|-" * 60 + "\n" + "|x\n" * 60 + "\n"),
}


@pytest.mark.parametrize("text", HOSTILE.values(), ids=HOSTILE)
def test_a_hostile_text_is_drawn_in_time(text):
    start = time.perf_counter()
    render_to_string(Markdown(text), 80, 40)
    assert time.perf_counter() - start < SECONDS


@pytest.mark.parametrize(("source", "plain"), [
    ("[x](http://a.io)", "x"),
    ("[`x`](http://a.io)", "`x`"),
    ("[![alt](img.png)](http://a.io)", "![alt](http://a.io)"),
    ("see [a[0]](u)", "see [a[0]](u)"),
])
def test_links_read_as_before(source, plain):
    assert inline(source).plain == plain


def test_short_rows_still_make_a_table():
    rows = "| a | b | c |\n|---|---|---|\n" + "| x |\n" * 300
    assert "─┼─" in render_to_string(Markdown(rows), 40, 6)


def test_a_long_line_of_a_fenced_block_wraps_instead_of_being_cut():
    line = "total = " + " + ".join(f"value_{i}" for i in range(12))
    screen = render_to_string(Markdown(f"```python\ndef f():\n    {line}\n```", copy=True), 40, 10)
    assert "value_0" in screen and "value_11" in screen and "    total" in screen
