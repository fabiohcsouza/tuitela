"""Bridge between the agent and the screen.

The agent runs in a task; when the harness needs a person (a `Permissions` request, an `AskUser`
question, approval of another tool), the bridge puts an `Ask` in a queue and waits for a future.
The stream hands the `Ask` to the update, which opens a dialog; the answer resolves the future.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from pydantic_ai import DeferredToolRequests, DeferredToolResults, RunContext
from pydantic_ai_harness.ask_user import AskUserAnswer, AskUserRequest, AskUserResponse
from pydantic_ai_harness.permissions import PermissionDecision, PermissionRequest
from pydantic_ai_harness.planning import InMemoryPlanStore

from .guardrails import is_final, needless
from .notes import GENERAL_WRITES

FOR_EVERY_PROJECT = "Every conversation of every project will read it."
YES, ALWAYS, NO = "Yes", "Yes, and don't ask again", "No"
TITLES = {"command": "Run command?", "write": "Change file?"}


@dataclass(frozen=True)
class Ask:
    """A request from the agent to the person. `future` receives the chosen option (a tuple of them
    with `many`), or None if cancelled."""

    run: int
    kind: str  # "permission" or "question"
    title: str
    subject: str
    reason: str
    options: tuple[str, ...]
    about: tuple[tuple[str, str], ...] = ()  # (option, description) of the options that have one
    many: bool = False  # the person can choose several options
    who: str = ""  # the sub-agent that asks; empty for the assistant
    future: asyncio.Future = field(default=None, compare=False)  # type: ignore[assignment]


@dataclass(frozen=True)
class Changed:
    """A file an agent wrote: what one call changed in it."""

    run: int
    path: str
    diff: str  # hunks, without the lines that name the file; a note in words when it cannot be shown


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


Step = Traced | Changed | Shortened | GoalMet  # what an agent tells the screen without waiting for an answer


class Bridge:
    def __init__(self, run: int) -> None:
        self.run = run
        self.plan = InMemoryPlanStore()  # the harness Planning writes it, the stream reads it
        self.queue: asyncio.Queue[Any] = asyncio.Queue()  # `Ask`, `Step`, and what the mail needs

    async def _ask(self, **fields) -> Any:
        future = asyncio.get_running_loop().create_future()
        await self.queue.put(Ask(self.run, future=future, **fields))
        since = time.monotonic()
        answer = await future
        self.note(Traced(self.run, "asked", f"you: {answer if answer is not None else 'no answer'}",
                         f"{fields['title']}\n{fields['subject']}", time.monotonic() - since, fields.get("who", "")))
        return answer

    def note(self, step: Step) -> None:
        self.queue.put_nowait(step)

    async def approve(self, request: PermissionRequest, *, mode: str, who: str = "") -> PermissionDecision:
        """Approver for the harness `ask_permissions` (writes and commands)."""
        if needless(request, mode):
            return PermissionDecision(approved=True)
        answer = await self._ask(kind="permission", title=TITLES.get(request.action, "Allow?"),
                                 subject=request.subject, reason=request.reason or "",
                                 options=(YES, NO) if is_final(request) else (YES, ALWAYS, NO), who=who)
        return PermissionDecision(approved=answer in (YES, ALWAYS), remember=answer == ALWAYS)

    async def give_secrets(self, command: str, names: tuple[str, ...], *, who: str = "") -> bool:
        """Whether a command may have these secrets. No "don't ask again": the same command can run a script that
        changed since."""
        return await self._ask(kind="permission", title="Give secrets to a command?", subject=command,
                               reason=f"It reads {', '.join(names)} and can send it anywhere.", options=(YES, NO),
                               who=who) == YES

    async def allow_tool(self, tool: str, args: dict[str, Any], server: str) -> tuple[bool, bool]:
        """Whether a tool of an MCP server may run, and whether to stop asking about it."""
        text = ", ".join(f"{k}={v!r}" for k, v in args.items())
        answer = await self._ask(kind="permission", title="Allow tool?", subject=f"{tool}({text})",
                                 reason=f"From the MCP server {server}.", options=(YES, ALWAYS, NO))
        return answer in (YES, ALWAYS), answer == ALWAYS

    async def approve_other(self, ctx: RunContext, requests: DeferredToolRequests) -> DeferredToolResults:
        """Approvals that `ask_permissions` lets through (e.g. the 'ask' rule of web search)."""
        approvals: dict[str, bool] = {}
        for call in requests.approvals:
            args = ", ".join(f"{k}={v!r}" for k, v in call.args_as_dict().items())
            reason = FOR_EVERY_PROJECT if call.tool_name in GENERAL_WRITES else ""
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
            answers.append(AskUserAnswer(header=q.header, selected=pick if q.multi_select else (pick,)))
        return AskUserResponse(answers=tuple(answers))
