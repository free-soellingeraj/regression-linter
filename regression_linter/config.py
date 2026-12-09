"""THE CONFIGURATION: what a repository that uses the package hands it, as models the package declares.

The package reads nothing of a repository from a module constant: the repository binds these models once, in a
settings module of its own, and hands each tool the group it reads. A group whose fields are one tool's own models
is declared beside them, in that tool's module (the coupling gate's `Surveyed`), so that no module of the package
and this one import each other.
"""
from __future__ import annotations

import pathlib
from typing import NewType

from regression_linter.quality.floor_record import Frozen
from regression_linter.readers.languages import Language

#: A file's path from the repo root, with `/` between parts.
RepoPath = NewType("RepoPath", str)


class Allowance(Frozen):
    """One file a rule allows, and why."""
    path: str
    reason: str


class Area(Frozen):
    """One area of a repository, as the reading of a change names it: its name, and the folders that hold it."""
    name: str
    folders: tuple[str, ...]


class Changes(Frozen):
    """What the reading of one change is told of a repository: the files a generator writes (patterns); its
    areas, the first that holds a file being the file's; the folders under which a file's first two parts are its
    area; the folders where a Python file is a check whatever its name; and where its Python imports are found."""
    generated: tuple[str, ...] = ()
    areas: tuple[Area, ...] = ()
    roots: tuple[str, ...] = ()
    checks: tuple[str, ...] = ()
    import_roots: tuple[str, ...] = ()


class Alias(Frozen):
    """Another name a column's value travels under, and the file that shows it: both names are in it."""
    table: str
    column: str
    name: str
    shown_in: str


class Duplication(Frozen):
    """What the representation count is told of a repository: the other names its columns are known to travel
    under; the file a generator writes each table's model in (None: none is generated); and the folders of its
    tests' helpers, whose declarations are a test's."""
    aliases: tuple[Alias, ...] = ()
    row_models: str | None = None
    harness: tuple[str, ...] = ()


class TestFolders(Frozen):
    """Where one language's tests are: a file of the language under one of these folders that the language calls a
    test."""
    language: Language
    folders: tuple[str, ...]

    def holds_test(self, path: str) -> bool:
        """Whether a file is one of these tests.

        Args:
            path: The file, from the repository's root.

        Returns:
            True when it is under one of the folders and is a test of the language.
        """
        return path.startswith(self.folders) and self.language.is_test(path)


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
