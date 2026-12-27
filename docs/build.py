"""Build the documentation site from the files people already read on GitHub.

    uv run --group docs task docs         # serve it at http://localhost:8000 and follow the changes
    uv run --group docs task docs-build   # write it to build/site

The site generator serves only what is inside one folder, and the pictures live in `assets/`, where the READMEs find
them. So the pages are gathered in `build/docs` (never committed), with the pictures they use and with their links
adjusted: the same Markdown works on GitHub and on the site. Only the pages in `nav` of zensical.toml are gathered.

Two markers keep a page true to the code (GitHub shows a normal block and nothing):

    ```python preview             # the block is a whole program with `app = App(...)`: it runs, and becomes the tabs
    ```python preview size=60x12 press=tab,enter       "Preview" (a light and a dark picture of it) and "Code"
    <!-- api: Button -->          # a table of the arguments of `tuitela.Button`, from its signature

A ```mermaid block is drawn by `tuitela.Diagram` (light and dark); its `%% alt: text` line describes the picture.

The API pages are written here too, one entry per public name, and mkdocstrings fills them from the docstrings.
"""

from __future__ import annotations

import inspect
import os
import re
import subprocess
import sys
import textwrap
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from functools import cache, reduce
from itertools import count
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # run as a script: the package of this checkout, not an installed one

import tuitela  # noqa: E402
from tuitela import App, Diagram, Model  # noqa: E402
from tuitela.graphics.diagram import parse_diagram  # noqa: E402
from tuitela.render.export import to_svg  # noqa: E402
from tuitela.render.look import defaults, look, set_defaults  # noqa: E402
from tuitela.render.theme import current_theme, set_theme  # noqa: E402
from tuitela.testing import Tester  # noqa: E402

OUT = ROOT / "build" / "docs"
SOURCE = "https://github.com/fabiohcsouza/tuitela/blob/main/"
POLL = 0.5  # seconds between two looks at the sources while serving

RENAMED = {"CHANGELOG.md": "changelog.md"}
THEMES = {"light": "light", "dark": "tokyo-night"}  # the pictures of a preview, for each color scheme of the site
WIDTH, TALLEST = 60, 40  # cells of a preview: its width, and the most rows of one that gives no size
MARGIN = 12  # pixels around a picture, about one cell, so nothing touches its rounded corners
MERMAID = re.compile(r"^```mermaid\n(?P<code>.*?)^```$", re.MULTILINE | re.DOTALL)
ALT = re.compile(r"^\s*%% alt: (.+)$", re.MULTILINE)
CANVAS = 200  # cells each way: room for any diagram of the site, which is then cut to what it draws
PREVIEW = re.compile(r"^```python preview(?P<options>[^\n]*)\n(?P<code>.*?)^```$", re.MULTILINE | re.DOTALL)
PYTHON = re.compile(r"^```python[^\n]*\n(.*?)^```$", re.MULTILINE | re.DOTALL)
STEPS = ("tutorials/", "guides/")  # their blocks go on from one another: a preview runs those above it too
API_MARKER = re.compile(r"^<!-- api: (?P<name>[\w.]+) -->$", re.MULTILINE)
LINK = re.compile(r"(?P<image>!?)\[(?P<text>[^\]\n]*)\]\((?P<path>[^)\s#]+)(?P<anchor>#[^)\s]*)?\)")
FENCE = re.compile(r"^( *```.*?^ *```)", re.MULTILINE | re.DOTALL)

# file: (title, what it holds, the modules whose public names it lists, as in `tuitela._SOURCES`)
API = {
    "app": ("App and model", "The app, its model and update, the messages and the test pilot.", ("core",)),
    "layout": ("Layout", "Containers: rows, grids, docks, panes, dialogs and what scrolls.", ("layout",)),
    "render": ("Text, style and themes", "Text, markup, colors, animation and export.", ("render",)),
    "input": ("Input", "Widgets that take a value from the person.", ("widgets.input",)),
    "data": ("Data", "Lists, tables, trees, logs and documents.", ("widgets.data", "widgets.common")),
    "feedback": ("Feedback", "Progress, charts, timers and messages.", ("widgets.feedback",)),
    "frame": ("Frame and dialogs", "Header, footer, and the parts of the ready dialogs.",
              ("widgets.frame", "widgets.dialogs")),
    "graphics": ("Graphics", "Canvas, plots, images, QR codes and diagrams.", ("graphics",)),
    "effects": ("Visual effects", "Logos, reveals and ambient effects.", ("widgets.effects",)),
    "editor": ("Editor and terminal", "The modal editor and the embedded terminal.",
               ("widgets.editor", "widgets.terminal")),
}
MODULES = {  # namespaces with names of their own: file -> (title, module, names)
    "fx": ("Effects (fx)", "tuitela.fx", tuple(tuitela.fx._SOURCES)),
    "widget": ("Writing a widget", "tuitela.widget", tuple(tuitela.widget._SOURCES)),
    "testing": ("Testing", "tuitela.testing", ("Tester", "assert_snapshot")),
}


def names_of(prefixes: tuple[str, ...]) -> list[str]:
    """The public names whose module is under one of the prefixes, in alphabetical order."""
    return sorted((name for name, module in tuitela._SOURCES.items()
                   if any(module == p or module.startswith(f"{p}.") for p in prefixes)), key=str.lower)


def api_pages() -> dict[str, str]:
    """The API pages: the path of each one in the site and its Markdown."""
    pages, rows = {}, []
    for file, (title, about, prefixes) in API.items():
        # the module that defines it: mkdocstrings reads the code, and not every name is imported in `tuitela` itself
        entries = "\n\n".join(f"::: tuitela.{tuitela._SOURCES[name]}.{name}" for name in names_of(prefixes))
        pages[f"api/{file}.md"] = f"# {title}\n\n{about}\n\n{entries}\n"
        rows.append(f"| [{title}]({file}.md) | {about} |")
    for file, (title, module, names) in MODULES.items():
        entries = "\n\n".join(f"::: {module}.{name}" for name in names)
        pages[f"api/{file}.md"] = f"# {title}\n\nNames of `{module}`.\n\n{entries}\n"
        rows.append(f"| [{title}]({file}.md) | Names of `{module}`. |")
    pages["api/index.md"] = "\n".join((
        "# API reference", "",
        "Every public name, from the docstrings of the code. The component pages have pictures and examples.",
        "", "| Page | What it holds |", "|---|---|", *rows, ""))
    return pages


def menu() -> list[str]:
    """The pages of `nav` in zensical.toml, as they are named in the site."""
    options = (ROOT / "zensical.toml").read_text(encoding="utf-8")  # no tomllib: the tests run on Python 3.10
    nav = options.partition("\nnav = [")[2].partition("\n]\n")[0]
    return re.findall(r'"([\w/-]+\.md)"', nav)


def sources() -> dict[str, str]:
    """The pages written by hand: the path in the repository -> the path in the site. Only those of the menu: a
    record or an internal document in docs/ is not published for being there."""
    paths = [path.relative_to(ROOT).as_posix() for path in sorted((ROOT / "docs").rglob("*.md"))]
    published = set(menu())
    named = {path: RENAMED.get(path, path.removeprefix("docs/")) for path in (*paths, "CHANGELOG.md")}
    return {path: name for path, name in named.items() if name in published}


def used_rows(lines: list[str]) -> int:
    return max((row + 1 for row, line in enumerate(lines) if line.strip()), default=1)


def framed(svg: str, background: str) -> str:
    """The picture inside a larger one, with a margin of its own background."""
    width, height = (int(n) + 2 * MARGIN for n in re.findall(r' (?:width|height)="(\d+)"', svg)[:2])
    inner = svg.replace("<svg ", f'<svg x="{MARGIN}" y="{MARGIN}" ', 1)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="{background}"/>{inner}</svg>')


@contextmanager
def kept_look() -> Iterator[None]:
    """A preview may change the look of the whole library (`App(border=)`): put it back for what is drawn next."""
    theme, border, solid, colors, widgets = look.theme, look.border, look.solid, look.colors, defaults()
    try:
        yield
    finally:
        look.set(theme=theme, border=border, solid=solid, colors=colors)
        set_defaults(**asdict(widgets))


@cache  # `serve` gathers twice a second, and a preview runs a whole app
@kept_look()
def pictures_of(code: str, size: str, press: str) -> dict[str, str]:
    """Run the program of a preview and draw its `app`, once for each color scheme."""
    space: dict = {"__name__": "__preview__"}
    # without the annotations future of this file: a `Model` in a preview needs real annotations before 3.15
    exec(compile(code, "<preview>", "exec", dont_inherit=True), space)  # noqa: S102 (our own pages)
    width, height = (int(n) for n in size.split("x")) if size else (WIDTH, 0)
    tester = Tester(space["app"], (width, height or TALLEST))
    if press:
        tester.press(*(" " if key == "space" else key for key in press.split(",")))  # options hold no spaces
    if not height:
        height = used_rows(space["app"].frame(tester.size).lines())
        tester.resize(width, height)
    return shots(space["app"], width, height)


def shots(app: App, width: int, height: int) -> dict[str, str]:
    """The screen of `app` as a light and a dark picture."""
    pictures = {}
    for mode, theme in THEMES.items():
        set_theme(theme)
        pictures[mode] = framed(to_svg(app.frame((width, height))), current_theme().bg)
    return pictures


@cache
@kept_look()
def diagram_pictures(source: str) -> dict[str, str]:
    """A Mermaid text drawn by `Diagram`, as large as the drawing."""
    parse_diagram(source)  # raises on a mistake, which `Diagram` would only show in red

    def view(model: Model) -> Diagram:
        return Diagram(source)

    app = App(Model(), view)
    lines = app.frame((CANVAS, CANVAS)).lines()
    return shots(app, max(len(line.rstrip()) for line in lines), used_rows(lines))


def shown(pictures: dict[str, str], alt: str, stem: str, page: str, files: dict[str, bytes]) -> str:
    """The Markdown that shows the picture of each color scheme; the pictures go into `files`."""
    for mode, svg in pictures.items():
        files[f"{stem}-{mode}.svg"] = svg.encode()
    here = os.path.relpath(stem, Path(page).parent).replace(os.sep, "/")
    return "".join(f"![{alt}]({here}-{mode}.svg#only-{mode})\n" for mode in pictures)


def drawn(match: re.Match[str], stem: str, page: str, files: dict[str, bytes]) -> str:
    """The picture of one Mermaid block."""
    alt = ALT.search(match["code"])
    if not alt:
        raise RuntimeError(f"a diagram of {page} has no `%% alt: text` line")
    try:
        pictures = diagram_pictures(match["code"])
    except ValueError as error:
        raise RuntimeError(f"the diagram of {page} fails: {stem}") from error
    return shown(pictures, alt[1], stem, page, files)


def tabs(match: re.Match[str], stem: str, page: str, files: dict[str, bytes]) -> str:
    """The "Preview" and "Code" tabs of one marked block; its pictures go into `files`."""
    options = dict(option.partition("=")[::2] for option in match["options"].split())
    try:
        above = "".join(PYTHON.findall(match.string[: match.start()])) if page.startswith(STEPS) else ""
        pictures = pictures_of(above + match["code"], options.get("size", ""), options.get("press", ""))
    except Exception as error:
        raise RuntimeError(f"the preview of {page} fails: {stem}") from error
    picture = textwrap.indent(shown(pictures, "Picture of the example", stem, page, files), "    ")
    code = textwrap.indent(f"```python\n{match['code']}```", "    ")
    return f'===! "Preview"\n\n{picture}\n=== "Code"\n\n{code}'  # `!`: a group of its own, not one with the last


def argument(p: inspect.Parameter) -> str:
    """A row of the table of arguments."""
    stars = {p.VAR_POSITIONAL: "*", p.VAR_KEYWORD: "**"}.get(p.kind, "")
    kind = "" if p.annotation is p.empty else f"`{p.annotation}`"
    if stars:
        default = ""
    elif p.default is p.empty:
        default = "required"
    elif repr(p.default) == "UNSET":
        default = "not set"
    elif callable(p.default):
        default = f"`{p.default.__name__}`"
    else:
        default = f"`{re.sub(r', [a-z_]+=None', '', repr(p.default))}`"
    return f"| `{stars}{p.name}` | {kind} | {default} |"


def arguments(match: re.Match[str]) -> str:
    """The table of the arguments of a public name, from its signature."""
    target = reduce(getattr, match["name"].split("."), tuitela)
    rows = [argument(p) for p in inspect.signature(target).parameters.values()]
    return "\n".join(("| Argument | Type | Default |", "|---|---|---|", *rows))


def expanded(markdown: str, page: str, files: dict[str, bytes]) -> str:
    """The page with its markers filled in; `files` gets the pictures."""
    stems = (f"previews/{page.removesuffix('.md')}-{n}" for n in count(1))
    markdown = PREVIEW.sub(lambda match: tabs(match, next(stems), page, files), markdown)
    diagrams = (f"previews/{page.removesuffix('.md')}-diagram-{n}" for n in count(1))
    markdown = MERMAID.sub(lambda match: drawn(match, next(diagrams), page, files), markdown)
    return API_MARKER.sub(arguments, markdown)


def front_pictures(markdown: str) -> set[str]:
    """The pictures named in the front matter (the home page), which are not Markdown links."""
    front = markdown.split("---\n", 2)[1] if markdown.startswith("---\n") else ""
    return set(re.findall(r"assets/[\w./-]+\.(?:svg|gif|png)", front))


def adjusted(markdown: str, path: str, pages: dict[str, str]) -> tuple[str, set[str]]:
    """The Markdown of `path` with its links as the site needs them, and the pictures it uses."""
    here, pictures = (ROOT / path).parent, set()

    def link(match: re.Match[str]) -> str:
        target = Path(os.path.normpath(here / match["path"]))
        if not target.is_relative_to(ROOT) or not target.exists():
            return match[0]  # an address, or text that only looks like a link
        name = target.relative_to(ROOT).as_posix()
        if name in pages or match["image"]:
            to = os.path.relpath(pages.get(name, name), Path(pages[path]).parent).replace(os.sep, "/")
        else:
            to = SOURCE + name  # a file of the repository that is not a page of the site
        if match["image"]:
            pictures.add(name)
        lazy = "{ loading=lazy }" if match["image"] else ""
        return f"{match['image']}[{match['text']}]({to}{match['anchor'] or ''}){lazy}"

    parts = FENCE.split(markdown)  # odd parts are blocks of code
    return "".join(part if i % 2 else LINK.sub(link, part) for i, part in enumerate(parts)), pictures


def gather() -> dict[str, bytes]:
    """Every file of the site: its path and what it holds."""
    pages, files = sources(), {name: text.encode() for name, text in api_pages().items()}
    for path, name in pages.items():
        source = (ROOT / path).read_text(encoding="utf-8")
        text, pictures = adjusted(source, path, pages)
        files[name] = expanded(text, name, files).encode()
        pictures |= front_pictures(source)
        files |= {picture: (ROOT / picture).read_bytes() for picture in pictures if picture not in files}
    return files


def stamped(files: dict[str, bytes], stamp: int) -> dict[str, bytes]:
    """The files with the stamp in the API pages: the server keeps a page until its Markdown changes, so without it
    the old docstrings and options would stay, even after a restart."""
    mark = f"\n<!-- {stamp} -->\n".encode()
    return {name: data + mark if name.startswith("api/") else data for name, data in files.items()}


def last_change() -> int:
    """When the code or the options of the site last changed."""
    return max(path.stat().st_mtime_ns for path in (ROOT / "zensical.toml", *(ROOT / "tuitela").rglob("*.py")))


def write(files: dict[str, bytes], out: Path) -> None:
    """Make `out` hold exactly `files`, touching only what changed (the server rebuilds what is touched)."""
    for old in [path for path in out.rglob("*") if path.is_file()]:
        if old.relative_to(out).as_posix() not in files:
            old.unlink()
    for name, data in files.items():
        path = out / name
        if not path.exists() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def serve_until_the_code_changes(command: list[str]) -> bool:
    """Serve the site, following the pages. True to start again: the server reads each module only once."""
    # shortcut: previews and tables keep the code this process loaded; restart `task docs` after changing tuitela
    stamp = last_change()
    write(stamped(gather(), stamp), OUT)
    with subprocess.Popen(command, cwd=ROOT) as server:  # noqa: S603 (a fixed command)
        try:
            while server.poll() is None:
                time.sleep(POLL)
                if last_change() != stamp:
                    return True
                write(stamped(gather(), stamp), OUT)
        except KeyboardInterrupt:
            pass
        finally:
            server.terminate()
    return False


def main(command: str) -> int:
    zensical = [sys.executable, "-m", "zensical", command]
    if command == "serve":
        while serve_until_the_code_changes(zensical):
            pass
        return 0
    write(gather(), OUT)
    return subprocess.run([*zensical, "--clean", "--strict"], cwd=ROOT, check=False).returncode  # noqa: S603


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "serve"))
