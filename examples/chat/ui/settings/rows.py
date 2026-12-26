"""What the settings have: a function for each section, which gives its rows from what is in effect now."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from typing import Any

from tuitela import Change, fx

from ...agent.config import EFFORTS, MODES, TERMINAL, WEB
from ...agent.grants import COMMAND, Grant, command_error, runs_code
from ...agent.hooks import HOOKS_FILE
from ...agent.library import AGENTS, RULES, SKILLS, Switch, path_of
from ...agent.notes import Note
from ...agent.project import OWN_INSTRUCTIONS
from ...agent.providers import PRESETS
from ...agent.reads import READ, SECRETS, TEMPLATES
from ...agent.roster import ASSISTANT, HOME_CHAT
from ...agent.servers import Server, save_server, switched
from ..bench.update import cmd_edit
from ..commands import PREFS, cmd_rename, setting_changed
from ..connect import OTHER, OTHER_ACP, note, pick_model, pick_provider, usable
from ..crew import model_of, short_model
from ..env import manage_variable, new_variable
from ..fetched import ask_address, bring_mine
from ..grants import ask_removal, new_grant, new_read_rule
from ..library import manage_one, new_one, switch_one
from ..mode import set_mode
from ..notes import EVERY, new_note, open_note, where
from ..own import THIS, open_own
from ..roles import ROLES, SAME, pick_role, role_model, role_problem
from ..servers import SUGGESTED, manage_server, new_server
from ..state import RESUMES, Chat
from ..tasks import unpicked_model
from ..tools import switch_tool
from .page import PROVIDERS, SECTIONS, open_settings


@dataclass(frozen=True)
class Line:
    """One setting. `on` draws a switch, `button` a button with its text; `run(m)` is what either does. A switch can
    have a button of its own beside it (`more`, "Edit")."""

    key: str
    label: str
    help: str = ""
    run: Callable[[Chat], Any] | None = None
    on: bool | None = None
    button: str = ""
    more: Callable[[Chat], Any] | None = None
    waits: bool = False  # not while the agent answers


@dataclass(frozen=True)
class Group:
    title: str
    lines: tuple[Line, ...]


# ---------------------------------------------------------------- general


def switch_pref(m: Chat, *, name: str):
    return setting_changed(m, Change(name, not getattr(m.prefs, name)))


def pref(m: Chat, name: str) -> Line:
    label, about = next((label, about) for key, label, about in PREFS if key == name)
    return Line(name, label, about, partial(switch_pref, name=name), on=getattr(m.prefs, name))


def cmd_theme(m: Chat):
    return m, fx.pick_theme()


def cmd_look(m: Chat):
    """alt+l: the theme, the borders and how each widget is drawn. Kept between uses."""
    return m, fx.pick_look()


def general(m: Chat) -> Iterator[Group]:
    yield Group("This conversation", (
        Line("name", "Name", m.name, cmd_rename, button="Rename"),
        choice(m, "mode", "Permissions", MODES, waits=False),
    ))
    shown = tuple(pref(m, key) for key, _, _ in PREFS if key != "upkeep")
    yield Group("On the screen", (Line("theme", "Theme", "the colors", cmd_theme, button="Choose"),
                                  Line("look", "Look", "borders, tabs, fields, spinner…", cmd_look, button="Open"),
                                  *shown))
    yield Group("Chats that Home opens", (handed_line(m),))
    yield Group("Limits of a task", tuple(limit_line(m, field) for field in LIMITS))
    now = m.prefs.resume
    yield Group("When the app opens again", (
        Line("resume", "Agents that were working", dict(RESUMES).get(now, ""), choose_resume, button=f"{now} ▾"),
    ))


def choose_resume(m: Chat):
    rows = [(name, name, about) for name, about in RESUMES]
    return m, fx.find(rows, title="Agents that were working", on_pick=chose_resume)


def chose_resume(m: Chat, value: str):
    return setting_changed(m, Change("resume", value))


def choice(m: Chat, field: str, label: str, options: tuple[tuple[str, str], ...], *, waits: bool = True) -> Line:
    now = m.acting_mode if field == "mode" else getattr(m, field)
    return Line(field, label, dict(options)[now], partial(choose, field=field, label=label, options=options),
                button=f"{now} ▾", waits=waits)


def choose(m: Chat, *, field: str, label: str, options: tuple[tuple[str, str], ...]):
    rows = [(name, name, about) for name, about in options]
    return m, fx.find(rows, title=label, on_pick=partial(chosen, field=field))


def chosen(m: Chat, value: str, *, field: str):
    if field == "handed_mode":
        return setting_changed(m, Change(field, value))
    return set_mode(m, value) if field == "mode" else m.set(**{field: value})


def handed_line(m: Chat) -> Line:
    """The most a chat that Home opens to edit can do: the agent of Home cannot ask for more."""
    now = m.prefs.handed_mode
    return Line("handed mode", "Permissions to edit", dict(MODES).get(now, "not a mode: read-only"),
                partial(choose, field="handed_mode", label="Chats that Home opens to edit", options=MODES),
                button=f"{now} ▾")


LIMITS = {  # Prefs field: (label, help, choices)
    "turn_requests": ("Requests of a stretch", "then it goes on by itself", (25, 50, 100, 200, 500)),
    "task_dollars": ("Money of a task", "then it stops and waits; 0: no limit of money", (0, 1, 2, 5, 10, 25)),
    "task_tokens": ("Tokens of a task", "input and output, sub-agents too; then it stops and waits",
                    (5_000_000, 10_000_000, 20_000_000, 50_000_000, 100_000_000)),
}


def limit_line(m: Chat, field: str) -> Line:
    label, about, _ = LIMITS[field]
    return Line(field, label, about, partial(choose_limit, field=field), button=f"{getattr(m.prefs, field):,} ▾")


def choose_limit(m: Chat, *, field: str):
    label, about, values = LIMITS[field]
    rows = [(f"{value:,}", str(value), about) for value in values]
    return m, fx.find(rows, title=label, on_pick=partial(chosen_limit, field=field))


def chosen_limit(m: Chat, value: str, *, field: str):
    return setting_changed(m, Change(field, int(value)))


# ---------------------------------------------------------------- permissions


def grant_line(grant: Grant) -> Line:
    where = THIS if grant.project else EVERY
    about = " · runs the project's code, which can read and change files" if runs_code(grant.pattern) else ""
    if command_error(grant.pattern):
        about = " · not in effect: it keeps asking"
    return Line(f"grant {grant.project}:{grant.pattern}", grant.pattern, where.lower() + about,
                partial(ask_removal, grant=grant), button="Remove")


def permissions(m: Chat) -> Iterator[Group]:
    mine = (g for g in m.config.grants if g.kind == COMMAND and g.project in ("", str(m.root)))
    yield Group("Tests, builds, git status and git log that run without asking", (
        Line("new command", "Allow a command", "such as uv run pytest; anything else keeps asking", new_grant,
             button="Add"),
        *map(grant_line, mine)))
    yield from read_rules(m)


def rule_line(rule: Grant) -> Line:
    where = THIS if rule.project else EVERY
    return Line(f"read {rule.project}:{rule.verdict}:{rule.pattern}", f"{rule.verdict} {rule.pattern}", where.lower(),
                partial(ask_removal, grant=rule), button="Remove")


def read_rules(m: Chat) -> Iterator[Group]:
    mine = (g for g in m.config.grants if g.kind == READ and g.project in ("", str(m.root)))
    yield Group("What the agents may read, in every mode, from your next message on", (
        Line("new read rule", "New read rule", "deny, ask or allow reading a path or a name", new_read_rule,
             button="Add"),
        *map(rule_line, mine)))
    yield Group("The read rules you start with; yours go before them", (
        Line("default deny", "Denied: secrets", ", ".join(SECRETS)),
        Line("default allow", "Allowed: their templates", ", ".join(TEMPLATES))))


# ---------------------------------------------------------------- model


def change_model(m: Chat):
    rows = usable(m, own=m.home)
    return (m, pick_model(rows)) if rows else open_settings(m, section=PROVIDERS)


def model(m: Chat) -> Iterator[Group]:
    yield Group("This conversation", (
        Line("model", "Model", m.model_name, change_model, button=f"{short_model(m.model_name)} ▾", waits=True),
        choice(m, "effort", "Thinking", EFFORTS),
    ))
    yield Group("For each kind of work, in every conversation", tuple(
        role_line(m, role, label, about) for role, label, about in ROLES))


def role_line(m: Chat, role: str, label: str, about: str) -> Line:
    name = role_model(m, role)
    return Line(role, label, role_problem(m, role) or about, partial(pick_role, role=role),
                button=f"{short_model(name) if name else SAME} ▾")


def providers(m: Chat) -> Iterator[Group]:
    mine = {p.id for p in m.providers}
    known = {**PRESETS, **{p.id: p for p in m.providers}}
    lines = [Line(key, p.name, note(m, p) or p.url, partial(pick_provider, key=key),
                  button="Edit" if key in mine else "Connect") for key, p in known.items()]
    lines.append(Line(OTHER, "Another provider", "any service compatible with OpenAI or Anthropic",
                      partial(pick_provider, key=OTHER), button="Connect"))
    lines.append(Line(OTHER_ACP, "Another agent", "any program that speaks ACP, the Agent Client Protocol",
                      partial(pick_provider, key=OTHER_ACP), button="Connect"))
    yield Group("Who answers", tuple(lines))


# ---------------------------------------------------------------- agents, skills and rules


def shelf_line(m: Chat, kind: str, name: str, about: str, switch: Switch) -> Line:
    """On or off for this project, with a button for the rest."""
    this = {"kind": kind, "name": name, "switch": switch}
    return Line(f"{kind} {name}", name, about, partial(switch_one, **this), on=switch.on(m.root),
                more=partial(manage_one, **this))


def main_line(name: str, label: str, about: str) -> Line:
    changed = " · with your text" if path_of(AGENTS, name).exists() else ""
    return Line(f"{AGENTS} {name}", label, about + changed,
                partial(manage_one, kind=AGENTS, name=name, switch=Switch()), button="Edit")


def from_mine(kind: str) -> Line:
    return Line(f"{kind} mine", "From Claude Code", "your agents, skills and rules of ~/.claude and ~/.agents",
                bring_mine, button="Bring")


def agents(m: Chat) -> Iterator[Group]:
    known = m.config.agents
    yield Group("Sub-agents of the assistant, on or off for this project", (
        Line("new agent", "New agent", "with its own instructions, for a kind of work", partial(new_one, kind=AGENTS),
             button="Add"),
        from_mine(AGENTS),
        *(shelf_line(m, AGENTS, a.name, agent_about(m, a), a.switch) for a in known)))
    yield Group("The ones you talk with", (
        main_line(ASSISTANT, "Assistant", "the instructions it starts from, in every project"),
        main_line(HOME_CHAT, "Home", "the same, of the chat that is always there")))


def agent_about(m: Chat, agent: Any) -> str:
    if agent.member is None:
        return f"does not load: {agent.error}"
    model = short_model(model_of(m, agent.name) or unpicked_model(m, agent.name))
    return " · ".join(part for part in (agent.member.about, model, "with your text" if agent.yours else "") if part)


def skills(m: Chat) -> Iterator[Group]:
    yield Group("Skills: how to do something, with the files it needs", (
        Line("new skill", "New skill", "the assistant reads it when the task fits; you call it with /name",
             partial(new_one, kind=SKILLS), button="Add"),
        Line("skill repository", "From a repository", "you read each one before it is kept", ask_address,
             button="Bring"),
        from_mine(SKILLS)))
    if m.config.skills:
        yield Group("On or off for this project", tuple(
            shelf_line(m, SKILLS, s.name, s.skill.about if s.skill else f"does not load: {s.error}", s.switch)
            for s in m.config.skills))


# ---------------------------------------------------------------- tools and variables


def switch_server(m: Chat, *, server: Server):
    new = switched(server, m.root, on=str(m.root) not in server.projects)
    known = tuple(new if s == server else s for s in m.config.servers)  # at once: the disk answers later
    return m.set(config=m.config.set(servers=known)), save_server(new, server)


def server_line(m: Chat, server: Server) -> Line:
    return Line(f"server {server.name}", server.name, server.target, partial(switch_server, server=server),
                on=str(m.root) in server.projects, more=partial(manage_server, old=server, known=m.config.servers))


def tools(m: Chat) -> Iterator[Group]:
    known = m.config.servers
    yield Group("This conversation", (
        Line("web", "Web search", "DuckDuckGo; it asks before each search", partial(switch_tool, name=WEB),
             on=WEB not in m.off, waits=True),
        Line("terminal", "Read the terminal", "what is in the pane of f3; it never types there",
             partial(switch_tool, name=TERMINAL), on=TERMINAL not in m.off, waits=True)))
    yield Group("MCP servers, on or off for this project", (
        *(server_line(m, s) for s in known),
        Line("new server", "New server", "more tools, from a program or an address", partial(new_server, known=known),
             button="Add")))
    taken = {s.name for s in known}
    ready = tuple(Line(f"suggested {s.name}", s.name, about, partial(new_server, known=known, like=s), button="Add")
                  for s, about in SUGGESTED if s.name not in taken)
    if ready:
        yield Group("Ready to add", ready)


def env(m: Chat) -> Iterator[Group]:
    known = m.config.variables
    lines = [Line("new variable", "New variable", "a token or a setting for the commands of the agent",
                  partial(new_variable, known=known), button="Add")]
    lines += [Line(f"variable {v.project}:{v.name}", v.name,
                   f"{v.about} · {(THIS if v.project else EVERY).lower()}{'' if v.hidden else ' · not secret'}",
                   partial(manage_variable, old=v, known=known), button="Edit") for v in known]
    yield Group("For the commands of the agent", tuple(lines))


# ---------------------------------------------------------------- what the agent reads


def own(name: str, *, about: tuple[str, str]) -> tuple[Line, ...]:
    kind = "hooks" if name == HOOKS_FILE else "instructions"
    return tuple(Line(f"{kind} {place.split()[0].lower()}", place, text, partial(open_own, where=place, name=name),
                      button="Open") for place, text in zip((THIS, EVERY), about, strict=True))


def rules(m: Chat) -> Iterator[Group]:
    yield Group("Yours, from your next message on", own(OWN_INSTRUCTIONS, about=(
        "what the assistant and its sub-agents follow here", "the same, wherever you open the chat")))
    yield Group("Rules: one subject each, on or off for this project", (
        Line("new rule", "New rule", "what every agent follows, such as how to write a commit",
             partial(new_one, kind=RULES), button="Add"),
        from_mine(RULES),
        *(shelf_line(m, RULES, r.name, r.about, r.switch) for r in m.config.rules)))
    if m.instructions:
        yield Group("In the repository", (
            Line("project instructions", m.instructions, "of the project, for every agent that works in it",
                 partial(cmd_edit, name=m.instructions), button="Open"),))
    yield Group("Hooks: Python that runs around each tool and turn, as your user", own(HOOKS_FILE, about=(
        "only when the agent works here", "wherever you open the chat")))


def note_line(n: Note) -> Line:
    return Line(f"note {where(n)} {n.name}", n.name, where(n), partial(open_note, note=n), button="Open")


def memory(m: Chat) -> Iterator[Group]:
    yield Group("Notes the agent reads in later conversations", (
        Line("new note", "New note", "what the assistant should remember", new_note, button="Add"),
        *map(note_line, m.notes)))
    if m.config.archived:
        yield Group("Archived", tuple(map(note_line, m.config.archived)))
    yield Group("Upkeep", (pref(m, "upkeep"),))


# ---------------------------------------------------------------- all of them

BUILD: dict[str, Callable[[Chat], Iterator[Group]]] = dict(zip(SECTIONS, (
    general, permissions, model, providers, agents, skills, rules, tools, env, memory), strict=True))


def shown(m: Chat) -> tuple[Group, ...]:
    """The rows on the screen: those of the open section or, with something in the search, the ones of any section
    that have it."""
    words = m.config.query.value.lower().split()
    if not words:
        return tuple(BUILD[m.config.section](m))
    found = []
    for section, build in BUILD.items():
        lines = tuple(line for group in build(m) for line in group.lines
                      if all(w in f"{section} {group.title} {line.label} {line.help}".lower() for w in words))
        if lines:
            found.append(Group(section, lines))
    return tuple(found)
