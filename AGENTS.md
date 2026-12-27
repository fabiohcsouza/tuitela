# AGENTS.md

Instructions for AI coding agents working in this repository. People should read
[CONTRIBUTING.md](CONTRIBUTING.md) first; this file is the short, strict version of it plus what an agent tends to
get wrong. When the two disagree, CONTRIBUTING.md wins and this file should be fixed.

## What this is

tuitela is a terminal UI library for Python 3.10+, pure Python, with no runtime dependencies, published on PyPI as
`tuitela`. It follows the Elm architecture: an immutable model, an `update` that turns messages into the next
model, and a `view` that returns a tree of nodes. Widgets receive their state straight from the model and the App
wires them by identity, so apps have no binding code. The guides in `docs/guides/` explain the concepts; read them
before changing public behavior.

## Layout

```
tuitela/__init__.py   the public API: __all__, lazy loading through _SOURCES
tuitela/core/         App (app.py; draw.py builds and writes its frames), Model and Field, Update, effects, workers,
                      keys, focus routing, pilot, terminal drivers
tuitela/render/       Node, Text, Row/Col, Style, themes, buffer and diff, markup, animation, syntax, SVG/ANSI export
tuitela/layout/       Align/Center/Wrap (stack), Grid, Dock, Fit, Box/Panel, Viewport, SplitPane, overlay, menu, Scope
tuitela/widgets/      input, data, feedback, frame, dialogs, effects, editor (folders) and terminal.py
tuitela/graphics/     Canvas, Plot, Image, QRCode, diagrams, node editor
tuitela/demo/         the gallery (`uv run tuitela`): app.py is the shell, pages/<group>/<name>.py one page each
tuitela/testing.py    Tester and assert_snapshot
examples/             counter, todo, pomodoro, countdown, explorer, monitor, editor, pipeline, terminal, mux,
                      inline, stress, snake, merge, blocks, chat (the chat needs the `chat` dependency group)
tests/                mirrors the package; snapshots in tests/snapshots/
assets/images/        the pictures of the READMEs and of docs/
docs/                 the gallery (README.md), the reference (one file per demo group), the pages of the site (index.md,
                      getting-started.md, components/, tutorials/, guides/) and the RFCs: pages only
scripts/              docs.py, the build of the site (with zensical.toml)
skills/tuitela/       the skill for agents that write apps with tuitela (`npx skills add fabiohcsouza/tuitela`)
```

## Conventions

These are enforced in review. CONTRIBUTING.md has the reasons and examples.

- English everywhere: names, docstrings, comments, error messages, UI text, tests.
- Widgets are classes: subclass `Widget` (focus and callbacks), `Node` (drawing only) or `Component` (`build()`
  returns a tree). Layout containers are classes too (`Row`, `Col`, `Center`), one name each. No function name
  starts with an uppercase letter.
- Immutable models: state subclasses `Model` and changes with `.set()`. Tuples, never lists or dicts changed in
  place. Use `set_at`, `insert_at`, `remove_at`, `move`, `clamp`.
- A view returns a tree, or yields its nodes (a column) and fills containers with `with Row(...):`. `with` works
  only inside a view that yields; a container takes children as arguments or from its block, never both.
- No lambdas in API usage. Callbacks and shortcuts are named functions; per-item actions use `value=`; extra
  context uses `functools.partial` with keyword arguments. Conditions are a field or property name
  (`when="editing"`); a complex one is a named `@property`. Examples and the demo contain no lambdas.
- Imports at the top of the module, never inside a function. Platform imports go under `if os.name == "nt":`.
- Short file names: one word per module, folders instead of prefixes (`widgets/editor/modal.py`, not
  `modal_editor.py`).
- Functions under 50 lines, files under 800, nesting at most 4 levels. Lines up to 120 columns. Cognitive
  complexity at most 15 per function (`complexipy`); a function kept whole because splitting it made frames
  slower says so beside a `# complexipy: ignore`.
- Named constants for limits, times and sizes. No magic numbers.
- Theme tokens (`$primary`, `$muted`, `$surface`, `$border`...) instead of hard-coded colors. Square borders by
  default; no decoration for its own sake.
- No runtime dependencies: standard library only. Development tools live in dependency groups.
- No legacy code and no compatibility shims: when an API changes, the old one goes away in the same change,
  together with its uses in the package, the examples, the demo, the tests and the READMEs.
- Comments say why, not what. A shortcut with a known limit gets `# shortcut: <limit>, <when to upgrade>`.
- `__all__` lives only in `tuitela/__init__.py`. A new public name goes in both the `TYPE_CHECKING` imports and
  `_SOURCES`. A new effect or dialog goes in `tuitela/fx.py` instead (its `TYPE_CHECKING` imports and `_SOURCES`),
  so apps reach it as `fx.<name>`. A library-wide setting is a property of `look` (`tuitela/render/look.py`).
- Prefer an option on an existing widget over a new widget.

## Protocols

### A widget state

A `Model` subclass that lives in the user's model:

- `handles(msg) -> bool`: True when it takes this message. It must accept any message type; read the key with
  `getattr(msg, "name", None)` or check with `isinstance`.
- `handle(msg)`: the new state, or `(new_state, events)` where `events` is a tuple of `(name, value)` pairs. The
  App calls the widget's `on_<name>` callback with each value.
- Optional: `keeps = ("tab",)` to take tab itself; `open: bool` to take every key and click while open (a
  dropdown); `hints`, a tuple of `(key, label)` pairs or a method returning one, shown by `Footer()` while the
  widget has the focus.

### A widget node

A `Widget` subclass (`from tuitela.widget import Widget`):

- Keyword arguments `on_<event>=None`, `value=UNSET`, `key=None` and `**layout`; call
  `super().__init__(style, state=state, key=key, value=value, on={"pick": on_pick}, **layout)`.
- Implement `_measure(max_w) -> (w, h)` and `_render(buf, rect)`; read `self.focused` in `_render`.
- Override `handles`, `react`, `wired`, `adopt` or `spot` (the part a `Viewport` keeps in view) only when needed.
  Widgets over a plain value have `state=None` and `react` returns `(None, (("change", new_value),))`.
- Per-item clicks: `own_targets = True`, one region per item with the target `(tag, i)`.
- Animation: call `frame_now(buf, fps)` (`tuitela.widget`); never add a frame counter to the model.
- Nodes never change once built. A view returns new nodes; `lazy`, `each` and measured heights rely on it.

`tuitela/widgets/data/list.py` is the reference widget, `widgets/input/select.py` shows `open` and
`widgets/input/toggle.py` a widget over a plain value. A new widget is exported in `tuitela/__init__.py`, tested,
shown in the demo and, where it fits, in an example (and in the chat example for library features it can use).

## How to work

Test first: write the failing test, make it pass, then clean up. Test behavior through the whole App, not
construction:

```python
from tuitela import App
from tuitela.testing import Tester, assert_snapshot

t = Tester(App(Review(), view), (40, 8))
t.press("right", "right", "enter")
assert t.model.rating.stars == 2
```

- `Tester` drives focus, widgets, dialogs and toasts: `press`, `type`, `click(target)`, `scroll`, `paste`, `drag`,
  `hover`, `resize`, `send`. `t.tick()` fires active timers once; `Tester(app, cmds=True)` runs thread cmds and
  `work` inline.
- `Tester.batch(*msgs)` applies messages read together, as one terminal read; use it for bugs that only show
  with key bursts.
- `render_to_string(node, w, h)` for a node alone; `assert_snapshot(app_or_node, w, h, path)` for whole frames.
  A missing snapshot fails. After an intended visual change, rewrite them with
  `TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q` and look at the diff before committing.
- Tests mirror the package (`tests/core/`, `tests/widgets/<group>/`, `tests/demo/`, `tests/examples/`...).
- `docs/<group>.md` and the index in `docs/README.md` are written from the demo pages (the module docstring, the
  sample, the image). After changing a page, rewrite them with
  `TUITELA_UPDATE_SNAPSHOTS=1 uv run --group dev pytest -q tests/docs`; never edit them by hand. A new page needs
  its image in `assets/images/pages/` (a GIF of it in use, or an SVG still when nothing on it moves), and every
  public node must be in some page's sample.
- The site is gathered in `build/docs` by `scripts/docs.py` (CONTRIBUTING.md, "The documentation site"). A page written by
  hand goes in `nav` of `zensical.toml` (only those are published), and `tests/docs/test_site.py` runs its code. A
  ` ```python preview ` block gets its pictures from the build, and `<!-- api: Name -->` the table of arguments. A
  widget, container or dialog that is new or changed updates its page in `docs/components/`. `task docs-build` must
  end with no issue.

## Checks

All of these must pass before a commit:

```bash
uv run --group chat task check    # lint, type, sec and test, in this order; each one is a task of its own
```

The commands are in `[tool.taskipy.tasks]` of `pyproject.toml`. Judge each by its exit code, not by its output.

## Performance

- Measure before and after any change to rendering, layout, diffing or routing (`TUITELA_PROFILE=1` on a real
  app). A change that makes frames slower needs a reason.
- Built nodes never change; caches depend on it.
- Large data draws only what is visible (`List`, `Table`, `Tree`, `Log`, `Viewport`, the editor). Keep it that
  way: no work proportional to the whole data per frame.
- `import tuitela` loads almost nothing. Do not import heavy modules at package import time.

## Security

- No control character from data reaches the terminal. `Buffer.put` draws C0, DEL and C1 characters as visible
  pictures; do not write raw strings to the terminal around it. Links pass through `safe_link` (only `http`,
  `https` and `mailto`, control characters removed).
- Explorer: every create, rename and delete goes through `guarded` and `checked_name` in
  `examples/explorer/files.py`: the path stays under the opened folder (links resolved), names are one path
  component, nothing is replaced.
- Editor: writes are atomic (a temp file in the same folder, then a rename).
- Chat: the API keys come from the form of `alt+c` or from `OPENROUTER_API_KEY`. They are kept in `auth.json` in
  the chat's state folder (mode 0600), and never reach a prompt, a conversation, a log or the project. The variables
  of `alt+v` are in the same file, under the same rules. A hidden one (a secret) goes only to the environment of a command
  that names it, through `run_with_secrets` in `agent/shell.py`, which asks the person every time, in every mode, and
  masks it in the output. No other command gets it, nor one left running: the logs in `.pydantic-ai-harness` are not
  masked, and are closed to the file tools and to mentions. Where bubblewrap runs, commands do not see the state
  folder nor the sockets of the session and of tmux, and the chat does not start with a link on the way to that folder
  or in it: a command could change what is behind one (`agent/sandbox.py`). Another agent (`agent/acp/`) is a program
  the person added, in the same sandbox, always in its mode that asks. What it asks goes through the dialog, the modes
  and the read rules, one answer at a time, by the command and the paths it gives, never by its title; what is not
  understood asks, and so does, in every mode, a command with a program the assistant could not run (`rm`). It reads
  files without asking. The keyring is only for one the person let use it, through a bus with nothing else. It has none
  of the tools of the chat, and Home, sub-agents, `/goals` and `/loop` do not take it. An MCP server
  (`agent/servers.py`) is on only for the projects where the person turned it on, never from a file of the project, and
  gets only the variables
  named in its form. What holds in every mode is in `agent/guardrails.py`: keys masked before the model reads them (by
  shape, and by value for the keys and secrets the person keeps, also in what they write and attach), no
  masked key written back, what cannot be undone asks (`IRREVERSIBLE`, rules of the harness, never with "don't ask
  again"). The hooks and instructions of the user are in `tuitela-own` in the state folder; the agent's file tools
  refuse it, a link in it stops the turn, and hooks are never loaded from the project. A recording (`agent/voice.py`) starts only when the person asks, goes only to a provider they added, and is deleted
  whatever happens. A server is stopped from the panel only after a question, if it is still the same program
  (`agent/machine.py`). File and shell tools work only
  inside the project folder, and follow the read rules (`agent/reads.py`), as do the files a command names; `@` mentions refuse secrets (`.env`, keys, SSH files) and paths outside the project, also
  after following links. Writes and commands go through the permission dialog, `read-only` by default. The only commands that skip it
  there are those of `agent/basic.py`: a closed list that only reads, with paths inside the project and no secret, no
  expansion, no link and no redirection to a file; what is not wholly understood asks. So do the ones the person
  allowed in the settings (`agent/grants.py`): a closed list of tests, builds, `git status` and `git log`, never what
  asks in every mode or in `auto`, nor a line that names a secret or the state folder, and not in a turn another chat
  started, except one a message of Home starts in a chat it opened (below). A command that only does what a file tool does
  is refused before any question (`agent/instead.py`): a habit corrected, not a guard. The files a command changed are
  told with the text of a secret file left out and keys masked, by git run as for a worktree (`agent/worked.py`). Tests and builds run the project's code, which the screen says. The agent's
  notes about a project stay in the chat's state folder, never in the project; in `read-only` they ask too. One for
  every project asks in every mode (`GENERAL_WRITES` in `agent/notes.py`). What `/tidy` proposes is written only after
  the person accepts it, seeing the whole text, and never from the result of a tool (`agent/upkeep.py`). The
  agents, skills and rules of the person are on shelves in `tuitela-own` too (`agent/library.py`), under the same rules.
  The terminal of `f3` is the person's shell, outside the dialog and the sandbox: nothing of an agent is typed there but
  a block the person clicks, whole on the screen and with no character that does not show, only at a prompt of the shell
  and never twice (`ui/terminal.py`); a long one asks first. The assistant only reads it, with every key and secret
  masked, also when broken in lines, and not in a turn another chat started (`agent/terminal.py`). The end of a clicked
  command starts one turn, in the mode of its conversation, unless that reading is off.
  A repository of skills (`agent/fetched.py`) is untrusted: `https` or `ssh` only, no hook and nothing of it runs, no
  links, and only what the person saw whole and accepted is written, turned off. What the person wrote for Claude Code
  (`agent/mine.py`) is read only when they ask, from their home folder and never from a project, without following a link
  to a secret; it passes by the same window, and starts on. An artifact (`agent/board.py`) is data checked against a closed list of components, with limits of size and depth, and is checked again when read from disk;
  its buttons only write in the field, one visible line that is not a / command, and never send. A document
  (`agent/document.py`) is text checked in the same way, with no character that does not show, and reaches the disk only
  when the person saves it (`ui/board/save.py`): inside the folder of the chat, never its state folder, through no link,
  and over another file only after a yes. What the person can rewrite of what a model is told (`agent/prompts.py`) is
  on their shelves in `tuitela-own`; what protects them is a fixed part said beside it, never inside it. The places the
  app fills are replaced, never formatted, and a text that is empty, a link or lacks one stops what uses it. A text of
  a permission mode is only words: the mode itself is in code. The
  chat that is always there (`agent/home.py`) has no sub-agents it waits for, only background tasks; it reads its own
  terminal. Its file and shell tools (`agent/hands.py`) name a project in each call,
  one of those it can open chats in, and each runs as a chat of that project would, with its guards; in a turn another
  chat started they are `read-only`, with nothing you allowed, every read and command asks, for that call alone
  and never with "don't ask again", and they change no project where a chat works. It opens
  chats only in folders the person opened and in its general folder, a chat it opens begins its task in
  `read-only`, or, for one that edits, in the mode the person chose (`Prefs.handed_mode`); its agent cannot ask for
  more, and later messages of other agents are `read-only`, asking. But one Home sends, in a turn the person started, to a
  chat it opened (by the link Home keeps, `handed`, and the sender the app writes, never a name) keeps the lower of the
  chat's mode and that one, and its turn reads no other message (`from_home` in `agent/mail.py`). Only the person changes a mode (`ui/mode.py`), and a turn the person did not start asks before each chat. It archives only
  chats it opened, never one at work or with a draft, and asks in such a turn too. Agents know a
  chat by the name of its file, never by its number, which another chat has the next time (`agent/mail.py`). An agent
  that goes on alone (`/goals`, `/loop`) has a limit of turns, one of money when the price is known, and the questions of any turn. What
  the person writes to a sub-agent (`ui/side/`) is masked as in a message, and its turn has the guards it had with the
  assistant. The side chat (`SIDE` in `agent/roster.py`) has no tool that writes or runs, in any mode, and a text
  selected on the screen reaches a field only by a click on its button, and is masked when sent.
  A background task (`agent/jobs.py`, `ui/jobs.py`) is a sub-agent in a turn of its own. Its mode is never above that
  of the turn that launched it, nor, for Home, above `Prefs.handed_mode`: that is its ceiling (`Task.ceiling`). When
  the person changes the mode of the conversation it goes down and up with it, never above the ceiling. Nothing said
  with "don't ask again" goes to a task. The app decides this from the turn, never from what the model says. In a turn
  another chat started, the task is `read-only`, with nothing you allowed, and so is the turn its report starts; one of
  Home then asks before each read too. Home names a project as in `agent/hands.py`. A task has no tool to start another
  one, nor to give work to anyone, and the side chat, other agents, `/goals` and `/loop` do not start any. One that
  edits does not start in a folder where another chat works, and counts as work there (`works_in`). One an agent starts
  writes only the files it was given, and nobody else in the conversation writes them while it runs (`agent/owned.py`);
  it holds in the file tools, not in commands nor in other agents (`agent/acp/`), and in one conversation. Its report is
  masked and goes to the model as data. The turns that reports start count with those of messages (`WAKE_LIMIT`), and
  none starts after the person stopped the task or the assistant. What another chat wrote stays in the history, so such
  a turn has the rights of the person only when nobody else wrote since they did: `Talk.peers` keeps who did, it is
  saved with the chat, and only a word of the person clears it (`YOU_WROTE`). After another chat it is a turn of that
  chat, `read-only` and asking; after Home alone, one of Home. Each task has its own limit of money and tokens, so
  agents start at most `MAX_LAUNCHED` in a conversation until the person writes. In Home such a turn asks before each
  chat and task, as one of `/goals` does, and what it sends is not marked as the person's (`unasked`).
  The worktree of a chat (`agent/tree/`) has the grants, read rules, variables, servers and notes of its project, by a
  record in the state folder and never by a file of the worktree. What the read rules do not let be read is not copied
  to it, git runs there without your keys, the state folder in sight (where bubblewrap runs) or hooks, and it is removed
  only when it is as it was made.
- Subprocesses take argv lists, never a shell string. No secrets in code, tests or snapshots.

## Commits and docs

- Work lands on `dev`; `main` gets it by pull request, and releases are tagged on `main`.
- Conventional commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`, `perf:`. Commit only
  when asked.
- A user-facing change updates its page of the site (`docs/`) and `CHANGELOG.md` in the same commit. The READMEs
  stay short (what it is, install, one example, one image, the link): change both only when one of those changes
  (`README.pt-BR.md` is the same content in Brazilian Portuguese; code stays in English). New code must run.
- A new widget, effect or pattern, or a renamed one, also updates `skills/tuitela/` (its code and names are tested in
  `tests/docs/test_skill.py`).
