"""THE CONFIGURATION: what a repository that uses the package hands it, as models the package declares.

The package reads nothing of a repository from a module constant: the repository binds these models once, in a
settings module of its own, and hands each tool the group it reads.
"""
from __future__ import annotations

import pathlib
from typing import NewType

from regression_linter.floors import Frozen

#: A file's path from the repo root, with `/` between parts.
RepoPath = NewType("RepoPath", str)


class Rename(Frozen):
    """One rename of a repository's history: what a path began with, and what it begins with since."""
    was: str
    now: str


class Repository(Frozen):
    """The repository that uses the package: where it is, the branch its work is cut from and merged into, what it
    has renamed, and where its pull requests are."""
    root: pathlib.Path
    #: The branch a change is measured from when no base is given.
    base: str
    #: Oldest first.
    renames: tuple[Rename, ...] = ()
    #: The repository's `owner/name` on GitHub; None: no pull request is written to.
    github: str | None = None
