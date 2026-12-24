import pytest

from chat.agent.config import git_branch


@pytest.mark.parametrize("pointer", ["absolute", "relative"])
def test_a_worktree_shows_its_branch(tmp_path, pointer):
    kept = tmp_path / "main" / ".git" / "worktrees" / "side"
    kept.mkdir(parents=True)
    (kept / "HEAD").write_text("ref: refs/heads/feat/side\n", encoding="utf-8")
    side = tmp_path / "side"
    side.mkdir()
    where = str(kept) if pointer == "absolute" else "../main/.git/worktrees/side"
    (side / ".git").write_text(f"gitdir: {where}\n", encoding="utf-8")
    assert git_branch(side) == "feat/side"


def test_a_folder_outside_a_repository_has_none(tmp_path):
    assert git_branch(tmp_path) == ""
    (tmp_path / ".git").write_text("gitdir: nowhere\n", encoding="utf-8")
    assert git_branch(tmp_path) == ""
