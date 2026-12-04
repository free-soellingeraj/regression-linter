"""EVERY COUNT, and their readings of this checkout's tree or of a commit's, checked out for the reading.

A commit is read by its own tools in a scratch `git worktree`; one from before this package gets a copy of it, which
moves no count (`tools/ci/tests/test_counts.py`).
"""
from __future__ import annotations

import contextlib
import pathlib
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator

from tools.ci.quality.counts import Count, CountName, Reading
from tools.ci.quality.counts.annotations import AnnotationCount
from tools.ci.quality.counts.coupling import CouplingCount
from tools.ci.quality.counts.dictionaries import DictionaryCount
from tools.ci.quality.counts.loggers import LoggerCount
from tools.ci.quality.counts.outside import OutsideCount
from tools.ci.quality.counts.regexes import RegexCount
from tools.ci.quality.counts.representations import RepresentationCount
from tools.ci.quality.counts.shape import ShapeCount
from tools.ci.quality.counts.structure import StructureCount
from tools.ci.quality.floor_record import Frozen
from tools.ci.readers.repo_tree import RepoTree
from tools.ci.root import REPO

COUNTS: tuple[Count, ...] = (StructureCount(), RepresentationCount(), CouplingCount(), ShapeCount(), AnnotationCount(),
                             DictionaryCount(), RegexCount(), LoggerCount(), OutsideCount())
PACKAGE = pathlib.Path(__file__).resolve().parent
MODULE = "tools.ci.quality.counts"
#: The checkout's folder in its scratch folder, and what a copy of the package leaves out.
CHECKED_OUT = "tree"
CACHE = "__pycache__"


class Unread(Exception):
    """A commit's tools could not read its tree."""


class Readings(Frozen):
    """Every count's reading of one tree."""
    readings: tuple[Reading, ...]

    @classmethod
    def here(cls) -> Readings:
        """Read this checkout's tree with every count."""
        found = [count.read() for count in COUNTS]
        return cls(readings=tuple(found))

    @classmethod
    def at(cls, tree: RepoTree, sha: str) -> Readings:
        """Read a commit's tree with its own tools.

        Args:
            tree: The repository.
            sha: The commit.

        Returns:
            The readings.
        """
        with Elsewhere.checked_out(tree, sha) as folder:
            Elsewhere.lend(folder)
            done = subprocess.run([sys.executable, "-m", MODULE], cwd=folder, capture_output=True, text=True,
                                  check=False)
        if done.returncode != 0:
            said = f"{sha[:12]}'s counts could not read its tree:\n{done.stderr}"
            raise Unread(said)
        return cls.model_validate_json(done.stdout)

    def of(self, name: CountName) -> Reading | None:
        """Find one count's reading.

        Args:
            name: The count.

        Returns:
            Its reading; None when the tree's tools lack it.
        """
        found = [reading for reading in self.readings if reading.count is name]
        return found[0] if found else None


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
    def lend(folder: pathlib.Path) -> None:
        """Copy this package into a checkout that has none.

        Args:
            folder: The checkout.
        """
        there = folder / PACKAGE.relative_to(REPO)
        if not there.exists():
            shutil.copytree(PACKAGE, there, ignore=shutil.ignore_patterns(CACHE))

    @staticmethod
    def git(tree: RepoTree, *args: str) -> None:
        """Run git on the repository; a failure raises.

        Args:
            tree: The repository.
            *args: The words after `git`.
        """
        subprocess.run(["git", "-C", str(tree.root), *args], capture_output=True, check=True)
