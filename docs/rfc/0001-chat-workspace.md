# 0001: The chat example becomes a workspace for agents

- Status: accepted
- Date: 2026-12-23

## Context

The chat example runs several conversations, sub-agents and background commands, and keeps notes per project. What it
lacks to be used every day:

- It talks only to OpenRouter, with a key read from the environment. A key cannot be set from the screen.
- The instructions of a project are only the `AGENTS.md` or `CLAUDE.md` of its repository. There is no place for
  instructions of your own, and no MCP servers.
- Notes can be read and deleted, one at a time. They cannot be written or edited by hand, and nothing is shared between
  projects.
- A command that needs a token has it only when the whole chat was started with it, and the agent cannot know what it
  is for. Nothing can check or change what a tool does.
- A long conversation is cut by hand with `/compact`, and what was summarized cannot be found again.
- Notes only pile up: nothing merges them, and one that was never used again stays in every prompt.

## Proposal

Seven phases, each one usable and released alone. The code stays in `examples/chat` and imports only the public parts of
tuitela, so it can become a project of its own later.

### 1. Providers

`/connect` lists the providers (OpenRouter, OpenAI, DeepSeek, Groq, Ollama, or any address that speaks the OpenAI
protocol) and opens a form for the name, the address and the key. A conversation keeps its provider in the name of its
model: `deepseek:deepseek-chat`; a name without a provider is of OpenRouter.

Keys are kept in `auth.json`, in the chat's own state folder, which only your user can read. This replaces the rule that
the key comes only from `OPENROUTER_API_KEY`; the variable still works when no key was saved. The file tools of the
agent and `@` mentions refuse that file.

### 2. Projects

A page per project: its folder, your own instructions for it (kept outside the repository, opened in the modal editor),
and the MCP servers it uses. A server is a command that runs on your machine or an address that gets your data, so it is
off until you turn it on for that project, and its tools go through the permission dialog. A repository can never turn
one on by itself. Needs the `mcp` extra of `pydantic-ai-slim`.

Built, without a page of their own: `/mcp`, and `/instructions`, which opens yours for every project or for one.
Sub-agents get the instructions too.

### 3. Variables and secrets

`/env` lists variables, each with a name, a value and a description of when to use it, for every project or for one. The
agent is told the names and the descriptions, and its commands run with the values. A value is a secret unless you say
otherwise: only a command that names it gets it, after you allow it, in every permission mode; the harness masks it in
what that command prints, and no page shows it again. A command left running has no secret, since its log is not masked.
Values are kept in `auth.json`, under the same rules as the keys. Built.

### 4. Hooks

`/hooks` opens a Python file, for every project or for one, that gets the `Hooks` of Pydantic AI: what runs before and
after each tool, each request and each turn, of the assistant and of its sub-agents. It can refuse a call and tell the
agent why. The files are in the state folder and only you write them: a repository cannot bring its own, since a hook
runs as your user. A file with an error stops the turn, so a hook that forbids something is never skipped in silence.
Built.

### 5. Memory

A page with two notebooks: the general one, read in every project, and the one of the project. Notes can be added,
edited, removed, archived and brought back. The agent writes to the notebook of the project; a note in the general one
always asks first, because every project reads it. Built: `/memory`.

### 6. The lasting chat

One conversation that never ends. Old turns are summarized on their own as the window fills, the whole text stays on
disk, and the agent has a tool to search it. It can go on by itself through a list of goals, within limits set
before it starts: a number of turns, an amount of money, and the permission mode. It stops at a limit, when it needs an
answer, or with esc. Built: `/goals`; the money needs a model whose price is known.

### 7. Upkeep of the memory

A mode in which the agent reads the conversations that ended, writes what is worth keeping, merges notes that say the
same, and archives those not used for a while. It shows what it wants to change as a list to accept or refuse. Nothing
is deleted: an archived note leaves the prompt and can come back. Built: `/tidy`, and a setting, off at first, that
reads them by itself.

## Alternatives

- **The system keyring for the keys.** Safer than a file, but it needs a dependency, and is missing on many servers. A
  file only the user can read is what `opencode`, `gh` and the AWS tools do.
- **A field `provider` in each conversation.** Two fields that must always change together, and saved conversations
  would need a second one. The provider in the name is one value.
- **Every command with every secret, masked in what it prints.** It was built first. In `auto` and `full` a command could
  send one away without anyone seeing the command, and the log of a background one kept it.
- **Hooks as shell commands in a settings file**, as in Claude Code. They work with any language, but Pydantic AI already
  has hooks in Python, with the arguments as objects and a way to answer the agent.
- **A new repository now.** The parts still change with the library; moving later costs one folder.
- **A vector database for the memory.** Notes are few and short: text search finds them.

## Consequences

- Better: any provider, one place per project, and a memory that can be read and corrected.
- Worse: a key on disk. With bubblewrap (Linux) commands do not see its folder; elsewhere, in `auto` and `full`, a
  command that nobody was asked about can read it, as any program of your user can.
- Worse: a command you allow can send a secret away or print it in another form, which no mask sees.
- To watch: the money spent by an agent that goes on alone, and a web page or a file that asks the agent to save a
  note: a note is read by every later conversation.
