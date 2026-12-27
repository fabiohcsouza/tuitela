"""What lets a conversation go on for as long as you want: its old turns become a summary before the window of the model
is full, and the agent can search all that was said, which stays on the screen and on disk."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic_ai import RunContext, Tool
from pydantic_ai.exceptions import FallbackExceptionGroup, ModelAPIError, UnexpectedModelBehavior
from pydantic_ai.models import ModelRequestContext
from pydantic_ai_harness.compaction import (
    FallbackCompaction,
    SlidingWindowCompaction,
    SummarizingCompaction,
    estimate_token_count,
    resolve_context_window,
)

from .bridge import Bridge, Shortened
from .config import FULL
from .prompts import SUMMARY_FIXED, auto_request

KEPT = 0.25  # of the window: the latest messages stay as they are
SMALL_WINDOW = 32_000  # tokens, for a model nobody tells about: too early costs a summary, too late the whole answer
FOUND = 8  # messages a search returns
AROUND = 600  # characters shown on each side of what was found
ABOUT_THE_PAST = ("Old turns of this conversation may be only a summary here. search_conversation finds the exact "
                  "words in all that was said and in the results of the tools.")


@dataclass
class Shortening(FallbackCompaction[Any]):
    """A summary by the model or, when that fails, the old turns simply leave. It tells the screen."""

    bridge: Bridge = field(kw_only=True)

    async def before_model_request(self, ctx: RunContext[Any], request_context: ModelRequestContext,
                                   ) -> ModelRequestContext:
        before = list(ctx.messages)
        request_context = await super().before_model_request(ctx, request_context)
        if ctx.messages != before:
            self.bridge.note(Shortened(self.bridge.run, estimate_token_count(before),
                                       estimate_token_count(ctx.messages)))
        return request_context


def shortening(bridge: Bridge, model: Any, window: int, fast: Any = None) -> Shortening:
    """`window`: what the provider says the model takes, in tokens; 0 when it does not say. `fast`: the model you
    picked for the summaries; when it fails, the one of the conversation writes it."""
    size = window or resolve_context_window(model) or SMALL_WINDOW
    full, kept = int(size * FULL), int(size * KEPT)
    request = auto_request()
    summaries = [SummarizingCompaction(model=by, max_tokens=full, keep_tokens=kept, preserve_first_user_message=False,
                                       instructions=SUMMARY_FIXED, summary_prompt=request)
                 for by in ([fast, None] if fast is not None else [None])]
    return Shortening(
        fallback_chain=[*summaries, SlidingWindowCompaction(max_tokens=full, keep_tokens=kept)],
        fallback_on=(ModelAPIError, FallbackExceptionGroup, UnexpectedModelBehavior, TimeoutError),
        max_tokens=full, bridge=bridge)


def around(text: str, word: str) -> str:
    """The part of a long text where the word is."""
    at = max(0, text.lower().find(word))
    start, end = max(0, at - AROUND), at + AROUND
    return f"{'…' if start else ''}{text[start:end]}{'…' if end < len(text) else ''}"


def search(said: tuple[tuple[str, str], ...], query: str) -> str:
    """The messages with the most words of the query, the latest first among equals."""
    words = list(dict.fromkeys(query.lower().split()))
    found = []
    for i, (who, text) in enumerate(said):
        low = text.lower()
        if here := [word for word in words if word in low]:
            found.append((len(here), i, f"[message {i + 1} of {len(said)}, {who}]\n{around(text, max(here, key=len))}"))
    best = sorted(found, reverse=True)[:FOUND]
    return "\n\n".join(text for *_, text in best) or "nothing found: try other words"


def past_tool(said: tuple[tuple[str, str], ...]) -> Tool:
    """`said`: (who, text) of each message of the conversation."""

    def search_conversation(query: str) -> str:
        """Search all that was said in this conversation, also before the summary, and the results of the tools.

        Args:
            query: words to look for, as they were written.
        """
        return search(said, query)

    return Tool(search_conversation)
