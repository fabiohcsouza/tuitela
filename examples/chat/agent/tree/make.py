"""Making a worktree with what was not committed in the project, and removing it when nothing would be lost."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import shutil
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from ..reads import ALLOW, ReadRules
from ..repo import changed_files, is_gone, new_files, run_git
from ..request import Request
from ..resume import write_json
from .place import Tree, TreeKept, TreeMade, record_path, tree_of, trees_dir

MAX_COPY = 200_000_000  # bytes of uncommitted files: more than this is not source code
BLOCK = 1 << 20  # bytes read at a time
# what a tool makes again by itself: losing it loses nothing
CACHES = frozenset(("__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".pydantic-ai-harness",
                    ".venv", "node_modules"))


def _copied(source: Path) -> bool:
    """Whether it can be: not a repository inside this one, nor a socket."""
    return source.is_symlink() or source.is_file()


def _opened(source: Path) -> bool:
    """A folder of files, and not a repository inside this one."""
    return source.is_dir() and not source.is_symlink() and not (source / ".git").exists()


def _inside(top: Path, name: str) -> Path:
    """Its place in the worktree. Raises OSError when a link on the way leads out."""
    path = top / name
    if not path.parent.resolve().is_relative_to(top):
        raise OSError(f"{name} would be written outside the worktree")
    return path


def _remove(top: Path, name: str) -> None:
    path = _inside(top, name)
    if path.is_symlink() or path.is_file():
        path.unlink()
    for folder in path.parents:
        if folder == top or folder.is_symlink() or not folder.is_dir() or any(folder.iterdir()):
            return
        folder.rmdir()


def _bring(project: Path, top: Path, gone: list[str], there: list[str]) -> None:
    for name in (*gone, *there):  # all the old ones first: a file can be where a folder was, or a link
        _remove(top, name)
    for name in there:
        path = _inside(top, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project / name, path, follow_symlinks=False)


def _content(path: Path) -> Iterator[bytes]:
    if path.is_symlink():
        yield os.fsencode(path.readlink())
    elif path.is_file():
        with path.open("rb") as file:
            yield from iter(partial(file.read, BLOCK), b"")


def _state(top: Path) -> str:
    """The commit, the branch, what is staged and every file that is not in the commit, in one number."""
    found = hashlib.sha256(run_git(top, "rev-parse", "HEAD", "--symbolic-full-name", "HEAD").encode())
    staged = run_git(top, "diff", "--cached", "--raw", "--no-abbrev", "--no-renames", "--no-ext-diff", "-z", "HEAD")
    found.update(staged.encode(errors="surrogateescape"))
    new, seen = new_files(top), new_files(top, "--exclude-standard")
    # a cache is one only where git ignores it: some projects keep their node_modules
    made_again = {name for name in new - seen if not CACHES.isdisjoint(Path(name).parts)}
    for name in sorted(changed_files(top) | new - made_again):
        path = top / name
        runs = path.lstat().st_mode & 0o111 if os.path.lexists(path) else ""
        found.update(f"\0{name}\0{runs}\0".encode(errors="surrogateescape"))
        for part in _content(path):
            found.update(part)
    return found.hexdigest()


def _named(project: Path, session: str) -> tuple[Path, str]:
    """(folder, branch) that nothing has or had."""
    taken = run_git(project, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
    base = f"{project.name}-{session}"
    n = 1
    while True:
        end = f"-{n}" if n > 1 else ""
        root, branch = trees_dir() / f"{base}{end}", f"chat-{session}{end}"
        if not (root.exists() or record_path(root).exists() or branch in taken):
            return root, branch
        n += 1


def make(project: Path, session: str) -> Tree:
    """Raises OSError with why it could not."""
    trees_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    root, branch = _named(project, session)
    rules = ReadRules(project)
    names = sorted(changed_files(project) | new_files(project, "--exclude-standard"))
    # a folder where a file or a link was: what is in it comes under its own names
    gone = [name for name in names if is_gone(project, name) or _opened(project / name)]
    there = [name for name in sorted(set(names) - set(gone))
             if _copied(project / name) and rules.verdict(name).verdict == ALLOW]
    if sum((project / name).lstat().st_size for name in there) > MAX_COPY:
        raise OSError(f"the uncommitted files have more than {MAX_COPY // 1_000_000} MB")
    left = tuple(sorted(set(names) - {*gone, *there}))
    try:
        run_git(project, "worktree", "add", "--quiet", "-b", branch, str(root), "HEAD")
        _bring(project, root, gone, there)
        tree = Tree(root, project, branch, left, _state(root))
        shown = [name.encode(errors="replace").decode() for name in left]
        if not write_json(record_path(root), {"project": str(project), "branch": branch, "left": shown,
                                              "was": tree.was}):
            raise OSError("the folder of the chat cannot be written")
    except OSError:
        with contextlib.suppress(OSError):
            _take_away(project, root, branch, "-d")  # git refuses it for a branch with work, made by someone else
        raise
    return tree


def _take_away(project: Path, root: Path, branch: str, how: str) -> None:
    if root.exists():
        run_git(project, "worktree", "remove", "--force", str(root))
    run_git(project, "branch", "--quiet", how, branch)


def _leave(root: Path, quiet: bool) -> TreeKept | None:
    tree = tree_of(root)
    if tree is None or not root.is_dir():
        return None
    with contextlib.suppress(OSError):  # when it cannot be told, it stays
        if quiet and _state(root) == tree.was:
            _take_away(tree.project, root, tree.branch, "-D")
    return TreeKept(root, tree.branch) if root.is_dir() else None


def leave(root: Path, *, quiet: bool = True) -> Callable[[], TreeKept | None]:
    """Cmd: the chat closed. Its worktree goes away when it is as it was made; not `quiet`, something still runs
    there, and it stays."""
    return partial(_leave, root, quiet)


def in_tree(req: Request, ask: Callable[[Request], Callable[[], AsyncIterator[Any]]]):
    """Cmd: the turn, in a worktree of its own. Without one it goes on in the project, and the person learns why."""

    async def stream() -> AsyncIterator[Any]:
        try:
            tree = await asyncio.to_thread(make, req.root, req.session)
        except OSError as e:
            there = req
            yield TreeMade(req.run, req.root, problem=str(e))
        else:
            there = replace(req, root=tree.root, moved=True)
            yield TreeMade(req.run, tree.root, tree.branch, tree.left)
        async with contextlib.aclosing(ask(there)()) as messages:
            async for msg in messages:
                yield msg

    return stream
