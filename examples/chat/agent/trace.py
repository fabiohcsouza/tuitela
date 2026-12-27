"""A record of what the agents do: for the debug pane, each request to the model, its answer, each tool and how long
each one took; for the list of changes, what each write changed. It goes on the assistant and on every sub-agent."""

from __future__ import annotations

import asyncio
import difflib
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import ApprovalRequired, CallDeferred, ModelRetry
from pydantic_ai.messages import ModelResponse

from .basic import is_basic
from .bridge import Bridge, Changed, Traced
from .config import ANSWERS, SETUP, TOOLS, YOU
from .env import secrets_of
from .guardrails import without_secrets
from .preview import COMPARED_BYTES, digest
from .prices import counted_tokens
from .providers import error_text
from .worked import Before, shown_name

DETAIL_CHARS = 8_000  # kept of each step: a conversation keeps hundreds of them
FILE_WRITES = ("write_file", "edit_file")
WAITED = ("run_command", "run_with_secrets")  # one left running has no end to compare with
KINDS = {"system-prompt": SETUP, "user-prompt": YOU, "text": ANSWERS, "thinking": ANSWERS}  # any other is of a tool
MAX_COMPARED = 2 * COMPARED_BYTES  # of all the files of one command, before and after: the answer waits for the diffs
TOO_LARGE = "too large, or a secret, to show what changed"
MOVED_ON = ("Not written: the file changed after the person saw what this call would change. Read it again and make "
            "the call again, for them to see the new diff.")


def cut(text: str) -> str:
    left = len(text) - DETAIL_CHARS
    return f"{text[:DETAIL_CHARS]}\n… {left:,} more characters" if left > 0 else text


def part_text(part: Any) -> str:
    """One part of a message: its kind, the tool it names, and what it holds."""
    name = getattr(part, "tool_name", "")
    held = part.args_as_json_str() if hasattr(part, "args_as_json_str") else getattr(part, "content", "")
    return f"[{part.part_kind}{f' {name}' if name else ''}]\n{held}"


def sent_text(ctx: RunContext[Any], request: Any) -> str:
    """What this request adds. The first of a turn also shows the instructions and the names of the tools."""
    lines = []
    if ctx.run_step <= 1:
        params = request.model_request_parameters
        lines.append("[tools]\n" + ", ".join(t.name for t in params.function_tools))
        lines += [f"[instructions]\n{part.content}" for part in params.instruction_parts or ()]
    lines += [part_text(part) for part in request.messages[-1].parts]
    return cut("\n\n".join(lines))


def shares_of(request: Any) -> tuple[tuple[str, int], ...]:
    """What the context is made of: (kind, characters). Tokens of each kind, nobody tells."""
    params = request.model_request_parameters
    about_tools = sum(len(t.description or "") + len(str(t.parameters_json_schema)) for t in params.function_tools)
    sizes = Counter({SETUP: about_tools + sum(len(part.content) for part in params.instruction_parts or ())})
    for part in (part for message in request.messages for part in message.parts):
        sizes[KINDS.get(part.part_kind, TOOLS)] += len(part_text(part))
    return tuple((kind, sizes[kind]) for kind in (SETUP, YOU, ANSWERS, TOOLS) if sizes[kind])


def content_of(path: Path) -> str | None:
    """The text of a file, empty when there is none yet; None for one too large to compare."""
    try:
        if path.stat().st_size > COMPARED_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def hunks(old: str | None, new: str | None) -> str:
    """What changed, without the lines that name the file: every line left starts with its sign."""
    if old is None or new is None:
        return TOO_LARGE
    before, after = (text.removesuffix("\n").split("\n") if text else [] for text in (old, new))
    lines = difflib.unified_diff(before, after, lineterm="")
    return "\n".join(list(lines)[2:])


@dataclass
class Trace(AbstractCapability[Any]):
    bridge: Bridge
    root: Path
    who: str = ""  # the sub-agent; empty for the assistant
    full: bool = False  # name a changed file with its whole path: the chat is not in the folder

    def note(self, kind: str, title: str, detail: str = "", *, since: float | None = None, context: int = 0,
             wrote: int = 0, shares: tuple[tuple[str, int], ...] = ()) -> None:
        seconds = 0.0 if since is None else time.monotonic() - since
        self.bridge.note(Traced(self.bridge.run, kind, title, detail, seconds, self.who, context, wrote,
                                shares))

    async def wrap_model_request(self, ctx: RunContext[Any], *, request_context: Any, handler: Any) -> ModelResponse:
        tools = len(request_context.model_request_parameters.function_tools)
        self.note("request", f"messages {len(request_context.messages)} · tools {tools}",
                  sent_text(ctx, request_context))
        since = time.monotonic()
        response = await handler(request_context)  # an error reaches the pane by `Failed` or `TaskEnded`
        usage = response.usage
        self.bridge.count(ctx.model, counted_tokens(usage))
        used, wrote = usage.input_tokens or 0, usage.output_tokens or 0
        self.note("answer", f"{used:,} tokens in, {wrote:,} out", cut("\n\n".join(map(part_text, response.parts))),
                  since=since, context=used + wrote, wrote=wrote, shares=() if self.who else shares_of(request_context))
        return response

    async def on_run_error(self, ctx: RunContext[Any], *, error: BaseException) -> Any:
        """Some services repeat the key they refused, and the harness logs the error of a sub-agent and gives it to the
        assistant as a result: `from None`, or the log would have the first error too."""
        safe = error_text(error, ctx.model)
        if safe == f"{type(error).__name__}: {error}":
            raise error
        raise RuntimeError(safe) from None

    async def wrap_tool_execute(self, ctx: RunContext[Any], *, call: Any, tool_def: Any, args: Any,
                                handler: Any) -> Any:
        since = time.monotonic()
        given = call.args_as_json_str()
        try:
            # with `project`, the agent of the call tells (hands.py)
            result = await (handler(args) if "project" in args else self.told(call, args, handler))
        except (ApprovalRequired, CallDeferred):  # it did not run: it waits for you, and comes here again
            raise
        except ModelRetry as e:
            self.note("retry", call.tool_name, cut(f"{given}\n\n{e}"), since=since)
            raise
        except Exception as e:
            self.note("error", call.tool_name, cut(f"{given}\n\n{type(e).__name__}: {e}"), since=since)
            raise
        self.note("tool", call.tool_name, cut(f"{given}\n\n{getattr(result, 'return_value', result)}"), since=since)
        return result

    async def told(self, call: Any, args: Any, handler: Any) -> Any:
        """Run a call, and tell which files it changed."""
        if call.tool_name in FILE_WRITES:
            return await self.write(call, args, handler)
        if call.tool_name in WAITED:
            return await self.command(str(args.get("command", "")), args, handler)
        return await handler(args)

    async def command(self, command: str, args: Any, handler: Any) -> Any:
        if await asyncio.to_thread(is_basic, command, self.root):
            return await handler(args)
        try:
            before = await asyncio.to_thread(Before, self.root.resolve())
        except OSError:  # not a repository, or git is not here
            return await handler(args)
        except ValueError as e:
            self.note("files", str(e))
            return await handler(args)
        since = time.monotonic()
        try:
            return await handler(args)
        finally:  # one that failed can have changed files too
            for step in await asyncio.to_thread(self.changed_since, before, since):
                self.bridge.note(step)

    def changed_since(self, before: Before, since: float) -> list[Changed | Traced]:
        """What to tell. Not again what another call told meanwhile, which ran beside this one."""
        run, found, compared = self.bridge.run, [], 0
        try:
            changes, more = before.changes()
            secrets = secrets_of()
            for name, old, new in changes:
                path = before.root / name
                when, text = self.bridge.told.get(path, (0.0, None))
                if old == new or (when >= since and text == new.text):  # the same text: only its mode changed
                    continue
                self.bridge.told[path] = (time.monotonic(), new.text)
                shown = shown_name(path.as_posix() if self.full else name)
                compared += len(old.text or "") + len(new.text or "")
                diff = without_secrets(hunks(old.text, new.text), secrets) if compared <= MAX_COMPARED else TOO_LARGE
                found.append(Changed(run, shown, diff, made=not old.there))
        except (OSError, ValueError) as e:
            return [*found, Traced(run, "files", str(e), who=self.who)]
        return [*found, *([Traced(run, "files", f"{more} more files changed", who=self.who)] if more else [])]

    async def write(self, call: Any, args: Any, handler: Any) -> Any:
        """Run a call that writes a file, and tell what it changed. The harness has its own diff, cut at 8 KB."""
        seen = self.bridge.shown.pop(call.tool_call_id, None)
        if seen is not None and await asyncio.to_thread(digest, Path(seen.path)) != seen.base:
            return MOVED_ON
        root = self.root.resolve()
        try:
            path = (root / str(args.get("path", ""))).resolve()
            name = path.relative_to(root).as_posix()
            name = path.as_posix() if self.full else name
        except ValueError:  # outside the project, or not a path at all: the tool refuses it
            return await handler(args)
        before, existed = await asyncio.to_thread(content_of, path), path.exists()
        result = await handler(args)
        after = await asyncio.to_thread(content_of, path)
        if before != after or after is None or path.exists() != existed:
            self.bridge.told[path] = (time.monotonic(), after)
            diff = await asyncio.to_thread(hunks, before, after)
            self.bridge.note(Changed(self.bridge.run, name, diff, made=not existed))
        return result


class Written(Trace):
    """For the one call of Home in a project (hands.py): what it wrote, and nothing of a model that is not one."""

    async def wrap_model_request(self, ctx: RunContext[Any], *, request_context: Any, handler: Any) -> ModelResponse:
        return await handler(request_context)

    async def wrap_tool_execute(self, ctx: RunContext[Any], *, call: Any, tool_def: Any, args: Any,
                                handler: Any) -> Any:
        return await self.told(call, args, handler)
