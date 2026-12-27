# Explorer

A file explorer: a tree that opens folders as needed, a preview of the file under the cursor, search,
bookmarks and file changes.

## What it shows

- A `TreeState` whose folders load when they open, and a search by name that also goes through
  folders that are closed.
- A fuzzy finder over an index of names, built in a background job with `work`; folder sizes and
  previews are built in jobs too.
- Previews: PNG, GIF and PPM images (terminal pixels or half blocks), Markdown, code and hex dumps.
  A timer looks at the disk, so the preview follows a file that another program changes.
- `fx.prompt` and `fx.confirm`: every create, rename and delete asks first, and each one goes
  through `files.py`, which keeps the path inside the opened folder.
- Clickable `Breadcrumbs`, bookmarks, and a command that opens the file in `$EDITOR`.

## Run

```bash
uv run python examples/explorer [folder]   # without one, the current folder
```

## Keys

- `/`: search by name. `ctrl+f`: find a file by name, with a preview of each pick.
- `-` and `+`: close or open every folder. `f5`: read the folders again.
- `.`: show or hide the hidden entries. `o`: change the sort order.
- `c`: copy the path. `e`: open the file in `$EDITOR`. `S`: measure the folder under the cursor.
- `b`: bookmark the entry under the cursor. `'`: pick a bookmark.
- `n`: new entry. `r`: rename. `d`: delete.

![Explorer: a text file, Markdown, an image and code in the preview](../../assets/images/explorer-demo.gif)

[Source](../../examples/explorer)
