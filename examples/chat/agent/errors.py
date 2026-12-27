"""A tool that fails tells the model why, and the turn goes on. It ends only when the same call keeps failing the same
way. A refusal of yours is not a failure: it does not come through here."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import (
    ApprovalRequired,
    CallDeferred,
    ModelRetry,
    RunCancelled,
    SkipToolExecution,
    ToolFailed,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
    UserError,
)
from pydantic_ai.toolsets import ToolsetTool, WrapperToolset

from .guardrails import masked

SAME_FAILURES = 5  # of one call with one error, before the turn ends
TOOL_RETRIES = 5  # of arguments a tool cannot read, in a row, which the harness counts by itself
SHOWN = 2000  # characters of an error
ADVICE = "Fix the cause or try another way: the same failure again and again ends the turn."
NO_PARENT = "does not exist. Create the parent directory first."
_PASS_THROUGH = (ApprovalRequired, CallDeferred, SkipToolExecution, RunCancelled, UsageLimitExceeded, UserError)


@dataclass
class _Forgiving(WrapperToolset[Any]):
    failed: Counter = field(default_factory=Counter)  # of the capability: the toolset is made again and again

    async def call_tool(self, name: str, tool_args: dict[str, Any], ctx: RunContext[Any],
                        tool: ToolsetTool[Any]) -> Any:
        try:
            return await self._call(name, tool_args, ctx, tool)
        except _PASS_THROUGH:
            raise
        except (ModelRetry, ToolFailed) as e:
            why, cause = e.message, e
        except Exception as e:  # noqa: BLE001 - whatever a tool raises goes to the model, not to the screen
            why, cause = f"{type(e).__name__}: {e}", e
        why = masked(why)[:SHOWN]
        key = (ctx.run_id, name, json.dumps(tool_args, sort_keys=True, default=str), why)
        self.failed[key] += 1
        if self.failed[key] >= SAME_FAILURES:
            raise UnexpectedModelBehavior(f"{name} failed the same way {SAME_FAILURES} times: {why}") from cause
        raise ToolFailed(f"{why}\n{ADVICE}") from cause

    async def _call(self, name: str, tool_args: dict[str, Any], ctx: RunContext[Any], tool: ToolsetTool[Any]) -> Any:
        """`write_file` makes the folder it misses. The file tools say it is missing only after they checked the path,
        and the folder is made by their own tool, which checks it too."""
        try:
            return await super().call_tool(name, tool_args, ctx, tool)
        except ModelRetry as e:
            if name != "write_file" or NO_PARENT not in e.message:
                raise
            make = (await self.wrapped.get_tools(ctx)).get("create_directory")
            if make is None:
                raise
        parent = str(PurePosixPath(tool_args["path"]).parent)
        await super().call_tool("create_directory", {"path": parent}, ctx, make)
        return await super().call_tool(name, tool_args, ctx, tool)


@dataclass
class ForgivingTools(AbstractCapability[Any]):
    """On the assistant and every sub-agent, for all their tools, those of MCP servers too."""

    failed: Counter = field(default_factory=Counter)

    async def for_run(self, ctx: RunContext[Any]) -> ForgivingTools:
        return ForgivingTools()

    def get_wrapper_toolset(self, toolset: Any) -> Any:
        return _Forgiving(toolset, self.failed)
