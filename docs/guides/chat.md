---
description: Everything the chat example does, from providers to permissions.
---

# The chat, in full

The manual of the [chat example](../examples/chat.md).

Run it with `uv run --group chat python -m examples.chat`. It is an AI chat that streams answers, mentions files with
`@`, runs `/commands` on the conversation and the agent, and asks before writing files or running commands. Short
commands that only read the project (`ls`, `head`, `grep`, `cd`…) run without asking. `ctrl+p` lists every option by
subject, each with its key. A big paste shows in the field as a marker, `[Pasted text #1 +120 lines]`, and is sent
whole. A click on the marker, or `alt+o`, opens its text in a window that only reads; in a message you sent, the marker
shows it as it was sent. The file tools stay inside the folder of the conversation, and commands start there. On Python
3.15 (`uv run -p 3.15 --group chat python -m examples.chat`) it opens in under a second: the libraries of the agent load
after the first screen. Older versions load them first, which takes a few seconds.

Before a write, the dialog shows what it changes, with line numbers, or says why it cannot. If the file changes while
you read, nothing is written and the assistant has to ask again.

A command that only does the work of a file tool is refused, and the assistant is told which tool to use: `cat` to read
a file, `sed -i` to change one, `echo`, `tee` or a heredoc to write one. Sending the output of a program to a file is
still fine. In a git repository, Changes also shows the files a command changed, with the diff of each one.

`alt+c` adds who answers: OpenRouter, Anthropic, OpenAI, DeepSeek, Groq, Ollama on your machine, or another provider,
at any address compatible with the API of OpenAI or of Anthropic. A form asks for the key and keeps it in
`~/.local/state/tuitela-chat/auth.json`, which only your user can read; `OPENROUTER_API_KEY` in the environment works
too. `/model` then lists the models of every provider you added, and the next chat starts with the one you picked last.

Another agent can also answer in a chat, over the [Agent Client Protocol](https://agentclientprotocol.com): Codex
(`codex-acp`), Antigravity (`agy acp`) or any program that speaks it. Install it and sign in to it, then add it in
`alt+c` with the command that starts it. It works with its own tools and model, in the folder of the project: before it
writes or runs, it asks, and the mode of the chat decides, with the change on the screen. It reads files by itself, so
your read rules hold only for what it asks. Your skills, hooks, MCP servers and sub-agents stay out of its chats, and
Home, `/goals`, `/loop`, `/compact`, `/tidy` and the side chat need a model of a provider. The state folder of the chat
is out of its reach on Linux with bubblewrap. An agent whose login is in the keyring of the system needs a switch in its
form, since other passwords may be there.

Several conversations run at once, each in its own project: `ctrl+n` opens one while the others go on, `alt+↑` and
`alt+↓` move between them, `ctrl+g` finds one and `alt+p` opens another folder. Each one is a tab over the conversation,
with `×` to close it and `+` for a new one. The list on the left (from 134 columns) says what each agent is doing,
with its sub-agents under it. Under the list is how many conversations are in each state, and a click goes to the next
one: Needs input, Working, Ready for review, Idle or Failed.

When a chat that may edit starts a turn in a project where another chat of the window is working, it gets a git worktree
of its own, so neither overwrites the other. It begins with the last commit and your uncommitted changes, on a branch
named in the conversation, and what you set for the project holds in it. Files that git ignores stay behind, and so do
those the read rules do not let the agent read. The work stays on the branch until you merge it. When the chat closes, a
worktree with nothing new is removed, and one with work is kept in `~/.local/share/tuitela-chat/worktrees`.

"archive" in `ctrl+p` takes chats and projects you are done with off the lists. A project goes with its chats, and Home
no longer hands it tasks. Nothing is deleted, no file of the project is touched, and "bring back" lists them: opening one
brings it back, as opening its folder does.

The row under the field tells where the agent works (the folder, this computer or a remote one, the branch) and what
answers: the tools, the model and the thinking, each with a menu. Every conversation has its own. The tools are the web
search and the MCP servers of the project, and you switch several without closing the menu. Each sub-agent can have a
model too: you pick it in `/agents`, or ask the assistant for one ("open a sub-agent with haiku").

In the settings (`f2`), **Model** also takes a model for each kind of work, in every conversation: a fast one for the
summaries and `/tidy`, one for the sub-agents and one for the chats Home opens. Without one, nothing changes.
**Permissions** lists commands that run without asking, for this project or every project. Only tests, builds,
`git status` and `git log` can be on it (`uv run pytest`, `make test`); `grep`, `find`, `git diff` or an interpreter
keep asking. A test command also takes files of the project and `-q`, `-v`, `-x`; nothing else is added to what you
wrote. A line that names a secret or a place out of the project asks. Tests and builds run the project's code, though,
which can read and change files.

The row over the field has the permission mode, the cost, the time worked, and buttons for the changes, the plan, the
tasks and the panels. While the assistant works, its plan is a list there, with the time of the current step. Under
each answer is who wrote it, in how long and how fast.

`+` in the field mentions a file, runs a command or adds tools. `alt+r` records what you say, and again writes it in
the field, for you to read before it goes. It needs `pw-record` or `arecord`, and OpenAI or Groq among your providers:
the recording goes to that provider and is then deleted.

`f2` opens the settings in a window, in sections with a search: general, model, providers, agents, skills, rules,
prompts, tools, variables and memory. A file opened from there comes back to the same row when you close it.

`alt+l` opens the look: the theme, the borders and how tabs, fields, progress and spinners are drawn. The chat keeps it.

Agents, skills and rules are files of yours, listed in the settings (`/agents`, `/skills`), each one on in every project
or only in some:

- An **agent** is a sub-agent with its own instructions and model, and may change files or only read. You can
  also rewrite the instructions of the assistant, of Home and of the three sub-agents it starts with, and
  go back to the original.
- A **skill** says how to do something: a folder with a `SKILL.md` and other files, such as examples and scripts. The
  assistant reads its description and opens the rest when the task calls for it; `/its-name` in the field asks for it.
- A **rule** goes in the instructions of every agent where it is on.

You write them in the editor of the chat, or bring skills from a git repository by its address (`owner/repo` on GitHub).
A list shows what the repository has, with the whole text of each skill and a warning where one looks risky. Nothing in
it runs, only the ones you accept are kept, and they stay off until you turn them on. "Look for a new version" shows
what changed before it takes the place of yours. What you remove goes to an archive.

**Prompts** (`/prompts`) holds the texts the chat tells a model. Yours to change: the instructions of the assistant, of
Home and of the sub-agents, of the side chat, both summaries, `/tidy`, `/goals` and `/loop`, and, for each permission
mode, a text the assistant and its sub-agents are also told while in it (empty at first; it allows nothing more). Each
one has Edit, Compare with the original and Back to the original, and yours is used from the next turn. The texts for
goals and for a loop at a set time keep `{goal}` and `{every}`, which the app fills in. A text of yours that is empty
or lost one of these stops what uses it and says why. An update never erases yours: when the original changed, the row
says so, Compare shows what changed in it, and "Keep mine" clears the notice. What protects you, and what the app says
by itself, is listed there to read only, and is said whatever your texts say.

"From Claude Code", in the same settings, brings what you already wrote for it: the agents, the skills and the rules of
`~/.claude` and `~/.agents`, with `CLAUDE.md`, `AGENTS.md` and `CONTRACT.md` as rules. The same list shows the whole text
of each one. An agent that had no tool to edit there only reads here, and its model is not kept, since the names differ.
What you accept is copied and is on in every project. Opening it again lists only what is new or changed there.

The assistant can answer with something to look at instead of words: an artifact, made of components of tuitela. It has
tables, bars, lines, heatmaps, diagrams, trees, steps, progress, code, differences, pixel drawings, boxes, columns and
buttons that write a request in the field for you to send. It sends them as data, which the chat checks and draws; no
code runs. An artifact stays in the conversation, and `f9` opens the whiteboard beside it, with the last version of
each one. Ask for a change and the new version takes the place of the old.

For a text to read or keep, such as a plan, a report or a script, the assistant writes a document. In the conversation
it is one line with its name and size. A click opens it on the whiteboard, with Markdown formatted and code in colors.
Select a part of it to answer, use Source to see the Markdown as written, Copy for the whole text, or Save… to write it
as a file. It is not in the project
until you save it: you say the name, inside the folder of the chat, and a file that is already there is replaced only
after you confirm. A new version replaces the whole document, and the lines of the earlier ones open the latest.

The assistant hands work to three sub-agents (an explorer and a reviewer that only read, and a worker that writes), and
leaves commands such as a development server running. It does the short work itself, and hands out only what is long or
can go on apart. `/tasks` shows what each one is doing, with a button to stop it; the commands stop when the chat
closes.

The assistant waits for these sub-agents before it answers, and each one is a chat. A click on it opens a window over
the conversation with what it was asked, its thinking, its
tools and its answer, and a field to write to it. While it works, your message reaches it at its next step; after that,
it goes on from where it ended, with the permissions of the conversation, and the assistant is not told. It starts with
the task the assistant wrote and, when the assistant finds that it needs it, with a copy of the conversation. `esc`
goes back and `ctrl+c` stops it.

Long work can also run in the background: a sub-agent does it alone, and the conversation goes on. You start one with
`/bg review the last commit`. The first word can be the agent (`/bg reviewer review the last commit`); without one it is
the worker. The assistant and Home start them too, and a conversation runs up to four at once. A background task is not
in the list of chats: it is in the tasks pane, with what it is doing, its time and a button to stop it. When it ends, a
notice says so and its report enters the conversation. The agent that started it reads the report and goes on, as soon
as the conversation is idle. For one you started with `/bg` no turn begins, and the agent knows the report from your
next message on. View transcript, on its card, shows all it did, and after it ends a button there turns it into a chat
of its own.

`/tasks` opens the tasks pane beside the conversation, and so do the `tasks` count above the field and the Tasks line of
the panel on the right. Each sub-agent, background task and command that runs has a card with its time and a button that
stops it, as do the loop, with when it runs next, and the goals. A click on a card opens what was asked, what it is
doing and what came of it. Stop all tasks asks first and does not stop the answer of the assistant. What finished is
folded at the bottom. The pane takes the place of the files and of the whiteboard, and `×` or `/tasks` closes it.

A background task has the mode the conversation had when it started. When you lower the mode of the conversation, that of
the task goes down too, and it comes back up when you raise it, never above the one it started with. Its requests show
in the same dialog, which says who asks. What you told the conversation not to ask again, a task still asks. One that
edits does not start in a folder where another chat is working. The tasks stop when their chat or the app closes, and
the question before closing says how many there are.

When the assistant or Home start one that edits, they give it its files: it writes no other with the file tools, and
nobody else in the conversation writes them while it runs, so tasks that run together do not overwrite each other. It
does not check commands of the shell. A task you start with `/bg` has no list.

Each background task has its own limit of money and tokens, so the agents start at most ten in a conversation until you
write again. Those you start with `/bg` do not count. And if another chat wrote to the conversation since your last
message, the turn that a report starts asks before each write and command, as a turn of that chat does, until you write.

Select a text with the mouse, in the conversation, the terminal, a file or an artifact, and two buttons show beside it.
Reply puts it in the field as a marker, after what you already wrote (`[Quote from the terminal #1 +5 lines]`), and it
is sent whole, with where it came from. Ask in side chat puts it in the field of the side chat.

The side chat (`alt+q`) is a window at the right where you ask about the conversation while the assistant works. It
starts with a copy of the conversation, with the turn going on, and only reads the project. The assistant does not see
what is said there. `esc` goes back, `alt+q` opens it as you left it, and `ctrl+n` in it starts another one with the
conversation as it is now. It costs what any turn costs, and counts in the conversation; it ends when the chat closes.

Agents of different conversations
write to each other: a message wakes an idle one, up to five times in a row until you write again, and what it does
then always asks first, whatever the mode of its conversation. One message is different: what Home sends, in a turn you
started, to a chat it opened keeps the mode of that chat, never above the one of "Chats that Home opens". A message nobody read before the chat closed is there
when its conversation opens again.

The app opens in Home, a chat that is always there, first in the list and apart from the projects, as you left it.
`alt+a` goes back to it from any chat (while the agent works, enter queues your message
for its next step, `alt+g` sends it now, and shift+enter, alt+enter or `\` and enter start a new line), and `/clear` is
what empties it. Talk to it about anything, or ask it to hand a task to a project. It
runs a background task there, with no chat to look after, or opens a chat when you ask for one or the work is long and
you want to follow it; the answer comes back to it either way. A background task of Home that edits has at most the mode
of the chats it opens (below). It also does the small things
itself: it reads, searches and edits files and runs short commands in the projects you have opened and in its general
folder, naming the project in each call, under that project's read rules, allowed commands, approval dialog and sandbox,
in the mode of Home (`read-only` unless you change it). In a turn another chat started it is `read-only` whatever that
mode, and what you allowed does not count. In such a turn it also asks you before each read of a project (a file, a
search, a listing) and before every command, also `ls` or `git status`: the request names the chat that wrote, the
project and the path or command, a yes is for that call alone, and the turn waits for you. It does not change a project where another chat is working. It reads its
terminal (`f3`) as the others do. An MCP server works there once you turn it on for Home, and in a turn another chat
started each call of its tools asks you too, for that call alone. It
only opens chats in projects you have opened before, or in `~/.config/tuitela-chat/general` for what belongs to no
project, up to five in one answer. A task that only reads starts in `read-only`; one that changes files starts in the
mode you chose in the settings (`f2`, "Chats that Home opens"): `edit` unless you say otherwise, which writes the files
of the project without asking and still asks before commands. The agent of Home cannot ask for more. That first turn is
not one of a message from another chat: what you allowed for the project holds in it. `shift+tab` or `/permissions`
changes the mode of any chat at any time, also while it works (from its next call on) or while it asks you something.
When a message of another chat or a goal started its turn, Home asks before each chat. "Handed out", in the panel on the right, has the last 20 tasks with the state
of each, and a click opens the chat. A chat that ends without writing back, fails, or is closed in the middle of the
task makes the app tell Home, and what it had answered is saved. One with no sign from its agent for three minutes shows
"Quiet" and for how long. Beside the state, there and in the list of chats, are the steps done of the plan of the chat
("Working 3/7"). Ask Home how the tasks are going, and it sees each of them with its steps, closed ones too. Each chat it opens gets a short title, which Home can change; a name you give (`/rename`, or a click on the title)
stays. Ask it to archive a chat it opened, and it does once that chat is
done. With two windows of the chat open, Home is in the first.

The chats you have open come back when you open the app again, until you close or archive them, each with its history,
model, permissions and task. Their text shows first, and you can write in one as soon as its history is read, a few
seconds later. An agent that was working goes on, one every few seconds. What it was running is not run
again: the call shows as interrupted and the agent checks before it repeats it, and what waited for your permission or
answer is asked again. In the settings (`f2`) you can be asked first, or have them wait for you. Agents do not work
while the app is closed; background commands and tasks, sub-agents, loops and goals end with it.

`f6` opens the files of the project beside the conversation (in its place under 114 columns): the tree and the
previews of the explorer example, and `enter` or `alt+e` opens a file in the modal editor, which opens and saves only
inside the project. An open file follows what the agent writes; one with unsaved changes is kept, and saving it asks
first. `f7` is focus mode: only the conversation, the files when they are open, the field and the permission mode.

`f3` opens your own shell under the field, in the folder of the project. A drag selects its output and copies it. Blocks
of commands in an answer have a `▶`, which runs them in that shell, as they show, when you click. It clears what was
typed at the prompt, waits for a program that is running to end first, and asks before a block of more than 20 lines.
When the command ends, the assistant goes on by itself from its output. The assistant can read
this terminal and wait for a command to end, in every permission mode, with your keys and the secrets of `alt+v` masked;
only you type in it. What it reads goes to the provider of the model: "Read the terminal", in the tools under the field,
turns that off for a conversation.

The panel on the right (`ctrl+b`) shows how full the context is, with what and how much is left before a summary, the
plan, one line for what runs beside the answer, which opens the tasks pane, the files the assistant made, changed and
read, the tools it used, which MCP servers connected, the instructions it follows and what it remembers. On Linux it
also has the CPU, the memory and the disk, and the servers running in the folder of the project, whoever started them,
each with its port and a button that asks before it stops it. A changed file opens its diff, and a conversation stays
Ready for review until you have looked at them all. The instructions are the project's `AGENTS.md` or `CLAUDE.md`. On a
narrow terminal, which has no panel, `/plan`, `/tasks`, `/changes` and `/memory` open the same things.

`/memory` has two notebooks: one of the project, and one read in every project. You and the assistant write in both; you
can also edit, archive, bring back and delete a note. An archived one leaves what the assistant reads. In `read-only`
the assistant asks before it writes a note, and for the notebook of every project it asks in every mode. The notes are
in `~/.local/state/tuitela-chat`, outside the repository.

`/tidy` looks after them. The model reads the conversations of the project that ended and proposes what to write, what
to merge and what to archive, such as a note not used in 60 days. A list shows each change with its text, and you
accept or refuse them. Nothing is deleted: a text that is replaced goes to the archive. With "Look after the memory"
in the settings (`f2`), off at first because it costs tokens, the chat reads them by itself when five or more have
ended. It checks that once each time it is open, after an answer, and the list waits for you in the side panel. The
conversation of Home is read too, while it is open. A long conversation is read in parts: the chat says when there is
more, and the next `/tidy` goes on from there. A note that gives orders to the model ("ignore the previous
instructions") or has characters that do not show is not written by the assistant, nor read by it.

`/usage` shows what the chat spent: by day, week, month, conversation, project, model and block of five hours, with the
tokens of each kind and the cost. `1` to `7` change the report, `p` the period, and `m` shows each model apart. The side
panel has the totals of today and of the block that is open. The record is a file in the state folder, with no text of a
conversation. The cost uses public prices, so it is an estimate, and a model with no known price has only its tokens.

A conversation can go on for as long as you want: before the window of the model is full, its old turns become a
summary. All of it stays on the screen and on disk, and the assistant can search it. `/compact` does the same at any
time.

A long task is not cut short by the number of requests: after 100 of them the assistant says where it is and goes on by
itself. What ends it is what one task may spend, $5.00 (when the price of the model is known) or 20 million tokens, with
its sub-agents; then `alt+k` or the Continue line goes on, with the whole limit again. Only you give it that: until you
do, or write there, a message of another chat waits and the end of a command starts nothing. All three limits are in the
settings (General). A tool that fails tells the model why and the answer goes on; it ends only when the same call fails
the same way five times.

Work of more than one step has a list of steps, and the app reminds the agent of it: after several calls without
touching it, and once when it ends with steps open. Home is not reminded while a chat it gave a task to has not answered,
and no agent is after a limit. A reminder answers no request and changes no mode.

`/goals` lets the assistant go on by itself. You write a list of goals and set the limits: how many turns, how many
dollars (when the price of the model is known) and the permission mode, which ends with the goals, as does what you
allow meanwhile. It takes one goal at a time and goes to the next when it says that one is met. It stops at a limit,
when a turn fails or with `esc`, and waits for you when it has a question or needs a permission. The last request can go
a little over the dollars, since its price is known when it ends.

`/loop 5m look at the tests` runs a prompt now and again every five minutes, in the same conversation; `/loop look at the
tests every 5 minutes` is the same. Without an interval the assistant chooses when to go again, from a minute to an
hour, and ends the loop by not choosing. You can write between two turns, and other chats can be on the screen. It ends
when the assistant finds nothing left to do, after 50 turns or one dollar (when the price of the model is known), when
one of its turns fails, with `esc` during a turn, with `/loop stop`, or when the chat closes. Its turns have the
permissions of the conversation, and a question waits for you. A message of another chat waits until the loop ends.

`alt+v` keeps the tokens and settings the commands of the agent need, for every project or for one, each with a line
that says when to use it. The agent reads the name and that line, never the value of a secret. A secret goes only to a
command that asks for it by name, and the chat asks you each time, whatever the permission mode: the dialog shows the
command and the secrets it would read. Its value is masked in what the command prints. Read rules say what the agents
may not read, in every mode: `.env`, keys and `~/.ssh` are denied from the start (`.env.example` is not). You see them
and add or remove yours in the settings (f2 > permissions); they are kept in `permissions.json`, in the state folder, as
`{"kind": "read", "pattern": "*.csv", "verdict": "deny"}` (`deny`, `ask` or `allow`). A command follows them only for the files it names: a script or `grep -r` can still read one. A command you allow can still
send it away, so read it first. The other commands, and those left running, have no secret. On Linux with
[bubblewrap](https://github.com/containers/bubblewrap) installed, commands do not see the folder where the chat keeps
your keys, nor the sockets of your session and of tmux. A service that starts programs for you, such as Docker, or a
file that runs later, such as `.bashrc`, is still a way around. Without it, a command can read that folder as any
program of yours can.

Some rules hold in every permission mode, `full` included:

- A key found in a file the agent opens, in a page or in what a command printed is masked before the model reads it, by
  its known shape (OpenAI, GitHub, AWS, a private key and others). Your own keys and the secrets of `alt+v` are masked
  by their value, whatever their shape; one that is encoded (base64, escaped) is not found. `AGENTS.md` and the notes go as they are. One you paste in a message, or in a
  file you attach with `@`, is masked too, and `alt+v` is offered.
- A character that does not show, in a command or a file the agent asks to write, is shown as its code (`<U+202E>`).
- The agent cannot write a masked key over the real one.
- `git push`, `git reset --hard`, `git clean`, `sudo` and publishing (a package, a container image) ask every time, and
  so does what looks like them, such as `git stash push`. `rm`, `dd`, `shutdown` and the like do not run at all.
- The file tools stay inside the project, and never open the keys, your hooks or your instructions.
- An agent that repeats the same step is told to try something else.
- The question shows the whole command: a long one wraps and scrolls.
- A question of the assistant takes one of its options or an answer you write (`tab`).

They read the text of a command, so a script the agent writes can get around them. For work you do not trust, run the
chat in a container.

`alt+s` gives the assistant more tools, from [MCP](https://modelcontextprotocol.io) servers: a command that runs on
your computer (`uvx mcp-server-git --repository {project}`, where `{project}` is its folder) or an address. Each
server is off until you turn it on for a project, and a repository cannot bring one. It gets only the variables
(`alt+v`) you name in its form, without asking again: a command as its environment, an address as its token. The chat
asks before each new tool, except in `full`, and masks keys in the answers. Sub-agents do not have these tools.

`alt+i` opens your own instructions in the editor, and `alt+h` a Python file with the
[hooks](https://pydantic.dev/docs/ai/core-concepts/hooks/) of Pydantic AI, both for every project or for one. A hook
runs before or after a tool of the assistant and its sub-agents, and can refuse it:

```py
from pydantic_ai import ModelRetry


@hooks.on.before_tool_execute(tools=["run_command", "start_command", "run_with_secrets"])
async def no_push(ctx, *, call, tool_def, args):
    if "git push" in args["command"]:
        raise ModelRetry("I push the commits myself")
    return args
```

These files stay in the chat's own folder, so a repository cannot bring hooks, and the agent's file tools do not open
them. They cannot be links, as in a folder of dotfiles: a command could change what is behind one. What a hook prints
shows in the debug pane. A file with an error stops the turn until you fix it.

`f8` opens the debug pane: each request to the model, answer and tool of the assistant and its sub-agents, with how long
it took; a click on a step shows its full text, up to 8,000 characters.

![Chat: the assistant at work, with its plan, the files it changed and the debug pane](../../assets/images/chat-agent.svg)

Ask the assistant or Home about the chat itself, such as which key switches the permission mode: it looks the answer up
in the shortcuts, commands and settings the chat has, and in this chapter, and says when it does not know. That only
reads: it changes no setting and no permission.

![Chat: the opening logo, the / menu and the /model picker](../../assets/images/chat-demo.gif)

[Still image](../../assets/images/chat.svg)
