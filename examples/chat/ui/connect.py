"""The providers, which the settings list (alt+c), each with a form for its key, and for its address when it is not one
of the known ones."""

from __future__ import annotations

from dataclasses import replace
from functools import partial

from tuitela import Form, FormItem, FormState, Modal, Model, Viewport, fx

from ..agent.models import ModelsFailed, ModelsLoaded, fetch_models
from ..agent.providers import (
    ACP,
    ANTHROPIC_API,
    ENV_KEY,
    KEYS_AT,
    OLLAMA,
    OPENAI_API,
    PART,
    PRESETS,
    Provider,
    command_error,
    forget_provider,
    is_agent,
    join_model,
    provider_id,
    save_provider,
    split_model,
    url_error,
)
from ..agent.store import save_model
from ..agent.vault import Unsaved
from .settings.page import PROVIDERS, failed, open_settings
from .state import Chat, Entry, counted

FORM_WIDTH = 66
MAX_NAME = 30
KEY_CHARS = r"[!-~]"  # a key has no spaces: the line break that comes with a paste stays out
OTHER, OTHER_ACP = "other", "other agent"  # the space: no provider has this id
CHANGE, REMOVE, LEAVE = "Change", "Remove", "Close"
HOME_NEEDS = "Home needs the tools of the chat, which another agent has not: open a chat with ctrl+n"
AGENT_NOTE = ("another agent answers here, with its own tools: it asks before it writes and runs, as the mode of the "
              "chat says, and reads files by itself. The skills, hooks, MCP servers and sub-agents here stay out")
KEYS = "tab next field · enter connect · esc cancel"


class ConnectForm(Model):
    title: str
    form: FormState


def form_view(c: ConnectForm):
    with Modal(title=c.title, subtitle=KEYS, width=FORM_WIDTH):
        yield Viewport(Form(c.form, on_submit=submitted), grow=1)


def submitted(c: ConnectForm, values: dict):
    return c, fx.pop(values)


def name_error(name: str, *, taken: tuple[str, ...]) -> str | None:
    key = provider_id(name)
    if not key:
        return "use letters or numbers"
    return "there is already one with this name" if key in taken else None


def items(m: Chat, p: Provider) -> tuple[FormItem, ...]:
    """What to ask: the key of a known service, the address of a local one, the command of an agent, everything of
    another (without an id: a new one). The address and the name start as they are; the key never shows again."""
    taken = (*PRESETS, OTHER, *(o.id for o in m.providers))
    name = FormItem("name", "Name", required=True, max_length=MAX_NAME, placeholder="My gateway",
                    validate=partial(name_error, taken=taken))
    asked = agent_items(p) if p.is_agent else service_items(p)
    return asked if p.id else (name, *asked)


def agent_items(p: Provider) -> tuple[FormItem, ...]:
    return (FormItem("url", "Command", required=True, validate=command_error, value=p.url, placeholder="codex-acp",
                     hint="starts a program that speaks ACP; install it and sign in to it first"),
            FormItem("keyring", "Let it use the keyring of the system", "switch", value=p.keyring,
                     hint="its login may be there, and so may other passwords of yours"))


def service_items(p: Provider) -> tuple[FormItem, ...]:
    preset = p.id in KEYS_AT
    hint = "empty keeps the one saved" if p.key else "empty when the service asks for none"
    key = FormItem("key", "API key", password=True, allowed=KEY_CHARS, required=preset,
                   hint=f"get one at {KEYS_AT[p.id]}" if preset else hint)
    url = FormItem("url", "Address", required=True, validate=url_error, value=p.url,
                   placeholder="https://example.com/v1", hint="of its API")
    api = FormItem("api", "Compatible with", "choice", options=(OPENAI_API, ANTHROPIC_API),
                   value=p.api)
    if p.id in KEYS_AT:
        return (key,)
    return (url,) if p.id == OLLAMA else (api, url, key)


def open_form(m: Chat, p: Provider):
    form = FormState(items(m, p), submit="Connect")
    name = p.name or ("another agent" if p.is_agent else "another provider")
    return m, [fx.push(ConnectForm(f"Connect {name}", form), form_view,
                       on_close=partial(connected, p=p), modal=True), fx.focus("form")]


def connected(m: Chat, values: dict | None = None, *, p: Provider):
    """The form closed: without values it was cancelled."""
    if values is None:
        return m
    p = p if p.id else replace(p, id=provider_id(values["name"]), name=values["name"].strip())
    p = replace(p, url=values.get("url", p.url).strip(), key=values.get("key") or p.key, api=values.get("api", p.api),
                keyring=values.get("keyring", p.keyring), from_env=False)
    others = tuple(o for o in m.providers if o.id != p.id)
    return m.set(providers=(*others, p), connecting=p.id), [save_provider(p), fetch_models(p)]


# ---------------------------------------------------------------- the list


def note(m: Chat, p: Provider) -> str:
    mine = next((o for o in m.providers if o.id == p.id), None)
    if mine is None:
        return ""
    return f"key from {ENV_KEY}" if mine.from_env else "✓ connected"


def pick_provider(m: Chat, key: str):
    if key in (OTHER, OTHER_ACP):
        return open_form(m, Provider("", "", "", api=ACP if key == OTHER_ACP else OPENAI_API))
    mine = next((p for p in m.providers if p.id == key), None)
    if mine is None or mine.from_env:
        return open_form(m, PRESETS[key])
    return m, fx.choose(mine.url, (CHANGE, REMOVE, LEAVE), title=mine.name, on_pick=partial(manage, p=mine))


def manage(m: Chat, option: str, *, p: Provider):
    if option == CHANGE:
        return open_form(m, p)
    if option == REMOVE:
        what = p.name if p.is_agent else f"{p.name} and its key"
        return m, fx.confirm(f"Remove {what} from this computer?", title="Remove the provider",
                             yes="Remove", danger=True, on_yes=partial(removed, p=p))
    return m


def removed(m: Chat, *, p: Provider):
    m = m.set(providers=tuple(o for o in m.providers if o.id != p.id), models=models_but(m, p.id))
    return m, [forget_provider(p.id), fx.toast(f"{p.name} removed", "success")]


# ---------------------------------------------------------------- what comes back


def models_loaded(m: Chat, msg: ModelsLoaded):
    """The list of one provider takes the place of what was known of it. After alt+c, a conversation whose model
    has nobody to answer picks one of the new ones."""
    m = m.set(models=tuple(sorted((*models_but(m, msg.provider), *msg.models))), limits={**m.limits, **msg.limits})
    if m.connecting != msg.provider:
        return m
    m = m.set(connecting="")
    done = fx.toast(f"connected: {counted(len(msg.models), 'model')}", "success")
    return m, [done] if m.ready else [done, pick_model(msg.models)]


def models_but(m: Chat, provider: str) -> tuple[tuple[str, str], ...]:
    return tuple(row for row in m.models if split_model(row[0])[0] != provider)


def pick_model(rows: tuple[tuple[str, str], ...]):
    return fx.find([(name, name, about) for name, about in rows], title="Model", on_pick=use_model)


def usable(m: Chat, *, own: bool = False) -> tuple[tuple[str, str], ...]:
    """(name, about) of the models that a provider you added answers for. `own`: without the other agents, for a work
    of the chat itself."""
    return tuple(row for row in m.models if (not m.lack(row[0]) if own else m.can_use(row[0])))


def need_model(m: Chat):
    """Nobody answers for the model of the conversation: pick another, or connect the first provider."""
    rows = usable(m, own=m.home)
    return (m, pick_model(rows)) if rows else open_settings(m, section=PROVIDERS)


def use_model(m: Chat, name: str):
    """The chat that is always there opens with the app, maybe before any provider: a model it cannot use gives way.
    Another agent is not what the app opens with while there is a provider: Home could not answer."""
    agent = is_agent(name, m.providers)
    if m.home and agent:
        return m.add(Entry("error", HOME_NEEDS))
    others = tuple(t.set(model=name) if t.home and not agent and m.lack(t.model) else t for t in m.others)
    m = m.set(model=name, others=others).add(Entry("info", f"model: `{name}`"))
    if agent:
        m = m.add(Entry("info", AGENT_NOTE))
    return m, None if agent and not all(p.is_agent for p in m.providers) else save_model(name)


def models_failed(m: Chat, msg: ModelsFailed):
    p = next((o for o in m.providers if o.id == msg.provider), None)
    m = m.set(connecting="" if m.connecting == msg.provider else m.connecting)
    if p is None:  # removed meanwhile
        return m
    then = "alt+c changes it" if msg.refused else f"type a name: /model {join_model(p.id, 'name')}"
    return failed(m, f"{p.name}: could not list the models ({msg.error}); {then}")


def unsaved(m: Chat, msg: Unsaved):
    then = ", so they last until the chat closes" if msg.part == PART else ""
    return failed(m, f"could not save the {msg.part}{then} ({msg.error})")
