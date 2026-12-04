"""EVERY COUNT, ONE INTERFACE: its name, its record and numbers, and how its tree and its record are read.

A repository that uses the package names its counts and their numbers as two closed sets of its own, and wraps each
tool in a `Count`. The models here are generic over those two sets: a reading made by another version of a tool may
hold a number this version has no member for, and it is kept as `Unnamed` rather than refused, while a count the
repository does not name is refused.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from enum import StrEnum
from typing import Annotated, ClassVar, Generic, TypeVar, assert_never, final

from pydantic import Field

from regression_linter.config import RepoPath
from regression_linter.floors import Frozen
from regression_linter.settings import COUNTS

#: A count's record, in its tool's own type.
Record = TypeVar("Record")
#: The using repository's closed set of counts.
Names = TypeVar("Names", bound=StrEnum)
#: The using repository's closed set of numbers.
Numbers = TypeVar("Numbers", bound=StrEnum)


class Tally(Frozen, Generic[Numbers]):
    """One number over a tree: in all, and by file where the count reads files."""
    number: Numbers
    total: float
    files: dict[RepoPath, float] | None = None

    @classmethod
    def of_files(cls, number: Numbers, files: Iterable[tuple[RepoPath, float]]) -> Tally[Numbers]:
        """Make a number read file by file.

        Args:
            number: The number.
            files: Each file and how much it holds.

        Returns:
            The tally, its total their sum.
        """
        held = dict(files)
        total = sum(held.values())
        return cls(number=number, total=total, files=held)

    @classmethod
    def of_paths(cls, number: Numbers, paths: Sequence[RepoPath]) -> Tally[Numbers]:
        """Make a number that counts things, from the file of each.

        Args:
            number: The number.
            paths: Each thing's file.

        Returns:
            The tally.
        """
        files = [(path, float(count)) for path, count in Counter(paths).items()]
        return cls.of_files(number, files)

    def within(self, paths: frozenset[RepoPath]) -> float | None:
        """Sum the number over some files.

        Args:
            paths: The files.

        Returns:
            The sum; None when the count reads no files.
        """
        if self.files is None:
            return None
        held = [self.files.get(path, 0.0) for path in paths]
        return sum(held)


class Unnamed(Frozen):
    """A number another version of a count's tool reports and this one has no name for, as that tool wrote it."""
    #: Its words: text from the other version, since this version's set of numbers has no member for them.
    number: str
    total: float


class Reading(Frozen, Generic[Names, Numbers]):
    """One count's numbers over one tree. Read from another version of the tool, it may hold numbers this one cannot
    name: a number is a `Tally` when this version names it, else `Unnamed`."""
    count: Names
    tallies: tuple[Annotated[Tally[Numbers] | Unnamed, Field(union_mode="left_to_right")], ...]

    def of(self, number: Numbers) -> Tally[Numbers] | None:
        """Find one number.

        Args:
            number: The number.

        Returns:
            Its tally; None when the reading does not hold it, read by a version of the tool that does not count it.
        """
        found = [tally for tally in self.named if tally.number is number]
        return found[0] if found else None

    @property
    def named(self) -> tuple[Tally[Numbers], ...]:
        """The numbers this version names."""
        return self.split()[0]

    @property
    def unnamed(self) -> tuple[Unnamed, ...]:
        """The numbers only the version that read the tree names."""
        return self.split()[1]

    def split(self) -> tuple[tuple[Tally[Numbers], ...], tuple[Unnamed, ...]]:
        """Part the numbers this version names from those it does not.

        Returns:
            Each kind, in the reading's order.
        """
        named: list[Tally[Numbers]] = []
        unnamed: list[Unnamed] = []
        for tally in self.tallies:
            match tally:
                case Tally():
                    named.append(tally)
                case Unnamed():
                    unnamed.append(tally)
                case _:
                    assert_never(tally)
        return tuple(named), tuple(unnamed)


class Moved(Frozen, Generic[Numbers]):
    """One number before and after a change, in all and in the files it touched."""
    number: Numbers
    before: float
    after: float
    touched_before: float | None
    touched_after: float | None
    #: Whether the number is neither better nor worse when it moves: context, never judged.
    neutral: bool = False

    @property
    def moved(self) -> bool:
        """Whether the change moved it."""
        return self.before != self.after or self.touched_before != self.touched_after

    @property
    def worse(self) -> bool:
        """Whether it rose and is better lower."""
        return self.after > self.before and not self.neutral


class Count(ABC, Generic[Record]):
    """One count: its name, record and numbers; how its tree and its record are read."""
    #: A member of the using repository's set of counts.
    name: ClassVar[StrEnum]
    record: ClassVar[RepoPath]
    #: Members of its set of numbers, in the order they are shown.
    numbers: ClassVar[tuple[StrEnum, ...]]
    #: The numbers neither better nor worse when they move; the rest are better lower.
    neutral: ClassVar[frozenset[StrEnum]] = frozenset()
    #: Whether a branch carries what the count reads.
    carried_by_a_branch: ClassVar[bool] = COUNTS.count_carried_by_a_branch

    @abstractmethod
    def made(self) -> Record:
        """Make the record this checkout's tree makes.

        Returns:
            The record.
        """

    @abstractmethod
    def parsed(self, text: str) -> Record:
        """Parse a record.

        Args:
            text: Its file's text.

        Returns:
            The record.
        """

    @abstractmethod
    def tallies(self, record: Record) -> Iterator[Tally[StrEnum]]:
        """Read each number from a record.

        Args:
            record: The record.

        Returns:
            One tally for each of `numbers`.
        """

    @final
    def read(self) -> Reading[StrEnum, StrEnum]:
        """Read this checkout's tree.

        Returns:
            The reading.
        """
        return self.reading(self.made())

    @final
    def held(self, text: str) -> Reading[StrEnum, StrEnum]:
        """Read a record's text.

        Args:
            text: Its file's text.

        Returns:
            The reading.
        """
        record = self.parsed(text)
        return self.reading(record)

    @final
    def reading(self, record: Record) -> Reading[StrEnum, StrEnum]:
        """Turn a record into a reading.

        Args:
            record: The record.

        Returns:
            The reading, in the order of `numbers`.
        """
        found = {tally.number: tally for tally in self.tallies(record)}
        ordered = [found[number] for number in self.numbers]
        return Reading(count=self.name, tallies=tuple(ordered))

    @final
    def differ(self, before: Reading[StrEnum, StrEnum], after: Reading[StrEnum, StrEnum],
               touched: frozenset[RepoPath]) -> Iterator[Moved[StrEnum]]:
        """Compare two readings, number by number.

        Args:
            before: Before a change.
            after: After it.
            touched: The files it touched.

        Returns:
            Each number both readings hold, moved or not, neutral where the count says so; a number one of them does
            not hold is not compared.
        """
        for number in self.numbers:
            was, now = before.of(number), after.of(number)
            if was is None or now is None:
                continue
            yield Moved(number=number, before=was.total, after=now.total, touched_before=was.within(touched),
                        touched_after=now.within(touched), neutral=number in self.neutral)
