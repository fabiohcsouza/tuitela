# Work log

One entry per work session, newest first. What each release changed for users is in the
[changelog](../CHANGELOG.md).

## 2026-12-27 (files owned by background tasks)

- Did: `run_in_background` takes `files`; an agent's task writes only those (`agent/owned.py`), and the assistant and
  other tasks cannot write them while it runs. Tasks with crossing lists do not both start. The card shows the list.
- Known: not checked in shell commands, in external (ACP) agents, in waited sub-agents' own lists, nor across chats.
- Bug: `CHANGELOG.md` was committed with conflict markers in the merge of the prompts branch -> search for markers after
  a conflict -> fixed.

## 2026-12-27 (documentation site)

- Did: the site uses the zensical-folio theme, with a home page, install, three tutorials, guides and one page per
  component. `docs/build.py` draws the `python preview` and `mermaid` blocks and writes the argument tables.
  `.github/workflows/docs.yml` publishes it on a push to `main`.
- Decided: only the pages of `nav` are published. The gallery is out of the site; its files stay, since tests write them.
- Decided: argument tables have no column of meanings, since the docstrings do not say them one by one.
- Known: the tables come from the code of this branch, so they can list an argument that the last release lacks.
- Checked: `task docs-build`, `tests/docs`, `task lint`, `type` and `sec`; every block against tuitela 0.3.12.

## 2026-12-27 (the prompts of the chat in the settings)

- Did: a Prompts section (`/prompts`), `agent/prompts.py` with the editable texts, their originals and the places the
  app fills, a `prompts` shelf in `tuitela-own`, a text per permission mode, the fixed texts to read, and a compare
  window.
- Decided: what protects the user is a fixed part said beside each editable text, not inside it.
- Decided: the original a text started from is kept in `tuitela-own/originals`; edits made before have none and get no
  notice.
- Decided: the text of a mode is read at each request, so it follows the mode; it is words only and changes no
  permission.
- Decided: places are filled by replacing, never `str.format` on the user's text.
- Checked: `task lint`, `type`, `sec`, `tests/examples` and `tests/docs`; in a terminal at 150x48 and 90x30 with a
  scripted model: the section, compare, the mode rows and the fixed texts.

## 2026-12-27 (tasks pane in the chat)

- Did: `ui/running.py`. `/tasks` opens a pane beside the conversation with a card for each sub-agent, background task,
  command, loop and goals. The four sections of the side panel that listed them are one line that opens it.
- Decided: the pane, the files and the whiteboard share one place, one at a time.
- Decided: the side panel only links to the pane, so the list is not in two places.
- Decided: goals that ended stay under Finished, with their list.
- Decided: stop all acts on what runs at the yes, and does not stop the answer of the assistant.
- Bug: a click on a link was lost when the model had changed since the last frame → a `Clickable` is its own target, and
  the frame built before the click has another object → `_still_there` in `core/app.py` gives the click to the same one
  at the same place, never to what was not on the screen yet → `tests/core/test_batch.py`.
- Checked: all tests, `task lint`, `type` and `sec`; in a terminal at 150x48 and 90x30, with a scripted model: open and
  close, cards, transcript, stop one, stop all, finished, the loop and the other panes.

## 2026-12-27 (looks of Select)

- Did: `Select(look=, label=)` with the drawing of `Input` (`draw_look` in `widgets/input/field.py`). A `Panel` around a
  `Select` kept its border under every look.
- Decided: a `Select` left without `look=` follows `look.input`, so the default is "plain", with no `$surface` block.
- Decided: `Switch` stays as it is. It is a toggle like `Checkbox`, not a field, and its label already follows the mark.
- Bug: with no room below, the menu would cover a field taller than one row → `place_float` takes the height of the
  field (`Dropdown(field_rows=)`).
- Bug: under the "box" look, a field with a single row drew nothing (`Autocomplete`, `Finder`, a cell of `Table`) → the
  border took rows that were not there → `draw_look` draws it only with room for it.
- Checked: all tests, `task lint`, `type` and `sec`.
- Left: the GIF of the "Input extras" page shows the `Select` with the old `$surface` block.

## 2026-12-27 (documents in the chat)

- Did: `agent/document.py` and `ui/board/save.py`. The assistant writes a whole text as data of the conversation, shown
  on the whiteboard, and the person saves it. A long answer in the conversation was hard to read, select and keep.
- Decided: the tool writes no file, so it works in `read-only` and asks nothing. The save is the act of the person.
- Decided: a document is drawn whole only on its own tab. In the conversation and in the tab with all it is one line.
- Decided: what is read is what is saved. Code scrolls sideways, Markdown has its source a click away, and a character
  that does not show is refused.
- Bug: 99,000 `[` took 82 s to draw, also in an answer → the pattern of a link read the rest of the text from each
  bracket. One long word, one wide table cell and a table with many empty columns were slow too →
  `tests/widgets/data/test_markdown_limits.py`.
- Bug: a save passed through a link inside the folder, up to the state folder of the chat → only the end of the path was
  checked → `target` in `ui/board/save.py` and its tests.
- Checked: all tests, `task lint`, `type` and `sec`; in a terminal, with a scripted model: open, save, replace, select and
  reply, source.
- Left: a program that swaps a folder for a link in the instant of the save can still win (`put` in `ui/board/save.py`).

## 2026-12-26 (background tasks in the chat)

- Did: `agent/jobs.py` and `ui/jobs.py`. `/bg`, the assistant and Home start a sub-agent in a turn of its own, the one
  that already served to write to a sub-agent. Before, the background mode of the harness held the answer of the
  assistant until the last sub-agent ended, and Home could only open a chat for each task.
- Decided: one way to run in the background. The one of the harness is off (`background`, `resume` and its control tools
  are taken from the model), and `delegate_task` always waits.
- Decided: a report shows at once and enters the history when the conversation is idle, all that wait together, so one
  turn reads them. A task over the limit of four is refused with the reason; a queue would hide work that did not start.
- Decided: a turn that a report starts in Home asks before each chat and task. A report can repeat what a file says, and
  nobody wrote a message there. A chat that Home waits for goes on after a restart that stopped its tasks.
- Bug: a member of the team that made a plan in a turn of its own replaced the plan of the conversation, and its
  request stayed on the screen when it ended first → its turns shared the handlers of the assistant →
  `test_its_plan_is_not_that_of_the_conversation`, `test_its_request_goes_when_it_ends`.
- Decided: a report starts a turn with the rights of the person only when nobody else wrote since they did
  (`Talk.peers`). What another chat wrote stays in the history, and a turn with nobody there would act on it.
- Decided: a task keeps the mode it began with as a ceiling. `shift+tab` goes round the modes, so a task that only went
  down was left in `read-only` by someone going from `auto` to `edit`.
- Decided: agents start at most ten tasks until the person writes, since each one has its own limit of money.
- Bug: with two requests at once, the dialog showed the first and the answer went to the second → the update of the
  dialog underneath put its own model back over the new one (`_dialog_update` in `core/routing.py`) →
  `tests/widgets/dialogs/test_stacked.py`.
- Checked: all tests, and `task lint`, `type` and `sec`.

## 2026-12-26 (what is behind a paste marker)

- Did: `ui/pasted.py`. A click on a marker of the field, or `alt+o`, opens its text in a window with line numbers that
  only reads; keys are masked there. In a message already sent, the marker shows it as it was sent, and the rest
  of the text can still be selected. It works in the
  field of the side chat and of a sub-agent too. The click targets are the cells the markers take, from the same rows
  the field draws.
- Bug: `KeyParser` kept the `\r` that terminals send for each line break of a paste → a paste is checked in a real
  terminal, since `Tester.paste` skips the parser → `test_the_line_breaks_of_a_paste_are_line_feeds`.
- Checked: `test_chat_pasted.py`, and in tmux: a paste of 200 lines, `alt+o`, the clicks and `esc`. With a paste of 100,000 lines the window opened in about 250 ms and each scroll key
  took about 10 ms.

## 2026-12-26 (the progress of each chat in the lists)

- Did: the state of a chat comes with the steps done of its plan ("Working 3/7") in the list, in "Handed out" and in the
  chat finder. `task_status` says it too, also of a closed chat, from its file. Before, the plan showed only in the
  chat that wrote it.
- Checked: `task check` in parts; and the chat in a terminal (tmux) over a scripted model.

## 2026-12-26 (the shell is not a file tool; the files a command changed)

- Did: `agent/instead.py` refuses, before any question, a command that only does what a file tool does (`cat` on a file,
  `sed -i`, text sent to a file, a script in a heredoc) and names the tool. The prompt alone did not stop it, and a
  write by the shell showed no diff. What no file tool does goes on: the output of a program sent to a file, a heredoc
  for git, a path outside the project.
- Did: `agent/worked.py` compares the project before and after a command, by git, and Changes shows each file with its
  diff. It costs about 60 ms per command in this repository; those that only read skip it.
- Did: git as the app runs it moved from the worktree module to `agent/repo.py`, which both use.
- Bug: an independent check, before the commit, found commands refused that no file tool replaces
  (`git tag v$(cat VERSION)`, `python -m json.tool <<< …`), a turn held for ever by a file that became a pipe, and the
  text of a file outside the project shown through a folder that became a link → what a command leaves behind was taken
  for plain files → `test_chat_shell_files.py`, a case for each.
- Checked: `task check` in parts; and the chat in a terminal (tmux) over a scripted model: `cat app.py` was refused with
  the name of the tool, and a file that `sort -o` changed was in Changes with its diff.

## 2026-12-26 (a worktree for a chat that edits beside another)

- Did: `agent/tree/` makes a git worktree when a turn that may edit starts in a project where another chat of the window
  is at work, and brings what was not committed. Two agents in one folder wrote over each other.
- Did: what the person set for a project (grants, read rules, variables, servers, notes, switches) is looked up by
  `project_of`, from a record in the state folder: a file of the worktree could be written by the agent.
- Did: closing the chat removes the worktree only when its commit, branch, index and files are as they were made.
- Bug: a file kept in git under `node_modules` was taken for a cache, and what was only staged was not looked at: the
  worktree went away with them → a cache is only what git ignores → `test_one_with_work_in_it_stays`.
- Bug: closing lost what was typed in the editor in a file of the worktree → it asks, and archiving refuses →
  `test_closing_asks_before_it_loses_what_you_typed_in_a_file_of_it`.
- Bug: a project that could not be archived still moved the chat to the general folder →
  `test_archiving_the_project_leaves_the_chat_in_its_place_when_it_is_refused`.
- Bug: ▶ ran in the terminal opened before the chat moved, in the folder of the other chat → it compares the folders →
  `test_a_command_of_the_agent_does_not_run_in_the_terminal_of_the_other_folder`.
- Bug: a folder replaced by a link, or a link by a folder, stopped the worktree from being made →
  `test_a_folder_that_became_a_link_to_another_of_the_project_comes_as_the_link`.
- Checked: `task check` in parts; and the chat in a terminal (tmux) with two conversations over a scripted model: the
  file it wrote was in the worktree only, the one with work stayed after closing and the one without went away.

## 2026-12-26 (other agents over ACP; allowed commands in a turn of another chat)

- Bug: `Reading.only` came to be set in every turn another chat starts, and `listed` took it for the mark of a message
  of Home → a mark of its own, `of_home` → `test_a_whole_turn_another_chat_started_asks_before_what_you_allowed`, which
  runs the turn instead of giving the inbox by hand.
- Did: `agent/acp/`, a client of the Agent Client Protocol with nothing new to install: `client.py` (JSON-RPC over the
  program), `session.py`, `permits.py` (what it asks, through the same dialog, modes and rules) and `turn.py` (its answer
  as the messages of the screen). The agent is always put in its mode that asks; one without it is refused.
- Did: what an agent says of the account and its limits is neither shown nor saved. Only known messages are read.
- Did: the keyring is reached through `xdg-dbus-proxy`, with one name open: the whole bus of the session would let a
  program start another outside the sandbox.
- Bug: `./bash -c ls` was judged as `ls`, an edit skipped the read rules, and `rm` ran in `auto`, where the assistant has
  no `rm` → what a request says of itself is trusted only for what is wholly known → `test_what_asks_even_in_full`.
- Checked: `task check` in parts, with a small agent as a real program; and one real turn of Codex, a command and an edit.

## 2026-12-26 (what you wrote for Claude Code)

- Did: `agent/mine.py` reads the agents, skills and rules of `~/.claude` and `~/.agents` into the window that reviews a
  repository of skills. They start on, since they are of the person; those of a repository still start off.
- Did: a skill can have 200 files and 800 kB (100 and 400 before): one in use had 130.
- Checked: the tests of the chat, and a real home folder with 43 of them, read in 0.1 s and shown in 0.9 s.

## 2026-12-26 (reply to a selection, side chat)

- Did: `App(select_menu=)` draws buttons beside a finished selection and calls the option with a `Selected`. The chat
  uses it for Reply and Ask in side chat (`ui/quote.py`); a quote is a marker of the field, like a big paste.
- Bug: a secret that took two rows of the screen was quoted whole: `> ` between its halves hid it from the mask → a text
  is masked before it is changed → `test_a_secret_that_takes_two_rows_of_the_screen_is_masked_in_the_quote`.
- Did: the side chat (`ui/side/talk.py`) is a task of the window of the sub-agents, with a member of its own (`SIDE`) that
  only reads. It gets a copy of the history and the text of the turn going on, which the history does not have yet.
- Did: the instructions of the assistant and of Home say to do the short work and hand out only the long.
- Bug: after a click on an option, a drag from the same cell counted as a double click → the click on the option was not
  in the series → `_menu_pick` starts the series again → `test_selecting_the_same_text_again_after_an_option_is_a_new_drag`.
- Did: the tests that close the chat by a signal give a new process 60 s to open. On a busy machine loading the
  libraries alone took 12 s of the 20.
- Checked: `task check` in parts, over scripted models. The side chat was seen by eye at 150x34 and 80x24. The time of a
  frame with `select=True` did not change.

## 2026-12-26 (usage report, secrets by value, /tidy reads on, fast opening)

- Did: `/usage` (`agent/usage.py`, `ui/usage.py`) over a ledger, `usage.jsonl`, in the state folder. It is seeded once
  from the saved conversations when the app opens, before any turn, so a turn is not counted twice; it keeps no title.
- Did: secrets masked by value, not only by shape, in tool results, messages, attachments and what `/tidy` sends. A cut
  attachment says so. A save that fails is told, also on closing.
- Did: `/tidy` reads Home, and records how far it read of each conversation. Before, it read only the end of a long one
  and marked all of it as read. The scanner of the harness withholds notes with orders or hidden text; its rules about
  commands are off, since a note about a project may well quote a `$TOKEN`.
- Did: the open conversations show at 2.4 s instead of after 12 s (measured on 8 of them, up to 3.3 MB). Reading them
  took 0.4 s: they waited for all the libraries. `agent/resume.py` reads the JSON first (`see_open`), and the history
  waits only for the modules a history can name (`agent/warm.py`, `PARTS`).
- Bug: a selection kept from a wider screen → `_rows` read cells out of the buffer → a resize drops the selection, also
  under a dialog, and `_rows` clips → `tests/core/test_selection.py`.
- Did: a review of the secrets: structured results of tools were not masked, notes and goals neither, and the match of
  half a secret, meant for the terminal, masked common text everywhere (`postgresql://`).
- Bug: how much of a file was read became text (`2 lines`), and `waiting` still made it a number → the chat did not
  open with a waiting message that had an `@` file → the restore of each field of a record needs its own test →
  `test_a_waiting_message_with_a_file_comes_back`.
- Bug: a chat closed while the others were read was claimed again → `Shelf.closed` → the same test, closing before and
  after the read.
- Bug: a line of the ledger near the year 10000 broke the 5-hour blocks → `_use` checks the end of its block too.
- Checked: `task check` in parts, over scripted models. The report was seen by eye at 150x40 and 80x24.

## 2026-12-26 (join of Home's tools, task limits and prompts)

- Did: merged `feat/chat-home-tools`, `feat/chat-run-limits` and `feat/chat-prompts`, then fixed what only shows
  together: the closing reminder could ask for one more request after a limit (turning a whole answer into a failure) and
  came while Home waited for a chat; ids drifted after `remove_task`; an MCP tool of Home, for another chat, asked once
  only; a message of another chat or the end of a command gave a stopped task a whole new limit; a sub-agent written to
  ignored the limits of the settings.
- Checked: `task check`, over scripted models only.
- Known limits: a turn resumed after a restart starts its limit anew; the summaries of old turns are not checked against
  it; `remove_task` renumbers, so two calls by number in one response can hit the wrong step.

## 2026-12-26 (Home asks before each read for another chat)

- Did: in a turn another chat started, each read of a project and every command of Home asks first, naming the chat,
  the project and the call, for that call alone (user's decision: such a turn could read any open project and answer
  with it). `tests/examples/test_chat_guest.py`.
- Checked: those tests, failing before, and `task check`. Not tried by hand in a terminal.
- Also: hooks of every project ran twice in a call of Home; its Changes panel cut the file name off a whole path
  (`tests/examples/test_chat_home_review.py`).

## 2026-12-26 (Home with files and commands)

- Did: the chat that is always there reads, searches, edits and runs short commands in the projects you opened and its
  general folder (`agent/hands.py`). Each call names the project and runs as the one call of a small agent with that
  project's tools and guards, so there is no second permission system. In a turn another chat started it is
  `read-only` with nothing allowed; it changes no project where a chat of this window works.
- Checked: `tests/examples/test_chat_hands.py` and `task check`. Not tried by hand in a terminal.

## 2026-12-26

- Did (chat): limits of a task (`agent/limits.py`) and tool errors (`agent/errors.py`). The causes: no `usage_limits`,
  so the library's 50 requests held, counted together with the sub-agents; and one retry per tool, after which
  `UnexpectedModelBehavior` ended the run.
- Checked: `tests/examples/test_chat_limits.py` over fake models and `task check`. Not tried with a real model.
- Did: the list of steps of the chat's agents stood still because the harness shows the plan without the ids its
  update tools ask for, so an update by number was refused. Steps now get the number as id; reminders of the app after
  6 rounds of tools without the list and once on an answer with open steps; default instructions rewritten.
- Checked: `task check`; scripted models only, no real provider and no real conversation.

- Did: review of the join, with two fixes. A project that holds the state folder of the chat (the home folder) closes
  the whole of it to the file tools: in `edit` mode `prefs.json` was written without asking. A turn of another chat
  whose mode you raise reads no more messages.
- Checked: `tests/examples/test_chat_junction.py` and `task check`; esc and shift+tab over fake agents did not stall.

## 2026-12-24

- Did: seven branches of the chat joined, and what depended on it: read rules in the settings, the commands you allowed
  in the messages of Home, the waiting messages kept when the chat closes (they come back held) and the branch of a
  worktree on screen.
- Bug (found joining them): a `@` mention ignored the read rules, and a queued one sent the keys of a file unmasked,
  since it does not go through `begin`. `message` does both now (`ui/draft.py`, `ui/mentions.py`).
- Checked: `task check` and a test that kills the process with three agents at work. Known limit: a message the agent
  takes leaves the record of the chat on a different write than the one that puts it in the turn's messages, so a kill
  in between can lose it or show it twice (held).
- Did: the settings of the chat keep commands that run without asking (`agent/grants.py`, in your folder of the state,
  which the file tools refuse). Why not the harness's `allow` rules: a prefix alone would let an allowed `cat` read a
  `.env`. Turns that another chat started have no list. No earlier version had this screen: "don't ask again" lasts for
  the conversation only.
- Bug (found by review before the commit): an allowed `grep`, `git show` or `find` read `.env` or deleted without
  asking, since only the words were checked. Now it is a closed list (tests, builds, `git status`, `git log`), run as
  written; tests also take project paths and quiet flags. Why not a list of bad options: it would miss one.
- Did: a model for each kind of work (`ui/roles.py`): fast (summaries, `/tidy`), sub-agents, chats Home opens. Empty
  keeps what was done before, and a model named in the call wins. Checked: `task check`, after a second review, which
  added the test of the model of the chats Home opens.
- Did: a big paste is a marker in the field of the chat (`ui/draft.py`), sent whole. The pastes stay in the `Draft` after
  the message goes, so undo works; the history on disk keeps them beside the text with the markers. Files are attached
  only for the `@` you typed, not for one inside a marked paste.
- Did: `tree -L +9` and `du -d 0x9` listed the state of the chat without asking: the depth was taken for a folder. Now the
  word after `-L` or `-d` is the value of the option, and one that is not a plain number asks (`agent/basic.py`).
- Did: read rules for the chat (`agent/reads.py`), stored with the permissions (`agent/grants.py`, kind `read`). Why: the
  file tools could read a `.env`. A guard goes before `Permissions`, and the matcher of the harness's `FileSystem` is
  swapped, as it takes no exceptions. A command follows the rules only for the files it names; hiding them with
  bubblewrap is not done. No settings screen yet → `tests/examples/test_chat_reads.py`, `task check`.
- Did: the permission dialog of a write shows its diff (`agent/preview.py`); it never had one, only the path. The edits
  are applied by the harness's own `apply_replacements`, and keys are masked. The file is hashed: if it is another one
  when the call runs, nothing is written. Checked: `task check`; `test_side_panel_shows_context_cost_and_collapses_sections`
  fails in a worktree with a long folder name, also without this change. Not tried on a real terminal.
- Did: the window of a sub-agent scrolls. Why it did not: `takes_keys` covers only keys, so the wheel went to the
  `on_scroll` of the conversation, and the window's `Viewport` had an offset of the model that was never clamped. Its
  `Viewport` now scrolls by itself; the library sends the scroll keys of a `Modal` to it and keeps a reader in place
  → `tests/examples/test_chat_modal.py`, `tests/layout/test_covered.py`. Checked: `task check`; frame times not measured.
- Did: messages can be written while the agent works (`agent/outbox.py`, `agent/steering.py`, `ui/queue.py`). They go
  with the next request; after a stop or a failure they wait for you. Send now cancels the turn only when no tool or
  sub-agent is running, and keeps in the history what the turn had done. `alt+a` already went home, but not from the
  settings, a sub-agent's chat or the terminal. The message field had no way to start a line (`Autocomplete(lines=)`).
  Checked with `tests/examples/test_chat_queue.py` and `task check`; not tried in a real terminal with a real model.
- Did: a message of Home to a chat it opened keeps that chat's mode, up to the ceiling. Only what Home sends in a turn
  the person started counts, or another chat could reach those permissions through Home. The turn reads only those
  messages. Checked: `tests/examples/test_chat_home_mail.py`.
- Did: chats that Home opens begin in the mode the person chose for edits (`Prefs.handed_mode`, new mode `edit`).
  Why they asked for everything: the task arrived as a message of another chat, whose turn is forced to `read-only`
  → the new chat now begins the task itself (`ui/home.py`); later messages are still `read-only`. `shift+tab` did
  nothing while the agent worked (`when="idle"`) → it sets the `Gate` the running turn reads (`ui/mode.py`), also from
  the permission dialog. Checked: `tests/examples/test_chat_modes.py`, `test_chat_home.py`.
- Did: the open chats of the chat example come back after a quit or a crash (`agent/resume.py`, `agent/checkpoint.py`,
  `ui/resume.py`). A record and a lock per chat in `open/`, and the messages of the turn written at each step. Why:
  closing to update lost every agent. A call with no result is marked interrupted and never run by the app; a turn that
  had other permissions than its chat goes on asking. Checked: `tests/examples/test_chat_resume.py` and `task check`;
  not tried by hand in a terminal.
- Did: the agents of the chat look up the chat itself with `app_help` (`ui/manual.py`, `agent/about.py`). Why: Home could
  not say which key switches the permission mode. The text is built when asked, from the lists of shortcuts and commands,
  the rows of the settings and the chapter of the README, so nothing is written twice and only one line goes in every
  request → a shortcut left out of the lists fails `test_every_shortcut_of_the_app_is_in_the_help`.
- Did: the output of the terminal can be selected, a ▶ runs the commands of an answer in it (`ui/terminal.py`), and the
  assistant reads it (`agent/terminal.py`). Why a click and not a tool that types: your shell is outside the permission
  dialog and the sandbox. A long line of a block was cut on the screen, and the cut part would have run → a block with
  the button wraps → `test_a_command_with_the_button_is_never_cut`.
- Did: agents, skills and rules are files on shelves in `tuitela-own` (`agent/library.py`), so the person changes any
  prompt and adds agents. Skills also come from a repository (`agent/fetched.py`): a shallow clone with hooks off, read
  into memory, shown whole, written only when accepted and turned off. Why: a skill is instructions for an agent that
  has your permissions, so its text is read before it can do anything.
- Did: artifacts and the whiteboard. The assistant describes a tree of allowed components (`agent/board.py`), and the
  screen draws it (`ui/board/`). Why data and not Python: code would run outside the permission dialog. A button only
  writes in the field. A dense diagram of 4,000 characters took 2.5 s to draw, so the limit is 2,500.
- Did: chats and projects can be archived (`ui/archive.py`). A chat moves to `sessions/archive`; of a project only the
  path is kept, in `archived.json`. A save asked for before the move does not bring the chat back.
- Did: a security review of the ▶ and of the terminal. Now ▶ types only at a prompt of the shell, once, with nothing that
  does not show, and asks for a block over 20 lines; a block still being written has no ▶; every hidden variable and
  provider key is masked, also when the terminal broke it in lines (`TerminalScreen` remembers which rows wrap;
  it is now in `tuitela/core/screen.py`).
- Did: the end of a command started with ▶ starts a turn (`command_over` in `ui/terminal.py`). The shell says it is back
  at its prompt with bracketed paste; one that does not say it is read by its prompt sign, once the output is quiet.
- Did: Home archives the chats it opened (`archive_chat`). The gallery's look dialog is `fx.pick_look`, used by the chat
  too (`alt+l`). The shares of the context are one per line.
- Did: the chat opens in Home, and Home hears of every task it gave (`ui/report.py`). A chat closed in the middle of its
  answer saved nothing and told nobody. Now the answer is saved as far as it went, and the app writes to Home for a chat
  that ended, failed or was closed without writing. The lists say "Quiet" after three minutes without a sign.
- Did: commands that only read the project run without asking in `read-only` (`agent/basic.py`). Why a closed list and
  not a pattern: what is not wholly understood asks. The agents are told to keep commands short.
  Bug: a security review read files outside the project before this was committed, where the shell and the check were in
  different folders: `cd link && cd ..`, `ls missing && cd src; cat ../x`, `/proc/self/cwd` → a path through a link
  asks, and so does a `;` with a `cd` → `tests/examples/test_chat_basic.py` has each command. Its first fix let
  `grep -v +c .env` through (`+c` is a pattern, not an option); 22,000 random commands that pass were then run in a
  project with traps, and none read one.
- Checked: lint, types, security, the docs build and the whole suite on Python 3.15; the library on 3.10 and the
  examples on 3.12. The ▶ with real `sh`, `bash` and `zsh`. A page change of the gallery takes 4.1 ms before and after.

## 2026-12-23

- Did: a sub-agent is a chat in a window (`ui/side/`), with a field to write to it: `steer` of the harness while it
  works, a turn of its own with its history after that. Why: it was only a line and a report. A boolean the chat adds to
  `delegate_task` gives it a copy of the conversation (`agent/copied.py`), without the thinking and the call that has no
  answer yet. It is the assistant that asks for the copy, since each one costs its tokens again.
- Did: `/loop` (`agent/loop.py`, `ui/loop.py`), with the money limit of `/goals`. A turn you start between two of the
  loop does not count for its limits, and stopping yours does not end it.
- Did: `Align(backdrop=True)` and `Modal` take the widgets under them out of the focus and the mouse, so a modal can be
  part of a view and the page under it goes on drawing.
- Did: what a security review of the two found. A key in a file mentioned to a sub-agent was not masked → the text is
  masked with the files. A message of another chat entered the history between two turns of a loop, which go on with
  your permissions → it waits for the loop to end. A loop turn that began behind the question of `/clear` brought the
  history back → its answer is dropped. `/loop stop` left the turn going → it stops too. A model without a price ended
  the count of the money → the loop ends. Bug: `Tester.tick()` fired only the timers of the screen on top, so no test
  could see the third one → it follows the App → `test_tick_also_fires_the_timers_of_the_screen_under_a_dialog`.
  Checked: a test for each in `test_chat_agent.py` and `test_chat_loop.py`.
- Did: the chat has its controls around the field. Model, thinking and tools are of each conversation, and each
  sub-agent has a model; tabs, a status row, the plan with times, voice (`agent/voice.py`), the settings page
  (`ui/settings/`) and a fuller side panel (`agent/machine.py`). Why: the model was one for every chat, and what is in
  effect was spread over the header, the commands and `ctrl+p`. The library got what this needed: `fx.menu(by=,
  current=)`, `MenuItem(checked=)`, `fx.focus_next()`, `update.mount(takes_keys=True)`. The servers of the panel are
  the programs that listen and run in the folder of the project, read from `/proc`; stopping one asks, since it can be
  yours, and checks that the number is still of the same program.
  Bug: `[f"{a / b}"] * bool(b)` divides before it looks at `b` → use an `if` →
  `test_an_answer_reaches_the_chat_that_asked_for_it`.
- Did: the list on the left has the sub-agents under their chat, and a section with how many chats are in each state. A
  question of the assistant also takes an answer you write. A chat with a command running in the background is Working
  once you read its answer; before that it is Ready for review, or a server left running would hide that it ended.
- Did: what goes to stderr while an app runs waits for the screen to be given back (`held_stderr` in
  `core/terminal.py`). Bug: on Python 3.15 the chat read a saved conversation before the modules that define its parts
  were imported, so the memory and the messages of other chats came back as unknown, and the warning broke the screen →
  what reads classes by name imports them first → `test_a_saved_part_of_the_harness_comes_back_as_itself`.
- Did: what a security review of this work found. A key written as an answer reached the model → it is masked, as in a
  message. A sub-agent on a model with no known price did not count for the dollar limit of `/goals` → it counts at the
  price of the assistant's model. The recording was in `/tmp`, where a command of the agent could read it → the state
  folder. Closing the chat right after `alt+r` left the recorder running → `voice.drop_all()`. Checked: a test for each
  in `test_chat.py`, `test_chat_crew.py` and `test_chat_bar.py`.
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
