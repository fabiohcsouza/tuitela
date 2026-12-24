"""Chat state."""

from __future__ import annotations

from dataclasses import field
from operator import attrgetter
from pathlib import Path
from typing import Any, TypeVar

from pydantic_ai_harness.planning import PlanItem

from tuitela import Field, ListState, Model

from ..agent.config import MODEL, MODELS, ROOT
from ..agent.home import HOME, general_dir
from ..agent.mailbox import Mailbox
from ..agent.notes import Note
from ..agent.prices import Limits
from ..agent.providers import Provider, provider_of

WORKING = "Working"
IDLE = "Idle"
NEEDS_INPUT = "Needs input"  # it asked for a permission or an answer, and waits
REVIEW = "Ready for review"  # it finished while you were elsewhere, or it changed files you have not looked at
FAILED = "Failed"

RUNNING, DONE, BROKEN, STOPPED = "running", "done", "failed", "stopped"  # of a task

T = TypeVar("T", bound="Talk")


def counted(n: int, noun: str) -> str:
    """"1 line", "2 lines", "1,200 lines"."""
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


class Entry(Model):
    role: str  # user, assistant, thinking, tool, read, peer (another chat wrote it), info, error
    text: str
    detail: str = ""
    open: bool = False  # thinking open (click the header or ctrl+o)
    raw: bool = False  # show the content exactly as received (click the bullet or ctrl+r)
    received: str = ""  # full content received, when the screen shows only a summary (tool results)
    call: str = ""  # id of a tool call, which its result names


class Edit(Model):
    """A file the agent changed in this conversation."""

    path: str
    diff: str = ""
    seen: bool = False


class Task(Model):
    """Work beside the answer: a sub-agent, or a command left running in the background."""

    id: str
    name: str  # the sub-agent; "command" for a command
    title: str  # what it was asked to do; the command line
    command: bool = False
    detached: bool = False  # the assistant does not wait for it
    state: str = RUNNING
    steps: tuple[str, ...] = ()  # the tools a sub-agent called
    output: str = ""  # its report; the end of what a command printed
    root: Path = ROOT
    started: float = 0.0  # time.monotonic()
    ended: float = 0.0


class Quest(Model):
    """The goals the assistant goes through by itself, and how far it may go."""

    goals: tuple[str, ...]
    turns: int  # at most
    dollars: float | None  # at most; None: no limit
    mode: str  # of the permissions, while it goes
    cost_before: float = 0.0  # of the conversation, when it began
    used: int = 0  # turns
    met: int = 0  # goals, in their order
    met_in: int = 0  # the turn of the last one met
    going: bool = True
    remembered: Any = field(default_factory=set, compare=False, repr=False)  # "don't ask again", until they end

    @property
    def left(self) -> tuple[str, ...]:
        return self.goals[self.met:]

    def spent(self, cost: float) -> float:
        return cost - self.cost_before


class Prefs(Model):
    """What the screen shows; changed in the settings (f2) and saved between conversations."""

    markdown: bool = True  # format the answers (off: plain text)
    thinking: bool = True  # show the model's thinking
    tools: bool = True  # show tool calls and files read
    header: bool = True  # header at the top: folder, mode, thinking, model and tokens
    sidebar: bool = True  # side panel: session, files and tools
    chats: bool = True  # list of open conversations at the left
    intro: bool = True  # pixel animation when the chat opens
    upkeep: bool = False  # read the conversations that ended, by itself
    compact: bool = False  # agent steps without a blank line between them


class Talk(Model):
    """One conversation: its folder, its agent and what was said. `Chat` is the one on the screen."""

    number: int = 1  # names the conversation while the app is open
    root: Path = ROOT  # the project: the agent's tools work only inside it
    branch: str = ""
    instructions: str = ""  # the file of the project the agent follows (AGENTS.md or CLAUDE.md)
    notes: tuple[Note, ...] = ()  # what the agent remembers, of the project and in general
    model: Any = MODEL  # name (agent/providers.py), or a ready Model (e.g. TestModel in tests)
    effort: str = "low"  # thinking: off, low, medium, high
    mode: str = "read-only"  # harness Permissions: read-only, auto or full
    # what was allowed with "don't ask again"; the harness stores and checks this set
    remembered: Any = field(default_factory=set, compare=False, repr=False)
    asks: tuple = ()  # open requests from the agent: ((id, Ask), ...)
    entries: tuple[Entry, ...] = ()
    history: tuple = ()
    session: str = ""
    title: str = ""  # name given to the conversation (/rename); empty shows the first prompt
    tokens: tuple[int, int] = (0, 0)
    context: int = 0  # tokens the conversation takes in the model's window
    cost: float = 0.0  # dollars spent in this conversation
    edits: tuple[Edit, ...] = ()  # files the agent changed
    plan: tuple[PlanItem, ...] = ()  # the steps the agent wrote for itself
    quest: Quest | None = None  # the goals of /goals
    trace: ListState = ListState()  # every step of the agents, for the debug pane
    tasks: tuple[Task, ...] = ()  # sub-agents and background commands
    mail: Mailbox = field(default_factory=Mailbox, compare=False, repr=False)  # what other conversations wrote
    handed: tuple[tuple[str, str], ...] = ()  # (session, task) of the chats this one gave a task to
    woken: int = 0  # turns started by messages of other conversations since you last wrote
    draft: Field = Field()
    # run
    busy: bool = False
    loading: bool = False  # what was said is still being read: until then nothing is written to its file
    run: int = 0  # no two conversations share a run: it says whose each message of an agent is
    term: Any = None  # TerminalState of the shell pane, in this folder; None until it is first opened
    term_open: bool = False  # the pane is showing
    token: Any = None
    team: Any = None  # DelegationTasks of the answer being written: it can stop one sub-agent
    started: float = 0.0  # time.monotonic() when the answer started (the status line counts the seconds)
    scroll: int = 0
    failed: bool = False  # the last turn ended in an error
    unseen: bool = False  # it finished while another conversation was on the screen

    @property
    def model_name(self) -> str:
        return self.model if isinstance(self.model, str) else type(self.model).__name__

    @property
    def home(self) -> bool:
        """The chat that is always there, apart from the projects."""
        return self.number == HOME

    @property
    def project(self) -> Path:
        """Where what you open from here starts; from home, the folder for what belongs to no project."""
        return general_dir() if self.home else self.root

    @property
    def acting_mode(self) -> str:
        """The permissions in effect: those chosen for the goals while they go."""
        return self.quest.mode if self.quest is not None and self.quest.going else self.mode

    @property
    def allowed(self) -> Any:
        """What you said not to ask again: the goals start with nothing allowed, and what you allow ends with them."""
        return self.quest.remembered if self.quest is not None and self.quest.going else self.remembered

    @property
    def idle(self) -> bool:
        """Not answering, and all of it here: the commands that change the conversation are on."""
        return not (self.busy or self.loading)

    @property
    def running_tasks(self) -> tuple[Task, ...]:
        return tuple(t for t in self.tasks if t.state == RUNNING)

    @property
    def commands(self) -> tuple[Task, ...]:
        """The background commands still running."""
        return tuple(t for t in self.running_tasks if t.command)

    @property
    def status(self) -> str:
        if self.asks:
            return NEEDS_INPUT
        if self.busy:
            return WORKING
        if self.failed:
            return FAILED
        return REVIEW if self.unseen or any(not e.seen for e in self.edits) else IDLE

    @property
    def name(self) -> str:
        """Conversation name: the one given in /rename, otherwise the first prompt."""
        if self.home:
            return self.title or "Home"
        first = next((e.text for e in self.entries if e.role == "user"), "")
        return self.title or first.split("\n")[0] or "New conversation"

    def add(self: T, entry: Entry) -> T:
        return self.set(entries=self.entries + (entry,))

    def replace_last(self: T, entry: Entry) -> T:
        return self.set(entries=self.entries[:-1] + (entry,))


class Chat(Talk):
    """The app: the conversation on the screen (the fields of `Talk`), the others, and what they share."""

    others: tuple[Talk, ...] = ()
    providers: tuple[Provider, ...] = ()  # those added with alt+c, and OpenRouter with the key of the environment
    connecting: str = ""  # the provider just added, until its list of models comes
    models: tuple[tuple[str, str], ...] = MODELS  # replaced by the lists of the providers when they arrive
    limits: Any = field(default_factory=dict)  # model -> Limits
    prefs: Prefs = Prefs()
    tidying: bool = False  # the conversations that ended are being read
    reviewed: Any = None  # the `Reviewed` whose changes to the notes wait for you
    tended: frozenset = frozenset()  # projects whose conversations were read by themselves since the chat opened
    ask_seq: int = 0
    run_seq: int = 0  # the last run given out; it only goes up, so a closed conversation never lends its run
    closed: frozenset = frozenset()  # collapsed side panel sections
    menu: int = 0  # item marked in the popup; -1 closes the file popup
    prompts: tuple[str, ...] = ()
    hist_pos: int = -1
    benches: tuple = ()  # Bench of each project whose files were opened
    bench_open: bool = False  # the files show beside the conversation
    debugging: bool = False  # the debug pane is showing
    focused: bool = False  # focus mode: only the conversation, without what surrounds it
    intro: bool = False  # the opening animation is playing (True at startup)

    @property
    def known(self) -> Limits:
        """The window and the prices of the model of this conversation."""
        return self.limits.get(self.model_name, Limits())

    @property
    def talks(self) -> tuple[Talk, ...]:
        """Every open conversation, in the order they were opened."""
        return tuple(sorted((self, *self.others), key=attrgetter("number")))

    @property
    def bench_at(self) -> int:
        """Where in `benches` the one of this conversation's project is; -1 without one."""
        return next((i for i, b in enumerate(self.benches) if b.root == self.project), -1)

    @property
    def bench(self) -> Any:
        i = self.bench_at
        return self.benches[i] if i >= 0 else None

    @property
    def bench_shown(self) -> bool:
        return self.bench_open and self.bench is not None and not self.playing_intro

    @property
    def tree_shown(self) -> bool:
        return self.bench_shown and not self.bench.on_editor

    @property
    def file_marked(self) -> bool:
        return self.tree_shown and self.bench.files.on_file

    @property
    def commands_running(self) -> bool:
        return any(t.commands for t in self.talks)

    @property
    def ready(self) -> bool:
        """Can we chat?"""
        return self.can_use(self.model)

    def can_use(self, model: Any) -> bool:
        """A name needs its provider; a ready Model does not."""
        return not isinstance(model, str) or provider_of(model, self.providers) is not None

    @property
    def playing_intro(self) -> bool:
        return self.prefs.intro and self.intro
