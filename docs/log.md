# Work log

One entry per work session, newest first. What each release changed for users is in the
[changelog](../CHANGELOG.md).

## 2026-12-23

- Did: the chat opens in about 0.4 s on Python 3.15, from about 6 s. Its own modules import lazily (PEP 810,
  `examples/chat/__main__.py`), and a cmd loads the libraries after the first screen (`agent/warm.py`). What the screen
  needs left the modules whose classes need a library: `sandbox`, `request`, `notebook`, `tasks`, `mailbox` and `mcp` in
  `agent/`. Why: the MCP servers and the Anthropic provider had doubled the time of the opening. Before 3.15 nothing
  changes. Checked: the time to the first frame, typing while the libraries load (the longest pause was 0.25 s), and
  `test_the_screen_opens_without_the_libraries_of_the_agent`, which runs on 3.15 only.
- Did: Home shows the tasks it handed out and has a general folder in `~/.config/tuitela-chat`; messages nobody read are
  kept in a file per conversation. Why: the state of a task was only in the list of chats, and closing the app lost what
  an agent had been told. The general folder is not the home folder of the user, where the file tools of a chat would
  reach keys. Checked: `tests/examples/test_chat_mail.py` and `test_chat_home.py`.
- Did: what a review of this work found. Two saves of one conversation at once could spoil its file or keep the older
  one; a message another chat sent was lost to the agent when the turn that read it failed; after the app opened again,
  an agent could write to a chat that had the number of an old one; a second window could put the file of Home aside.
  Bug: a save shared one temporary file and had no order → what several threads write needs a lock and an order →
  `test_an_older_save_never_replaces_a_later_one`. Bug: chats were named by their number → a name that is remembered is
  never given again → `test_a_chat_keeps_its_address_when_the_app_opens_again`.
- Did: the terminal and the debug pane of the chat open under the field, as in an editor. Bug: in focus mode they were
  beside or above the conversation, because `Col(*middle(...))` ran a generator with `with` blocks outside a view →
  fill the container with `with` and `yield from` →
  `test_the_terminal_and_the_debug_pane_are_under_the_field`.
- Did: prices of the Claude models, by hand from the page of Anthropic (`agent/prices.py`), because its API does not
  give them, and tokens of the cache counted apart. Why: without a price there is no cost and no dollar limit in
  `/goals`. Checked: `tests/examples/test_chat_connect.py`.
- Did: Home, a chat that is always there, apart from the projects (`agent/home.py`, `ui/home.py`): one file, read when
  the app opens, and a tool that opens a chat in a project with a task. Why: the lasting conversation belonged to a
  project, and there was no place to ask for work in several. The task goes through the messages between chats, so it
  gets no permission of yours. One window has it at a time (a lock on a file): two would write over each other.
  Checked: `tests/examples/test_chat_home.py`, with a scripted model from the request to the report, and the screen at
  150 columns.
- Did: the chat has Anthropic among its providers, and the form of another provider asks which API it is compatible
  with, OpenAI or Anthropic. Why: only the OpenAI protocol was there. pydantic-ai stays at 2.71: 2.84 knows the newest
  Claude models by itself, but needs pydantic-ai-harness 1.0, which renamed what the chat uses; `ALWAYS_THINK` in
  `agent/build.py` tells 2.71 what it lacks. Checked: `tests/examples/test_chat_connect.py`, with whole requests to a
  local server.
- Did: `ctrl+p` in the chat lists every option (`ui/palette.py`), and `/` keeps what acts on the conversation and the
  agent; the rest has a key. Why: it opened the palette of the App, which knows only its own keys there. Checked:
  `tests/examples/test_chat_palette.py`, and the screen at 100 and 60 columns.
- Did: a documentation site to run on this computer (Zensical and mkdocstrings): home, getting started, one guide, the
  gallery and an API page per area, from the docstrings. Why: the README has over 1,200 lines, and nothing listed the
  arguments of each name. The pages are gathered in `build/docs`, because Zensical reads one folder and the pictures are
  in `assets/`.
- Bug: `ListGroup` was public but missing from the imports for type checkers → only `_SOURCES` was checked against
  `__all__` → both lists must have every public name → `test_type_checkers_and_the_api_see_every_public_name`.
- Checked: `task lint`, `task type`, `task sec`, the whole test suite and `task docs-build`; the pages in a browser,
  light and dark, 1280 and 375 pixels wide.

- Did: the lasting chat and the upkeep of the memory, phases 6 and 7 of the RFC: old turns become a summary on their
  own, a tool searches the whole conversation, `/goals` goes on alone within limits, `/tidy` proposes changes to the
  notes.
- Bug: OpenRouter gives the price -1 for the models that route to others → used as a number, it would make the money
  spent go down and a limit never come → a price below zero counts as unknown →
  `test_dollars_need_a_model_with_a_price`.
- Bug: a change to a note, accepted late, replaced a line written after the model read the note → it held only the new
  text → what a person accepts keeps the text the model read, and is left out when that changed →
  `test_a_note_that_changed_since_is_left_alone`, `test_a_note_written_while_the_model_reads_is_left_alone`.
- Checked: `task lint`, `task type`, `task sec` and the whole test suite; an adversarial review of the change,
  its findings fixed with a test each.

- Did: the chat example takes its providers and keys from a form (`/connect`) instead of only `OPENROUTER_API_KEY`, and
  its panels line up. Why: a key could not be set from the screen. Phase 1 of the RFC.
- Bug: a key could reach the screen, the saved conversation and the next prompt inside the text of an error (a service
  that repeats the key it refused, also to a sub-agent; a line break at the end of a key) → the error text was used as
  it came → what goes out passes through `error_text` → `tests/examples/test_chat_connect.py`.
- Checked: `task check`; whole turns against a local server that speaks the OpenAI protocol, and one against Ollama.
- Did: the chat keeps variables with a description for the agent (`/env`), and opens hooks and instructions of your own
  in its editor (`/hooks`, `/instructions`). Why: a command that needs a token had it only from the environment of the
  chat, and nothing could check what a tool does. Phases 3 and 4 of the RFC, and part of 2.
- Bug: the focus went to a field below the window of a `Form` taller than it → the form did not say which part has the
  focus → a widget taller than a screen implements `spot` → `tests/widgets/input/test_form.py`.
- Bug: the agent could read a hidden value in the log of a background command → the harness masks results, not its logs
  → close every place a tool writes raw output → `tests/examples/test_chat_own.py`.
- Checked: `task lint`, `task type`, `task sec` and the whole test suite, on Linux; a security review of the change, its
  five findings fixed with a test each.
- Did: the images live in `assets/images`. Why: one place for them, as in the other projects.
- Did: a secret of `/env` goes only to a command that names it and that the person allows, in every mode; commands do
  not see the state folder of the chat where bubblewrap runs. Why: in `auto` and `full` any command could send one away,
  and the log of a background command kept it. The masks for old values went away with that.
- Did: guardrails for every mode: keys masked before the model reads them, no masked key written back, what cannot be
  undone asks, loops are noticed. The command rules of the harness ask about any command with a `$`; outside
  `read-only` the chat says yes to those.
- Did: `/mcp`, the MCP servers of each project. The `chat` group gets the `mcp` extra of `pydantic-ai-slim`. Phase 2 of
  the RFC.
- Did: `/memory` has a notebook for every project beside the one of the project, and can archive a note. Phase 5 of the
  RFC.
- Bug: a command could rename the parent of the hidden state folder, or start a program outside through the user's
  systemd → only the folder was covered → mount its parents and hide the sockets of the session →
  `test_a_command_does_not_see_the_state_folder`.
- Bug: the permission dialog cut a long command without a sign → `Code` does not wrap → what a person approves is shown
  whole → `test_the_question_shows_a_command_to_its_end`.
- Bug: the row count that decides on the scroll warning was a guess by length → wrong for wide characters and narrow
  screens → the node that draws the text measures it →
  `test_a_long_command_says_there_is_more_and_the_buttons_stay`.
- Bug: `git -C "R&D" push` ran without asking, and a commit message with the word push asked → patterns over the text of
  a command do not know quotes → use the rules of the harness, which split a command as a shell does →
  `test_what_cannot_be_undone_asks_in_the_mode_that_never_asks`.
- Bug: with a state folder behind a link, a command could change the link and the next start would run its hooks → only
  the real folder was hidden → the chat takes no link, on the way to the folder or in it →
  `test_a_state_folder_behind_a_link_is_refused`, `test_a_link_in_the_state_folder_is_refused`. The same way out through
  a running tmux →
  `test_a_command_does_not_reach_the_tmux_of_the_person`.
- Bug: an MCP server started in the project, where `npx` and `python -m` look for programs first → a repository could
  put its own in the place of yours → it starts outside, and `{project}` names the folder →
  `test_a_server_that_is_on_gives_its_tools_and_runs_outside_the_project`.
- Bug: new tests wrote to the real state folder of whoever ran them → each file had to remember the fixture → it is in
  `tests/examples/conftest.py`, for all of them.
- RFC: [0001](rfc/0001-chat-workspace.md) (accepted)
- Did: `SequenceView(compact=True)` and `detail=` in the steps of a `Sequence`; the call ladder of the demo uses both,
  and `d` switches what the detail shows. Why: a call of ten messages did not fit on a screen.
- Did: `graphics/sequence.py` is now a folder (`model`, `layout`, `view`). Why: it passed 800 lines.
- Did: `task check` runs every check with one command, and CI is split into `lint.yml` and `test.yml`, which run the
  same tasks. Why: the commands were written in three places.
- Did: `pip-audit` looks for known vulnerabilities in the dependencies of the tests and of the chat example (the
  package has no dependencies). It reads only the versions for the Python it runs on.
- Did: the `chat` group asks for Python 3.12, which the example needs. Why: the lock kept a `pydantic-ai-harness` with
  a known vulnerability (CVE-2026-114386) for Python 3.10.
- Did: the choices that stay as they are (`main`, `mypy`, `complexipy`, no automatic formatting) are in
  [CONTRIBUTING](../CONTRIBUTING.md).
- Did: the chat example runs several conversations, sub-agents and background commands, opens files beside the
  conversation, and shows its plan, memory, changes and a trace of each agent (`9ca7708` to `7b66d77`).
- Bug: enter in a multiline field went to column 0 → it inserted a bare line break → a new line starts with the
  indentation before the cursor → `tests/widgets/input/test_field_indent.py`.
- Checked: `uv run --group chat task check` passes.
- Bug: a function over the complexity limit reached `dev` → `complexipy -q` prints nothing when it fails, and only the
  output was read → judge a check by its exit code; the `lint` task now names the function.
