"""Opening the settings, leaving them, and coming back from a file they opened to the row where you were."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from tuitela import Field, Model, fx

from ...agent.env import Variable, variables
from ...agent.grants import Grant, load_grants
from ...agent.library import Rule, every_rule, path_of
from ...agent.notes import Note, notes_of
from ...agent.project import look
from ...agent.prompts import Listed as Prompt
from ...agent.prompts import every_listed
from ...agent.roster import Listed as Agent
from ...agent.roster import every_member
from ...agent.servers import Server, servers
from ...agent.skills import Listed as Skill
from ...agent.skills import every_skill
from ..state import Chat, Entry

GENERAL, PERMISSIONS, MODEL, PROVIDERS, AGENTS, SKILLS, RULES, PROMPTS, TOOLS, VARIABLES, MEMORY = (
    "General", "Permissions", "Model", "Providers", "Agents", "Skills", "Rules", "Prompts", "Tools", "Variables",
    "Memory")
# the row that gets the keys when a section opens
FIRST = {GENERAL: "name", PERMISSIONS: "new command", MODEL: "model", PROVIDERS: "openrouter",
         AGENTS: "new agent", SKILLS: "new skill", RULES: "instructions this", PROMPTS: "prompt agents assistant",
         TOOLS: "web",
         VARIABLES: "new variable", MEMORY: "new note"}
SECTIONS = tuple(FIRST)
ROW = "setting"  # the keys of the controls: (ROW, name of the row)
BAR, QUERY = "settings sections", "config.query"  # where the keys go: the list of sections, the search


class Config(Model):
    """The settings while they are open, with what they show from the disk."""

    section: str = GENERAL
    query: Field = Field()
    row: str = ""  # the last one used
    away: Path | None = None  # the file a row opened in the editor: the settings wait for it to close
    talk: int = 0  # the conversation it was opened from
    bench: bool = False  # the files were showing before it
    variables: tuple[Variable, ...] = ()
    servers: tuple[Server, ...] = ()
    archived: tuple[Note, ...] = ()
    agents: tuple[Agent, ...] = ()
    skills: tuple[Skill, ...] = ()
    rules: tuple[Rule, ...] = ()
    prompts: tuple[Prompt, ...] = ()  # each with whether it is yours, and how it is
    grants: tuple[Grant, ...] = ()  # the permissions kept between conversations
    errors: tuple[tuple[str, str], ...] = ()  # (section, what could not be read)


def read_again(m: Chat) -> Chat:
    """What the open settings show, as it is on the disk now. A few small files: fast enough for the update."""
    if m.config is None:
        return m
    errors: list[tuple[str, str]] = []

    def read(section: str, what: str, fn: Callable[[], tuple]) -> tuple:
        try:
            return fn()
        except (OSError, ValueError) as e:
            errors.append((section, f"could not read the {what}: {type(e).__name__}: {e}"))
            return ()

    def of_this_folder() -> tuple:
        return variables(m.root)

    def in_the_archive() -> tuple:
        return notes_of(m.root, archived=True)

    found: dict[str, Any] = {"variables": read(VARIABLES, "variables", of_this_folder),
                             "servers": read(TOOLS, "servers", servers),
                             "archived": read(MEMORY, "archived notes", in_the_archive),
                             "agents": read(AGENTS, "agents", every_member),
                             "skills": read(SKILLS, "skills", every_skill),
                             "rules": read(RULES, "rules", every_rule),
                             "prompts": read(PROMPTS, "prompts", every_listed),
                             "grants": read(PERMISSIONS, "permissions", load_grants)}
    return m.set(config=m.config.set(**found, errors=tuple(errors)), **look(m.root))


def open_settings(m: Chat, *, section: str = GENERAL, row: str = ""):
    """Show one section, with the keys on one of its rows."""
    config = (m.config or Config()).set(section=section, query=Field(), away=None)
    return read_again(m.set(config=config)), fx.focus((ROW, row or FIRST[section]))


def cmd_settings(m: Chat):
    """f2: the settings, or back to them from the file they opened."""
    return come_back(m) if waiting(m) else open_settings(m)


def cmd_memory(m: Chat, _arg: str = ""):
    """/memory: what the agent remembers."""
    return open_settings(m, section=MEMORY)


def cmd_agents(m: Chat, _arg: str = ""):
    """/agents: who works in the chat."""
    return open_settings(m, section=AGENTS)


def cmd_skills(m: Chat, _arg: str = ""):
    """/skills: what the agents know how to do."""
    return open_settings(m, section=SKILLS)


def cmd_prompts(m: Chat, _arg: str = ""):
    """/prompts: what the agents are told."""
    return open_settings(m, section=PROMPTS)


def failed(m: Chat, text: str):
    """An error stays in the conversation; the settings, which are over it, show it too."""
    m = m.add(Entry("error", text))
    return (m, fx.toast(text, "error")) if m.configuring else m


def changed(m: Chat, change: Callable[[], Any], what: str):
    """The conversation after a change to your files. They are small: fast enough for the update."""
    try:
        change()
    except (OSError, ValueError) as e:
        return failed(m, f"could not change {what}: {type(e).__name__}: {e}")
    return read_again(m.set(**look(m.root)))


def close_settings(m: Chat):
    return m.set(config=None), fx.focus("draft")


# ---------------------------------------------------------------- the editor


def going_to(m: Chat, path: Path, files: bool) -> Chat:
    """A file opens in the editor: the open settings wait for it, out of sight. `files`: they were showing."""
    if not m.configuring:
        return m
    return m.set(config=m.config.set(away=path, talk=m.number, bench=files))


def waiting(m: Chat) -> bool:
    """The settings wait for the file that is open here."""
    return m.config is not None and m.config.away is not None and m.config.talk == m.number


def come_back(m: Chat):
    """The settings again, on the row that opened the file."""
    config = m.config
    m = m.set(bench_open=config.bench, tasks_open=m.tasks_open and not config.bench, config=config.set(away=None))
    m = read_again(m)
    back = fx.focus((ROW, config.row or FIRST[config.section]))
    wrong = next((p for p in m.config.prompts
                  if p.error and path_of(p.prompt.kind, p.prompt.name) == config.away), None)
    if wrong is None:
        return m, back
    return m, [back, fx.toast(f"{wrong.prompt.label} is not used: {wrong.error}", "error")]
