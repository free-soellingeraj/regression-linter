"""A RECORD THAT MAY ONLY FALL: what every count that keeps one shares.

A count reads something in a tree, keeps the number in a file of the repository that uses it, and holds the tree to
it: a rise is red and is never written, a fall is red until it is written again. What every such count does alike
is here, once:

  * how a tree stands against its record (`Finding`, `Standing`);
  * a record as its file holds it (`Kept`);
  * what a command line does with a record (`Floor`): print what was counted (`--report`), make the record where
    there is none (`--init`), write it again unless a count would rise (`--write`), and hold the tree to it (no
    flag).

What each counts, and what a rise is, stays its own. So does the line that writes its file (`Kept.dump`): the
repository that uses a count writes its own records, so a check there can find every writer in its own source, and
this module writes none.
"""
from __future__ import annotations

import argparse
import json
import pathlib
from abc import ABC, abstractmethod
from collections.abc import Iterable
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict


class Finding(StrEnum):
    """How one thing counted stands against its record."""
    ROSE = "rose"        # more than the record holds: red, and --write refuses it
    FELL = "fell"        # fewer: red until the record is written again
    MOVED = "moved"      # as many, but others: red until the record is written again
    GONE = "gone"        # the record names what the tree no longer has: red until written again
    COUNTED = "counted"  # a measure moved: red until written again, never a rise


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Keeping(Frozen):
    """How the repository that uses a count keeps its record: the record's path from its root, the command that
    writes it again, what to do in place of raising the count, and what is said on a fall (with `{command}`)."""
    record: str
    lock_in: str
    instead: str
    fallen: str


class Written(Frozen):
    """One file the caller is asked to write: its path from the repository's root, and its text."""
    path: str
    text: str


class Answer(Frozen):
    """What a command line answered: its exit code, what it said, and the files its caller is to write."""
    code: int
    said: str
    writes: tuple[Written, ...] = ()

    def shown(self) -> int:
        """Print what was said.

        Returns:
            The exit code.
        """
        print(self.said)
        return self.code


class Kept(Frozen, ABC):
    """A record as its file holds it: JSON, its keys in order, so two writings of one tree are one text."""

    @classmethod
    def load(cls, path: pathlib.Path) -> Self:
        """Read a record from its file.

        Args:
            path: The record's file.

        Returns:
            The record the file holds.
        """
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def text(self) -> str:
        """The record as its file's text."""
        return json.dumps(self.model_dump(mode="json"), indent=1, sort_keys=True) + "\n"

    @abstractmethod
    def dump(self, path: pathlib.Path) -> None:
        """Write `text()` to the record's file: each tool's own line (the module's header says why).

        Args:
            path: The record's file.
        """


class Standing(Frozen):
    """Each thing that does not stand as its record says, with what to say of it."""
    findings: tuple[tuple[Finding, str], ...]

    @property
    def ok(self) -> bool:
        return not self.findings

    @property
    def rises(self) -> bool:
        return any(finding is Finding.ROSE for finding, _ in self.findings)

    def said(self) -> str:
        return "\n".join(line for _, line in self.findings)


class Floor:
    """What a command line does with one record: `path` its file, `name` how it is named to a person, and
    `instead` what to do in place of raising it."""

    def __init__(self, path: pathlib.Path, name: str, instead: str) -> None:
        """Name the record a command line works on.

        Args:
            path: The record's file.
            name: How the record is named to a person, in what is printed.
            instead: What to do in place of raising a count, printed where a rise is refused.
        """
        self.path = path
        self.name = name
        self.instead = instead

    @staticmethod
    def parser(description: str, report: str) -> argparse.ArgumentParser:
        """Make the command line every such tool takes: the three flags, one at a time.

        Args:
            description: The tool's own first line, shown by `--help`.
            report: What `--report` prints, in the tool's words.

        Returns:
            The parser, for the tool to add its own arguments to.
        """
        ap = argparse.ArgumentParser(description=description)
        mode = ap.add_mutually_exclusive_group()
        mode.add_argument("--write", action="store_true", help="write the record again; refuses a rise")
        mode.add_argument("--init", action="store_true", help="write the record when there is none")
        mode.add_argument("--report", action="store_true", help=report)
        return ap

    def standing(self) -> bool:
        """Whether there is a record to stand against yet."""
        return self.path.exists()

    def answer(self, *, report: bool, init: bool, write: bool, lines: Iterable[str], now: Kept,
               standing: Standing | None) -> int:
        """Answer the command line, by its flag.

        Args:
            report: Whether `--report` was given: `lines` are printed and nothing is judged.
            init: Whether `--init` was given: the record is made where there is none.
            write: Whether `--write` was given: the record is written again unless a count would rise.
            lines: What `--report` prints.
            now: The record the tree makes.
            standing: How the tree stands against the record, or None where there is no record yet.

        Returns:
            The exit code: 0 when the tree is as recorded, or what was asked was done.
        """
        if report:
            print(*lines, sep="\n")
            return 0
        if init:
            return self.begin(now)
        if standing is None:
            print(f"{self.name} is absent; --init writes it")
            return 1
        return self.hold(now, standing, write=write)

    def begin(self, now: Kept) -> int:
        """Make the record where there is none (`--init`), and refuse where there is one.

        Args:
            now: The record the tree makes.

        Returns:
            The exit code: 0 when it was written.
        """
        if self.path.exists():
            print(f"{self.name} exists; --write, which refuses a rise, writes it again")
            return 1
        now.dump(self.path)
        print(f"wrote {self.name}")
        return 0

    def hold(self, now: Kept, standing: Standing, *, write: bool) -> int:
        """Hold the tree to the record, and write it again where asked unless a count would rise.

        Args:
            now: The record the tree makes.
            standing: How the tree stands against the record.
            write: Whether to write the record again (`--write`).

        Returns:
            The exit code: 0 when the tree is as recorded, or the record was written.
        """
        if write and standing.rises:
            print(f"REFUSED: writing would raise a count. {self.instead}\n{standing.said()}")
            return 1
        if write:
            now.dump(self.path)
            print(standing.said() or f"{self.name} already matches the tree")
            return 0
        print(standing.said() or f"{self.name} matches the tree")
        return 0 if standing.ok else 1
