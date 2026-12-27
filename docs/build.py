"""Build the documentation site from the files people already read on GitHub.

    uv run --group docs task docs         # serve it at http://localhost:8000 and follow the changes
    uv run --group docs task docs-build   # write it to build/site

The site generator serves only what is inside one folder, and the pictures live in `assets/`, where the READMEs find
them. So the pages are gathered in `build/docs` (never committed), with the pictures they use and with their links
adjusted: the same Markdown works on GitHub and on the site. The API pages are written here too, one entry per public
name, and mkdocstrings fills them from the docstrings.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # run as a script: the package of this checkout, not an installed one

import tuitela  # noqa: E402

OUT = ROOT / "build" / "docs"
SOURCE = "https://github.com/fabiohcsouza/tuitela/blob/main/"
POLL = 0.5  # seconds between two looks at the sources while serving

RENAMED = {"docs/README.md": "gallery.md", "CHANGELOG.md": "changelog.md"}
PRIVATE = ("docs/log.md", "docs/rfc/")  # records of the project, not documentation of the library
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
        entries = "\n\n".join(f"::: tuitela.{name}" for name in names_of(prefixes))
        pages[f"api/{file}.md"] = f"# {title}\n\n{about}\n\n{entries}\n"
        rows.append(f"| [{title}]({file}.md) | {about} |")
    for file, (title, module, names) in MODULES.items():
        entries = "\n\n".join(f"::: {module}.{name}" for name in names)
        pages[f"api/{file}.md"] = f"# {title}\n\nNames of `{module}`.\n\n{entries}\n"
        rows.append(f"| [{title}]({file}.md) | Names of `{module}`. |")
    pages["api/index.md"] = "\n".join((
        "# API reference", "",
        "Every public name, from the docstrings of the code. The [gallery](../gallery.md) has pictures and samples.",
        "", "| Page | What it holds |", "|---|---|", *rows, ""))
    return pages


def sources() -> dict[str, str]:
    """The pages written by hand or by the tests: the path in the repository -> the path in the site."""
    paths = [path.relative_to(ROOT).as_posix() for path in sorted((ROOT / "docs").rglob("*.md"))]
    kept = [path for path in (*paths, "CHANGELOG.md") if not path.startswith(PRIVATE)]
    return {path: RENAMED.get(path, path.removeprefix("docs/")) for path in kept}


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
        text, pictures = adjusted((ROOT / path).read_text(encoding="utf-8"), path, pages)
        files[name] = text.encode()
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
