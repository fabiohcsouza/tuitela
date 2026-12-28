# Changelog

All notable changes to tuitela. Versions follow [Semantic Versioning](https://semver.org/); before 1.0 the API can
change in any minor version.

## [Unreleased]

## [0.3.15] - 2026-12-28

### Fixed
- Chat: a command left in the background ends with the app also when the app is killed with `kill -9`.

### Changed
- The documentation site uses zensical-folio 0.0.11.

## [0.3.14] - 2026-12-27

### Changed
- The documentation site is built again after each release, so its header shows the new version, and it uses
  zensical-folio 0.0.10. The code of the package is the same as in 0.3.13.

## [0.3.13] - 2026-12-27

### Security
- Chat: on Linux, saving a document writes into the folder it checked, even when another program swaps that folder
  for a link at that moment.
- Chat: the commands you allowed in the settings skipped the question also in a turn another chat started. They ask
  again there; only a turn that a message of Home starts in a chat it opened has them, as before.

### Added
- A documentation site: install, tutorials, guides and a page for each component, with pictures drawn from the code. It has an About page,
  and the README and PyPI link to it.
- On the site: a page for each example, the manual of the chat, and guides for dialogs, writing a widget, app options
  and performance. Every public name has a docstring, most with an example of use. The READMEs are now one screen long.
- Chat: a background task that an agent starts has the files it edits (`files` of `run_in_background`): it writes no
  other with the file tools, and the assistant and the other tasks do not write them while it runs. Two tasks with files
  that cross do not both start. A task you start with `/bg` has no such list. Commands of the shell are not checked.
- Chat: a Prompts section in the settings (`/prompts`) with the texts the chat tells a model. The instructions of the
  agents, of the side chat, the summaries, `/tidy`, `/goals`, `/loop` and a text for each permission mode are yours to
  edit, compare with the original and put back; what protects you is shown as fixed. An update never erases yours and says
  when the original changed. An empty text of yours for an agent now stops the turn and says so, where the original was
  used in silence.
- `Select(look=, label=)`, as in `Input`: "box" draws its own border with the label as the title, and "underline" and
  "filled" write the label before the value. A `Panel` around a `Select` for the border is no longer needed.
- Chat: the assistant writes documents (a plan, a report, a script): one line in the conversation, the whole text on the
  whiteboard (`f9`), with a part of it to select and answer, Source, Copy and Save…. Nothing is a file of the project until you
  save it, and a file already there is replaced only after you confirm.
- Chat: a tasks pane beside the conversation, opened by `/tasks`, the `tasks` count above the field or the Tasks line of
  the side panel. It has a card for each sub-agent, background task and command that runs, and for the loop and the
  goals, with a button that stops it. A card opens to what was asked, what it is doing and what came of it. Stop all
  tasks asks first, and what finished is folded at the bottom.
- Chat: background tasks. `/bg <task>` gives work to a sub-agent (`/bg reviewer review the last commit` names it) and
  the conversation goes on; the assistant and Home start them too, up to four at once. They are in the tasks pane and
  not in the list of chats, their report enters the conversation at the end, and a button turns one that ended into a
  chat. Agents start at most ten until you write again. The answer of the assistant no longer waits for a sub-agent in
  the background.
- Chat: a click on a paste or quote marker, or `alt+o`, shows its text; in a message already sent, it shows the message
  as it was sent.
- Chat: the list of chats, "Handed out" and the chat finder (`ctrl+g`) show how many steps of its plan each chat has
  done ("Working 3/7"), and Home hears it when it asks how its tasks are going.
- Chat: a command that only does the work of a file tool (`cat` on a file, `sed -i`, `echo`, `tee` or a heredoc into
  one, a script inside the command) is refused, and the assistant is told which tool to use.
- Chat: Changes also shows the files a command changed, in a git repository.
- Chat: while you read further up in the conversation, a button at the bottom, in the middle, goes back to the end.
- Chat: a chat that edits a project where another one is working goes on in a git worktree of its own, with the changes
  that were not committed. Closing the chat removes it when there is nothing new in it.
- Chat: another agent can answer in a chat, over the Agent Client Protocol: Codex, Antigravity or any program that
  speaks it, added in `alt+c`. It asks before it writes and runs, and the mode of the chat decides.
- `App(select_menu=[("Reply", reply)])` shows buttons beside a text selected with the mouse; each calls
  `reply(model, selected)`, with the text and the path of its widget (`Selected`). A drag also selects in the editor.
- `Modal(side="right")` puts the window at an edge.
- Chat: a text selected in the conversation, the terminal, a file or an artifact has two buttons. Reply puts it in the
  field as a marker that says where it came from; Ask in side chat asks about it apart.
- Chat: the side chat (`alt+q`) answers about the conversation while the assistant works. It only reads, and the
  assistant does not see it.
- Chat: "From Claude Code", in the settings, brings your agents, skills and rules of `~/.claude` and `~/.agents`. You see
  the whole text of each one and keep those you accept.
- Chat: `/usage` reports tokens and cost by day, week, month, conversation, project, model and block of five hours, and
  the side panel shows the totals of today and of the open block. It takes the place of `/tokens`.
- Chat: `/tidy` also reads the conversation of Home, and goes on in a long conversation from where it stopped.
- Chat: Home reads, searches and edits files and runs short commands in the projects you have opened, under the
  guards of each one, and hands out only the long tasks. In a turn another chat started these are `read-only`,
  and each read of a project and every command asks you first, for that call alone.
- Chat: a long task goes on by itself past the requests of one stretch (100), up to what a task may spend ($5.00 or 20
  million tokens), all set in the settings. A limit keeps the conversation, says which it was and offers Continue
  (`alt+k`); Home hears that the task did not finish. It replaces the limit of 50 requests, shared with the sub-agents.
- Chat: a tool that fails goes back to the model with the reason, and the turn ends only when the same call keeps failing
  the same way. `write_file` makes the folders it misses. A turn that fails keeps all it did.
- Chat: the agents are reminded by the app of a list of steps left behind, and sub-agents that write keep one of
  their own. The default instructions say when to keep a list, to use the file tools, to take a worktree when another
  agent works in the project, and to say what was checked. The list no longer stands still: a step is updated by the
  number the model sees.
- Chat: that reminder waits while Home waits for a chat it opened, and does not come after a limit. The numbers of the
  list stay the ids after a step is removed. In a turn another chat started, each call of Home to an MCP server asks
  first. After a limit, only you give the task another one: messages of other chats and the end of a command wait. A
  sub-agent you write to has the limits of the settings.
- The chat has read rules by path (deny, ask or allow) for its file tools and for the files a command names, in every
  mode and for sub-agents. `.env`, keys and `~/.ssh` are denied from the start; `.env.example` is not. The settings
  (Permissions) list them and add or remove yours.
- `Autocomplete(lines=)` with a `Field(multiline=True)` is a message field that grows with its text: shift+enter,
  alt+enter or a backslash before enter start a new line, and enter still sends.
- The chat takes messages while the agent works: enter queues them, they go with its next request, and each can be
  edited or removed. `alt+g` (Send now) interrupts the answer, but never a tool that is running.
- The chat goes home with `alt+a` also from the settings, the chat of a sub-agent and the terminal, and the footer
  shows the key.
- The chat example brings back the open chats when it opens again, and the agents it cut go on, without running again
  what may have run. A setting can ask first, or have them wait. Messages that were waiting come back held.
- In the chat, a `@` mention follows the read rules, and the keys in the files it attaches are masked. The commands you
  allowed also run in the messages of Home to a chat it opened, and the branch shows in a git worktree.
- Chat example: the assistant and Home answer about the chat itself. A read-only tool, `app_help`, gives them the
  shortcuts, commands, settings as they are now, permission modes, where the files are and the chapter of the README.
- `fx.menu(by=)` opens a menu next to a widget, `current=` marks an item, and `MenuItem(label, checked=)` is a switch
  that leaves the menu open, for picking several.
- `fx.pick_look()` is the look dialog of the gallery, for any app: the theme, the borders and the look of each widget,
  applied at once. `more=` adds settings of your own.
- Chat: what Home sends, in a turn you started, to a chat it opened keeps the mode of that chat, up to the one you
  chose for the chats Home opens.
- Chat: Home names the chats it opens with a short title and can rename them; a name you give stays.
- `fx.choose(keys=)` adds keys of your own to a choice, each with its `callback(model, key)`.
- Chat: an `edit` permission mode, which writes files without asking and asks before commands. A chat that Home opens
  for a task that changes files starts in it, or in the mode you choose in the settings, and says so.
- Chat: `shift+tab` changes the mode at any time, also while the agent works or asks for a permission.
- `fx.focus_next()` and `fx.focus_previous()` move the focus as tab and shift+tab do.
- With `App(select=True)` a drag selects and copies the output of a `Terminal`, unless its program asked for the mouse.
  `TerminalState.busy` says that a program runs in the shell, and `screen.text()` gives all the output that is kept.
- `Markdown(on_run=)` puts a ▶ on the blocks of shell commands, which gives the command to your function. Their long
  lines wrap, so all that would run is in sight.
- A warning, a log or the error of a thread no longer lands over the screen: what Python writes to stderr while an app
  runs is shown when it closes.
- `update.mount(sub, when=, takes_keys=True)`: a page that covers the others takes every key while it applies.
- Chat: the settings have **Permissions**, where you list tests, builds, `git status` and `git log` that run without
  asking, for this project or every project; and, in **Model**, a fast model (summaries and `/tidy`), one for the
  sub-agents and one for the chats Home opens.
- Chat: each conversation has its own model, thinking and tools, picked in a row under the field, and each sub-agent its
  own model, picked by you (`/agents`) or by the assistant when you ask.
- Chat: a tab for each conversation, with `×` and `+`. The list on the left has the sub-agents under their conversation
  and how many conversations are in each state.
- Chat: a row over the field with the permission mode, the cost, the time and buttons for the changes, the plan, the
  tasks and the panels; the plan as a list with the time of the current step; and under each answer its model, its time
  and its speed.
- Chat: every question of the assistant also takes an answer you write, besides its options.
- Chat: `alt+r` writes down what you say, with OpenAI or Groq.
- Chat: the side panel has what fills the context, the MCP servers that connected, the files the assistant made, the
  servers running in the project with a button to stop them, and the CPU, the memory and the disk.
- Chat: your own agents, skills and rules, on in every project or in some, written in the editor of the chat. The
  instructions of the assistant and of the sub-agents it starts with can be changed too.
- Chat: skills from a git repository, read whole before you accept them, and off until you turn them on.
- Chat: the assistant can answer with artifacts: tables, charts, diagrams, drawings and buttons made of components of
  tuitela. `f9` opens a whiteboard with the last version of each.
- Chat: a ▶ on the commands of an answer runs them in your terminal (`f3`), and the assistant can read that terminal and
  wait for the command to end. It cannot type there, and the tools under the field turn the reading off. When a command
  started with ▶ ends, the assistant goes on from its output.
- Chat: `alt+l` changes the look (theme, borders, tabs, fields, spinner), which is kept between runs.
- Chat: Home archives the chats it opened, when you ask.
- Chat: it opens in Home. Home hears of every task it gave: when the chat ends without writing back, fails or is closed
  in the middle, the app tells it, and an answer that was cut is saved as far as it went. The lists show an agent that
  gives no sign for three minutes, and Home can say how each task is going.
- Chat: short commands that only read the project (`ls`, `cat`, `grep`, `cd`…) run without asking in `read-only`. The
  agents are told to keep their commands short.
- Chat: a paste of more than 3 lines or 800 characters shows in the field as a marker, `[Pasted text #1 +120 lines]`, and
  the agent gets all of it, with its line breaks. Deleting the marker deletes the paste; undo and `↑` bring it back.
- Chat: "archive" in `ctrl+p` takes chats and projects off the lists, and "bring back" returns them.
- Chat: the settings (`f2`) are a window with sections and a search, and come back where they were after a file they opened.
- Chat: `ctrl+p` lists every option by subject, each with its key. It had only the help, the theme and quit. The `/`
  menu keeps what acts on the conversation and the agent; the configuration, the projects, the files, the panes and the
  theme are in `ctrl+p`, with keys such as `alt+p` (project), `alt+c` (providers) and `alt+m` (model).
- Chat: `alt+c` adds a provider (OpenRouter, Anthropic, OpenAI, DeepSeek, Groq, Ollama or any address compatible with
  the API of OpenAI or of Anthropic) in a form that asks for its key and keeps it, readable only by your user. `/model`
  lists the models of all of them, and the next chat starts with the one picked last.
- Chat: `alt+v` keeps tokens and settings for the commands of the agent, each with a description that tells it when to
  use them. A secret goes only to a command that names it, after you allow it, in every permission mode, and is masked in
  what that command prints. With bubblewrap (Linux), commands do not see the folder with your keys.
- Chat: rules that hold in every permission mode. Keys in files, pages, output and messages are masked before the model
  reads them, `git push`, `sudo` and the like always ask, and an agent that repeats itself is told so.
- Chat: `alt+s` adds MCP servers, each one off until you turn it on for a project.
- Chat: `alt+h` opens a Python file of Pydantic AI hooks, which run around the tools of the agents and can refuse a
  call. `alt+i` opens your own instructions. Both are for every project or for one, and stay out of the
  repository.
- Chat: `/memory` has a second notebook, read in every project, and can write, edit, archive and bring back a note. The
  assistant asks before it writes a note for every project, in every permission mode.
- Chat: `/tidy` reads the conversations that ended and proposes notes to write, merge or archive, in a list to accept or
  refuse. A setting makes it read them by itself.
- Chat: a conversation no longer fills the window of the model: old turns become a summary on their own, and the
  assistant can search all that was said.
- Chat: `/goals` lets the assistant go on by itself through a list of goals, up to a number of turns and of dollars, in
  the permission mode you choose for it.
- Chat: a sub-agent is a chat, in a window over the conversation: what it was asked, thought, ran and answered, and a
  field to write to it, while it works or after. The assistant can start one with a copy of the conversation.
- Chat: `/loop 5m prompt` runs a prompt now and again every so often. Without an interval the assistant chooses when,
  and it ends by itself, at a limit or with `/loop stop`.
- Chat: `alt+a` goes to Home, a chat that is always there, apart from the projects. It keeps what was said between uses,
  and hands tasks to chats it opens in your projects, or in a general folder (`~/.config/tuitela-chat/general`), whose
  answers come back to it. Its side panel has the state of each task.
- Chat: a message from another chat that nobody read is kept when the app closes.
- Chat: the prices of the Claude models of Anthropic, so the cost and the dollar limit of `/goals` work with them. What
  comes from the cache of a provider counts at its own price.

### Changed
- `Select` follows the library look (`look.input`), like `Input`. With the default, "plain", it shows the value and the
  arrow with no `$surface` block and starts at its first column; `look="filled"` paints the block.
- Chat: the Goals, Loop, Sub-agents and Background sections of the side panel are one Tasks line, which opens the tasks
  pane, and `/tasks` shows that pane in place of a search.
- Chat: the assistant and Home do the short work themselves, and hand out only what is long or can go on apart.
- The widgets under a `Modal`, or an `Align(backdrop=True)`, take no focus, keys or clicks while it is there, without
  `fx.push`.
- In a `Modal`, the arrows, pgup, pgdn, home and end that nothing else takes scroll its `Viewport`.
- A `Viewport(anchor="bottom")` that scrolls by itself stays where the reader scrolled to when content is added.
- A `Switch` or `Checkbox` without a label shows the focus on its mark.
- Chat: the terminal (`f3`) and the debug pane (`f8`) open under the field, also in focus mode, where they were out of
  place.
- Chat: on Python 3.15 it opens in under a second, and loads the libraries of the agent after the first screen.
- Chat: the panels, the messages and the field line up, the side panel leaves out the sections with nothing to show,
  and the welcome card goes away with the first message.

### Fixed
- `Markdown`: a long line in a fenced code block wraps instead of being cut at the edge.
- Chat: with two sub-agents of the same name at work, only the one that asked you something says it needs you.
- Chat: a saved message with something that is not text (a damaged or hand-edited file) no longer breaks the
  search of past conversations.
- A click on a `Clickable` was lost when the model had changed since the last frame: in the chat, a link such as the
  `tasks` count could ignore the mouse.
- An `Input` or `Select` with the "box" look drew nothing where it gets a single row (`Autocomplete`, `Finder`, a cell of
  `Table`, the ":" line of the editor). It shows without the border there.
- `Markdown`: a text of many `[`, one very long word, a very wide table cell or a table with many empty columns froze the
  screen for seconds or minutes. A link whose text has a bracket in it, as `[x [y](url)`, now links only `y`.
- A dialog that opened over another, from a message the screen under them took, showed the text of the first and sent the
  answer to the second, or ended the app when they were of different kinds. In the chat, two requests of agents at the
  same time could show one command and allow the other.
- A text of several lines pasted in a terminal keeps its line breaks: most terminals send them as `\r`, and a field
  showed the text in one line, with `␍` in place of each break.
- A selection made with the mouse no longer ends the app with an `IndexError` when the terminal gets smaller.
- Chat: the conversations show about two seconds after the app opens. They waited for all the libraries of the agent,
  more than ten seconds; now their text comes first and their history a few seconds later.
- Chat: your keys and the secrets of `alt+v` are masked by value in what the tools give the model, in your messages,
  notes and goals, and in the files you attach, also when they have no known shape.
- Chat: a file attached with `@` that is cut says how much of it went, and a request shows the characters that do not
  show as their codes.
- Chat: a conversation that cannot be saved says so, also when the app closes. Before, it failed in silence.
- Chat: notes that give orders to the model or hide text are neither written by the assistant nor read by it.
- Chat: `tree -L +9` and `du -d 0x9` ask before running, as other depths past the limit do.
- Chat: the window of a sub-agent scrolls with the wheel, the keys and its scrollbar; the wheel scrolled the
  conversation behind it, also with the settings open. It stays put while the sub-agent writes, and closing it gives
  the focus back to where it was.
- alt+enter is read as `alt+enter` also in terminals without the kitty protocol.
- `Tester.tick()` also fires the timers of the screens under a dialog, as the App does.
- Chat: the permission dialog shows the whole command: a long line was cut without a sign.
- Chat: the permission dialog of a write shows what it changes, with line numbers, or why it cannot. A file that changes
  while you read is not written.
- A child with `grow` keeps its `min_height` (`min_width` in a row) when there is little room.
- The buttons of `fx.choose` go to another line when the terminal is too narrow for them.
- A `Form` taller than the `Viewport` around it scrolls to the field with the focus.
- Editors and type checkers find `ListGroup` in `from tuitela import ListGroup`.

## [0.3.12] - 2026-12-23

### Added
- `SequenceView(compact=True)`: a step per row, with the text in the arrow, the participants without boxes and the
  ladder across the whole width. Long texts are cut with `…`.
- `detail=` in `message`, `reply` and `stream` of a `Sequence`: a muted line under the arrow. In the demo's call
  ladder, `d` shows there the address and port of the SDP, the codec, or both.

## [0.3.11] - 2026-12-23

### Added
- Eight layouts for a whole screen: sidebar, list and detail, workbench, dashboard, chat, board, steps and reading,
  each with its narrow form. The demo shows them live on the Layouts page, and the skill has their code to copy.
- Chat: several conversations at once, each in its own project folder, in a list that says what each agent is doing
  (Working, Needs input, Ready for review, Failed, Idle). `ctrl+n` opens one while the others go on, `alt+↑/↓` and
  `ctrl+g` move between them, `/project` opens another folder and `/close` takes one off the list.
- Chat: the assistant hands work to three sub-agents (explorer, reviewer, worker), also in the background, and leaves
  commands running. The Tasks section and `/tasks` show what each one is doing and stop it. Agents of different
  conversations write to each other; a message wakes an idle one, which asks before every write and command.
- Chat: `f6` opens the files of the project beside the conversation, with a tree, previews and a modal editor
  (`/edit`). An open file follows what the agent writes, and your unsaved changes are never replaced without asking.
  The editor opens and saves only inside the project. `f7` is focus mode: it hides what surrounds the conversation.
- Chat: the assistant follows the project's `AGENTS.md` or `CLAUDE.md`, writes a plan, and keeps notes about each
  project for later conversations (`/memory`). The side panel shows all three, and the files it changed, each with its
  diff (`/changes`). `f8` opens the debug pane, with every request, answer and tool of the agents.

### Changed
- Games and timers: Todo deletes a task and brings it back (`x`, `u`); Pomodoro has a long break after four cycles and
  can skip one; Countdown takes named timers and starts a finished one again; Merge takes back 50 moves; Blocks shows
  the next three pieces and the best score; Snake shows how far the next speed is.
- Monitor and Stress: each panel picks its content by its width, so no number is cut. Monitor shows many cores as
  blocks, with the busiest one named.
- Pipeline: `u` undoes, a new box lands on a free place, and a box says which input it still needs.
- Explorer: `f5` reads the folders again; an empty, unreadable or capped folder says so. The preview follows a file
  that another program changes.
- Editor: `f1` lists the keys in a list that scrolls and filters; errors are in plain words; a new file joins the
  finder. Saving over a file that changed on disk asks first, and `:e!` reads it again.
- Mux: `ctrl+b ?` lists every key, `n` and `p` change tabs. Terminal: the key that quits is always on screen.
- Inline: leaving a question prints one "cancelled" line, and a cancelled password no longer shows its length.
- Chat: a question lists its options with what the marked one means, and takes several answers when it should; the
  arguments of a tool read as text (`ctrl+r` shows them whole); without a key the message you typed stays in the
  field; the header shows the mode and the thinking level; Sonnet and Opus are the 5.6 ones.
- The `chat` dependency group, used only by the chat example, installs on Python 3.12 or newer, which the example
  needs. On Python 3.10 it brought a `pydantic-ai-harness` with a known vulnerability (CVE-2026-114386).

### Fixed
- `TextArea`, and `ModalEditor` in insert mode: enter keeps the indentation of the line; the cursor went to column 0.
  Pasted text stays as it is, except in a terminal without bracketed paste: there a paste arrives as typed keys, and
  enter indents.
- `fuzzy_filter` and the finder: a path typed whole comes first; a longer one with the same letters could win.
- Thousands of edits made while the app keeps the first model no longer print a `RecursionError` when it goes away.
- `Viewport(anchor="bottom")`: `pgup`, `pgdn`, `home` and `end` go the way they say; they were swapped.
- Chat: with tools running side by side, each result goes under its own call; it went under the latest one.
- Chat: a resumed conversation keeps the full results of its tools, and an `@` file shows its right line count.
- Editor: a file with Windows line endings keeps them; an edit at the end of a line broke that line.
- Todo: a rename stays with its task when the mark moves meanwhile.
- Mux: closing a dialog gives the keyboard back to the shell.

## [0.3.10] - 2026-12-23

### Added
- `SequenceView` as a call ladder, all of it optional (a sequence without it is drawn as before):
  - `aside=` on `message`, `reply` and `note` (and `SequenceStep`): a short text at the left of the step, such as
    "+0.213". The column takes room only when some step has one.
  - `style=` on the same: the color of the step's text and arrow, a theme token or a `Style`.
  - `Sequence.stream(a, b, text)`: a two-way line (`◀═══▶`) between two participants.
  - `SequenceView(selected_step=m.step, on_pick_step=show)`: ↑/↓, a click and enter call `show(m, index)`, the index in
    `Sequence.steps`; the marked step is highlighted. Participants are still picked with `on_pick`.
  - `SequenceView(gap=1)`: blank rows above each step, inside the highlight of the marked one.
  - `SequenceView(sticky=True)`: the participants stay at the top of the `Viewport` while the steps scroll.
  - `Sequence.detail("Alice", "192.0.2.1")`: a second line in the box of a participant.
- A `Viewport` that scrolls by itself keeps the marked step of a `SequenceView` in view, until you scroll away from it;
  moving the mark brings it back. A widget of your own gets the same by returning the part it marks from
  `Widget.spot(rect)`.
- `Code(text, "http")`, or `"sip"`: colors for HTTP and SIP messages (start line, headers and body).

### Changed
- `SequenceView`: the boxes of the participants have the border of the library (`look.border`, square by default), as
  a `Panel` does; they were always rounded.
- `SequenceView` draws only the steps on screen, and adding a step no longer checks the ones before it. With 5000 steps
  a frame takes 2 ms instead of 130, and an append 0.07 ms instead of 2.
- `Viewport`: a widget taller than the window that takes the focus while it fills it stays where it was scrolled;
  before, the window jumped to its top.
- The gallery: each group of the menu has an icon, and `ctrl+b` (or `◧`) folds the menu to its icons instead of hiding
  it. A bar at the top has the File, View, Go and Help menus, the menu starts with the name, and a toolbar over the
  page has the fold, back and forward buttons, the path of the page (each part is a link) and the search. The
  icons are two rows high; `Icons` in its Look dialog makes them one. The Shell page shows how to
  build the same frame. Under the page, from 42 terminal rows up, links open the previous and the next one
  (`alt+up` and `alt+down` at any size).
- Typing in a huge text no longer copies it: in a 10 MB file a key takes under 1 ms in `TextArea` and about 1 ms in the
  insert mode of `ModalEditor`, from 8 and 6 ms. `Field.value` is still a `str`, put together when it is read;
  `Field.content` is the same text without that cost, for code that runs on every key.
- `wrap=True` in `TextArea` and `ModalEditor`: an edit of a huge line wraps again only the rows from the edit to the end
  of the screen (1 MB in one line with accents: from 185 ms per key to about 2 ms).

### Fixed
- `wrap=True`: a wide character after a row that starts with a space no longer goes past the width.
- `ModalEditor(wrap=True)`: a selected line break shows on the last row too.
- `pgup`, `pgdn`, `home` and `end` scroll a `Viewport` also when the focused widget inside it starts above the window or
  is out of view.

## [0.3.9] - 2026-12-23

### Added
- A skill for AI coding agents that write apps with tuitela, in `skills/tuitela/`: which widget, layout or effect to
  use for each case, the patterns and the mistakes to avoid. Install it with `npx skills add fabiohcsouza/tuitela`.
- `Finder` and `fx.find`: `ListGroup` headers among the items, as in a `List`. They show until something is typed.

### Changed
- `Header(busy=True)`: the spinner is after the title, not before it, so the title stays in place when it shows.
- Gallery: it uses the frame of the Shell page. The header has a search field that opens the commands (`ctrl+p`), with
  the pages in their groups, and buttons to go back and forward (`alt+left`, `alt+right`) and to hide the menu
  (`ctrl+b`). Theme, Look and Help are pinned under the menu.

### Fixed
- Gallery: with the focus on the menu, the footer no longer dims `q`, `ctrl+p` and `ctrl+t`, which work from there.

## [0.3.8] - 2026-12-22

### Added
- `Tabs(..., trailing=node)`: an item one row high right after the last tab (under it in a column), such as a "+"
  that opens a new tab. It takes its own clicks and stays in sight when the row scrolls.

### Fixed
- A `Clickable` drawn over a widget that takes the focus (with `Layers`, for example) gets its click; before, the
  widget under it took the click.

## [0.3.7] - 2026-12-22

### Added
- `Header(title, left=, center=, right=)`: nodes before the title, in the middle and at the right. Each place takes
  a node, a text or several (buttons to go back, a search field, a status and actions).
- The Shell page of the gallery: a header with slots, a search field with its key at the end
  (`Input(prefix=, suffix="ctrl+k")`), a status, a sidebar with grouped places and items pinned at the bottom.

## [0.3.6] - 2026-12-22

### Added
- The embedded `Terminal` runs on Windows (Windows 10 1809 or newer): the child process is attached to a pseudo-console (ConPTY)
  through `ctypes`, with no new dependency. With no program given it runs `COMSPEC` (`cmd.exe`).

## [0.3.5] - 2026-12-22

### Added
- `@update.key("ctrl+w", keep=True)`: the app keeps the key while a widget that would take it has the focus (a
  text field uses ctrl+w, ctrl+a, ctrl+u and others). `Footer()` does not dim a kept shortcut.

## [0.3.4] - 2026-12-22

### Fixed
- As the App ends, every job is told to stop and the jobs on threads of their own (`fx.work(fn, own_thread=True)`)
  get half a second to finish. The process could exit in the middle of a job's `finally`.

## [0.3.3] - 2026-12-22

### Added
- `fx.work(fn, stop=True)` calls the job as `fn(stop=event)`, a `threading.Event` set when the job is cancelled: a
  blocking loop checks `stop.is_set()` or sleeps with `stop.wait(seconds)`, which a cancel wakes at once.
- `fx.work(fn, own_thread=True)` runs a thread job on a thread of its own. Jobs that never end (a ping per tab)
  filled the loop's shared pool of threads and short jobs waited behind them.
- `LineChart(format=)` and `BarChart(format=)`: a format string (`"{:.0f} ms"`) or a function for the axis labels
  and the bar values. `LineChart(legend=("cpu", "mem"))` draws one name per series in a row under the chart.

- `Table(min_col=6)`: the least width of a measured column, so a value that gains a digit does not move the
  columns beside it. A width given in `widths=` still wins.
- `Tabs`: a row with more tabs than fit scrolls to keep the active tab in sight; `‹` and `›` mark the sides
  where tabs are hidden.
- `Tester.click((x, y))` clicks a point and `Tester.click(text="Save")` clicks a text on screen (it must be there
  exactly once).
- `Setting(key, label, value, minimum=0, maximum=10, increment=1)`: a number in `fx.settings`; ←/→ step it and
  stop at the ends.
- `look.choices`: the values each widget default accepts (`look.choices["tabs"]` is `("line", "box", "pill")`),
  for an app's own settings screen.
- `fx.screenshot(path)` saves the frame on screen where the app says: `.svg`, `.ans` or plain text, by the
  suffix. The screenshot key keeps its stamped name.
- `confirm_quit` may return a dialog (`fx.choose(...)`) instead of a question text; the dialog quits with
  `raise Quit(model)`. The editor example asks "save all / quit / cancel" through it.
- `App(settings="myapp")` keeps the look between runs: the theme, the border, the solid look and the widget
  looks are loaded at start and saved on each `fx.look` or theme pick, in `<config folder>/myapp/look.json`
  (a `Path` names the file itself). Nothing is written without it; a damaged file is ignored.
- A `Table` cell may be a node (`Text("up", badge="success")`, `Progress(0.5)`, `Sparkline(values)`), drawn on
  one line in its column. A `Text` sorts and edits as its plain text, any other node as an empty cell.
- Recorded tours: `App(..., record="tour.cast").run(autopilot=script, headless=True, tour=Tour())` runs the
  script at a human pace (`Tour(typing=, step=)`) and records the pointer, a ripple on each click and the keys
  pressed (`pointer=`, `captions=`). Without a recording the script runs at once.
- `cast_to_svg(path)` turns an asciicast into an animated SVG (real text, loops, nothing to install);
  `export_gif(cast, out)` makes a GIF through the external `agg` when it is on PATH.
- Tour files: `tuitela tour docs/tours/todo.toml` records a tour written as data (the app, the screen size, the
  pace and the steps: `type`, `press`, `click`, `hover`, `wait_for`, `pause`, `screenshot`) and writes its cast,
  SVG, GIF and screenshots; `--out DIR` sends them elsewhere. It needs Python 3.11 (`tomllib`). `tuitela` alone
  still opens the gallery.

### Changed
- Undo keeps what each edit changed, not a copy of the text: 50 steps on a 36 MB text hold a few KB (they held
  one step, a whole copy). An undo now costs about what a keystroke costs. `Field.undo_stack` and `redo_stack`
  hold steps of edits (they held `(text, cursor)` pairs), and `Field.squash(since)` joins the steps pushed since
  a depth into one.
- A `TextArea(wrap=True)` with one huge line styles only the rows on screen and wraps an ASCII line by jumping
  from space to space: a frame over a line of 1M characters went from 72 ms to 3 ms.
- `Tooltip(show=None)` asks for a frame only when the pointer enters or leaves it, not on every pointer move.
  A widget of your own gets the same from `buf.ctx.hovered(rect)`.
- `fx.focus_back()` remembers one focus per screen: a screen opened with `fx.push` starts with none, and
  `fx.pop` gives the screen below its own back.
- Each App keeps its own `lazy` slots; two Apps in one process shared them.
- `Input(label=)` is drawn in every look: `plain`, `underline` and `filled` write it before the text, muted;
  `box` keeps it as the title.
- `Footer()` dims an app shortcut while the focused widget takes its key first (a text field types `a` instead of
  running the `a` shortcut); it stays listed and a click still runs it. `Help(pairs, muted=...)` draws given pairs
  that way.
- The terminal scrolls a band of rows only when it covers two thirds of the screen height (a `Viewport` or `Log`
  filling it). A smaller band that shifts, like a table listing the newest row on top, is a plain diff: the
  scroll region gained little there and was seen to flicker on every update.

### Fixed
- A `Menu` built from plain items never drew its open dropdown: the choices worked, but the open menu was
  invisible. A nested submenu is drawn too.
- With a text cursor showing, a frame that writes cells hides the cursor first and shows it at the end, and the
  cursor shape is sent only when it changes. The cursor jumped along the rows being updated on terminals without
  synchronized output, and never blinked beside a `Spinner` where setting the shape restarts the blink.
- A keyboard user could not leave a `TextArea` that had no `on_cancel`: shift+tab did nothing there. It now moves
  the focus to the previous widget (tab still indents), and `Footer()` shows `⇧tab leave` while the text area has
  the focus.
- A cancelled generator job delivered one more value: what it produced while the cancel was landing reached
  `on_progress` after the cancel.
- `esc` closes the `?` help panel; only `?` did.
- A `Table` whose state sorts by a column it does not have (the state of a wider table reaching it, as with two
  tables without `key=` trading places) raised `IndexError`; the sort is not drawn.
- Explorer example: a burst of arrow keys builds one frame, not one per key (starting a preview no longer changes
  the model).

## [0.3.2] - 2026-11-28

### Fixed
- Windows Terminal starts in truecolor (it sets `WT_SESSION`, not `COLORTERM` or `TERM`); it started in 16 colors.

## [0.3.1] - 2026-11-28

### Changed
- The README shows `uvx tuitela`: the demo with nothing installed.

## [0.3.0] - 2026-11-28

### Added
- Three game examples, one file each: `examples/snake.py`, `examples/merge.py` (slide and merge tiles) and
  `examples/blocks.py` (falling pieces), with tests and GIFs in the README.
- Each widget with more than one look has a library-wide default in `look`: `look.set(tabs=, input=, progress=,
  spinner=, grid=, guides=, paginator=)` and `look.tabs`...; the widget's own option wins (it defaults to None).
  `fx.look(...)` and `SetLook` take them too. The gallery's `L` opens a Look dialog that switches every one of
  them, and the theme, border, solid look and colors, live.
- Gallery pages show a widget's looks on one instance switched with a key (Tabs `o`/`v`, Charts `l`/`k`,
  Chart options `h`/`a`/`z`/`m`, Effect variants `e`/`c`/`d`, Animations `e`, Markdown `m`, Layers `p`...)
  instead of copies side by side.
- SVG with no dependency: `Image("x.svg")` draws a screen captured by tuitela back as its cells, and any other
  SVG as a picture (rect, circle, ellipse, line, polyline, polygon, path with curves and arcs, solid fill and
  stroke, opacity, groups, transforms; no gradients, filters, masks, CSS or font text). `decode_svg` in
  `tuitela.widget`. A file over 2 MB or with a DTD is refused. The Files page and the explorer show them (`s`
  shows the source on the Files page).
- GIF images: `decode_gif` (in `tuitela.widget`) and `Image("a.gif")` (the first frame). The gallery's Files page
  and the explorer example show PNG, GIF and PPM files as pictures; SVG as text.
- `Image(protocol="auto")` picks sixel in Windows Terminal (`WT_SESSION`; version 1.22 or later).
- A `Viewport`'s scrollbars follow the mouse: a click jumps there and a drag scrolls. `Viewport(sideways=True)`
  scrolls sideways by itself; `Scroll(sideways=True)` comes from shift+wheel or a wheel tilted left and right,
  and a `Table` too wide for its area scrolls its columns with it.
- `FormItem(kind="multi")` (a tuple of the chosen options, `minimum=`/`maximum=`) and `FormItem(page=)`: a form
  in steps, each page checked before Next, with a `Stepper` on top.
- `Input(look="box" | "underline" | "filled", label=)`, `Button(link=)` (a focusable OSC 8 link, only http, https
  and mailto), `Rule(border=)`, `Panel(kind="info" | "success" | "warning" | "error")` and `Text(badge=)`.
- `Spring`: a value that follows its target with spring physics, on the App's clock.
- `LogHandler` and `Logged`: records of the `logging` module, also from threads, as messages for a `Log`.
- `Image(protocol="sixel" | "iterm2")`, and "auto" detects them.
- `App(accessible=True)` (or `TUITELA_ACCESSIBLE=1`): plain lines of what changed, the focus and each toast,
  for screen readers.
- `Markdown(toc=True)`: the headings beside the document; enter on one scrolls to it.
- `Table`: `cursor="cell"` or `"column"` (the arrows move a cell or a column; `on_pick` gets `(row, column)` or
  the column), sideways scrolling, `fixed_columns=` and `fixed_rows=`, a `footer=` row, `widths=` per column and
  `grid=` ("none", "header" as before, "lines", "full", "rounded").
- `List`: `ListGroup` headers and `None` separators among the items, `disabled=` items the mark skips, and
  `filter=True` (a fuzzy filter line on top). `Tree(guides=)`: "normal", "bold", "double", "ascii" or "none".
- `Progress` of tasks: `Task` (`advance`, `rate`, `eta`) and `Progress(task)` or `Progress((t1, t2))` with aligned
  columns (`columns=`: name, bar, count, percent, rate, eta, elapsed); `look="line"` and `look="segments"`.
- `Spinner(kind=)`: dots, line, arc, circle, bounce, grow, pulse, clock. `Diff(side_by_side=True)`.
  `Code(marks={line: "error"})`: error, warning, added and removed marks in the gutter.
- `Pretty(value)` (any Python value, indented when it does not fit), `Traceback(exc)` and `Bullets(items,
  marker=)` (•, 1., a., i., nested).
- The App's help panel and command palette: `AppKeys(help="?", palette="ctrl+p")` (both on by default, only when
  the app does not take those keys). The footer shows "? help".
- `Tabs(body=)` draws the active tab's page with the tabs; `Tabs(look="box" | "pill", vertical=True)`.
- `App(toasts=)` places the toasts (corners, top or bottom) and `App(toast_bar=True)` shows the time each has left.
- A view (and a `Component.build`) can be a generator: what it yields is a column, `None` left out. Inside it,
  `with Row(...):`, `Col`, `Box`, `Panel`, `Grid`, `Wrap`, `Layers`, `Align`/`Center`, `Viewport`, `Modal` and `Dock`
  (the body) take the nodes yielded in their block. Anywhere a node goes, a generator is a column.
- Python 3.14 and 3.15 are tested in CI and listed in the package metadata.
- Demo: three new pages. Buttons (the five variants, sizes, `value=`, Checkbox, Switch and Clickable), Frame
  (Header, Footer, Help, Rule, Dock, Spacer and Clock) and Sub-models (`update.mount` and `Scope`). More options on
  the pages that were there: a modal screen, `Progress(stack=)`, `Paginator(kind="numbers")`,
  `Slider(label=False)`, `Breadcrumbs(separator=)`, `Input(suffix=)`, `Text(wrap=False)`, `Box(title_align=)` and
  `Panel(dim=True)`.
- A reference in `docs/`: one file per demo group, each page with its description, an animation of it in use (a
  still when nothing on it moves) and its sample code, and an index of where each public name is shown. It is
  written from the demo pages and checked by the tests.
- Demo: nine more pages, so every option of every public node is on some page, and every public node is in a
  sample. Boxes, Scrolling and Custom widgets (your own `Node` and `Widget`) in Basics; Input extras; Code and
  Data extras; Chart options and Effect variants; Layers (`Align` with a margin and a backdrop, `Modal` with no
  shadow, `Toasts`, `ThemePicker`). On the pages that were there: an `Autocomplete` with rows of its own,
  `GraphView` and `SequenceView`, the callbacks of each kind of `NodeEditor` change, `FrameMeter`, `Footer(gap=)`
  and `Help(wrap=False)`. The gallery keeps a frame meter (`App(meter=True)`).
- `Box` and `Panel` take a `subtitle`, drawn on the bottom border (`subtitle_align`, "right" by default, and
  `subtitle_style`).
- `toast(..., subtitle=)`: a line on the bottom border of the toast.
- `solid=True`, a second look: a `Button` always drawn as a block of its variant's color, with no brackets (the
  focused one is lighter, bold and underlined), and the marks of a `Checkbox` and a `RadioGroup` and the active
  tab of `Tabs` as blocks of color. The bracket look stays the default.
- `solid=True` on more widgets: a `Switch` that says ON or OFF, a filled `Slider`, the steps of a `Stepper` as
  blocks, and `Header` and `Footer` as bars from edge to edge. `set_solid(True)` makes the solid look the default
  of every widget that has it, the buttons of the dialogs included (`default_solid()` reads it).
- The types of `MenuState(items=)`, `NodeBox(inputs=, outputs=, body=)` and `move_between` take what they accept
  (lists, a text with line breaks, a dict with any keys).
- ty checks the tests too.
- Two more borders, `"dashed"` and `"dotted"`, and `Rule(title, align=)` ("left", "center" or "right").
- Demo: a Looks page with each of these widgets in its two looks, side by side.
- A command line look: `Autocomplete(..., columns=True)` lists the names in columns over the whole width of the
  field, with the description of the marked one in a box; a field low on the screen opens upward.
  `ModalEditor(commands=[(name, description), ...])` shows the same over its `:` prompt, matched fuzzily (`wq`
  finds `write-quit`), the best match first, and tab completes it.
- `ModalEditor(info=)`: the app's own text on the editor's status line, between the message and the position.
- `Help(pairs, rows=True)`: a shortcut per line with the descriptions aligned, for a key menu in a `Panel`.
- `Finder(boxed=True)`: the list in a box with the query over a rule inside it, the preview in the box beside.
  `find(..., boxed=True)` opens the finder that way, over the darkened screen, with no window around it; the
  editor example's file picker uses it.
- `Row(..., justify=)` and `Col(..., justify=)`: where the room the children leave free goes ("start",
  "center", "end", "between", "around", "evenly").
- `min_height=` and `max_height=` on every node, as `min_width=` and `max_width=`: a growing child of a `Col`
  stops at its `max_height`, and so does a child a `Row` stretches.
- Demo: an Alignment page (align, justify and the height limits), out of the Boxes page.
- `fuzzy_filter(text, rows)`: the rows whose letters appear in order, best first. The `:` prompt of the
  `ModalEditor`, the command field of the demo and the chat's `/` menu match with it.
- `SplitPane(..., minimum=, maximum=)` and `SplitState(minimum=, maximum=)` limit how far the divider goes. The
  demo uses them: its menu no longer takes the room of the page.

### Changed (breaking)
- Every widget state is named `<Widget>State`: `AutocompleteState` (was `Suggest`), `CalendarState` (was
  `DateState`) and `SplitPaneState` (was `SplitState`).
- The App's own keys are one argument: `App(..., keys=AppKeys(quit=("q", "ctrl+c"), theme="ctrl+t",
  screenshot=None, record=None))` replaces `quit_keys`, `theme_key`, `screenshot_key` and `record_key`.
- What you need to write a widget is in `tuitela.widget`: `Node`, `Widget`, `Component`, `Buffer`, `Rect`,
  `frame_now`, and the pieces `BrailleCanvas`, `Copies`, `slide`, `area_text`, `decode_png` and `decode_ppm`.
  These names are no longer at the top of `tuitela`.
- `move(items, i, by=n)` moves an item n steps and `move(items, i, to=j)` puts it at position j, both returning
  `(items, new index)`; `reorder` is gone.
- `Tween(ease=)` takes the curve by name: "linear", "in", "out", "in_out" (the default) or "bounce", or any
  function from 0..1 to 0..1. `linear`, `ease_in`, `ease_out`, `ease_in_out` and `bounce` are no longer public.
- Effects and dialogs live in one namespace, `fx`: `from tuitela import fx`, then `fx.toast(...)`,
  `fx.confirm(...)`, `fx.work(...)`. The 22 names (`push`, `pop`, `focus`, `focus_back`, `send`, `copy`, `toast`,
  `run`, `work`, `cancel`, `quit`, `alert`, `confirm`, `choose`, `prompt`, `find`, `menu`, `pick_file`, `pick_date`,
  `pick_color`, `pick_theme`, `settings`) are no longer at the top of `tuitela`.
- The library-wide look is one object, `look`: `look.set(theme=, border=, solid=, colors=)` and `look.theme`,
  `look.border`, `look.solid`, `look.colors` replace `set_theme`, `current_theme`, `set_border`,
  `default_border`, `set_solid`, `default_solid`, `set_color_mode` and `color_mode`. From an update,
  `fx.look(...)` changes it and draws the whole screen again; the `SetLook` message it sends replaces `SetTheme`.
  `App.theme` is gone (read `look.theme`); `App(theme=, border=)` stays as a shortcut.
- `on_select` is `on_pick` on `List`, `Table`, `Tree`, `GraphView`, `SequenceView` and `Diagram`, the name the
  menus, dialogs and `Autocomplete` already used: one name for "an item was chosen".
- Layout containers are classes with one name each: `Row`, `Col`, `Center`, `Spacer`, `Wrap`, `Layers` and `Span`
  replace `row`, `col`, `center`, `spacer`, `wrap`, `layers` and `span`. `Row`, `Col` and `Stack` live in
  `tuitela.render.node`.

### Changed
- The prompt dialog's field is a box; a tab's × has a space before it; the key-value editor highlights only the
  check mark.
- The line under the tabs and under an `Input(look="underline")` sits low in its cell (`▁`, and `▂` under the
  active tab), away from the text; the active tab's bar is lit while the tabs have the focus. A focused solid
  `Button`, a focused link and the active tab no longer use the terminal's underline, which touched the text.
- Options given as text are typed as `Literal`s (`variant`, `border`, `align`, `justify`, `kind`, `level`,
  `mode`, `protocol`, `shape`...), so an editor completes them and a type checker catches a wrong one. The values
  checked at run time come from the same types (`tuitela/render/options.py`).
- Editor example: one line at the bottom (mode, message, file info and position; the line of keys is gone),
  space lists what the next key does in a box at the corner, and `:` lists the commands with their help.
- Chat example: the `/` and `@` menu is the command line look, over the prompt.
- A toast is a box: its border takes the color of the kind and the title goes on the top border.
- The examples and the demo write their views with `yield` and `with`. The README shows `with A(...), B(...):`
  (containers inside each other in one line) and `yield from part(m)` (another generator's nodes in the open
  container).

### Fixed
- Frames exported as SVG join the cells of one background into one rect and draw rects without antialiasing, so
  no thin seams show between cells once the SVG is drawn.
- In a `Table` with a full or rounded grid, a striped or marked row stops at the grid's right edge.
- A sequence diagram's note, and a graph's labels and boxes, no longer paint over what is around them when
  their area cuts the drawing (`Buffer.fill` takes a `clip`, like `put`).
- Sixel and iTerm2 pictures that go away (another file previewed, the page changed) no longer stay on screen:
  the next frame writes every cell again over them.
- Drags keep up with the pointer: mouse moves read together are drawn once (the App built a frame for each,
  so a drag fell further behind with every read). Node editor boxes also move when dragged by their body, and
  a box dragged past the edge stays where its title can be grabbed again.
- shift+wheel no longer scrolls up and down; lists ignore the sideways wheel.
- An open `Select` highlights the whole marked row; a `Menu` of plain items answers clicks and keys.
- Gallery: esc closes the Layers page's card and key panel (the focus stays on the page).
- `Timer` showed one second off now and then: the float noise of the monotonic clock (2 s read as
  1.99999999999999) made a countdown, rounded up, show one second more and a stopwatch one second less.
- A `Box` or `Panel` drawn over another layer (in `Layers`, or as the `content` of `Rain`, `Snow` and
  `Fireworks`) is opaque: with `style="on $surface"` its text took the text color of what was under it, and
  with no style it kept the background of the layer below.
- A `Modal` yielded by a view (`with Modal(...):`) is centered on the screen; it was drawn at the top.
- No more `Exception ignored in ... _forget` lines when the interpreter exits with models still alive.
- Python 3.13: a thread job's `on_done` / `on_error` could arrive before its last `on_progress` calls.
- Windows: a dropped file quoted with `'...'` is found (the quotes were kept as part of the path).
- Explorer example: tree keys, search and the finder use `/` on Windows too; sorting by size keeps folders in name
  order (a folder's own size depends on the file system, so macOS listed them by number of entries).
- Monitor example: runs on Windows (no load average there) and the kill key asks to kill, not to end, even where
  SIGKILL does not exist.

### Performance
- Building a view is about 25% cheaper: `Row` and `Col` share one constructor, `Text` with one plain string skips
  the span parser, and constructors without layout keywords skip a dictionary. A view that yields costs the same
  as one written with calls; `with` blocks add about 10%.

## [0.2.0] - 2026-11-24

A full review round: bugs, a smaller API, and speed as apps grow.

### Security
- Text can no longer send control sequences to the terminal: control characters in drawn text are shown as visible
  symbols (a file name or a file's content could change the window title or write the clipboard).
- The chat example refuses secrets by every part of the path, case-insensitively, and follows symlinks.

### Changed (breaking)
- Built-in dialogs are modal screens built with `push`: they can stack, and your own dialogs use the same API
  (`dialog`, `answer`).
- `find` replaces `palette` (items can carry a note); one fuzzy matcher for finder, commands and suggestions.
- `work` replaces `load`; a job without `on_error` shows an error toast.
- `App(quit_keys=, confirm_quit=fn)` replaces `quit_key`, `quit_on_ctrl_c` and `confirm_quit=True`.
- `App(model, {keys}, view)` replaces `keys=`; `focus(None)` replaces `blur()`; `prompt(text=)` replaces `value=`.
- `update.mount` scopes keys, timers and commands to the sub-model; it replaces `include`.
- `List(multi=True)` replaces `MultiSelect`; `Tabs(on_close=)` replaces `ClosableTabs`; `Tree(json_tree(...))` and
  `Tree(ast_tree(...))` replace `JsonView` and `AstView`; `Align` absorbs `Overlay`; `Box(padding=)` replaces
  `Padding`.
- `focused=` is no longer a public argument; widgets take `focusable=`.
- About 35 names left the public API (duplicate aliases and test-only helpers).

### Added
- `Dock`, `Grid` with column sizes, spans and `min_cell=`, and `Fit` (pick a layout by width).
- `Clickable`, `Tree(on_move=)`, `empty=` on `Table` and `Tree`, `focus_back()`, `each()`.
- `Tester.batch()` to test messages read together; a missing snapshot now fails.
- CI: ruff (with bandit rules), ty, bandit, tests on Linux, macOS and Windows, wheel check, PyPI trusted publishing.

### Fixed
- Key sequences split across two reads, double pop on a screen, callbacks reaching the wrong screen or `Scope`,
  lost keys in inline mode, a job cancelled before it started, timers after `when=` turned false, ctrl+c with a
  dialog open, NaN in charts, and about fifteen more found by an audit.

### Performance
- Chat with 1000 messages: ~300 ms to ~9 ms per frame. Explorer with 10k files: ~200 ms to ~5 ms per key. Editor with
  100k lines: ~50-110 ms to ~5-14 ms per frame. Tree, List, Table, Log, Viewport, the editor and text fields draw only
  what is on screen; Markdown is parsed by block; the state index is incremental; mouse moves redraw only when a
  widget uses the pointer; a burst of keys builds one frame.

## [0.1.1] - 2026-11-24

### Added
- `examples/stress.py` and `FrameMeter`; the `run(argv)` effect to hand the terminal to a program; soft wrap in
  `TextArea` and the modal editor; a blinking cursor (the terminal's own cursor where possible).
- Monitor with a chart per metric (arcs, stacked memory bar, per-core bars, network lines) and a process tree.
- Explorer with image, code, Markdown and hex previews, file actions inside the root, bookmarks and `$EDITOR`.
- Editor with buffers, a file tree, fuzzy open, project search and an overview bar; nine inline examples.

### Fixed
- Wheel bursts merged into one step; keys read together reach widgets with their current values; the clock no longer
  skips seconds.

## [0.1.0] - 2026-11-24

The new API: the model stays immutable and the widgets wire themselves.

### Added
- Widgets receive their state from the model and the App wires it by identity; the App owns the focus (tab order
  follows the view, a click focuses, `focus("path")`).
- Callbacks on widgets (`on_submit`, `on_click`, `on_select`, `on_change`...) with `value=`; no lambdas needed.
- Screens (`push`/`pop`), `@update.every` timers, `Scope`, self-driven animations, `Timer`, `Log`, file trees,
  table cell editing, a loading overlay, masked input.
- `lazy` view subtrees, terminal scroll regions, a 30 fps cap under message floods, `TUITELA_PROFILE=1`.

### Removed
- The old API (`bind`, `Focus`, reply messages and `tag=`, frame-argument animations, `ListView`...).

## [0.0.7] - 2026-11-24

### Changed
- The library is named `tuitela`; imports load each name on first use (`import tuitela` takes ~18 ms).

### Added
- `Logo` with pixel fonts, word and line selection by double and triple click, modal editor registers, marks,
  macros and block visual.

## [0.0.6] - 2026-11-23

### Added
- Node editor and the pipeline example; inline mode, suspend, focus events, kitty keyboard and images; the modal
  (Vim-like) editor and the editor example; an embedded terminal with the terminal and mux examples; copy buttons on
  code blocks.

## [0.0.5] - 2026-11-23

### Added
- Wrap, Align, sliding overlays, Tree loading on demand, draggable table rows, the declarative Form, AstView,
  clickable shortcuts, the Clock, mouse text selection, the fuzzy Finder, frame effects and the countdown example.

### Performance
- Unchanged frames are skipped, text wrapping is cached, the Viewport draws only what is visible.

## [0.0.4] - 2026-11-23

### Added
- Background workers, the autopilot, session recording and frame capture.
- English everywhere: code, docs, interface and tests; random input tests for every demo page.

## [0.0.3] - 2026-11-23

### Added
- Menu bar with submenus, save dialog, Table from records and CSV, Markdown tables, the settings dialog, a chat
  example with a side panel, preferences and session titles.

## [0.0.2] - 2026-11-23

### Added
- Field editing with undo, selection and search; dates; Canvas, Image (pure-Python PNG), QR codes and plots; drag
  and drop; text diagrams; shadows, more themes and links.
- The package split into core, render, layout, widgets and graphics; lint, types and CI.

## [0.0.1] - 2026-11-23

### Added
- First version: Elm-style App, diff rendering, widgets as classes, the demo gallery, the chat example, and the
  pomodoro, explorer and monitor examples.

[0.2.0]: https://github.com/fabiohcsouza/tuitela/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/fabiohcsouza/tuitela/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/fabiohcsouza/tuitela/compare/v0.0.7...v0.1.0
[0.0.7]: https://github.com/fabiohcsouza/tuitela/compare/v0.0.6...v0.0.7
[0.0.6]: https://github.com/fabiohcsouza/tuitela/compare/v0.0.5...v0.0.6
[0.0.5]: https://github.com/fabiohcsouza/tuitela/compare/v0.0.4...v0.0.5
[0.0.4]: https://github.com/fabiohcsouza/tuitela/compare/v0.0.3...v0.0.4
[0.0.3]: https://github.com/fabiohcsouza/tuitela/compare/v0.0.2...v0.0.3
[0.0.2]: https://github.com/fabiohcsouza/tuitela/compare/v0.0.1...v0.0.2
[0.0.1]: https://github.com/fabiohcsouza/tuitela/releases/tag/v0.0.1
