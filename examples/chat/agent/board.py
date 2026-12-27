"""What the agent draws: an artifact is a list of components of tuitela written as data, never as code, so showing one
does nothing but show it. Here is what each component takes, the limits, and the tool that shows an artifact. The screen
(ui/board/) makes the nodes."""

from __future__ import annotations

import json
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated, Any, Literal, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator
from pydantic_ai import ModelRetry, Tool

from .bridge import Bridge, Drawn

SHOW = "show_artifact"
MAX_CHARS = 60_000  # of a whole artifact
MAX_PARTS = 200
MAX_DEPTH = 24  # of the data: a component inside another takes two or three levels
MAX_ROWS, MAX_COLUMNS = 200, 12
MAX_POINTS = 1_000
MAX_SERIES = 6
MAX_NODES = 300  # of a tree
MAX_DIAGRAM = 2_500  # characters: its layout is what takes the longest to make
PIXELS_WIDE, PIXELS_TALL = 120, 80
ERRORS_TOLD = 5
READ_CACHE = 64  # artifacts kept as read

Label = Annotated[str, Field(max_length=200)]
Prose = Annotated[str, Field(max_length=20_000)]
Number = Annotated[float, Field(ge=-1e15, le=1e15, allow_inf_nan=False)]
Count = Annotated[float, Field(ge=0, le=1e15, allow_inf_nan=False)]
Color = Annotated[str, Field(pattern=r"^(primary|secondary|success|warning|error|muted|#[0-9a-fA-F]{6})$")]
Cell = Union[Label, bool, int, float, None]


def one_line(text: str) -> str:
    if not text.isprintable():
        raise ValueError("one line of text, with nothing that does not show")
    return text


Title = Annotated[str, Field(min_length=1, max_length=80), AfterValidator(one_line)]


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Words(Part):
    type: Literal["text"]
    text: Prose
    color: Color | None = None


class Big(Part):
    type: Literal["big"]
    text: Annotated[str, Field(max_length=20)]
    color: Color = "primary"


class Source(Part):
    type: Literal["code"]
    text: Prose
    language: Label = ""


class Changes(Part):
    type: Literal["diff"]
    old: Prose
    new: Prose


class Table(Part):
    type: Literal["table"]
    columns: Annotated[tuple[Label, ...], Field(min_length=1, max_length=MAX_COLUMNS)]
    rows: Annotated[tuple[tuple[Cell, ...], ...], Field(max_length=MAX_ROWS)]

    @field_validator("rows")
    @classmethod
    def whole(cls, rows: tuple, info: Any) -> tuple:
        wide = len(info.data.get("columns", ()))
        if wide and any(len(row) != wide for row in rows):
            raise ValueError(f"every row needs {wide} cells, one for each column")
        return rows


class Bar(Part):
    label: Label
    value: Number


class Bars(Part):
    type: Literal["bars"]
    items: Annotated[tuple[Bar, ...], Field(min_length=1, max_length=MAX_ROWS)]
    color: Color = "primary"


class Series(Part):
    name: Label = ""
    values: Annotated[tuple[Number, ...], Field(min_length=1, max_length=MAX_POINTS)]


class Lines(Part):
    type: Literal["lines"]
    series: Annotated[tuple[Series, ...], Field(min_length=1, max_length=MAX_SERIES)]


class Heat(Part):
    type: Literal["heatmap"]
    rows: Annotated[tuple[Annotated[tuple[Count, ...], Field(max_length=PIXELS_WIDE)], ...],
                    Field(min_length=1, max_length=PIXELS_TALL)]


class Progress(Part):
    type: Literal["progress"]
    label: Label = ""
    value: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    color: Color = "primary"


class Steps(Part):
    type: Literal["steps"]
    labels: Annotated[tuple[Label, ...], Field(min_length=1, max_length=MAX_COLUMNS)]
    current: Annotated[int, Field(ge=0, le=MAX_COLUMNS)] = 0


class Branch(Part):
    label: Label
    children: tuple[Branch, ...] = ()


class Tree(Part):
    type: Literal["tree"]
    items: Annotated[tuple[Branch, ...], Field(min_length=1)]


class Diagram(Part):
    type: Literal["diagram"]
    source: Annotated[str, Field(max_length=MAX_DIAGRAM)]


class Pixels(Part):
    type: Literal["pixels"]
    rows: Annotated[tuple[Annotated[str, Field(max_length=PIXELS_WIDE)], ...],
                    Field(min_length=1, max_length=PIXELS_TALL)]
    colors: dict[Annotated[str, Field(min_length=1, max_length=1)], Color]


class Button(Part):
    """It writes `prompt` in the field, for the person to send or not. In one line and short, so all of it is seen, and
    never one of the / commands, which act on the chat."""

    type: Literal["button"]
    label: Annotated[str, Field(min_length=1, max_length=40)]
    prompt: Annotated[str, Field(min_length=1, max_length=200)]

    @field_validator("prompt")
    @classmethod
    def plain(cls, prompt: str) -> str:
        if not prompt.isprintable() or prompt.lstrip().startswith("/"):
            raise ValueError("a prompt is one line of text and does not begin with /")
        return prompt


class Box(Part):
    type: Literal["box"]
    title: Label = ""
    content: tuple[Component, ...]


class Section(Part):
    type: Literal["section"]
    title: Annotated[str, Field(min_length=1, max_length=200)]
    content: tuple[Component, ...]


class Columns(Part):
    type: Literal["columns"]
    columns: Annotated[tuple[tuple[Component, ...], ...], Field(min_length=1, max_length=4)]


Component = Annotated[Union[Words, Big, Source, Changes, Table, Bars, Lines, Heat, Progress, Steps, Tree, Diagram,
                            Pixels, Button, Box, Section, Columns], Field(discriminator="type")]


class Artifact(Part):
    name: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]
    title: Title
    content: Annotated[tuple[Component, ...], Field(min_length=1)]


for _model in (Box, Section, Columns, Artifact):
    _model.model_rebuild()
ARTIFACT: TypeAdapter[Artifact] = TypeAdapter(Artifact)

ABOUT = """Show the user something visual: a chart, a table, a diagram, a dashboard, a drawing. It appears in the \
conversation and stays on the whiteboard. Use it when seeing helps more than reading; a plain answer needs none.

Args:
    name: short id in lowercase with hyphens. The same name again replaces the artifact, whole.
    title: what it shows, in a few words.
    content: list of components, from top to bottom. Each is an object with "type" and:
        text: text (Markdown), color?
        big: text (up to 20 letters or digits, drawn large), color?
        code: text, language?
        diff: old, new
        table: columns [text], rows [[cell]]
        bars: items [{label, value}], color?
        lines: series [{name, values}] (a line chart)
        heatmap: rows [[number, 0 or more]]
        progress: value from 0 to 1, label?, color?
        steps: labels [text], current (how many are done)
        tree: items [{label, children?}]
        diagram: source. "flow right\\n A[Start] --> B{Ok?}\\n B -->|yes| C(End)" or \
"sequence\\n Client -> API: GET /users\\n API --> Client: 200"
        pixels: rows [text], colors {one character: color}. A character without a color is empty
        button: label, prompt. A click writes the prompt in the user's field, for them to send
        box: title?, content [components]
        section: title, content [components]. Closed until the user opens it: for details
        columns: columns [[components]], side by side, up to 4
    color is primary, secondary, success, warning, error, muted or "#rrggbb"."""


def depth_of(value: Any) -> int:
    """How deep lists and objects go, without recursion: this looks at data nobody checked yet."""
    deepest, left = 0, [(value, 1)]
    while left:
        one, depth = left.pop()
        if isinstance(one, (dict, list, tuple)):
            deepest = max(deepest, depth)
            left += [(inner, depth + 1) for inner in (one.values() if isinstance(one, dict) else one)]
    return deepest


def every_part(value: Any) -> Iterator[Part]:
    if isinstance(value, Part):
        yield value
        for name in type(value).model_fields:
            yield from every_part(getattr(value, name))
    elif isinstance(value, tuple):
        for one in value:
            yield from every_part(one)


def checked(data: Any) -> Artifact:
    """The artifact, or a ValueError that says what is wrong with it."""
    if depth_of(data) > MAX_DEPTH:
        raise ValueError("too many components one inside another")
    if len(json.dumps(data, ensure_ascii=False)) > MAX_CHARS:
        raise ValueError(f"too long: at most {MAX_CHARS:,} characters")
    try:
        made = ARTIFACT.validate_python(data)
    except ValidationError as e:
        wrong = e.errors(include_url=False, include_input=False, include_context=False)
        told = [f"{'.'.join(map(str, one['loc']))}: {one['msg']}" for one in wrong[:ERRORS_TOLD]]
        raise ValueError("\n".join(told)) from None
    parts = list(every_part(made.content))
    if sum(isinstance(p, Branch) for p in parts) > MAX_NODES:
        raise ValueError(f"at most {MAX_NODES} items in the trees")
    if sum(hasattr(p, "type") for p in parts) > MAX_PARTS:
        raise ValueError(f"at most {MAX_PARTS} components")
    return made


def parsed(text: str) -> Any:
    try:
        return json.loads(text)
    except RecursionError:
        raise ValueError("too many components one inside another") from None


@lru_cache(maxsize=READ_CACHE)
def read(text: str) -> Artifact:
    """An artifact as a message keeps it. The file of a conversation can be changed by hand: it is checked again."""
    return checked(parsed(text))


def show_tool(bridge: Bridge) -> Tool:
    async def show_artifact(name: str, title: str, content: list[dict[str, Any]]) -> str:
        data = {"name": name, "title": title, "content": content}
        try:
            made = checked(data)
        except (TypeError, ValueError) as e:
            raise ModelRetry(f"not shown:\n{e}") from None
        bridge.note(Drawn(bridge.run, made.name, made.title, json.dumps(data, ensure_ascii=False)))
        return f"{made.name} is on the screen and on the whiteboard. Do not repeat in words what it shows."

    return Tool(show_artifact, name=SHOW, description=ABOUT, max_retries=3)
