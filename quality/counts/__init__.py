"""EVERY COUNT, ONE INTERFACE: its name, its record and numbers, and how its tree and its record are read.

A count wraps its tool in a module of this package; `registry.py` lists them; `tools/ci/tests/test_counts.py` holds
each to `Count`.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from enum import StrEnum
from typing import Annotated, ClassVar, Generic, TypeVar, assert_never, final

from pydantic import Field

from tools.ci.quality.floor_record import Frozen
from tools.ci.quality.minimum_set import RepoPath

#: A count's record, in its tool's own type.
Record = TypeVar("Record")


class CountName(StrEnum):
    """Each count."""
    STRUCTURE = "structure"
    REPRESENTATIONS = "representations"
    COUPLING = "coupling"
    SHAPE = "shape"
    ANNOTATIONS = "annotations"
    DICTIONARY_ARGUMENTS = "dictionary arguments"
    REGEXES = "regexes"
    STDLIB_LOGGERS = "stdlib loggers"
    OUTSIDE = "outside the manifest"


class Number(StrEnum):
    """Every number a count reads, in the order the profile shows them."""
    LONG_FUNCTIONS = "functions over 25 lines"
    CALCULATIONS_IN_CALLS = "calculations inside a call"
    STRING_FORMATS = "places text is filled with a value"
    CONSTANTS_OUTSIDE_SETTINGS = "constants outside the settings file"
    REPEATED_CONSTANTS = "fixed values declared in more than one place"
    TEXT_KEYED_DICTIONARIES = "dictionaries keyed by text"
    TEXT_KEY_READS = "values read by a text key"
    DUPLICATED_LINES = "duplicated lines"
    FREE_FUNCTION_LINES = "lines in functions outside a class"
    COPIES = "copies of a table's columns"
    SAME_FIELDS = "declarations with the same fields as another"
    MUST_EDIT = "edits a new member of a closed set needs, on average"
    MOST_MUST_EDIT = "edits a new member of one closed set needs, at most"
    SILENT_CATCH_ALLS = "silent catch-alls"
    FILES_IN_CYCLES = "files in a dependency cycle"
    LARGEST_CYCLE_GROUP = "largest cycle group"
    PACKAGE_CYCLE_CUTS = "cuts between packages"
    IMPORTS_ACROSS = "imports across a component's boundary"
    STATEMENTS_OUTSIDE = "statements on a table outside its repositories"
    NOT_SHAPED = "shape rules a manifest file still breaks"
    DATACLASSES = "dataclasses"
    LOOSE_MODELS = "models outside the domains file"
    FOREIGN_RAISES = "raises of an error not in errors.py"
    LATE_IMPORTS = "imports below the top"
    IMPORT_FORM = "imports of another form"
    UNANNOTATED = "functions not fully annotated"
    NO_SHAPE = "dictionary arguments with no shape"
    BY_TEXT = "dictionary arguments keyed by text"
    BY_KEY = "dictionary arguments keyed by an id or a set"
    MEANING_REGEXES = "regexes that judge meaning"
    REGEX_SITES = "regexes"
    STDLIB_LOGGERS = "modules that call logging.getLogger"
    OUTSIDE = "source files outside the manifest"
    DECLARATIONS = "hand-written declarations"
    HOPS = "mapping sites that copy a column"
    UNDOCUMENTED_ARGUMENTS = "functions whose docstring leaves an argument out"


#: The numbers neither better nor worse when they move; the rest are better lower.
MEASURES: frozenset[Number] = frozenset({Number.BY_TEXT, Number.BY_KEY, Number.REGEX_SITES, Number.DECLARATIONS,
                                         Number.HOPS})


class Tally(Frozen):
    """One number over a tree: in all, and by file where the count reads files."""
    number: Number
    total: float
    files: dict[RepoPath, float] | None = None

    @classmethod
    def of_files(cls, number: Number, files: Iterable[tuple[RepoPath, float]]) -> Tally:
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
    def of_paths(cls, number: Number, paths: Sequence[RepoPath]) -> Tally:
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
    #: Its words: text from the other version, since this version's `Number` has no member for them.
    number: str
    total: float


class Reading(Frozen):
    """One count's numbers over one tree. Read from another version of the tool, it may hold numbers this one cannot
    name: a number is a `Tally` when this version names it, else `Unnamed`."""
    count: CountName
    tallies: tuple[Annotated[Tally | Unnamed, Field(union_mode="left_to_right")], ...]

    def of(self, number: Number) -> Tally | None:
        """Find one number.

        Args:
            number: The number.

        Returns:
            Its tally; None when the reading does not hold it, read by a version of the tool that does not count it.
        """
        found = [tally for tally in self.named if tally.number is number]
        return found[0] if found else None

    @property
    def named(self) -> tuple[Tally, ...]:
        """The numbers this version names."""
        return self.split()[0]

    @property
    def unnamed(self) -> tuple[Unnamed, ...]:
        """The numbers only the version that read the tree names."""
        return self.split()[1]

    def split(self) -> tuple[tuple[Tally, ...], tuple[Unnamed, ...]]:
        """Part the numbers this version names from those it does not.

        Returns:
            Each kind, in the reading's order.
        """
        named: list[Tally] = []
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


class Moved(Frozen):
    """One number before and after a change, in all and in the files it touched."""
    number: Number
    before: float
    after: float
    touched_before: float | None
    touched_after: float | None

    @property
    def moved(self) -> bool:
        """Whether the change moved it."""
        return self.before != self.after or self.touched_before != self.touched_after

    @property
    def worse(self) -> bool:
        """Whether it rose and is better lower."""
        return self.after > self.before and self.number not in MEASURES


class Count(ABC, Generic[Record]):
    """One count: its name, record and numbers; how its tree and its record are read."""
    name: ClassVar[CountName]
    record: ClassVar[RepoPath]
    numbers: ClassVar[tuple[Number, ...]]
    #: Whether a branch carries what the count reads; a branch carries no manifest.
    carried_by_a_branch: ClassVar[bool] = True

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
    def tallies(self, record: Record) -> Iterator[Tally]:
        """Read each number from a record.

        Args:
            record: The record.

        Returns:
            One tally for each of `numbers`.
        """

    @final
    def read(self) -> Reading:
        """Read this checkout's tree.

        Returns:
            The reading.
        """
        return self.reading(self.made())

    @final
    def held(self, text: str) -> Reading:
        """Read a record's text.

        Args:
            text: Its file's text.

        Returns:
            The reading.
        """
        record = self.parsed(text)
        return self.reading(record)

    @final
    def reading(self, record: Record) -> Reading:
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
    def differ(self, before: Reading, after: Reading, touched: frozenset[RepoPath]) -> Iterator[Moved]:
        """Compare two readings, number by number.

        Args:
            before: Before a change.
            after: After it.
            touched: The files it touched.

        Returns:
            Each number both readings hold, moved or not; a number one of them does not hold is not compared.
        """
        for number in self.numbers:
            was, now = before.of(number), after.of(number)
            if was is None or now is None:
                continue
            yield Moved(number=number, before=was.total, after=now.total, touched_before=was.within(touched),
                        touched_after=now.within(touched))
