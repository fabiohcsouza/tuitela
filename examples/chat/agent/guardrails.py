"""What holds in every permission mode: keys do not reach the model, a masked key is not written over the real one, what
cannot be undone asks first, and an agent that goes round in circles is told so."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic_ai_harness import DetectLoops
from pydantic_ai_harness.guardrails import GuardrailResult, ToolCallInfo, ToolGuardrail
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
MASK = re.compile(r"\[(?:redacted:[a-z_]+|REDACTED:\w+)\]")  # of a key found in a text, and of a secret (alt+v)
WRITTEN = {"write_file": "content", "edit_file": "new_text", "run_command": "command", "start_command": "command",
           "run_with_secrets": "command"}  # the tools that can write, and the argument with the text
KEPT_KEY = ("this text has a masked key ({mask}): the real one is in the file and would be lost. "
            "Edit only the other lines.")


def masked(text: str) -> str:
    """The text without the keys it holds, by their known shapes (OpenAI, GitHub, AWS, a private key...)."""
    found = redact_secrets(text)
    return str(found.replacement) if found.action == "replace" else text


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


def guardrails() -> list:
    """For the assistant and for every sub-agent."""
    return [ToolGuardrail(guard=no_mask_written, result_guard=for_tool_result_text(redact_secrets, on_other="allow")),
            DetectLoops()]
