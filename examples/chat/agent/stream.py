"""Streaming cmd: agent events and bridge requests become messages for the update."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

from pydantic_ai import Agent, AgentRunResultEvent, RunCancelled, capture_run_messages
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ThinkingPart,
    ThinkingPartDelta,
    UserPromptPart,
    repair_messages,
)
from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import RunUsage, UsageLimits
from pydantic_ai_harness.peers import PeerMessage
from pydantic_ai_harness.planning import PlanItem
from pydantic_ai_harness.sub_agents import TaskProgressEvent

from .bridge import Bridge, Step
from .build import build_agent, build_member
from .config import MODES, Gate
from .limits import GO_ON, LOOPED, Spent, cut_short, looped
from .mail import from_home
from .mailbox import Reading, as_read
from .outbox import Outbox
from .prices import Apart, counted_tokens
from .providers import error_text
from .request import Request
from .steering import Steering
from .tasks import TaskSaid
from .team import task_news

STOPPED = "stopped"  # the error of a turn the user ended
PLAN_WRITES = ("write_plan", "add_task", "update_task_status", "update_task_statuses", "remove_task")


@dataclass(frozen=True)
class Delta:
    run: int
    text: str


@dataclass(frozen=True)
class Thought:
    run: int
    text: str


@dataclass(frozen=True)
class ToolCall:
    run: int
    name: str
    args: str
    call: str = ""  # id of the call: tools can run side by side, and each result names its call


@dataclass(frozen=True)
class ToolResult:
    run: int
    content: str
    call: str = ""


@dataclass(frozen=True)
class Planned:
    """The plan of the assistant, after a change."""

    run: int
    steps: tuple[PlanItem, ...]


@dataclass(frozen=True)
class Done:
    run: int
    history: tuple
    tokens: tuple[int, ...]
    context: int = 0  # tokens the conversation takes now (the last request to the model and its answer)
    apart: Apart = ()  # the part of `tokens` that other models used


@dataclass(frozen=True)
class Failed:
    run: int
    error: str
    history: tuple = ()  # the turn that failed (prompt + what went wrong), so the model knows about it next time
    tokens: tuple[int, ...] = (0, 0)
    apart: Apart = ()
    limit: bool = False  # a limit stopped it, not finished: you can tell it to go on


@dataclass(frozen=True)
class WentOn:
    """The turn reached the requests of one stretch and goes on by itself."""

    run: int


SAID = (Delta, Thought, ToolCall, ToolResult)  # what shows in the conversation of whoever sent it


def failed_turn(history: tuple, prompt: str, error: str, read: Iterable[PeerMessage] = (),
                more: Iterable[str] = ()) -> tuple:
    """The history plus the prompt that failed, with the messages of other chats it had read, and a note of the error,
    as two messages."""
    note = f"[this turn stopped before an answer: {error}]"
    asked = ModelRequest(parts=[UserPromptPart(content=prompt), *map(as_read, read),
                               *(UserPromptPart(content=text) for text in more)])
    return (*history, asked, ModelResponse(parts=[TextPart(content=note)]))


def kept_history(req: Request, caught: list, why: str) -> tuple | None:
    """All that a turn that did not end had done, with a note of why; None when the model never answered in it."""
    before = {message.run_id for message in req.history}
    if not any(isinstance(m, ModelResponse) and m.run_id and m.run_id not in before for m in caught):
        return None
    note = ModelResponse(parts=[TextPart(content=f"[this turn stopped before an answer: {why}]")])
    return (*repair_messages(caught), note)


def after_stretch(req: Request, done: Done, apart: Apart) -> tuple[Any, str]:
    """(what the screen hears when a run ends, what the next one is asked: empty when the turn is over)."""
    if req.member or not cut_short(done.history):
        return replace(done, apart=apart), ""
    if looped(done.history):
        return Failed(req.run, LOOPED, done.history, done.tokens, apart, True), ""
    return WentOn(req.run), GO_ON


def translate(ev: Any, run: int):
    """Pydantic AI event -> chat message (or None when the screen does not care)."""
    match ev:
        case PartStartEvent(part=TextPart(content=text)) if text:
            return Delta(run, text)
        case PartDeltaEvent(delta=TextPartDelta(content_delta=text)) if text:
            return Delta(run, text)
        case PartStartEvent(part=ThinkingPart(content=text)) if text:
            return Thought(run, text)
        case PartDeltaEvent(delta=ThinkingPartDelta(content_delta=text)) if text:
            return Thought(run, text)
        case FunctionToolCallEvent(part=part):
            return ToolCall(run, part.tool_name, part.args_as_json_str(), part.tool_call_id)
        case FunctionToolResultEvent(part=part):
            return ToolResult(run, str(getattr(part, "content", part)), part.tool_call_id)
        case AgentRunResultEvent(result=result):
            u = result.usage
            last = getattr(result.all_messages()[-1], "usage", None)  # usage of the last model response only
            context = (getattr(last, "input_tokens", 0) or 0) + (getattr(last, "output_tokens", 0) or 0)
            return Done(run, tuple(result.all_messages()), counted_tokens(u), context)
        case TaskProgressEvent(event=inner):
            said = translate(inner, run)
            return TaskSaid(run, ev.task_id, said) if isinstance(said, SAID) else None
    return task_news(ev, run)


async def last_steps(bridge: Bridge, waiting: asyncio.Future) -> list[Step]:
    """The steps still in the queue when a turn ends. A request there has nobody left waiting for its answer."""
    await asyncio.sleep(0)  # what was put in the queue reaches `waiting`
    left = [waiting.result()] if waiting.done() else []
    while not bridge.queue.empty():
        left.append(bridge.queue.get_nowait())
    return [step for step in left if isinstance(step, Step)]


async def told(ev: Any, bridge: Bridge, run: int) -> list[Any]:
    """The messages of one event: its translation, and the plan after a call that changed it."""
    msg = translate(ev, run)
    messages = [] if msg is None else [msg]
    if isinstance(ev, FunctionToolResultEvent) and ev.part.tool_name in PLAN_WRITES:
        messages.append(Planned(run, tuple(await bridge.plan.get_items())))
    return messages


async def merged(events: Any, bridge: Bridge, run: int, pending: set[asyncio.Future]):
    """The messages of a turn in the order they come: each `Ask` of the bridge (it goes straight to the update)
    and each event of the agent, translated, until the events end. `pending` holds the two waits in progress,
    for the caller to cancel when the turn ends."""
    next_event = asyncio.ensure_future(events.__anext__())
    next_ask = asyncio.ensure_future(bridge.queue.get())
    while True:
        pending.clear()
        pending.update((next_event, next_ask))
        done, _ = await asyncio.wait({next_event, next_ask}, return_when=asyncio.FIRST_COMPLETED)
        if next_ask in done:
            yield next_ask.result()
            next_ask = asyncio.ensure_future(bridge.queue.get())
            pending.add(next_ask)
        if next_event not in done:
            continue
        ended = next_event.exception()
        for msg in await (last_steps(bridge, next_ask) if ended else told(next_event.result(), bridge, run)):
            yield msg
        if isinstance(ended, StopAsyncIteration):
            return
        if ended is not None:
            raise ended
        next_event = asyncio.ensure_future(events.__anext__())


def thinking(model: Any, effort: str) -> ModelSettings | None:
    """How much the model thinks. One that cannot think, or cannot stop thinking, ignores it."""
    if isinstance(model, OpenRouterModel):
        return OpenRouterModelSettings(openrouter_reasoning={"effort": effort}) if effort != "off" else None
    if effort == "off":
        return ModelSettings(thinking=False)
    if isinstance(model, AnthropicModel) and model.profile.get("anthropic_supports_adaptive_thinking"):
        # the newer ones send their thoughts empty unless asked for a summary
        return AnthropicModelSettings(thinking=effort, anthropic_thinking={"type": "adaptive", "display": "summarized"})
    return ModelSettings(thinking=effort)


def agent_of(req: Request, bridge: Bridge, mail: Reading | None) -> Agent:
    """The assistant, or the sub-agent you went on talking with."""
    remembered = req.remembered if req.remembered is not None else set()
    if req.member:
        return build_member(req.member, bridge, mode=req.gate or req.mode, remembered=remembered, root=req.root,
                            limits=req.limits, guest=req.guest, chats=req.chats, far=req.far)
    return build_agent(req.model, bridge, mode=req.gate or req.mode, root=req.root, session=req.session, inbox=mail,
                       remembered=remembered, said=req.said, window=req.window, work=req.work,
                       projects=req.projects, crew=req.crew, off=req.off, manual=req.manual, limits=req.limits,
                       unasked=req.unasked)


def watching(req: Request, bridge: Bridge) -> tuple[Outbox | None, list]:
    """(what you write during the turn, what reads it and writes the turn down). A sub-agent you talk with has its own
    way to be written to. The checkpoint comes last, to have what was just taken."""
    box = None if req.member else req.outbox
    steering = [Steering(box, bridge, req.steered)] if box else []
    return box, [*steering, *([req.checkpoint] if req.checkpoint else [])]


def written(box: Outbox | None) -> list[str]:
    """What the turn took of what you wrote."""
    return [q.full for q in box.sent] if box else []


def cancelled(box: Outbox | None, stopped: Failed) -> Done | Failed:
    """A turn interrupted to send a message now counts as ended, not as failed, with all it had done."""
    if box is None or not box.interrupted:
        return stopped
    return Done(stopped.run, box.cut_history() or stopped.history, stopped.tokens, apart=stopped.apart)


def readable_mail(gate: Gate | None, start: str, *, home: bool) -> Callable[[PeerMessage], bool]:
    """Which messages of other chats a turn takes. None once you gave it more than it started with: what another chat
    writes never enters a turn that may do more than the one it was to start."""
    names = tuple(dict(MODES))  # from the one that asks most to the one that asks least

    def readable(message: PeerMessage) -> bool:
        if gate is not None and names.index(gate.mode) > names.index(start):
            return False
        return not home or from_home(message)

    return readable


class Turn:
    """One turn, in the runs its stretches take. Not a dataclass: making one looks at the types, which would load
    the libraries of the agent with the screen."""

    def __init__(self, req: Request, bridge: Bridge, watchers: list, mail: Reading | None, box: Outbox | None) -> None:
        self.req, self.bridge, self.watchers, self.mail, self.box = req, bridge, watchers, mail, box
        self.used = RunUsage()  # of all its runs together
        self.pending: set = set()  # the waits in progress, to cancel when it ends
        self.caught: list = []  # the messages of the last run, also when it fails

    async def run(self, agent: Agent, prompt: str, history: list):
        req, mine = self.req, self.req.session
        with capture_run_messages() as self.caught:
            async with agent.run_stream_events(
                    prompt, model=req.model, message_history=history, model_settings=thinking(req.model, req.effort),
                    cancellation_token=req.token, conversation_id=mine, usage=self.used,
                    usage_limits=UsageLimits(request_limit=None),
                    capabilities=self.watchers) as events:
                with req.tasks.bind():
                    async for msg in merged(events.__aiter__(), self.bridge, req.run, self.pending):
                        yield msg

    async def whole(self):
        """Run after run, until the answer is whole or a limit stops it."""
        req = self.req
        agent = agent_of(req, self.bridge, self.mail)
        prompt, history = req.prompt, list(req.history)
        async with req.tasks.opened():
            while prompt:
                said, prompt = self.run(agent, prompt, history), ""
                async for msg in said:
                    if isinstance(msg, Done):
                        history = list(msg.history)
                        msg, prompt = after_stretch(req, msg, self.bridge.apart)
                    if self.mail and isinstance(msg, Done):
                        await self.mail.settle()
                    yield msg

    async def failed(self, shown: str, why: str, *, limit: bool = False) -> Failed:
        req, mail = self.req, self.mail
        if mail:
            await mail.settle()
        history = kept_history(req, self.caught, why) or failed_turn(
            req.history, req.prompt, why, mail.read if mail else (), written(self.box))
        return Failed(req.run, shown, history, counted_tokens(self.used), self.bridge.apart, limit)


def ask(req: Request):
    async def stream():
        bridge = Bridge(req.run)
        await bridge.plan.set_items(list(req.plan))
        only = readable_mail(req.gate, req.mode, home=req.home)
        mail = Reading(req.inbox, only=only, of_home=req.home) if req.inbox is not None else None
        box, watchers = watching(req, bridge)

        turn = Turn(req, bridge, watchers, mail, box)
        try:
            async for msg in turn.whole():
                yield msg
        except RunCancelled:
            yield cancelled(box, await turn.failed(STOPPED, "the user stopped it"))
        except Exception as e:  # noqa: BLE001 - any failure of a turn is shown in the conversation
            limit = isinstance(e, Spent)
            error = str(e) if limit else error_text(e, req.model)
            yield await turn.failed(error, error, limit=limit)
        finally:
            for f in turn.pending:
                f.cancel()

    return stream


COMPACT_INSTRUCTIONS = "You write faithful, compact summaries of conversations between a user and a coding assistant."
COMPACT_PROMPT = (
    "Summarize the conversation so far so that it can continue from the summary alone. Keep: what the user "
    "wants, decisions made, files and facts found, results of commands, and what is still open. Use short "
    "bullet points. Reply with the summary only."
)
SUMMARY_HEADER = "Summary of the conversation so far:"
SUMMARY_ACK = "Understood. I will continue from this summary."


@dataclass(frozen=True)
class Compacted:
    """The history was replaced by a summary (two messages: the summary and an acknowledgement)."""

    run: int
    summary: str
    history: tuple
    tokens: tuple[int, ...]
    by: str = ""  # the model that wrote it, when it is not that of the conversation


def compact(model: Any, history: tuple, run: int, by: str = ""):
    """Cmd: ask the model for a summary of `history` and return the short history that replaces it."""

    async def summarize() -> Any:
        try:
            result = await Agent(model, instructions=COMPACT_INSTRUCTIONS).run(COMPACT_PROMPT,
                                                                              message_history=list(history))
        except Exception as e:  # noqa: BLE001 - any failure of a turn is shown in the conversation
            return Failed(run, error_text(e, model))
        summary = str(result.output).strip()
        short = (ModelRequest(parts=[UserPromptPart(content=f"{SUMMARY_HEADER}\n{summary}")]),
                 ModelResponse(parts=[TextPart(content=SUMMARY_ACK)]))
        usage = result.usage
        return Compacted(run, summary, short, counted_tokens(usage), by)

    return summarize
