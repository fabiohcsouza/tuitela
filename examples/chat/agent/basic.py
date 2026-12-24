"""The commands that run without asking in every mode: they only read, inside the project, what the file tools of an
agent read without asking too. A command is one of them only when all of it is understood; any other asks."""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
from pathlib import Path
from typing import NamedTuple

from .env import in_effect, variables
from .store import state_dir

# never read out by a command nobody was asked about, nor attached with @: against every part of the path, in any case
SECRET_PATTERNS = (".env*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ecdsa*", "id_ed25519*", ".aws", ".ssh",
                   ".gnupg", ".git", ".netrc", ".npmrc", ".pypirc", "secrets*", "credentials*", "auth.json*",
                   ".pydantic-ai-harness")  # the last: logs of commands, with the values they printed
NOTHING, NAMES, CONTENT, ANYTHING = "nothing", "names", "content", "anything"  # what the words after a command can be


class Basic(NamedTuple):
    flags: str  # the letters after a dash; the ones that write, wait or follow links are left out
    words: str
    skipped: int = 0  # words before the paths
    depth: str = ""  # the letter of `flags` whose value is the next word


BASIC = {"pwd": Basic("", NOTHING), "ls": Basic("1ACFGQRSUXacdghiklmnopqrstux", NAMES),
         "tree": Basic("CDFLadfhpstr", NAMES, depth="L"), "du": Basic("abcdhkmsx", NAMES, depth="d"),
         "df": Basic("BHPTahiklm", NAMES),
         "cat": Basic("AETbenstv", CONTENT), "head": Basic("0123456789cnqv", CONTENT),
         "tail": Basic("0123456789cnqv", CONTENT), "wc": Basic("Lclmw", CONTENT),
         "grep": Basic("EFGHchilnoqsvwx", CONTENT, 1), "echo": Basic("", ANYTHING), "which": Basic("a", NAMES),
         "whoami": Basic("", NOTHING), "uname": Basic("amnoprsv", NOTHING), "date": Basic("u", NOTHING)}
CHANGE_FOLDER = "cd"
DEEP = ("tree", "du")  # they list all there is under a folder, as `ls -R` does
QUIET = re.compile(r"\s2>(?:/dev/null|&1)(?=\s|;|$)")  # the only redirections: they write no file
STEP, PIPE = re.compile(r"&&|;"), "|"
# what the shell would turn into something else, or another way of joining commands
SPECIAL = re.compile(r"[$`\\<>(){}~*?\[\]#!&]")


def is_secret(parts: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(part.casefold(), p) for part in parts for p in SECRET_PATTERNS)


def is_basic(command: str, root: Path) -> bool:
    """Whether the command only reads, and only inside `root`, where it starts."""
    steps = read_steps(command)
    if steps is None:
        return False
    given = given_variables(root)
    if given is None:
        return False
    path = given.get("PATH", os.environ.get("PATH", os.defpath)).split(os.pathsep)
    root = here = root.resolve()
    for piped in steps:
        if len(piped) == 1 and piped[0][:1] == [CHANGE_FOLDER]:
            here = folder_in(piped[0][1:], here, root)
            # after a `;` the rest runs though a `cd` failed, and in another folder than the one looked at here
            if here is None or ";" in command or "CDPATH" in given:
                return False
        elif not all(_reads(words, here, root) and is_of_the_system(words[0], path, root) for words in piped):
            return False
    return True


def given_variables(root: Path) -> dict[str, str] | None:
    """Those of yours that a command gets without asking; None when they cannot be read."""
    try:
        return {v.name: v.value for v in in_effect(variables(root)) if not v.hidden}
    except (OSError, ValueError):
        return None


def read_steps(command: str) -> list[list[list[str]]] | None:
    """The words of each command: those joined by a pipe, in each step. None when the shell would do more with them."""
    if os.name == "nt" or not command.isprintable():
        return None
    if "'" not in command and '"' not in command:
        command = QUIET.sub("", command)
    if SPECIAL.search(command.replace("&&", "")):
        return None
    try:  # a separator inside quotes leaves them open, which shlex refuses
        return [[shlex.split(part) for part in step.split(PIPE)] for step in STEP.split(command)]
    except ValueError:
        return None


def folder_in(words: list[str], here: Path, root: Path) -> Path | None:
    """The folder `cd` goes to; None when it is not one of the project."""
    if len(words) != 1 or words[0].startswith("-"):
        return None
    if not plain_path(words[0], here, root, content=False):
        return None
    there = (here / words[0]).resolve()
    return there if there.is_dir() else None


def is_of_the_system(name: str, path: list[str], root: Path) -> bool:
    """Whether the shell would run the program of the computer, and not one of the project with the same name."""
    return all(os.path.isabs(folder) and not (Path(folder).resolve().is_relative_to(root)
                                              and os.path.lexists(Path(folder, name))) for folder in path)


def _without_depth(words: list[str], letter: str) -> list[str] | None:
    """The words without the values of the option `letter`. None when one is not a plain number: `+9` and `0x9` are
    depths too, and would be taken for a path."""
    if not letter:
        return words
    left, rest = [], iter(words)
    for word in rest:
        left.append(word)
        if word.startswith("-") and letter in word:
            value = next(rest, "")
            if word.index(letter) != len(word) - 1 or not (value.isascii() and value.isdecimal()):
                return None
    return left


def _reads(words: list[str], here: Path, root: Path) -> bool:
    known = BASIC.get(words[0]) if words else None
    if known is None:
        return False
    if words[0] == "echo":
        return True
    plain = _without_depth(words, known.depth)
    if plain is None:
        return False
    words = plain
    flags = [w for w in words[1:] if w.startswith("-") and w != "-"]
    paths = [w for w in words[1:] if w not in flags]
    if any(set(flag[1:]) - set(known.flags) or flag == "--" for flag in flags):
        return False
    if any(w.startswith("+") and not w[1:].isdecimal() for w in paths):  # `tail +5f` is an option too, and waits
        return False
    if known.words == NOTHING:
        return not paths
    listed = (paths or ["."]) if words[0] in DEEP or "R" in "".join(flags) else []
    if any(state_dir().resolve().is_relative_to((here / path).resolve()) for path in listed):
        return False
    return all(plain_path(path, here, root, content=known.words == CONTENT) for path in paths[known.skipped:])


def plain_path(name: str, here: Path, root: Path, *, content: bool) -> bool:
    """Whether the path is in the project, out of the state of the chat, and no secret. Never through a link: the
    shell goes back from one by the path as written, and those of /proc lead elsewhere for each program."""
    try:
        path = (here / name).resolve()
    except (OSError, RuntimeError):  # a loop of links
        return False
    if path != Path(os.path.normpath(here / name)) or not path.is_relative_to(root):
        return False
    if path.is_relative_to(state_dir().resolve()):
        return False
    return not content or not is_secret(path.relative_to(root).parts)
