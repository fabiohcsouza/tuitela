"""The shell is not a file tool: a command that only reads or writes the text of a file of the project is refused, with
the name of the tool that does it. That tool follows the read rules, shows the change and needs no quoting.

This is a habit to correct, not a guard: what is not understood goes on, to the question every command has.
"""

from __future__ import annotations

import os
import re
import shlex
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import SkipToolExecution
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition, ToolDenied

from .basic import is_secret

COMMANDS = ("run_command", "start_command")  # not the one with secrets: no file tool writes a value it cannot see
NOT_RUN = "Not run: "
READ = NOT_RUN + "read_file reads a file, with line numbers. Make a call for each one."
EDIT = NOT_RUN + "edit_file changes a file, and the user sees the change."
WRITE = NOT_RUN + "write_file writes a file, and edit_file changes a part of one. The user sees the change."
SCRIPT = NOT_RUN + "write a script to a file with write_file, then run that file."
TOKEN = re.compile(r"""(?P<comment>\#[^\n]*)
    | (?P<op>&>>?|\d*(?:<<<|<<-?|<&|<|>>|>\||>&|>)|&&|\|\||\|&|[|;&\n()])
    | (?P<word>(?:[^\s'"\\;&|<>()]|\\.|'[^']*'|"(?:\\.|[^"\\])*")+)""", re.VERBOSE | re.DOTALL)
SPACES = re.compile(r"[^\S\n]*")
GIVEN = re.compile(r"\w+=")  # a variable for the command after it
UNKNOWN = re.compile(r"[$`]")  # the shell puts something there
SED_IN_PLACE = re.compile(r"-[nErsuz]*i|--in-place")
PERL_IN_PLACE = re.compile(r"-[0-7alnpsw]*i")
SHELLS = ("sh", "bash", "zsh", "dash")
INTERPRETERS = re.compile(r"(?:python[\d.]*|node|ruby|perl|sh|bash|zsh|dash)\Z")
CODE_GIVEN = re.compile(r"-[a-zA-Z]*[cemp]\Z|--(?:eval|print)")  # python -c and -m, bash -lc, node -e: what it runs
RUNNERS = ("uv", "poetry", "env")  # the program is among the words after them
TEXT = ("echo", "printf", "tee")  # what they print, the agent could write; `cat` too, with no file
PAGERS = ("cat", "head", "tail")
MOVES = ("pushd", "popd")
QUOTES = frozenset("'\"\\")


@dataclass
class _Simple:
    """One program of a line, with its words and where its output goes."""

    words: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    given: bool = False  # a text in the command itself, by << or <<<
    filled: bool = False  # the shell puts something in the text of its heredoc

    @property
    def computed(self) -> bool:
        """Whether the shell makes a part of its text, which the agent may not know."""
        return self.filled or any(map(UNKNOWN.search, self.words))

    @property
    def program(self) -> str:
        return Path(self.words[0]).name if self.words else ""

    @property
    def files(self) -> list[str]:
        return [word for word in self.words[1:] if not word.startswith("-")]

    def take(self, word: str, into: str) -> None:
        """A word after the redirection `into`, or one of the program."""
        if not into:
            if self.words or not GIVEN.match(word):
                self.words.append(word)
        elif ">" in into and not into.endswith(">&") and word != os.devnull:  # after `>&` comes a number
            self.writes.append(word)


def _tokens(command: str) -> list[tuple[str, str]] | None:
    """(kind, text). None when it is not understood, as with an open quote."""
    command, found, at, heredoc = command.replace("\\\n", ""), [], 0, False
    while (at := SPACES.match(command, at).end()) < len(command):
        token = TOKEN.match(command, at)
        if token is None:
            return None
        kind, text, at = token.lastgroup, token[0], token.end()
        if heredoc and text == "\n":  # its text follows, and what comes after that is not looked at
            return _with_filled(found) if UNKNOWN.search(command, at) else found
        heredoc = heredoc or _opens(kind, text)
        if kind != "comment":
            found.append((kind, text))
    return found


def _opens(kind: str, text: str) -> bool:
    """Whether a heredoc starts here."""
    return kind == "op" and "<<" in text and text != "<<<"


def _with_filled(found: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """With a mark in each heredoc the shell puts something in: not in one whose end word has quotes."""
    marked = found[:1]
    for one, after in pairwise(found):
        marked += [("filled", ""), after] if _opens(*one) and not QUOTES & set(after[1]) else [after]
    return marked


def _plain(word: str) -> str:
    """The word without its quotes. One the shell would change stays as written, which names no file."""
    try:
        return word if UNKNOWN.search(word) else "".join(shlex.split(word))
    except ValueError:
        return word


def _pipelines(command: str) -> Iterator[list[_Simple]]:
    """The programs of each step, those joined by a pipe together."""
    line, into = [_Simple()], ""
    for kind, text in _tokens(command) or ():
        if kind == "word":
            line[-1].take(_plain(text), into)
            into = ""
        elif kind == "filled":
            line[-1].filled = True
        elif "<" in text or ">" in text:
            line[-1].given = line[-1].given or "<<" in text
            into = text
        elif text in ("|", "|&"):
            line.append(_Simple())
        else:
            yield line
            line = [_Simple()]
    yield line


def _inside(name: str, here: Path, root: Path) -> bool:
    """Whether a file tool opens it. A secret has its own rules (reads.py)."""
    if not name or UNKNOWN.search(name):
        return False
    path = Path(os.path.normpath(here / os.path.expanduser(name)))
    return path.is_relative_to(root) and not is_secret(path.relative_to(root).parts)


def _in_place(one: _Simple) -> bool:
    flag = {"sed": SED_IN_PLACE, "perl": PERL_IN_PLACE}.get(one.program)
    return flag is not None and any(flag.match(word) for word in one.words[1:])


def _is_script(one: _Simple) -> bool:
    """A program written inside the command: an interpreter with a text, and nothing else to run."""
    names = one.words if one.program in RUNNERS else one.words[:1]
    at = next((i for i, name in enumerate(names) if INTERPRETERS.match(Path(name).name)), None)
    if not one.given or at is None:
        return False
    for word in one.words[at + 1:]:
        if word in ("-", "-s"):
            return True
        if not word.startswith("-") or CODE_GIVEN.match(word):
            return False
    return True


def _is_text(one: _Simple) -> bool:
    return not one.computed and (one.program in TEXT or (one.program == "cat" and not one.files))


def _of(line: list[_Simple], here: Path, root: Path) -> str:
    first = line[0]
    if any(map(_is_script, line)):
        return SCRIPT
    if any(_in_place(one) and any(_inside(name, here, root) for name in one.files[-1:]) for one in line):
        return EDIT
    written = [name for one in line for name in (*one.writes, *(one.files if one.program == "tee" else ()))]
    if all(map(_is_text, line)) and any(_inside(name, here, root) for name in written):
        return WRITE
    shows = first.program == "cat" and first.files and not written and all(one.program in PAGERS for one in line)
    if shows and all(_inside(name, here, root) and os.path.isfile(here / name) for name in first.files):
        return READ
    return ""


def _moved(first: _Simple, here: Path) -> Path | None:
    """The folder after this program. None when only the shell knows it."""
    if first.program in MOVES:
        return None
    if first.program != "cd":
        return here
    to = first.files[0] if first.files else "~" if len(first.words) == 1 else "-"
    return None if to == "-" or UNKNOWN.search(to) else Path(os.path.normpath(here / os.path.expanduser(to)))


def instead(command: str, root: Path, here: Path | None = None) -> str:
    """What to tell the agent to use in place of this command, run in `here`; "" when no file tool does what it does."""
    if os.name == "nt" or "\0" in command:  # another shell, with other words; or one that cannot run
        return ""
    here = here or root
    for line in _pipelines(command):
        first = line[0]
        if (here := _moved(first, here)) is None:
            return ""
        if first.program in SHELLS and len(first.words) > 2 and first.words[1].endswith("c"):
            said = instead(first.words[2], root, here)
        else:
            said = _of(line, here, root)
        if said and not (said == READ and _is_grouped(command)):
            return said
    return ""


def _is_grouped(command: str) -> bool:
    """Whether a part of it is in parentheses: what `cat` prints there can be for another program."""
    return ("op", "(") in (_tokens(command) or ())


class FileToolsFirst(AbstractCapability[Any]):
    """Goes before what asks: nobody is asked about a command that will not run."""

    def __init__(self, root: Path) -> None:
        self.root = root

    async def before_tool_execute(self, ctx: RunContext[Any], *, call: ToolCallPart, tool_def: ToolDefinition,
                                  args: dict[str, Any]) -> dict[str, Any]:
        if call.tool_name in COMMANDS and (said := instead(str(args.get("command", "")), self.root)):
            raise SkipToolExecution(ToolDenied(said))
        return args
