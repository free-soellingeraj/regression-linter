"""Copies of a table's columns, declarations with the same fields, declarations and hops
(`tools/ci/quality/representation_count.py`)."""
from __future__ import annotations

from collections.abc import Iterator

from tools.ci.quality.change_spread import NamedToday
from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.minimum_set import RepoPath
from tools.ci.quality.representation_count import RECORD, Census, Record
from tools.ci.readers.repo_tree import RepoTree
from tools.ci.root import REPO

#: What ends a declaration's file in the record's `<file>:<name>`.
ENTRY_PARTS = ":"


class RepresentationCount(Count[Record]):
    """The representation count's record."""
    name = CountName.REPRESENTATIONS
    record = RepoPath(RECORD)
    numbers = (Number.COPIES, Number.SAME_FIELDS, Number.DECLARATIONS, Number.HOPS)

    def made(self) -> Record:
        """Read this checkout's tree into its record."""
        census = Census(NamedToday(RepoTree(REPO), None))
        return Record.of(census)

    def parsed(self, text: str) -> Record:
        """Parse the record.

        Args:
            text: Its text.

        Returns:
            The record.
        """
        return Record.model_validate_json(text)

    def tallies(self, record: Record) -> Iterator[Tally]:
        """Read the copies and same fields by file, the declarations and hops in all.

        Args:
            record: The record.

        Returns:
            The four tallies.
        """
        copies = [RepresentationCount.file(entry) for entries in record.tables.values() for entry in entries]
        same = [RepresentationCount.file(entry) for entries in record.same for entry in entries]
        declarations = sum(record.declarations.values())
        hops = sum(record.hops.values())
        yield Tally.of_paths(Number.COPIES, copies)
        yield Tally.of_paths(Number.SAME_FIELDS, same)
        yield Tally(number=Number.DECLARATIONS, total=declarations)
        yield Tally(number=Number.HOPS, total=hops)

    @staticmethod
    def file(entry: str) -> RepoPath:
        """Find a declaration's file.

        Args:
            entry: `<file>:<name>`.

        Returns:
            The file.
        """
        return RepoPath(entry.rpartition(ENTRY_PARTS)[0])
