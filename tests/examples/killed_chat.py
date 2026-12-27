"""The chat with three agents at work and a message waiting, for a test to kill (test_chat_killed.py). It runs as a
process of its own, with the state folder of XDG_STATE_HOME."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.resume import Shelf
from chat.ui import closing
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.function import AgentInfo, FunctionModel

from tuitela import App, AppKeys

PASTE = "\n".join(f"line {n}" for n in range(9))
HANG = 600.0  # the test kills it long before


async def stuck(messages, info: AgentInfo):
    yield "working"
    await asyncio.sleep(HANG)


async def until(p, done) -> None:
    while not done(p.app.base_model()):
        await p.pause(0.02)


async def pilot(p):
    for number, task in enumerate(("first", "second", "third")):
        if number:
            await p.press("ctrl+n")
        await p.type(task)
        await p.press("enter")
        await until(p, lambda m: m.busy and any(e.text == "working" for e in m.entries))
    await p.paste(PASTE)
    await p.press("enter")
    await until(p, lambda m: bool(m.queued))
    Path(sys.argv[2]).write_text("ready", encoding="utf-8")
    await asyncio.sleep(HANG)


if __name__ == "__main__":
    start = Chat(model=FunctionModel(stream_function=stuck), root=Path(sys.argv[1]), session="s1", shelf=Shelf())
    closing.run(App(start, update, view, keys=AppKeys(quit=("ctrl+c",))), autopilot=pilot, headless=True)
