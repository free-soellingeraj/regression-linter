"""The modules that call `logging.getLogger` (`tools/ci/quality/stdlib_logger_ratchet.py`)."""
from __future__ import annotations

import json
from collections.abc import Iterator

from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.minimum_set import RepoPath
from tools.ci.quality.stdlib_logger_ratchet import BASELINE, scan
from tools.ci.root import REPO

#: The baseline as its file holds it.
Baseline = list[str]


class LoggerCount(Count[Baseline]):
    """The stdlib logger ratchet's baseline."""
    name = CountName.STDLIB_LOGGERS
    record = RepoPath(BASELINE.relative_to(REPO).as_posix())
    numbers = (Number.STDLIB_LOGGERS,)

    def made(self) -> Baseline:
        """Scan this checkout's tree into its baseline."""
        return scan()

    def parsed(self, text: str) -> Baseline:
        """Parse the baseline.

        Args:
            text: Its text.

        Returns:
            The baseline.
        """
        baseline: Baseline = json.loads(text)
        return baseline

    def tallies(self, record: Baseline) -> Iterator[Tally]:
        """Read the modules that call it.

        Args:
            record: The baseline.

        Returns:
            The one tally.
        """
        modules = [RepoPath(path) for path in record]
        yield Tally.of_paths(Number.STDLIB_LOGGERS, modules)
