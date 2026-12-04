"""WHAT A METRIC SAYS OF ITSELF: the antipattern it measures, the published work it is drawn from, which way is
better, how to drive it down, and how the number falls with no gain.

Every metric of the package declares these five, as data, so a person or a coding assistant reading a number that
rose can read, beside it, what the number is evidence of and what to do about it. A metric whose antipattern no
published work is known to name says so in its `source`, in plain words (`NO_SOURCE`), and its `antipattern` is
None until one is found and checked.
"""
from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from regression_linter.floors import Frozen

#: A metric's `source` when no published work is known to name what it measures.
NO_SOURCE = "No published source is known for this measure; it is held on its own reasoning."


class Better(StrEnum):
    """Which way a number is better."""
    LOWER = "lower"
    NEITHER = "neither"  # context for the others: shown when it moves, never judged


class Antipattern(StrEnum):
    """Each antipattern a metric measures, by its name in the literature. A member arrives with the first metric
    that names it."""


class Metric(Frozen):
    """What one metric says of itself."""
    #: The antipattern it measures; None when no published work is known to name it.
    antipattern: Antipattern | None
    #: The published work it is drawn from, or `NO_SOURCE`.
    source: str = Field(min_length=1)
    better: Better
    #: How to drive it down.
    advice: str = Field(min_length=1)
    #: How the number falls with no gain: what is no fix.
    not_a_fix: str = Field(min_length=1)
