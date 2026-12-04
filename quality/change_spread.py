"""WHAT ONE CHANGE COST: how far it spread, what it introduced, and every place it had to edit only because a
thing was added.

The owner, 2026-11-25, approving the mail-headers restoration (docs/plans/mail-headers.md): "we
also want to measure shotgun surgery on this PR". `tools/ci/quality/coupling_metrics.py` measures coupling as a state of
the tree. This measures one change: the tree it started from against its head, read with the readers the other
tools read the tree with, as a scorecard a person reads in a minute. It prints and gates nothing, and
`ci-local.sh` does not run it. What it found is in docs/architecture/change-amplification.md, "What one change
costs, measured 2026-11-25".

    prototypes/server/.venv/bin/python -m tools.ci.quality.change_spread                         # the working tree's change
    prototypes/server/.venv/bin/python -m tools.ci.quality.change_spread --head REF [--base REF]  # a commit's
    prototypes/server/.venv/bin/python -m tools.ci.quality.change_spread ... --json               # the same, as JSON
    prototypes/server/.venv/bin/python -m tools.ci.quality.change_spread ... --history 0          # no yardstick

THE BASE is found as `tools/ci/readers/change_base.py` finds it. With no `--head`, the change is the working tree since its
fork point (`ChangeBase.fork_point`), as `tools/ci/generators/regen.py` and `tools/ci/suites/tests_for.py` take it. With `--head`, it
starts where that commit's change did (`ChangeBase.of_commit`): a merge at its first parent, a lane not yet
merged at its merge-base with the branch it came from. A lane already merged has no such base: name it with
`--base`.

1. HOW FAR IT SPREAD (`Classes`). Each file the change added, changed or deleted is one `FileClass`, decided in
this order, at the side that holds it: a file a generator of `tools/ci/generators/regen.py` writes (GENERATED, counted apart:
nobody edits it); code by `minimum_set.SourceRule`, a TEST where that rule says so and SOURCE written by hand
otherwise; prose, a `.md` file or anything under `docs/` (DOCS); data a check holds the tree to (BOOKKEEPING):
a file a Python test or tool names by its path, whole or by a tail of two parts or more, read as
`tools/ci/suites/tests_for.py` reads the paths a test names (`tests_for.Named`), so goldens, vectors no generator writes,
hand-kept lists and pins, derived from the checks and never listed here; and data no check names (UNCHECKED:
settings, locks, fixtures, images). The generators are today's: a file whose generator came after a past change
counts as generated in it. A file's area is the suite of `tools/ci/suites/tests_for.py` whose code holds it, else
`prototypes/<component>`, its top folder, or the root; its language is the suite language whose code it is.

2. WHAT IT INTRODUCED (`Introductions`), read from what the two trees declare (`Declared`): each table
(`coupling_metrics.EditSites`); each column of a table present on both sides (`column_audit.Tables`); each
closed set, and each member of a set present on both sides (`EditSites`); each field of a model of the
definitions document present on both sides (`tools/openapi/node-openapi.json`, which `tools/ci/generators/definitions.py`
writes: what a device seals and signs, and the web reads); each source file the change added by hand (a module).

3. WHAT EACH COST AT THE HEAD (`Costs`), with the readers the coupling gate measures with: a new table's files by
what each does with it (`coupling_metrics.TableUses`), its repositories apart; a new set's enumeration sites, and
for a new member the sites of its set that must be edited to add one (`coupling_metrics.Enumerations`), which
name every member and so the new one, by language; a field's files in each language, by its name alone.

4. REGISTRATIONS (`Registrations`): the places a change touched only because a thing was added, where nothing
about the place's own behaviour changed: a hand-kept list the new thing had to join, a `match` or `switch` that
had to gain a case, the set declared again in another language. A registration is an ENTRY the change added to
a place that was there at its base, on a line the change added, that names an introduced thing and brings no
other new name with it. One entry that names two things (a field of one name on two models) is a
registration of each, and one place in the total. The places and their entries:

  * Python (`PythonSide`): a tuple, list or set literal (its elements; a type's arguments, `dict[str, Widget]`,
    an assignment's targets, and the values of an assignment to as many targets are none); a dict literal (its keys: the value is the entry's payload, a reason
    or a verdict, and is not read); a `match` (the values its cases compare with); a `StrEnum` class other than
    the set's own (its members' lines). An entry names a thing when one of its names (a `Name`, a dotted
    `Attribute`, a string with no space) is the thing's: a table's class or table name, and `table.column` for
    its columns; a set's class, its members `Set.MEMBER` and their values; a field's name as a string; a
    module's path, a tail of it of two parts or more, or its dotted name. Every other name of the entry must be
    in the file at its base.
  * Swift and TypeScript (`TokenSide`): each place `source_graph.ListingReading` reads (a `switch`, an array, a
    dictionary or an object literal, an `if` chain), its values the entries; and each enum, type or constant of
    string values, its cases or literals the entries. A Swift case names a member or a field by the generator's
    idiomatic name for its value (`read_write` is `readWrite`), written alone or under the set's name; a
    TypeScript string or key by its value.
  * A JSON data file no generator writes (`JsonRegistrations`): an object (its keys) or a list (its strings),
    the place identified by its path from the document's root (`$.capabilities`). A key or a string names a
    thing as a TypeScript string does.

A declaration (an enum class, enum, type or constant) is a place of a set only when it is a copy of it, as
`coupling_metrics.EditSites.is_copy` rules: it holds something, and no value that is not the set's
(`Thing.copied`). A constant whose values gain a member's value (`{fax: "fax"}`) is no copy of the set. Any other
place names a set or a member by its value alone (a string, a key, a Swift case, as Python's `Set.MEMBER` does
not) only when every one of its entries is a value of the set, as `coupling_metrics.Enumerations` attributes a
place (`Thing.listed`): an object's property named as a new member's value (`{ as: "browser", browser: … }` for
a set `BrowserRole` that has `browser`) is no place of the set.

A place was there at the base when the base file holds one of the same shape (and, for a `match`, the same
subject; for an enum or a declaration, the same name) that shares with it more than half of its own entries (one
of one, two of three; `Overlap`). A TypeScript array that is a declaration's own list is counted once, as the
declaration.

What it cannot see, a sentence each (`tools/ci/tests/test_change_spread.py`, `UNSEEN`, holds each):
  * A dict whose VALUE names the thing and whose key does not: the key is the entry (a test's pin
    `{"InboxMessage": ["recipients"]}`, whose key was new and whose list was new).
  * A list the change wrote, or one that was empty at the base: no place at the base to join.
  * Names passed as a call's arguments or keywords (`Edges.each(..., "a", "b")`), and a Python `if`/`elif` rung.
  * A field a class gains to hold one of each (`ToolContext.message_recipients`), or an attribute its
    `__init__` sets (`self.recipients = …`): a class body is no place.
  * An entry that brings another new name with it (`(Widget, NEW_REASON)`).
  * A Swift case written under another name of the set (an alias), and any Swift string: the Swift reader
    blanks strings.
  * A data file that is not JSON (TOML, text, JSON lines), and a file of `coupling_metrics.UNOPENED`, which is
    listed and never read.
  * A thing is matched by its name as written, not through imports: another thing of the same name, written
    into a list by the same change, is taken for it. So is a word that names another thing of the same
    vocabulary: a connector's capability `recipients` is the field `recipients`.

5. THE YARDSTICK (`Recent`). Beside the change's own numbers, their medians over recent history, and the share of
recent changes at or below each: the last `--history` merges along the base branch's first parents (`History`),
each measured from its first parent by this program, less those that change no Python, Swift or TypeScript file
and those over `WIDEST` files, as the page counted commits before (docs/architecture/change-amplification.md,
"From history"). A lane that merged the base in to catch up and was then moved forward onto it leaves that
catch-up on the chain, and nothing in the history tells it from a lane merged in: it is counted, and what it
measures is the base's work arriving.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import fnmatch
import functools
import json
import pathlib
import statistics
import sys
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar, NamedTuple, assert_never

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter

from tools.ci.readers.change_base import BASE_REF, ChangeBase, NoBase
from tools.ci.quality.column_audit import Database, Tables, Tree
from tools.ci.quality.coupling_metrics import (APPLICATIONS, GENERATED, NAMED, UNOPENED, WEB, Cost, Defined, EditSites, PythonListings,
                                               SetSite, Survey, UseKind)
from tools.ci.quality.minimum_set import PRODUCT_ROOTS, SourceRule
from tools.ci.readers.repo_tree import ChangeKind, Renamed, RepoTree
from tools.ci.generators.regen import DEFINITIONS_DOCUMENT
from tools.ci.readers.source_graph import (TS_HOLDING, Checkout, Lexeme, Listing, ListingKind, Path, PythonReader, SwiftListings,
                                           SwiftReader, Token, TypeScriptListings, TypeScriptReader)
from tools.ci.root import REPO
from tools.ci.suites.tests_for import PYTHON_ROOTS, SUITES, Language, Named, SuiteName

THIS = "tools/ci/quality/change_spread.py"
#: The area of a file directly in the repository's root.
ROOT_AREA = "(root)"
#: What makes a file prose, and a data file whose registrations are read.
DOCS_SUFFIX, DOCS_FOLDER = ".md", "docs/"
JSON_SUFFIX = ".json"
#: A JSON document, as data foreign to this program: parsed, then walked by its shape (`JsonRegistrations`).
JSON: TypeAdapter[JsonValue] = TypeAdapter(JsonValue)
#: A change over this many files is left out of the yardstick, as the page left out such commits.
WIDEST = 200
#: How many recent merges the yardstick reads, and how many processes read them.
HISTORY = 200
WORKERS = 4
#: The Swift keyword a set is declared again with, and the marks that join the words of a value (`read_write`).
SWIFT_ENUM = "enum"
WORD_JOINS = ("-", ".")
#: The folders of the tools' suite, where a Python file is a check whatever its name.
TOOLS = next(s for s in SUITES if s.name is SuiteName.TOOLS).code
#: How long a Swift or TypeScript place's line may be, shown as its name.
SHOWN_LINE = 72
#: How wide a scorecard row's title is, and what it says of its number.
TITLE, SAID = 42, 40


class Touch(StrEnum):
    """What the change did to one file."""
    ADDED = "added"
    CHANGED = "changed"
    DELETED = "deleted"


class FileClass(StrEnum):
    """What one file a change touched is, in the order the scorecard shows them; `Classes.kind` decides them in
    the module docstring's order (1)."""
    SOURCE = "source written by hand"
    TEST = "tests"
    GENERATED = "written by a generator of tools/ci/generators/regen.py"
    BOOKKEEPING = "bookkeeping kept by hand"
    DOCS = "docs"
    UNCHECKED = "data no check names"

    def of(self, measured: Measured) -> int:
        """How many files of this class the change touched."""
        return len(measured.spread.of(self))


class Count(StrEnum):
    """The numbers of a change besides its files, each compared with the yardstick."""
    AREAS_BY_SOURCE = "areas, by hand-written source"
    AREAS = "areas, by every file"
    LANGUAGES_BY_SOURCE = "languages, by hand-written source"
    LANGUAGES = "languages, by every file"
    INTRODUCED = "things introduced"
    REGISTRATIONS = "registrations"

    def of(self, measured: Measured) -> int:
        spread = measured.spread
        match self:
            case Count.AREAS_BY_SOURCE:
                return len(spread.areas(FileClass.SOURCE))
            case Count.AREAS:
                return len(spread.areas())
            case Count.LANGUAGES_BY_SOURCE:
                return len(spread.languages(FileClass.SOURCE))
            case Count.LANGUAGES:
                return len(spread.languages())
            case Count.INTRODUCED:
                return len(measured.introduced)
            case Count.REGISTRATIONS:
                return len(measured.places())
            case _:
                assert_never(self)


#: Every number the scorecard compares with the yardstick, in its order.
NUMBERS: tuple[FileClass | Count, ...] = (*FileClass, *Count)


class ThingKind(StrEnum):
    """What kind of thing a change introduced (`Introductions`)."""
    TABLE = "table"
    COLUMN = "column"
    SET = "closed set"
    MEMBER = "member"
    FIELD = "field"
    MODULE = "module"


class Shape(StrEnum):
    """What a Python place is, and so what its entries are (`PythonSide.places`): a tuple, list or set literal's
    elements; a dict literal's keys; the values a `match`'s cases compare with; a `StrEnum` class's members.
    Two places are one only when their shapes are."""
    SEQUENCE = "sequence"
    MAPPING = "mapping"
    MATCH = "match"
    ENUM = "enum"


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Touched(Frozen):
    """One file the change touched: what it did to it, what the file is, its area and its language."""
    path: Path
    touch: Touch
    file: FileClass
    area: str
    language: Language | None  # None: a file in none of the three languages


class Spread(Frozen):
    """How far a change spread: every file it touched."""
    touched: tuple[Touched, ...]

    def of(self, file: FileClass) -> list[Touched]:
        return [t for t in self.touched if t.file is file]

    def areas(self, file: FileClass | None = None) -> tuple[str, ...]:
        """The areas of the files of class `file`, or of every file when None."""
        return tuple(sorted({t.area for t in self.touched if file is None or t.file is file}))

    def languages(self, file: FileClass | None = None) -> tuple[Language, ...]:
        """The languages of the files of class `file`, or of every file when None."""
        return tuple(sorted({t.language for t in self.touched if t.language is not None
                             and (file is None or t.file is file)}))

    def counted(self) -> bool:
        """Whether the yardstick counts it: it changes a Python, Swift or TypeScript file, and no more than
        `WIDEST` files."""
        return any(t.language is not None for t in self.touched) and len(self.touched) <= WIDEST


class Leaf(NamedTuple):
    """One name a Python expression writes: a dotted name as code, or a string with no space."""
    text: str
    quoted: bool


class Thing(Frozen):
    """One thing a change introduced, and every way a place may write it."""
    kind: ThingKind
    name: str
    home: Path
    #: The dotted names Python writes it with, each matched against the end of a name (`models.Widget`).
    dotted: tuple[tuple[str, ...], ...] = ()
    #: The strings that are it, in any language, and the starts of those that are a part of it (`table.`).
    texts: tuple[str, ...] = ()
    prefixes: tuple[str, ...] = ()
    #: The Swift cases that are it, and the names a case of it may be written under (`Set.case`).
    cases: tuple[str, ...] = ()
    qualifiers: tuple[str, ...] = ()
    #: For a closed set or a member, every member's value of the set at the head: a declaration is a copy of the
    #: set, and so a place of it, only when every value it holds is one of these (`copied`).
    members: tuple[str, ...] = ()

    def said(self) -> str:
        return f"{self.kind} {self.name}"

    def copied(self, values: frozenset[str]) -> bool:
        """Whether a declaration holding `values` is this set, or this member's set, written again by hand, as
        `coupling_metrics.EditSites.is_copy` rules: it holds something, and nothing that is not the set's."""
        return bool(values) and values <= frozenset(self.members)

    def listed(self, values: frozenset[str]) -> bool:
        """Whether a place whose entries are `values`, each written alone by its value (a string, a key, a Swift
        case), may be this set's or this member's set's, as `coupling_metrics.Enumerations` attributes a place: it
        lists something, and every value is a member's, as its value or as the generator's Swift case. A thing
        of no set (a table, a field, a module) is listed in any place."""
        if not self.members:
            return True
        spelt = frozenset(self.members) | frozenset(map(Spellings.camel, self.members))
        return bool(values) and values <= spelt

    def in_python(self, leaf: Leaf) -> bool:
        """Whether a name or a string a Python expression writes is this thing."""
        if leaf.quoted:
            return self.in_text(leaf.text)
        parts = tuple(leaf.text.split("."))
        return any(parts[-len(name):] == name for name in self.dotted)

    def in_swift(self, written: str) -> bool:
        """Whether a Swift case as written (`apple`, `SourceProvider.apple`) is this thing."""
        qualifier, _, case = written.rpartition(".")
        named = qualifier.rpartition(".")[2]
        return case in self.cases and (not named or named in self.qualifiers)

    def in_text(self, value: str) -> bool:
        """Whether a string, in any language, or a TypeScript key is this thing."""
        return value in self.texts or value.startswith(self.prefixes)


class Registration(Frozen):
    """One place the change edited only because a thing was added: where, what list or branch it is, and
    which thing put it there."""
    path: Path
    line: int
    kind: ListingKind
    place: str
    thing: str
    language: Language | None  # None: a JSON data file

    def said(self) -> str:
        return f"{self.path}:{self.line}  {self.kind} {self.place}"

    def order(self) -> tuple[str, Path, int, str]:
        return self.thing, self.path, self.line, self.place

    def where(self) -> tuple[Path, int, str]:
        """The place it is, whichever thing put it there: one entry may name two things (a field of one name on
        two models), and is one edit."""
        return self.path, self.line, self.place


class Measured(Frozen):
    """One change, measured: how far it spread, what it introduced and its registrations."""
    base: str
    head: str | None  # None: the working tree
    spread: Spread
    introduced: tuple[Thing, ...]
    registrations: tuple[Registration, ...]
    #: Files of `coupling_metrics.UNOPENED` the change touched: listed, their text never read.
    unopened: tuple[Path, ...]

    def of(self, thing: Thing) -> list[Registration]:
        return [r for r in self.registrations if r.thing == thing.said()]

    def places(self) -> frozenset[tuple[Path, int, str]]:
        """Every place registered, once however many things put it there: what the registrations count."""
        return frozenset(r.where() for r in self.registrations)

    def heads(self) -> str:
        """The head, as the scorecard names it."""
        return "the working tree" if self.head is None else self.head[:12]


class SiteFile(Frozen):
    """One file, or one place in it, that names a new thing at the head, and what it does there."""
    path: Path
    line: int | None  # None: the file, not one place in it
    language: Language
    said: str
    apart: bool  # in the table's repositories, or in a test


class ThingSites(Frozen):
    """What one thing cost at its head: the files or places that name it."""
    thing: str
    summary: str
    apart: str  # what a site set apart is: "its repositories", "a test"
    sites: tuple[SiteFile, ...]


class Yardstick(Frozen):
    """The same numbers over recent history: each number's value in each change counted."""
    ref: str
    read: int
    values: dict[FileClass | Count, tuple[int, ...]]

    @property
    def counted(self) -> int:
        return len(next(iter(self.values.values()), ()))

    def median(self, number: FileClass | Count) -> float:
        return statistics.median(self.values[number]) if self.values[number] else 0.0

    def at_or_below(self, number: FileClass | Count, value: int) -> float:
        """The share of the changes counted whose `number` is at most `value`."""
        mine = self.values[number]
        return sum(v <= value for v in mine) / len(mine) if mine else 0.0


class Scorecard(Frozen):
    """What `tools/ci/quality/change_spread.py` prints."""
    measured: Measured
    sites: tuple[ThingSites, ...] = ()
    yardstick: Yardstick | None = None


class Schema(BaseModel):
    """One entry of the definitions document's schemas, as far as this reads it: a model's fields. A closed set
    has none. The document is pydantic's JSON Schema, so the fields' values are foreign, and not read."""
    model_config = ConfigDict(frozen=True, extra="ignore")
    properties: dict[str, JsonValue] = Field(default_factory=dict)


class Components(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")
    schemas: dict[str, Schema]


class Document(BaseModel):
    """`tools/openapi/node-openapi.json`, as far as this reads it."""
    model_config = ConfigDict(frozen=True, extra="ignore")
    components: Components


class Unknown(Exception):
    """A `--base` or `--head` that names no commit here."""


class NamedToday(Checkout):
    """A tree's files under the names they have today. A commit from before a folder was renamed
    (`repo_tree.Renamed`) lists them by the names it kept, and `RepoTree.read_all` reads them there, so a file
    is the same file on both sides of the rename."""

    @functools.cached_property
    def files(self) -> tuple[Path, ...]:
        return tuple(Renamed.today(p) for p in super().files)


class Sides:
    """The two trees a change is read from: the commit it started at, and its head, a commit or the working
    tree (`head` None)."""

    def __init__(self, tree: RepoTree, base: str, head: str | None) -> None:
        self.tree, self.base, self.head = tree, base, head
        self.before, self.after = NamedToday(tree, base), NamedToday(tree, head)

    def touched(self) -> list[tuple[Path, Touch]]:
        """Every file the change touched, and what it did; a rename is the old path deleted and the new
        added. A file of a folder that was renamed whole is one file, under today's name: changed."""
        if self.head is None:
            done: dict[Path, set[Touch]] = {}
            for path, touch in self.working():
                done.setdefault(Renamed.today(path), set()).add(touch)
            return sorted((p, Touch.CHANGED if len(did) > 1 else next(iter(did))) for p, did in done.items())
        before, after = frozenset(self.before.files), frozenset(self.after.files)
        return [(p, Sides.touch(p in before, p in after)) for p in self.tree.changed(self.base, self.head, ())]

    @staticmethod
    def touch(before: bool, after: bool) -> Touch:
        if before and after:
            return Touch.CHANGED
        return Touch.ADDED if after else Touch.DELETED

    def working(self) -> Iterator[tuple[Path, Touch]]:
        for change in self.tree.since(self.base):
            match change.kind:
                case ChangeKind.ADDED | ChangeKind.COPIED:
                    yield change.path, Touch.ADDED
                case ChangeKind.DELETED:
                    yield change.path, Touch.DELETED
                case ChangeKind.MODIFIED | ChangeKind.TYPE | ChangeKind.UNMERGED:
                    yield change.path, Touch.CHANGED
                case ChangeKind.RENAMED:
                    yield str(change.was), Touch.DELETED
                    yield change.path, Touch.ADDED
                case _:
                    assert_never(change.kind)

    def holding(self, touch: Touch) -> tuple[Checkout, str | None]:
        """The side that holds a file the change did `touch` to, and its commit (None for the working tree):
        the base for a file it deleted, the head for any other."""
        return (self.before, self.base) if touch is Touch.DELETED else (self.after, self.head)


class Checks:
    """The data files a check holds one side to: those a Python test, or a Python file of the tools, names by its
    path (`tests_for.Named`). Found by `git grep` for each file's name, then read."""

    def __init__(self, tree: RepoTree, checkout: Checkout, sha: str | None) -> None:
        self.tree, self.checkout, self.sha = tree, checkout, sha
        self.rule = SourceRule(tree.root)

    def named(self, paths: Sequence[Path]) -> frozenset[Path]:
        """The paths of `paths` a check names."""
        if not paths:
            return frozenset()
        patterns = [part for p in paths for part in ("-e", pathlib.PurePosixPath(p).name)]
        found = self.tree.grep(["-l", "-F", *patterns, *([self.sha] if self.sha else []), "--", "*.py"])
        hits = [line.partition(":")[2] if self.sha else line for line in found.splitlines()]
        checks = [p for p in hits if self.rule.is_test(p) or p.startswith(TOOLS)]
        named = frozenset(n for text in self.checkout.texts(checks).values() for n in Named.of(text))
        return frozenset(p for p in paths if Named.names(named, p))


class Classes:
    """What each file a change touched is (`FileClass`), its area and its language."""

    def __init__(self, sides: Sides) -> None:
        self.sides = sides
        self.rule = SourceRule(sides.tree.root)

    def spread(self, touched: Sequence[tuple[Path, Touch]]) -> Spread:
        kinds = {(p, t): self.kind(p, code) for (p, t), code in self.code_without_suffix(touched).items()}
        checked: set[tuple[Path, Touch]] = set()
        for touch in Touch:
            checkout, sha = self.sides.holding(touch)
            data = [p for p, t in touched if t is touch and kinds[(p, t)] is FileClass.BOOKKEEPING]
            checked |= {(p, touch) for p in Checks(self.sides.tree, checkout, sha).named(data)}
        return Spread(touched=tuple(
            Touched(path=p, touch=t, area=Classes.area(p), language=Classes.language(p),
                    file=Classes.settled(kinds[(p, t)], (p, t) in checked)) for p, t in touched))

    def code_without_suffix(self, touched: Sequence[tuple[Path, Touch]]) -> dict[tuple[Path, Touch], bool | None]:
        """For each file whose name does not say whether it is code (no suffix, no Dockerfile), whether its text
        is a script, by its shebang (`SourceRule.is_code`), read at the side that holds it; None for the rest."""
        found: dict[tuple[Path, Touch], bool | None] = {(p, t): None for p, t in touched}
        for touch in Touch:
            unsaid = [p for p, t in touched if t is touch and Classes.unsaid(p)]
            for path, text in self.sides.holding(touch)[0].texts(unsaid).items():
                found[(path, touch)] = text.encode("utf-8").startswith(SourceRule.SHEBANG)
        return found

    @staticmethod
    def unsaid(path: Path) -> bool:
        p = pathlib.PurePosixPath(path)
        return not p.suffix and p.name != SourceRule.DOCKERFILE

    def kind(self, path: Path, code_without_suffix: bool | None) -> FileClass:
        """Every class but UNCHECKED, which a BOOKKEEPING file no check names becomes (`settled`)."""
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in GENERATED):
            return FileClass.GENERATED
        if self.rule.is_code(path) if code_without_suffix is None else code_without_suffix:
            return FileClass.TEST if self.rule.is_test(path) else FileClass.SOURCE
        if path.endswith(DOCS_SUFFIX) or path.startswith(DOCS_FOLDER):
            return FileClass.DOCS
        return FileClass.BOOKKEEPING

    @staticmethod
    def settled(file: FileClass, checked: bool) -> FileClass:
        return FileClass.UNCHECKED if file is FileClass.BOOKKEEPING and not checked else file

    @staticmethod
    def area(path: Path) -> str:
        """The suite whose code holds `path`; else `prototypes/<component>`, its top folder, or the root."""
        suite = next((s for s in SUITES if path.startswith(s.code)), None)
        if suite is not None:
            return suite.name.value
        parts = pathlib.PurePosixPath(path).parts
        if parts[0] in PRODUCT_ROOTS and len(parts) > 2:
            return SourceRule.top_folder(path)
        return parts[0] if len(parts) > 1 else ROOT_AREA

    @staticmethod
    def language(path: Path) -> Language | None:
        return next((language for language in Language if language.is_code(path)), None)


class Declared:
    """What one tree declares that a change can introduce: its tables, their names and columns; its closed sets
    and their members; the definitions document's models and their fields."""

    #: The modules of a models package (`coupling_metrics.Tables.models`): the node's, a module to each database
    #: and one of what every table shares, since 2026-11-29. A tree from before keeps them in one `models.py`,
    #: and a change is read across that day, so each side is read in whichever form it has.
    MODEL_MODULES: ClassVar[tuple[str, ...]] = ("base", "mirror", "directory", "spool")
    #: The node's closed sets were declared in `types.py` until 2026-12-01, when that file was split and they
    #: went to `enums.py` (by way of `domains.py`, for that day's commits). A tree from before is read from the
    #: file it had, as the sets file it was, so a set is the same set on both sides of that day.
    SETS_BEFORE: ClassVar[Mapping[str, str]] = MappingProxyType({
        "prototypes/node/node/enums.py": "prototypes/node/node/types.py"})

    def __init__(self, checkout: Checkout) -> None:
        tree = Tree(pathlib.Path())
        kept = [a.tables.models for a in APPLICATIONS if a.tables]
        one_file = {models: f"{models}.py" for models in kept}
        modules = sorted({a.sets for a in APPLICATIONS} | set(one_file.values())
                         | {f"{models}/{name}.py" for models in kept for name in self.MODEL_MODULES})
        self.texts = dict(checkout.texts([*modules, DEFINITIONS_DOCUMENT, *self.SETS_BEFORE.values()]))
        for now, before in self.SETS_BEFORE.items():
            if now not in self.texts and before in self.texts:
                self.texts[now] = self.texts[before]
        #: Each database's models module in this tree, and the module of what every table shares: the package's
        #: where this tree has it, else the one file its application kept.
        node = one_file[next(models for models in kept if tree.every_table.as_posix().startswith(models + "/"))]
        self.models = {database: path if (path := tree.models(database).as_posix()) in self.texts else node
                       for database in Database}
        self.shared = shared if (shared := tree.every_table.as_posix()) in self.texts else node
        python = PythonReader({m: self.texts[m] for m in modules if m in self.texts},
                              [a.import_root for a in APPLICATIONS])
        self.sites = EditSites(python, SwiftReader({}), TypeScriptReader({}, WEB))

    @functools.cached_property
    def tables(self) -> Mapping[Defined, str]:
        """Each table, and its name in its database."""
        found: dict[Defined, str] = {}
        for module, name in self.sites.tables:
            [node] = [c for c in self.sites.classes(module) if c.name == name]
            found[(module, name)] = next((v for s in node.body if EditSites.assigned(s) == "__tablename__"
                                          and (v := EditSites.member(s)) is not None), name)
        return found

    @functools.cached_property
    def columns(self) -> Mapping[Defined, frozenset[str]]:
        """Each table's columns as the column audit reads them, for each table it reads."""
        found: dict[Defined, frozenset[str]] = {}
        for database, models in self.models.items():
            if models in self.texts and self.shared in self.texts:
                read = Tables.of_text(database, self.texts[models], self.texts[self.shared], Tree(pathlib.Path()))
                found |= {(models, name): frozenset(columns) for name, columns in read.columns.items()}
        return found

    @functools.cached_property
    def fields(self) -> Mapping[str, tuple[str, ...]]:
        """Each model of the definitions document, and its fields; none when this tree has no document."""
        text = self.texts.get(DEFINITIONS_DOCUMENT)
        if text is None:
            return {}
        schemas = Document.model_validate_json(text).components.schemas
        return {name: tuple(schema.properties) for name, schema in schemas.items() if schema.properties}


class Spellings:
    """How each thing is written: the words of its names."""

    @staticmethod
    def camel(value: str) -> str:
        """The Swift generator's idiomatic name for a value (`read_write` is `readWrite`)."""
        for join in WORD_JOINS:
            value = value.replace(join, "_")
        first, *rest = value.split("_")
        return first + "".join(word[:1].upper() + word[1:] for word in rest)

    @staticmethod
    def module(path: Path) -> tuple[str, ...]:
        """A module's path, each tail of it of two parts or more, and its dotted name under each import root."""
        parts = pathlib.PurePosixPath(path).parts
        tails = ["/".join(parts[at:]) for at in range(len(parts) - 1)]
        dotted = [name for root in PYTHON_ROOTS if (name := PythonReader.name_under(path, root)) is not None]
        return tuple(dict.fromkeys([*tails, *dotted]))


class Introductions:
    """What a change introduced, read from what the two trees declare (`Declared`)."""

    def __init__(self, before: Declared, after: Declared) -> None:
        self.before, self.after = before, after

    def things(self, modules: Sequence[Path]) -> tuple[Thing, ...]:
        """Every thing introduced; `modules`, the source files the change added by hand."""
        return (*self.tables(), *self.columns(), *self.sets(), *self.members(), *self.fields(),
                *(Thing(kind=ThingKind.MODULE, name=p, home=p, texts=Spellings.module(p)) for p in modules))

    def tables(self) -> Iterator[Thing]:
        for (module, name), table in sorted(self.after.tables.items()):
            if (module, name) not in self.before.tables:
                columns = sorted(self.after.columns.get((module, name), ()))
                yield Thing(kind=ThingKind.TABLE, name=name, home=module, texts=(name, table), prefixes=(f"{table}.",),
                            dotted=((name,), *((name, c) for c in columns)))

    def columns(self) -> Iterator[Thing]:
        for (module, name), table in sorted(self.after.tables.items()):
            was, now = self.before.columns.get((module, name)), self.after.columns.get((module, name))
            if (module, name) in self.before.tables and was is not None and now is not None:
                for column in sorted(now - was):
                    yield Thing(kind=ThingKind.COLUMN, name=f"{table}.{column}", home=module,
                                dotted=((name, column),), texts=(f"{table}.{column}", f"{name}.{column}"))

    def sets(self) -> Iterator[Thing]:
        for (module, name), members in sorted(self.after.sites.members.items()):
            if (module, name) not in self.before.sites.members:
                yield Thing(kind=ThingKind.SET, name=name, home=module, qualifiers=(name,),
                            dotted=((name,), *((name, m) for m in members)), texts=(name, *members.values()),
                            cases=tuple(Spellings.camel(v) for v in members.values()), members=tuple(members.values()))

    def members(self) -> Iterator[Thing]:
        for (module, name), members in sorted(self.after.sites.members.items()):
            was = self.before.sites.members.get((module, name), {})
            for member, value in members.items() if (module, name) in self.before.sites.members else ():
                if member not in was:
                    yield Thing(kind=ThingKind.MEMBER, name=f"{name}.{member}", home=module, dotted=((name, member),),
                                texts=(value,), cases=(Spellings.camel(value),), qualifiers=(name,),
                                members=tuple(members.values()))

    def fields(self) -> Iterator[Thing]:
        for model, fields in sorted(self.after.fields.items()):
            was = self.before.fields.get(model, ())
            for field in fields if model in self.before.fields else ():
                if field not in was:
                    yield Thing(kind=ThingKind.FIELD, name=f"{model}.{field}", home=DEFINITIONS_DOCUMENT,
                                texts=(field,), cases=(Spellings.camel(field),))


class PythonPlace(NamedTuple):
    """One place a Python file lists things (`PythonSide.places`), and its kind in the enumeration sites' words
    (`source_graph.ListingKind`): a literal is a table, a `match` a branch, an enum class a declaration."""
    shape: Shape
    kind: ListingKind
    node: ast.expr | ast.stmt
    entries: tuple[ast.expr | ast.stmt, ...]
    #: What must be the same at the base: a `match`'s subject, an enum's name; empty for a literal.
    key: str
    #: An enum class's members' values, what makes it a copy of a set or not; None for a place that is no
    #: declaration.
    values: frozenset[str] | None = None
    #: Its entries' values when every entry is a string (`("gmail", "slack")`), which a set's member may be named
    #: by alone (`Thing.listed`); None when any entry is not.
    strings: frozenset[str] | None = None


class PythonSide:
    """One side of a Python file: its syntax tree, the places it lists things, what each stands under, and every
    name it writes."""

    def __init__(self, path: Path, text: str) -> None:
        self.tree = PythonReader({path: text}, ()).tree(path)
        self.parents: dict[ast.AST, tuple[ast.AST, str, int]] = {}
        for parent in ast.walk(self.tree) if self.tree is not None else ():
            for field, value in ast.iter_fields(parent):
                for index, child in enumerate(PythonReader.listed(value)):
                    match child:
                        case ast.AST():
                            self.parents[child] = (parent, field, index)

    @functools.cached_property
    def leaves(self) -> frozenset[Leaf]:
        """Every name and string the file's code writes."""
        return frozenset(PythonSide.leaves_of(self.tree)) if self.tree is not None else frozenset()

    @staticmethod
    def leaves_of(node: ast.AST) -> Iterator[Leaf]:
        """The names `node` writes: a name or a dotted name whole, a string with no space."""
        dotted = PythonSide.dotted(node)
        if dotted is not None:
            yield Leaf(dotted, False)
            return
        match node:
            case ast.Constant(value=str(text)) if text and text.split() == [text]:
                yield Leaf(text, True)
            case _:
                for child in ast.iter_child_nodes(node):
                    yield from PythonSide.leaves_of(child)

    @staticmethod
    def dotted(node: ast.AST) -> str | None:
        """`a.b.c` for a name or a chain of attributes on one; None for anything else."""
        match node:
            case ast.Name(id=name):
                return name
            case ast.Attribute(value=value, attr=attr):
                outer = PythonSide.dotted(value)
                return None if outer is None else f"{outer}.{attr}"
        return None

    def places(self, own: frozenset[str]) -> Iterator[PythonPlace]:
        """Every place the file lists things; `own`, the sets this file declares, whose classes are no place. A
        tuple that is a type's arguments (`dict[str, Widget]`) or names an assignment's targets lists nothing."""
        for node in ast.walk(self.tree) if self.tree is not None else ():
            match node:
                case ast.Tuple(ctx=ast.Store()) | ast.List(ctx=ast.Store()):
                    continue
                case ast.Tuple() if self.typed(node) or self.parallel(node):
                    continue
                case ast.Tuple(elts=elts) | ast.List(elts=elts) | ast.Set(elts=elts):
                    yield PythonPlace(Shape.SEQUENCE, ListingKind.TABLE, node, tuple(elts), "",
                                      strings=PythonSide.strings(elts))
                case ast.Dict(keys=keys):
                    held = tuple(k for k in keys if k is not None)
                    yield PythonPlace(Shape.MAPPING, ListingKind.TABLE, node, held, "", strings=PythonSide.strings(held))
                case ast.Match(subject=subject, cases=cases):
                    compared = tuple(v for c in cases for v in PythonListings.compared(c.pattern))
                    yield PythonPlace(Shape.MATCH, ListingKind.BRANCH, node, compared, ast.dump(subject),
                                      strings=PythonSide.strings(compared))
                case ast.ClassDef(name=name, bases=bases, body=body) if any(map(EditSites.is_strenum, bases)) \
                        and name not in own:
                    members = tuple(s for s in body if EditSites.assigned(s) is not None)
                    values = frozenset(v for s in members if (v := EditSites.member(s)) is not None)
                    yield PythonPlace(Shape.ENUM, ListingKind.DECLARATION, node, members, name, values)

    @staticmethod
    def strings(entries: Sequence[ast.expr]) -> frozenset[str] | None:
        """The entries' values when every one is a string; None when any is not."""
        found = [text for entry in entries for text in PythonSide.string(entry)]
        return frozenset(found) if len(found) == len(entries) else None

    @staticmethod
    def string(entry: ast.expr) -> tuple[str, ...]:
        match entry:
            case ast.Constant(value=str(text)):
                return (text,)
        return ()

    def typed(self, node: ast.Tuple) -> bool:
        """Whether a tuple is a subscript's index: a type's arguments, or a key of two parts."""
        match self.parents.get(node):
            case (ast.Subscript(), "slice", _):
                return True
        return False

    def parallel(self, node: ast.Tuple) -> bool:
        """Whether a tuple is the values of an assignment to as many targets (`a, b = x, y`): two values, no list."""
        match self.parents.get(node):
            case (ast.Assign(targets=[ast.Tuple() | ast.List()]), "value", _):
                return True
        return False

    def label(self, place: PythonPlace) -> str:
        """What list or branch a place is: the name it is assigned to with each dict key it stands under
        (`EXEMPTIONS[Database.MIRROR]`), under the classes and functions around it; a `match` by its subject; an
        enum by its name."""
        match place.node:
            case ast.Match(subject=subject):
                return f"match {ast.unparse(subject)} in {self.scope(place.node) or 'the module'}"
            case ast.ClassDef(name=name):
                return ".".join(filter(None, (self.scope(place.node), name)))
        keys: list[str] = []
        at: ast.AST = place.node
        while at in self.parents:
            parent, field, index = self.parents[at]
            match parent, field:
                case (ast.Assign(targets=[target, *_]) | ast.AnnAssign(target=target)), "value":
                    return ".".join(filter(None, (self.scope(parent), ast.unparse(target) + "".join(reversed(keys)))))
                case ast.Dict(keys=held), "values" if held[index] is not None:
                    keys.append(f"[{ast.unparse(held[index])}]")
            at = parent
        return f"a literal in {self.scope(place.node) or 'the module'}"

    def scope(self, node: ast.AST) -> str:
        """The classes and functions around `node`, outermost first (`PersonalTypes`); empty at the top."""
        around: list[str] = []
        at = node
        while at in self.parents:
            at = self.parents[at][0]
            match at:
                case ast.ClassDef(name=outer) | ast.FunctionDef(name=outer) | ast.AsyncFunctionDef(name=outer):
                    around.append(outer)
        return ".".join(reversed(around))


class Lines:
    """The lines a change added to a file, by a diff of its two texts."""

    @staticmethod
    def added(before: str, after: str) -> frozenset[int]:
        """The head's lines, from 1, that the base does not have where they stand."""
        matcher = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
        return frozenset(line + 1 for tag, _, _, start, end in matcher.get_opcodes() if tag in ("replace", "insert")
                         for line in range(start, end))

    @staticmethod
    def touches(node: ast.expr | ast.stmt, added: frozenset[int]) -> bool:
        return any(line in added for line in range(node.lineno, (node.end_lineno or node.lineno) + 1))


class PythonRegistrations:
    """The registrations in one Python file the change changed (the module's docstring, 4)."""

    def __init__(self, things: Sequence[Thing], path: Path, before: str, after: str) -> None:
        self.things, self.path = things, path
        self.before, self.after = PythonSide(path, before), PythonSide(path, after)
        self.added = Lines.added(before, after)
        #: The sets declared in this file whose members the change added: their own classes are no place.
        self.own = frozenset(t.name.partition(".")[0] for t in things if t.home == path)

    def found(self) -> Iterator[Registration]:
        base = list(self.before.places(self.own))
        for place in self.after.places(self.own):
            fresh = [e for e in place.entries if self.names(place, e) and Lines.touches(e, self.added)]
            was = PythonRegistrations.counterpart(place, base) if fresh else None
            for entry in fresh if was is not None else ():
                if ast.dump(entry) not in was:
                    yield from (Registration(path=self.path, line=entry.lineno, kind=place.kind,
                                             place=self.after.label(place), thing=t.said(), language=Language.PYTHON)
                                for t in self.names(place, entry))

    def names(self, place: PythonPlace, entry: ast.AST) -> list[Thing]:
        """The things `entry` names, when every other name it brings is in the file at the base (`named`)."""
        leaves = list(PythonSide.leaves_of(entry))
        new = [leaf for leaf in leaves if leaf not in self.before.leaves]
        if not all(any(t.in_python(leaf) for t in self.things) for leaf in new):
            return []
        return [t for t in self.things if PythonRegistrations.named(t, place, leaves)]

    @staticmethod
    def named(thing: Thing, place: PythonPlace, leaves: Sequence[Leaf]) -> bool:
        """Whether an entry of `place` whose names are `leaves` is `thing`: by a name written as code
        (`Set.MEMBER`, `Widget`), or by its value alone (a string) in a place that may be its set's
        (`Thing.listed`); in an enum class, only as a member of a set it is a copy of (`Thing.copied`)."""
        by_name = any(not leaf.quoted and thing.in_python(leaf) for leaf in leaves)
        by_value = any(leaf.quoted and thing.in_python(leaf) for leaf in leaves)
        if place.values is not None:
            return (by_name or by_value) and thing.copied(place.values)
        return by_name or (by_value and thing.listed(place.strings or frozenset()))

    @staticmethod
    def counterpart(place: PythonPlace, base: Sequence[PythonPlace]) -> frozenset[str] | None:
        """The entries of the place at the base that this one is (the module's docstring, 4); None for none."""
        return Overlap.best(frozenset(map(ast.dump, place.entries)),
                            [frozenset(map(ast.dump, other.entries)) for other in base
                             if other.shape is place.shape and other.key == place.key])


class Overlap:
    """Which place at the base a place at the head is."""

    @staticmethod
    def best(mine: frozenset[str], theirs: Sequence[frozenset[str]]) -> frozenset[str] | None:
        """Of `theirs`, the one sharing the most entries with `mine`, and more than half of its own (one of one,
        two of three); None when none does. A pair sharing one entry (`(Old.A, now)` and `(New.B, now)`) is
        two places."""
        found, shared = None, 0
        for other in theirs:
            overlap = len(mine & other)
            if overlap > shared and 2 * overlap > len(other):
                found, shared = other, overlap
        return found


class TokenPlace(NamedTuple):
    """One place a Swift or TypeScript file lists values: a listing, or a declaration's cases."""
    kind: ListingKind
    line: int
    label: str
    #: Each entry as written (a case, a string, a key), and the value it stands for (a Swift case's raw value).
    entries: Mapping[str, str]
    key: str  # a declaration's name; empty for a listing
    #: A declaration's values, what makes it a copy of a set or not; None for a listing.
    values: frozenset[str] | None = None


class Read(NamedTuple):
    """What a `Reading` read of one file: its tokens and the line of each, the places `ListingReading` finds, and
    each set of values the file declares by hand, each entry as written with the value it stands for."""
    tokens: list[Token]
    lines: list[int]
    listings: list[Listing]
    declared: dict[str, dict[str, str]]


class Reading(ABC):
    """How a file of one language other than Python is read for places, and how a thing is written in it."""
    language: ClassVar[Language]
    #: The keywords a set of values is declared again with, and the one a declaration is shown with when its
    #: keyword is not found.
    declaring: ClassVar[frozenset[str]]
    shown: ClassVar[str]

    @abstractmethod
    def read(self, path: Path, text: str) -> Read:
        """`text` as `path`, read with the language's readers in `tools/ci/readers/source_graph.py`."""

    @abstractmethod
    def names(self, thing: Thing, written: str) -> bool:
        """Whether an entry as written is `thing`."""

    @abstractmethod
    def bare(self, written: str) -> str:
        """An entry as written, without the type it may be written under: the value `Thing.listed` reads."""


class SwiftReading(Reading):
    """A Swift file: its strings blanked, a case's name as written (`apple`, `SourceProvider.apple`), and each
    enum's cases with their raw values."""
    language: ClassVar[Language] = Language.SWIFT
    declaring: ClassVar[frozenset[str]] = frozenset({SWIFT_ENUM})
    shown: ClassVar[str] = SWIFT_ENUM

    def read(self, path: Path, text: str) -> Read:
        swift = SwiftReader({path: text})
        tokens, lines = swift.located(path)
        return Read(tokens, lines, SwiftListings(tokens, lines).listings(),
                    {e.name: dict(e.cases) for e in swift.enums(path) if e.cases})

    def names(self, thing: Thing, written: str) -> bool:
        return thing.in_swift(written)

    def bare(self, written: str) -> str:
        return written.rpartition(".")[2]


class TypeScriptReading(Reading):
    """A TypeScript file: its strings kept, a value as its string or its key, and each type's or constant's
    literals."""
    language: ClassVar[Language] = Language.TYPESCRIPT
    declaring: ClassVar[frozenset[str]] = TS_HOLDING
    shown: ClassVar[str] = "type"

    def read(self, path: Path, text: str) -> Read:
        typescript = TypeScriptReader({path: text}, WEB)
        tokens, lines = typescript.located(path)
        return Read(tokens, lines, TypeScriptListings(tokens, lines).listings(),
                    {n: {v: v for v in held} for n, held in typescript.surface(path).literals.items() if held})

    def names(self, thing: Thing, written: str) -> bool:
        return thing.in_text(written)

    def bare(self, written: str) -> str:
        return written


class TokenSide:
    """One side of a Swift or TypeScript file: the places it lists values, read with `source_graph`'s readers."""

    def __init__(self, reading: Reading, path: Path, text: str) -> None:
        self.reading, self.lines = reading, text.splitlines()
        self.read = reading.read(path, text)
        own = {frozenset(cases) for cases in self.read.declared.values()}
        self.places = [*(TokenPlace(listing.kind, listing.line, self.shown(listing.line), {v: v for v in listing.values}, "")
                         for listing in self.read.listings if frozenset(listing.values) not in own),
                       *(TokenPlace(ListingKind.DECLARATION, line, f"{keyword} {name}", cases, name,
                                    frozenset(cases.values()))
                         for name, cases in self.read.declared.items() for keyword, line in [self.declared_at(name)])]

    def shown(self, line: int) -> str:
        """A place's line, as its name: `static let order: [SourceKind] = [`."""
        said = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""
        return said if len(said) <= SHOWN_LINE else said[:SHOWN_LINE - 1] + "…"

    def declared_at(self, name: str) -> tuple[str, int]:
        """The keyword that declares `name` (`enum`, `type`, `const`), and its line; the reading's own keyword
        and 0 when no such pair is found."""
        tokens = self.read.tokens
        for at in range(len(tokens) - 1):
            (kind, word, _), following = tokens[at], tokens[at + 1]
            if kind is Lexeme.WORD and word in self.reading.declaring and following[:2] == (Lexeme.WORD, name):
                return word, self.read.lines[at]
        return self.reading.shown, 0


class TokenRegistrations:
    """The registrations in one Swift or TypeScript file the change changed (the module's docstring, 4)."""

    def __init__(self, things: Sequence[Thing], reading: Reading, path: Path, before: str, after: str) -> None:
        self.things, self.reading, self.path = things, reading, path
        self.before, self.after = TokenSide(reading, path, before), TokenSide(reading, path, after)

    def found(self) -> Iterator[Registration]:
        for place in self.after.places:
            fresh = {written: value for written, value in place.entries.items() if self.names(place, written, value)}
            was = Overlap.best(frozenset(place.entries), [frozenset(other.entries) for other in self.before.places
                                                         if other.kind is place.kind and other.key == place.key]) \
                if fresh else None
            for written, value in fresh.items() if was is not None else ():
                if written not in was:
                    yield from (Registration(path=self.path, line=place.line, kind=place.kind, place=place.label,
                                             thing=t.said(), language=self.reading.language)
                                for t in self.names(place, written, value))

    def names(self, place: TokenPlace, written: str, value: str) -> list[Thing]:
        """The things an entry is: as written, or by the value it stands for (a Swift case's raw value); in a
        declaration, only a set it is a copy of (`Thing.copied`); in any other place, only one that may be its
        set's (`Thing.listed`): Swift and TypeScript write a member by its value alone."""
        listed = frozenset(map(self.reading.bare, place.entries))
        return [t for t in self.things if (self.reading.names(t, written) or t.in_text(value))
                and (t.listed(listed) if place.values is None else t.copied(place.values))]


class Registrations:
    """Every registration of a change: in each code file it changed, written by hand and opened, read at both
    sides (`PythonRegistrations`, `TokenRegistrations`)."""

    def __init__(self, things: Sequence[Thing]) -> None:
        self.things = tuple(things)

    @staticmethod
    def read(touched: Sequence[Touched]) -> list[Touched]:
        """The files whose two sides are read: changed and opened; code written by hand in a language, or a JSON
        data file no generator writes."""
        return [t for t in touched if t.touch is Touch.CHANGED and t.path not in UNOPENED and (
            (t.file in (FileClass.SOURCE, FileClass.TEST) and t.language is not None)
            or (t.file in (FileClass.BOOKKEEPING, FileClass.UNCHECKED) and t.path.endswith(JSON_SUFFIX)))]

    def of(self, sides: Sides, touched: Sequence[Touched]) -> tuple[Registration, ...]:
        if not self.things:
            return ()
        read = Registrations.read(touched)
        paths = [t.path for t in read]
        before, after = sides.before.texts(paths), sides.after.texts(paths)
        found = {r for t in read if t.path in before and t.path in after
                 for r in self.in_file(t.language, t.path, before[t.path], after[t.path])}
        return tuple(sorted(found, key=Registration.order))

    def in_file(self, language: Language | None, path: Path, before: str, after: str) -> list[Registration]:
        """One file's registrations, read by its language's reader; a JSON data file, which is in none, by
        `JsonRegistrations`."""
        match language:
            case Language.PYTHON:
                found = PythonRegistrations(self.things, path, before, after).found()
            case Language.SWIFT:
                found = TokenRegistrations(self.things, SwiftReading(), path, before, after).found()
            case Language.TYPESCRIPT:
                found = TokenRegistrations(self.things, TypeScriptReading(), path, before, after).found()
            case None:
                found = JsonRegistrations(self.things, path, before, after).found()
            case _:
                assert_never(language)
        return list(found)


class JsonRegistrations:
    """The registrations in one JSON data file the change changed: a key it added to an object, or a string it
    added to a list, where the base held an object or a list with something in it at the same path from the
    document's root (`$.capabilities`). The key or the string is the entry; a list's objects are not walked
    into. A file that is not one JSON document fails loudly: only `.json` files are read."""

    def __init__(self, things: Sequence[Thing], path: Path, before: str, after: str) -> None:
        self.things, self.path = things, path
        self.lines, self.added = after.splitlines(), sorted(Lines.added(before, after))
        self.before, self.after = JSON.validate_json(before), JSON.validate_json(after)
        #: The added lines an entry was found on already: the next entry of the same word is on a later one.
        self.taken: set[int] = set()

    def found(self) -> Iterator[Registration]:
        yield from self.walk(self.before, self.after, "$")

    def walk(self, before: JsonValue, after: JsonValue, where: str) -> Iterator[Registration]:
        """The entries added under `where`, in the document's order, each object both sides hold walked into by
        its key."""
        match before, after:
            case dict(), dict():
                for key, value in after.items():
                    if key in before:
                        yield from self.walk(before[key], value, f"{where}.{key}")
                    elif before:
                        yield from self.entry(key, where, frozenset(after))
            case list(), list() if before:
                held = frozenset(str(value) for value in after if JsonRegistrations.text(value))
                for value in after:
                    if JsonRegistrations.text(value) and value not in before:
                        yield from self.entry(str(value), where, held)

    @staticmethod
    def text(value: JsonValue) -> bool:
        match value:
            case str():
                return True
        return False

    def entry(self, word: str, where: str, held: frozenset[str]) -> Iterator[Registration]:
        """`word`, added under `where` beside `held`, for each thing it is, on the first added line that writes it
        and no entry took."""
        line = next((n for n in self.added if n not in self.taken and json.dumps(word) in self.lines[n - 1]), 0)
        self.taken.add(line)
        yield from (Registration(path=self.path, line=line, kind=ListingKind.TABLE, place=where, thing=t.said(),
                                 language=None) for t in self.things if t.in_text(word) and t.listed(held))


class Measure:
    """One change measured: its spread, what it introduced and its registrations. Its sites at the head are
    `Costs`', read only for the change a scorecard is printed for."""

    def __init__(self, tree: RepoTree, base: str, head: str | None) -> None:
        self.sides = Sides(tree, base, head)

    def measured(self) -> Measured:
        spread = Classes(self.sides).spread(self.sides.touched())
        added = [t.path for t in spread.touched if t.file is FileClass.SOURCE and t.touch is Touch.ADDED]
        things = Introductions(Declared(self.sides.before), Declared(self.sides.after)).things(added)
        return Measured(base=self.sides.base, head=self.sides.head, spread=spread, introduced=things,
                        registrations=Registrations(things).of(self.sides, spread.touched),
                        unopened=tuple(sorted(t.path for t in spread.touched if t.path in UNOPENED)))

    @staticmethod
    def one(job: tuple[str, str, str]) -> Measured:
        """One change of the yardstick, `(root, base, head)`: what a worker process runs."""
        root, base, head = job
        return Measure(RepoTree(pathlib.Path(root)), base, head).measured()


class Costs:
    """What each thing a change introduced costs at its head, read with the coupling gate's readers (`Survey`)."""

    def __init__(self, survey: Survey) -> None:
        self.survey = survey

    def of(self, things: Sequence[Thing]) -> tuple[ThingSites, ...]:
        return tuple(sites for thing in things if (sites := self.thing(thing)) is not None)

    def thing(self, thing: Thing) -> ThingSites | None:
        """A thing's sites; None for a column or a module, whose cost is their registrations alone."""
        match thing.kind:
            case ThingKind.TABLE:
                return self.table(thing)
            case ThingKind.SET:
                return self.enumerated(thing, (thing.home, thing.name), every=True)
            case ThingKind.MEMBER:
                return self.enumerated(thing, (thing.home, thing.name.partition(".")[0]), every=False)
            case ThingKind.FIELD:
                return self.field(thing)
            case ThingKind.COLUMN | ThingKind.MODULE:
                return None
            case _:
                assert_never(thing.kind)

    def table(self, thing: Thing) -> ThingSites:
        """The files that name a new table, each with what it does with it, its repositories apart."""
        sites = self.survey.edit_sites
        defined = (thing.home, thing.name)
        home = sites.tables[defined]
        uses = {p: sites.kinds_of(home, thing.name, p) for p in sites.sites.get(defined, {})}
        outside = Counter(UseKind.strongest(kinds) for p, kinds in uses.items() if not home.in_repositories(p))
        files = [SiteFile(path=p, line=None, language=Language.PYTHON, said="; ".join(kinds),
                          apart=home.in_repositories(p)) for p, kinds in uses.items()]
        split = ", ".join(f"{outside[kind]} {kind}" for kind in UseKind if outside[kind])
        return ThingSites(thing=thing.said(), apart="its repositories", sites=tuple(sorted(files, key=Costs.order)),
                          summary=f"named by {len(files)} files, {sum(outside.values())} outside its repositories "
                                  f"({split or 'none'})")

    def enumerated(self, thing: Thing, defined: Defined, every: bool) -> ThingSites:
        """A new set's enumeration sites (`every`), or those of a member's set that must be edited to add one."""
        chosen = [s for s in self.survey.enumerations.found[0].get(defined, ()) if every or s.cost() is Cost.MUST]
        must = [s for s in chosen if not s.test and s.cost() is Cost.MUST]
        look = [s for s in chosen if not s.test and s.cost() is Cost.LOOK]
        return ThingSites(thing=thing.said(), apart="a test", sites=tuple(Costs.site(s) for s in chosen),
                          summary=f"{len(must)} enumeration sites must be edited ({Costs.tally(s.language for s in must)})"
                                  f", {len(look)} to look at; {sum(s.test for s in chosen)} in tests")

    @staticmethod
    def site(site: SetSite) -> SiteFile:
        """A site as `--sites` names it, its path and line apart."""
        return SiteFile(path=site.path, line=site.line, language=site.language, apart=site.test,
                        said=site.said().removeprefix(f"{site.path}:{site.line}").strip())

    def field(self, thing: Thing) -> ThingSites:
        """The files in each language whose code names the field by its name: a Python attribute, keyword or
        string; a Swift word of code; a TypeScript word or string. Generated files and `UNOPENED` are not read."""
        sites, field = self.survey.edit_sites, thing.name.partition(".")[2]
        tests = {p for mine in self.survey.tests.values() for p in mine}
        files = [SiteFile(path=path, line=None, language=language, said="names it", apart=path in tests)
                 for language, paths in ((Language.PYTHON, sites.python.texts), (Language.SWIFT, sites.swift.texts),
                                         (Language.TYPESCRIPT, sites.typescript.texts))
                 for path in sorted(paths)
                 if not EditSites.generated(path) and path not in UNOPENED and self.names_field(language, path, field)]
        production = [f for f in files if not f.apart]
        return ThingSites(thing=thing.said(), apart="a test", sites=tuple(sorted(files, key=Costs.order)),
                          summary=f"named by {len(production)} files ({Costs.tally(f.language for f in production)})"
                                  f" and {len(files) - len(production)} tests")

    def names_field(self, language: Language, path: Path, field: str) -> bool:
        sites = self.survey.edit_sites
        match language:
            case Language.PYTHON:
                tree = sites.python.tree(path)
                return tree is not None and any(Costs.python_names(node, field) for node in ast.walk(tree))
            case Language.SWIFT:
                return any(word in (field, Spellings.camel(field)) for word, _ in sites.swift.listing(path))
            case Language.TYPESCRIPT:
                return any(text == field and kind is not Lexeme.MARK for kind, text, _ in sites.typescript.located(path)[0])
            case _:
                assert_never(language)

    @staticmethod
    def python_names(node: ast.AST, field: str) -> bool:
        match node:
            case ast.Attribute(attr=attr) | ast.keyword(arg=str(attr)):
                return attr == field
            case ast.Constant(value=str(text)):
                return text == field
        return False

    @staticmethod
    def tally(languages: Iterator[Language]) -> str:
        """`2 python, 1 swift`: how many of each, in order; `none` for none."""
        counted = Counter(languages)
        return ", ".join(f"{counted[language]} {language}" for language in Language if counted[language]) or "none"

    @staticmethod
    def order(site: SiteFile) -> tuple[bool, Path]:
        return site.apart, site.path


class History:
    """The changes the yardstick counts: the last merges along the base branch's first parents, each as (its
    first parent, itself)."""

    def __init__(self, tree: RepoTree, ref: str) -> None:
        self.tree, self.ref = tree, ref

    def merges(self, count: int) -> list[tuple[str, str]]:
        found: list[tuple[str, str]] = []
        at = self.tree.resolve(self.ref)
        while at is not None and len(found) < count:
            parents = self.tree.parents(at)
            found += [(parents[0], at)] if len(parents) > 1 else []
            at = parents[0] if parents else None
        return found


class Recent:
    """The yardstick, read: each recent change measured (`Measure`), in worker processes."""

    def __init__(self, tree: RepoTree, ref: str) -> None:
        self.tree, self.ref = tree, ref

    def yardstick(self, count: int, workers: int = WORKERS) -> Yardstick:
        jobs = [(str(self.tree.root), base, head) for base, head in History(self.tree, self.ref).merges(count)]
        if workers > 1:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                measured = list(pool.map(Measure.one, jobs))
        else:
            measured = [Measure.one(job) for job in jobs]
        kept = [m for m in measured if m.spread.counted()]
        return Yardstick(ref=self.ref, read=len(jobs), values={n: tuple(n.of(m) for m in kept) for n in NUMBERS})


class Report:
    """The scorecard as a person reads it."""

    def __init__(self, card: Scorecard) -> None:
        self.card, self.measured = card, card.measured

    def lines(self) -> Iterator[str]:
        yield f"change spread: {self.measured.base[:12]} → {self.measured.heads()}"
        yield from self.spread()
        yield from self.introduced()
        yield from self.costs()
        yield from self.registrations()
        yield from self.unread()

    def beside(self, number: FileClass | Count, value: int) -> str:
        """The yardstick's median of `number` and the share of recent changes at or below `value`."""
        stick = self.card.yardstick
        if stick is None or not stick.counted:
            return ""
        return f"median {stick.median(number):g}, {stick.at_or_below(number, value):.0%} at or below"

    def row(self, number: FileClass | Count, said: str = "") -> str:
        value = number.of(self.measured)
        return f"  {number:<{TITLE}}{value:>4}  {said:<{SAID}} {self.beside(number, value)}".rstrip()

    def spread(self) -> Iterator[str]:
        stick = self.card.yardstick
        yield ""
        yield "1. HOW FAR IT SPREAD" + (f" (beside {stick.counted} of the last {stick.read} merges into {stick.ref})"
                                         if stick else "")
        spread = self.measured.spread
        for file in FileClass:
            mine = spread.of(file)
            touches = ", ".join(f"{n} {touch}" for touch in Touch if (n := sum(t.touch is touch for t in mine)))
            yield self.row(file, f"({touches})" if touches else "")
            if file in (FileClass.GENERATED, FileClass.BOOKKEEPING):
                yield from (f"      {t.path}" for t in mine[:NAMED])
                yield from ([f"      and {len(mine) - NAMED} more"] if len(mine) > NAMED else [])
        for count, file in ((Count.AREAS_BY_SOURCE, FileClass.SOURCE), (Count.AREAS, None)):
            yield self.row(count, ", ".join(spread.areas(file)))
        for count, file in ((Count.LANGUAGES_BY_SOURCE, FileClass.SOURCE), (Count.LANGUAGES, None)):
            yield self.row(count, ", ".join(spread.languages(file)))

    def introduced(self) -> Iterator[str]:
        yield ""
        yield "2. WHAT IT INTRODUCED"
        yield self.row(Count.INTRODUCED)
        for thing in self.measured.introduced:
            yield f"    {thing.said()}" + ("" if thing.home == thing.name else f"  ({thing.home})")

    def costs(self) -> Iterator[str]:
        if not self.card.sites:
            return
        yield ""
        yield "3. WHAT EACH COST AT THE HEAD"
        for sites in self.card.sites:
            yield f"  {sites.thing}: {sites.summary}"
            for site in sites.sites[:NAMED]:
                at = "" if site.line is None else f":{site.line}"
                yield f"    {site.path}{at}  {site.said}" + (f" ({sites.apart})" if site.apart else "")
            yield from ([f"    and {len(sites.sites) - NAMED} more"] if len(sites.sites) > NAMED else [])

    def registrations(self) -> Iterator[str]:
        m = self.measured
        yield ""
        yield "4. REGISTRATIONS: places edited only because a thing was added"
        for thing in m.introduced:
            mine = m.of(thing)
            yield f"  adding the {thing.said()} cost {len(mine)} registrations in {len({r.path for r in mine})} files"
            yield from (f"    {r.said()}" for r in mine)
        yield self.row(Count.REGISTRATIONS, f"places, in {len({path for path, _, _ in m.places()})} files")

    def unread(self) -> Iterator[str]:
        yield ""
        for path in self.measured.unopened:
            yield f"not read: {path} (coupling_metrics.UNOPENED): listed by path, its text never opened"
        yield f"what the registration reader cannot see: {THIS}, its docstring (4)"


class Cli:
    """`python -m tools.ci.quality.change_spread [--base REF] [--head REF] [--json] [--history N]`."""

    @staticmethod
    def main(argv: Sequence[str], root: pathlib.Path = REPO) -> int:
        ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
        ap.add_argument("--base", help="the commit the change started from (default: as tools/ci/readers/change_base.py finds it)")
        ap.add_argument("--head", help="the commit the change ends at (default: the working tree)")
        ap.add_argument("--json", action="store_true", help="print the scorecard as JSON")
        ap.add_argument("--history", type=int, default=HISTORY, metavar="N",
                        help=f"the yardstick's recent merges into {BASE_REF} (default {HISTORY}; 0 leaves it out)")
        args = ap.parse_args(argv)
        tree = RepoTree(root)
        try:
            base, head = Cli.sides(tree, args.base, args.head)
        except (NoBase, Unknown) as refused:
            print(f"✗ change spread: {refused}")
            return 2
        measured = Measure(tree, base, head).measured()
        sites = Costs(Survey(Checkout(tree, head))).of(measured.introduced)
        stick = Recent(tree, BASE_REF).yardstick(args.history) if args.history > 0 else None
        card = Scorecard(measured=measured, sites=sites, yardstick=stick)
        print(card.model_dump_json(indent=2) if args.json else "\n".join(Report(card).lines()))
        return 0

    @staticmethod
    def sides(tree: RepoTree, base: str | None, head: str | None) -> tuple[str, str | None]:
        """The two commits, resolved; the head None for the working tree."""
        at = Cli.resolved(tree, head) if head is not None else None
        if base is not None:
            return Cli.resolved(tree, base), at
        changes = ChangeBase(tree)
        return (changes.fork_point() if at is None else changes.of_commit(at)), at

    @staticmethod
    def resolved(tree: RepoTree, ref: str) -> str:
        found = tree.resolve(ref)
        if found is None:
            raise Unknown(f"{ref} names no commit here: fetch it")
        return found


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
