"""Bridge between the agent and the screen.

The agent runs in a task; when the harness needs a person (a `Permissions` request, an `AskUser`
question, approval of another tool), the bridge puts an `Ask` in a queue and waits for a future.
The stream hands the `Ask` to the update, which opens a dialog; the answer resolves the future.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic_ai import DeferredToolRequests, DeferredToolResults, RunContext
from pydantic_ai_harness.ask_user import AskUserAnswer, AskUserRequest, AskUserResponse
from pydantic_ai_harness.ask_user import Question as AskUserQuestion
from pydantic_ai_harness.permissions import PermissionDecision, PermissionRequest
from pydantic_ai_harness.sub_agents import DelegationTasks

from .grants import is_allowed
from .guardrails import is_final, masked, needless
from .notes import GENERAL_WRITES
from .nudge import NumberedPlanStore
from .preview import Preview, preview
from .prices import Apart

FOR_EVERY_PROJECT = "Every conversation of every project will read it."
YES, ALWAYS, NO = "Yes", "Yes, and don't ask again", "No"
TITLES = {"command": "Run command?", "write": "Change file?"}


@dataclass(frozen=True)
class Ask:
    """A request from the agent to the person. `future` receives the chosen option (a tuple of them
    with `many`), the text the person wrote instead, or None if cancelled."""

    run: int
    kind: str  # "permission" or "question"
    title: str
    subject: str
    reason: str
    options: tuple[str, ...]
    about: tuple[tuple[str, str], ...] = ()  # (option, description) of the options that have one
    many: bool = False  # the person can choose several options
    who: str = ""  # the sub-agent that asks; empty for the assistant
    task: str = ""  # and its task: two of the same sub-agent can run at once
    preview: Preview | None = None  # of a write
    chats: tuple[str, ...] = ()  # those whose messages the turn answers, when it is not yours
    future: asyncio.Future = field(default=None, compare=False)  # type: ignore[assignment]


def answered(q: AskUserQuestion, pick: str | tuple[str, ...]) -> AskUserAnswer:
    if isinstance(pick, tuple):
        return AskUserAnswer(header=q.header, selected=pick)
    if any(pick == o.label for o in q.options):
        return AskUserAnswer(header=q.header, selected=(pick,))
    return AskUserAnswer(header=q.header, custom_answer=pick)


@dataclass(frozen=True)
class Changed:
    """A file an agent wrote: what one call changed in it."""

    run: int
    path: str
    diff: str  # hunks, without the lines that name the file; a note in words when it cannot be shown
    made: bool = False  # there was no such file before


@dataclass(frozen=True)
class ServerSeen:
    """An MCP server started for this answer, or why it did not."""

    run: int
    name: str
    error: str = ""


@dataclass(frozen=True)
class Traced:
    """A step of an agent, for the debug pane."""

    run: int
    kind: str  # request, answer, tool, retry, asked, hook or error
    title: str
    detail: str = ""
    seconds: float = 0.0
    who: str = ""  # the sub-agent; empty for the assistant
    context: int = 0  # tokens the conversation takes, in an answer
    wrote: int = 0  # tokens of an answer
    shares: tuple[tuple[str, int], ...] = ()  # what filled the context: (kind, characters)


@dataclass(frozen=True)
class Shortened:
    """Old turns became a summary, to make room; both sizes in tokens, about."""

    run: int
    before: int
    after: int


@dataclass(frozen=True)
class GoalMet:
    run: int
    report: str


@dataclass(frozen=True)
class LoopSaid:
    """When the prompt of /loop runs again, as the agent wants it."""

    run: int
    wait: float | None  # seconds; None: never
    reason: str


@dataclass(frozen=True)
class Drawn:
    """An artifact to show (board.py)."""

    run: int
    name: str
    title: str
    text: str  # all of it, as JSON


@dataclass(frozen=True)
class Delivered:
    """Messages you wrote while the agent worked, now in its request (outbox.py)."""

    run: int
    items: tuple


# told to the screen without waiting for an answer
Step = Traced | Changed | Drawn | Shortened | GoalMet | LoopSaid | ServerSeen | Delivered


class Bridge:
    def __init__(self, run: int) -> None:
        self.run = run
        self.plan = NumberedPlanStore()  # the harness Planning writes it, the stream reads it
        self.queue: asyncio.Queue[Any] = asyncio.Queue()  # `Ask`, `Step`, and what the mail needs
        self.models: dict[str, Any] = {}  # name -> model, of those a sub-agent can run on
        self.used: dict[str, tuple[int, ...]] = {}  # name -> tokens
        self.allowed: tuple[str, ...] = ()  # commands you allowed in the settings (grants.py)
        self.told: dict[Path, tuple[float, str | None]] = {}  # file -> when a change of it was told, and its text then
        self.shown: dict[str, Preview] = {}  # call id -> the write the person allowed, until it runs

    def count(self, model: Any, tokens: tuple[int, ...]) -> None:
        """What a request used, when the model is not the one of the assistant."""
        name = next((name for name, known in self.models.items() if known is model), None)
        if name is not None:
            self.count_as(name, tokens)

    def count_as(self, name: str, tokens: tuple[int, ...]) -> None:
        self.used[name] = tuple(map(sum, zip(self.used.get(name, (0, 0, 0, 0)), tokens, strict=True)))

    @property
    def apart(self) -> Apart:
        return tuple(self.used.items())

    async def _ask(self, **fields) -> Any:
        future = asyncio.get_running_loop().create_future()
        await self.queue.put(Ask(self.run, future=future, task=DelegationTasks.child_id() or "", **fields))
        since = time.monotonic()
        answer = await future
        if isinstance(answer, str):  # it can be what the person wrote, and a key in it stays out of the conversation
            answer = masked(answer)
        self.note(Traced(self.run, "asked", f"you: {answer if answer is not None else 'no answer'}",
                         f"{fields['title']}\n{fields['subject']}", time.monotonic() - since, fields.get("who", "")))
        return answer

    def note(self, step: Step) -> None:
        self.queue.put_nowait(step)

    async def approve(self, request: PermissionRequest, *, mode: str, root: Path, who: str = "",
                      closed: tuple[str, ...] = (), allowed: tuple[str, ...] | None = None,
                      where: str = "", chats: tuple[str, ...] | None = None) -> PermissionDecision:
        """Approver for the harness `ask_permissions` (writes and commands). `chats`: for Home in a turn another chat
        started, those that wrote; then every call asks, and only for itself."""
        once = chats is not None
        if not once and (needless(request, mode, root) or (
                request.action == "command" and not is_final(request)
                and is_allowed(request.subject, root, self.allowed if allowed is None else allowed))):
            return PermissionDecision(approved=True)
        seen = None
        if request.action == "write":
            pending = {p.path: p.after for p in self.shown.values() if p.after is not None}
            seen = await asyncio.to_thread(preview, request.call.tool_name, request.call.args_as_dict(), root, closed,
                                           pending)
        reason = " ".join(filter(None, (where and f"In {where}.", request.reason)))
        answer = await self._ask(kind="permission", title=TITLES.get(request.action, "Allow?"),
                                 subject=request.subject, reason=reason,
                                 options=(YES, NO) if once or is_final(request) else (YES, ALWAYS, NO), who=who,
                                 preview=seen, chats=chats or ())
        if answer in (YES, ALWAYS) and seen is not None and seen.path:
            self.shown[request.call.tool_call_id] = seen
        return PermissionDecision(approved=answer in (YES, ALWAYS), remember=answer == ALWAYS)

    async def may_read(self, call: str, root: Path, chats: tuple[str, ...]) -> bool:
        """Whether Home, in a turn another chat started, may make this one call that reads a project."""
        return await self._ask(kind="permission", title="Read for another chat?", subject=call,
                               reason=f"In {root}.", options=(YES, NO), chats=chats) == YES

    async def give_secrets(self, command: str, names: tuple[str, ...], *, who: str = "") -> bool:
        """Whether a command may have these secrets. No "don't ask again": the same command can run a script that
        changed since."""
        return await self._ask(kind="permission", title="Give secrets to a command?", subject=command,
                               reason=f"It reads {', '.join(names)} and can send it anywhere.", options=(YES, NO),
                               who=who) == YES

    async def allow_tool(self, tool: str, args: dict[str, Any], server: str,
                         chats: tuple[str, ...] | None = None) -> tuple[bool, bool]:
        """Whether a tool of an MCP server may run, and whether to stop asking about it. `chats`: as in `approve`."""
        text = ", ".join(f"{k}={v!r}" for k, v in args.items())
        answer = await self._ask(kind="permission", title="Allow tool?", subject=f"{tool}({text})",
                                 reason=f"From the MCP server {server}.",
                                 options=(YES, ALWAYS, NO) if chats is None else (YES, NO), chats=chats or ())
        return answer in (YES, ALWAYS), answer == ALWAYS

    async def approve_other(self, ctx: RunContext, requests: DeferredToolRequests) -> DeferredToolResults:
        """Approvals that `ask_permissions` lets through (e.g. the 'ask' rule of web search)."""
        approvals: dict[str, bool] = {}
        held = requests.metadata  # apart: bandit takes `requests.….get` for a call over the network
        for call in requests.approvals:
            args = ", ".join(f"{k}={v!r}" for k, v in call.args_as_dict().items())
            said = held.get(call.tool_call_id, {}).get("reason", "")
            reason = FOR_EVERY_PROJECT if call.tool_name in GENERAL_WRITES else said
            answer = await self._ask(kind="permission", title="Allow tool?",
                                     subject=f"{call.tool_name}({args})", reason=reason, options=(YES, NO))
            approvals[call.tool_call_id] = answer == YES
        return DeferredToolResults(approvals=approvals)

    async def answer(self, request: AskUserRequest) -> AskUserResponse:
        """Answerer for `AskUser`: a choice dialog per question, or a checklist when it takes several options."""
        answers = []
        for q in request.questions:
            pick = await self._ask(kind="question", title=q.header, subject=q.question, reason="",
                                   options=tuple(o.label for o in q.options), many=q.multi_select,
                                   about=tuple((o.label, o.description) for o in q.options if o.description))
            if pick is None:
                return AskUserResponse(cancelled=True)
            answers.append(answered(q, pick))
        return AskUserResponse(answers=tuple(answers))
