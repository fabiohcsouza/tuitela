"""The models each provider offers."""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .acp.client import AgentError
from .acp.session import models as models_of_agent
from .prices import PER_MILLION, Limits, anthropic_limits
from .providers import ANTHROPIC_API, OPENROUTER, Provider, join_model, url_error, without_key

MODELS_TIMEOUT = 15
ANTHROPIC_VERSION = "2026-10-21"  # the one the client sends with the messages
ANTHROPIC_PAGE = 1000  # models in one answer: the most it takes, 20 when nobody asks
REFUSED = (401, 403)


@dataclass(frozen=True)
class ModelsLoaded:
    provider: str
    models: tuple[tuple[str, str], ...]
    limits: dict[str, Limits] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelsFailed:
    provider: str
    error: str
    refused: bool = False  # the key is wrong


def _model_entry(item: object) -> tuple[str, str] | None:
    """(id, description) of a model from the API, or None if unusable (no tools, or odd data)."""
    if not isinstance(item, dict) or not isinstance(item.get("id"), str):
        return None
    params = item.get("supported_parameters") or []
    if not isinstance(params, list) or "tools" not in params:
        return None
    parts = []
    ctx = item.get("context_length")
    if isinstance(ctx, int) and ctx > 0:
        parts.append(f"{ctx // 1000}k")
    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
    try:
        cost_in = float(pricing.get("prompt", "")) * PER_MILLION
        cost_out = float(pricing.get("completion", "")) * PER_MILLION
        parts.append("free" if cost_in == cost_out == 0 else f"${cost_in:g}/${cost_out:g} per 1M")
    except (TypeError, ValueError):
        pass
    return item["id"], " · ".join(parts)


def _model_limits(item: dict) -> Limits:
    """The window and the prices; zero for what the API did not give."""
    ctx = item.get("context_length")
    pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
    try:
        prices = [float(pricing["prompt"]), float(pricing["completion"]),
                  *(float(pricing.get(f"input_cache_{use}") or 0) for use in ("read", "write"))]
    except (KeyError, TypeError, ValueError):
        prices = []
    if min(prices, default=0) < 0:  # -1: it depends on the model that a router picks
        prices = []
    return Limits(ctx if isinstance(ctx, int) and ctx > 0 else 0, *prices)


def _get(url: str, key: str, query: str = "", **headers: str) -> Any:
    """The JSON at `url`. The key goes in a header that a redirect to another address does not get. The addresses are
    http or https (`url_error`), so the urlopen below cannot open a file."""
    if url_error(url) is not None:
        raise ValueError(f"not an address to ask: {url}")
    headers = {"User-Agent": "tuitela-chat", **headers}
    request = urllib.request.Request(url + query, headers=headers)  # noqa: S310 - checked above
    if key:
        request.add_unredirected_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(request, timeout=MODELS_TIMEOUT) as resp:  # noqa: S310  # nosec B310
        return json.load(resp)


def _answer(provider: Provider) -> Any:
    if provider.api == ANTHROPIC_API:
        return _get(f"{provider.base}/v1/models", provider.key, f"?limit={ANTHROPIC_PAGE}",
                    **{"anthropic-version": ANTHROPIC_VERSION})
    return _get(f"{provider.base}/models", provider.key)


def _list(provider: Provider) -> ModelsLoaded:
    """OpenRouter tells what each model can do and costs, so those without tools stay out; Anthropic tells the window
    (its prices are in prices.py), and the others give only names. OpenRouter lists its models without looking at the
    key, so the key is asked about first."""
    if provider.is_agent:
        found = asyncio.run(models_of_agent(provider))
        return ModelsLoaded(provider.id, tuple((join_model(provider.id, value), f"{provider.name} · {name}")
                                               for value, name in found))
    if provider.id == OPENROUTER:
        _get(f"{provider.url}/key", provider.key)
    data = _answer(provider)
    items = data.get("data") if isinstance(data, dict) else None
    items = items if isinstance(items, list) else []
    if provider.id == OPENROUTER:
        kept = {e: item for item in items if (e := _model_entry(item))}
        return ModelsLoaded(provider.id, tuple(sorted(kept)), {e[0]: _model_limits(item) for e, item in kept.items()})
    windows = {i["id"]: i.get("max_input_tokens")
               for i in items if isinstance(i, dict) and isinstance(i.get("id"), str)}
    return ModelsLoaded(provider.id, tuple((join_model(provider.id, name), provider.name) for name in sorted(windows)),
                        {join_model(provider.id, name): anthropic_limits(provider, name, w)
                         for name, w in windows.items() if isinstance(w, int) and w > 0})


def fetch_models(provider: Provider):
    """Cmd (runs in a thread): the models of a provider."""

    def run() -> ModelsLoaded | ModelsFailed:
        try:
            loaded = _list(provider)
        except urllib.error.HTTPError as e:
            refused = e.code in REFUSED
            return ModelsFailed(provider.id, "the key was refused" if refused else f"HTTP {e.code}", refused)
        except AgentError as e:
            return ModelsFailed(provider.id, str(e))
        except Exception as e:  # noqa: BLE001 - whatever failed, the names can still be typed in /model
            return ModelsFailed(provider.id, without_key(f"{type(e).__name__}: {e}", provider.key))
        return loaded if loaded.models else ModelsFailed(provider.id, "it gave no models")

    return run
