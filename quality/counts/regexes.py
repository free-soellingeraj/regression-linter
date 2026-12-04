"""Regexes, and those that judge meaning, by module (`tools/ci/quality/regex_ratchet.py`)."""
from __future__ import annotations

import json
from collections.abc import Iterator

from pydantic import TypeAdapter

from tools.ci.quality.counts import Count, CountName, Number, Tally
from tools.ci.quality.minimum_set import RepoPath
from tools.ci.quality.regex_ratchet import BASELINE, Baseline, load_baseline, regenerate, scan
from tools.ci.root import REPO

#: The baseline's parts: the meaning floor by module, and each site by its key (`regex_ratchet.key_of`).
FLOOR, SITES = "floor", "sites"
#: What ends a site key's module.
KEY_PARTS = "::"
#: Each part's shape, read at the boundary.
BY_MODULE: TypeAdapter[dict[RepoPath, int]] = TypeAdapter(dict[RepoPath, int])
SITE_KEYS: TypeAdapter[dict[str, dict[str, str]]] = TypeAdapter(dict[str, dict[str, str]])


class RegexCount(Count[Baseline]):
    """The regex ratchet's baseline."""
    name = CountName.REGEXES
    record = RepoPath(BASELINE.relative_to(REPO).as_posix())
    numbers = (Number.MEANING_REGEXES, Number.REGEX_SITES)

    def made(self) -> Baseline:
        """Scan this checkout's tree into its baseline, each site classified as the baseline has it."""
        return regenerate(scan(), load_baseline())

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
        """Read the meaning regexes and all regexes, by module.

        Args:
            record: The baseline.

        Returns:
            The two tallies.
        """
        meaning = BY_MODULE.validate_python(record[FLOOR])
        modules = [RepoPath(key.partition(KEY_PARTS)[0]) for key in SITE_KEYS.validate_python(record[SITES])]
        yield Tally.of_files(Number.MEANING_REGEXES, meaning.items())
        yield Tally.of_paths(Number.REGEX_SITES, modules)
