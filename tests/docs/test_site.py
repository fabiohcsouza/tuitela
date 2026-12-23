"""The documentation site: what `docs/build.py` gathers is complete and linked, and the code of its pages runs."""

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
from tuitela import App
from tuitela.testing import Tester

ROOT = Path(__file__).parents[2]
CODE = re.compile(r"```python[^\n]*\n(.*?)```", re.DOTALL)


def load_build() -> ModuleType:
    spec = importlib.util.spec_from_file_location("docs_build", ROOT / "docs" / "build.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = load_build()
FILES: dict[str, bytes] = build.gather()
PAGES = {name: data.decode() for name, data in FILES.items() if name.endswith(".md")}


def blocks(path: str) -> list[str]:
    return CODE.findall((ROOT / "docs" / path).read_text(encoding="utf-8"))


def test_every_public_name_has_one_entry_in_the_api():
    entries = re.findall(r"^::: tuitela\.(\w+)$", "\n".join(PAGES.values()), re.MULTILINE)
    modules = {"fx", "widget"}  # pages of their own
    assert sorted(entries) == sorted(set(tuitela.__all__) - modules)


def test_type_checkers_and_the_api_see_every_public_name():
    tree = ast.parse((ROOT / "tuitela" / "__init__.py").read_text(encoding="utf-8"))
    guarded = next(node for node in tree.body if isinstance(node, ast.If))
    seen = {alias.name for node in guarded.body if isinstance(node, ast.ImportFrom) for alias in node.names}
    assert set(tuitela.__all__) - seen == set()


def test_the_menu_has_every_page():
    menu = re.findall(r'"([\w/-]+\.md)"', (ROOT / "zensical.toml").read_text(encoding="utf-8"))
    assert sorted(menu) == sorted(PAGES)


def test_the_records_of_the_project_stay_out():
    assert "log.md" not in PAGES and not any(name.startswith("rfc") for name in PAGES)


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


def test_the_code_of_the_guide_runs(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(App, "run", lambda self, **_: self)
    space: dict[str, Any] = {"__name__": "guide"}
    exec("\n".join(blocks("guides/model-update-view.md")), space)  # noqa: S102
    note = Tester(App(space["Note"](), space["notes"], space["note_view"]), (60, 10))
    note.type("hi").press("ctrl+s")
    assert note.model.saved == "hi" and "saved" in note.toasts
    names = Tester(App(space["Names"](), space["names_view"]), (60, 10))
    names.type("Ada").press("enter").click(text="Remove")
    assert names.model.saved == ()
