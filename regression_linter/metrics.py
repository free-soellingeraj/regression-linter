"""WHAT A METRIC SAYS OF ITSELF: the antipattern it is evidence of (with the work that names it, `NAMED_BY`), the
published work the measure is drawn from, which way is better, how to drive it down, and how the number falls with
no gain.

Every metric of the package declares these five, as data, so a person or a coding assistant reading a number that
rose can read, beside it, what the number is evidence of and what to do about it. Two facts of a metric are
independent: its `antipattern` is what the number is evidence of, by the name a published work gives it (the work
that names each is `NAMED_BY`), and its `source` is the published work the measure itself is drawn from, which may be
another. A metric whose antipattern no published work is known to name has None for it; one drawn from no
published work says so in its `source`, in plain words (`NO_SOURCE`). The works are named once, here, and each was
checked against a published copy or the publisher's listing before it was written.
"""
from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from pydantic import Field

from regression_linter.quality.floor_record import Frozen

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
CLEAN_CODE = ('Martin, "Clean Code: A Handbook of Agile Software Craftsmanship" (2008), chapter 6, "Objects and Data '
              'Structures": a class that is half object and half data structure is a hybrid, to be avoided')
GO_STYLE = ('Google, "Go Style Decisions", "Constant names": a constant that has no role apart from its value need not '
            "be defined as a constant")
TYPING_BEST_PRACTICES = ('Python typing documentation, "Typing Best Practices": avoid union return types, since '
                         "they require isinstance() checks")
CONCERN_DIFFUSION = ("Sant'Anna, Garcia, Chavez, Lucena and von Staa, \"On the Reuse and Maintenance of "
                     'Aspect-Oriented Software: An Assessment Framework", SBES (2003): Concern Diffusion over '
                     "Components, the number of components that hold a concern")
REFACTORING_TO_PATTERNS = ('Kerievsky, "Refactoring to Patterns" (2004), chapter 4, "Code Smells": the smell '
                           "Solution Sprawl")
WEAKNESS_ENUMERATION = ('MITRE, "Common Weakness Enumeration", CWE-74, "Improper Neutralization of Special Elements '
                        'in Output Used by a Downstream Component", by its common name Injection: a command, a data '
                        "structure or a record built from externally-influenced input")
TAINTED_OBJECT_PROPAGATION = ('Livshits and Lam, "Finding Security Vulnerabilities in Java Applications with Static '
                              'Analysis", USENIX Security Symposium (2005): the tainted object propagation problem, '
                              "its sources, derivations and sinks")
PRIVATE_INFORMATION_EXPOSURE = ('MITRE, "Common Weakness Enumeration", CWE-359, "Exposure of Private Personal '
                                'Information to an Unauthorized Actor", by its alternate term Privacy violation: a '
                                "person's private information reached by an actor not authorized to have it, or "
                                "without the person's consent")
ATTACK_SURFACE_METRIC = ('Manadhata and Wing, "An Attack Surface Metric", Carnegie Mellon University technical '
                         "report CMU-CS-05-155 (2005): the methods through which data enters and leaves a system")
DECLARATION_USAGE_DISTANCE = ('Checkstyle, "VariableDeclarationUsageDistance": checks the distance between '
                              "declaration of variable and its first usage")
DECLARATIONS_BEFORE_EARLY_EXIT = ('eslint-plugin-unicorn, "no-declarations-before-early-exit": disallow '
                                  "declarations before conditional early exits when they are only used after the "
                                  "exit")
CODE_CLONES = ('Juergens, Deissenboeck, Hummel and Wagner, "Do Code Clones Matter?", ICSE (2009): inconsistent '
               "clones constitute a major source of faults")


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
    SOLUTION_SPRAWL = "solution sprawl"        # REFACTORING_TO_PATTERNS, one of its chapter's smells
    INJECTION = "injection"                    # WEAKNESS_ENUMERATION, the common name of its CWE-74
    PRIVACY_VIOLATION = "privacy violation"    # PRIVATE_INFORMATION_EXPOSURE, the alternate term of its CWE-359


#: The work that names each antipattern. It is independent of a metric's `source`, the work its measure is drawn
#: from: a metric may be evidence of an antipattern one work names and measure it as another work does.
NAMED_BY: Mapping[Antipattern, str] = MappingProxyType({
    Antipattern.SHOTGUN_SURGERY: REFACTORING,
    Antipattern.REPEATED_SWITCHES: REFACTORING,
    Antipattern.DEPENDENCY_CYCLE: CLEAN_ARCHITECTURE,
    Antipattern.RIPPLE_EFFECT: RIPPLE_EFFECT_ANALYSIS,
    Antipattern.DATA_CLUMPS: REFACTORING,
    Antipattern.DUPLICATION: PRAGMATIC_PROGRAMMER,
    Antipattern.SOLUTION_SPRAWL: REFACTORING_TO_PATTERNS,
    Antipattern.INJECTION: WEAKNESS_ENUMERATION,
    Antipattern.PRIVACY_VIOLATION: PRIVATE_INFORMATION_EXPOSURE,
})


class Metric(Frozen):
    """What one metric says of itself."""
    #: The antipattern the number is evidence of, by its published name (`NAMED_BY`); None when none is known.
    antipattern: Antipattern | None
    #: The published work the measure is drawn from, or `NO_SOURCE`.
    source: str = Field(min_length=1)
    better: Better
    #: How to drive it down.
    advice: str = Field(min_length=1)
    #: How the number falls with no gain: what is no fix.
    not_a_fix: str = Field(min_length=1)


#: What a number says of itself when it is context for the others: shown when it moves, never judged.
NOT_JUDGED = Metric(
    antipattern=None, source=NO_SOURCE, better=Better.NEITHER,
    advice="Read it beside the numbers it gives a scale to; it is not driven down.",
    not_a_fix="None: a number that is never judged has no fix to fake.")
