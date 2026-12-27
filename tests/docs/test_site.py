"""The documentation site: what `scripts/docs.py` gathers is complete and linked, and the code of its pages runs."""

import ast
import importlib.util
import posixpath
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import tuitela
from tuitela import App, look

ROOT = Path(__file__).parents[2]
CODE = re.compile(r"^```python[^\n]*\n(.*?)^```$", re.MULTILINE | re.DOTALL)


# a top-level definition, or what follows an indented block, with less than two blank lines above it
CRAMPED = re.compile(
    r"^[ \t]+\S.*\n\n?(?!else|elif|except|finally)(?=[A-Za-z_@])|^(?![@#])\S.*\n\n?(?=def |class |@)", re.MULTILINE)


def load_build() -> ModuleType:
    spec = importlib.util.spec_from_file_location("docs_build", ROOT / "scripts" / "docs.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = load_build()
FILES: dict[str, bytes] = build.gather()
PAGES = {name: data.decode() for name, data in FILES.items() if name.endswith(".md")}


SOURCES: dict[str, str] = build.sources()  # the pages written by hand: path in the repository -> path in the site
STEPS = ("docs/tutorials/", "docs/guides/")  # their blocks go on from one another; elsewhere each one stands alone


def blocks(path: str) -> list[str]:
    return CODE.findall((ROOT / "docs" / path).read_text(encoding="utf-8"))


def test_every_public_name_has_one_entry_in_the_api():
    listed = "\n".join(PAGES[f"api/{file}.md"] for file in build.API)
    entries = re.findall(r"^::: tuitela\.(?:[\w.]+\.)?(\w+)$", listed, re.MULTILINE)
    modules = {"fx", "widget"}  # pages of their own
    assert sorted(entries) == sorted(set(tuitela.__all__) - modules)


def test_type_checkers_and_the_api_see_every_public_name():
    tree = ast.parse((ROOT / "tuitela" / "__init__.py").read_text(encoding="utf-8"))
    guarded = next(node for node in tree.body if isinstance(node, ast.If))
    seen = {alias.name for node in guarded.body if isinstance(node, ast.ImportFrom) for alias in node.names}
    assert set(tuitela.__all__) - seen == set()


def test_the_menu_has_every_page():
    assert sorted(build.menu()) == sorted(PAGES)


def test_only_the_pages_of_the_menu_are_published():
    assert not set(SOURCES.values()) - set(build.menu())
    assert not [path for path in SOURCES if path.startswith(("docs/rfc/", "docs/README.md"))]
    assert not any(name.startswith("rfc") for name in PAGES)


def test_every_link_reaches_a_file_of_the_site():
    broken = []
    for name, text in PAGES.items():
        prose = "".join(build.FENCE.split(text)[::2])
        for match in build.LINK.finditer(prose):
            path = match["path"]
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
            if path.endswith((".md", ".svg", ".gif", ".png")) and "://" not in path and target not in FILES:
                broken.append((name, path))
    assert not broken


def test_the_stamp_of_the_code_changes_the_api_pages_only():
    files = {"api/data.md": b"api", "index.md": b"home"}
    before, after = build.stamped(files, 1), build.stamped(files, 2)
    assert before["api/data.md"] != after["api/data.md"]
    assert before["index.md"] == after["index.md"] == b"home"


def test_a_link_out_of_the_docs_goes_to_the_repository():
    pages = {"docs/README.md": "gallery.md", "docs/guides/a.md": "guides/a.md"}
    text = ("[demo](../../tuitela/__main__.py) ![x](../../assets/images/counter.svg#only-light) "
            "[g](../README.md#reference)")
    out, pictures = build.adjusted(f"{text}\n\n```python\n[g](../README.md)\n```\n", "docs/guides/a.md", pages)
    assert f"[demo]({build.SOURCE}tuitela/__main__.py)" in out
    assert "![x](../assets/images/counter.svg#only-light){ loading=lazy }" in out
    assert "[g](../gallery.md#reference)" in out and "[g](../README.md)\n```" in out  # code stays as it is
    assert pictures == {"assets/images/counter.svg"}


def test_a_file_that_left_the_docs_leaves_the_site(tmp_path: Path):
    build.write({"a.md": b"a", "in/b.md": b"b"}, tmp_path)
    build.write({"a.md": b"new"}, tmp_path)
    assert (tmp_path / "a.md").read_bytes() == b"new" and not (tmp_path / "in" / "b.md").exists()


def test_getting_started_runs_and_its_test_passes(monkeypatch: pytest.MonkeyPatch):
    app, test = blocks("getting-started.md")
    counter = ModuleType("counter")
    exec(app, counter.__dict__)  # noqa: S102 (our own text)
    monkeypatch.setitem(sys.modules, "counter", counter)
    space: dict[str, Any] = {"__name__": "test_counter"}
    exec(test, space)  # noqa: S102
    space["test_the_keys_and_the_buttons_count"]()


@pytest.fixture
def library_look():
    """An example may change the theme or the borders, which are settings of the whole library."""
    yield
    look.set(theme="tokyo-night", border="square")


@pytest.mark.usefixtures("library_look")
@pytest.mark.parametrize("path", [p for p in SOURCES if p not in ("CHANGELOG.md", "docs/getting-started.md")])
def test_the_code_of_a_page_runs(path: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setattr(App, "run", lambda self, **_: self)
    monkeypatch.chdir(tmp_path)  # an example may write a file of its own
    monkeypatch.setenv("TUITELA_UPDATE_SNAPSHOTS", "1")  # a snapshot of an example has no file yet
    space: dict[str, Any] = {"__name__": "page"}
    for code in blocks(path.removeprefix("docs/")):
        if not path.startswith(STEPS):
            space = {"__name__": "page"}
        assert not CRAMPED.search(code), "two blank lines go around a top-level definition"
        exec(code, space)  # noqa: S102 (our own text)
        for name, check in list(space.items()):
            if name.startswith("test_"):
                check()
                del space[name]


PAGE = """# Hello

```python preview size=20x3 press=+
from tuitela import App, Model, Text


class Count(Model):
    n: int = 0


def inc(m: Count) -> Count:
    return m.set(n=m.n + 1)


def view(m: Count):
    return Text(f"n={m.n}")


app = App(Count(), {"+": inc}, view)
```
"""


def test_a_preview_becomes_two_tabs_with_a_light_and_a_dark_picture():
    files: dict[str, bytes] = {}
    out = build.expanded(PAGE, "components/hello.md", files)
    assert '===! "Preview"' in out and '=== "Code"' in out and "    class Count(Model):" in out
    light, dark = (files[f"previews/components/hello-1-{mode}.svg"].decode() for mode in ("light", "dark"))
    assert "n=1" in light and "n=1" in dark and light != dark  # the key was pressed
    assert "(../previews/components/hello-1-light.svg#only-light)" in out
    assert "(../previews/components/hello-1-dark.svg#only-dark)" in out


def test_a_preview_leaves_the_look_of_the_library_as_it_was():
    look.set(border="square")  # the gather at import may have changed it
    files: dict[str, bytes] = {}
    page = PAGE.replace("Model, Text", "Model, Panel, Text")
    page = page.replace('return Text(f"n={m.n}")', 'return Panel(title="n")')
    build.expanded(page.replace('view)\n```', 'view, border="rounded")\n```'), "a.md", files)
    assert "\u256d" in files["previews/a-1-light.svg"].decode() and look.border == "square"


def test_space_is_written_as_a_word_in_press():
    files: dict[str, bytes] = {}
    build.expanded(PAGE.replace("press=+", "press=space").replace('"+"', '" "'), "a.md", files)
    assert b"n=1" in files["previews/a-1-light.svg"]


def test_a_preview_without_a_size_is_as_tall_as_what_it_draws():
    files: dict[str, bytes] = {}
    build.expanded(PAGE.replace(" size=20x3 press=+", ""), "a.md", files)
    svg = files["previews/a-1-light.svg"].decode()
    assert f'height="{17 + 2 * build.MARGIN}"' in svg and 'height="17"' in svg  # one row, and the margin
    assert f'<svg x="{build.MARGIN}" y="{build.MARGIN}" ' in svg


def test_a_mermaid_block_becomes_a_light_and_a_dark_picture_of_the_diagram():
    files: dict[str, bytes] = {}
    block = "```mermaid\n%% alt: One then two\nflowchart LR\n    one --> two\n```\n"
    out = build.expanded(block, "guides/a.md", files)
    assert "![One then two](../previews/guides/a-diagram-1-light.svg#only-light)" in out and "```" not in out
    assert "![One then two](../previews/guides/a-diagram-1-dark.svg#only-dark)" in out
    assert "one" in files["previews/guides/a-diagram-1-dark.svg"].decode()
    with pytest.raises(RuntimeError, match="fails"):
        build.expanded(block.replace("one --> two", "one two"), "guides/a.md", {})
    with pytest.raises(RuntimeError, match="alt"):
        build.expanded(block.replace("%% alt: One then two\n", ""), "guides/a.md", {})


def test_an_api_marker_becomes_a_table_of_the_signature():
    out = build.expanded("<!-- api: Checkbox -->\n", "components/checkbox.md", {})
    assert "| Argument | Type | Default |" in out
    assert "| `checked` | `bool` | `False` |" in out and "| `**layout` |" in out
    assert "| `value` | `Any` | not set |" in out and "object at 0x" not in out
    assert "`confirm(" not in out and "| `question` | `str` | required |" in build.expanded(
        "<!-- api: fx.confirm -->", "a.md", {})


def test_no_marker_is_left_in_a_page_of_the_site():
    markers = ("python preview", "<!-- api:", "```mermaid")
    left = [name for name, text in PAGES.items() if any(marker in text for marker in markers)]
    assert not left
