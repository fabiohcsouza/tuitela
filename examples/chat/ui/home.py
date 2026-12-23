"""The chat that is always there: opening it with the app, going to it, and the chats its agent opens in projects."""

from __future__ import annotations

from tuitela import fx

from ..agent.home import HOME, NewChat, claim_home, home_dir, load_home
from ..agent.project import look
from ..agent.store import HOME_SESSION, TITLE_CHARS
from .chats import new_talk, open_chat, restored, switch
from .state import Chat, Entry, Talk

ELSEWHERE = "Home is open in another window, or its folder cannot be written"


def home_talk(model: str) -> Talk | None:
    """The conversation as it was left, or None when another window has it."""
    if not claim_home():
        return None
    saved, problem = load_home()
    root = home_dir()
    talk = Talk(number=HOME, root=root, model=model, session=HOME_SESSION, **look(root))
    if saved is not None:
        talk = talk.set(**restored(saved))
    return talk.add(Entry("error", problem)) if problem else talk


def cmd_home(m: Chat):
    """alt+a: go to the chat that is always there."""
    return open_chat(m, HOME) if any(t.home for t in m.talks) else (m, fx.toast(ELSEWHERE, "warning"))


def chat_wanted(m: Chat, msg: NewChat) -> Chat:
    """A chat in a project, for a task. It waits in the list: what is on the screen stays. Side effect on purpose: tells
    the agent its number."""
    if msg.future.done():
        return m
    there = new_talk(m, msg.root).set(title=msg.title[:TITLE_CHARS])
    msg.future.set_result(there.number)
    return switch(there, m.number).set(menu=m.menu, hist_pos=m.hist_pos)
