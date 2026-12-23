# Work log

One entry per work session, newest first. What each release changed for users is in the
[changelog](../CHANGELOG.md).

## 2026-12-23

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
- RFC: [0001](rfc/0001-chat-workspace.md) (draft)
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
