# Work log

One entry per work session, newest first. What each release changed for users is in the
[changelog](../CHANGELOG.md).

## 2026-12-27 (theme 0.0.4)

- Did: `zensical-folio` 0.0.4 from PyPI, in place of the git source: a page after a group in the menu has its gap
  again, the syntax colours and the previous/next links. `pip-audit` reads it now.
- Checked: `task docs-build`, `tests/docs`, `task lint` and `task sec`.

## 2026-12-27

- Did: a documentation site (`zensical.toml`, `docs/build.py`, pages for install, tutorials, guides and components,
  `.github/workflows/docs.yml`). Its pictures are drawn from the code and its argument tables from the signatures.
- Did: the pictures the pages use are in `assets/images/`. The same files stay in `docs/images/`, which the READMEs
  use: a re-recorded GIF goes to both until the READMEs move.
- Checked: `task docs-build`, `task test`, `lint`, `type` and `sec`; `tests/docs` on Python 3.10 to 3.15.

## 2026-12-23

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
