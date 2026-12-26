"""What you already wrote for other agents: the sub-agents, skills and rules of Claude Code (`~/.claude`) and of
`~/.agents`. It is read from your home folder, never from a project, and copied to the shelves (library.py) once you saw
it: a change there comes when you look for a new version."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from pathlib import Path

from .fetched import MAX_BYTES, Fetched, Found, leads_out, read_found, readable
from .library import AGENTS, RULES, SKILL_FILE, described, fields_of, name_problem
from .roster import BUILT_IN, MAIN, Member, text_of

MINE = "your Claude Code"  # where they come from, in the place of an address: it cannot be one
CLAUDE, SHARED = ".claude", ".agents"
WHOLE = ("CLAUDE.md", "CONTRACT.md", "AGENTS.md")  # the instructions of every project
EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}  # the tools that change files there
MAIN_EDITS = {"Edit", "Write", "*"}  # an agent denied one of them is there to read
TAKEN = "another of this name comes in its place"
RUNS = "Bash"
Made = tuple[str, str, tuple[str, ...]]  # the text of here, what it is for, and what is not the same


def mine(only: str = "", kind: str = ""):
    """Cmd: all of it; with `only`, the one of that name and kind."""

    def run() -> Fetched:
        try:
            every = one_each(things(Path.home()))
        except OSError as e:
            return Fetched(MINE, only=only, error=str(e))
        found = tuple(one for one in every if only in ("", one.name) and kind in ("", one.kind))
        return Fetched(MINE, found, only, "" if found else f"there is no {only or 'agent, skill or rule'} there")

    return run


def one_each(every: Iterable[Found]) -> tuple[Found, ...]:
    """Of two with the same name, the first that loads. The other says so, unless it is the same file."""
    kept: dict[tuple[str, str], Found] = {}
    lost = []
    for one in every:
        first = kept.setdefault((one.kind, one.name), one)
        if (first.files, first.error) == (one.files, one.error):
            continue
        if first.error and not one.error:
            kept[one.kind, one.name], one = one, first
        lost.append(one if one.error else replace(one, files=(), error=TAKEN))
    return (*kept.values(), *lost)


def things(home: Path) -> Iterator[Found]:
    """In `~/.claude` first: `one_each` keeps the first of a name."""
    tops = (home / CLAUDE, home / SHARED)
    for top in tops:
        for path in sorted((top / "agents").glob("*.md")):
            yield text_found(AGENTS, path, member_text, path.stem)
    for top in tops:
        for path in sorted((top / "skills").glob(f"*/{SKILL_FILE}")):
            yield read_found(path.parent, path.parent.name, links=True)
    for top in tops:
        # also those of a folder of them, which can be a link, as dotfiles make
        paths = [path for path in (*(top / name for name in WHOLE), *sorted((top / "rules").glob("*.md")),
                                   *sorted((top / "rules").glob("*/*.md"))) if path.is_file()]
        times = Counter(path.stem.lower() for path in paths)
        for path in paths:
            alone = times[path.stem.lower()] == 1 or path.parent.name == "rules"
            yield text_found(RULES, path, rule_text, path.stem if alone else f"{path.parent.name}-{path.stem}")


def text_found(kind: str, path: Path, made: Callable[[str], Made], called: str) -> Found:
    name = re.sub(r"[^a-z0-9]+", "-", called.lower()).strip("-")
    try:
        if leads_out(path, links=True):
            raise ValueError("it is a link to a secret")
        if path.stat().st_size > MAX_BYTES:
            raise ValueError(f"it has more than {MAX_BYTES // 1000} KB")
        text, about, notes = made(path.read_text(encoding="utf-8"))
        if problem := name_problem(name):
            raise ValueError(f"its name must have {problem}")
        if kind == AGENTS and name in MAIN:
            raise ValueError("its name is of an agent you talk with here")
        if kind == AGENTS and name in BUILT_IN:
            notes = (*notes, f"it takes the place of the {name} that comes with the chat")
    except (OSError, ValueError) as e:
        return Found(readable(path.stem), error=readable(str(e)), kind=kind)
    return Found(name, readable(about), ((f"{name}.md", text.encode()),), kind=kind, notes=notes)


def tool_names(fields: dict, field: str) -> set[str] | None:
    """The tools a field lists, without what each one is limited to; None when it is not there."""
    if field not in fields:
        return None
    listed = fields[field] or ""
    if not isinstance(listed, str | list):
        raise ValueError(f"`{field}` is not a list of tools")
    text = listed if isinstance(listed, str) else ",".join(map(str, listed))
    return set(re.sub(r"\([^)]*\)", "", text).replace(",", " ").split())


def can_edit(fields: dict) -> bool:
    given, denied = tool_names(fields, "tools"), tool_names(fields, "disallowedTools") or set()
    if "plan" in str(fields.get("permissionMode")) or denied & MAIN_EDITS:
        return False
    return given is None or "*" in given or bool(given & EDITS - denied)


def member_text(text: str) -> Made:
    """The file of a sub-agent of here, what it is for, and what of it does not come."""
    fields, body = fields_of(text)
    about, notes = described(fields), []
    writes = can_edit(fields)
    if not writes and RUNS in (tool_names(fields, "tools") or ()):
        notes.append("it could run commands there; here it only reads. `writes: true` in its file lets it do both")
    if fields.get("model"):
        notes.append(f"its model there is {fields['model']}; here it uses the one of the sub-agents, or the `model` "
                     "you put in its file")
    if not body:
        raise ValueError("it has no instructions")
    return text_of(Member("", about, body, writes)), about, tuple(notes)


def rule_text(text: str) -> Made:
    if not text.strip():
        raise ValueError("it is empty")
    notes = ("a line that starts with @ brings no other file here",) if re.search(r"^@\S", text, re.MULTILINE) else ()
    return text, f"{len(text):,} characters, which every agent reads in every turn", notes
