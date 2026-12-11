"""THE COUPLING GATE: how coupled each component's files are, measured from the code and stored in
the repository, and a change compared with the commit it started from.

A change is measured by what it does to how far a change to one file reaches: a change that widens
that reach is penalised, one that narrows it is rewarded, and the numbers are kept in a file of the
repository that the gate watches.

THE NUMBERS. Each component of `Surveyed.components` (a name, a language, the folders its files are
in, where its imports are found, what is left out) is read into a graph of which file depends on
which by `source_graph.py`, and `Numbers` are measured from it: propagation cost (MacCormack,
Rusnak and Baldwin, 2006), the same total against a balanced tree (Lakos, 1996), the widest
fan-in, fan-out and reach, the cycle groups, for Python the cycles between sibling packages, and
for Swift the uses its reader left out rather than guess (`--base` prints them every run).
`Surveyed.boundaries` count the imports from one component into another. The record holds them, in
the shape its schema declares; both are written from the models below (`Coupling`), and handed
back to the caller, which writes them. Every number is a pure function of the files (no date, no
commit, nothing from history, fixed rounding, fixed order), so the record's diff in a change is that
change's effect.

THE GATE. `--base` measures the commit a change started from and the working tree, both with this
program, and compares them number by number. Each number's `Rule` is on its field below and
nowhere else: which way is better, and whether a worse value fails the change or is only
reported. A change fails when reach among the files present on both sides grows past its
tolerance (`SharedReach`), or when a gated count rises: files in a cycle, the largest cycle group,
the cuts between packages, an import across a boundary. Everything else is reported, propagation
cost included: it is an average over the files there are, so a change that only deletes leaf
files raises it with no dependency added. On 30 merges that was the false alarm, and reach over
the files on both sides has none: adding or deleting a file moves nothing; only a new path between
files that were already there does. A gated number that falls is said, with by how much. A
failure names its cause: the dependencies the change added, those inside a cycle group first, and
the files that joined a new or grown cycle group.

    --write          the record and its schema, handed back to be written
    --check          stale: exit 1
    --base [REF]     the gate
    --sites [NAME]   the edit sites

`--base` with no REF compares with where HEAD's change started (`ChangeBase.of_commit`). A
component whose folders hold no file at a commit is skipped there, and the run says so; one whose
folders hold files of which its reader reads none is an error, never a zero. The working tree is
the files git tracks, as they are on the disk; a commit's are read through `RepoTree`.

EDIT SITES. The numbers above catch coupling that grows; they cannot say how many files one change
must touch, which is shotgun surgery. `EditSites` counts that for the two things a change most often
reaches: each TABLE (a class with a `__tablename__` in an application's models module,
`Surveyed.applications`) and each CLOSED SET (a `StrEnum` in an application's sets module), and
every file, in any component, that names it. Python
names one through what its imports bind (a `Name` or an `Attribute`, never a string or a comment),
followed through re-exports; Swift through a type it names, which is the set when it is an alias of
the generated `Components.Schemas.<Set>` or an enum of `String` raw values of the set's own name
whose values are all the set's; TypeScript through what it imports, followed through re-exports to
the declaration, or declares, of the set's name whose string literals are all the set's, besides the
two that openapi-typescript's type of the set writes to say where it is (`components['schemas']
['<Set>']`, `TYPESCRIPT.generated_sets`). A
declaration of the same name holding anything else is another thing that happens to share the name,
and names nothing. A set or table's own module, tests, migrations and what a generator writes
(`Surveyed.generated`) are never sites. `Coupling.tables` and `Coupling.closed_sets` store a
handful of numbers; `--sites` prints the tables and sets with the most sites, each with its files.

WHAT A FILE DOES WITH A TABLE. A file that names a table's class may build a statement on it, make a
row of it, hold the class as data, or name it as a type, and only the first is a query outside the
repository: a repository hands back the table's own typed rows, so an annotation on one is correct
code. `TableUses` files each use under one `UseKind` from where
it stands in the syntax tree and, for a call's argument, what the file imports the callee from; its
docstring says how each kind is recognised and what it cannot see. `TableSites` stores the pairs
outside the repositories by their strongest kind, and `--sites [NAME]` prints each file's kinds.

THE EDIT-SITE GATE. A statement on a table is built in its application's repositories. A change
fails when the (table, file) pairs outside them that build a statement rise, counted over the tables
present on both sides (`SharedTables`). A table the change adds is told apart by its absence at the
base, and its sites, wherever they are, are its first and are only reported: a new table's wiring
cannot be told from a first statement outside the repository by its name, so neither fails. Every
other edit-site number is reported: a row made, a class held as data, an annotation. `--base` names
each statement pair the change added and removed, and each site, with what its file does with the
table. Counting every pair instead would fail nothing worth failing: an annotation is no query.

ENUMERATION SITES. A file that names a closed set is wider than what adding a member costs: one that
raises one refusal names `Refusal` and is not edited when a refusal is added. `Enumerations` counts
the places that list a set's members (`ListingKind`: a branch, a table, a ladder, a hand-written
declaration), in production and in tests apart, and which of them must be edited when a member is
added (every member named, no silent catch-all) and which should be looked at (`Cost`). Its docstring
says how each kind is recognised and attributed, and what it cannot see. `EnumerationSites` stores
what it comes to, and `--sites` prints the sets that cost the most. The files of `Surveyed.unopened`
are not opened past their import lines.

THE CATCH-ALL GATE. A site's catch-all (`default`,
`case _`, a last `else`) is read from what its arm does (`source_graph.CatchAll`): one that raises is
loud and refuses a new member; any other is silent, and a new member falls into it with nothing said.
The production sites with a silent catch-all are counted (`EnumerationSites.silent_catch_alls`), over
every set, and a change that raises the count fails, new sets included, naming each silent catch-all
it added. Every other enumeration number is reported, never failed.

AS A PART OF THE REGRESSION DATA (`CouplingArea`). `rlint ROOT coupling`, or `python -m
regression_linter.quality.coupling_metrics [ROOT]`, prints the numbers of each component a repository names under
`[tool.regression-linter]`, read from the files the tree read; none when it names none. That entry point keeps no record
and compares nothing.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import functools
import json
import math
import pathlib
import sys
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, MutableMapping, Sequence
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field
from pydantic.fields import FieldInfo

from regression_linter.config import Allowance, Repository, TestFolders
from regression_linter.metrics import (CLEAN_ARCHITECTURE, DESIGN_QUALITY_METRICS, DESIGN_STRUCTURE,
                                       ENTERPRISE_PATTERNS, LARGE_SCALE_CPP, NO_SOURCE, NOT_JUDGED, REFACTORING,
                                       RIPPLE_EFFECT_ANALYSIS, Antipattern, Better, Metric)
from regression_linter.quality.area import Area, Measured, Tree
from regression_linter.quality.floor_record import Answer, Closed, Frozen, Keeping, Written
from regression_linter.quality.table import BadSettings, ComponentSetting
from regression_linter.readers.change_base import ChangeBase, NoBase
from regression_linter.readers.languages import Language
from regression_linter.readers.repo_tree import RepoTree
from regression_linter.readers.source_graph import (CatchAll, Checkout, Comments, Lexeme, Listing, ListingKind, Path,
                                                    Place, PythonReader, SwiftEnum, SwiftListings, SwiftReader, Token,
                                                    Tokens, TypeScriptListings, TypeScriptReader, Use)
from regression_linter.settings import COUPLING, PYTHON, SWIFT, TYPESCRIPT

#: The syntax trees of one tree's Python files, shared by every reader of them (`Survey.parsed`).
Parsed = MutableMapping[Path, ast.Module | None]
#: The tokens of one tree's Swift files and their lines, shared by every Swift reader of them
#: (`Survey.lexed`): the graph's readers and the edit sites' read the same files.
Lexed = MutableMapping[Path, tuple[list[Token], list[int]]]
#: The using repository's closed sets of names: its components, its boundaries, and its applications' tables.
ComponentNames = TypeVar("ComponentNames", bound=StrEnum)
BoundaryNames = TypeVar("BoundaryNames", bound=StrEnum)
TablesNames = TypeVar("TablesNames", bound=StrEnum)


class OnWorse(StrEnum):
    """What the gate does when a change makes a number worse."""
    FAIL = "fail"
    REPORT = "report"


class Verdict(StrEnum):
    """What one number a change moved means for the change."""
    FAILS = "FAILS"
    WITHIN_TOLERANCE = "worse, within its tolerance"
    WORSE = "worse, reported only"
    REWARDED = "better"  # a gated number fell
    BETTER = "better, reported only"
    MOVED = "moved"


class Rule(Frozen):
    """What the gate does with one number: which way is better, whether a worse value fails the
    change or is only reported, and the share of its base value it may grow by before it fails."""
    better: Better
    on_worse: OnWorse
    tolerance: float = 0.0

    def extra(self) -> dict[str, str | float]:
        """The rule as a number's field carries it, and so as the schema shows it."""
        return {"x-better": self.better.value, "x-on-worse": self.on_worse.value,
                "x-tolerance": self.tolerance}

    @classmethod
    def of(cls, field: FieldInfo) -> Rule | None:
        """The rule a field carries; None for a field that is no number (a component's language)."""
        match field.json_schema_extra:
            case {"x-better": better, "x-on-worse": on_worse, "x-tolerance": tolerance}:
                return cls.model_validate({"better": better, "on_worse": on_worse, "tolerance": tolerance})
        return None

    def judge(self, base: float, head: float) -> Verdict:
        """What moving from `base` to `head` means; the two differ."""
        match (self.better, self.on_worse, head > base):
            case (Better.NEITHER, _, _):
                return Verdict.MOVED
            case (Better.LOWER, OnWorse.FAIL, True):
                return Verdict.FAILS if head - base > self.tolerance * base else Verdict.WITHIN_TOLERANCE
            case (Better.LOWER, OnWorse.FAIL, False):
                return Verdict.REWARDED
            case (Better.LOWER, OnWorse.REPORT, True):
                return Verdict.WORSE
            case (Better.LOWER, OnWorse.REPORT, False):
                return Verdict.BETTER


#: THE POLICY. Each number's field below carries one of these; which numbers fail a change is a
#: one-line edit there.
FAILS = Rule(better=Better.LOWER, on_worse=OnWorse.FAIL)
REPORTED = Rule(better=Better.LOWER, on_worse=OnWorse.REPORT)
CONTEXT = Rule(better=Better.NEITHER, on_worse=OnWorse.REPORT)
#: Reach among the files on both sides may grow by 2% of the base's before a change fails. Over 30
#: merges of one repository it rose four times: by 0.1% and 0.8%, let through, and by 2.8% and 4.2%,
#: failed.
SHARED_REACH = Rule(better=Better.LOWER, on_worse=OnWorse.FAIL, tolerance=0.02)

#: WHAT EACH NUMBER SAYS OF ITSELF (`regression_linter.metrics`). Each model below holds one `Metric` for each
#: of its fields that carries a `Rule`, in `metrics`; these are the ones several fields share.
REACH = Metric(
    antipattern=Antipattern.RIPPLE_EFFECT, source=DESIGN_STRUCTURE, better=Better.LOWER,
    advice="Cut the dependencies that carry a change furthest: a file many others reach through should depend on "
           "little, and what it holds that only some of them need belongs in a file of its own.",
    not_a_fix="Adding files that depend on nothing, which lowers an average over the files without cutting a path.")
CYCLE = Metric(
    antipattern=Antipattern.DEPENDENCY_CYCLE, source=CLEAN_ARCHITECTURE, better=Better.LOWER,
    advice="Break the cycle: move what both sides need into a file neither depends on, or turn one dependency "
           "round so it points at a declaration instead of the code that uses it.",
    not_a_fix="Importing inside a function, or by a name built at run time, which hides the dependency from the "
              "reader and keeps the cycle.")
TABLE_SITES = Metric(
    antipattern=Antipattern.SHOTGUN_SURGERY, source=REFACTORING, better=Better.LOWER,
    advice="Read and write the table through its application's repositories, and hand its rows back typed, so a "
           "change to the table is a change in one place.",
    not_a_fix="Reaching the table through a name the reader does not follow (text, a class held in a variable), "
              "which hides the site and keeps the edit.")
STATEMENTS = Metric(
    antipattern=Antipattern.SHOTGUN_SURGERY, source=ENTERPRISE_PATTERNS, better=Better.LOWER,
    advice="Move each statement on the table into a method of its repository, and call that.",
    not_a_fix="Building the statement on a class held in a variable, or through a session the reader cannot "
              "type, which the reader files as data and which is still a query outside the repository.")
SET_SITES = Metric(
    antipattern=Antipattern.SHOTGUN_SURGERY, source=REFACTORING, better=Better.LOWER,
    advice="Give the files that name the set what they need through one function or one generated declaration, "
           "so adding a member is an edit in one place.",
    not_a_fix="Writing the members as bare text instead of the set, which removes the name the reader counts and "
              "keeps every edit.")
MUST_EDIT = Metric(
    antipattern=Antipattern.REPEATED_SWITCHES, source=REFACTORING, better=Better.LOWER,
    advice="Replace the branches, tables and ladders over the set's members with one place that maps each "
           "member: a method on a class per member, or one registry the type checker holds to the set.",
    not_a_fix="Adding a silent catch-all so a site no longer names every member: it moves to 'should look at', "
              "and a new member falls into it with nothing said.")
SHOULD_LOOK = Metric(
    antipattern=Antipattern.REPEATED_SWITCHES, source=REFACTORING, better=Better.LOWER,
    advice="Make each site name every member, with no silent catch-all, then collapse the sites into one place.",
    not_a_fix="Folding a site's branches into one default arm, which hides the members it once named.")


class SetsName(StrEnum):
    """The closed sets of every application, counted together, by the name the stored file gives them:
    the files that name them, and the places that list their members."""
    ALL = "closed_sets"
    ENUMERATIONS = "enumeration_sites"


class Cost(StrEnum):
    """What adding one member to a closed set asks of one of its enumeration sites (`SetSite.cost`)."""
    MUST = "must edit"       # it names every member and nothing takes the rest: the new one is missing until edited
    LOOK = "should look at"  # it names some, or a catch-all takes the rest: the new one may belong, and nothing says


class Numbers(Closed):
    """One component's numbers, each a pure function of its files."""
    language: Language
    files: int = Field(
        title="files", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Source files in the component. Context for the other numbers.")
    dependencies: int = Field(
        title="dependencies", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Direct dependencies between those files: one per ordered pair of files. Context.")
    propagation_cost: float = Field(
        title="propagation cost", ge=0, le=1, json_schema_extra=REPORTED.extra(),
        description="The share of the component an average file can reach by following dependencies, "
                    "itself included (MacCormack, Rusnak and Baldwin, 2006). Reported only: an average "
                    "over the files there are, it rises when leaf files are deleted with no dependency "
                    "added. Four decimals.")
    against_balanced_tree: float = Field(
        title="against a balanced tree", ge=0, json_schema_extra=REPORTED.extra(),
        description="Lakos's normalised cumulative component dependency (1996): the total of what every "
                    "file reaches, divided by the same total for a balanced binary tree of as many files. "
                    "1 is a tree; higher is more coupled, and components of different sizes compare. "
                    "Two decimals.")
    most_dependants: int = Field(
        title="most dependants", ge=0, json_schema_extra=REPORTED.extra(),
        description="The largest number of files that depend directly on one file (afferent coupling; "
                    "Martin, 1994).")
    most_dependencies: int = Field(
        title="most dependencies", ge=0, json_schema_extra=REPORTED.extra(),
        description="The largest number of files one file depends on directly (efferent coupling; "
                    "Martin, 1994).")
    widest_reach: int = Field(
        title="widest reach", ge=0, json_schema_extra=REPORTED.extra(),
        description="The largest number of other files a change to one file can reach, through direct "
                    "and indirect dependants.")
    files_in_cycles: int = Field(
        title="files in a cycle", ge=0, json_schema_extra=FAILS.extra(),
        description="Files that sit in a dependency cycle: each can reach itself through others.")
    largest_cycle_group: int = Field(
        title="largest cycle group", ge=0, json_schema_extra=FAILS.extra(),
        description="The size of the largest group of files that can all reach one another "
                    "(MacCormack's core).")
    cycle_groups: int = Field(
        title="cycle groups", ge=0, json_schema_extra=CONTEXT.extra(),
        description="How many such groups there are. Context: breaking one large group into two small "
                    "ones raises it.")
    cuts_to_acyclic_estimate: int = Field(
        title="cuts to no cycle, estimated", ge=0, json_schema_extra=REPORTED.extra(),
        description="About how many dependencies would have to be removed to leave no cycle: the "
                    "dependencies that point back up one depth-first walk of each group, not the minimum.")
    package_cycle_cuts: int | None = Field(
        default=None, title="cuts between packages", ge=0, json_schema_extra=FAILS.extra(),
        description="Python only, absent for the others. The same estimate over the component's "
                    "sibling packages and top-level modules, each file folded into the first folder or "
                    "module under the component's folder: a component can have no cycle between files "
                    "and still have one between packages.")
    references_left_out: int | None = Field(
        default=None, title="references left out as ambiguous", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Swift only, absent for the others. For each file, the file-scope functions and "
                    "constants it uses that its reader cannot resolve without a type checker, counted once "
                    "per file and name: a name declared at file scope in more than one file, or also "
                    "declared in the using file as a member, a parameter or a local and not written under "
                    "the module's name. Each is left out of the dependencies rather than guessed, so this "
                    "is the size of that blind spot. Context.")

    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({
        "files": NOT_JUDGED,
        "dependencies": NOT_JUDGED,
        "propagation_cost": REACH,
        "against_balanced_tree": Metric(
            antipattern=Antipattern.RIPPLE_EFFECT, source=LARGE_SCALE_CPP, better=Better.LOWER,
            advice="Cut the dependencies that make the graph deeper than a tree: above 1, files reach more than a "
                   "balanced tree of as many files would, so a change to one reaches further.",
            not_a_fix="Splitting a file into many that depend on nothing, which adds files to divide by."),
        "most_dependants": Metric(
            antipattern=None, source=DESIGN_QUALITY_METRICS, better=Better.LOWER,
            advice="Make the file most others depend on small and stable: keep in it only what all of them use, "
                   "and move the rest beside its users.",
            not_a_fix="Re-exporting it through another file, which moves the count and keeps every dependant."),
        "most_dependencies": Metric(
            antipattern=None, source=DESIGN_QUALITY_METRICS, better=Better.LOWER,
            advice="Split the file that depends on the most others by what each part of it does, so each part "
                   "depends on what it uses.",
            not_a_fix="Gathering its imports into one module it imports instead, which hides them and keeps the "
                      "coupling."),
        "widest_reach": Metric(
            antipattern=Antipattern.RIPPLE_EFFECT, source=RIPPLE_EFFECT_ANALYSIS, better=Better.LOWER,
            advice="Find the file a change reaches furthest from and cut the path its dependants take: depend on "
                   "a declaration rather than on the code that implements it.",
            not_a_fix="Importing inside a function, which the reader may not count, and which still runs."),
        "files_in_cycles": CYCLE,
        "largest_cycle_group": Metric(
            antipattern=Antipattern.DEPENDENCY_CYCLE, source=DESIGN_STRUCTURE, better=Better.LOWER,
            advice="Break the largest group first, at the dependencies that point back up a walk of it.",
            not_a_fix="Splitting the group in two by hiding one import, which keeps both cycles."),
        "cycle_groups": NOT_JUDGED,
        "cuts_to_acyclic_estimate": CYCLE,
        "package_cycle_cuts": CYCLE,
        "references_left_out": NOT_JUDGED,
    })


class SharedReach(Frozen):
    """What a change did to the paths between the files present on both sides of it. Measured only
    when two trees are compared, so never stored."""
    reach: int = Field(
        title="reach among the files on both sides", ge=0, json_schema_extra=SHARED_REACH.extra(),
        description="For each file present on both sides, how many of the others it can reach, summed. "
                    "Adding or deleting a file moves nothing; a new path between files that were already "
                    "there does.")

    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({"reach": REACH})


class Crossing(Closed):
    """The dependencies from one component's files into another's."""
    imports: int = Field(
        title="imports across it", ge=0, json_schema_extra=FAILS.extra(),
        description="Dependencies from a file of the importing component to a file of the imported one: "
                    "one per ordered pair of files.")
    files_importing: int = Field(
        title="files that import across it", ge=0, json_schema_extra=FAILS.extra(),
        description="How many of the importing component's files import the other directly.")

    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({
        "imports": Metric(
            antipattern=None, source=NO_SOURCE, better=Better.LOWER,
            advice="Take the import out: the importing component asks the other through its public door, or the "
                   "shared declaration moves to where both may depend on it.",
            not_a_fix="Copying the imported code into the importing component, which removes the import and adds a "
                      "second copy of it."),
        "files_importing": Metric(
            antipattern=None, source=NO_SOURCE, better=Better.LOWER,
            advice="Gather what the importing component takes from the other behind one file of its own, then cut "
                   "the rest of the imports.",
            not_a_fix="Re-exporting the other's names through one file, which leaves every use where it was."),
    })


class UseKind(StrEnum):
    """What a file does with a table's class where its code names it (`TableUses`). Each use is one
    kind. A (table, file) pair is filed under the first of these, in this order, that one of its uses
    is: its strongest kind, so the four counts of `TableSites` add up to its pairs."""
    STATEMENT = "statement"        # builds a statement on the table: `T.col`, `select(T)`, `insert(T)`
    CONSTRUCTION = "construction"  # makes a row: `T(...)`
    DECLARATION = "declaration"    # holds the class as data: `(T, U)`, `{T: ...}`, `reads(T)`, `table = T`
    ANNOTATION = "annotation"      # a type: a parameter's, a return's, a variable's, a type argument

    @classmethod
    def strongest(cls, kinds: Iterable[UseKind]) -> UseKind:
        """The first member, in the set's order, among `kinds`; there is at least one."""
        held = frozenset(kinds)
        return next(kind for kind in cls if kind in held)


#: What a table's class is when it is an argument of a call whose callee the file imports from one of
#: these packages: a statement's table (`select(T)`, `insert(T)`), or a type (`TypeVar("R", T)`,
#: `cast(T, x)`). A call into any other package, or into ours, holds the class as data.
CALLED_FROM: Mapping[str, UseKind] = MappingProxyType({"sqlalchemy": UseKind.STATEMENT,
                                                       "typing": UseKind.ANNOTATION})


class TableSites(Closed):
    """One application's tables, and the files that name them (`EditSites`)."""
    tables: int = Field(
        title="tables", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Classes the application's models module declares with a __tablename__. Context.")
    named_outside_repositories: int = Field(
        title="tables named outside the repositories", ge=0, json_schema_extra=REPORTED.extra(),
        description="Tables named by at least one file outside the application's repositories, in any "
                    "component; the models module that declares them is no site.")
    pairs_outside_repositories: int = Field(
        title="(table, file) pairs outside the repositories", ge=0, json_schema_extra=REPORTED.extra(),
        description="For each table, the files outside the repositories that name it, summed, whatever "
                    "they do with it. The four counts below split it by what each pair does.")
    statement_pairs: int = Field(
        title="pairs outside the repositories that build a statement", ge=0, json_schema_extra=REPORTED.extra(),
        description="Those pairs where the file builds a statement on the table: it reads an attribute "
                    "off the table's class (a column), or passes the class to a callable it imports from "
                    "sqlalchemy. Reported here: the gate fails when the same count rises over the tables "
                    "present on both sides of a change, so a table the change adds never fails it.")
    construction_pairs: int = Field(
        title="pairs outside the repositories that make a row and build no statement", ge=0,
        json_schema_extra=CONTEXT.extra(),
        description="Those pairs where the file calls the class to make a row, and builds no statement on "
                    "it. Context: the gate holds no rule on where rows are made.")
    declaration_pairs: int = Field(
        title="pairs outside the repositories that hold the class as data and nothing more", ge=0,
        json_schema_extra=CONTEXT.extra(),
        description="Those pairs where the file holds the class as a value (in a tuple, list, set or dict, "
                    "assigned to a name, or passed to a call that is not sqlalchemy's or typing's), and "
                    "neither makes a row nor builds a statement. Context.")
    annotation_pairs: int = Field(
        title="pairs outside the repositories that only annotate", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Those pairs where every use of the class is a type: a parameter's, a return's, a "
                    "variable's, a type argument. Context: a repository hands back the table's own typed "
                    "rows, so an annotation on one is correct code.")
    most_files_naming_one: int = Field(
        title="most files naming one table", ge=0, json_schema_extra=REPORTED.extra(),
        description="The most files that name one table, its repositories included.")

    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({
        "tables": NOT_JUDGED,
        "named_outside_repositories": TABLE_SITES,
        "pairs_outside_repositories": TABLE_SITES,
        "statement_pairs": STATEMENTS,
        "construction_pairs": NOT_JUDGED,
        "declaration_pairs": NOT_JUDGED,
        "annotation_pairs": NOT_JUDGED,
        "most_files_naming_one": TABLE_SITES,
    })


class SetSites(Closed):
    """Every application's closed sets, and the files that name them (`EditSites`)."""
    sets: int = Field(
        title="closed sets", ge=0, json_schema_extra=CONTEXT.extra(),
        description="StrEnums the applications' sets modules declare. Context.")
    mean_files_per_set: float = Field(
        title="files naming a set, on average", ge=0, json_schema_extra=REPORTED.extra(),
        description="The files that name a set, in any component and language, averaged over the sets; "
                    "the module that declares it is no site. Two decimals.")
    most_files_naming_one: int = Field(
        title="most files naming one set", ge=0, json_schema_extra=REPORTED.extra(),
        description="The most files that name one set.")
    named_in_more_than_one_language: int = Field(
        title="sets named in more than one language", ge=0, json_schema_extra=REPORTED.extra(),
        description="Sets named in a language other than the Python that declares them: each is one fact "
                    "a change keeps in step across languages.")

    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({
        "sets": NOT_JUDGED,
        "mean_files_per_set": SET_SITES,
        "most_files_naming_one": SET_SITES,
        "named_in_more_than_one_language": Metric(
            antipattern=Antipattern.SHOTGUN_SURGERY, source=REFACTORING, better=Better.LOWER,
            advice="Generate each other language's copy of the set from its one declaration, so the languages are "
                   "kept in step by a generator and not by hand.",
            not_a_fix="Writing the other language's values as bare text, which the reader does not count as the "
                      "set and which a new member still has to reach."),
    })


class EnumerationSites(Closed):
    """Every application's closed sets, and the places that list their members (`Enumerations`): what
    adding one member to a set costs. Reported, never failed, but for one count: the production sites
    with a silent catch-all, which a change may not raise."""
    sites: int = Field(
        title="enumeration sites in production", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Places in production code, in any language, that list members of a closed set: a branch, a "
                    "table, a ladder or a hand-written declaration (`ListingKind`). Context.")
    test_sites: int = Field(
        title="enumeration sites in tests", ge=0, json_schema_extra=CONTEXT.extra(),
        description="The same in tests, counted apart: a cost of adding a member, and no production edit. Context.")
    sets_enumerated: int = Field(
        title="sets with an enumeration site in production", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Closed sets that at least one production site lists. Context.")
    mean_must_edit: float = Field(
        title="production sites that must be edited to add a member, on average", ge=0,
        json_schema_extra=REPORTED.extra(),
        description="For each closed set, the production sites that name every one of its members and have no "
                    "catch-all (`Cost.MUST`), averaged over every set: what adding one member costs beyond its "
                    "declaration. Two decimals.")
    most_must_edit: int = Field(
        title="most production sites that must be edited to add a member to one set", ge=0,
        json_schema_extra=REPORTED.extra(), description="The largest of those counts.")
    mean_should_look: float = Field(
        title="production sites to look at when a member is added, on average", ge=0,
        json_schema_extra=REPORTED.extra(),
        description="For each set, the production sites that name some of its members, or have a catch-all that "
                    "would take a new one (`Cost.LOOK`), averaged over every set. Two decimals.")
    most_should_look: int = Field(
        title="most production sites to look at for one set", ge=0, json_schema_extra=REPORTED.extra(),
        description="The largest of those counts.")
    mean_test_must_edit: float = Field(
        title="test sites that must be edited to add a member, on average", ge=0, json_schema_extra=REPORTED.extra(),
        description="For each set, the test sites that name every member with no catch-all, averaged over every "
                    "set. Two decimals.")
    most_test_must_edit: int = Field(
        title="most test sites that must be edited to add a member to one set", ge=0,
        json_schema_extra=REPORTED.extra(), description="The largest of those counts.")
    must_edit_in_more_than_one_language: int = Field(
        title="sets whose must-edit production sites are in more than one language", ge=0,
        json_schema_extra=REPORTED.extra(),
        description="Sets that cost more than one edit, in more than one language, to add a member to: their "
                    "must-edit production sites are in two languages or three.")
    silent_catch_alls: int = Field(
        title="production sites with a silent catch-all", ge=0, json_schema_extra=FAILS.extra(),
        description="Production branches and ladders whose catch-all (`default`, `case _`, a last `else`) "
                    "returns, assigns, does nothing or falls through (`CatchAll.SILENT`): a new member takes it "
                    "and nothing says so. A change that adds "
                    "one fails, over every set, new sets included.")
    loud_defaults: int = Field(
        title="production sites whose default raises", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Production branches and ladders whose catch-all raises (`CatchAll.LOUD`: `raise`, "
                    "`assert_never(x)`, `throw`, `fatalError`, `preconditionFailure`): a new member is refused "
                    "loudly, so none is a catch-all. Context.")
    left_out_as_ambiguous: int = Field(
        title="places left out as ambiguous, not guessed", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Swift and TypeScript places whose values are all members of more than one set the file "
                    "names, or, in Swift, also all cases of an enum that is no set: the set is not named there, "
                    "so each is left out rather than guessed. The size of that blind spot. Context.")
    sets_named_by_an_unopened_file: int = Field(
        title="sets named by a file the reader does not open", ge=0, json_schema_extra=CONTEXT.extra(),
        description="Sets that a file of `Surveyed.unopened` names through its import lines: its body is not "
                    "read, so the TypeScript cost of each of these sets is a floor. Context.")

    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({
        "sites": NOT_JUDGED,
        "test_sites": NOT_JUDGED,
        "sets_enumerated": NOT_JUDGED,
        "mean_must_edit": MUST_EDIT,
        "most_must_edit": MUST_EDIT,
        "mean_should_look": SHOULD_LOOK,
        "most_should_look": SHOULD_LOOK,
        "mean_test_must_edit": MUST_EDIT,
        "most_test_must_edit": MUST_EDIT,
        "must_edit_in_more_than_one_language": MUST_EDIT,
        "silent_catch_alls": Metric(
            antipattern=None, source=NO_SOURCE, better=Better.LOWER,
            advice="Name every member the site stands for, as it behaved, and end with an arm that raises "
                   "(`assert_never`, `throw`, `fatalError`), so a new member is refused where it is not handled.",
            not_a_fix="Turning the branch into a lookup with a default value, which the reader may not see as a "
                      "catch-all and which still takes a new member silently."),
        "loud_defaults": NOT_JUDGED,
        "left_out_as_ambiguous": NOT_JUDGED,
        "sets_named_by_an_unopened_file": NOT_JUDGED,
    })


class SharedTables(Frozen):
    """What a change did to the files outside the repositories of the tables present on both sides
    of it. Measured only when two trees are compared, so never stored."""
    statement_pairs: int = Field(
        title="pairs outside the repositories that build a statement, over the tables on both sides", ge=0,
        json_schema_extra=FAILS.extra(),
        description="For each table present on both sides, the files outside the repositories that build a "
                    "statement on it (`UseKind.STATEMENT`), summed: a statement on a table is built in its "
                    "repository. A table the change adds or deletes moves nothing.")
    pairs_outside_repositories: int = Field(
        title="(table, file) pairs outside the repositories, over the tables on both sides", ge=0,
        json_schema_extra=REPORTED.extra(),
        description="For each table present on both sides, the files outside the repositories that name "
                    "it, summed, whatever they do with it. Reported and named, never failed: an annotation "
                    "on a row a repository handed back, a row made, or the class held as data is no "
                    "statement on the table, and this count cannot tell a query from an annotation.")

    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({"statement_pairs": STATEMENTS,
                                                                 "pairs_outside_repositories": TABLE_SITES})


class Coupling(Closed, Generic[ComponentNames, BoundaryNames, TablesNames]):
    """What the coupling record holds, over the using repository's three sets of names; its schema's description
    says the rest."""
    model_config = ConfigDict(
        title="Coupling and entanglement, per component",
        json_schema_extra={
            "$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "coupling.schema.json",
            "description": "The shape of the coupling record. Every number in it is a pure function of "
                           "the tree (no date, no commit, nothing counted from history), so the file changes "
                           "only when the code's structure does, and its diff in a change is that change's "
                           "effect. Each number says which way is better (x-better) and what the CI step does "
                           "when a change makes it worse: x-on-worse is 'fail' or 'report', and x-tolerance "
                           "is the share of its base value it may grow by before it fails. Both files are "
                           "written by the coupling gate from its models, where that policy is "
                           "declared once."})

    schema_version: Literal[7] = Field(
        default=7, description="Raised when a number is added, removed or redefined, so two files are "
                              "compared only when they mean the same thing.")
    readers: dict[Language, str] = Field(
        description="What read each language's dependencies: the first paragraph of the reader's own "
                    "description in source_graph.py.")
    components: dict[ComponentNames, Numbers] = Field(
        description="One entry per component present in the tree: source files in one language, read as "
                    "one dependency graph; tests, migrations and generated declarations left out.")
    boundaries: dict[BoundaryNames, Crossing] = Field(
        description="Dependencies that cross from one component into another, for each pair present.")
    tables: dict[TablesNames, TableSites] = Field(
        description="Edit sites of each application's tables, for each application whose models module is "
                    "present: the files, in any component, that name a table.")
    closed_sets: SetSites | None = Field(
        default=None, description="Edit sites of every application's closed sets, in any component and "
                                  "language; absent when no sets module is present.")
    enumeration_sites: EnumerationSites | None = Field(
        default=None, description="The places that list each closed set's members, production and tests apart: "
                                  "what adding one member costs; absent when no sets module is present.")


class Graph:
    """Files and the files each one depends on, and what is measured from them."""

    def __init__(self, edges: Mapping[Path, frozenset[Path]], left_out: int | None = None) -> None:
        """`left_out`: the uses its reader left out rather than guess; None for a reader that leaves
        none."""
        self.edges, self.left_out = edges, left_out

    @functools.cached_property
    def dependencies(self) -> frozenset[tuple[Path, Path]]:
        """Every direct dependency, as (the file, the file it depends on)."""
        return frozenset((a, b) for a, deps in self.edges.items() for b in deps)

    @functools.cached_property
    def reach(self) -> Mapping[Path, frozenset[Path]]:
        """Every file each one can reach by following dependencies, itself included."""
        found: dict[Path, frozenset[Path]] = {}
        for start in self.edges:
            seen, todo = {start}, [start]
            while todo:
                fresh = self.edges[todo.pop()] - seen
                seen |= fresh
                todo.extend(fresh)
            found[start] = frozenset(seen)
        return found

    @functools.cached_property
    def cycle_groups(self) -> tuple[tuple[Path, ...], ...]:
        """Every group of two files or more that can all reach one another, its files in order,
        the largest group first."""
        groups = {frozenset(b for b in self.reach[a] if a in self.reach[b]) for a in self.edges}
        return tuple(sorted((tuple(sorted(g)) for g in groups if len(g) > 1), key=Graph.largest_first))

    @staticmethod
    def largest_first(group: tuple[Path, ...]) -> tuple[int, tuple[Path, ...]]:
        return -len(group), group

    def back_edges(self, group: Sequence[Path]) -> int:
        """The dependencies inside `group` that point back up one depth-first walk of it, from its
        files in order: about how many must go for it to have no cycle, not the fewest."""
        members, open_, done, count = frozenset(group), set[Path](), set[Path](), 0
        for start in group:
            if start in done:
                continue
            open_.add(start)
            work = [(start, iter(sorted(self.edges[start] & members)))]
            while work:
                node, rest = work[-1]
                for nxt in rest:
                    if nxt in open_:
                        count += 1
                    elif nxt not in done:
                        open_.add(nxt)
                        work.append((nxt, iter(sorted(self.edges[nxt] & members))))
                        break
                else:
                    work.pop()
                    open_.discard(node)
                    done.add(node)
        return count

    def cuts(self) -> int:
        """The back edges of every cycle group."""
        return sum(self.back_edges(g) for g in self.cycle_groups)

    def folded(self, unit: Mapping[Path, str]) -> Graph:
        """The graph of `unit`'s values: one depends on another when a file of the first depends on
        a file of the second."""
        edges: dict[str, set[str]] = {u: set() for u in unit.values()}
        for a, b in self.dependencies:
            if unit[a] != unit[b]:
                edges[unit[a]].add(unit[b])
        return Graph({u: frozenset(deps) for u, deps in edges.items()})

    def declaring(self, named: frozenset[Path]) -> frozenset[Path]:
        """The files of `named` that reach no file but files of `named`: those that only declare.

        Args:
            named: Files of this graph named as declaration files.

        Returns:
            Those of them that only declare.
        """
        declaring = {f for f in named if f in self.edges and self.reach[f] <= named}
        return frozenset(declaring)

    def without(self, targets: frozenset[Path]) -> Graph:
        """This graph with every dependency on one of `targets` taken away.

        Args:
            targets: The files no dependency may point at.

        Returns:
            The same files, with fewer dependencies; this graph itself when there are no targets.
        """
        if not targets:
            return self
        edges = {a: deps - targets for a, deps in self.edges.items()}
        return Graph(edges, self.left_out)

    def reach_among(self, files: frozenset[Path]) -> int:
        """How many of `files` each of `files` can reach, itself left out, summed; paths through
        files outside `files` count."""
        return sum(len(self.reach[f] & files) - 1 for f in files)

    def numbers(self, language: Language, package_cycle_cuts: int | None) -> Numbers:
        """The numbers of this graph, a component's."""
        n = len(self.edges)
        total = sum(len(r) for r in self.reach.values())
        dependants = Counter(b for _, b in self.dependencies)
        reached_by = Counter(b for a, r in self.reach.items() for b in r if b != a)
        balanced = (n + 1) * math.log2(n + 1) - n
        return Numbers(
            language=language, files=n, dependencies=len(self.dependencies),
            propagation_cost=round(total / (n * n), 4), against_balanced_tree=round(total / balanced, 2),
            most_dependants=max(dependants.values(), default=0),
            most_dependencies=max((len(d) for d in self.edges.values()), default=0),
            widest_reach=max(reached_by.values(), default=0),
            files_in_cycles=sum(len(g) for g in self.cycle_groups),
            largest_cycle_group=max((len(g) for g in self.cycle_groups), default=0),
            cycle_groups=len(self.cycle_groups), cuts_to_acyclic_estimate=self.cuts(),
            package_cycle_cuts=package_cycle_cuts, references_left_out=self.left_out)


class NothingRead(Exception):
    """A component's folders hold files and its reader read none of them: a reader that finds
    nothing would otherwise measure nothing and pass."""


class NotDefined(Exception):
    """`--sites` was asked for a table or closed set that no application declares."""


class Component(Frozen, ABC):
    """A set of source files in one language, read as one dependency graph: the files under its
    folders with its language's suffixes, less what it leaves out."""
    language: ClassVar[Language]
    reader: ClassVar[type[PythonReader] | type[TypeScriptReader] | type[SwiftReader]]

    #: A member of the using repository's set of component names.
    name: StrEnum
    folders: tuple[str, ...]
    left_out: tuple[str, ...] = ()
    #: Its declaration files, as patterns (`Exclusion`'s): an import of one that only declares is no path in the
    #: reach among the files on both sides of a change (`coupling_data.Read.declares`).
    declarations: tuple[str, ...] = ()

    def holds(self, path: Path) -> bool:
        return any(path.startswith(f + "/") for f in self.folders)

    def present(self, listing: Sequence[Path]) -> bool:
        """Whether any of its folders holds any file at all."""
        return any(self.holds(p) for p in listing)

    def files(self, listing: Sequence[Path]) -> tuple[Path, ...]:
        """Its files in `listing`, in order."""
        return tuple(sorted(p for p in listing if self.holds(p) and p.endswith(self.language.config.suffixes)
                            and not any(fnmatch.fnmatchcase(p, pattern) for pattern in self.left_out)))

    @abstractmethod
    def graph(self, texts: Mapping[Path, str], parsed: Parsed, lexed: Lexed) -> Graph:
        """What each of its files depends on among them, read from `texts`; `parsed` and `lexed` are
        the syntax trees and the Swift tokens every reader of this tree shares (a language that has
        neither leaves them be)."""

    def package_cycle_cuts(self, graph: Graph) -> int | None:
        """The cuts between its sibling packages; None for a language without packages."""
        return None

    def numbers(self, graph: Graph) -> Numbers:
        return graph.numbers(self.language, self.package_cycle_cuts(graph))

    def resolving(self) -> tuple[str, ...]:
        """The folders its reader resolves a name against: none for a language that names no file."""
        return ()


class PythonComponent(Component):
    language: ClassVar[Language] = Language.PYTHON
    reader: ClassVar[type[PythonReader]] = PythonReader

    import_roots: tuple[str, ...]

    def graph(self, texts: Mapping[Path, str], parsed: Parsed, lexed: Lexed) -> Graph:
        return Graph(PythonReader(texts, self.import_roots, parsed).graph())

    def unit(self, path: Path) -> str:
        """The package or top-level module `path` is in: the first part of it under its folder."""
        folder = next(f for f in self.folders if path.startswith(f + "/"))
        return f"{folder}/{path.removeprefix(folder + '/').split('/')[0]}"

    def package_cycle_cuts(self, graph: Graph) -> int:
        return graph.folded({f: self.unit(f) for f in graph.edges}).cuts()

    def resolving(self) -> tuple[str, ...]:
        return self.import_roots


class TypeScriptComponent(Component):
    language: ClassVar[Language] = Language.TYPESCRIPT
    reader: ClassVar[type[TypeScriptReader]] = TypeScriptReader

    app: str  # the folder `@/` stands for

    def graph(self, texts: Mapping[Path, str], parsed: Parsed, lexed: Lexed) -> Graph:
        return Graph(TypeScriptReader(texts, self.app).graph())

    def resolving(self) -> tuple[str, ...]:
        return (self.app,)


class SwiftComponent(Component):
    language: ClassVar[Language] = Language.SWIFT
    reader: ClassVar[type[SwiftReader]] = SwiftReader

    def graph(self, texts: Mapping[Path, str], parsed: Parsed, lexed: Lexed) -> Graph:
        reader = SwiftReader(texts, self.module(), lexed)
        return Graph(reader.graph(), left_out=reader.left_out())

    def module(self) -> str:
        """Its Swift module's name: its folder's, as a Swift package puts
        each target at `Sources/<target>`."""
        return pathlib.PurePosixPath(self.folders[0]).name


#: The kind of component that reads each language. A language with none here has no coupling numbers.
COMPONENTS: Mapping[Language, type[Component]] = {
    kind.language: kind for kind in (PythonComponent, TypeScriptComponent, SwiftComponent)}


class Boundary(Frozen):
    """The imports from one Python component into another, read as one graph of the two."""
    #: A member of the using repository's set of boundary names.
    name: StrEnum
    importer: PythonComponent
    imported: PythonComponent

    def crossing(self, importer: Mapping[Path, str], imported: Mapping[Path, str],
                 parsed: Parsed) -> frozenset[tuple[Path, Path]]:
        """Each dependency of a file of `importer` on a file of `imported` (each a component's texts)."""
        reader = PythonReader({**importer, **imported}, self.importer.import_roots + self.imported.import_roots,
                              parsed)
        return frozenset((a, b) for a in importer for b in reader.imports(a) if b in imported)


class Tables(Frozen):
    """Where one application declares its tables, and the repositories every reader is meant to go
    through: a module, or a package of them."""
    #: A member of the using repository's set of tables' names.
    name: StrEnum
    #: The models, without `.py`: one module of that name, or a package of them (a module to each database).
    models: Path
    repositories: Path

    def in_repositories(self, path: Path) -> bool:
        return path == self.repositories + PYTHON.module or path.startswith(f"{self.repositories}/")

    def declares(self, path: Path) -> bool:
        """Whether `path` is the models module, or a module of the models package."""
        return path == self.models + PYTHON.module or path.startswith(f"{self.models}/")


class Application(Frozen):
    """An application whose definitions are counted: its folder and import root, the module that
    declares its closed sets, and its tables if it has any."""
    folder: str
    import_root: str
    sets: Path
    tables: Tables | None = None

    def files(self, listing: Sequence[Path]) -> tuple[Path, ...]:
        """Its Python files in `listing`, less its tests and migrations."""
        return tuple(sorted(p for p in listing if p.startswith(self.folder + "/") and p.endswith(PYTHON.suffixes)
                            and not any(fnmatch.fnmatchcase(p, pattern) for pattern in PYTHON.component_left_out)))


class Surveyed(Frozen):
    """What the gate reads of a repository: its components and the boundaries between them, the applications
    whose tables and closed sets are counted, the files a generator writes (patterns), the files the enumeration
    reader does not open past their import lines, and where each language's tests are."""
    components: tuple[Component, ...]
    boundaries: tuple[Boundary, ...] = ()
    applications: tuple[Application, ...] = ()
    #: Every file a generator writes, as patterns: never an edit site, whatever it names.
    generated: tuple[str, ...] = ()
    #: The files the enumeration reader (`Enumerations`) does not open past their import lines, each with
    #: why. The sets a file here names through its imports are still its edit sites (`EditSites`), but the
    #: places in its body that list their members are not counted, so the TypeScript cost of each of those
    #: sets is a floor (`EnumerationSites.sets_named_by_an_unopened_file`).
    unopened: tuple[Allowance, ...] = ()
    tests: tuple[TestFolders, ...] = ()

    def record(self) -> type[Coupling]:
        """The record's model over the sets of names this repository's components, boundaries and tables are
        named from: each kind's one set, read from the names it is given, or any set for a kind with none.

        Returns:
            `Coupling`, parametrised by the three sets.
        """
        components = Surveyed.named(c.name for c in self.components)
        boundaries = Surveyed.named(b.name for b in self.boundaries)
        tables = Surveyed.named(a.tables.name for a in self.applications if a.tables is not None)
        return Coupling[components, boundaries, tables]

    @staticmethod
    def named(names: Iterable[StrEnum]) -> type[StrEnum]:
        """The one closed set some names are members of.

        Args:
            names: The names of one kind.

        Returns:
            Their set; `StrEnum` itself when there are none.

        Raises:
            ValueError: When they are members of more than one set.
        """
        sets = {type(name) for name in names}
        if len(sets) > 1:
            raise ValueError(f"names of one kind are members of {len(sets)} sets: {sorted(s.__name__ for s in sets)}")
        return next(iter(sets), StrEnum)

    def opened(self, path: Path) -> bool:
        """Whether the enumeration reader opens a file past its import lines.

        Args:
            path: The file.

        Returns:
            False for a file of `unopened`; True for any other.
        """
        return all(allowance.path != path for allowance in self.unopened)

    def why_unopened(self, path: Path) -> str:
        """Why a file is not opened past its import lines.

        Args:
            path: A file of `unopened`.

        Returns:
            Its reason.
        """
        return next(allowance.reason for allowance in self.unopened if allowance.path == path)


#: A table or a closed set: the module that declares it, and its class's name.
Defined = tuple[Path, str]


class TableUses:
    """Each use of a table's class in a Python file, filed under its `UseKind` by where it stands in
    the syntax tree (`PythonReader.ancestry`) and, for an argument of a call, what the callee is
    through the file's imports (`PythonReader.dotted`, `CALLED_FROM`). The first test a use meets
    decides it:

      * ANNOTATION: it stands in a type. Through a type's own punctuation (a tuple, a list, `|`, a
        subscript's index) it reaches a parameter's annotation, a return's, or an annotated name's;
        or it passed through a subscript's index (`list[T]`, `Page[Listed, T]`, `Rows = tuple[T, U]`);
        or it is an argument of a call the file imports from `typing` (`TypeVar("R", T)`, `cast(T, x)`).
      * STATEMENT: an attribute is read off the class (`T.col`, `T.col.key`); or it is an argument of
        a call the file imports from `sqlalchemy` (`select(T)`, `insert(T)`), or of a method called
        on what such a call returns (`select(…).join(T)`).
      * CONSTRUCTION: the class is called (`T(...)`).
      * DECLARATION: anything else holds the class as a value: an element of a literal, a name it is
        assigned to or returned as, an argument of any other call (`ctx.reads(T)`, `MappingProxyType`).

    A name imported only under `if TYPE_CHECKING:` needs no rule of its own: it can stand only where
    Python does not evaluate it, an annotation, which the first test files already; no file does so.

    What it cannot see, a sentence each (the gate's tests hold each one):
      * A call on a receiver whose type it does not know is not sqlalchemy's to it, whatever it is:
        `session.get(T, key)` holds the class as data, though it builds a statement.
      * A class held in a name and used through it: `table = T` is a declaration where it is named,
        and `select(self.table)`, `self.table(...)` or `query.join(U)` on a statement held in a name
        add nothing where they are written.
      * A lookup keyed by the class (`ROWS[T]`) reads as a type argument: the syntax is `list[T]`'s.
      * Any attribute read off the class is a statement, a column or not (`T.id_kind`): it is the
        one rule here that counts more than it should, never fewer.
    """

    def __init__(self, python: PythonReader) -> None:
        self.python = python

    def kind(self, path: Path, node: ast.expr) -> UseKind:
        """What `path` does with a table's class where `node` names it."""
        places = list(self.python.ancestry(path, node))
        called = self.called(path, places)
        if called is UseKind.ANNOTATION or TableUses.typed(places):
            return UseKind.ANNOTATION
        match places[:1]:
            case [(ast.Attribute(), "value")]:
                return UseKind.STATEMENT
            case [(ast.Call(), "func")]:
                return UseKind.CONSTRUCTION
        return UseKind.DECLARATION if called is None else called

    @staticmethod
    def typed(places: Sequence[Place]) -> bool:
        """Whether a use whose places these are stands in a type (`UseKind.ANNOTATION`'s first two
        tests)."""
        indexed = False
        for place in places:
            match place:
                case (ast.arg(), "annotation") | (ast.FunctionDef() | ast.AsyncFunctionDef(), "returns") \
                        | (ast.AnnAssign(), "annotation"):
                    return True
                case (ast.Subscript(), "slice"):
                    indexed = True
                case (ast.Tuple() | ast.List(), "elts") | (ast.BinOp(op=ast.BitOr()), "left" | "right"):
                    continue
                case _:
                    return indexed
        return indexed

    def called(self, path: Path, places: Sequence[Place]) -> UseKind | None:
        """What `CALLED_FROM` makes of a use that is an argument, by position or keyword, of a call
        whose callee `path` imports from one of its packages, or is a method of what such a call
        returns; None for a use that is no argument, or of any other call."""
        match places[:2]:
            case [(ast.Call(func=callee), "args"), *_] \
                    | [(ast.keyword(), "value"), (ast.Call(func=callee), "keywords")]:
                name = self.python.dotted(path, TableUses.chained_from(callee))
                return None if name is None else CALLED_FROM.get(name.split(".")[0])
        return None

    @staticmethod
    def chained_from(callee: ast.expr) -> ast.expr:
        """The callee a chain of method calls starts from: `select` for `select(…).where(…).join`."""
        match callee:
            case ast.Attribute(value=ast.Call(func=inner)):
                return TableUses.chained_from(inner)
        return callee


class EditSites:
    """Each table and each closed set of one tree, and every file that names it: its edit sites, by
    each language's reader (the module docstring says how each one names)."""

    def __init__(self, python: PythonReader, swift: SwiftReader, typescript: TypeScriptReader,
                 applications: Sequence[Application], generated: Sequence[str] = (),
                 scanned: frozenset[Path] | None = None) -> None:
        """`generated`: the patterns of every file a generator writes, never a site. `scanned`: the
        files whose sites are read, the readers' other files read only to resolve what those name (a
        test's imports); None for every file the readers hold."""
        self.python, self.swift, self.typescript = python, swift, typescript
        self.applications = tuple(applications)
        self.patterns = tuple(generated)
        self.reading = TableUses(python)
        self.scanned = scanned

    def reads(self, path: Path) -> bool:
        """Whether `path`'s sites are read (`scanned`)."""
        return self.scanned is None or path in self.scanned

    def generated(self, path: Path) -> bool:
        return any(fnmatch.fnmatchcase(path, pattern) for pattern in self.patterns)

    def classes(self, module: Path) -> list[ast.ClassDef]:
        """The classes `module` declares at its top level; none when this tree lacks it."""
        tree = self.python.tree(module) if module in self.python.texts else None
        found: list[ast.ClassDef] = []
        for node in tree.body if tree is not None else []:
            match node:
                case ast.ClassDef():
                    found.append(node)
        return found

    @functools.cached_property
    def tables(self) -> Mapping[Defined, Tables]:
        """Every table, and its application's tables: each class of a models module (one, or each of a
        package) that assigns a `__tablename__`."""
        return {(path, c.name): a.tables for a in self.applications if a.tables is not None
                for path in sorted(self.python.texts) if a.tables.declares(path)
                for c in self.classes(path) if any(EditSites.assigned(s) == "__tablename__" for s in c.body)}

    @functools.cached_property
    def members(self) -> Mapping[Defined, Mapping[str, str]]:
        """Every closed set, and its members: each one's name in Python and its value. A set is each
        class of a sets module whose base is `StrEnum`."""
        return {(a.sets, c.name): {name: value for s in c.body
                                   if (name := EditSites.assigned(s)) is not None and (value := EditSites.member(s)) is not None}
                for a in self.applications for c in self.classes(a.sets) if any(map(EditSites.is_strenum, c.bases))}

    @functools.cached_property
    def sets(self) -> Mapping[Defined, frozenset[str]]:
        """Every closed set, and its members' values."""
        return {defined: frozenset(members.values()) for defined, members in self.members.items()}

    @staticmethod
    def assigned(node: ast.stmt) -> str | None:
        """The one name an assignment statement binds; None for any other statement."""
        match node:
            case ast.Assign(targets=[ast.Name(id=name)]) | ast.AnnAssign(target=ast.Name(id=name)):
                return name
        return None

    @staticmethod
    def is_strenum(base: ast.expr) -> bool:
        match base:
            case ast.Name(id="StrEnum") | ast.Attribute(attr="StrEnum"):
                return True
        return False

    @staticmethod
    def member(node: ast.stmt) -> str | None:
        """A `StrEnum` member's value: its text, or its name in lower case for `auto()`."""
        match node:
            case ast.Assign(targets=[ast.Name()], value=ast.Constant(value=str(value))):
                return value
            case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=ast.Name(id="auto"))):
                return name.lower()
        return None

    @functools.cached_property
    def set_named(self) -> Mapping[str, Defined]:
        """Each closed set by its name, as Swift and TypeScript, which have no modules of ours, name it."""
        return {name: (module, name) for module, name in self.sets}

    def is_copy(self, name: str, values: frozenset[str]) -> bool:
        """Whether a declaration of `name` in another language, listing `values`, is that closed set:
        it lists something, and nothing that is not the set's."""
        defined = self.set_named.get(name)
        return defined is not None and bool(values) and values <= self.sets[defined]

    def is_typescript_set(self, name: str, literals: frozenset[str]) -> bool:
        """Whether a TypeScript declaration of `name`, holding `literals`, is that closed set: a copy of
        its members, or the generated type of it, whose `components['schemas']['<Set>']` holds two
        literals that say where the set is, not what is in it (beside it, the generated list of its
        members, under the same name)."""
        where = frozenset((TYPESCRIPT.generated_sets, name))
        return name in self.set_named and (literals == where or self.is_copy(name, literals - where))

    @functools.cached_property
    def python_uses(self) -> Mapping[tuple[Defined, Path], tuple[Use, ...]]:
        """Each table or set a Python file's code uses through what its imports bind, with its uses of
        it. The module that declares one names it without an import, so is never its site."""
        wanted = self.tables.keys() | self.sets.keys()
        found: dict[tuple[Defined, Path], list[Use]] = {}
        for path in sorted(filter(self.reads, self.python.texts)):
            uses = self.python.uses(path)
            origins = {named: self.python.origin(*named) for named in {use.named for use in uses}}
            for use in uses:
                if origins[use.named] in wanted:
                    found.setdefault((origins[use.named], path), []).append(use)
        return {site: tuple(mine) for site, mine in found.items()}

    def python_sites(self) -> Iterator[tuple[Defined, Path]]:
        yield from self.python_uses

    @functools.cached_property
    def kinds(self) -> Mapping[tuple[Defined, Path], Mapping[UseKind, tuple[int, ...]]]:
        """For each file that names a table, what it does with it: each kind its uses are
        (`TableUses`), in `UseKind`'s order, with the lines they stand on."""
        found: dict[tuple[Defined, Path], Mapping[UseKind, tuple[int, ...]]] = {}
        for (defined, path), uses in self.python_uses.items():
            if defined in self.tables and not self.generated(path):
                lines: dict[UseKind, set[int]] = {}
                for use in uses:
                    lines.setdefault(self.reading.kind(path, use.node), set()).add(use.node.lineno)
                found[(defined, path)] = {kind: tuple(sorted(lines[kind])) for kind in UseKind if kind in lines}
        return found

    def kinds_of(self, tables: Tables, table: str, path: Path) -> Mapping[UseKind, tuple[int, ...]]:
        """What `path` does with `tables`' application's table `table`, which it names."""
        (declared,) = [d for d, mine in self.tables.items() if mine is tables and d[1] == table]
        return self.kinds[(declared, path)]

    def swift_sites(self) -> Iterator[tuple[Defined, Path]]:
        named = {n: self.set_named[s] for n, s in self.swift.aliases(SWIFT.generated_sets).items()
                 if s in self.set_named}
        for path in sorted(self.swift.texts):
            if self.set_named.keys() & set(self.swift.declares(path)):
                named |= {n: self.set_named[n] for n, v in self.swift.raw_values(path).items() if self.is_copy(n, v)}
        for path in sorted(filter(self.reads, self.swift.texts)):
            written = self.swift.qualified(path, SWIFT.generated_sets) & self.set_named.keys()
            hits = {named[n] for n in self.swift.names(path) if n in named} | {self.set_named[n] for n in written}
            yield from ((defined, path) for defined in sorted(hits))

    def typescript_origin(self, path: Path, spec: str, name: str) -> tuple[Path, str] | None:
        target = self.typescript.resolve(path, spec)
        return self.typescript.origin(target, name) if target is not None else None

    def typescript_sites(self) -> Iterator[tuple[Defined, Path]]:
        for path in sorted(filter(self.reads, self.typescript.texts)):
            if not Tokens.words(self.typescript.texts[path]) & self.set_named.keys():
                continue
            surface = self.typescript.surface(path)
            taken = [*surface.imports.values(), *((s, n) for s, n in surface.exports.values() if s is not None),
                     *((surface.namespaces[ns], n) for ns, n in surface.qualified)]
            origins = {(path, n) for n in surface.literals} | {self.typescript_origin(path, s, n) for s, n in taken}
            hits: set[Defined] = set()
            for origin in origins - {None}:
                module, name = origin
                if self.is_typescript_set(name, self.typescript.surface(module).literals.get(name, frozenset())):
                    hits.add(self.set_named[name])
            yield from ((defined, path) for defined in sorted(hits))

    @functools.cached_property
    def sites(self) -> Mapping[Defined, Mapping[Path, Language]]:
        """Every table and closed set, and each file that names it with that file's language; a
        generated file is never one."""
        found: dict[Defined, dict[Path, Language]] = {d: {} for d in [*self.tables, *self.sets]}
        read = ((Language.PYTHON, self.python_sites()), (Language.SWIFT, self.swift_sites()),
                (Language.TYPESCRIPT, self.typescript_sites()))
        for language, sites in read:
            for defined, path in sites:
                if not self.generated(path):
                    found[defined][path] = language
        return found

    def named(self, tables: Tables) -> frozenset[str]:
        """The names of `tables`' application's tables."""
        return frozenset(name for (_, name), t in self.tables.items() if t.name is tables.name)

    def all_sites(self, tables: Tables, among: frozenset[str]) -> frozenset[tuple[str, Path]]:
        """(table, file) for each file that names one of `tables`' application's tables named in `among`."""
        return frozenset((name, path) for (module, name), t in self.tables.items()
                         if t.name is tables.name and name in among for path in self.sites[(module, name)])

    def outside(self, tables: Tables, among: frozenset[str]) -> frozenset[tuple[str, Path]]:
        """The same, for the files outside its repositories."""
        return frozenset((n, p) for n, p in self.all_sites(tables, among) if not tables.in_repositories(p))

    def statements(self, tables: Tables, among: frozenset[str]) -> frozenset[tuple[str, Path]]:
        """The same, for the files outside its repositories that build a statement on the table."""
        return frozenset((n, p) for n, p in self.outside(tables, among)
                         if UseKind.STATEMENT in self.kinds_of(tables, n, p))

    def said(self, tables: Tables, table: str, path: Path) -> str:
        """What `path` does with `table`, as `--sites` and `--base` name it: its kinds, a statement's
        lines beside it (`statement at 12, 40; annotation`)."""
        return "; ".join(f"{kind} at {', '.join(map(str, lines))}" if kind is UseKind.STATEMENT else kind
                         for kind, lines in self.kinds_of(tables, table, path).items())

    @functools.cached_property
    def table_numbers(self) -> Mapping[StrEnum, TableSites]:
        """Each application's numbers, for each whose models module this tree has."""
        found: dict[StrEnum, TableSites] = {}
        for tables in (a.tables for a in self.applications if a.tables is not None):
            if not any(tables.declares(p) for p in self.python.texts):
                continue
            mine = [self.sites[d] for d, t in self.tables.items() if t.name is tables.name]
            outside = self.outside(tables, self.named(tables))
            filed = Counter(UseKind.strongest(self.kinds_of(tables, n, p)) for n, p in outside)
            found[tables.name] = TableSites(
                tables=len(mine), named_outside_repositories=len({name for name, _ in outside}),
                pairs_outside_repositories=len(outside), statement_pairs=filed[UseKind.STATEMENT],
                construction_pairs=filed[UseKind.CONSTRUCTION], declaration_pairs=filed[UseKind.DECLARATION],
                annotation_pairs=filed[UseKind.ANNOTATION], most_files_naming_one=max(map(len, mine), default=0))
        return found

    @functools.cached_property
    def set_numbers(self) -> SetSites | None:
        """The closed sets' numbers; None when this tree has no sets module."""
        if not any(a.sets in self.python.texts for a in self.applications):
            return None
        files = [len(self.sites[d]) for d in self.sets]
        languages = [{Language.PYTHON, *self.sites[d].values()} for d in self.sets]
        return SetSites(sets=len(files), mean_files_per_set=round(sum(files) / len(files), 2) if files else 0.0,
                        most_files_naming_one=max(files, default=0),
                        named_in_more_than_one_language=sum(len(said) > 1 for said in languages))

    def ranked(self, population: Iterator[Defined]) -> list[Defined]:
        """`population`, the most sites first, then by name."""
        return sorted(population, key=self.rank)

    def rank(self, defined: Defined) -> tuple[int, str, Path]:
        return -len(self.sites[defined]), defined[1], defined[0]

    def report(self, shown: int) -> Iterator[str]:
        """The `shown` tables and closed sets with the most sites, each with its files."""
        tables, sets = self.ranked(iter(self.tables)), self.ranked(iter(self.sets))
        yield f"tables, the most edit sites first ({min(shown, len(tables))} of {len(tables)}):"
        yield from self.table_lines(tables[:shown])
        yield f"closed sets, the most edit sites first ({min(shown, len(sets))} of {len(sets)}):"
        yield from self.set_lines(sets[:shown])

    def report_on(self, name: str) -> Iterator[str]:
        """Every table and closed set named `name`, each with its files. Raises `NotDefined` when no
        application declares one."""
        tables = [d for d in self.ranked(iter(self.tables)) if d[1] == name]
        sets = [d for d in self.ranked(iter(self.sets)) if d[1] == name]
        if not tables and not sets:
            raise NotDefined(f"no table or closed set is named {name}")
        yield from self.table_lines(tables)
        yield from self.set_lines(sets)

    def table_lines(self, tables: Sequence[Defined]) -> Iterator[str]:
        """Each of `tables`, its files outside its repositories and then those inside, each with what
        it does with the table."""
        for module, name in tables:
            mine, home = self.sites[(module, name)], self.tables[(module, name)]
            inside = sorted(p for p in mine if home.in_repositories(p))
            yield f"  {name} ({home.name}): {len(mine)} files, {len(mine) - len(inside)} outside its repositories"
            yield from (f"    {p}  ({self.said(home, name, p)})" for p in sorted(set(mine) - set(inside)))
            yield from (f"    {p}  (repositories: {', '.join(self.kinds_of(home, name, p))})" for p in inside)

    def set_lines(self, sets: Sequence[Defined]) -> Iterator[str]:
        """Each of `sets`, the languages it is named in, and its files."""
        for module, name in sets:
            mine = self.sites[(module, name)]
            languages = ", ".join(sorted({Language.PYTHON, *mine.values()}))
            yield f"  {name} ({module}; {languages}): {len(mine)} files"
            yield from (f"    {p}  ({language})" for p, language in sorted(mine.items()))


class SetSite(Frozen):
    """One place that lists members of a closed set: one of its enumeration sites (`Enumerations`)."""
    path: Path
    line: int
    language: Language
    kind: ListingKind
    named: int  # how many of the set's members it names
    members: int  # how many members the set has
    caught: CatchAll | None  # what takes every member it does not name, silent or loud; None for nothing
    test: bool
    values: tuple[str, ...]  # the values it lists, as written

    def cost(self) -> Cost:
        """`Cost.MUST` when it names every member and nothing takes the rest silently (a default that
        raises refuses a new member, so the site is edited for it); `Cost.LOOK` otherwise."""
        return Cost.MUST if self.named == self.members and self.caught is not CatchAll.SILENT else Cost.LOOK

    def said(self) -> str:
        """The site as `--sites` names it: `path:line  kind (language), 3 of 7, catch-all: cost`, or `…, a
        default that raises: cost`."""
        caught = {None: "", CatchAll.SILENT: ", catch-all", CatchAll.LOUD: ", a default that raises"}[self.caught]
        return f"{self.path}:{self.line}  {self.kind} ({self.language}), {self.named} of {self.members}{caught}: {self.cost()}"

    def order(self) -> tuple[bool, Path, int]:
        return self.test, self.path, self.line

    def silent(self) -> bool:
        """Whether a catch-all takes every member it does not name, and says nothing."""
        return self.caught is CatchAll.SILENT

    def identity(self, name: str) -> tuple[Path, str, ListingKind, tuple[str, ...]]:
        """The site as two trees are compared by (`Gate.catch_alls_added`): its file, its set's name, its
        kind and what it lists, never its line, which an edit above it moves."""
        return self.path, name, self.kind, self.values


class Ambiguous(Frozen):
    """A Swift or TypeScript place whose values are all members of more than one set its file names, or
    in Swift all cases of an enum that is no set: the set is not named there, so it is left out."""
    path: Path
    line: int
    kind: ListingKind
    sets: tuple[str, ...]  # the closed sets it fits
    enums: tuple[str, ...]  # the other Swift enums it fits

    def said(self) -> str:
        fits = ", ".join([*self.sets, *(f"{e} (no set)" for e in self.enums)])
        return f"{self.path}:{self.line}  {self.kind}, fits {fits}"


class PythonListings:
    """The places one Python file lists members of the closed sets it names, read from its syntax tree.
    The set is named at each place (`Set.A`), so a place is attributed with no guess. The kinds:

      * BRANCH: a `match` with a case whose pattern is a member (`case Set.A`, `case Set.A | Set.B`);
        an irrefutable case (`case _`, `case name`) with no guard is its catch-all.
      * LADDER: an `if`/`elif` chain, or a chain of conditional expressions, whose conditions compare
        one subject with two members or more (`x == Set.A`, `x is Set.A`, `x in (Set.A, Set.B)`, joined
        by `and` or `or`), its last `else` a catch-all; or anywhere else a membership test of a literal
        holding two or more (`x in (Set.A, Set.B)`).
      * TABLE: a dict whose keys, or a tuple, list or set whose elements, hold two members or more.

    A DECLARATION, a class of another module named as the set with none but its members, is read by
    `Enumerations.python_declarations`.

    A catch-all is LOUD (`CatchAll`) when its arm's last statement raises: a `raise`, or a call to a
    function of `PYTHON.raising` by its name (`assert_never(x)`, `return assert_never(x)`; a conditional
    expression's last `else`, the call itself), and no `return`, `break` or `continue` stands anywhere
    before it in the arm; SILENT otherwise. What it cannot see: a call to any other function that
    raises (`fail(x)`) is no raise, and a function of ours named `assert_never` is trusted by its name.
    """

    def __init__(self, tree: ast.Module, named: Mapping[int, Defined], members: Mapping[Defined, Mapping[str, str]]) -> None:
        """`named`: each expression of `tree` that names a closed set, by its `id`, and the set."""
        self.tree, self.named, self.members = tree, named, members
        self.consumed: set[int] = set()

    def member(self, node: ast.expr | None) -> tuple[Defined, str] | None:
        """The set and the member's value `node` names (`Set.A`); None for anything else."""
        match node:
            case ast.Attribute(value=value, attr=attr) if id(value) in self.named:
                defined = self.named[id(value)]
                found = self.members[defined].get(attr)
                return None if found is None else (defined, found)
        return None

    def listings(self) -> Iterator[tuple[Defined, Listing]]:
        """Each place, with the set it lists; a place over two sets is a place of each."""
        for node in ast.walk(self.tree):
            if id(node) in self.consumed:
                continue
            match node:
                case ast.Match(cases=cases):
                    yield from self.branch(node.lineno, cases)
                case ast.If() | ast.IfExp():
                    yield from self.ladder(node)
                case ast.Compare(ops=[ast.In() | ast.NotIn()], comparators=[ast.Tuple() | ast.Set() | ast.List() as held]):
                    self.consumed.add(id(held))
                    yield from self.held(ListingKind.LADDER, node.lineno, held.elts)
                case ast.Dict(keys=keys):
                    yield from self.held(ListingKind.TABLE, node.lineno, keys)
                case ast.Tuple(elts=elts) | ast.Set(elts=elts) | ast.List(elts=elts):
                    yield from self.held(ListingKind.TABLE, node.lineno, elts)

    def held(self, kind: ListingKind, line: int, nodes: Sequence[ast.expr | None]) -> Iterator[tuple[Defined, Listing]]:
        """For each set two or more of `nodes` are members of, the listing of them."""
        by_set: dict[Defined, list[str]] = {}
        for found in map(self.member, nodes):
            if found is not None:
                by_set.setdefault(found[0], []).append(found[1])
        for defined, values in by_set.items():
            if len(set(values)) > 1:
                yield defined, Listing(kind, line, tuple(dict.fromkeys(values)), None)

    @staticmethod
    def arm(body: Sequence[ast.stmt]) -> CatchAll:
        """What a catch-all arm of `body` does: LOUD when its last statement raises and nothing before it
        leaves the arm (`return`, `break`, `continue`, at any depth); SILENT otherwise."""
        *before, last = body
        return CatchAll.LOUD if PythonListings.raises(last) and not PythonListings.leaves(before) else CatchAll.SILENT

    @staticmethod
    def raises(statement: ast.stmt) -> bool:
        """Whether `statement` raises: a `raise`, or a call to a function of `PYTHON.raising`, alone or
        returned."""
        match statement:
            case ast.Raise():
                return True
            case ast.Expr(value=value) | ast.Return(value=value):
                return PythonListings.raising(value)
        return False

    @staticmethod
    def leaves(statements: Sequence[ast.stmt]) -> bool:
        """Whether anything in `statements`, at any depth, leaves an arm other than by raising: a
        `return`, a `break` or a `continue`."""
        for node in (inner for statement in statements for inner in ast.walk(statement)):
            match node:
                case ast.Return() | ast.Break() | ast.Continue():
                    return True
        return False

    @staticmethod
    def raising(value: ast.expr | None) -> bool:
        """Whether `value` is a call to a function of `PYTHON.raising`, by its name."""
        match value:
            case ast.Call(func=ast.Name(id=name) | ast.Attribute(attr=name)):
                return name in PYTHON.raising
        return False

    def branch(self, line: int, cases: Sequence[ast.match_case]) -> Iterator[tuple[Defined, Listing]]:
        """The `match` on `line`, for each set a case pattern of it names a member of."""
        by_set: dict[Defined, list[str]] = {}
        caught: CatchAll | None = None
        for case in cases:
            match case:
                case ast.match_case(pattern=ast.MatchAs(pattern=None), guard=None, body=body):
                    caught = PythonListings.arm(body)
            for found in map(self.member, PythonListings.compared(case.pattern)):
                if found is not None:
                    by_set.setdefault(found[0], []).append(found[1])
        for defined, values in by_set.items():
            yield defined, Listing(ListingKind.BRANCH, line, tuple(dict.fromkeys(values)), caught)

    @staticmethod
    def compared(pattern: ast.pattern) -> Iterator[ast.expr]:
        """Each value a `case` pattern compares with: `case Set.A`, each of `case Set.A | Set.B`."""
        match pattern:
            case ast.MatchValue(value=value):
                yield value
            case ast.MatchOr(patterns=patterns):
                for inner in patterns:
                    yield from PythonListings.compared(inner)
            case ast.MatchAs(pattern=ast.pattern() as inner):
                yield from PythonListings.compared(inner)

    def ladder(self, first: ast.If | ast.IfExp) -> Iterator[tuple[Defined, Listing]]:
        """The chain that starts at `first`: a ladder for each subject and set its conditions compare
        with two members or more."""
        rungs: dict[tuple[str, Defined], list[str]] = {}
        node: ast.If | ast.IfExp = first
        caught: CatchAll | None = None
        while True:
            for subject, (defined, value) in self.rungs(node.test):
                rungs.setdefault((subject, defined), []).append(value)
            match node:
                case ast.If(orelse=[ast.If() as following]) | ast.IfExp(orelse=ast.IfExp() as following):
                    self.consumed.add(id(following))
                    node = following
                    continue
                case ast.If(orelse=[]):
                    break
                case ast.If(orelse=otherwise):
                    caught = PythonListings.arm(otherwise)
                case ast.IfExp(orelse=otherwise):
                    caught = CatchAll.LOUD if PythonListings.raising(otherwise) else CatchAll.SILENT
            break
        for (_, defined), values in rungs.items():
            if len(set(values)) > 1:
                yield defined, Listing(ListingKind.LADDER, first.lineno, tuple(dict.fromkeys(values)), caught)

    def rungs(self, test: ast.expr) -> Iterator[tuple[str, tuple[Defined, str]]]:
        """Each (subject, member) a condition compares for equality or membership, the subject as its
        syntax dumped."""
        match test:
            case ast.BoolOp(values=values):
                for value in values:
                    yield from self.rungs(value)
            case ast.Compare(left=left, ops=[ast.Eq() | ast.Is()], comparators=[right]):
                for subject, other in ((left, right), (right, left)):
                    found = self.member(other)
                    if found is not None and self.member(subject) is None:
                        yield ast.dump(subject), found
                        break
            case ast.Compare(left=left, ops=[ast.In() | ast.NotIn()],
                             comparators=[ast.Tuple() | ast.Set() | ast.List() as held]):
                self.consumed |= {id(test), id(held)}
                for found in map(self.member, held.elts):
                    if found is not None:
                        yield ast.dump(left), found


class Placed(Frozen):
    """One place attributed to a closed set (`Enumerations`)."""
    defined: Defined
    site: SetSite


class Enumerations:
    """Each closed set's ENUMERATION SITES: the places, in any language, that list its members, so
    that adding a member may need an edit there (`ListingKind`); production and tests apart. The files
    read for a set are those `EditSites` says name it, a test's by the same rules, and the set's own
    module; never a file a generator writes (`Surveyed.generated`), nor one of `Surveyed.unopened`. Python names
    the set at each place (`PythonListings`). Swift and TypeScript write a member alone (`.post`,
    `"post"`), so a place their readers find (`source_graph.ListingReading`) is attributed to a set
    when its file names the set and every value it lists is one of the set's members: in Swift a case
    name of the set's generated enum or of a hand copy of it, or a case written under one of the set's
    names (`Carrier.post`); in TypeScript a member's value. A place that fits two sets its file
    names, or in Swift also fits every case of an enum that is no set, is left out and counted
    (`Ambiguous`), never guessed. A hand-written declaration of the set (`ListingKind.DECLARATION`) is
    a Swift enum of `String` raw values or a TypeScript type or constant with the set's name and none
    but its members (as `EditSites` recognises one), or a Python class of another module with the set's
    name and none but its members.

    What a site costs when a member is added (`Cost`): it must be edited when it names every member and
    no silent catch-all takes the rest (a default that raises refuses the new member, so the site is
    edited for it); it should be looked at otherwise. The rule is the same for each kind. Whether a
    catch-all is silent or loud is read from its arm (`PythonListings.arm`, `ListingReading.arm`).

    What it cannot see, a sentence each (the gate's tests hold each):
      * A Swift or TypeScript place in a file that does not name the set (it reaches the value through
        a member, `source.naming`): the reader cannot tell which set it is over, so it is not counted.
      * A TypeScript place over another string type whose values all happen to be members of one set
        the file names is attributed to that set: only Swift's enums are checked for a second fit.
      * A comparison outside an `if` chain's condition, a `guard` or `if case`, and a Python run of
        separate `if` statements (no `elif`): no ladder.
      * A Python string compared with a member's value (`kind == "post"`): no member is named.
      * A site that names every member because the set is small (a dict of both members of a set of
        two) must be edited by the rule, whether or not a third would belong.
      * A file of `Surveyed.unopened`: its body is not read at all.
    """

    def __init__(self, production: EditSites, tests: EditSites, surveyed: Surveyed) -> None:
        """`production` and `tests` read the same files with the same readers, each its own files' sites;
        `surveyed` says which files are not opened past their import lines."""
        self.production, self.tests, self.surveyed = production, tests, surveyed

    def opened(self, path: Path) -> bool:
        """Whether the reader opens `path` past its import lines: every file but `Surveyed.unopened`'s."""
        return self.surveyed.opened(path)

    def named_by(self, reading: EditSites, language: Language) -> dict[Path, list[Defined]]:
        """Each file of `language` that `reading` reads and opens, and the sets it names, in order."""
        found: dict[Path, list[Defined]] = {}
        for defined in sorted(reading.sets):
            for path, said in reading.sites[defined].items():
                if said is language and reading.reads(path) and self.opened(path):
                    found.setdefault(path, []).append(defined)
        return found

    @functools.cached_property
    def swift_enums(self) -> tuple[Mapping[Defined, Mapping[str, str]], tuple[SwiftEnum, ...]]:
        """For each set, each Swift case name that stands for one of its members, and its value: the
        cases of every enum of `String` raw values named as the set with none but its members (the
        generated `Components.Schemas.<Set>`, and each hand copy); and every other enum, which a
        `switch` may be over instead."""
        swift, sets = self.tests.swift, self.production
        vocabulary: dict[Defined, dict[str, str]] = {defined: {} for defined in sets.sets}
        others: list[SwiftEnum] = []
        for path in sorted(swift.texts):
            for enum in swift.enums(path):
                if enum.strings and sets.is_copy(enum.name, frozenset(enum.cases.values())):
                    vocabulary[sets.set_named[enum.name]].update(enum.cases)
                else:
                    others.append(enum)
        return vocabulary, tuple(others)

    @functools.cached_property
    def swift_names(self) -> Mapping[Defined, frozenset[str]]:
        """Each set's names in Swift, under which a case may be written: its own, and each alias of it."""
        aliases = self.tests.swift.aliases(SWIFT.generated_sets)
        return {(module, name): frozenset({name, *(a for a, target in aliases.items() if target == name)})
                for module, name in self.production.sets}

    @staticmethod
    def swift_case(written: str) -> tuple[str, str]:
        """A Swift case as written, `post` or `Carrier.post`: the type it is written under (the
        last name before the case's), empty for none, and the case's name."""
        qualifier, _, name = written.rpartition(".")
        return qualifier.rpartition(".")[2], name

    def members_listed(self, language: Language, defined: Defined, listing: Listing) -> frozenset[str] | None:
        """The members of `defined` that `listing` lists, when every value it lists is one; None when
        any is not."""
        if language is Language.TYPESCRIPT:
            values = frozenset(listing.values)
            return values if values <= self.production.sets[defined] else None
        vocabulary = self.swift_enums[0][defined]
        found: set[str] = set()
        for qualifier, name in map(Enumerations.swift_case, listing.values):
            if name not in vocabulary or (qualifier and qualifier not in self.swift_names[defined]):
                return None
            found.add(vocabulary[name])
        return frozenset(found)

    def other_enums(self, language: Language, listing: Listing) -> tuple[str, ...]:
        """The Swift enums that are no set and have a case of every name `listing` writes alone."""
        alone = frozenset(name for qualifier, name in map(Enumerations.swift_case, listing.values) if not qualifier)
        if language is not Language.SWIFT or not alone:
            return ()
        return tuple(sorted({e.name for e in self.swift_enums[1] if alone <= e.cases.keys()}))

    def located(self, language: Language, path: Path) -> tuple[list[Token], list[int]]:
        """`path`'s tokens and their lines, as its language's reader read them."""
        match language:
            case Language.SWIFT:
                return self.production.swift.located(path)
            case _:
                return self.production.typescript.located(path)

    def listings_of(self, language: Language, path: Path) -> list[Listing]:
        """The places `path` lists values, by its language's reader."""
        match language:
            case Language.SWIFT:
                return SwiftListings(*self.located(language, path)).listings()
            case _:
                return TypeScriptListings(*self.located(language, path)).listings()

    def site(self, defined: Defined, path: Path, language: Language, listing: Listing, named: int,
             test: bool) -> Placed:
        return Placed(defined=defined, site=SetSite(
            path=path, line=listing.line, language=language, kind=listing.kind, named=named,
            members=len(self.production.sets[defined]), caught=listing.caught, test=test, values=listing.values))

    def attributed(self, reading: EditSites, language: Language, test: bool) -> Iterator[Placed | Ambiguous]:
        """Every Swift or TypeScript place `reading` reads that lists one set's members, attributed;
        or, fitting two, left out. Then each hand-written declaration of a set."""
        for path, named in self.named_by(reading, language).items():
            declared = list(self.declarations(reading, language, path, named, test))
            own = {(placed.defined, frozenset(placed.site.values)) for placed in declared}
            for listing in self.listings_of(language, path):
                if listing.kind is not ListingKind.BRANCH and len(set(listing.values)) < 2:
                    continue  # one value written twice (`["a", "a"]`) lists no set
                fits = {d: listed for d in named if (listed := self.members_listed(language, d, listing)) is not None}
                enums = self.other_enums(language, listing) if fits else ()
                if len(fits) == 1 and not enums:
                    [(defined, listed)] = fits.items()
                    if (defined, frozenset(listing.values)) not in own:  # a declaration's own list
                        yield self.site(defined, path, language, listing, len(listed), test)
                elif fits:
                    yield Ambiguous(path=path, line=listing.line, kind=listing.kind,
                                    sets=tuple(name for _, name in sorted(fits)), enums=enums)
            yield from declared

    def declarations(self, reading: EditSites, language: Language, path: Path, named: Sequence[Defined],
                     test: bool) -> Iterator[Placed]:
        """Each set of `named` that `path` declares again by hand, in Swift or TypeScript."""
        declared: Mapping[str, frozenset[str]]
        match language:
            case Language.SWIFT:
                mine = frozenset(name for _, name in named) & frozenset(reading.swift.declares(path))
                declared = reading.swift.raw_values(path) if mine else {}
                keywords = frozenset({SWIFT.set_keyword})
            case _:
                surface = reading.typescript.surface(path)
                declared = {name: held - {TYPESCRIPT.generated_sets, name} for name, held in surface.literals.items()}
                keywords = TYPESCRIPT.holding
        for defined in named:
            values = declared.get(defined[1], frozenset())
            if not reading.is_copy(defined[1], values):
                continue
            tokens, lines = self.located(language, path)
            line = next((lines[i] for i in range(len(tokens) - 1)
                         if tokens[i][0] is Lexeme.WORD and tokens[i][1] in keywords and tokens[i][2] == 0
                         and tokens[i + 1][:2] == (Lexeme.WORD, defined[1])), 0)
            listing = Listing(ListingKind.DECLARATION, line, tuple(sorted(values)), None)
            yield self.site(defined, path, language, listing, len(values), test)

    def python_files(self, reading: EditSites, test: bool) -> dict[Path, dict[int, Defined]]:
        """Each Python file `reading` reads that names a closed set, with each expression that names one
        (by its `id`) and the set; in production, each sets module too, naming its own sets by name."""
        found: dict[Path, dict[int, Defined]] = {}
        for (defined, path), uses in reading.python_uses.items():
            if defined in reading.sets and not reading.generated(path) and self.opened(path):
                found.setdefault(path, {}).update({id(use.node): defined for use in uses})
        modules = frozenset() if test else frozenset(module for module, _ in reading.sets)
        for module in sorted(modules & reading.python.texts.keys()):
            tree = reading.python.tree(module)
            own = {name: (m, name) for m, name in reading.sets if m == module}
            for node in ast.walk(tree) if tree is not None else []:
                match node:
                    case ast.Name(id=name) if name in own:
                        found.setdefault(module, {})[id(node)] = own[name]
        return found

    def python_sites(self, reading: EditSites, test: bool) -> Iterator[Placed]:
        """Every place a Python file `reading` reads lists one set's members, and each hand copy."""
        for path, named in self.python_files(reading, test).items():
            tree = reading.python.tree(path)
            if tree is None:
                continue
            for defined, listing in PythonListings(tree, named, reading.members).listings():
                yield self.site(defined, path, Language.PYTHON, listing, len(listing.values), test)
        yield from self.python_declarations(reading, test)

    def python_declarations(self, reading: EditSites, test: bool) -> Iterator[Placed]:
        """Each class, at the top level of a Python module other than the set's, named as a closed set
        and holding none but its members: the set written again by hand."""
        for path in sorted(filter(reading.reads, reading.python.texts)):
            if reading.generated(path) or not self.opened(path):
                continue
            for node in reading.classes(path):
                defined = reading.set_named.get(node.name)
                values = frozenset(v for s in node.body if (v := EditSites.member(s)) is not None)
                if defined is not None and defined[0] != path and reading.is_copy(node.name, values):
                    listing = Listing(ListingKind.DECLARATION, node.lineno, tuple(sorted(values)), None)
                    yield self.site(defined, path, Language.PYTHON, listing, len(values), test)

    @functools.cached_property
    def found(self) -> tuple[Mapping[Defined, tuple[SetSite, ...]], tuple[Ambiguous, ...]]:
        """Every set's sites, production first and in order, and every place left out as ambiguous."""
        sites: dict[Defined, list[SetSite]] = {defined: [] for defined in self.production.sets}
        ambiguous: list[Ambiguous] = []
        for reading, test in ((self.production, False), (self.tests, True)):
            for placed in self.python_sites(reading, test):
                sites[placed.defined].append(placed.site)
            for language in (Language.SWIFT, Language.TYPESCRIPT):
                for found in self.attributed(reading, language, test):
                    match found:
                        case Placed(defined=defined, site=site):
                            sites[defined].append(site)
                        case Ambiguous():
                            ambiguous.append(found)
        return ({defined: tuple(sorted(mine, key=SetSite.order)) for defined, mine in sites.items()},
                tuple(sorted(ambiguous, key=Enumerations.place)))

    @staticmethod
    def place(ambiguous: Ambiguous) -> tuple[Path, int]:
        return ambiguous.path, ambiguous.line

    def costs(self, defined: Defined, test: bool = False) -> Counter[Cost]:
        """How many of `defined`'s sites, in production or in tests, must be edited and should be looked at."""
        return Counter(site.cost() for site in self.found[0][defined] if site.test is test)

    def must_languages(self, defined: Defined) -> frozenset[Language]:
        """The languages of `defined`'s production sites that must be edited."""
        return frozenset(s.language for s in self.found[0][defined] if not s.test and s.cost() is Cost.MUST)

    def unopened(self, defined: Defined) -> list[Path]:
        """The files of `Surveyed.unopened` that name `defined`."""
        return sorted(p for p in self.production.sites[defined] if not self.opened(p))

    def numbers(self) -> EnumerationSites:
        sites, ambiguous = self.found
        production = [s for mine in sites.values() for s in mine if not s.test]
        costs = {defined: self.costs(defined) for defined in sites}
        tested = [self.costs(defined, test=True)[Cost.MUST] for defined in sites]
        must, look = [c[Cost.MUST] for c in costs.values()], [c[Cost.LOOK] for c in costs.values()]
        return EnumerationSites(
            sites=len(production), test_sites=sum(len(mine) for mine in sites.values()) - len(production),
            sets_enumerated=sum(any(not s.test for s in mine) for mine in sites.values()),
            mean_must_edit=Enumerations.mean(must), most_must_edit=max(must, default=0),
            mean_should_look=Enumerations.mean(look), most_should_look=max(look, default=0),
            mean_test_must_edit=Enumerations.mean(tested), most_test_must_edit=max(tested, default=0),
            must_edit_in_more_than_one_language=sum(len(self.must_languages(d)) > 1 for d in sites),
            silent_catch_alls=sum(s.silent() for s in production),
            loud_defaults=sum(s.caught is CatchAll.LOUD for s in production), left_out_as_ambiguous=len(ambiguous),
            sets_named_by_an_unopened_file=sum(bool(self.unopened(d)) for d in sites))

    @staticmethod
    def mean(counts: Sequence[int]) -> float:
        return round(sum(counts) / len(counts), 2) if counts else 0.0

    def rank(self, defined: Defined) -> tuple[int, int, str, Path]:
        costs = self.costs(defined)
        return -costs[Cost.MUST], -costs[Cost.LOOK], defined[1], defined[0]

    def costliest(self) -> list[Defined]:
        """Every set, the costliest to add a member to first: the most production sites that must be
        edited, then the most to look at, then by name."""
        return sorted(self.found[0], key=self.rank)

    def lines(self, defined: Defined) -> Iterator[str]:
        """`defined`'s enumeration sites as `--sites` prints them, with what was left out."""
        sites, ambiguous = self.found
        costs, tested = self.costs(defined), self.costs(defined, test=True)
        by_language = Counter(s.language for s in sites[defined] if not s.test and s.cost() is Cost.MUST)
        split = ", ".join(f"{n} {language}" for language, n in sorted(by_language.items()))
        yield (f"    adding a member: {costs[Cost.MUST]} production sites must be edited ({split or 'none'}), "
               f"{costs[Cost.LOOK]} should be looked at; in tests {tested[Cost.MUST]} and {tested[Cost.LOOK]}")
        yield from (f"      {'test ' if s.test else ''}{s.said()}" for s in sites[defined])
        yield from (f"      left out as ambiguous: {a.said()}" for a in ambiguous if defined[1] in a.sets)
        yield from (f"      left out: {p} names it and is not opened past its import lines ({self.surveyed.why_unopened(p)})"
                    for p in self.unopened(defined))

    def report(self, shown: int) -> Iterator[str]:
        """The `shown` sets that cost the most to add a member to, each with its sites."""
        ranked = self.costliest()
        yield f"closed sets, the costliest to add a member to first ({min(shown, len(ranked))} of {len(ranked)}):"
        for module, name in ranked[:shown]:
            yield f"  {name} ({module})"
            yield from self.lines((module, name))


class Survey:
    """Every component and boundary present in one tree, read and measured."""

    def __init__(self, checkout: Checkout, surveyed: Surveyed) -> None:
        self.checkout, self.surveyed = checkout, surveyed
        self.components, self.boundaries = surveyed.components, surveyed.boundaries
        self.applications = surveyed.applications
        self.parsed: Parsed = {}
        self.lexed: Lexed = {}

    @functools.cached_property
    def present(self) -> Mapping[StrEnum, Component]:
        """The components whose folders hold a file in this tree."""
        listing = self.checkout.files
        return {c.name: c for c in self.components if c.present(listing)}

    @functools.cached_property
    def texts(self) -> Mapping[StrEnum, Mapping[Path, str]]:
        """Each present component's files and their text, read in one pass. Raises `NothingRead`
        for one whose reader reads no file."""
        files = {name: c.files(self.checkout.files) for name, c in self.present.items()}
        read = self.checkout.texts([f for paths in files.values() for f in paths])
        texts = {name: {f: read[f] for f in paths if f in read} for name, paths in files.items()}
        for name, mine in texts.items():
            if not mine:
                component = self.present[name]
                raise NothingRead(f"{name}: {', '.join(component.folders)} hold files, and none of them is "
                                  f"a {component.language} source its reader reads")
        return texts

    @functools.cached_property
    def graphs(self) -> Mapping[StrEnum, Graph]:
        return {name: self.present[name].graph(texts, self.parsed, self.lexed) for name, texts in self.texts.items()}

    @functools.cached_property
    def numbers(self) -> Mapping[StrEnum, Numbers]:
        return {name: self.present[name].numbers(graph) for name, graph in self.graphs.items()}

    @functools.cached_property
    def crossings(self) -> Mapping[StrEnum, frozenset[tuple[Path, Path]]]:
        """Each boundary's dependencies, for each boundary whose two components are present."""
        return {b.name: b.crossing(self.texts[b.importer.name], self.texts[b.imported.name], self.parsed)
                for b in self.boundaries if b.importer.name in self.present and b.imported.name in self.present}

    @functools.cached_property
    def crossed(self) -> Mapping[StrEnum, Crossing]:
        return {name: Crossing(imports=len(edges), files_importing=len({a for a, _ in edges}))
                for name, edges in self.crossings.items()}

    @functools.cached_property
    def edit_sites(self) -> EditSites:
        """Every present component's files, and the Python files of each application's folder no
        component reads, read for edit sites, one reader per language. The readers hold the test files
        too (`tests`), so `test_sites` shares what they have read; a test is no edit site here."""
        texts: dict[Language, dict[Path, str]] = {language: {} for language in Language}
        roots: dict[Language, list[str]] = {language: [] for language in Language}
        for name, component in self.present.items():
            texts[component.language].update(self.texts[name])
            roots[component.language] += component.resolving()
        python = texts[Language.PYTHON]
        python.update(self.checkout.texts(sorted({f for a in self.applications for f in a.files(self.checkout.files)}
                                                 - python.keys())))
        roots[Language.PYTHON] += [a.import_root for a in self.applications]
        production = frozenset(path for mine in texts.values() for path in mine)
        for language, mine in self.tests.items():
            texts[language].update(mine)
        return EditSites(PythonReader(python, tuple(dict.fromkeys(roots[Language.PYTHON])), self.parsed),
                         SwiftReader(texts[Language.SWIFT], lexed=self.lexed),
                         TypeScriptReader(texts[Language.TYPESCRIPT], next(iter(roots[Language.TYPESCRIPT]), "")),
                         self.applications, self.surveyed.generated, scanned=production)

    @functools.cached_property
    def tests(self) -> Mapping[Language, Mapping[Path, str]]:
        """Each language's test files, where `Surveyed.tests` holds them, and their text."""
        held = {path: folders.language for path in self.checkout.files for folders in self.surveyed.tests
                if folders.holds_test(path)}
        read = self.checkout.texts(sorted(held))
        return {language: {path: text for path, text in read.items() if held[path] is language} for language in Language}

    @functools.cached_property
    def test_sites(self) -> EditSites:
        """The closed sets each test file names, read by the rules production's files are read by and
        by the same readers (`edit_sites`), which hold production's files so a test's imports resolve."""
        production = self.edit_sites
        return EditSites(production.python, production.swift, production.typescript, self.applications,
                         self.surveyed.generated,
                         scanned=frozenset(path for mine in self.tests.values() for path in mine))

    @functools.cached_property
    def enumerations(self) -> Enumerations:
        return Enumerations(self.edit_sites, self.test_sites, self.surveyed)

    def document(self) -> Coupling:
        """What the coupling record holds for this tree."""
        sets = self.edit_sites.set_numbers
        return Coupling(readers={c.language: Survey.said(c.reader.__doc__) for c in self.components},
                        components=self.numbers, boundaries=self.crossed, tables=self.edit_sites.table_numbers,
                        closed_sets=sets, enumeration_sites=None if sets is None else self.enumerations.numbers())

    def report(self) -> Iterator[str]:
        """`--sites`: the tables and closed sets with the most edit sites, then the sets that cost the
        most to add a member to."""
        shown = COUPLING.shown_sites
        yield from self.edit_sites.report(shown)
        yield from self.enumerations.report(shown)

    def report_on(self, name: str) -> Iterator[str]:
        """`--sites NAME`: the table or closed set named `name`, its files, and a set's enumeration
        sites. Raises `NotDefined` when no application declares one."""
        yield from self.edit_sites.report_on(name)
        for defined in sorted(d for d in self.edit_sites.sets if d[1] == name):
            yield from self.enumerations.lines(defined)

    @staticmethod
    def said(docstring: str | None) -> str:
        """A docstring's first paragraph, on one line."""
        return " ".join((docstring or "").split("\n\n")[0].split())


class Moved(Frozen):
    """One number a change moved: where, which, from what to what, and what that means."""
    #: A component's, a boundary's or an application's tables' name, or one of `SetsName`.
    where: StrEnum
    title: str
    base: int | float
    head: int | float
    rule: Rule
    verdict: Verdict

    @staticmethod
    def shown(value: int | float, sign: bool = False) -> str:
        return f"{round(value, 4):+}" if sign else f"{round(value, 4)}"

    def change(self) -> str:
        """By how much it moved, and by what share of its base value."""
        delta = self.head - self.base
        share = f", {delta / self.base:+.1%}" if self.base else ""
        return f"{Moved.shown(delta, sign=True)}{share}"

    def line(self) -> str:
        allowed = f" (it may grow {self.rule.tolerance:.0%})" if self.rule.tolerance else ""
        return (f"  {self.title}: {Moved.shown(self.base)} → {Moved.shown(self.head)} ({self.change()})"
                f" — {self.verdict.value}{allowed}")

    @classmethod
    def between(cls, where: StrEnum, base: BaseModel, head: BaseModel) -> Iterator[Moved]:
        """Each number that differs between two instances of one model, judged by its field's rule."""
        was, now = base.model_dump(), head.model_dump()
        for name, field in type(head).model_fields.items():
            rule = Rule.of(field)
            if rule is not None and was[name] != now[name]:
                yield cls(where=where, title=field.title or name, base=was[name], head=now[name], rule=rule,
                          verdict=rule.judge(was[name], now[name]))


class Cause:
    """What a change did, named, for the numbers it made fail."""

    @staticmethod
    def named(what: str, items: Sequence[str]) -> Iterator[str]:
        """`what`, then the first `COUPLING.named` of `items` and how many more there are; nothing for none."""
        if items:
            yield f"  {what} ({len(items)}):"
            yield from (f"    {item}" for item in items[:COUPLING.named])
        if len(items) > COUPLING.named:
            yield f"    and {len(items) - COUPLING.named} more"

    @staticmethod
    def of(base: Graph, head: Graph) -> Iterator[str]:
        """The dependencies the change added, those inside a cycle group first; then, for each cycle
        group that is new or grew, the files that joined it."""
        group_of = {f: g for g in head.cycle_groups for f in g}
        added = sorted(head.dependencies - base.dependencies)
        inside = {(a, b) for a, b in added if a in group_of and group_of[a] == group_of.get(b)}
        yield from Cause.named("dependencies the change added", [
            *(f"{a} → {b} (inside a cycle group)" for a, b in added if (a, b) in inside),
            *(f"{a} → {b}" for a, b in added if (a, b) not in inside)])
        for group in head.cycle_groups:
            was = max((g for g in base.cycle_groups if set(g) & set(group)), key=len, default=())
            joined = sorted(set(group) - set(was))
            said = f"a cycle group of {len(was)}, now {len(group)}" if was else f"a new cycle group of {len(group)}"
            yield from Cause.named(f"files that joined {said}", joined)


class Gate:
    """A change, compared: the tree it started from against the working tree."""

    def __init__(self, base: Survey, head: Survey) -> None:
        self.base, self.head = base, head

    def component(self, name: StrEnum) -> tuple[list[Moved], list[str]]:
        """What moved in one component present on both sides, and, if anything fails, its cause."""
        before, after = self.base.graphs[name], self.head.graphs[name]
        common = frozenset(before.edges) & frozenset(after.edges)
        moved = [*Moved.between(name, SharedReach(reach=before.reach_among(common)),
                                SharedReach(reach=after.reach_among(common))),
                 *Moved.between(name, self.base.numbers[name], self.head.numbers[name])]
        if not any(m.verdict is Verdict.FAILS for m in moved):
            return moved, []
        return moved, [f"  ({len(common)} files on both sides)", *Cause.of(before, after)]

    def boundary(self, name: StrEnum) -> tuple[list[Moved], list[str]]:
        """What moved across one boundary present on both sides, and, if anything fails, what was
        added across it."""
        moved = list(Moved.between(name, self.base.crossed[name], self.head.crossed[name]))
        if not any(m.verdict is Verdict.FAILS for m in moved):
            return moved, []
        added = sorted(self.head.crossings[name] - self.base.crossings[name])
        return moved, list(Cause.named("dependencies the change added across it", [f"{a} → {b}" for a, b in added]))

    def report(self) -> tuple[list[str], list[Moved]]:
        """The lines to print, per component and boundary, and every number that moved."""
        lines: list[str] = []
        moved: list[Moved] = []
        for c in self.head.components:
            at_base, at_head = c.name in self.base.present, c.name in self.head.present
            if at_base != at_head:
                lines.append(f"{c.name}: skipped, absent {'in the working tree' if at_base else 'at the base'}")
            if at_base and at_head:
                mine, why = self.component(c.name)
                lines += [f"{c.name}:", *(m.line() for m in mine), *why] if mine else []
                moved += mine
        for b in self.head.boundaries:
            if b.name in self.base.crossed and b.name in self.head.crossed:
                mine, why = self.boundary(b.name)
                lines += [f"boundary {b.name}:", *(m.line() for m in mine), *why] if mine else []
                moved += mine
        before, after = self.base.edit_sites, self.head.edit_sites
        for tables in (a.tables for a in self.head.applications if a.tables is not None):
            at_base, at_head = tables.name in before.table_numbers, tables.name in after.table_numbers
            if at_base != at_head:
                lines.append(f"{tables.name}: skipped, absent {'in the working tree' if at_base else 'at the base'}")
            if at_base and at_head:
                mine, sites = self.tables(tables)
                lines += [f"{tables.name}:", *(m.line() for m in mine), *sites] if mine or sites else []
                moved += mine
        if before.set_numbers is not None and after.set_numbers is not None:
            mine = list(Moved.between(SetsName.ALL, before.set_numbers, after.set_numbers))
            sites = list(Gate.sites_changed(Gate.set_sites(before), Gate.set_sites(after)))
            lines += [f"{SetsName.ALL}:", *(m.line() for m in mine), *sites] if mine or sites else []
            moved += mine
            mine = list(Moved.between(SetsName.ENUMERATIONS, self.base.enumerations.numbers(),
                                      self.head.enumerations.numbers()))
            failing = any(m.verdict is Verdict.FAILS for m in mine)
            why = list(Cause.named("silent catch-alls the change added", self.catch_alls_added())) if failing else []
            lines += [f"{SetsName.ENUMERATIONS}:", *(m.line() for m in mine), *why] if mine else []
            moved += mine
        left_out = [f"{name} {n.references_left_out}" for name, n in self.head.numbers.items()
                    if n.references_left_out is not None]
        lines += [f"references left out as ambiguous, not guessed: {', '.join(left_out)}"] if left_out else []
        return lines, moved

    def catch_alls_added(self) -> list[str]:
        """The production sites with a silent catch-all that only the working tree has, each as `--sites`
        says it, with its set: the two trees' sites compared by file, set, kind and values, never by line."""
        was = {s.identity(name) for (_, name), mine in self.base.enumerations.found[0].items()
               for s in mine if not s.test and s.silent()}
        return [f"{s.said()} ({name})" for (_, name), mine in sorted(self.head.enumerations.found[0].items())
                for s in mine if not s.test and s.silent() and s.identity(name) not in was]

    def tables(self, tables: Tables) -> tuple[list[Moved], list[str]]:
        """What moved for one application's tables present on both sides; the statements outside the
        repositories the change added and removed, over those tables; and the sites it added and
        removed."""
        before, after = self.base.edit_sites, self.head.edit_sites
        common = before.named(tables) & after.named(tables)
        moved = [*Moved.between(tables.name, Gate.shared(before, tables, common), Gate.shared(after, tables, common)),
                 *Moved.between(tables.name, before.table_numbers[tables.name], after.table_numbers[tables.name])]
        return moved, [*Gate.statements_changed(before, after, tables, common),
                       *Gate.sites_changed(Gate.table_sites(before, tables, common),
                                           Gate.table_sites(after, tables, common))]

    @staticmethod
    def shared(sites: EditSites, tables: Tables, common: frozenset[str]) -> SharedTables:
        """One side's counts over the tables `common` to both."""
        return SharedTables(statement_pairs=len(sites.statements(tables, common)),
                            pairs_outside_repositories=len(sites.outside(tables, common)))

    @staticmethod
    def statements_changed(before: EditSites, after: EditSites, tables: Tables,
                           common: frozenset[str]) -> Iterator[str]:
        """The (table, file) pairs outside the repositories that build a statement on a table `common`
        to both sides: those only the working tree has, then those only the base has, each with what
        its file does with the table on that side."""
        was, now = before.statements(tables, common), after.statements(tables, common)
        for what, mine, other, sites in (("added", now, was, after), ("removed", was, now, before)):
            yield from Cause.named(f"statements outside the repositories the change {what}",
                                   [f"{t} in {p} ({sites.said(tables, t, p)})" for t, p in sorted(mine - other)])

    @staticmethod
    def table_sites(sites: EditSites, tables: Tables,
                    common: frozenset[str]) -> dict[tuple[str, Path], tuple[int, str]]:
        """Each site of one application's tables, as the gate names it and in its order: a file
        outside the repositories of a table on both sides (where a statement fails) first, each with
        what it does with the table."""
        named: dict[tuple[str, Path], tuple[int, str]] = {}
        for table, path in sites.all_sites(tables, sites.named(tables)):
            if tables.in_repositories(path):
                named[(table, path)] = (2, f"{table} in {path}")
            elif table in common:
                named[(table, path)] = (0, f"{table} in {path} (outside its repositories: "
                                           f"{sites.said(tables, table, path)})")
            else:
                named[(table, path)] = (1, f"{table} in {path} (outside its repositories, a table on one side "
                                           f"only: {sites.said(tables, table, path)})")
        return named

    @staticmethod
    def set_sites(sites: EditSites) -> dict[tuple[str, Path], tuple[int, str]]:
        return {(name, path): (0, f"{name} in {path}") for (module, name) in sites.sets
                for path in sites.sites[(module, name)]}

    @staticmethod
    def sites_changed(was: Mapping[tuple[str, Path], tuple[int, str]],
                      now: Mapping[tuple[str, Path], tuple[int, str]]) -> Iterator[str]:
        """The sites only `now` has, then those only `was` has, each named, in order."""
        for what, mine, other in (("added", now, was), ("removed", was, now)):
            yield from Cause.named(f"edit sites the change {what}",
                                   [line for _, line in sorted(mine[k] for k in mine.keys() - other.keys())])

    @staticmethod
    def verdict(moved: Sequence[Moved]) -> tuple[list[str], int]:
        """The closing lines, and the exit status: 1 when any number fails."""
        failed = [f"{m.where} {m.title} ({m.change()})" for m in moved if m.verdict is Verdict.FAILS]
        rewarded = [f"{m.where} {m.title} fell by {Moved.shown(m.base - m.head)} ({m.change()})"
                    for m in moved if m.verdict is Verdict.REWARDED]
        better = [f"  better: {'; '.join(rewarded)}"] if rewarded else []
        if failed:
            return [f"✗ coupling gate FAILS: {'; '.join(failed)}", *better], 1
        if not moved:
            return ["✓ coupling gate passes: no number moved"], 0
        return ["✓ coupling gate passes: no gated number got worse past its rule", *better], 0


class Stored:
    """The record and its schema, as the working tree makes them, and whether the files hold that: the
    caller writes them, never this module."""

    def __init__(self, tree: RepoTree, surveyed: Surveyed, record: str, schema: str) -> None:
        """`record` and `schema`: the two files' paths from the repository's root."""
        self.tree, self.surveyed, self.record, self.schema = tree, surveyed, record, schema

    def rendered(self) -> tuple[Written, ...]:
        """Each file's text as the working tree makes it; the schema's `$id` is its file's name."""
        document = Survey(Checkout(self.tree), self.surveyed).document().model_dump(mode="json", exclude_none=True)
        schema = self.surveyed.record().model_json_schema()
        schema["$id"] = pathlib.PurePosixPath(self.schema).name
        return (Written(path=self.record, text=json.dumps(document, indent=2, ensure_ascii=False) + "\n"),
                Written(path=self.schema, text=json.dumps(schema, indent=2, ensure_ascii=False) + "\n"))

    def stale(self) -> list[str]:
        """The files whose text is not what the working tree makes, or that are missing."""
        found: list[str] = []
        for written in self.rendered():
            on_disk = self.tree.root / written.path
            if not on_disk.is_file() or on_disk.read_text(encoding="utf-8") != written.text:
                found.append(written.path)
        return found


class Cli:
    """`--write | --check | --base [REF] | --sites [NAME]`, answered as text for the caller to print and the
    files for it to write."""

    @staticmethod
    def main(argv: Sequence[str], repository: Repository, surveyed: Surveyed, keeping: Keeping,
             schema: str) -> Answer:
        """Answer the command line.

        Args:
            argv: The arguments.
            repository: The repository measured.
            surveyed: What the gate reads of it.
            keeping: Its record's path and the command that writes it again.
            schema: The record's schema's path, from the repository's root.

        Returns:
            What was said, the exit code, and with `--write` the two files to write.
        """
        ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
        mode = ap.add_mutually_exclusive_group(required=True)
        mode.add_argument("--write", action="store_true", help=f"write {keeping.record} and {schema}")
        mode.add_argument("--check", action="store_true", help="write nothing; exit 1 when either is stale")
        mode.add_argument("--base", nargs="?", const="", metavar="REF",
                          help="compare the working tree with REF (none: where HEAD's change started)")
        mode.add_argument("--sites", nargs="?", const="", metavar="NAME",
                          help=f"print the {COUPLING.shown_sites} tables and closed sets with the most edit sites, or "
                               "those named NAME, with their files and what each does with a table")
        args = ap.parse_args(argv)
        tree = RepoTree(repository.root, repository.renames)
        stored = Stored(tree, surveyed, keeping.record, schema)
        try:
            if args.write:
                written = stored.rendered()
                return Answer(code=0, said="\n".join(f"wrote {each.path}" for each in written), writes=written)
            if args.check:
                return Cli.check(stored, keeping)
            if args.sites is not None:
                survey = Survey(Checkout(tree), surveyed)
                return Answer(code=0, said="\n".join(survey.report_on(args.sites) if args.sites else survey.report()))
            return Cli.gate(tree, args.base, repository, surveyed)
        except (NoBase, NothingRead, NotDefined) as refused:
            return Answer(code=2, said=f"✗ coupling: {refused}")

    @staticmethod
    def check(stored: Stored, keeping: Keeping) -> Answer:
        stale = stored.stale()
        lines = [f"STALE {path}: not what the tree makes now" for path in stale]
        if stale:
            return Answer(code=1, said="\n".join([*lines, f"rewrite with: {keeping.lock_in}"]))
        return Answer(code=0, said=f"✓ {stored.record} and {stored.schema} are what the tree makes")

    @staticmethod
    def gate(tree: RepoTree, ref: str, repository: Repository, surveyed: Surveyed) -> Answer:
        """Compare the working tree with `ref`, or with where HEAD's change started when it is empty."""
        base = tree.resolve(ref) if ref else ChangeBase(tree, repository.base).of_commit()
        if base is None:
            return Answer(code=2, said=f"✗ coupling: {ref} names no commit here")
        said = "" if ref else " (where HEAD's change started)"
        lines, moved = Gate(Survey(Checkout(tree, base), surveyed), Survey(Checkout(tree), surveyed)).report()
        closing, status = Gate.verdict(moved)
        return Answer(code=status, said="\n".join([f"coupling gate: {base[:12]}{said} → the working tree", *lines,
                                                   *closing]))


class Read(Checkout):
    """The files the tree read, handed to the coupling numbers as their checkout: they read no file again."""

    def __init__(self, texts: Mapping[str, str]) -> None:
        """Hold what was read.

        Args:
            texts: Each file's text, by its path from the repository's root.
        """
        self.read = texts
        self.files = tuple(sorted(texts))

    def texts(self, paths: Sequence[str]) -> dict[str, str]:
        return {path: self.read[path] for path in paths if path in self.read}


class CouplingArea(Area):
    """The coupling numbers of each component the repository names; none when it names none."""
    name: ClassVar[str] = "coupling"

    def measure(self, tree: Tree) -> list[Measured]:
        """Read each named component's dependency graph.

        Args:
            tree: The tree read.

        Returns:
            Each number of each component whose folders hold a file read.
        """
        given = tree.settings.components
        if not given:
            return []
        names = StrEnum("Components", [(each.name, each.name) for each in given])
        components = [CouplingArea.component(each, names(each.name)) for each in given]
        survey = Survey(Read(tree.texts), Surveyed(components=tuple(components)))
        survey.parsed.update(tree.trees)
        out = []
        for name, numbers in survey.numbers.items():
            held = numbers.model_dump(exclude={"language"}, exclude_none=True)
            out += [Measured(name=f"{self.name}.{name}.{field}", total=value, metric=Numbers.metrics.get(field))
                    for field, value in held.items() if isinstance(value, (int, float))]
        return out

    @staticmethod
    def component(given: ComponentSetting, name: StrEnum) -> Component:
        """Make a component of the coupling numbers from the repository's setting.

        Args:
            given: The setting.
            name: Its name, as a member of the repository's set of components.

        Returns:
            The component, of its language's kind (`COMPONENTS`), which takes of the setting what it reads.

        Raises:
            BadSettings: When the coupling numbers have no reader for its language.
        """
        kind = COMPONENTS.get(given.language)
        if kind is None:
            raise BadSettings(f"component {given.name}: the coupling numbers read {', '.join(sorted(COMPONENTS))}, "
                              f"not {given.language}")
        return kind(name=name, **given.model_dump(exclude={"name", "language"}))


if __name__ == "__main__":
    sys.exit(CouplingArea().main(sys.argv[1:]))
