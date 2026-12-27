"""The agent: a model of one of your providers + Pydantic AI Harness capabilities.

- ProjectWorkspace + FileSystem: read, search and edit files only inside the current folder
- Shell: run commands (rm and the like are blocked by the Shell itself); one that needs a secret has its own tool
- Permissions: asks before writes/commands according to the mode; "don't ask again" lasts for the conversation
- AskUser: the model can ask multiple-choice questions
- CurrentTime and web search (DuckDuckGo), which asks for permission through an 'ask' rule
- SubAgents: hands work to the team in team.py and waits for it, with the same permissions
- jobs.py: starts background tasks, whose reports come later
- RepoContext: follows the project's AGENTS.md or CLAUDE.md; Memory: notes kept between conversations (notes.py)
- reads.py: what the agents may not read, by your rules, in every mode
- guardrails.py: what holds in every mode, such as keys that never reach the model
- servers.py: the tools of your MCP servers, for the assistant alone
- lasting.py: old turns become a summary when the window fills, and the agent can search all of them
- goals.py: what it needs to go on alone, through a list of goals
- terminal.py: reads your terminal, where only you type
- board.py: shows what is better seen than read, made of components of tuitela
- document.py: writes a whole text for you to read and save; it is not a file until you do
- Planning: a list of steps, shown in the side panel
- Trace: what the agents do, for the debug pane (trace.py)
- home.py: the chat that is always there hands out tasks, to chats and to the background
- hands.py: its files and commands, each call in the project it names, under the guards of that project
- Peers: finds the other open conversations and writes to them (mail.py)
"""

from __future__ import annotations

import json
from collections.abc import Callable, MutableSet, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from pydantic_ai import Agent, Tool
from pydantic_ai.capabilities import HandleDeferredToolCalls
from pydantic_ai.common_tools.duckduckgo import duckduckgo_search_tool
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.profiles.anthropic import AnthropicModelProfile
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai_harness import (
    AskUser,
    CurrentTime,
    Permissions,
    RepoContext,
)
from pydantic_ai_harness.peers import Peers
from pydantic_ai_harness.permissions import PermissionRule, ask_permissions

from .about import help_tool
from .acp.session import Chosen
from .board import show_tool
from .bridge import FOR_EVERY_PROJECT, Bridge, Traced
from .config import (
    ABOUT_APP,
    ASKS_COMMANDS,
    COMMANDS,
    DATA,
    DEFAULT_LIMITS,
    FILE_WRITES,
    MEMORY,
    SEARCH_RESULTS,
    TERMINAL,
    VERIFIED,
    WEB,
    Gate,
    TaskLimits,
)
from .copied import Lends
from .counted import Counted
from .crew import NO_CHOICE, Crew
from .document import document_tool
from .env import env_text, in_effect, secrets_of, variables
from .errors import TOOL_RETRIES, ForgivingTools
from .goals import Purse, Work, finish_tool
from .grants import allowed_commands
from .guardrails import final_rules, guardrails
from .hands import Hands
from .home import archive_tool, menu_text, projects_text, rename_tool, start_tool, tasks_tool, waits_on_chats
from .hooks import load_hooks
from .jobs import AsksReads, home_job_tools, job_tools
from .lasting import ABOUT_THE_PAST, past_tool, shortening
from .library import OWN
from .limits import Ceiling, Stretch
from .loop import loop_tool
from .mail import Office
from .mcp import server_tools
from .notebook import memories
from .notes import GENERAL_WRITES, MEMORY_WRITES
from .nudge import NumberedPlanStore, PlanReminders, planning
from .owned import Owner
from .project import own_inside, own_instructions
from .prompts import SIDE_CHAT, in_mode, said
from .providers import ANTHROPIC_API, NO_KEY_NEEDED, PRESETS, Provider, provider_of, split_model
from .reads import ReadRules, file_tools
from .roster import ASSISTANT, HOME_CHAT, SIDE, SIDE_FIXED, Member, main_text, roster
from .shell import RUN, secret_tools, shell
from .skills import Known, skills_for
from .team import members, team
from .terminal import TOLD, terminal_tool
from .trace import Trace, Written
from .vault import AUTH_FILE
from .workspace import ProjectWorkspace

SEARCH_TOOL = "duckduckgo_search"
# shortcut: pydantic-ai 2.71 does not know that these cannot stop thinking and refuse the thoughts of a history that
# changed; remove when the chat moves to pydantic-ai 2.84, which knows (it needs pydantic-ai-harness 1.0)
ALWAYS_THINK = ("claude-opus-5-6", "claude-sonnet-5-6")
# what the file tools never open, even when the project is the home folder: the keys, with what a crash left of a save,
# your hooks and instructions, which only you write, and the logs of the commands, which nobody masks
CLOSED = (f"**/{AUTH_FILE}*", f"**/{OWN}/**", "**/.pydantic-ai-harness/**")


def closed(root: Path) -> tuple[str, ...]:
    """Patterns of the files no agent opens, in any case: `AUTH.JSON` is the same file on macOS and Windows."""
    return tuple("".join(f"[{c.lower()}{c.upper()}]" if c.isascii() and c.isalpha() else c for c in pattern)
                 for pattern in CLOSED) + own_inside(root)


def resolve_model(model: Any, providers: tuple[Provider, ...]) -> Any:
    """A name becomes a model of its provider; a ready Model (e.g. TestModel in tests) passes through."""
    if not isinstance(model, str):
        return model
    of, name = provider_of(model, providers), split_model(model)[1]
    if of is None:
        raise ValueError(f"no provider for {model}")
    if of.is_agent:
        return Chosen(of, name)
    key = of.key or NO_KEY_NEEDED
    if of.api == ANTHROPIC_API:
        return _anthropic(name, of, key)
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


def _anthropic(name: str, of: Provider, key: str) -> AnthropicModel:
    """Anthropic itself also keeps the start of a conversation in its cache, which makes each turn cost less; another
    service may refuse that field, and does not get the headers of ANTHROPIC_CUSTOM_HEADERS, which can hold a key."""
    profile = AnthropicModelProfile(thinking_always_enabled=True, anthropic_binds_thinking_blocks=True)
    own = of.url == PRESETS["anthropic"].url
    model = AnthropicModel(name, provider=AnthropicProvider(base_url=of.base, api_key=key),
                           profile=profile if name in ALWAYS_THINK else None,
                           settings=ModelSettings(cache=True) if own else None)
    if not own:
        model.client._custom_headers = {}  # the client has no other way to leave them out
    return model


def _only_key(model: OpenAIChatModel) -> OpenAIChatModel:
    """The client takes OPENAI_ORG_ID and OPENAI_PROJECT_ID from the environment: they are for OpenAI alone."""
    model.client.organization = model.client.project = None
    return model


def search_tool() -> Tool:
    """Web search that never brings the run down: a failed search (no results, rate limit, network)
    goes back to the model as text, so it can try other words or answer without it."""
    inner = duckduckgo_search_tool(max_results=SEARCH_RESULTS)

    async def duckduckgo_search(query: str) -> str:
        try:  # as text: the guardrails look for keys in it
            return json.dumps(await inner.function(query), ensure_ascii=False)
        except Exception as e:  # noqa: BLE001 - any failure building the agent is shown to the user
            return f"search failed ({type(e).__name__}: {e}). Try different words, or answer without searching."

    return Tool(duckduckgo_search, name=SEARCH_TOOL, description=inner.description)


def guards(who: str = "", *, bridge: Bridge, mode: str | Gate, remembered: MutableSet, root: Path,
           allowed: tuple[str, ...] | None = None, where: str = "", chats: tuple[str, ...] | None = None) -> list:
    """What asks the person before a write or a command. `who`: the sub-agent that asks (empty: the assistant).
    `allowed`, `where` and `chats`: for Home, what you allowed in the project of the call, its folder for the dialog
    and, in a turn another chat started, who wrote (`Bridge.approve`)."""

    gate = mode if isinstance(mode, Gate) else Gate(mode)

    def writes(ctx, tool) -> bool:
        return gate.mode == "edit" and tool.name in FILE_WRITES

    def notes(ctx, tool) -> bool:  # a note is read by every later conversation of the project
        return gate.mode in ASKS_COMMANDS and tool.name in MEMORY_WRITES

    def now(ctx):
        return "read-only" if gate.mode == "edit" else gate.mode  # what the harness knows

    def deferred(ctx, requests):
        """Tool calls that need approval: the user answers in a dialog."""
        ask = partial(bridge.approve, mode=gate.mode, root=root, who=who, closed=closed(root), allowed=allowed,
                      where=where, chats=chats)
        return ask_permissions(requests, ask)

    rules = [PermissionRule("ask", tools=[SEARCH_TOOL], reason="web search"),
             PermissionRule("ask", tools=GENERAL_WRITES, reason=FOR_EVERY_PROJECT), *final_rules()]
    rules += [PermissionRule("ask", tools=notes, reason="notes for later conversations"),
              PermissionRule("allow", tools=writes)]
    return [Permissions(mode=now, remembered=remembered, rules=rules),
            HandleDeferredToolCalls(handler=deferred, id="permissions")]


def hook_said(bridge: Bridge, text: str) -> None:
    bridge.note(Traced(bridge.run, "hook", text.partition("\n")[0], text))


def watch(bridge: Bridge, root: Path, more: list, who: str, *, far: bool = False) -> list:
    """What goes on a sub-agent as on the assistant: the record of what it does, the guardrails and `more`, your hooks
    and the limit of money. `far`: the conversation is in another folder."""
    store = NumberedPlanStore()  # its own list, one for the agent built here
    spent = [one for one in more if isinstance(one, Ceiling | Purse)]
    return [*more, *guardrails(secrets_of()), ForgivingTools(), planning(store, sub=True),
            PlanReminders(store, spent=spent), Trace(bridge, root, who, full=far)]


def told(mine: list[str], about_env: str, skills: Known, gate: Gate | None, commands: bool) -> list:
    """What a sub-agent is told besides its own part: your instructions and skills, the variables when it runs
    commands, and your text of the mode of `gate`."""
    more = (COMMANDS, skills.for_commands, about_env) if commands else (skills.told,)
    mode = [] if gate is None else [partial(in_mode, gate)]
    return [*(text for text in (DATA, VERIFIED, *mine, *more) if text), *mode]


def staff(ask_first: Callable[[str], list], more: list, bridge: Bridge, root: Path, crew: Crew, skills: Known,
          who: Sequence[Member], gate: Gate | None, *, far: bool = False,
          owner: Owner | None = None) -> list[Agent]:
    """The sub-agents, `who` they are. `more`: the capabilities that go on them as on the assistant. `gate`: the mode
    of the turn, for your text of it; None for the side chat, which only reads."""
    known = in_effect(variables(root))
    instructed = partial(told, own_instructions(root), env_text(known), skills, gate)
    files = partial(file_tools, ReadRules(root), denied=closed(root), owner=owner)
    return members(ask_first, partial(watch, bridge, root, [*more, *skills.ability], far=far), instructed,
                   partial(shell, known), partial(secret_tools, known, bridge), files, crew, bridge.models, who)


def build_member(name: str, bridge: Bridge, *, mode: str | Gate, remembered: MutableSet, root: Path,
                 limits: TaskLimits = DEFAULT_LIMITS, guest: bool = False, chats: tuple[str, ...] | None = None,
                 far: bool = False, owner: Owner | None = None) -> Agent:
    """A sub-agent alone: a background task, one you go on talking with after the work the assistant gave it, or the one
    of the side chat. `guest`, `chats` and `far` are in `request.Request`."""
    allowed = () if guest else allowed_commands(root)
    gate = mode if isinstance(mode, Gate) else Gate(mode)
    ask_first = partial(guards, bridge=bridge, mode=gate, remembered=remembered, root=root, allowed=allowed,
                        where=str(root) if far else "", chats=chats)
    # the folder comes from the assistant, when it is the one that starts it
    skills = skills_for(root)
    more = [ProjectWorkspace(root, shown=skills.folders), *load_hooks(root, partial(hook_said, bridge)),
            *([] if chats is None else [AsksReads(bridge, root, chats)])]
    side = name == SIDE.name
    who = (replace(SIDE, instructions=f"{SIDE_FIXED}\n\n{said(SIDE_CHAT)}"),) if side else roster(root)
    crowd = staff(ask_first, [*more, Ceiling(limits, bridge)], bridge, root, NO_CHOICE, skills, who,
                  None if side else gate, far=far, owner=owner)
    found = next((agent for agent in crowd if agent.name == name), None)
    if found is None:
        raise ValueError(f"the agent {name} is off in this project, or was removed (/agents)")
    return found


def work_tool(work: Work, bridge: Bridge) -> Tool:
    """How the agent says that the work is over."""
    return finish_tool(bridge) if work.loop is None else loop_tool(bridge, work.loop)


def listed(root: Path, inbox: Any) -> tuple[str, ...]:
    """What you allowed, in the turns it holds in: not in one another chat started, which asks before every command.
    One a message of Home starts, which reads those alone (`inbox.of_home`), is yours at one remove."""
    return allowed_commands(root) if inbox is None or inbox.of_home else ()


def home_hand(root: Path, model: Any, tool: str, chats: tuple[str, ...] | None, *, bridge: Bridge, mode: str | Gate,
              remembered: MutableSet, yours: bool,
              owner: Owner | None = None) -> Agent:
    """The agent of one call of Home in the project `root`. In a turn another chat started (`chats`, those that wrote),
    it is read-only whatever the mode of Home, nothing you allowed holds and every call asks; `yours`: what you
    allowed in the settings does."""
    guest = chats is not None
    gate: str | Gate = Gate("read-only") if guest else mode
    hooks = load_hooks(root, partial(hook_said, bridge), general=False)  # those of every project ran in Home
    return Agent(model, capabilities=[
        ProjectWorkspace(root), *file_tools(ReadRules(root), denied=closed(root), owner=owner),
        *([shell(in_effect(variables(root)), tools=(RUN,))] if tool == RUN else []),
        *guards(bridge=bridge, mode=gate, remembered=set() if guest else remembered, root=root, where=str(root),
                allowed=allowed_commands(root) if yours else (), chats=chats),
        *hooks, *guardrails(secrets_of()),
        HandleDeferredToolCalls(handler=bridge.approve_other, id="other_approvals"),
        Written(bridge, root, full=True),
    ])


def build_agent(model: Any, bridge: Bridge, *, mode: str | Gate, remembered: MutableSet, root: Path,
                session: str = "new", inbox: Any = None, said: tuple[tuple[str, str], ...] = (), window: int = 0,
                work: Work | None = None, projects: tuple[Path, ...] | None = None, crew: Crew = NO_CHOICE,
                off: tuple[str, ...] = (), manual: Callable[[str], str] | None = None,
                limits: TaskLimits = DEFAULT_LIMITS, unasked: bool = False,
                owner: Owner | None = None) -> Agent:
    """One agent per question: the bridge (queue of requests to the screen) belongs to that run. `session` and
    `inbox` are those of the conversation, for the other agents to write to it; `said`, `window`, `work` and
    `unasked` are in `request.Request`. `projects`: only for the chat that is always there, those it can hand a
    task to. `crew`: the models of the sub-agents, or of the chats it opens. `off`: the tools you turned off in this
    conversation."""
    gate = mode if isinstance(mode, Gate) else Gate(mode)
    ask_first = partial(guards, bridge=bridge, mode=gate, remembered=remembered, root=root)
    known = in_effect(variables(root))
    about_env, mine = env_text(known), own_instructions(root)
    hooks = load_hooks(root, partial(hook_said, bridge))  # after `ask_first`: they run once, for what will run
    purse = [Ceiling(limits, bridge), *([Purse(work, bridge)] if work else [])]
    skills = skills_for(root)
    yours = inbox is None and work is None and not unasked
    office = Office(bridge, session, root, yours=yours)
    # not in a turn that another chat started: what is in the terminal is yours
    sees = inbox is None and TERMINAL not in off
    bridge.allowed = listed(root, inbox)
    fast = Counted(resolve_model(crew.fast, crew.providers), bridge, crew.fast) if crew.fast else None
    if projects is None:
        main = (main_text(ASSISTANT), COMMANDS, about_env, skills.for_commands)
        tools = secret_tools(known, bridge)
        hands = [ProjectWorkspace(root, shown=skills.folders),
                 *file_tools(ReadRules(root), denied=closed(root), owner=owner),
                 shell(known)]
        bridge.models = crew.models(resolve_model)
        guest = False
        crowd = staff(ask_first, [*hooks, *purse], bridge, root, crew, skills, roster(root), gate, owner=owner)
        tools += job_tools(bridge, crowd, inbox, work)
        helpers = [*([Lends(), team(crowd, crew, bridge.models)] if crowd else []), RepoContext()]
    else:
        main = (main_text(HOME_CHAT), COMMANDS, projects_text(projects), menu_text(crew.menu), skills.told)
        hands, helpers = [], []
        guest = inbox is not None
        asks = not yours
        one = partial(home_hand, bridge=bridge, mode=mode, remembered=remembered, yours=yours, owner=owner)
        far = Hands(bridge, projects, one, guest=guest)
        tools = [start_tool(bridge, office, projects, crew.menu, asks=asks), archive_tool(bridge, asks=asks),
                 rename_tool(bridge, asks=asks), tasks_tool(bridge),
                 *home_job_tools(bridge, far, work, asks=asks), *far.tools()]
    if manual is not None:
        main, tools = (*main, ABOUT_APP), [*tools, help_tool(manual)]
    return Agent(
        model,
        retries={"tools": TOOL_RETRIES},
        instructions=[*(text for text in (*main, TOLD if sees else "", DATA, MEMORY, ABOUT_THE_PAST, *mine,
                                          work.told if work else "") if text), partial(in_mode, gate)],
        tools=[*([] if WEB in off else [search_tool()]), past_tool(said), show_tool(bridge), document_tool(bridge),
               *tools,
               *([terminal_tool(bridge, secrets_of())] if sees else []),
               *([work_tool(work, bridge)] if work else [])],
        toolsets=server_tools(root, known, bridge, mode=mode, remembered=remembered, off=off, guest=guest),
        capabilities=[
            *hands,
            CurrentTime(),
            AskUser(answerer=bridge.answer),
            *ask_first(),
            *hooks,
            *guardrails(secrets_of()),
            HandleDeferredToolCalls(handler=bridge.approve_other, id="other_approvals"),
            *helpers,
            *skills.ability,
            shortening(bridge, model, window, fast),  # before what it must not take for a message: the notes
            *purse,
            Stretch(requests=limits.requests),  # an answer, not an error; then stream.py goes on
            ForgivingTools(),
            *memories(root),
            planning(bridge.plan),
            PlanReminders(bridge.plan, spent=purse, waiting=partial(waits_on_chats, bridge)),
            Trace(bridge, root),
            Peers(office, inbox=inbox),
        ],
    )
