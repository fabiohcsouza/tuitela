"""Who answers: OpenRouter, another service that speaks the OpenAI protocol, or a model on your machine.

A model is named `provider:model` ("deepseek:deepseek-flash"); without a provider it is of OpenRouter, whose names have
a slash. The providers you add, with their keys, are in `auth.json` in the chat's own folder, which only your user can
read. A key is never shown again, and never goes to a conversation, a log or a prompt.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import tempfile
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .store import state_dir

AUTH_FILE = "auth.json"
# shortcut: two chats that save in the same instant can lose one provider, lock the file when that is seen
_writing = threading.Lock()
NO_KEY_NEEDED = "none"  # without a key the OpenAI client would take OPENAI_API_KEY and send it to another service
ENV_KEY = "OPENROUTER_API_KEY"  # used when no key of OpenRouter was saved
OPENROUTER, DEEPSEEK, OLLAMA = "openrouter", "deepseek", "ollama"


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    url: str
    key: str = field(default="", repr=False)
    from_env: bool = False  # the key is of the environment: never written to the disk


PRESETS = {p.id: p for p in (
    Provider(OPENROUTER, "OpenRouter", "https://openrouter.ai/api/v1"),
    Provider("openai", "OpenAI", "https://api.openai.com/v1"),
    Provider(DEEPSEEK, "DeepSeek", "https://api.deepseek.com"),
    Provider("groq", "Groq", "https://api.groq.com/openai/v1"),
    Provider(OLLAMA, "Ollama", "http://localhost:11434/v1"),
)}
KEYS_AT = {OPENROUTER: "openrouter.ai/settings/keys", "openai": "platform.openai.com/api-keys",
           DEEPSEEK: "platform.deepseek.com/api_keys", "groq": "console.groq.com/keys"}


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


@dataclass(frozen=True)
class ProvidersUnsaved:
    error: str


def _read() -> dict[str, Provider]:
    """The saved providers. Raises ValueError for a file that is not one of ours."""
    try:
        data = json.loads((state_dir() / AUTH_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    try:
        kept = [
            Provider(str(p["id"]), str(p["name"]), str(p["url"]), clean_key(str(p["key"])))
            for p in data["providers"]]
    except (KeyError, TypeError) as e:
        raise ValueError(f"{AUTH_FILE} is not a list of providers") from e
    return {p.id: p for p in kept}


def _write(providers: dict[str, Provider]) -> None:
    path = state_dir() / AUTH_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=AUTH_FILE)  # created for your user alone (0600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"providers": [{"id": p.id, "name": p.name, "url": p.url, "key": p.key}
                                     for p in providers.values()]}, f)
        Path(tmp).replace(path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def load_providers() -> tuple[tuple[Provider, ...], str]:
    """(those you can use, what went wrong reading them)."""
    try:
        found, error = _read(), ""
    except (OSError, ValueError) as e:
        found, error = {}, f"could not read the saved providers: {type(e).__name__}: {e}"
    key = clean_key(os.environ.get(ENV_KEY, ""))
    if key and OPENROUTER not in found:
        found[OPENROUTER] = replace(PRESETS[OPENROUTER], key=key, from_env=True)
    return tuple(p for p in found.values() if url_error(p.url) is None), error


def _keep(key: str, provider: Provider | None):
    """Cmd: the file is read again first, since another chat may have written to it. One that cannot be read is left
    as it is: writing over it would lose the keys in it."""

    def run() -> ProvidersUnsaved | None:
        try:
            with _writing:
                saved = _read()
                saved.pop(key, None)
                _write(saved if provider is None else {**saved, key: provider})
        except (OSError, ValueError) as e:
            return ProvidersUnsaved(f"{type(e).__name__}: {e}")
        return None

    return run


def save_provider(provider: Provider):
    return _keep(provider.id, provider)


def forget_provider(key: str):
    return _keep(key, None)
