"""`change_base.py` finds where a change started, and `RepoTree.since` what it changed, in a
throwaway repository: a base branch, a branch cut from it, a merge, and a working tree with every
kind of change.
"""
from __future__ import annotations

import pathlib
import subprocess

import pytest

from regression_linter.readers.change_base import ChangeBase
from regression_linter.readers.repo_tree import Change, ChangeKind, RepoTree

SETUP = ("-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
         "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=base")


class Repo:
    def __init__(self, root: pathlib.Path) -> None:
        self.root = root

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", *SETUP, "-C", str(self.root), *args], capture_output=True, text=True,
                              check=True)
        return done.stdout.strip()

    def commit(self, message: str, **files: str) -> str:
        for name, text in files.items():
            (self.root / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: pathlib.Path) -> tuple[Repo, dict[str, str]]:
    git = Repo(tmp_path)
    git.git("init", "-q")
    shas = {"one": git.commit("one", keep="k\n", gone="g\n", old="o " * 40 + "\n")}
    shas["two"] = git.commit("two", keep="k2\n")
    git.git("checkout", "-q", "-b", "lane")
    shas["lane"] = git.commit("lane", lane="l\n")
    return git, shas


def test_since_names_every_kind_of_change(repo: tuple[Repo, dict[str, str]]) -> None:
    git, shas = repo
    (git.root / "keep").write_text("changed\n", encoding="utf-8")
    (git.root / "gone").unlink()
    git.git("mv", "old", "new")
    (git.root / "staged").write_text("s\n", encoding="utf-8")
    git.git("add", "staged")
    (git.root / "untracked").write_text("u\n", encoding="utf-8")
    found = set(RepoTree(git.root).since(shas["two"]))
    assert found == {Change(ChangeKind.MODIFIED, "keep"), Change(ChangeKind.DELETED, "gone"),
                     Change(ChangeKind.RENAMED, "new", "old"), Change(ChangeKind.ADDED, "staged"),
                     Change(ChangeKind.ADDED, "untracked"), Change(ChangeKind.ADDED, "lane")}


def test_a_lane_starts_at_its_fork_point(repo: tuple[Repo, dict[str, str]]) -> None:
    git, shas = repo
    git.git("checkout", "-q", "base")
    git.commit("three", more="m\n")
    git.git("checkout", "-q", "lane")
    base = ChangeBase(RepoTree(git.root), ref="base")
    assert base.fork_point() == shas["two"]
    assert base.of_commit("HEAD") == shas["two"]


def test_a_merge_starts_at_its_first_parent_and_the_base_s_tip_at_its_parent(
        repo: tuple[Repo, dict[str, str]]) -> None:
    git, shas = repo
    git.git("checkout", "-q", "base")
    base = ChangeBase(RepoTree(git.root), ref="base")
    assert base.of_commit("HEAD") == shas["one"]
    git.git("merge", "-q", "--no-ff", "-m", "merge", "lane")
    assert base.of_commit("HEAD") == shas["two"]
