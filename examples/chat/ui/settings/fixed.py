"""The texts that are always said, which the settings show and nobody changes there: what protects you, how the tools
work, and what the app writes itself. A new one belongs in this list."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...agent.acp.turn import PAST
from ...agent.config import ABOUT_APP, COMMANDS, DATA, MEMORY, VERIFIED
from ...agent.copied import NOTE, SIDE_NOTE, WORKING
from ...agent.env import HEADER
from ...agent.lasting import ABOUT_THE_PAST
from ...agent.limits import GO_ON
from ...agent.nudge import CLOSING, GUIDANCE, NO_LIST, QUIET, SUB_GUIDANCE
from ...agent.prompts import GOALS_FIXED, LOOP_FREE_FIXED, LOOP_TIMED_FIXED, SUMMARY_FIXED, TIDY_FIXED
from ...agent.roster import SIDE_FIXED
from ...agent.skills import ABOUT, ABOUT_COMMANDS
from ...agent.stream import SUMMARY_ACK, SUMMARY_HEADER
from ...agent.team import MENU, TOLD
from ...agent.terminal import TOLD as TERMINAL_TOLD
from ...agent.tree.place import Tree, about
from ..compare import Compare, window
from ..goals import GO_ON as NEXT_GOAL
from ..jobs import REPORTED
from ..mail import WAKE_PROMPT
from ..resume import RESUME_PROMPT
from ..state import Chat
from ..terminal import ENDED
from ..turns import CONTINUE


@dataclass(frozen=True)
class Fixed:
    label: str
    why: str  # it is not yours to change
    texts: tuple[tuple[str, str], ...]  # (when or to whom it is said, the text)


WORKTREE = about(Tree(Path("<its folder>"), Path("<the project>"), "<branch>"))

FIXED = (
    Fixed("Safety", "what protects you must be said whatever your texts say", (
        ("To every agent", DATA), ("To the assistant and Home", MEMORY))),
    Fixed("With your texts", "it keeps each agent within its limits when you rewrite its text", (
        ("Side chat", SIDE_FIXED), ("Summary", SUMMARY_FIXED), ("Memory upkeep", TIDY_FIXED),
        ("Goals", GOALS_FIXED), ("Loop at a set time", LOOP_TIMED_FIXED),
        ("Loop at its own pace", LOOP_FREE_FIXED))),
    Fixed("Commands", "it says what the app itself refuses and allows", (("To agents that write commands", COMMANDS),)),
    Fixed("Sub-agents", "the app relies on it to hand work over and to read the answer", (
        ("To each sub-agent", VERIFIED), ("To the assistant, before the list of them", TOLD), ("With models", MENU),
        ("With a copy of the conversation", NOTE), ("To the side chat, with its copy", SIDE_NOTE),
        ("While the assistant works", WORKING))),
    Fixed("Tools and places", "it describes how the app works, which your texts cannot change", (
        ("About the app", ABOUT_APP), ("Long conversations", ABOUT_THE_PAST), ("Your terminal", TERMINAL_TOLD),
        ("Your variables", HEADER), ("Your skills", f"{ABOUT} {ABOUT_COMMANDS.format(shelf='<skills>')}"),
        ("In a worktree", WORKTREE))),
    Fixed("Sent by the app", "it starts turns nobody typed, and says so to the agent", (
        ("A message arrived", WAKE_PROMPT), ("The app opened again", RESUME_PROMPT), ("Continue (alt+k)", CONTINUE),
        ("A long task goes on", GO_ON), ("The next turn of a goal", NEXT_GOAL),
        ("Background tasks ended", REPORTED),
        ("A command you ran with ▶ ended", ENDED))),
    Fixed("Earlier conversation", "it marks what was said before, for the model to go on from it", (
        ("Before a summary", SUMMARY_HEADER), ("After it, as the answer", SUMMARY_ACK),
        ("To another agent that was not there", PAST))),
    Fixed("List of steps", "the screen follows the list the agent writes", (
        ("How to keep it", GUIDANCE), ("For a sub-agent", SUB_GUIDANCE), ("Quiet for too long", QUIET),
        ("No list yet", NO_LIST),
        ("Ended with steps open", CLOSING))),
)


def read_fixed(m: Chat, *, one: Fixed):
    lines = [line for when, text in one.texts for line in ((when, "bold $secondary"), (text, ""), ("", ""))]
    return m, window(Compare(f"{one.label} · fixed", tuple(lines)))
