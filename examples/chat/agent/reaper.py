"""A process that stops the commands left running when the app is killed with no chance to do it (kill -9).

The app tells it each command through a pipe. However the app ends, the pipe closes, and it stops them."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import subprocess
import sys
from functools import cache
from pathlib import Path

from .background import command_tool, stop_commands
from .shell import CHECK

# Isolated, with only the app's own places to import from: its folder is the project, whose files must not run here.
BOOT = f"import sys; sys.path[:] = sys.argv[1:]; from {__package__}.reaper import main; main()"


@cache
def _reaper() -> subprocess.Popen:
    """Started with the first command, in a session of its own: what ends the app's group does not end it."""
    argv = [sys.executable, "-I", "-c", BOOT, *filter(os.path.isabs, sys.path)]
    return subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,  # noqa: S603
                            stderr=subprocess.DEVNULL, start_new_session=True, text=True)


def guard_command(root: Path, command_id: str):
    """Cmd: have the command stopped if the app dies."""

    async def run() -> None:
        pipe = _reaper().stdin
        with contextlib.suppress(OSError):  # it was killed: the normal exit still stops the command
            pipe.write(json.dumps([str(root), command_id]) + "\n")
            pipe.flush()

    return run


def main() -> None:
    commands = [json.loads(line) for line in sys.stdin]  # ends when the app is gone
    # only what still runs: to stop one that ended signals a process group that may be another's by now
    running = [(Path(root), command_id) for root, command_id in commands
               if asyncio.run(command_tool(Path(root), CHECK, command_id)()).running]
    if running:
        stop_commands(running)
