"""The structure ratchet's measures, by file (`tools/ci/quality/structure_ratchet.py`)."""
from __future__ import annotations

from collections.abc import Iterator, Mapping

from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.minimum_set import RepoPath
from tools.ci.quality.structure_ratchet import BASELINE, Floor, Measure, Ratchet
from tools.ci.root import REPO

#: Each measure's number, by its name: a measure with none fails here. Derived from the checkout's own `Measure`, so a
#: copy lent to an older commit reads the measures that commit had.
NUMBERS: Mapping[Measure, Number] = {measure: Number[measure.name] for measure in Measure}


class StructureCount(Count[Floor]):
    """The structure ratchet's floor."""
    name = CountName.STRUCTURE
    record = RepoPath(BASELINE.relative_to(REPO).as_posix())
    numbers = tuple(NUMBERS.values())

    def made(self) -> Floor:
        """Scan this checkout's tree into its floor."""
        return Ratchet.of_tree().counts

    def parsed(self, text: str) -> Floor:
        """Parse the floor.

        Args:
            text: Its text.

        Returns:
            The floor.
        """
        return Floor.model_validate_json(text)

    def tallies(self, record: Floor) -> Iterator[Tally]:
        """Read each measure, by module.

        Args:
            record: The floor.

        Returns:
            One tally per measure.
        """
        for measure, number in NUMBERS.items():
            files = [(RepoPath(path), float(held[measure])) for path, held in record.root.items() if measure in held]
            yield Tally.of_files(number, files)
