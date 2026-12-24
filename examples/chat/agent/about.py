"""The tool that looks up the chat itself. What it says comes from the screen (ui/manual.py); it only reads."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from pydantic_ai import Tool


def help_tool(manual: Callable[[str], str]) -> Tool:
    async def app_help(topic: str = "") -> str:
        """How this chat app works, and its version, permission mode, model and settings now.

        Args:
            topic: shortcuts, commands, settings, permissions, files or guide; or English words to search all of them,
                such as "hooks" or "MCP server". Empty: the state now and the topics.
        """
        return await asyncio.to_thread(manual, topic)  # it reads a few files

    return Tool(app_help)
