"""WHAT A METRIC SAYS OF ITSELF: the antipattern it measures, the published work it is drawn from, which way is
better, how to drive it down, and how the number falls with no gain.

Every metric of the package declares these five, as data, so a person or a coding assistant reading a number that
rose can read, beside it, what the number is evidence of and what to do about it. A metric names an antipattern
only as its own source names it (`NAMED_BY`), and has None where its source names none; one drawn from no
published work says so in its `source`, in plain words (`NO_SOURCE`). The works are named once, here, and each was
checked against a published copy or the publisher's listing before it was written.
"""
from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from pydantic import Field, model_validator

from regression_linter.floors import Frozen

#: A metric's `source` when no published work is known to name what it measures.
NO_SOURCE = "No published source is known for this measure; it is held on its own reasoning."
#: The published works metrics are drawn from.
REFACTORING = ('Fowler and Beck, in Fowler, "Refactoring: Improving the Design of Existing Code", 2nd edition '
               "(2018), the catalogue of smells")
DESIGN_STRUCTURE = ('MacCormack, Rusnak and Baldwin, "Exploring the Structure of Complex Software Designs: An '
                    'Empirical Study of Open Source and Proprietary Code", Management Science (2006)')
LARGE_SCALE_CPP = ('Lakos, "Large-Scale C++ Software Design" (1996): the normalised cumulative component '
                   "dependency")
DESIGN_QUALITY_METRICS = ('Martin, "OO Design Quality Metrics: An Analysis of Dependencies" (1994): afferent and '
                          "efferent coupling")
CLEAN_ARCHITECTURE = ('Martin, "Clean Architecture" (2017), chapter 14, "Component Coupling": the Acyclic '
                      "Dependencies Principle")
RIPPLE_EFFECT_ANALYSIS = ('Yau, Collofello and MacGregor, "Ripple Effect Analysis of Software Maintenance", '
                          "COMPSAC (1978)")
ENTERPRISE_PATTERNS = ('Fowler, with Rice, Foemmel, Hieatt, Mee and Stafford, "Patterns of Enterprise Application '
                       'Architecture" (2002): the pattern Repository')
PRAGMATIC_PROGRAMMER = ('Thomas and Hunt, "The Pragmatic Programmer", 20th Anniversary Edition (2019; first '
                        'published 1999), Topic 9, "DRY—The Evils of Duplication": every piece of a system\'s '
                        "knowledge has one authoritative, unambiguous representation, database schemas included")


class Better(StrEnum):
    """Which way a number is better."""
    LOWER = "lower"
    NEITHER = "neither"  # context for the others: shown when it moves, never judged


class Antipattern(StrEnum):
    """Each antipattern a metric measures, by its name in the literature. A member arrives with the first metric
    that names it."""
    SHOTGUN_SURGERY = "shotgun surgery"        # REFACTORING
    REPEATED_SWITCHES = "repeated switches"    # REFACTORING; "switch statements" in its first edition
    DEPENDENCY_CYCLE = "dependency cycle"      # CLEAN_ARCHITECTURE, what its principle forbids
    RIPPLE_EFFECT = "ripple effect"            # RIPPLE_EFFECT_ANALYSIS
    DATA_CLUMPS = "data clumps"                # REFACTORING
    DUPLICATION = "duplication"                # PRAGMATIC_PROGRAMMER, its topic "DRY—The Evils of Duplication"


#: The work that names each antipattern. A metric that names an antipattern cites that work as its source; a metric
#: drawn from another work names none, however close the two are.
NAMED_BY: Mapping[Antipattern, str] = MappingProxyType({
    Antipattern.SHOTGUN_SURGERY: REFACTORING,
    Antipattern.REPEATED_SWITCHES: REFACTORING,
    Antipattern.DEPENDENCY_CYCLE: CLEAN_ARCHITECTURE,
    Antipattern.RIPPLE_EFFECT: RIPPLE_EFFECT_ANALYSIS,
    Antipattern.DATA_CLUMPS: REFACTORING,
    Antipattern.DUPLICATION: PRAGMATIC_PROGRAMMER,
})


class MisnamedMetric(ValueError):
    """A metric names an antipattern its source does not name."""


class Metric(Frozen):
    """What one metric says of itself."""
    #: The antipattern it measures, as its source names it; None when its source names none.
    antipattern: Antipattern | None
    #: The published work it is drawn from, or `NO_SOURCE`.
    source: str = Field(min_length=1)
    better: Better
    #: How to drive it down.
    advice: str = Field(min_length=1)
    #: How the number falls with no gain: what is no fix.
    not_a_fix: str = Field(min_length=1)

    @model_validator(mode="after")
    def named_by_its_source(self) -> Metric:
        """Refuse an antipattern its source does not name (`NAMED_BY`).

        Returns:
            The metric.

        Raises:
            MisnamedMetric: When the antipattern is named by another work than the source.
        """
        if self.antipattern is not None and NAMED_BY[self.antipattern] != self.source:
            raise MisnamedMetric(f"{self.antipattern} is named by {NAMED_BY[self.antipattern]!r}, not by the "
                                 f"metric's source {self.source!r}")
        return self


#: What a number says of itself when it is context for the others: shown when it moves, never judged.
NOT_JUDGED = Metric(
    antipattern=None, source=NO_SOURCE, better=Better.NEITHER,
    advice="Read it beside the numbers it gives a scale to; it is not driven down.",
    not_a_fix="None: a number that is never judged has no fix to fake.")
