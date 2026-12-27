"""What the agents may read: rules by path, each one to deny, ask or allow, in every permission mode.

Yours come first (grants.py, kind "read"), then those you start with: secrets are denied, their templates are not.
The file tools follow them on the real path of a file. A command follows them for the files it names; a program can
still open one by itself, or reach it through a whole folder (`grep -r`, `git diff`).
"""

from __future__ import annotations

import glob
import os
import re
import shlex
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import ApprovalRequired, SkipToolExecution
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition, ToolDenied
from pydantic_ai_harness import FileSystem

from .grants import load_grants
from .instead import FileToolsFirst
from .owned import OwnedFiles, Owner
from .tree.place import project_of

READ, DENY, ASK, ALLOW = "read", "deny", "ask", "allow"
_SEVERITY = {ALLOW: 0, ASK: 1, DENY: 2}
TEMPLATES = (".env.example", ".env.sample", ".env.template", "*.pub")
SECRETS = (".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ecdsa*", "id_ed25519*", "~/.ssh/**",
           "~/.aws/**", "~/.gnupg/**", "**/.aws/credentials", ".netrc", ".npmrc", ".pypirc", "auth.json", "credentials",
           "credentials.json", "secrets.json", "secrets.yaml", "secrets.yml", "secrets.toml")
PATH_TOOLS = ("read_file", "write_file", "edit_file", "file_info", "search_files", "grep")
COMMAND_TOOLS = ("run_command", "start_command", "run_with_secrets")
NAMES_ONLY = ("ls", "stat", "test", "[", "echo", "printf", "touch", "chmod", "chown", "rm", "which")
SHELLS = ("sh", "bash", "zsh", "dash", "fish")
SEPARATORS = (";", "&", "&&", "|", "||", "|&", "(", ")")
UNREADABLE = "your read rules cannot be read"


class Verdict(NamedTuple):
    verdict: str = ALLOW
    rule: str = ""  # the pattern that decided, and whose it is


@cache
def _regex(pattern: str) -> re.Pattern[str]:
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", pattern)
    known = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(known.get(part, re.escape(part)) for part in parts) + r"\Z", re.IGNORECASE)


def _matches(path: Path, root: Path, pattern: str) -> bool:
    """A pattern with no `/` is a name, of the file or of a folder over it. Another is a path, from the project when it
    is not absolute, and holds all that is under it."""
    inside = path.is_relative_to(root)
    if "/" not in pattern:
        return any(_regex(pattern).match(part) for part in (path.relative_to(root) if inside else path).parts)
    if pattern.startswith("~"):
        pattern = os.path.expanduser(pattern)
    elif not pattern.startswith(("/", "**/")):
        pattern = f"{root}/{pattern}"
    return any(_regex(pattern).match(str(place)) for place in (path, *path.parents))


def rule_error(pattern: str) -> str:
    """Why this cannot be a read rule, or ""."""
    if not pattern.strip() or not pattern.isprintable():
        return "write one path or name, such as .env, *.pem or ~/.ssh/**"
    return ""


class ReadRules:
    """The rules of one project, read once: an agent is built for each turn."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        project = project_of(self.root)
        self.project = project.resolve()  # another folder when `root` is a worktree
        self.unreadable = False
        try:
            kept = load_grants()
        except (OSError, ValueError):
            kept, self.unreadable = (), True
        mine = ("", str(root), str(project), str(self.project))
        self.yours = tuple(g for g in kept if g.kind == READ and g.project in mine)

    def verdict(self, name: str, here: Path | None = None) -> Verdict:
        """For a path as a tool was given it: the strictest of how it is written and where its links lead."""
        written = Path(os.path.normpath((here or self.root) / os.path.expanduser(name)))
        try:
            real = ((here or self.root) / os.path.expanduser(name)).resolve()
        except (OSError, RuntimeError, ValueError):
            return Verdict(DENY, "a path that cannot be resolved")
        found = max((self._of(path) for path in (written, real)), key=lambda v: _SEVERITY[v.verdict])
        return Verdict(ASK, UNREADABLE) if self.unreadable and found.verdict == ALLOW else found

    def _of(self, path: Path) -> Verdict:
        mine = [Verdict(g.verdict if g.verdict in _SEVERITY else DENY, f"`{g.pattern}` (yours)")
                for g in self.yours if any(_matches(place, top, g.pattern) for place, top in self._places(path))]
        if mine:
            return max(mine, key=lambda v: _SEVERITY[v.verdict])
        if any(_matches(path, self.root, pattern) for pattern in TEMPLATES) and not self._in_home_secrets(path):
            return Verdict()
        return next((Verdict(DENY, f"`{p}` (default)") for p in SECRETS if _matches(path, self.root, p)), Verdict())

    def _places(self, path: Path) -> Iterator[tuple[Path, Path]]:
        """(path, the project it is seen from): a rule about a file of the project holds for the one of its worktree,
        and one about the worktree for that of the project."""
        yield path, self.root
        if self.project != self.root:
            inside = path.is_relative_to(self.root)
            yield (self.project / path.relative_to(self.root) if inside else path), self.project

    def _in_home_secrets(self, path: Path) -> bool:
        return any(_matches(path, self.root, p) for p in SECRETS if p.startswith("~"))

    def of_command(self, command: str) -> Verdict:
        """The strictest among the files the command names; one that names none that exists is allowed here."""
        found = Verdict()
        for name, here in _named(command, self.root):
            for path in _expanded(name, here):
                verdict = self.verdict(path, here)
                if _SEVERITY[verdict.verdict] > _SEVERITY[found.verdict]:
                    found = verdict
        return found


def _words(command: str) -> list[str]:
    lexer = shlex.shlex(command.replace("\\\n", "").replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split, lexer.commenters = True, ""
    try:
        return list(lexer)
    except ValueError:  # an open quote
        return command.split()


def _named(command: str, root: Path) -> Iterator[tuple[str, Path]]:
    """What can be a file in the command, each with the folder it would be opened from."""
    here, program, before = root, "", ""
    for word in _words(command):
        if word in SEPARATORS:
            program = ""
        elif not program:
            program = Path(word).name
        elif program == "cd":
            here = here / os.path.expanduser(word)
        elif program in SHELLS and before == "-c":
            yield from _named(word, here)
        elif program not in NAMES_ONLY or before == "<":
            yield from ((part, here) for part in _readings(word))
        before = word


def _readings(word: str) -> Iterator[str]:
    """The word, a value glued to its option, and what follows a `:`, as in `git show HEAD:.env`."""
    value = word.replace("${HOME}", "~").replace("$HOME", "~")
    for part in dict.fromkeys((value, value.partition("=")[2], value.rpartition(":")[2], value.lstrip("@"))):
        if part and not part.startswith("-"):
            yield part


def _expanded(name: str, here: Path) -> list[str]:
    """The files that exist among those the word can be: what is not there shows nothing."""
    full = os.path.join(here, os.path.expanduser(name))
    try:
        if glob.has_magic(full):
            return glob.glob(full)
        return [full] if os.path.lexists(full) else []
    except (OSError, ValueError):
        return []


def refusal(rule: str) -> str:
    return f"The read rule {rule} denies this, so it did not run. Do not retry it, nor read the file another way."


class ReadGuard(AbstractCapability[Any]):
    """Refuses a call that reads what a rule denies, and holds one a rule asks about. It goes before `Permissions`,
    which would otherwise let through by itself a command that only reads."""

    def __init__(self, rules: ReadRules) -> None:
        self.rules = rules

    async def before_tool_execute(self, ctx: RunContext[Any], *, call: ToolCallPart, tool_def: ToolDefinition,
                                  args: dict[str, Any]) -> dict[str, Any]:
        if call.tool_name in COMMAND_TOOLS:
            found = self.rules.of_command(str(args.get("command", "")))
        elif call.tool_name in PATH_TOOLS:
            found = self.rules.verdict(str(args.get("path", ".")))
        else:
            return args
        if found.verdict == DENY:
            raise SkipToolExecution(ToolDenied(refusal(found.rule)))
        if found.verdict == ASK and not ctx.tool_call_approved:
            raise ApprovalRequired(metadata={"reason": f"The read rule {found.rule} asks."})
        return args


class _Patterns:
    """The patterns of the file tools, with the read rules too: what a walk may show, and what a call may open."""

    def __init__(self, patterns: Any, rules: ReadRules) -> None:
        self.patterns, self.rules = patterns, rules

    def check(self, path: str, **options: bool) -> None:
        self.patterns.check(path, **options)
        found = self.rules.verdict(path)
        if found.verdict == DENY:
            raise PermissionError(refusal(found.rule))

    def readable(self, path: str) -> bool:
        """A walk cannot stop to ask, so it leaves out what a rule asks about too."""
        return self.patterns.readable(path) and self.rules.verdict(path).verdict == ALLOW

    def denied_by(self, path: str) -> str | None:
        return self.patterns.denied_by(path)


def file_tools(rules: ReadRules, *, denied: tuple[str, ...], read_only: bool = False,
               owner: Owner | None = None) -> list[AbstractCapability]:
    """The file tools of an agent, under the rules."""
    files = FileSystem(denied_patterns=denied, read_only=read_only)
    # shortcut: the harness takes only deny globs, with no exceptions; its matcher is swapped, a private attribute
    toolset = files._file_system_toolset()
    toolset._patterns = _Patterns(toolset._patterns, rules)
    owned = [OwnedFiles(rules.root, owner)] if owner and not read_only else []
    return [FileToolsFirst(rules.root), ReadGuard(rules), *owned, files]
