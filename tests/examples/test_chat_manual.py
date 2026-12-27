import asyncio
import importlib
import pkgutil

import pytest

pytest.importorskip("pydantic_ai_harness")

import chat.ui
from chat.agent import build
from chat.agent.bridge import Bridge
from chat.ui import turns
from chat.ui.commands import COMMANDS
from chat.ui.manual import app_help, key_names, shortcuts
from chat.ui.palette import OPTIONS
from chat.ui.settings.page import SECTIONS, Config, read_again
from chat.ui.settings.rows import BUILD
from chat.ui.state import Chat, Prefs
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel

from tuitela import Update


def registered_keys() -> set[str]:
    """Every shortcut of every Update of the screen, also of the ones added later."""
    found = set()
    for info in pkgutil.walk_packages(chat.ui.__path__, "chat.ui."):
        for value in vars(importlib.import_module(info.name)).values():
            if isinstance(value, Update):
                found |= {key for rule in value._keys for key in rule.keys}
    return found


def test_every_shortcut_of_the_app_is_in_the_help():
    listed = set()
    for line in shortcuts(Chat()):
        if line.startswith("- "):
            listed |= set(key_names(line[2:].partition(": ")[0]))
    assert sorted(registered_keys() - listed) == []


def test_every_command_option_and_setting_is_in_the_help():
    m = Chat()
    said = app_help(m, "commands")
    assert all(f"/{c.name}: " in said for c in COMMANDS)
    assert all(f"{name}, {about}" in said for _, options in OPTIONS for name, about, _ in options)
    settings = app_help(m, "settings")
    assert all(f"{section} > " in settings for section in SECTIONS)
    # every preference has a row, whose key is its field, and the help says it
    m = read_again(m.set(config=Config()))
    labels = {line.key.replace(" ", "_"): line.label for section in SECTIONS
              for group in BUILD[section](m) for line in group.lines}
    assert all(f"- {labels[name]} [" in settings for name in Prefs.__dataclass_fields__)


def test_the_help_tells_how_the_chat_is_now():
    said = app_help(Chat(mode="auto", prefs=Prefs(markdown=False)), "settings")
    assert "permission mode auto" in said
    assert "- Markdown [off]" in said


def test_a_turn_gives_the_agent_the_help_of_its_conversation(monkeypatch):
    asked = []
    monkeypatch.setattr(turns, "ask", asked.append)
    turns.begin(Chat(model=TestModel(), mode="full", manual=app_help), "which key?")
    assert "permission mode full" in asked[0].manual("")


def test_a_shortcut_that_works_in_one_state_says_so():
    assert "clear the conversation (shortcut only when idle)" in app_help(Chat(), "shortcuts")


def test_words_search_every_topic_and_the_readme():
    assert "shift+tab" in app_help(Chat(), "permission mode")
    assert "hooks" in app_help(Chat(), "hooks")
    assert "do not know" in app_help(Chat(), "quantumteleport")


@pytest.mark.parametrize("projects", [None, ()])
def test_the_agent_and_home_look_it_up_without_being_asked_for_permission(tmp_path, projects):
    seen = []

    async def model(messages, info: AgentInfo):
        if len(messages) == 1:
            seen.append(info.instructions)
            yield {0: DeltaToolCall("app_help", '{"topic": "permissions"}')}
        else:
            seen.append(str(messages[-1].parts[0].content))
            yield "done"

    async def run():
        agent = build.build_agent(FunctionModel(stream_function=model), Bridge(1), mode="read-only", root=tmp_path,
                                  remembered=set(), projects=projects, manual=lambda topic: f"looked up {topic}")
        async with agent.run_stream("which key?") as result:
            await result.get_output()

    asyncio.run(asyncio.wait_for(run(), 10))
    assert "app_help" in seen[0]
    assert seen[1] == "looked up permissions"
