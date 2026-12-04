"""The coupling gate's numbers in all (`tools/ci/quality/coupling_metrics.py`)."""
from __future__ import annotations

from collections.abc import Iterator

from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.coupling_metrics import STORED, Coupling, EnumerationSites, Survey
from tools.ci.quality.minimum_set import RepoPath
from tools.ci.readers.repo_tree import RepoTree
from tools.ci.readers.source_graph import Checkout
from tools.ci.root import REPO

#: What adding a member to a closed set costs.
CLOSED_SETS = (Number.MUST_EDIT, Number.MOST_MUST_EDIT, Number.SILENT_CATCH_ALLS)


class CouplingCount(Count[Coupling]):
    """The coupling gate's stored numbers."""
    name = CountName.COUPLING
    record = RepoPath(STORED)
    numbers = (*CLOSED_SETS, Number.FILES_IN_CYCLES, Number.LARGEST_CYCLE_GROUP, Number.PACKAGE_CYCLE_CUTS,
               Number.IMPORTS_ACROSS, Number.STATEMENTS_OUTSIDE)

    def made(self) -> Coupling:
        """Measure this checkout's tree into its document."""
        survey = Survey(Checkout(RepoTree(REPO)))
        return survey.document()

    def parsed(self, text: str) -> Coupling:
        """Parse the document.

        Args:
            text: Its text.

        Returns:
            The document.
        """
        return Coupling.model_validate_json(text)

    def tallies(self, record: Coupling) -> Iterator[Tally]:
        """Read a closed set's costs, then the gated counts over every component.

        Args:
            record: The document.

        Returns:
            The eight tallies.
        """
        yield from CouplingCount.costs(record.enumeration_sites)
        components = record.components.values()
        in_cycles = [numbers.files_in_cycles for numbers in components]
        groups = [0, *(numbers.largest_cycle_group for numbers in components)]
        cuts = [numbers.package_cycle_cuts or 0 for numbers in components]
        across = [crossing.imports for crossing in record.boundaries.values()]
        statements = [tables.statement_pairs for tables in record.tables.values()]
        yield Tally(number=Number.FILES_IN_CYCLES, total=sum(in_cycles))
        yield Tally(number=Number.LARGEST_CYCLE_GROUP, total=max(groups))
        yield Tally(number=Number.PACKAGE_CYCLE_CUTS, total=sum(cuts))
        yield Tally(number=Number.IMPORTS_ACROSS, total=sum(across))
        yield Tally(number=Number.STATEMENTS_OUTSIDE, total=sum(statements))

    @staticmethod
    def costs(sets: EnumerationSites | None) -> Iterator[Tally]:
        """Read what adding a member to a closed set costs.

        Args:
            sets: The enumeration sites; None where there is no sets module.

        Returns:
            The three tallies, zero for None.
        """
        if sets is None:
            yield from (Tally(number=number, total=0.0) for number in CLOSED_SETS)
            return
        yield Tally(number=Number.MUST_EDIT, total=sets.mean_must_edit)
        yield Tally(number=Number.MOST_MUST_EDIT, total=sets.most_must_edit)
        yield Tally(number=Number.SILENT_CATCH_ALLS, total=sets.silent_catch_alls)
