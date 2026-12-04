"""The annotation ratchet: functions not fully annotated, by module (`tools/ci/quality/annotation_ratchet.py`)."""
from __future__ import annotations

import json
from collections.abc import Iterator

from tools.ci.quality.annotation_ratchet import BASELINE, counts, scan
from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.minimum_set import RepoPath
from tools.ci.root import REPO

#: The floor as its file holds it.
Floor = dict[str, dict[str, int]]
#: The floor's key for the count that may only fall.
UNANNOTATED = "unannotated"


class AnnotationCount(Count[Floor]):
    """The annotation ratchet's floor."""
    name = CountName.ANNOTATIONS
    record = RepoPath(BASELINE.relative_to(REPO).as_posix())
    numbers = (Number.UNANNOTATED,)

    def made(self) -> Floor:
        """Scan this checkout's tree into its floor."""
        return counts(scan())

    def parsed(self, text: str) -> Floor:
        """Parse the floor.

        Args:
            text: Its text.

        Returns:
            The floor.
        """
        floor: Floor = json.loads(text)
        return floor

    def tallies(self, record: Floor) -> Iterator[Tally]:
        """Read the unannotated functions, by module.

        Args:
            record: The floor.

        Returns:
            The one tally.
        """
        files = [(RepoPath(path), float(held[UNANNOTATED])) for path, held in record.items() if held[UNANNOTATED]]
        yield Tally.of_files(Number.UNANNOTATED, files)
