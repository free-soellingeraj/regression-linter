"""EVERY COUNT, and their readings of this checkout's tree or of a commit's, checked out for the reading.

A repository names its counts once, as a `Counts`: the counts, its two closed sets (of counts and of numbers), and
the module that prints every count's reading of the tree it runs in (`python -m <module>` prints `here()` as JSON). A
commit is read by its own tools in a scratch `git worktree`: what that commit's tools print is parsed by this
version's sets, a number this version has no member for kept as `Unnamed`, and a commit whose tools cannot read
its tree is `Unread`.
"""
from __future__ import annotations

import contextlib
import pathlib
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Sequence
from enum import StrEnum
from typing import Generic

from regression_linter.counts import Count, Moved, Names, Numbers, Reading
from regression_linter.floors import Frozen
from regression_linter.readers.repo_tree import RepoTree

#: The checkout's folder in its scratch folder.
CHECKED_OUT = "tree"


class Unread(Exception):
    """A commit's tools could not read its tree."""


class Readings(Frozen, Generic[Names, Numbers]):
    """Every count's reading of one tree."""
    readings: tuple[Reading[Names, Numbers], ...]

    def of(self, name: Names) -> Reading[Names, Numbers] | None:
        """Find one count's reading.

        Args:
            name: The count.

        Returns:
            Its reading; None when the tree's tools lack it.
        """
        found = [reading for reading in self.readings if reading.count is name]
        return found[0] if found else None


class Counts:
    """A repository's counts: each one, its sets of counts and of numbers, and the module that prints them."""

    def __init__(self, counts: Sequence[Count], names: type[StrEnum], numbers: type[StrEnum], module: str) -> None:
        """Name a repository's counts.

        Args:
            counts: Each count.
            names: The repository's closed set of counts.
            numbers: Its closed set of numbers, in the order a profile shows them.
            module: The module whose `python -m` prints every count's reading of the tree it runs in.
        """
        self.counts, self.names, self.numbers, self.module = tuple(counts), names, numbers, module

    @property
    def readings(self) -> type[Readings]:
        """The readings' model over the repository's two sets, which parses another version's readings."""
        return Readings[self.names, self.numbers]

    @property
    def profiled(self) -> tuple[Count, ...]:
        """The counts a profile compares: those whose input a branch carries."""
        return tuple(count for count in self.counts if count.carried_by_a_branch)

    def ranked(self, moved: Moved[StrEnum]) -> int:
        """Place a number a change moved as a profile shows it.

        Args:
            moved: The number.

        Returns:
            Its place in the repository's set of numbers.
        """
        return list(self.numbers).index(moved.number)

    def here(self) -> Readings:
        """Read this checkout's tree with every count."""
        found = [count.read() for count in self.counts]
        return self.readings(readings=tuple(found))

    def at(self, tree: RepoTree, sha: str) -> Readings:
        """Read a commit's tree with its own tools.

        Args:
            tree: The repository.
            sha: The commit.

        Returns:
            The readings.

        Raises:
            Unread: When the commit's tools could not read its tree.
        """
        with Elsewhere.checked_out(tree, sha) as folder:
            done = subprocess.run([sys.executable, "-m", self.module], cwd=folder, capture_output=True, text=True,
                                  check=False)
        if done.returncode != 0:
            said = f"{sha[:12]}'s counts could not read its tree:\n{done.stderr}"
            raise Unread(said)
        return self.readings.model_validate_json(done.stdout)


class Elsewhere:
    """A commit's tree in a scratch folder, for as long as it is read."""

    @staticmethod
    @contextlib.contextmanager
    def checked_out(tree: RepoTree, sha: str) -> Iterator[pathlib.Path]:
        """Check a commit out in a scratch folder, removed after.

        Args:
            tree: The repository.
            sha: The commit.

        Returns:
            The folder.
        """
        with tempfile.TemporaryDirectory(prefix="counts-") as scratch:
            folder = pathlib.Path(scratch) / CHECKED_OUT
            Elsewhere.git(tree, "worktree", "add", "--detach", str(folder), sha)
            try:
                yield folder
            finally:
                Elsewhere.git(tree, "worktree", "remove", "--force", str(folder))

    @staticmethod
    def git(tree: RepoTree, *args: str) -> None:
        """Run git on the repository; a failure raises.

        Args:
            tree: The repository.
            *args: The words after `git`.
        """
        subprocess.run(["git", "-C", str(tree.root), *args], capture_output=True, check=True)
