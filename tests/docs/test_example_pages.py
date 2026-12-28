"""The pages of the examples: every example has one, linked from the index, with a run command, a picture and a source
that exist."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
PAGES = ROOT / "docs" / "examples"
NOT_EXAMPLES = ("tours", "__pycache__")
EXAMPLES = sorted(
    p for p in (ROOT / "examples").iterdir() if p.name not in NOT_EXAMPLES and (p.is_dir() or p.suffix == ".py")
)
NAMES = [p.stem for p in EXAMPLES]
PAGE_LINES = (15, 35)  # a page says what it shows, how to run it and its keys: short, and with all three
LINK = re.compile(r"(!?)\[[^\]]*\]\(([^)#]+)(?:#[^)]*)?\)")
COMMAND = re.compile(r"^uv run (.+)$", re.MULTILINE)


def source(name: str) -> str:
    return f"examples/{name}{'' if (ROOT / 'examples' / name).is_dir() else '.py'}"


def page(name: str) -> str:
    return (PAGES / f"{name}.md").read_text(encoding="utf-8")


def links(name: str, image: bool = False) -> list[str]:
    return [target for mark, target in LINK.findall(page(name)) if bool(mark) == image]


def test_every_example_has_a_page_and_the_index_links_it():
    assert NAMES, "no example found"
    for name in NAMES:
        assert (PAGES / f"{name}.md").is_file(), f"{name} has no page"
        assert f"{name}.md" in links("index"), f"the index does not link {name}"


def test_no_page_without_an_example():
    assert sorted(p.stem for p in PAGES.glob("*.md") if p.stem != "index") == NAMES
    assert set(links("index")) == {f"{name}.md" for name in NAMES}


@pytest.mark.parametrize("name", NAMES)
def test_a_page_is_short_and_says_how_to_run_the_example(name: str):
    text = page(name)
    assert text.startswith("# ")
    assert PAGE_LINES[0] <= len(text.splitlines()) <= PAGE_LINES[1]
    commands = COMMAND.findall(text)
    assert commands, f"{name} says no command that runs it"
    for command in commands:
        assert source(name) in command or f"examples.{name}" in command, command
        for module in re.findall(r"-m (examples\.\w+)", command):  # run as a module: its folder starts the app
            assert (ROOT / module.replace(".", "/") / "__main__.py").is_file(), command
        for path in re.findall(r"examples/[\w./-]+", command):
            assert (ROOT / path).exists(), command


@pytest.mark.parametrize("name", NAMES)
def test_every_link_of_a_page_reaches_a_file(name: str):
    pictures = links(name, image=True)
    assert f"../../{source(name)}" in links(name), f"{name} does not link its source"
    assert len(pictures) == 1 and pictures[0].startswith("../../assets/images/"), f"{name} has one picture, or none"
    for target in links(name) + pictures:
        assert "://" not in target and (PAGES / target).resolve().exists(), f"{name}: {target}"
