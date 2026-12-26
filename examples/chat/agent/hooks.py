"""Your hooks: Python files that run around what the agents do, for every project and for one. They are in the chat's
state folder and only you write them: a repository cannot bring its own, and the file tools of the agent do not open
them."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

from pydantic_ai.capabilities import Hooks

from .library import own_path, own_text

HOOKS_FILE = "hooks.py"
TEMPLATE = '''# Your hooks, for {where}.
#
# `hooks` is the Hooks of Pydantic AI. They run for the assistant and its
# sub-agents, from the next message on. What you print shows in the debug
# pane (f8). A file with an error stops the turn: a hook that forbids
# something is never skipped in silence.
#
# Take the # off an example to try it.

from pydantic_ai import ModelRetry

# Before a tool runs. ModelRetry stops it, and tells the agent why:
#
# @hooks.on.before_tool_execute(tools=["run_command", "start_command", "run_with_secrets"])
# async def no_push(ctx, *, call, tool_def, args):
#     if "git push" in args["command"]:
#         raise ModelRetry("I push the commits myself")
#     return args

# After a tool ran. What it returns is what the agent reads:
#
# @hooks.on.after_tool_execute(tools=["write_file", "edit_file"])
# async def wrote(ctx, *, call, tool_def, args, result):
#     print("wrote", args["path"])
#     return result

# There are more: before_run, after_run, before_model_request,
# after_model_request, tool_execute_error...
'''


class HookError(Exception):
    """A file of hooks that does not load."""


def printed(*values: object, sep: str = " ", say: Callable[[str], None], **_: object) -> None:
    """The `print` of the hooks: a real one would write over the screen."""
    say(sep.join(map(str, values)))


def load_hooks(root: Path, say: Callable[[str], None], *, general: bool = True) -> list[Hooks]:
    """The hooks of every project, then those of this one, read again each turn. `say` gets what they print.
    Without `general`, only those of this one: the caller runs the others."""
    projects = (None, root) if general else (root,)
    found = [_load(own_path(project, HOOKS_FILE), say) for project in projects]
    return [hooks for hooks in found if hooks is not None]


def _load(path: Path, say: Callable[[str], None]) -> Hooks | None:
    hooks: Hooks = Hooks()
    names = {"__name__": path.stem, "__file__": str(path), "hooks": hooks, "print": partial(printed, say=say)}
    try:
        if (text := own_text(path)) is None:
            return None
        exec(compile(text, str(path), "exec"), names)  # noqa: S102  # nosec B102 - your own
    except Exception as e:
        raise HookError(f"{path.name} does not load (alt+h opens it): {type(e).__name__}: {e}") from e
    return hooks
