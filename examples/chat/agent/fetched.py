"""Things for the shelves that come from elsewhere: skills from a repository (yours are in mine.py). It is copied to a
temporary folder without running anything of it, its skills are read into memory, and `install` writes only what you saw
and accepted: turned off, until you turn it on in a project."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import Path

from pydantic_ai_harness.artifact_scanning import ArtifactScanner

from .basic import is_secret
from .library import (
    SKILL_FILE,
    SKILLS,
    Switch,
    fields_of,
    name_problem,
    names_on,
    own_text,
    path_of,
    put_away,
    set_switch,
    shelf,
    switch_of,
    write_own,
)
from .skills import Skill, files_of, parsed, path_problem

SECONDS = 90  # a copy that takes more is given up
MAX_SKILLS, MAX_FILES = 200, 200  # of a repository; of a skill
MAX_BYTES = 800_000  # of a skill: more is not read by anyone before accepting it
MAX_COPY = 200_000_000  # bytes of all the files of a repository, which a small download can hide
UNSEEN = re.compile(  # drawn as nothing or as a space, though Python calls them printable
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")
PROTOCOLS = "https:ssh"  # no file://, git:// nor ext::, which runs a command
SHORT = re.compile(r"[\w][\w.-]*/[\w][\w.-]*")  # owner/repo, on GitHub
HTTPS = re.compile(r"https://[a-zA-Z0-9][a-zA-Z0-9.:-]*/[\w./~-]+")  # no user nor password in it: they would be kept
SSH = re.compile(r"(ssh://)?([\w][\w.-]*@)[a-zA-Z0-9][a-zA-Z0-9.-]*[:/][\w./~:-]+")
PAGE = re.compile(r"/(tree|blob)/")  # a page inside a repository
WRONG_ADDRESS = "owner/repo, https://host/owner/repo or git@host:owner/repo, with no password in it"


@dataclass(frozen=True)
class Found:
    """A skill of a repository, or something of yours, whole. `error`: why it cannot be installed."""

    name: str
    about: str = ""
    files: tuple[tuple[str, bytes], ...] = ()  # SKILL.md first
    left: tuple[str, ...] = ()  # links and hidden files, which are not brought
    error: str = ""
    kind: str = SKILLS
    notes: tuple[str, ...] = ()  # what of it is not the same here


@dataclass(frozen=True)
class Fetched:
    """What a repository has. `only`: the skill you asked for a new version of."""

    source: str
    found: tuple[Found, ...] = ()
    only: str = ""
    error: str = ""


def address(text: str) -> str:
    """Where to copy it from. Raises ValueError when it is not an address."""
    text = text.strip().removesuffix("/")
    if SHORT.fullmatch(text):
        return f"https://github.com/{text}"
    if PAGE.search(text):
        raise ValueError("the address of the repository, without what comes from /tree/ or /blob/ on")
    if HTTPS.fullmatch(text) or SSH.fullmatch(text):
        return text
    raise ValueError(WRONG_ADDRESS)


def address_problem(text: str) -> str | None:
    try:
        address(text)
    except ValueError as e:
        return str(e)
    return None


# ---------------------------------------------------------------- reading a repository


def copy_of(url: str, folder: Path) -> None:
    """The last commit, by git: no hook, no submodule, no question. Raises OSError with what git said."""
    quiet = {"GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": PROTOCOLS, "GIT_LFS_SKIP_SMUDGE": "1",
             "GIT_SSH_COMMAND": "ssh -o BatchMode=yes", "GIT_ASKPASS": "true", "SSH_ASKPASS": "true"}
    env = {**os.environ, **quiet}
    git("clone", "--quiet", "--no-checkout", "--depth", "1", "--single-branch", "--no-tags",
        "--no-recurse-submodules", "--template=", "--", url, str(folder), env=env)
    listed = git("-C", str(folder), "ls-tree", "-r", "-l", "HEAD", env=env).splitlines()
    if sum(int(size) for size in (line.split(maxsplit=4)[3] for line in listed) if size.isdigit()) > MAX_COPY:
        raise OSError(f"its files have more than {MAX_COPY // 1_000_000} MB")
    git("-C", str(folder), "checkout", "--quiet", "HEAD", env=env)


def git(*words: str, env: dict[str, str], before: tuple[str, ...] = (), errors: str = "replace") -> str:
    """What it printed. Raises OSError with what it said when it fails. `before`: what goes before the command."""
    argv = [*before, "git", "-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false", *words]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, errors=errors, check=False,  # noqa: S603
                              stdin=subprocess.DEVNULL, timeout=SECONDS, env=env)
    except subprocess.TimeoutExpired as e:
        raise OSError(f"it took more than {SECONDS} seconds") from e
    if done.returncode:
        said = done.stderr.strip().splitlines()
        why = next((line for line in said if line.startswith("fatal:")), said[-1] if said else "")
        raise OSError(why.encode(errors="replace").decode() or f"git ended with {done.returncode}")
    return done.stdout


def skill_folders(top: Path) -> list[Path]:
    """The folders with a SKILL.md, those near the top first. Links are not followed."""
    found = []
    for folder, inside, names in os.walk(top):
        inside[:] = sorted(name for name in inside if name != ".git")
        if SKILL_FILE in names and not (Path(folder) / SKILL_FILE).is_symlink():
            found.append(Path(folder))
    return sorted(found, key=lambda p: (len(p.parts), p))


def leads_out(path: Path, links: bool) -> bool:
    """Whether it is not to be read: any link, or with `links` only what is a secret, also by a link of its folder."""
    return is_secret(path.resolve().parts) if links else path.is_symlink()


def read_files(folder: Path, *, links: bool = False) -> tuple[tuple[tuple[str, bytes], ...], tuple[str, ...]]:
    """(its files, what is left out). `links`: a link to a file is that file, in a folder of yours, unless it goes to
    a secret. Raises ValueError when there is too much to be read before accepting it."""
    files: list[tuple[str, bytes]] = []
    left: list[str] = []
    size = 0
    for where, inside, names in os.walk(folder):
        inside[:] = sorted(name for name in inside if name != ".git")
        linked = [name for name in inside if (Path(where) / name).is_symlink()]
        for name in (*linked, *sorted(names)):
            path = Path(where) / name
            short = path.relative_to(folder).as_posix()
            if leads_out(path, links) or not path.is_file() or path_problem(short):
                left.append(short)
                continue
            size += path.stat().st_size
            if size > MAX_BYTES or len(files) == MAX_FILES:
                raise ValueError(f"it has more than {MAX_FILES} files or {MAX_BYTES // 1000} KB")
            files.append((short, path.read_bytes()))
    return tuple(sorted(files, key=lambda f: (f[0] != SKILL_FILE, f[0]))), tuple(left)


def read_found(folder: Path, called: str, *, links: bool = False) -> Found:
    """The skill of a folder; `called` when its SKILL.md does not say its name."""
    name = called
    try:
        files, left = read_files(folder, links=links)  # first: it is where the size is limited
        if SKILL_FILE not in dict(files):
            raise ValueError(f"its {SKILL_FILE} is a link to a secret or to nothing")
        text = dict(files)[SKILL_FILE].decode("utf-8")
        name = str(fields_of(text)[0].get("name") or called)
        skill: Skill = parsed(name, text)
    except (OSError, ValueError) as e:  # a text that is not UTF-8 is a ValueError too
        return Found(name if not name_problem(name) else readable(called), error=readable(str(e)))
    return Found(name, readable(skill.about), files, left)


def read_repository(top: Path, url: str) -> tuple[Found, ...]:
    """Its skills, one of each name: the nearest to the top."""
    folders = skill_folders(top)
    if len(folders) > MAX_SKILLS:
        raise ValueError(f"it has more than {MAX_SKILLS} skills")
    whole = re.split(r"[/:]", url)[-1].removesuffix(".git")
    found: dict[str, Found] = {}
    for folder in folders:
        one = read_found(folder, whole if folder == top else folder.name)
        found.setdefault(one.name, one)
    return tuple(found.values())


def fetch(source: str, only: str = ""):
    """Cmd: the skills of a repository; with `only`, that one."""

    def run() -> Fetched:
        folder = Path(tempfile.mkdtemp(prefix="tuitela-skills-"))
        try:
            url = address(source)
            copy_of(url, folder / "copy")
            found = read_repository(folder / "copy", url)
        except (OSError, ValueError) as e:
            return Fetched(source, only=only, error=str(e))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        found = tuple(one for one in found if only in ("", one.name))
        return Fetched(source, found, only, "" if found else f"it has no {only or 'folder with a ' + SKILL_FILE}")

    return run


# ---------------------------------------------------------------- what you see before accepting


def readable(text: str) -> str:
    """The text with what does not show, such as a zero-width space, written as its code: nothing is hidden from you."""
    return "".join(c if (c.isprintable() and not UNSEEN.match(c)) or c in "\n\t" else f"<U+{ord(c):04X}>"
                   for c in text.replace("\r\n", "\n"))


def shown(data: bytes) -> str | None:
    """The text of a file; None when it is not one."""
    try:
        return readable(data.decode("utf-8")) if b"\0" not in data else None
    except UnicodeDecodeError:
        return None


def installed(kind: str, name: str) -> dict[str, bytes]:
    """The files of the one of this name that you have."""
    if name not in names_on(kind):
        return {}
    if kind != SKILLS:
        return {f"{name}.md": (own_text(path_of(kind, name)) or "").encode()}
    return {path: (shelf(SKILLS) / name / path).read_bytes() for path in files_of(name)}


def is_new(one: Found) -> bool:
    """You do not have it, or not as it is there."""
    return installed(one.kind, one.name) != dict(one.files)


def review_lines(one: Found) -> list[str]:
    """All that would be installed, or what changes in the one you have; a line starts with + or - then."""
    have = installed(one.kind, one.name)
    lines: list[str] = []
    for path, data in one.files:
        text, old = shown(data), have.pop(path, None)
        if old == data:
            continue
        lines += ["", f"@ {path}"]
        before = "" if old is None else shown(old)
        if text is None or before is None:
            lines.append(f"  {len(data)} bytes that are not text, and cannot be shown here")
        elif old is None:
            lines += [f"  {line}" for line in text.split("\n")]
        else:
            lines += list(unified_diff(before.split("\n"), text.split("\n"), lineterm="", n=2))[2:]
    lines += [f"- {path} goes away" for path in have]
    return lines[1:] if lines[:1] == [""] else lines


def warnings(one: Found) -> tuple[str, ...]:
    """What in its files looks like an attack. Nothing found does not mean that it is safe."""
    scanner, said = ArtifactScanner(), []
    for path, data in one.files:
        result = scanner.scan(data.decode("utf-8", "replace"), source=path)
        said += [f"{path}: {readable(finding.excerpt)}" for finding in result.findings]
    said += [f"{path}: not brought, a link or a hidden file" for path in one.left]
    said += one.notes
    return tuple(dict.fromkeys(said))


# ---------------------------------------------------------------- installing


def install(source: str, accepted: Sequence[Found], *, on: bool = False) -> None:
    """Write exactly what was shown. One you had from the same place stays on where it was; any other starts off, or,
    with `on`, on in every project."""
    for one in accepted:
        if one.error or name_problem(one.name):
            raise ValueError(f"{one.name} cannot be installed: {one.error}")
        had = one.name in names_on(one.kind)
        switch = switch_of(one.kind, one.name)
        if not had or switch.source != source:  # before its files: what has no switch is on
            set_switch(one.kind, one.name, Switch(every=on, source=source))
        if one.kind == SKILLS:
            write_skill(one, had=had)
            continue
        if had:
            put_away(one.kind, one.name)
        write_own(path_of(one.kind, one.name), one.files[0][1].decode("utf-8"))


def write_skill(one: Found, *, had: bool) -> None:
    """All its files or none."""
    shelf(SKILLS).mkdir(parents=True, exist_ok=True)
    ready = Path(tempfile.mkdtemp(prefix=f".{one.name}-", dir=shelf(SKILLS)))
    try:
        for path, data in one.files:
            (ready / path).parent.mkdir(parents=True, exist_ok=True)
            (ready / path).write_bytes(data)
        if had:
            put_away(SKILLS, one.name)
        ready.rename(shelf(SKILLS) / one.name)
    except OSError:
        shutil.rmtree(ready, ignore_errors=True)
        raise
