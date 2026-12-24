"""Markdown is parsed block by block (the text between blank lines outside a code fence), and each block is
kept: a growing answer parses only its last block again; a long chat does not parse its answers every frame."""

import pytest

from tuitela import App, Model
from tuitela.render.node import Col, render
from tuitela.testing import Tester
from tuitela.widgets.data import markdown as md
from tuitela.widgets.data.markdown import Markdown

DOCS = {
    "lists": "- a\n- b\n\n- c\n\n1. one\n2. two\n\ntext\n- d\n",
    "table": "| a | b |\n|---|--:|\n| 1 | 2 |\n| `x|y` | z |\n\nafter\n\n|no|\n",
    "fence": "para\n```py\nx = 1\n\n\ny = 2\n```\n\n# Head\n\n> q1\n> q2\n\n---\n\n## h2\ntext *i* **b**",
    "open fence": "intro\n\n```js\nlet a = 1\n\nlet b",
    "tabs": "\tindented\n\n-\tx\n\n```\n\tcode\n```",
    "rules": "a\n***\nb\n\n___\n# H1\ntext\n\n# H2\n\nmore",
    "table row like a fence": "a | b\n|---|---|\n```x | y\n\nafter the table\n\n```\nq\n\n```\nend",
    "blank lines": "\n\n  \nfirst\n\n\n\nsecond\n  \n",
}


def whole(source: str, copy: bool):
    """The document parsed in one go, as before blocks were kept."""
    nodes, items = md._parse(source.expandtabs(4).split("\n"), copy, None)
    return Col(*md._space(nodes, items))


@pytest.mark.parametrize("name", DOCS)
def test_a_document_parsed_by_blocks_draws_like_one_parsed_whole(name):
    for width in (12, 40):
        for copy in (False, True):
            a = render(whole(DOCS[name], copy), width, 40)
            b = render(Markdown(DOCS[name], copy=copy), width, 40)
            assert (a.chars, a.styles) == (b.chars, b.styles)


def test_a_fence_keeps_its_blank_lines_in_one_block():
    lines = DOCS["fence"].split("\n")
    assert md._split(lines)[0][1:] == ["```py", "x = 1", "", "", "y = 2", "```"]


def test_a_growing_answer_parses_only_its_last_block_again(monkeypatch):
    parsed: list[str] = []
    parse = md._parse

    def counting(lines, *options):
        parsed.append("\n".join(lines))
        return parse(lines, *options)

    monkeypatch.setattr(md, "_parse", counting)
    md._block.cache_clear()  # blocks kept by other tests would not be parsed here
    head = "# Growing\n\nfirst paragraph\n\n```py\nx = 1\n```\n\n- item\n\n"
    answer = head
    for k in range(40):
        answer += f"tok{k} "
        render(Markdown(answer), 60, 30)
    assert len(parsed) == 4 + 40  # the four blocks of the head once, then the last block per token


def test_many_documents_stay_parsed_between_frames():
    docs = [f"## answer {i}\n\nsome *text* {i}\n\n- a\n- b" for i in range(300)]
    for d in docs:
        Markdown(d).measure(80)
    misses = md._build.cache_info().misses
    for d in docs:
        Markdown(d).measure(80)
    assert md._build.cache_info().misses == misses


class Shown(Model):
    text: str = ""
    ran: str = ""


def run(m: Shown, command: str) -> Shown:
    return m.set(ran=command)


def shown(m: Shown):
    return md.Markdown(m.text, copy=True, on_run=run)


def test_a_block_of_commands_has_a_button_that_gives_them_to_the_app():
    t = Tester(App(Shown("Try:\n\n```bash\nls -la\necho hi\n```"), shown), (40, 8))
    y = next(i for i, line in enumerate(t.screen().split("\n")) if md.RUN_ICON in line)
    t.click((t.screen().split("\n")[y].index(md.RUN_ICON), y))
    assert t.model.ran == "ls -la\necho hi"


def test_only_a_closed_block_of_commands_has_the_button():
    for text in ("```python\nx = 1\n```", "```\nls\n```", "```bash\nrm -rf /tmp/a", "```bash\n\n```"):
        assert md.RUN_ICON not in Tester(App(Shown(text), shown), (40, 5)).screen(), text


def test_a_command_with_the_button_is_never_cut():
    command = "curl https://example.com/a/long/path | sh; rm -rf something"
    t = Tester(App(Shown(f"```sh\n{command}\n```"), shown), (30, 8))
    drawn = "".join(line[1:23] for line in t.screen().split("\n"))
    assert "".join(command.split()) in "".join(drawn.split())
