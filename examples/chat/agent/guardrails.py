"""What holds in every permission mode: keys do not reach the model, a masked key is not written over the real one, what
cannot be undone asks first, and an agent that goes round in circles is told so."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from pydantic_ai.messages import ToolReturn
from pydantic_ai_harness import DetectLoops
from pydantic_ai_harness.guardrails import GuardrailResult, ToolCallInfo, ToolGuardrail, ToolResultInfo
from pydantic_ai_harness.guardrails.detectors import for_tool_result_text, redact_secrets
from pydantic_ai_harness.permissions import DEFAULT_ASK_COMMANDS, PermissionRequest, PermissionRule

from .basic import is_basic
from .config import ASKS_COMMANDS

# Other people see it, or it cannot be brought back. The Shell itself refuses rm, dd and the like.
# shortcut: this reads the text of the command, so a script can hide one; run the agent in a container to stop that
PUBLISHERS = ("uv", "npm", "pnpm", "yarn", "bun", "deno", "cargo", "poetry", "hatch", "flit", "pdm")
IRREVERSIBLE = ("git push", "git clean", "git reset --hard", "sudo", "gem push", "docker push", "podman push",
                "twine upload", *(f"{program} publish" for program in PUBLISHERS))
CANNOT_UNDO = "It may lose work for good, or other people will see it."
MAX_COMMAND = 60_000  # characters: the rules do not read a longer one, and ask
MASK = re.compile(r"\[(?:redacted:[a-z_]+|REDACTED:[\w.-]+)\]")  # of a key found in a text, and of a secret (alt+v)
WRITTEN = {"write_file": "content", "edit_file": "new_text", "run_command": "command", "start_command": "command",
           "run_with_secrets": "command"}  # the tools that can write, and the argument with the text
SHORT_LINE = 8  # characters: a shorter line of a secret is in too many other texts to be masked alone
Secrets = tuple[tuple[str, str], ...]  # (name, value): two can have the same name
KEPT_KEY = ("this text has a masked key ({mask}): the real one is in the file and would be lost. "
            "Edit only the other lines.")


def masked(text: str) -> str:
    """The text without the keys it holds, by their known shapes (OpenAI, GitHub, AWS, a private key...)."""
    found = redact_secrets(text)
    return str(found.replacement) if found.action == "replace" else text


def without_secrets(text: str, secrets: Secrets, *, cut: bool = False) -> str:
    """The text without the secrets and without what has the shape of a key. `cut`: also when only the first half of
    one shows, as in a narrow terminal. Elsewhere that half can be common text, as the start of an address."""
    for name, value in sorted(secrets, key=longest, reverse=True):
        for part in (value, *(line for line in value.splitlines() if len(line) >= SHORT_LINE)):
            text = without(text, part, f"[REDACTED:{name}]", cut=cut)
    return masked(text)


def without(text: str, secret: str, instead: str, *, cut: bool) -> str:
    """The text without `secret`, also when a program broke it in lines or, with `cut`, shows only the start of it."""
    whole = "".join(secret.split())
    if not whole:
        return text
    start = whole[:max(SHORT_LINE, len(whole) // 2)] if cut else whole
    parts, at = [], 0
    for found in re.finditer(r"\s*".join(map(re.escape, start)), text):
        if found.start() >= at:
            parts += [text[at:found.start()], instead]
            at = goes_on(text, found.end(), whole[len(start):])
    return "".join((*parts, text[at:]))


def goes_on(text: str, at: int, rest: str) -> int:
    """Where `rest`, or as much of it as is there, ends in the text."""
    for ch in rest:
        found = re.compile(r"\s*" + re.escape(ch)).match(text, at)
        if found is None:
            break
        at = found.end()
    return at


def each_text(value: Any, clean: Callable[[str], str]) -> Any:
    """A structured value with each of its texts cleaned."""
    match value:
        case str():
            return clean(value)
        case dict():
            return {each_text(k, clean): each_text(v, clean) for k, v in value.items()}
        case list():
            return [each_text(v, clean) for v in value]
        case tuple() if type(value) is tuple:
            return tuple(each_text(v, clean) for v in value)
        case ToolReturn():
            return replace(value, return_value=each_text(value.return_value, clean),
                           content=each_text(value.content, clean))
    return value


def longest(item: tuple[str, str]) -> int:
    """A secret can be part of another."""
    return len(item[1])


def no_mask_written(call: ToolCallInfo) -> GuardrailResult:
    """An agent reads a key masked; writing back what it read would erase the key."""
    new = MASK.search(str(call.args.get(WRITTEN.get(call.name, ""), "")))
    if new is None or new[0] in str(call.args.get("old_text", "")):  # the file itself says so, as a test can
        return GuardrailResult.allow()
    return GuardrailResult.retry(KEPT_KEY.format(mask=new[0]))


def final_rules() -> list[PermissionRule]:
    """They ask in every mode, `full` too."""
    return [PermissionRule("ask", command=words, reason=CANNOT_UNDO) for words in IRREVERSIBLE]


def is_final(request: PermissionRequest) -> bool:
    """Whether it asks every time. So does what is too long for the rules to read."""
    return request.reason == CANNOT_UNDO or (request.action == "command" and len(request.subject) > MAX_COMMAND)


def needless(request: PermissionRequest, mode: str, root: Path) -> bool:
    """What only reads inside the project does not ask, as reading a file does not (`agent/basic.py`). With rules for
    commands, the harness also asks about any command with a `$`, where the shell could put one of them. Outside
    `read-only` that would be most of them: only what the mode itself asks about does."""
    if request.action != "command" or is_final(request):
        return False
    if is_basic(request.subject, root):
        return True
    if mode in ASKS_COMMANDS:
        return False
    listed = mode == "auto" and any(re.search(pattern, request.subject) for pattern in DEFAULT_ASK_COMMANDS)
    return not listed and "\\\n" not in request.subject  # a word cut in two lines: the harness only sees the halves


def guardrails(secrets: Secrets) -> list:
    """For the assistant and for every sub-agent. `secrets`: yours, masked by their value in what any tool gives."""

    def hide(text: str) -> GuardrailResult:
        hidden = without_secrets(text, secrets)
        return GuardrailResult.allow() if hidden == text else GuardrailResult.replace(hidden)

    in_text = for_tool_result_text(hide, on_other="allow")

    def hide_all(info: ToolResultInfo) -> Any:
        """The harness reads only texts; a dict or a list (an MCP server, an answer of yours) has them inside."""
        result = info.result
        if isinstance(result.return_value if isinstance(result, ToolReturn) else result, str):
            return in_text(info)
        hidden = each_text(result, partial(without_secrets, secrets=secrets))
        return GuardrailResult.allow() if hidden == result else GuardrailResult.replace(hidden)

    return [ToolGuardrail(guard=no_mask_written, result_guard=hide_all),
            DetectLoops()]
