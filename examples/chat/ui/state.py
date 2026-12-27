"""Chat state."""

from __future__ import annotations

import time
from dataclasses import field
from operator import attrgetter
from pathlib import Path
from typing import Any, TypeVar

from pydantic_ai_harness.planning import PlanItem

from tuitela import ListState, Model

from ..agent.config import MODEL, MODELS, ROOT, TASK_DOLLARS, TASK_TOKENS, TURN_REQUESTS
from ..agent.home import HOME, general_dir
from ..agent.machine import Machine
from ..agent.mailbox import Mailbox
from ..agent.notes import Note
from ..agent.outbox import Outbox, Queued
from ..agent.prices import Limits
from ..agent.providers import Provider, is_agent, provider_of
from ..agent.roster import SIDE
from ..agent.servers import Server
from ..agent.skills import Skill
from ..agent.store import Prompt
from ..agent.tree.place import project_of
from ..agent.usage import UsedNow
from .config import NO_PROVIDER, OTHER_AGENT
from .draft import Draft

WORKING = "Working"
IDLE = "Idle"
NEEDS_INPUT = "Needs input"  # it asked for a permission or an answer, and waits
REVIEW = "Ready for review"  # it finished while you were elsewhere, or it changed files you have not looked at
FAILED = "Failed"

RUNNING, DONE, BROKEN, STOPPED = "running", "done", "failed", "stopped"  # of a task

ARTIFACT = "artifact"  # role of a message: its name, its title in `detail`, and all of it in `received`

MINUTE = 60
QUIET_AFTER = 3 * MINUTE  # seconds without a sign of an agent at work before the lists say so
HEARD_EVERY = 1.0  # seconds: an answer comes in many pieces, and not each one is noted

ONLY_HOME, A_CHAT = "home", "chat"  # Talk.peers
WRITERS = "", ONLY_HOME, A_CHAT  # from the most to the least trusted
YOU_WROTE: dict[str, Any] = {"woken": 0, "launched": 0, "peers": ""}  # what your word begins again, of a `Talk`

T = TypeVar("T", bound="Talk")


def counted(n: int, noun: str) -> str:
    """"1 line", "2 lines", "1,200 lines"."""
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


def compact(n: int) -> str:
    """330300 -> 330.3K, 1000000 -> 1M."""
    for size, unit in ((1_000_000, "M"), (1_000, "K")):
        if n >= size:
            return f"{n / size:.1f}".removesuffix(".0") + unit
    return str(n)


def lasted(seconds: float) -> str:
    """"42s", "3m59s", "28h48m"."""
    minutes, rest = divmod(int(seconds), MINUTE)
    hours, left = divmod(minutes, MINUTE)
    return f"{hours}h{left:02d}m" if hours else f"{minutes}m{rest:02d}s" if minutes else f"{rest}s"


class Entry(Model):
    role: str  # user, assistant, thinking, tool, read, peer (another chat wrote it), artifact, info, error
    text: str
    detail: str = ""
    open: bool = False  # thinking or artifact open (click the header; ctrl+o for the latest thinking)
    raw: bool = False  # show the content exactly as received (click the bullet or ctrl+r)
    received: str = ""  # full content, when the screen shows only a summary (tool results, a message with big pastes)
    call: str = ""  # id of a tool call, which its result names
    foot: str = ""  # under an answer: who wrote it, in how long


class Edit(Model):
    """A file the agent changed in this conversation."""

    path: str
    diff: str = ""
    seen: bool = False
    made: bool = False  # there was no such file before


class Task(Model):
    """Work beside the answer: a sub-agent, one that works in the background, or a command left running there."""

    id: str
    name: str  # the sub-agent; "command" for a command
    title: str  # what it was asked to do; the command line
    command: bool = False
    model: str = ""  # of a sub-agent
    state: str = RUNNING
    entries: tuple[Entry, ...] = ()  # the chat of a sub-agent, from the work it was given
    output: str = ""  # its report; the end of what a command printed
    root: Path = ROOT
    started: float = 0.0  # time.monotonic()
    ended: float = 0.0
    team: Any = field(default=None, compare=False, repr=False)  # DelegationTasks of the answer that gave the work
    history: tuple | None = None  # of the sub-agent, once you went on talking with it
    run: int = 0  # of the turn you started in its chat
    token: Any = None  # and what stops it, while it goes
    draft: Draft | None = None  # what you were writing in its chat when you closed it; None while it is open
    # of a background task, which no answer waits for
    background: bool = False
    edits: bool = False  # it can change its folder
    ceiling: str = "read-only"  # the mode it was launched with, never above that of the turn that did
    gate: Any = field(default=None, compare=False, repr=False)  # its Gate: the mode of now, never above the ceiling
    guest: bool = False  # launched in a turn another chat started: so is the turn its report starts
    home: bool = False  # and in one a message of Home did
    chats: tuple[str, ...] | None = None  # those that wrote, in such a turn of Home
    files: tuple[str, ...] | None = None  # the only ones it writes; None: not limited
    wakes: bool = False  # an agent launched it, and goes on with the report; else you did
    owed: bool = False  # its report did not come yet


class Report(Model):
    """What a background task answered, until the conversation is idle and its agent can know.

    shortcut: kept in memory: when the app closes before that, the report is on the screen and the agent does not know
    it. Save it with the conversation if people miss it.
    """

    task: str  # its id
    agent: str
    text: str
    outcome: str | None = None  # None: done
    wakes: bool = False
    guest: bool = False
    home: bool = False


class Aside(Model):
    """The chat of a sub-agent, open over the conversation."""

    id: str  # of its task
    draft: Draft = Draft()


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


class Loop(Model):
    """A prompt that runs again and again (/loop)."""

    prompt: str
    every: int  # seconds; 0: the assistant chooses
    dollars: float | None  # at most; None: the model has no price here
    used: int = 0  # turns
    spent: float = 0.0
    cost_before: float = 0.0  # of the conversation, when the turn began
    running: bool = False  # the turn going on is of the loop
    wait: float | None = None  # seconds, as the assistant said in this turn
    why: str = ""
    over: bool = False  # it said there is no more to do
    due: float = 0.0  # time.monotonic() of the next turn
    at: str = ""  # the same, on the clock


RESUME, ASK, OFF = "resume", "ask", "off"  # Prefs.resume: what becomes of the agents the app cut
RESUMES = ((RESUME, "they go on by themselves"), (ASK, "you are asked first"), (OFF, "they wait for you"))
GOING, WAITS, MAIL = "going", "waits", "mail"  # Talk.paused: goes on soon, waits for you, has mail to read


class Prefs(Model):
    """What the screen shows and the models of the kinds of work; changed in the settings (f2) and saved between
    conversations."""

    markdown: bool = True  # format the answers (off: plain text)
    thinking: bool = True  # show the model's thinking
    tools: bool = True  # show tool calls and files read
    header: bool = True  # header at the top: folder, mode, thinking, model and tokens
    sidebar: bool = True  # side panel: session, files and tools
    chats: bool = True  # list of open conversations at the left
    intro: bool = True  # pixel animation when the chat opens
    upkeep: bool = False  # read the conversations that ended, by itself
    compact: bool = False  # agent steps without a blank line between them
    fast_model: str = ""  # of the summaries and /tidy (roles.py); empty: that of the conversation
    agents_model: str = ""  # of the sub-agents without one of their own
    handed_model: str = ""  # of the chats Home opens
    handed_mode: str = "edit"  # the most a chat that Home opens to edit starts with
    turn_requests: int = TURN_REQUESTS  # of one stretch of a task, before it goes on by itself
    task_dollars: float = TASK_DOLLARS  # a task may cost; 0: no limit of money
    task_tokens: int = TASK_TOKENS
    resume: str = RESUME


class Talk(Model):
    """One conversation: its folder, its agent and what was said. `Chat` is the one on the screen."""

    number: int = 1  # names the conversation while the app is open
    root: Path = ROOT  # the project, or a worktree of it: the agent's tools work only inside it
    branch: str = ""
    instructions: str = ""  # the file of the project the agent follows (AGENTS.md or CLAUDE.md)
    notes: tuple[Note, ...] = ()  # what the agent remembers, of the project and in general
    skills: tuple[Skill, ...] = ()  # those you can call with /name
    model: Any = MODEL  # name (agent/providers.py), or a ready Model (e.g. TestModel in tests)
    effort: str = "low"  # thinking: off, low, medium, high
    crew: tuple[tuple[str, str], ...] = ()  # (sub-agent, model) you picked; the assistant chooses for the others
    off: tuple[str, ...] = ()  # tools this conversation goes without: WEB, TERMINAL, or the name of an MCP server
    mode: str = "read-only"  # harness Permissions: read-only, auto or full
    # what was allowed with "don't ask again"; the harness stores and checks this set
    remembered: Any = field(default_factory=set, compare=False, repr=False)
    gate: Any = field(default=None, compare=False, repr=False)  # Gate of the turn that runs
    # task id -> (folder, files) of the background tasks that run: the tools of its agents read it
    claims: Any = field(default_factory=dict, compare=False, repr=False)
    turn_mode: str = ""  # the same, to draw it: a turn another chat started is read-only whatever `mode` says
    asks: tuple = ()  # open requests from the agent: ((id, Ask), ...)
    entries: tuple[Entry, ...] = ()
    history: tuple = ()
    session: str = ""
    title: str = ""  # name given to the conversation (/rename); empty shows the first prompt
    tokens: tuple[int, int] = (0, 0)
    context: int = 0  # tokens the conversation takes in the model's window
    cost: float = 0.0  # dollars spent in this conversation
    last_cost: float = 0.0  # by the last answer
    worked: float = 0.0  # seconds the agent spent answering
    wrote: tuple[int, float] = (0, 0.0)  # tokens and seconds of the model in this answer
    shares: tuple[tuple[str, int], ...] = ()  # what fills the context: (kind, characters)
    seen: tuple[tuple[str, str], ...] = ()  # (MCP server, why it did not start), as the last answer found them
    step_at: float = 0.0  # time.monotonic() when the agent went to the current step of its plan
    edits: tuple[Edit, ...] = ()  # files the agent changed
    plan: tuple[PlanItem, ...] = ()  # the steps the agent wrote for itself
    quest: Quest | None = None  # the goals of /goals
    loop: Loop | None = None  # the prompt of /loop
    trace: ListState = ListState()  # every step of the agents, for the debug pane
    tasks: tuple[Task, ...] = ()  # sub-agents, background tasks and background commands
    reports: tuple[Report, ...] = ()  # of background tasks, still to go into the history
    mail: Mailbox = field(default_factory=Mailbox, compare=False, repr=False)  # what other conversations wrote
    handed: tuple[tuple[str, str], ...] = ()  # (session, task) of the chats this one gave a task to
    owes: bool = False  # home gave it a task and still has no answer
    paused: str = ""  # the app closed on it: GOING, WAITS or MAIL
    careful: bool = False  # its turn goes on asking before every write and command
    woken: int = 0  # turns started by messages of other conversations and by reports, since you last wrote
    launched: int = 0  # background tasks its agent started since then
    peers: str = ""  # who else wrote in its history since then: ONLY_HOME, or A_CHAT that is not Home
    draft: Draft = Draft(multiline=True)
    queued: tuple[Queued, ...] = ()  # written while it worked, as `outbox` has them
    outbox: Outbox = field(default_factory=Outbox, compare=False, repr=False)
    # run
    busy: bool = False
    loading: bool = False  # what was said is still being read: until then nothing is written to its file
    early: int = 0  # its messages that already show while it loads: the file has them too
    run: int = 0  # no two conversations share a run: it says whose each message of an agent is
    term: Any = None  # TerminalState of the shell pane, in this folder; None until it is first opened
    term_open: bool = False  # the pane is showing
    played: str = ""  # the command you ran there with ▶, until it ends
    over: str = ""  # the one that ended while the agent was answering: it reads it next
    token: Any = None
    team: Any = None  # DelegationTasks of the answer being written: it can stop one sub-agent
    open_cards: tuple[str, ...] = ()  # those open in the tasks pane, and whether what finished shows
    artifact: str = ""  # the one the whiteboard shows; empty: all of them
    source_shown: bool = False  # the Markdown of that one as written
    aside: Aside | None = None  # the sub-agent whose chat is open
    started: float = 0.0  # time.monotonic() when the answer started (the status line counts the seconds)
    heard: float = 0.0  # time.monotonic() of the last sign of its agent, to within HEARD_EVERY
    scroll: int = 0
    failed: bool = False  # the last turn ended in an error
    limited: bool = False  # a limit stopped it before the end: Continue goes on
    unseen: bool = False  # it finished while another conversation was on the screen

    @property
    def artifacts(self) -> tuple[Entry, ...]:
        """The last version of each, in the order they were first shown."""
        return tuple({e.text: e for e in self.entries if e.role == ARTIFACT}.values())

    @property
    def model_name(self) -> str:
        return self.model if isinstance(self.model, str) else type(self.model).__name__

    @property
    def home(self) -> bool:
        """The chat that is always there, apart from the projects."""
        return self.number == HOME

    @property
    def project(self) -> Path:
        """Where a new chat starts from here; from home, the folder for what belongs to no project."""
        return general_dir() if self.home else self.base

    @property
    def base(self) -> Path:
        """The project the folder is of: what you set for it holds in its worktrees."""
        return project_of(self.root)

    @property
    def folder(self) -> Path:
        """Where the files and the terminal you open from here are."""
        return general_dir() if self.home else self.root

    def works_in(self, folder: Path) -> bool:
        """Whether its agents are at work there, over it or under it. A background task counts where it can write, and
        that can be another project than the one of the conversation."""
        others = any(not t.background for t in (*self.running_tasks, *self.turns_aside))
        going = not self.idle or others or self.loop or self.paused == GOING
        places = [t.root for t in self.jobs if t.edits]
        if going and not self.home:
            places.append(self.root)
        return any(place.is_relative_to(folder) or folder.is_relative_to(place) for place in places)

    def heard_from(self: T, who: str) -> T:
        """The least trusted of those who wrote since you did counts."""
        return self.set(peers=max(self.peers, who, key=WRITERS.index))

    @property
    def acting_mode(self) -> str:
        """The permissions in effect: those of the turn that runs, or those chosen for the goals while they go."""
        if self.busy and self.token is not None and self.turn_mode:  # no token: compacting, which has no tools
            return self.turn_mode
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
    def jobs(self) -> tuple[Task, ...]:
        """The background tasks still at work."""
        return tuple(t for t in self.running_tasks if t.background)

    @property
    def turns_aside(self) -> tuple[Task, ...]:
        """The sub-agents answering you, apart from the work of the assistant."""
        return tuple(t for t in self.tasks if t.token is not None)

    @property
    def agent(self) -> Task | None:
        """The sub-agent whose chat is open."""
        return next((t for t in self.tasks if self.aside is not None and t.id == self.aside.id), None)

    @property
    def beside(self) -> bool:
        return self.agent is not None

    @property
    def aside_mine(self) -> bool:
        """The window is the side chat, which you opened, not the chat of a sub-agent of the assistant."""
        return self.agent is not None and self.agent.name == SIDE.name

    @property
    def covered(self) -> bool:
        """A window is over the conversation: the settings or the chat of a sub-agent."""
        return self.configuring or self.beside

    @property
    def agent_running(self) -> bool:
        return self.agent is not None and self.agent.state == RUNNING

    @property
    def quiet(self) -> float:
        """Seconds without a sign of the agent at work, once they are many: it can be stuck, or in a long command."""
        silence = time.monotonic() - max(self.heard, self.started)
        return silence if self.busy and self.started and not self.asks and silence >= QUIET_AFTER else 0.0

    @property
    def status(self) -> str:
        if self.asks:
            return NEEDS_INPUT
        if self.busy:
            return WORKING
        if self.failed:
            return FAILED
        if self.unseen or any(not e.seen for e in self.edits):
            return REVIEW
        # last: a server left running does not hide that the answer came
        return WORKING if self.commands or self.turns_aside or self.loop else IDLE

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
    servers: tuple[Server, ...] = ()  # the MCP servers you have, on or off
    machine: Machine | None = None  # as it was a moment ago
    cpu: float = 0.0  # the share in use between the last two looks
    voice: Any = None  # the `Recording` of what you are saying
    hearing: bool = False  # it is starting, or being written down
    prefs: Prefs = Prefs()
    shelf: Any = None  # the `Shelf` that keeps the open chats for the next start; None keeps nothing
    used: UsedNow = UsedNow()  # today, by every chat
    tidying: bool = False  # the conversations that ended are being read
    reviewed: Any = None  # the `Reviewed` whose changes to the notes wait for you
    tended: frozenset = frozenset()  # projects whose conversations were read by themselves since the chat opened
    ask_seq: int = 0
    run_seq: int = 0  # the last run given out; it only goes up, so a closed conversation never lends its run
    closed: frozenset = frozenset()  # collapsed side panel sections
    menu: int = 0  # item marked in the popup; -1 closes the file popup
    prompts: tuple[str | Prompt, ...] = ()
    hist_pos: int = -1
    benches: tuple = ()  # Bench of each project whose files were opened
    bench_open: bool = False  # the files show beside the conversation
    board_open: bool = False  # the whiteboard shows beside the conversation; the files go before it
    tasks_open: bool = False  # the tasks pane shows beside the conversation
    debugging: bool = False  # the debug pane is showing
    config: Any = None  # Config of the settings, while they are open or wait for a file
    focused: bool = False  # focus mode: only the conversation, without what surrounds it
    intro: bool = False  # the opening animation is playing (True at startup)
    manual: Any = None  # manual.app_help, what the agent looks up about the chat; given at the start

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
        return next((i for i, b in enumerate(self.benches) if b.root == self.folder), -1)

    @property
    def bench(self) -> Any:
        i = self.bench_at
        return self.benches[i] if i >= 0 else None

    @property
    def bench_shown(self) -> bool:
        return self.bench_open and self.bench is not None and not self.playing_intro

    @property
    def board_shown(self) -> bool:
        return self.board_open and not self.bench_shown and not self.playing_intro

    @property
    def tasks_shown(self) -> bool:
        return self.tasks_open and not self.bench_shown and not self.playing_intro

    @property
    def split(self) -> bool:
        """Something shares the width with the conversation: the files, the whiteboard or the tasks."""
        return self.bench_shown or self.board_shown or self.tasks_shown

    @property
    def configuring(self) -> bool:
        """The settings are over the conversation."""
        return self.config is not None and self.config.away is None

    @property
    def tree_shown(self) -> bool:
        return self.bench_shown and not self.bench.on_editor

    @property
    def file_marked(self) -> bool:
        return self.tree_shown and self.bench.files.on_file

    @property
    def shelved(self) -> bool:
        return self.shelf is not None

    @property
    def resuming(self) -> bool:
        return any(t.paused in (GOING, MAIL) for t in self.talks)

    @property
    def commands_running(self) -> bool:
        return any(t.commands for t in self.talks)

    @property
    def reporting(self) -> bool:
        return any(t.reports for t in self.talks)

    @property
    def looping(self) -> bool:
        return any(t.loop for t in self.talks)

    @property
    def machine_shown(self) -> bool:
        return self.prefs.sidebar and not self.focused and not {"System", "Servers"} <= set(self.closed)

    @property
    def ready(self) -> bool:
        """Can we chat? Home needs the tools of the chat, which another agent does not have."""
        return not self.lack(self.model) if self.home else self.can_use(self.model)

    def can_use(self, model: Any) -> bool:
        """A name needs its provider; a ready Model does not."""
        return not isinstance(model, str) or provider_of(model, self.providers) is not None

    def lack(self, model: Any) -> str:
        """Why it cannot do a work of the chat itself, with the tools and the limits of the chat; empty when it can."""
        return "" if self.can_use(model) and not is_agent(model, self.providers) else (
            OTHER_AGENT if self.can_use(model) else NO_PROVIDER)

    @property
    def playing_intro(self) -> bool:
        return self.prefs.intro and self.intro
