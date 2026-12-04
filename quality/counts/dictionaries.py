"""Parameters typed as a dictionary, by kind and module (`tools/ci/quality/dictionary_arguments.py`)."""
from __future__ import annotations

from collections.abc import Iterator, Mapping

from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.dictionary_arguments import RECORD, Census, Kind, Record
from tools.ci.quality.minimum_set import RepoPath

#: Each kind's number; `tools/ci/tests/test_counts.py` holds it to `Kind`.
NUMBERS: Mapping[Kind, Number] = {Kind.NO_SHAPE: Number.NO_SHAPE, Kind.BY_TEXT: Number.BY_TEXT,
                                  Kind.BY_KEY: Number.BY_KEY}


class DictionaryCount(Count[Record]):
    """The dictionary arguments' record."""
    name = CountName.DICTIONARY_ARGUMENTS
    record = RepoPath(RECORD)
    numbers = tuple(NUMBERS.values())

    def made(self) -> Record:
        """Read this checkout's tree into its record."""
        taken = Census.of_tree().taken()
        return Record.of(taken)

    def parsed(self, text: str) -> Record:
        """Parse the record.

        Args:
            text: Its text.

        Returns:
            The record.
        """
        return Record.model_validate_json(text)

    def tallies(self, record: Record) -> Iterator[Tally]:
        """Read each kind, by module.

        Args:
            record: The record.

        Returns:
            One tally per kind.
        """
        for kind, number in NUMBERS.items():
            files = [(RepoPath(path), float(record.held(path, kind))) for path in record.modules
                     if record.held(path, kind)]
            yield Tally.of_files(number, files)
