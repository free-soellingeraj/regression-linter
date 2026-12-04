"""THE PIN: the one commit of this package that a repository using it measures with.

A repository installs the package from a commit, named by a requirements file of one line
(`regression_linter @ git+<address>@<40 hex characters>`), and refuses to measure with any other: a count made by
another commit's code is another count. `Pin.enforce` compares that line with what pip recorded when it installed
the package (`direct_url.json`, PEP 610), and raises `StaleEngine` naming both commits and the command that installs
the pinned one.
"""
from __future__ import annotations

import importlib.metadata
import pathlib
import re

from pydantic import BaseModel

#: A commit's full name.
COMMIT = re.compile(r"[0-9a-f]{40}")
#: What a requirements file's comment starts with.
COMMENT = "#"
#: The file pip writes beside a distribution it installed, saying where from (PEP 610).
DIRECT_URL = "direct_url.json"
#: This distribution's name: its top-level package's.
DISTRIBUTION = __name__.partition(".")[0]


class StaleEngine(Exception):
    """The installed package is not the commit its pin file names."""


class VcsInfo(BaseModel, frozen=True):
    """What pip records of an install from version control; its other fields are ignored."""
    commit_id: str


class DirectUrl(BaseModel, frozen=True):
    """Where pip installed a distribution from; its other fields are ignored."""
    url: str
    vcs_info: VcsInfo | None = None


class Pin:
    """The pinned commit, the installed one, and the check that they are one."""

    @staticmethod
    def pinned(pin_file: pathlib.Path) -> str:
        """Read the commit a pin file names.

        Args:
            pin_file: A requirements file of one requirement line; blank lines and comments are left out.

        Returns:
            The 40 hex characters after the line's last `@`.

        Raises:
            ValueError: When the file has not exactly one requirement line, or that line names no commit.
        """
        lines = [line.strip() for line in pin_file.read_text(encoding="utf-8").splitlines()]
        required = [line for line in lines if line and not line.startswith(COMMENT)]
        if len(required) != 1:
            raise ValueError(f"{pin_file}: {len(required)} requirement lines, where a pin is one")
        commit = required[0].rpartition("@")[2]
        if COMMIT.fullmatch(commit) is None:
            raise ValueError(f"{pin_file}: {required[0]!r} names no commit after its last @")
        return commit

    @staticmethod
    def commit_of(direct_url: str | None) -> str | None:
        """Read the commit pip installed a distribution from.

        Args:
            direct_url: The text of the distribution's `direct_url.json`; None when it has none.

        Returns:
            The commit; None when there is no such file, or the install was not from a commit (a folder, an archive).
        """
        if direct_url is None:
            return None
        record = DirectUrl.model_validate_json(direct_url)
        return None if record.vcs_info is None else record.vcs_info.commit_id

    @classmethod
    def installed(cls) -> str | None:
        """Read the commit this package was installed from.

        Returns:
            The commit; None when it was installed from a folder or an archive.

        Raises:
            importlib.metadata.PackageNotFoundError: When the package is not installed at all.
        """
        recorded = importlib.metadata.distribution(DISTRIBUTION).read_text(DIRECT_URL)
        return cls.commit_of(recorded)

    @classmethod
    def enforce(cls, pin_file: pathlib.Path) -> None:
        """Refuse to go on with any package but the pinned commit.

        Args:
            pin_file: The requirements file that pins the package.

        Raises:
            StaleEngine: When the installed package is not the pinned commit, naming both and the command that
                installs the pinned one. That command forces the install: pip keeps an installed distribution
                whose version is the one asked for, whatever commit it came from.
        """
        pinned = cls.pinned(pin_file)
        installed = cls.installed()
        if installed != pinned:
            raise StaleEngine(f"the pin names {pinned}, and the installed package is {installed or 'from no commit'}; "
                              f"install the pinned one: pip install --force-reinstall --no-deps -r {pin_file}")
