"""What the agent reads to answer about the chat itself (app_help). It is made when asked, from what the app uses: the
lists of shortcuts and commands, the rows of the settings, the modes, and the chapter of the chat in the README."""

from __future__ import annotations

import re
from importlib.metadata import version
from pathlib import Path

from explorer.update import update as explorer_update

from ..agent.basic import BASIC
from ..agent.config import EFFORTS, MODES
from ..agent.guardrails import IRREVERSIBLE
from ..agent.home import general_dir
from ..agent.hooks import HOOKS_FILE
from ..agent.library import OWN, SKILL_FILE, SWITCHES
from ..agent.project import INSTRUCTION_FILES, OWN_INSTRUCTIONS
from ..agent.store import state_dir
from ..agent.tree.place import trees_dir
from ..agent.vault import AUTH_FILE
from .bench.view import FILE_KEYS
from .commands import COMMANDS, MENU_KEYS, SHORTCUTS
from .config import SIDE_CHAT_KEY
from .env import KEYS as FORM_KEYS
from .fetched import KEYS as FETCHED_KEYS
from .palette import OPTIONS
from .question import MANY_KEYS, ONE_KEYS
from .settings.page import PROVIDERS, SECTIONS, TOOLS, Config, read_again
from .settings.rows import BUILD, Line
from .settings.update import settings
from .side.view import KEYS as AGENT_KEYS
from .side.view import SIDE_KEYS
from .state import Chat
from .tidy import KEYS as TIDY_KEYS
from .update import update
from .usage import KEYS as USAGE_KEYS

README = Path(__file__).resolve().parents[3] / "README.md"
CHAPTER, AFTER_CHAPTER = "**Chat** (", "**Games**"
MOST = 12_000  # characters of one answer
UNKNOWN = "Nothing about {topic!r} here. If another word finds nothing either, tell the user that you do not know."
# the keys of each place that is not the conversation
PLACES = (
    ("the / and @ popup", MENU_KEYS),
    ("the files of the project", FILE_KEYS),
    # its "e" is taken by the chat's own, which is in SHORTCUTS
    ("the tree of those files, too", tuple(p for p in explorer_update.bindings() if p[0] != "e")),
    ("the settings window", tuple(settings.bindings())),
    ("a question of the assistant, one answer", ONE_KEYS),
    ("a question of the assistant, many answers", MANY_KEYS),
    ("the changes /tidy proposes", TIDY_KEYS),
    ("the skills of a repository", FETCHED_KEYS),
    ("the usage report (/usage)", USAGE_KEYS),
)
SELECTED = "it is copied, and has two buttons: Reply quotes it in the field, Ask in side chat asks about it apart"
HINTS = (("the chat of a sub-agent", AGENT_KEYS), (f"the side chat ({SIDE_CHAT_KEY})", SIDE_KEYS),
         ("a form, such as that of a variable (alt+v)", FORM_KEYS),
         ("any text selected with the mouse", SELECTED))
ARROWS = {"↑": "up", "↓": "down", "←": "left", "→": "right"}


def key_names(label: str) -> tuple[str, ...]:
    """The keys a label of a list stands for: "alt+↑/↓" is alt+up and alt+down."""
    if label == "1-9":
        return tuple("123456789")
    first, *rest = label.split("/") if len(label) > 1 else [label]
    head = first.rpartition("+")[0]
    names = [first, *(f"{head}+{part}" if head else part for part in rest)]
    return tuple("".join(ARROWS.get(c, c) for c in name) for name in names)


def only_when() -> dict[str, str]:
    """The keys of the conversation that work only in a state, as their shortcuts were declared."""
    found = {}
    for rule in update._keys:  # the App has no public list of the conditions
        when, unless = rule.given
        told = " ".join(f"{word} {name}" for word, name in (("when", when), ("unless", unless)) if name)
        found.update(dict.fromkeys(rule.keys, told))
    found.pop("ctrl+c", None)  # idle, it is the App's key to quit
    return found


def shortcuts(_m: Chat) -> list[str]:
    conditions = only_when()
    lines = ["In the conversation:"]
    for key, about in SHORTCUTS:
        told = sorted({conditions[name] for name in key_names(key) if conditions.get(name)})
        lines.append(f"- {key}: {about}" + (f" (shortcut only {', '.join(told)})" if told else ""))
    lines.append("ctrl+p lists every option; these have a key there:")
    lines += [f"- {key}: {name}, {about}" for _, options in OPTIONS for name, about, key in options if key]
    for place, pairs in PLACES:
        lines += [f"In {place}:", *(f"- {key}: {about}" for key, about in pairs)]
    return lines + [f"In {place}: {hint}" for place, hint in HINTS]


def commands(m: Chat) -> list[str]:
    return [
        "Commands typed in the field:",
        *(f"- /{c.name}: {c.help}" + (" (also while the agent answers)" if c.anytime else "") for c in COMMANDS),
        *(f"- /{s.name}: skill of the user, {s.about}" for s in m.skills),
        "Options of ctrl+p, by subject:",
        *(f"- {subject}: {name}, {about}" for subject, options in OPTIONS for name, about, _ in options),
    ]


def setting(section: str, line: Line) -> str:
    """One row and how it is now. Addresses and commands stay out: they can carry a key."""
    hidden = section == PROVIDERS or line.key.startswith("server ")
    state = "" if line.on is None else f" [{'on' if line.on else 'off'}]"
    button = f" [{line.button}]" if line.button else ""
    return f"- {line.label}{state}{button}" + ("" if hidden or not line.help else f": {line.help}")


def settings_rows(m: Chat) -> list[str]:
    m = read_again(m.set(config=Config()))  # a copy: the screen keeps its own
    lines = ["The settings (f2), as they are now:"]
    for section in SECTIONS:
        for group in BUILD[section](m.set(config=m.config.set(section=section))):
            lines += [f"{section} > {group.title}:", *(setting(section, line) for line in group.lines)]
    return lines + [problem for _, problem in m.config.errors]


def permissions(m: Chat) -> list[str]:
    return [
        f"Permission modes (now: {m.acting_mode}). shift+tab switches any time; also /permissions and {TOOLS} in f2.",
        *(f"- {name}: {about}" for name, about in MODES),
        f"Without asking in read-only, only reading and inside the project: {', '.join(BASIC)}, cd.",
        f"Asked in every mode, since they cannot be undone: {', '.join(IRREVERSIBLE)}.",
        "Read rules by path (deny, ask or allow) hold in every mode: see and add them in f2 > permissions.",
        "Thinking (/thinking): " + ", ".join(f"{name} ({about})" for name, about in EFFORTS),
    ]


def files(m: Chat) -> list[str]:
    state, own = state_dir(), state_dir() / OWN
    return [
        "Where the files of the chat are:",
        f"- {state}: its folder; conversations in sessions/, notes in memory/",
        f"- {state / AUTH_FILE}: keys of providers, variables and MCP servers (only the user reads it)",
        f"- {state / 'prefs.json'}: what the screen shows; {state / 'look.json'}: theme and look",
        f"- {state / 'model'}: the model picked last",
        (f"- {own}: {OWN_INSTRUCTIONS} and {HOOKS_FILE} of every project, {SWITCHES}, agents/, rules/, prompts/, "
         f"skills/<name>/{SKILL_FILE}"),
        f"- {general_dir()}: the project for what belongs to none",
        (f"- {trees_dir()}: the git worktrees of chats that edit a project where another chat works; one with work in "
         "it stays when its chat closes, and `git worktree remove` in the project takes it away"),
        f"- in a project: {' or '.join(INSTRUCTION_FILES)}, which the agents follow (now: {m.instructions or 'none'})",
    ]


def guide(_m: Chat) -> list[str]:
    """The chapter of the chat in the README, a paragraph each."""
    try:
        text = README.read_text(encoding="utf-8")
    except OSError:
        return []
    chapter = text.partition(CHAPTER)[2].partition(AFTER_CHAPTER)[0]
    if not chapter:
        return []
    return [p for p in re.split(r"\n\s*\n", CHAPTER + chapter) if not p.startswith(("![", "[Still"))]


TOPICS = {"shortcuts": shortcuts, "commands": commands, "settings": settings_rows, "permissions": permissions,
          "files": files, "guide": guide}


def state_now(m: Chat) -> str:
    return (f"tuitela {version('tuitela')}. This chat: permission mode {m.acting_mode}, model {m.model_name}, "
            f"thinking {m.effort}, folder {m.root}{' (Home)' if m.home else ''}.")


def search(m: Chat, topic: str) -> list[str]:
    """The lines, of any topic, that have all the words."""
    words = topic.lower().split()
    found = []
    for name, lines_of in TOPICS.items():
        lines = [line for line in lines_of(m) if all(w in f"{name} {line}".lower() for w in words)]
        if lines:
            found += [f"[{name}]", *lines]
    return found


def app_help(m: Chat, topic: str) -> str:
    topic = topic.strip().lower()
    if not topic:
        return f"{state_now(m)}\nTopics: {', '.join(TOPICS)}. Or ask with words to search them, in English."
    lines = TOPICS[topic](m) if topic in TOPICS else search(m, topic)
    text = "\n".join(lines) if lines else UNKNOWN.format(topic=topic)
    if len(text) > MOST:
        text = f"{text[:MOST]}\n(cut: ask with more precise words)"
    return f"{state_now(m)}\n{text}"
