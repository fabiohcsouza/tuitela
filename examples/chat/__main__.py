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

from chat.agent.config import MODEL, MODEL_ENV, ROOT
from chat.agent.models import fetch_models
from chat.agent.project import look
from chat.agent.providers import load_providers
from chat.agent.store import load_model, load_prefs, load_prompts, new_session_id
from chat.agent.workspace import state_problem
from chat.ui import closing
from chat.ui.commands import exit_question
from chat.ui.home import home_talk
from chat.ui.state import Chat, Entry, Prefs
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
    home = home_talk(name)
    model = Chat(model=name, providers=providers, prompts=load_prompts(), session=new_session_id(), prefs=prefs,
                 intro=True, entries=(Entry("error", error),) if error else (),
                 others=(home,) if home else (), **look(ROOT))
    app = App(model, update, view, init=[fetch_models(p) for p in providers], keys=AppKeys(quit=("ctrl+c",)),
              confirm_quit=exit_question, hover=True, select=True, border="square")
    closing.run(app)


if __name__ == "__main__":
    main()
