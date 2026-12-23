"""Who answers: OpenRouter, another service that speaks the OpenAI or Anthropic protocol, or a model on your machine.

A model is named `provider:model` ("deepseek:deepseek-flash"); without a provider it is of OpenRouter, whose names have
a slash. The providers you add, with their keys, are in `auth.json` in the chat's own folder, which only your user can
read. A key is never shown again, and never goes to a conversation, a log or a prompt.
"""

from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any
from urllib.parse import urlsplit

from .vault import AUTH_FILE, change_part, read_part

PART = "providers"  # of the vault
NO_KEY_NEEDED = "none"  # without a key the OpenAI client would take OPENAI_API_KEY and send it to another service
ENV_KEY = "OPENROUTER_API_KEY"  # used when no key of OpenRouter was saved
OPENROUTER, DEEPSEEK, OLLAMA = "openrouter", "deepseek", "ollama"
OPENAI_API, ANTHROPIC_API = "OpenAI", "Anthropic"  # the protocols


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    url: str
    key: str = field(default="", repr=False)
    from_env: bool = False  # the key is of the environment: never written to the disk
    api: str = OPENAI_API

    @property
    def base(self) -> str:
        """The address the protocol starts from. The Anthropic one adds /v1 itself, so a /v1 in the address is spare."""
        url = self.url.rstrip("/")
        return url.removesuffix("/v1") if self.api == ANTHROPIC_API else url


PRESETS = {p.id: p for p in (
    Provider(OPENROUTER, "OpenRouter", "https://openrouter.ai/api/v1"),
    Provider("anthropic", "Anthropic", "https://api.anthropic.com", api=ANTHROPIC_API),
    Provider("openai", "OpenAI", "https://api.openai.com/v1"),
    Provider(DEEPSEEK, "DeepSeek", "https://api.deepseek.com"),
    Provider("groq", "Groq", "https://api.groq.com/openai/v1"),
    Provider(OLLAMA, "Ollama", "http://localhost:11434/v1"),
)}
KEYS_AT = {OPENROUTER: "openrouter.ai/settings/keys", "anthropic": "platform.claude.com/settings/keys",
           "openai": "platform.openai.com/api-keys", DEEPSEEK: "platform.deepseek.com/api_keys",
           "groq": "console.groq.com/keys"}


# ---------------------------------------------------------------- names


def split_model(model: str) -> tuple[str, str]:
    """(provider id, name of the model there). "x/y:free" is a name of OpenRouter, not of a provider "x/y"."""
    head, sep, rest = model.partition(":")
    return (head, rest) if sep and "/" not in head else (OPENROUTER, model)


def join_model(provider: str, name: str) -> str:
    return name if provider == OPENROUTER else f"{provider}:{name}"


def provider_of(model: str, providers: tuple[Provider, ...]) -> Provider | None:
    """The provider that answers for this model; None when it was not added."""
    wanted = split_model(model)[0]
    return next((p for p in providers if p.id == wanted), None)


def provider_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def clean_key(key: str) -> str:
    """A key without spaces and line breaks, as a paste or a Windows file leaves them: in a header they are an error,
    and the text of that error has the whole key."""
    return re.sub(r"[^!-~]", "", key)


def without_key(text: str, key: str) -> str:
    """An error text fit to be shown and saved: some services repeat the key they refused."""
    return text.replace(key, "[key]") if key else text


def error_text(e: BaseException, model: Any) -> str:
    """What went wrong, to show and to tell the model, without the key of the provider."""
    key = getattr(getattr(model, "client", None), "api_key", "")
    return without_key(f"{type(e).__name__}: {e}", "" if key == NO_KEY_NEEDED else key)


def _at_home(host: str) -> bool:
    """This machine or the local network."""
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return ("." not in host and not host[0].isdigit()) or host.endswith((".local", ".localhost", ".lan"))


def url_error(url: str) -> str | None:
    """Why this address cannot be used; None when it can."""
    try:
        parts = urlsplit(url.strip())
        host = parts.hostname if parts.port != 0 else None  # reading the port checks it
    except ValueError:
        host = None
    if not host or not url.strip().isprintable() or parts.scheme not in ("http", "https"):
        return "an address like https://example.com/v1"
    if parts.username is not None or parts.query or parts.fragment:
        return "only the address: the key has its own field"
    if parts.scheme == "http" and not _at_home(host):
        return "use https: the key and the messages would go unprotected"
    return None


# ---------------------------------------------------------------- disk


def _parse(saved: list) -> dict[str, Provider]:
    try:
        kept = [Provider(str(p["id"]), str(p["name"]), str(p["url"]), clean_key(str(p["key"])),
                         api=str(p.get("api", OPENAI_API))) for p in saved]
    except (KeyError, TypeError) as e:
        raise ValueError(f"{AUTH_FILE} is not a list of providers") from e
    return {p.id: p for p in kept}


def load_providers() -> tuple[tuple[Provider, ...], str]:
    """(those you can use, what went wrong reading them)."""
    try:
        found, error = _parse(read_part(PART)), ""
    except (OSError, ValueError) as e:
        found, error = {}, f"could not read the saved providers: {type(e).__name__}: {e}"
    key = clean_key(os.environ.get(ENV_KEY, ""))
    if key and OPENROUTER not in found:
        found[OPENROUTER] = replace(PRESETS[OPENROUTER], key=key, from_env=True)
    return tuple(p for p in found.values() if url_error(p.url) is None), error


def _put(saved: list, *, key: str, provider: Provider | None) -> list:
    kept = _parse(saved)
    kept.pop(key, None)
    if provider is not None:
        kept[key] = provider
    return [{"id": p.id, "name": p.name, "url": p.url, "key": p.key, "api": p.api} for p in kept.values()]


def save_provider(provider: Provider):
    return change_part(PART, partial(_put, key=provider.id, provider=provider))


def forget_provider(key: str):
    return change_part(PART, partial(_put, key=key, provider=None))
