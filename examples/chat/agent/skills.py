"""The skills: folders with a SKILL.md, which says how to do something, and the files it needs. The agent sees the
name and the description of each one that is on, and reads the rest when the task calls for it; or you call it, with
/name."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness.skills import Skills

from .library import (
    SKILL_FILE,
    SKILLS,
    Switch,
    described,
    fields_of,
    name_problem,
    names_on,
    own_text,
    path_of,
    shelf,
    switches,
    with_fields,
    write_own,
)

ARGUMENTS = "$ARGUMENTS"  # in a skill: what you wrote after its /name
MAX_LISTED = 200  # files of one skill shown and searched
ABOUT = ("The user keeps skills for you: load one with load_capability when its description fits the task, and follow "
         "it within the permissions you have. Its other files are read with read_skill_file.")
ABOUT_COMMANDS = "Commands find them in {shelf}/<skill>: never write there."
STARTER = "Say here, step by step, how to do it. It can name other files of its folder, to be read when needed."


@dataclass(frozen=True)
class Skill:
    name: str
    about: str
    yours: bool = True  # you can call it with /name
    theirs: bool = True  # the agents can load it


@dataclass(frozen=True)
class Listed:
    """A skill as the settings show it."""

    name: str
    skill: Skill | None  # None: its SKILL.md is not right
    switch: Switch
    error: str = ""


def parsed(name: str, text: str) -> Skill:
    """What a SKILL.md says of itself. Raises ValueError when it is not right."""
    fields, _ = fields_of(text)
    if problem := name_problem(name):
        raise ValueError(f"its name must have {problem}")
    if str(fields.get("name", name)) != name:
        raise ValueError(f"its `name` is {fields['name']}, and its folder {name}")
    return Skill(name, described(fields), fields.get("user-invocable") is not False,
                 fields.get("disable-model-invocation") is not True)


def read_skill(name: str) -> Skill:
    text = own_text(path_of(SKILLS, name))
    if text is None:
        raise ValueError(f"its folder has no {SKILL_FILE}")
    return parsed(name, text)


def every_skill() -> tuple[Listed, ...]:
    """On or off. Raises OSError or ValueError when the switches are not right."""
    known, found = switches(), []
    for name in names_on(SKILLS):
        switch = known.get(f"{SKILLS}/{name}", Switch())
        try:
            found.append(Listed(name, read_skill(name), switch))
        except (OSError, ValueError) as e:
            found.append(Listed(name, None, switch, str(e)))
    return tuple(found)


def skills_of(root: Path) -> tuple[Skill, ...]:
    """Those that are on in a project. One that is not right stops the turn, and says which."""
    found = [one for one in every_skill() if one.switch.on(root)]
    wrong = next((one for one in found if one.skill is None), None)
    if wrong:
        raise ValueError(f"the skill {wrong.name} does not load (f2, Skills, opens it): {wrong.error}")
    return tuple(one.skill for one in found if one.skill)


def commands_of(root: Path) -> tuple[Skill, ...]:
    """Those you can call with /name. The settings say what is wrong with the ones that do not load."""
    try:
        return tuple(one.skill for one in every_skill() if one.skill and one.skill.yours and one.switch.on(root))
    except (OSError, ValueError):
        return ()


def files_of(name: str) -> tuple[str, ...]:
    """The files of a skill, its SKILL.md first."""
    folder = shelf(SKILLS) / name
    found = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and not p.is_symlink())
    return tuple(sorted(found, key=SKILL_FILE.__ne__)[:MAX_LISTED])


def path_problem(path: str) -> str | None:
    """Why a name cannot be that of a file of a skill."""
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or path.endswith("/") or "\\" in path or not path.isprintable():
        return "a name such as references/style.md"
    return "no part of it can start with a dot" if any(part.startswith(".") for part in parts) else None


def add_file(name: str, path: str) -> Path:
    """A new empty file in a skill. Never replaces one."""
    if problem := path_problem(path):
        raise ValueError(problem)
    new = shelf(SKILLS) / name / path
    if own_text(new) is not None:
        raise FileExistsError(f"there is already {path} in {name}")
    write_own(new, "")
    return new


def called(name: str, arguments: str) -> str:
    """What the assistant gets when you call a skill."""
    body = fields_of(own_text(path_of(SKILLS, name)) or "")[1]
    asked = body.replace(ARGUMENTS, arguments)
    more = f"\n\nWhat the user wrote with it: {arguments}" if arguments and asked == body else ""
    others = ", ".join(files_of(name)[1:])
    files = f"\n\nIt also has, in {shelf(SKILLS) / name} or by read_skill_file once you load it: {others}"
    return f"The user calls the skill {name}. Follow it:\n\n{asked}{more}{files if others else ''}"


def starter(name: str, about: str) -> str:
    return with_fields({"name": name, "description": about}, STARTER)


@dataclass(frozen=True)
class Known:
    """The skills of a turn: what gives them to an agent, what it is told, and their folders."""

    ability: tuple[Skills, ...] = ()
    told: str = ""
    for_commands: str = ""  # the same, for an agent that runs commands
    folders: tuple[Path, ...] = ()


def skills_for(root: Path) -> Known:
    names = [s.name for s in skills_of(root)]
    if not names:
        return Known()
    top = shelf(SKILLS)
    ability: Skills = Skills([top], include=names, read_files=True, workspace=LocalWorkspaceBackend(top))
    return Known((ability,), ABOUT, f"{ABOUT} {ABOUT_COMMANDS.format(shelf=top)}", tuple(top / name for name in names))
