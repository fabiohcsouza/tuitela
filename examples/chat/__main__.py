"""Chat in the style of Claude Code: tuitela + Pydantic AI + Pydantic AI Harness + the provider you choose.

    uv run --group chat examples/chat

alt+c adds a provider and its key; OPENROUTER_API_KEY in the environment works too. The model is the one picked last,
or the one in TUITELA_CHAT_MODEL.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # makes `chat` importable from any folder


def ours(importer: str, _name: str, _names: object) -> bool:
    """Only what the chat imports waits for its first use; the libraries import as they always do."""
    return importer.split(".", maxsplit=1)[0] in ("chat", "__main__")


if sys.version_info >= (3, 15):  # the libraries of the agent take seconds to load: the screen opens without them
    sys.set_lazy_imports_filter(ours)
    sys.set_lazy_imports("all")

from chat.agent.config import MODEL, MODEL_ENV, ROOT
from chat.agent.mailbox import Mailbox
from chat.agent.models import fetch_models
from chat.agent.project import look
from chat.agent.providers import load_providers
from chat.agent.resume import Shelf, see_open
from chat.agent.sandbox import state_problem
from chat.agent.store import archive_project, load_model, load_prefs, load_prompts, new_session_id, state_dir
from chat.agent.usage import look_now
from chat.agent.warm import load_libraries
from chat.ui import closing
from chat.ui.commands import exit_question
from chat.ui.home import at_home, home_talk
from chat.ui.manual import app_help
from chat.ui.quote import SELECT_MENU
from chat.ui.state import Chat, Entry, Prefs
from chat.ui.tools import known_servers
from chat.ui.update import update
from chat.ui.view import view
from tuitela import App, AppKeys


def main() -> None:
    logging.getLogger().addHandler(logging.NullHandler())  # else Python prints over the screen; f8 has the errors
    if problem := state_problem():
        sys.exit(problem)
    known = Prefs.__dataclass_fields__
    prefs = Prefs(**{k: v for k, v in load_prefs().items() if k in known})
    providers, error = load_providers()
    name = os.environ.get(MODEL_ENV) or load_model() or MODEL
    home, session = home_talk(name), new_session_id()
    shelf = Shelf()
    shelf.claim(session)
    model = Chat(shelf=shelf, model=name, providers=providers, prompts=load_prompts(), session=session,
                 mail=Mailbox(session), prefs=prefs, servers=known_servers(), intro=True,
                 entries=(Entry("error", error),) if error else (), others=(home,) if home else (), manual=app_help,
                 **look(ROOT))
    init = [archive_project(ROOT, archived=False), see_open(shelf), load_libraries, look_now,
            *map(fetch_models, providers)]
    app = App(at_home(model), update, view, init=init,
              keys=AppKeys(quit=("ctrl+c",)), confirm_quit=exit_question, hover=True, select_menu=SELECT_MENU,
              border="square", settings=state_dir() / "look.json")
    closing.run(app)


if __name__ == "__main__":
    main()
