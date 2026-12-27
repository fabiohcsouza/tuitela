"""The folder of the project, as the agents work in it: their commands run in the sandbox of sandbox.py."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities import LocalWorkspace
from pydantic_ai.workspaces import CommandResult, Workspace, WorkspaceBackend, WorkspaceRef, WrapperWorkspace

from .sandbox import without_state


class WithoutState(WrapperWorkspace):
    """Each command runs in a namespace of its own, where the state folder is empty. The rest of the computer is as it
    is. It also keeps a command from reading the environment of the chat, or of another command."""

    def __init__(self, wrapped: Workspace, prefix: tuple[str, ...]) -> None:
        super().__init__(wrapped)
        self.prefix = prefix

    async def run(self, command: Any, *, shell: bool = False, env: Mapping[str, str] | None = None,
                  timeout: float | None = None, cwd: str | None = None) -> CommandResult:
        # `env` goes to bwrap, which hands it on: as arguments, everyone would read it in the list of processes
        argv = ("sh", "-c", command) if shell else tuple(command)
        return await self.wrapped.run((*self.prefix, *argv), env=env, timeout=timeout, cwd=cwd)


@dataclass
class ProjectWorkspace(LocalWorkspace):
    shown: tuple[Path, ...] = ()  # folders of the state folder that commands can read: those of the skills

    def get_workspace(self, ctx: RunContext[Any], *, ref: WorkspaceRef | None) -> WorkspaceBackend | None:
        backend, prefix = super().get_workspace(ctx, ref=ref), without_state(shown=self.shown)
        return WithoutState(Workspace(backend), prefix) if backend is not None and prefix else backend
