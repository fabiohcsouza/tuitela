"""The agent: a model of one of your providers + Pydantic AI Harness capabilities.

- LocalWorkspace + FileSystem: read, search and edit files only inside the current folder
- Shell: run commands (rm and the like are blocked by the Shell itself)
- Permissions: asks before writes/commands according to the mode; "don't ask again" lasts for the conversation
- AskUser: the model can ask multiple-choice questions
- CurrentTime and web search (DuckDuckGo), which asks for permission through an 'ask' rule
- SubAgents: hands work to the team in team.py, also in the background, with the same permissions
- RepoContext: follows the project's AGENTS.md or CLAUDE.md; Memory: notes kept between conversations (project.py)
- Planning: a list of steps, shown in the side panel
- Trace: what the agents do, for the debug pane (trace.py)
- Peers: finds the other open conversations and writes to them (mail.py)
"""

from __future__ import annotations

from collections.abc import MutableSet
from functools import partial
from pathlib import Path
from typing import Any

from pydantic_ai import Agent, Tool
from pydantic_ai.capabilities import HandleDeferredToolCalls, LocalWorkspace
from pydantic_ai.common_tools.duckduckgo import duckduckgo_search_tool
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai_harness import AskUser, CurrentTime, FileSystem, Permissions, Planning, RepoContext, Shell
from pydantic_ai_harness.peers import Peers
from pydantic_ai_harness.permissions import PermissionRule, ask_permissions

from .bridge import Bridge
from .config import INSTRUCTIONS, SEARCH_RESULTS
from .mail import Office
from .project import MEMORY_WRITES, memory
from .providers import AUTH_FILE, NO_KEY_NEEDED, Provider, provider_of, split_model
from .team import team
from .trace import Trace

SEARCH_TOOL = "duckduckgo_search"
# the file tools never open the keys, nor what a crash left of a save, even when the project is the home folder
KEYS = (f"**/{AUTH_FILE}*",)


def resolve_model(model: Any, providers: tuple[Provider, ...]) -> Any:
    """A name becomes a model of its provider; a ready Model (e.g. TestModel in tests) passes through."""
    if not isinstance(model, str):
        return model
    of, name = provider_of(model, providers), split_model(model)[1]
    if of is None:
        raise ValueError(f"no provider for {model}")
    key = of.key or NO_KEY_NEEDED
    match of.id:
        case "openrouter":
            return _only_key(OpenRouterModel(name, provider=OpenRouterProvider(api_key=key, app_title="tuitela chat")))
        case "openai":
            return OpenAIChatModel(name, provider=OpenAIProvider(base_url=of.url, api_key=key))
        case "deepseek":
            return _only_key(OpenAIChatModel(name, provider=DeepSeekProvider(base_url=of.url, api_key=key)))
        case "ollama":
            return _only_key(OpenAIChatModel(name, provider=OllamaProvider(base_url=of.url, api_key=key)))
    return _only_key(OpenAIChatModel(name, provider=OpenAICompatibleProvider(of.id, base_url=of.url, api_key=key)))


def _only_key(model: OpenAIChatModel) -> OpenAIChatModel:
    """The client takes OPENAI_ORG_ID and OPENAI_PROJECT_ID from the environment: they are for OpenAI alone."""
    model.client.organization = model.client.project = None
    return model


def search_tool() -> Tool:
    """Web search that never brings the run down: a failed search (no results, rate limit, network)
    goes back to the model as text, so it can try other words or answer without it."""
    inner = duckduckgo_search_tool(max_results=SEARCH_RESULTS)

    async def duckduckgo_search(query: str) -> Any:
        try:
            return await inner.function(query)
        except Exception as e:  # noqa: BLE001 - any failure building the agent is shown to the user
            return f"search failed ({type(e).__name__}: {e}). Try different words, or answer without searching."

    return Tool(duckduckgo_search, name=SEARCH_TOOL, description=inner.description)


def guards(who: str = "", *, bridge: Bridge, mode: str, remembered: MutableSet) -> list:
    """What asks the person before a write or a command. `who`: the sub-agent that asks (empty: the assistant)."""

    def deferred(ctx, requests):
        """Tool calls that need approval: the user answers in a dialog."""
        return ask_permissions(requests, partial(bridge.approve, who=who))

    rules = [PermissionRule("ask", tools=[SEARCH_TOOL], reason="web search")]
    if mode == "read-only":  # a note is read by every later conversation of the project
        rules.append(PermissionRule("ask", tools=MEMORY_WRITES, reason="notes for later conversations"))
    return [Permissions(mode, remembered=remembered, rules=rules),
            HandleDeferredToolCalls(handler=deferred, id="permissions")]


def build_agent(model: Any, bridge: Bridge, *, mode: str, remembered: MutableSet, root: Path, number: int = 1,
                inbox: Any = None) -> Agent:
    """One agent per question: the bridge (queue of requests to the screen) belongs to that run. `number` and
    `inbox` are those of the conversation, for the other agents to write to it."""
    ask_first = partial(guards, bridge=bridge, mode=mode, remembered=remembered)
    return Agent(
        model,
        instructions=INSTRUCTIONS,
        tools=[search_tool()],
        capabilities=[
            LocalWorkspace(root),
            FileSystem(denied_patterns=KEYS),
            Shell(),
            CurrentTime(),
            AskUser(answerer=bridge.answer),
            *ask_first(),
            HandleDeferredToolCalls(handler=bridge.approve_other, id="other_approvals"),
            team(ask_first, partial(Trace, bridge, root), KEYS),
            RepoContext(),
            memory(root),
            Planning(store=bridge.plan),
            Trace(bridge, root),
            Peers(Office(bridge, number, root), inbox=inbox),
        ],
    )
