# Chat

A chat in the style of Claude Code: an assistant with tools for files, commands and search, on the
provider you choose.

## What it shows

- A large app split in two: `agent/` holds the agent (Pydantic AI, Pydantic AI Harness and the
  providers; it does not import tuitela) and `ui/` holds the screen built with tuitela. The two talk
  only through messages.
- Conversations and a Home that coordinates them, background tasks, a document pane and a board,
  each with its own part of the model. `hover`, `select_menu`, `confirm_quit` and `settings` are
  options of the App that the chat sets; `settings` keeps its look in a file of its own.
- A question before a command writes or runs, by the mode of the conversation. `f8` opens the debug
  pane: each request to the model, and how long it took.

## Run

```bash
uv run --group chat examples/chat   # needs the chat group and Python 3.12
```

## Keys

- `alt+c`: add a provider and its API key, or remove one. `OPENROUTER_API_KEY` in the environment
  works too. Keys are kept in `auth.json`, in the state folder of the chat.
- `alt+m`: pick the model. The chat starts with the one picked last, or the one in
  `TUITELA_CHAT_MODEL`. `/` in the field opens the menu of the commands.
- `alt+v`: variables. `alt+s`: an MCP server. `alt+a`: Home. `alt+e`: pick a file. `alt+up` and
  `alt+down`: previous and next chat.
- `ctrl+c`: quit, after a question. While the assistant works, it stops the turn.

![Chat: the opening logo, the `/` menu and the `/model` picker](../../assets/images/chat-demo.gif)

[The chat, in full](../guides/chat.md) · [Source](../../examples/chat)
