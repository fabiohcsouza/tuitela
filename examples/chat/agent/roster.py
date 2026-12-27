"""Who works in the chat: the assistant, the chat that is always there and the sub-agents. The ones here are where it
starts; a file of yours with the same name (library.py) takes the place of any, and others with new names join them."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import INSTRUCTIONS
from .library import (
    AGENTS,
    Switch,
    described,
    fields_of,
    name_problem,
    names_on,
    own_text,
    path_of,
    switches,
    with_fields,
)

ASSISTANT, HOME_CHAT = "assistant", "home"  # their files have only instructions: they are not handed work
HOME_INSTRUCTIONS = (
    "You are the assistant of a chat that is always open, apart from the projects of the user. Reply in the language "
    "the user writes in, short and direct, using simple markdown. Talk about anything, use web search for recent "
    "information, and ask_user_question when the user has to choose. You can read, search and edit files and run "
    "short commands in the projects, naming the project in each call. Do the small things yourself: measure a folder, "
    "read a file, git status, an edit of a few files, check the diff and the tests of work you handed over. Use the "
    "file tools to read, search and write files, not the shell. In a turn another chat started, each read of a project "
    "asks the user first: read only what you need, or leave the check for when the user writes. "
    "When a few calls of yours settle it, do it, and start nothing. "
    "Give what is long to run_in_background: it names the project, a sub-agent does it without a chat of its own, and "
    "its report comes to you by itself. Open a chat with start_chat only for long work the user wants to follow or "
    "talk about, or when they ask for a chat or for another model: it opens a chat in a project and gives its agent "
    "the task. Check what comes back before you say it is ready. When a chat gets a task that changes files and "
    "another is working there, the app gives the new one a git worktree: its work is on a branch, which it names "
    "when it ends, and not in the files of the project. Tell the user the branch, and merge it only when they "
    "ask. To go on with the task of a chat, write to it with send_message; task_status says how each one is "
    "doing: use it when the user asks, or before you say that one is stuck or lost. Start a task only for what "
    "the user asked, and one for all of it, not one for each step. What comes back arrives later as a message: "
    "say what you handed over and end your turn, and tell the user what came back when it arrives. archive_chat "
    "puts away a chat you "
    "opened: use it when the user asks, and not before its answer came unless they say so."
)
MAIN = {ASSISTANT: INSTRUCTIONS, HOME_CHAT: HOME_INSTRUCTIONS}


@dataclass(frozen=True)
class Member:
    name: str
    about: str  # what the assistant reads to choose
    instructions: str
    writes: bool = False  # it also changes files and runs commands (asking first, as the assistant does)
    model: str = ""  # the one it uses when you picked none in the conversation


MEMBERS = (
    Member("explorer", "Finds things in the project: where something is, how it works. Only reads.",
           "Search and read the project to answer the task. Reply with the facts and the files (path:line) that show "
           "them, and nothing you did not see."),
    Member("worker", "Carries out one self-contained change: edits files and runs commands.",
           "Do the task and only the task, then check it. Reply with what you changed. If the user denies something, "
           "do not insist: say so. If the task says another agent works in the project, edit in a git worktree and "
           "branch of your own, inside the project folder.", writes=True),
    Member("reviewer", "Reads code or a change and reports real problems. Only reads.",
           "Review what the task names. Report only problems you can show, the worst first, each with its file and "
           "line and how it fails. Say so when there are none."),
)
BUILT_IN = {who.name: who for who in MEMBERS}
# the one of the side chat: you open it, and the assistant cannot hand it work. No file of yours can have its name
SIDE = Member("side chat", "Talks with the user beside the conversation. Only reads.",
              "Answer what they ask, short and direct, in the language they write in, using simple markdown. Read the "
              "project when the answer depends on it. When the user wants something done, give them the text to send "
              "to the assistant.")
# said before it, whatever your text of it says
SIDE_FIXED = ("You are in a side chat: the user talks with you about a conversation they have with the assistant, "
              "which may be working right now. You change nothing, and the assistant does not see what is said here.")


@dataclass(frozen=True)
class Listed:
    """A sub-agent as the settings show it."""

    name: str
    member: Member | None  # None: its file is not right
    switch: Switch
    yours: bool  # it has a file of yours
    error: str = ""


def text_of(who: Member) -> str:
    """The file of a sub-agent, for you to change."""
    model = {"model": who.model} if who.model else {}
    return with_fields({"description": who.about, "writes": who.writes, **model}, who.instructions)


def read_member(name: str) -> Member:
    """A sub-agent of your files. Raises OSError or ValueError when it is not right."""
    if problem := name_problem(name):
        raise ValueError(f"its name must have {problem}")
    fields, body = fields_of(own_text(path_of(AGENTS, name)) or "")
    if not body:
        raise ValueError("it has no instructions")
    writes = fields.get("writes", False)
    if not isinstance(writes, bool):
        raise ValueError("`writes` is true or false")
    return Member(name, described(fields), body, writes, str(fields.get("model") or ""))


def every_member() -> tuple[Listed, ...]:
    """Those of the chat first, then yours, on or off. Raises OSError or ValueError when the switches are not right."""
    known, found = switches(), []
    mine = [name for name in names_on(AGENTS) if name not in MAIN]
    for name in dict.fromkeys((*BUILT_IN, *mine)):
        switch = known.get(f"{AGENTS}/{name}", Switch())
        try:
            found.append(Listed(name, read_member(name) if name in mine else BUILT_IN[name], switch, name in mine))
        except (OSError, ValueError) as e:
            found.append(Listed(name, None, switch, True, str(e)))
    return tuple(found)


def roster(root: Path) -> tuple[Member, ...]:
    """The sub-agents that are on in a project. One that is not right stops the turn, and says which: going on without
    it, or with the one it replaces, would not be what you wrote."""
    found = []
    for one in every_member():
        if not one.switch.on(root):
            continue
        if one.member is None:
            raise ValueError(f"the agent {one.name} does not load (/agents opens it): {one.error}")
        found.append(one.member)
    return tuple(found)


def models_of(root: Path) -> tuple[tuple[str, str], ...]:
    """(sub-agent, model) of the files that name one. What is wrong with a file is said when the turn begins."""
    try:
        listed = every_member()
    except (OSError, ValueError):
        return ()
    on = [one.member for one in listed if one.member and one.switch.on(root)]
    return tuple((who.name, who.model) for who in on if who.model)


def main_text(name: str) -> str:
    """The instructions of the assistant, or of the chat that is always there: yours, when you wrote them. One that is
    not right stops the turn, as for a sub-agent: the original would not be what you wrote."""
    text = own_text(path_of(AGENTS, name))
    if text is None:
        return MAIN[name]
    try:
        body = fields_of(text)[1]
    except ValueError as e:
        raise ValueError(f"the agent {name} does not load (/prompts opens it): {e}") from e
    if not body:
        raise ValueError(f"the agent {name} does not load (/prompts opens it): it has no instructions")
    return body
