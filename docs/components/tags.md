---
description: Short labels that are added and removed one by one.
---

# Tags

```python preview
from tuitela import App, Model, Tags, TagsState


class Post(Model):
    tags: TagsState = TagsState(("python", "terminal"))


def view(m: Post):
    yield Tags(m.tags, width=50)


app = App(Post(), view)

if __name__ == "__main__":
    app.run()
```

## Usage

The tags and the field for the next one are a `TagsState`.

```python
from tuitela import Tags, TagsState

Tags(TagsState(("python",)), placeholder="new tag")
```

## Examples

### Add tags

++enter++ or a comma adds what was typed.

```python preview press=t,u,i,enter
from tuitela import App, Model, Tags, TagsState, Text


class Post(Model):
    tags: TagsState = TagsState(("python",))
    count: int = 1


def changed(m: Post, tags: tuple[str, ...]) -> Post:
    return m.set(count=len(tags))


def view(m: Post):
    yield Tags(m.tags, on_change=changed, width=50)
    yield Text(f"{m.count} tags", style="$muted")


app = App(Post(), view)

if __name__ == "__main__":
    app.run()
```

### Empty

```python preview
from tuitela import App, Model, Tags, TagsState


class Mail(Model):
    to: TagsState = TagsState()


def view(m: Mail):
    yield Tags(m.to, placeholder="add an address", width=50)


app = App(Mail(), view)

if __name__ == "__main__":
    app.run()
```

## State and callbacks

`m.tags.tags` is the tuple of tags. `on_change(model, tags)` is called when one is added or removed.

## Keys

| Key                 | What it does                                |
|---------------------|---------------------------------------------|
| ++enter++, ++comma++ | Add the tag                                |
| ++backspace++       | On an empty field, remove the last tag      |

A click on the `×` of a tag removes it.

## API

<!-- api: Tags -->
