"""What the other agent may do. It asks before it writes and runs, and the answer follows the mode of the chat; what the
chat cannot read in a request goes to the person, whole."""

from __future__ import annotations

import json
import os
import re
import shlex
from collections.abc import MutableSet
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai.messages import ToolCallPart
from pydantic_ai_harness.permissions import PermissionRequest
from pydantic_ai_harness.permissions._rules import decide
from pydantic_ai_harness.shell import Shell

from ..bridge import ALWAYS, NO, TITLES, YES, Bridge
from ..build import closed
from ..config import Gate
from ..guardrails import Secrets, final_rules, without_secrets
from ..preview import told, writable
from ..reads import ALLOW, ASK, DENY, ReadRules
from .session import listed

EDITS, READS = "edit", "read"  # kinds of a call
# those that are the shell of the system, and not a file of the project with its name
SHELLS = {at + name for at in ("", "/bin/", "/usr/bin/") for name in ("sh", "bash", "zsh", "dash")}
# what the assistant of the chat cannot run at all; two of them are also words of `git init` and `ruff format`
NEVER = frozenset(Shell().denied_commands) - {"init", "format"}
POSIX = os.name == "posix"
ONCE, REJECT = "allow_once", ("reject_once", "reject_always")  # kinds of an answer
CANCELLED = {"outcome": {"outcome": "cancelled"}}


@dataclass
class Call:
    """One use of a tool, as told so far: each message about it has only what is new."""

    id: str
    kind: str = "other"
    title: str = ""
    status: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    content: list[dict[str, Any]] = field(default_factory=list)
    places: list[str] = field(default_factory=list)
    printed: str = ""
    shown: bool = False

    def update(self, new: dict[str, Any]) -> None:
        self.kind, self.title, self.status = (
            str(new.get(name) or old) for name, old in
            (("kind", self.kind), ("title", self.title), ("status", self.status)))
        if isinstance(new.get("rawInput"), dict):
            self.raw = {**self.raw, **new["rawInput"]}
        self.content = listed(new.get("content")) or self.content
        self.places = [str(p["path"]) for p in listed(new.get("locations")) if p.get("path")] or self.places

    @property
    def command(self) -> str:
        """What it runs, without the shell around it; empty when it does not say it in a way the chat knows."""
        found = self.raw.get("command")
        try:
            words = [str(w) for w in found] if isinstance(found, list) else shlex.split(found or "")
        except (ValueError, AttributeError):
            return str(found)
        if len(words) == 3 and words[0] in SHELLS and words[1] in ("-c", "-lc"):
            return words[2]
        return shlex.join(words) if isinstance(found, list) else str(found or "")

    @property
    def runs(self) -> bool:
        """Whatever kind it says it is; the tools that edit have a `command` too, which is not one ("create")."""
        return bool(self.command) and self.kind != EDITS

    @property
    def changes(self) -> list[tuple[str, str | None, str]]:
        """(path, old text, new text); the old one is None for a new file."""
        return [(str(c.get("path")), c.get("oldText"), str(c.get("newText") or "")) for c in self.content
                if c.get("type") == "diff"]

    @property
    def paths(self) -> list[str]:
        return list(dict.fromkeys((*(path for path, *_ in self.changes), *self.places)))

    @property
    def only_reads(self) -> bool:
        """It names files and says nothing else."""
        return bool(self.paths) and not self.changes and all(
            value in self.paths or value is None or isinstance(value, int) for value in self.raw.values())

    @property
    def told(self) -> str:
        """All it says about itself, for the person to judge."""
        return "\n".join(filter(None, (self.title, *self.paths, json.dumps(self.raw, ensure_ascii=False)
                                       if self.raw else "")))


def destroys(command: str) -> bool:
    """Whether it names, anywhere, a program of `NEVER`; quotes and backslashes do not hide one."""
    return not NEVER.isdisjoint(re.findall(r"[\w-]+", re.sub(r"[\\'\"]", "", command)))


@dataclass
class Permits:
    name: str  # of the agent
    bridge: Bridge
    gate: Gate
    root: Path
    remembered: MutableSet[Any]
    secrets: Secrets

    async def answer(self, call: Call, options: Any) -> dict[str, Any]:
        """The answer in the words of the agent. Only ever for this once: what lasts, the chat keeps, by its modes."""
        yes = await self.allows(call)
        kinds = (ONCE,) if yes else REJECT
        found = next((o.get("optionId") for kind in kinds for o in listed(options) if o.get("kind") == kind), None)
        return CANCELLED if found is None else {"outcome": {"outcome": "selected", "optionId": found}}

    async def allows(self, call: Call) -> bool:
        if call.runs:
            return await self.runs(call)
        if call.kind == EDITS and call.paths and not call.command:
            return await self.edits(call)
        if call.kind == READS:
            verdicts = self._verdicts(call)
            if DENY in verdicts:
                return False
            if verdicts == {ALLOW} and call.only_reads and all(self._inside(path) for path in call.paths):
                return True
        return await self.ask("Allow tool?", self._clean(call.told), (YES, NO))

    async def runs(self, call: Call) -> bool:
        command, folder = call.command, str(call.raw.get("cwd") or self.root)
        rules = ReadRules(self.root).of_command(command).verdict
        if rules == DENY:
            return False
        shown, here = self._clean(command), Path(folder).resolve() == self.root.resolve()
        if rules != ALLOW or not here or shown != command or destroys(command):  # not for the mode alone to say
            return await self.ask(TITLES["command"], shown, (YES, NO), "" if here else f"In {folder}.")
        rule = decide(final_rules(), command=command, command_arg="command", args={"command": command}, posix=POSIX)
        known = (self.name, "run", command)
        if known in self.remembered:
            return True
        part = ToolCallPart("run_command", {"command": command}, call.id)
        said = await self.bridge.approve(PermissionRequest(call=part, action="command", subject=command,
                                                           reason=rule.reason if rule else ""),
                                         mode=self.gate.mode, root=self.root, where=f"{self.name}, {self.root}")
        if said.remember:
            self.remembered.add(known)
        return said.approved

    async def edits(self, call: Call) -> bool:
        known, verdicts = {(self.name, EDITS, path) for path in call.paths}, self._verdicts(call)
        if DENY in verdicts:
            return False
        ours = ASK not in verdicts and all(self._writable(path) for path in call.paths)
        if ours and (self.gate.mode != "read-only" or known <= set(self.remembered)):
            return True
        options = (YES, ALWAYS, NO) if ours else (YES, NO)
        why = "" if ours else "It is outside the project or protected, or a read rule asks."
        answer = await self.bridge._ask(
            kind="permission", title=TITLES["write"], subject=", ".join(call.paths), options=options,
            reason=f"From {self.name}. {why}".strip(),
            preview=told((path, old and self._clean(old), self._clean(new)) for path, old, new in call.changes))
        if answer == ALWAYS:
            self.remembered |= known
        return answer in (YES, ALWAYS)

    async def ask(self, title: str, subject: str, options: tuple[str, ...], why: str = "") -> bool:
        return await self.bridge._ask(kind="permission", title=title, subject=subject, options=options,
                                      reason=f"From {self.name}. {why}".strip()) == YES

    def _verdicts(self, call: Call) -> set[str]:
        return {ReadRules(self.root).verdict(path).verdict for path in call.paths}

    def _inside(self, path: str) -> bool:
        return (self.root / path).resolve().is_relative_to(self.root.resolve())

    def _writable(self, path: str) -> bool:
        try:
            writable(path, self.root, closed(self.root))
        except (ValueError, OSError):  # PermissionError among them
            return False
        return True

    def _clean(self, text: str) -> str:
        return without_secrets(text, self.secrets)
