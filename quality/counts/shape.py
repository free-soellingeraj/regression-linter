"""The rules each manifest file still breaks (`tools/ci/quality/minimum_shape.py`)."""
from __future__ import annotations

from collections.abc import Iterator

from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.minimum_set import Manifest, RepoPath
from tools.ci.quality.minimum_shape import NOT_YET_SHAPED, NotYetShaped, Shape
from tools.ci.root import REPO


class ShapeCount(Count[NotYetShaped]):
    """The list of files not yet shaped."""
    name = CountName.SHAPE
    record = RepoPath(NOT_YET_SHAPED.relative_to(REPO).as_posix())
    numbers = (Number.NOT_SHAPED,)

    def made(self) -> NotYetShaped:
        """Scan this checkout's manifest files into the list."""
        shape = Shape.of_manifest(Manifest.load())
        return NotYetShaped.of(shape.rules())

    def parsed(self, text: str) -> NotYetShaped:
        """Parse the list.

        Args:
            text: Its text.

        Returns:
            The list.
        """
        return NotYetShaped.model_validate_json(text)

    def tallies(self, record: NotYetShaped) -> Iterator[Tally]:
        """Read the rules each file breaks.

        Args:
            record: The list.

        Returns:
            The one tally.
        """
        files = [(path, float(len(rules))) for path, rules in record.root.items()]
        yield Tally.of_files(Number.NOT_SHAPED, files)
