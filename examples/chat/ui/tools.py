"""The tools a conversation can go without: the web search and the MCP servers that are on for its project."""

from __future__ import annotations

from ..agent.servers import Server, servers
from .state import Chat


def switch_tool(m: Chat, *, name: str) -> Chat:
    off = tuple(t for t in m.off if t != name)
    return m.set(off=(*m.off, name) if off == m.off else off)


def known_servers() -> tuple[Server, ...]:
    """Empty when they cannot be read: the settings (alt+s) say why."""
    try:
        return servers()
    except (OSError, ValueError):
        return ()


def on_here(m: Chat) -> tuple[Server, ...]:
    """The servers that are on for the project of the conversation."""
    return () if m.home else tuple(s for s in m.servers if str(m.base) in s.projects)
