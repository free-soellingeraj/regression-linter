"""The source files the manifest does not name, by top folder (`tools/ci/quality/minimum_set.py`)."""
from __future__ import annotations

from collections.abc import Iterator

from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.minimum_set import OUTSIDE_BASELINE, Manifest, Outside, RepoPath, Tree
from tools.ci.root import REPO


class OutsideCount(Count[Outside]):
    """The outside count's floor; a branch carries no manifest, so a change's own files are outside it."""
    name = CountName.OUTSIDE
    record = RepoPath(OUTSIDE_BASELINE.relative_to(REPO).as_posix())
    numbers = (Number.OUTSIDE,)
    carried_by_a_branch = False

    def made(self) -> Outside:
        """Count this checkout's tree into its floor."""
        return Outside.of(Tree.of(), Manifest.load())

    def parsed(self, text: str) -> Outside:
        """Parse the floor.

        Args:
            text: Its text.

        Returns:
            The floor.
        """
        return Outside.model_validate_json(text)

    def tallies(self, record: Outside) -> Iterator[Tally]:
        """Read the files outside the manifest, in all.

        Args:
            record: The floor.

        Returns:
            The one tally.
        """
        yield Tally(number=Number.OUTSIDE, total=record.total)
