"""THE REPRESENTATION COUNT: for each table, how many hand-written declarations repeat its columns.

Concept duplication: a table is one concept, and what you want is one domain model that matches it, or possibly two
or three, where a code base left alone grows hundreds. The coupling gate and the scorecard of one change report
what a change introduces and count files; this counts, as a standing fact of one tree, the declarations that say a
table again.

THE TABLES are those the repository's `Declared` reads from its models, at any commit: each table it names, with
its columns as it reads them. A table whose columns it does not read is named as not read.

A DECLARATION is a named type with fields, hand-written or not, in any file under `Changes.roots`:
  * Python: a class whose body declares annotated fields (a pydantic model, a dataclass, a TypedDict, a
    NamedTuple), `ClassVar`s left out, at any depth of classes, functions and `if`s;
  * TypeScript: an `interface`, or a `type` alias of an object literal or of an intersection of them and names;
  * Swift: a `struct` or a `class` with stored properties (`let`, and `var` with no getter; never `static`).
Its fields are the names it declares, plus its bases' where a base is declared in the repository in the same
language: Python through the file's imports (`source_graph.PythonReader`), TypeScript through its imports and
re-exports (`TypeScriptReader.origin`), Swift by its name where one declaration has it. Each language is read with
the reader `source_graph.py` already has: the syntax tree, or the tokens and their brackets.

A REPRESENTATION of a table is a declaration that shares at least `REPRESENTATIONS.at_least` of the table's columns,
where the fields that meet a column are at least `REPRESENTATIONS.share` of the declaration's own. Names meet after
their spelling is made one (`orderKey` is `order_key`), and through the aliases (`Duplication.aliases`): a column, and
another name its value is shown, in one named file, to travel under. A table's own row class, and any class derived from
one, is no representation. A declaration that qualifies for several tables counts for the one it shares the most columns
with; on a tie, for the one whose columns it covers the largest part of, then by the table's name.

ALIASES MINED FROM MAPPING CODE. A renamed copy is invisible to a count that matches names, so each place the code
copies a value from one named field into another (a MAPPING SITE, `Site`) is read, and where the two names differ it
is an alias (`Mined`): derived from the tree on every run, never stored. Only hand-written files are read. These
forms, the most trusted first, and no other:
  1. Python, a construction by keyword, `Target(c=value.n)`, `Target` named through the file's imports or classes.
     Where it is a table's row class (or a class derived from one) or the table's generated model and `c` one of
     its columns, that column travels under `n`. Where it is any other declaration with a field `c` (its own or a
     base's) and `n` is a column, in that declaration `c` carries `n`.
  2. Python, an assignment between attributes, single or in a tuple (`row.c = value.n`, `a.x, a.y = b.p, b.q`),
     where the same function says, without guessing, that `row` is a table's row class or generated model: a
     parameter or a local annotated with it (`X | None` and `Optional[X]` too), a local assigned from its
     constructor, or the variable of a `for` or a comprehension over a parameter or annotated local whose
     annotation is a container of it, a tuple unpacked by position (`events: list[tuple[OrderEvent,
     OrderLineRow]]`). A name bound any other way even once in the function (a plain assignment from
     anything but a constructor, a `with`, a walrus, a `match`) is not known, nor is `self`. A site whose left
     side is not known is not read, and is counted (`Census.mapping`, `--report`); one whose left side is known
     to be any other declaration is not read either.
  3. Swift, an initializer with labelled arguments, `Target(c: value.n)`, `Target` the one struct or class of its
     name and `c` a field of it: as the second half of 1.
  4. TypeScript, an object literal whose type is written beside it, `const v: Target = { c: value.n }` (any
     `name: Target = {`) or `{ … } satisfies Target`: as the second half of 1.
The value is a plain attribute of a value: names joined by dots (and by `?.`, with a `!` after a name, in Swift and
TypeScript), the first of them naming a value, not a type or a constant: in Python no name the file binds (an
import anywhere in it, or a class, function or constant at its top level); in TypeScript no name the file imports
or declares at its top level; in Swift and TypeScript no capitalised name, which both give types. A call, a
subscript, any other expression and a method (`event.times()`) are no mapping site. Names are spelt as one before
they are compared; a site whose two names are one is a hop (below) and no alias.

HOW A MINED ALIAS COUNTS: as an entry of the aliases does, a field meeting a column, under the same
`REPRESENTATIONS.at_least` and `REPRESENTATIONS.share`, and held as narrowly as its site allows (`Mined.declaration`,
`Mined.table`). One of 1's first half and of 2 holds in the declaration the value is read off where the function says
which, and in every declaration only where it does not. One of 1's second half, 3 or 4 holds in the declaration written
alone: for the table of the value's row class where the function says which, and for every table with the column where
it does not. So one stray `Foo(name=row.title)` makes `name` a `title` in `Foo`, and nowhere else. A field that is one
of a table's columns meets that column alone (`CustomerRow(customer_id=held.id)` makes `id` no other name of
`customer_id`), and a field meets one column: where one name carries two (`OrderRow(placed_at=c.made_at,
last_at=c.made_at)`), the columns shared are the most a one-to-one meeting of fields and columns gives (`Table.meets`).
Mining finds some of the aliases by itself; `--report` names them, and each stays until the repository takes it out.

HOPS (the record's `hops`): for each table, the mapping sites that copy one of its columns between two
declarations, a same-name copy included: into its row class or model, or out of a value the function says is one.
Read where the table is known, so 3 and 4 count none.

WRITTEN BY WHOM (`Written`): a file a generator writes (`Changes.generated`, which may name the models files
too: their classes are rows) is GENERATED; a test or a test's helper (`SourceRule`, `Duplication.harness`) is
TEST. Both are reported apart, and neither is counted. A file of `Surveyed.unopened` is never read.

THE RECORD (`Keeping.record`) holds each table and the hand-written declarations that represent it, by file and
name; a table's count is their number, and it may only fall. It holds no alias: they are mined. It is red when a
table has more than its record, naming each declaration the record does not, and when the record is not what the
tree makes, until it is written again; the command line hands the record back to be written (`Floor.answered`).
A table that is new, or renamed, starts with nothing in the record: its first representation is a rise.

TWO MORE MEASURES OF THE SAME CENSUS, for a repository that means to reduce its declarations over time:
  * THE SAME FIELDS (`Census.same`, the record's `same`): each set of hand-written declarations of one language
    that declare the same fields, `REPRESENTATIONS.same_at_least` or more of them, whatever they describe. It may only
    fall, as a table's count: a new set, or a new member of one, is a rise.
  * HOW MANY (`Census.counted`, the record's `declarations`): the hand-written declarations of each language. A
    measure, not a floor: it is held to the tree and written again as it moves, so every change shows it.
A declaration with no field of its own is in neither: it is its base under another name, not a second shape.
The hops (`Census.hops`) are a measure as HOW MANY is.

WHAT IT CANNOT SEE, a sentence each (the count's tests hold each):
  * A shape with no name: a dictionary built field by field, a Swift `[String: Any]`, an object literal.
  * A field renamed under a name neither the aliases hold nor a mapping site shows: it meets no column, and its
    declaration may fall under `REPRESENTATIONS.at_least` or `REPRESENTATIONS.share`.
  * Mapping code of another form: a positional argument (`Address.of(kind, street, city)`), a value through a call
    or a method (`entry.starts_at, entry.ends_at = event.times()`), an assignment whose left side's type the
    function does not say (counted), or into a declaration that is no row class; a nested function's use of its
    outer function's names; in Swift, an assignment between properties, a qualified type
    (`Components.Schemas.Customer(…)`) and a type's own `init` whose labels are not its fields; in TypeScript, an
    assignment between properties, and a literal whose type is not written beside it (a return, an argument, a
    cast `as T`). Neither of the two has a type reader that could say any of these without guessing.
  * Which row a Swift or TypeScript value is: none is known, so their aliases hold for every table with the
    column, and they count no hop.
  * A shape nested in another: an anonymous object type of a field is no declaration, and a type that splits a
    table's columns over a field of another type (`buyer: CustomerRef`) shares only the half it declares.
  * A common word is a column wherever it is written: a declaration of `id`, `name` and `kind` meets a table that
    has those three, whatever it describes.
"""
from __future__ import annotations

import ast
import fnmatch
import functools
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar

from regression_linter.changes.files import NamedToday
from regression_linter.changes.spread import Declared
from regression_linter.config import Alias, Changes, Duplication, Repository
from regression_linter.coupling.metrics import Surveyed
from regression_linter.floors import Answer, Finding, Floor, Frozen, Keeping, Kept, Standing
from regression_linter.metrics import NOT_JUDGED, PRAGMATIC_PROGRAMMER, REFACTORING, Antipattern, Better, Metric
from regression_linter.readers.languages import Language
from regression_linter.readers.repo_tree import RepoTree
from regression_linter.readers.source_graph import (Binding, Checkout, ListingReading, Path, PythonReader, ScopeReading,
                                                    SwiftListings, SwiftReader, SwiftWord, Token, TypeScriptListings,
                                                    TypeScriptReader)
from regression_linter.readers.sources import SourceRule
from regression_linter.settings import REPRESENTATIONS, STRUCTURE, SWIFT

#: The mark Swift and TypeScript write after a name to read it as present (`a!.b`), and the one before a `.` that
#: reads past an absent value (`a?.b`).
FORCED, CHAINED = "!", "?"


class Keyword(StrEnum):
    """The TypeScript and Swift words the shape readers act on: those languages' own vocabulary, closed here."""
    INTERFACE = "interface"
    TYPE = "type"
    EXTENDS = "extends"
    READONLY = "readonly"
    STRUCT = "struct"
    CLASS = "class"
    ENUM = "enum"
    EXTENSION = "extension"
    PROTOCOL = "protocol"
    ACTOR = "actor"
    WHERE = "where"
    STATIC = "static"
    WILL_SET = "willSet"
    DID_SET = "didSet"
    SATISFIES = "satisfies"


#: The Swift declarations whose braces hold others: a nested type is named under each.
SWIFT_NESTING = frozenset({Keyword.STRUCT, Keyword.CLASS, Keyword.ENUM, Keyword.EXTENSION, Keyword.PROTOCOL,
                           Keyword.ACTOR})
#: The Swift declarations with stored properties.
SWIFT_STORING = frozenset({Keyword.STRUCT, Keyword.CLASS})
#: The Swift words that declare a property.
SWIFT_PROPERTY = frozenset({SwiftWord.LET, SwiftWord.VAR})
#: The Swift words that can follow `class` where it declares no type (`class func`, `class var`).
SWIFT_NOT_A_NAME = SWIFT.modifiers | {"func", "var", "let", "subscript", "init", "deinit", "typealias"}
#: The Swift words that make a `var`'s braces observers of a stored value, not a getter.
SWIFT_OBSERVERS = frozenset({Keyword.WILL_SET, Keyword.DID_SET})


class Written(StrEnum):
    """Who wrote a declaration's file."""
    HAND = "hand"            # a person: counted
    GENERATED = "generated"  # a generator: reported apart
    TEST = "test"            # a test or a test's helper: reported apart


class Spelling:
    """One spelling for a name in any of the three languages."""

    @staticmethod
    def snake(name: str) -> str:
        """Spell a name of any of the three languages as one.

        Args:
            name: The name as its file writes it.

        Returns:
            The name in snake case: `orderKey`, `OrderKey` and `order_key` are `order_key`; `orderID` is
            `order_id` and `URLValue` `url_value`; a leading underscore is dropped.
        """
        out: list[str] = []
        for at, ch in enumerate(name):
            before, after = name[at - 1] if at else "", name[at + 1] if at + 1 < len(name) else ""
            if ch.isupper() and at and (before.islower() or before.isdigit() or (before.isupper() and after.islower())):
                out.append("_")
            out.append(ch.lower())
        return "".join(out).strip("_")


class Found(Frozen):
    """One declaration as its file says it: its name, its line, the fields it declares itself (spelt as one), and
    where each base it names is declared (`<path>:<name>`), where that is known."""
    name: str
    line: int
    own: tuple[str, ...]
    bases: tuple[str, ...]

    def key(self, path: Path) -> str:
        """Spell the declaration's key, as a base that names it is written (`bases`).

        Args:
            path: The file that declares it.

        Returns:
            `<path>:<name>`.
        """
        return f"{path}:{self.name}"


class Declaration(Frozen):
    """One named type with fields, in one language, written by whom its file says."""
    path: Path
    language: Language
    written: Written
    found: Found

    @property
    def key(self) -> str:
        return self.found.key(self.path)


class Form(StrEnum):
    """The mapping code a site is read from: the header's four forms, the most trusted first."""
    KEYWORD = "keyword"        # Python: `Target(c=value.n)`
    ASSIGNMENT = "assignment"  # Python: `row.c = value.n`, single or in a tuple
    LABELLED = "labelled"      # Swift: `Target(c: value.n)`
    LITERAL = "literal"        # TypeScript: `const v: Target = { c: value.n }`


#: One item of a Swift or TypeScript bracket that copies a value: its first line and its last, the field it names,
#: and the names of its value (`ItemReading.copies`).
Copy = tuple[int, int, str, tuple[str, ...]]


class Site(Frozen):
    """One mapping site: a place the code copies a value from one named field into another. `target` is the key of
    the declaration written and `field` its field; `attribute` is the value's last name, read off a value of the
    declaration `source` where the function says which (None where it does not). Names spelt as one; the lines run
    from the field written to the value's end."""
    path: Path
    line: int
    end: int
    language: Language
    form: Form
    target: str
    field: str
    source: str | None
    attribute: str

    @classmethod
    def copied(cls, path: Path, language: Language, form: Form, target: str, copy: Copy) -> Site:
        """Make the site of one Swift or TypeScript item (`ItemReading.copies`).

        Args:
            path: The item's file.
            language: The file's language.
            form: The mapping code the item is read from.
            target: The key of the declaration the item writes.
            copy: The item: its first line and its last, the field it names, and the names of its value.

        Returns:
            The site, its value's declaration not known.
        """
        line, end, field, names = copy
        return cls(path=path, line=line, end=end, language=language, form=form, target=target,
                   field=Spelling.snake(field), source=None, attribute=Spelling.snake(names[-1]))

    def at(self) -> str:
        """Its file and lines, as a person reads them."""
        return f"{self.path}:{self.line}" + (f"-{self.end}" if self.end != self.line else "")


class Mined(Frozen):
    """An alias a mapping site shows: in `table` (None: every table with the column), the column `column` travels
    under `name`, in the declaration `declaration` alone (None: in every declaration)."""
    table: str | None
    column: str
    name: str
    declaration: str | None
    site: Site

    def said(self) -> str:
        held = "every declaration" if self.declaration is None else self.declaration
        return f"{self.column} as {self.name}, in {held}: {self.site.at()} ({self.site.language} {self.site.form})"


class Side(ABC):
    """One language's files, read into their declarations and their mapping sites."""

    #: The language it reads.
    language: ClassVar[Language]

    def __init__(self, texts: Mapping[Path, str], roots: Sequence[str]) -> None:
        """Hold the language's files.

        Args:
            texts: Each file of the language, by its path, with its text.
            roots: Where the language's names are resolved (`Component.resolving`): Python's import roots,
                TypeScript's `@/` folder, none for Swift.
        """
        self.texts = texts
        self.roots = tuple(roots)

    @abstractmethod
    def found(self, path: Path) -> list[Found]:
        """Read the declarations of one file.

        Args:
            path: The file read.

        Returns:
            Every declaration of the file, its bases resolved where they can be.
        """

    @abstractmethod
    def closed_sets(self, found: Mapping[Path, Sequence[Found]]) -> frozenset[tuple[Path, str]]:
        """Name the closed sets the language's files declare.

        Args:
            found: Each file's declarations, as `found` read them.

        Returns:
            Each closed set, an enum as the language writes one: its file and its name.
        """

    @abstractmethod
    def mapped(self, path: Path, declared: frozenset[str]) -> tuple[tuple[Site, ...], int]:
        """Read the mapping sites of one file.

        Args:
            path: The file read.
            declared: The keys of the declarations a site's target may be.

        Returns:
            Every mapping site of the file in its language's forms, its target one of `declared`; and how many
            sites were not read for the type of their left side not being known.
        """


class PythonSide(Side):
    """Python: each class whose body annotates a field, its bases followed through the file's imports."""

    language: ClassVar[Language] = Language.PYTHON

    def __init__(self, texts: Mapping[Path, str], roots: Sequence[str]) -> None:
        """Hold the Python files, and the reader of their imports.

        Args:
            texts: Each Python file, by its path, with its text.
            roots: Where a Python import is looked for.
        """
        super().__init__(texts, roots)
        self.reader = PythonReader(texts, self.roots)

    def found(self, path: Path) -> list[Found]:
        """Read the classes of one Python file that annotate a field.

        Args:
            path: The file read.

        Returns:
            Every class of the file, at any depth, with the fields it annotates and its bases followed through the
            file's imports; none where the file does not parse.
        """
        tree = self.reader.tree(path)
        if tree is None:
            return []
        bound = self.reader.bound(path, tree.body)
        top = self.top(tree)
        found: list[Found] = []
        for name, node in self.classes(tree.body, ""):
            own = tuple(map(Spelling.snake, self.fields(node)))
            bases = [key for base in node.bases if (key := self.base(path, base, bound, top)) is not None]
            found.append(Found(name=name, line=node.lineno, own=own, bases=tuple(bases)))
        return found

    def closed_sets(self, found: Mapping[Path, Sequence[Found]]) -> frozenset[tuple[Path, str]]:
        """Name the Python enums: each class with a base written as one of `STRUCTURE.enum_roots` (`StrEnum`,
        `enum.StrEnum`), and each class a base of which, followed through the file's imports, is one of those.

        Args:
            found: Each file's classes, as `found` read them.

        Returns:
            Each enum's file and name.
        """
        roots = {root.rpartition(".")[2] for root in STRUCTURE.enum_roots}
        bases: dict[str, tuple[str, ...]] = {}
        declared: dict[str, tuple[Path, str]] = {}
        sets: set[str] = set()
        for path, classes in found.items():
            tree = self.reader.tree(path)
            nodes = [] if tree is None else [node for _, node in self.classes(tree.body, "")]
            for each, node in zip(classes, nodes):
                key = each.key(path)
                bases[key], declared[key] = each.bases, (path, each.name)
                written = [base.id if type(base) is ast.Name else base.attr if type(base) is ast.Attribute else None
                           for base in node.bases]
                if roots.intersection(written):
                    sets.add(key)
        more = sets
        while more:
            more = {key for key, mine in bases.items() if key not in sets and sets.intersection(mine)}
            sets |= more
        enums = [declared[key] for key in sets]
        return frozenset(enums)

    def mapped(self, path: Path, declared: frozenset[str]) -> tuple[tuple[Site, ...], int]:
        """Read the mapping sites of one Python file, forms 1 and 2 (`PythonMapping`).

        Args:
            path: The file read.
            declared: The keys of the declarations a site's target may be.

        Returns:
            Every site whose target is one of `declared`, and how many assignments were not read for the type of
            their left side not being said; none where the file does not parse.
        """
        tree = self.reader.tree(path)
        if tree is None:
            return (), 0
        reading = PythonMapping(self, path, tree, declared)
        sites = tuple(reading.sites())
        return sites, reading.skipped

    def top(self, tree: ast.Module) -> frozenset[str]:
        """Name the classes a file declares at its top level.

        Args:
            tree: The file's syntax tree.

        Returns:
            The names of the classes written directly in the module's body.
        """
        names = [name for name, _ in self.classes(tree.body, "") if "." not in name]
        return frozenset(names)

    def classes(self, body: Sequence[ast.stmt], prefix: str) -> Iterator[tuple[str, ast.ClassDef]]:
        """Find every class in a body, at any depth of classes, functions and `if`s.

        Args:
            body: The statements read.
            prefix: What the names of the classes found are qualified with: the classes and functions they are in.

        Returns:
            Each class by its qualified name.
        """
        for node in body:
            match node:
                case ast.ClassDef(name=name, body=inner):
                    yield prefix + name, node
                    nested = f"{prefix}{name}."
                    yield from self.classes(inner, nested)
                case ast.FunctionDef(name=name, body=inner) | ast.AsyncFunctionDef(name=name, body=inner):
                    local = f"{prefix}{name}.<locals>."
                    yield from self.classes(inner, local)
                case ast.If(body=inner, orelse=otherwise):
                    yield from self.classes([*inner, *otherwise], prefix)

    @staticmethod
    def fields(node: ast.ClassDef) -> Iterator[str]:
        """Name the fields a class's body annotates.

        Args:
            node: The class read.

        Returns:
            Each name its body annotates, but a `ClassVar`.
        """
        for statement in node.body:
            match statement:
                case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation) \
                        if not PythonSide.class_level(annotation):
                    yield name

    @staticmethod
    def class_level(annotation: ast.expr) -> bool:
        """Say whether an annotation is a `ClassVar`.

        Args:
            annotation: The annotation as written.

        Returns:
            Whether it is `ClassVar` or `ClassVar[…]`, bare or through `typing`.
        """
        match annotation:
            case ast.Name(id="ClassVar") | ast.Attribute(attr="ClassVar") \
                    | ast.Subscript(value=ast.Name(id="ClassVar") | ast.Attribute(attr="ClassVar")):
                return True
        return False

    def base(self, path: Path, base: ast.expr, bound: Mapping[str, Binding], top: frozenset[str]) -> str | None:
        """Find where the class a base names is declared.

        Args:
            path: The file the base is written in.
            base: The base as written.
            bound: What each name the file imports is bound to.
            top: The classes the file declares at its top level.

        Returns:
            The key of the declaration: in this file, or where an import brought it from; None where it is not known.
        """
        match base:
            case ast.Name(id=name) if name in top:
                return f"{path}:{name}"
            case ast.Name(id=name) if name in bound and bound[name][1] is not None:
                module, member = bound[name]
                return ":".join(self.reader.origin(module, str(member)))
            case ast.Attribute(value=value, attr=attr):
                module = self.reader.module_of(value, bound)
                return None if module is None else ":".join(self.reader.origin(module, attr))
        return None


#: A Python function, or a module: what a name is known in.
Scope = ast.Module | ast.FunctionDef | ast.AsyncFunctionDef
#: One binding of a Python name: the declaration it says the name is (None: it says none), and the annotation it
#: was written with (None: none).
Typed = tuple[str | None, ast.expr | None]


class PythonMapping:
    """One Python file read for its mapping sites (the header's forms 1 and 2), the module and each function a scope
    of its own. A class because every step needs the same things of the file, held once as `TypeScriptShapes` holds
    a file's tokens: its imports and classes, which say which declaration a name is; and the names the file binds,
    which are types and constants, never a value with a field."""

    def __init__(self, side: PythonSide, path: Path, tree: ast.Module, declared: frozenset[str]) -> None:
        """Hold what every step needs of one file.

        Args:
            side: The Python reader the file is read with.
            path: The file read.
            tree: The file's syntax tree.
            declared: The keys of the declarations a name may be.
        """
        self.side, self.path, self.tree, self.declared = side, path, tree, declared
        self.bound = side.reader.bound(path, tree.body)
        self.top = side.top(tree)
        self.module = PythonMapping.binds(tree)
        #: What the scope being read says each name is (`known`), set as each is read (`sites`).
        self.types: Mapping[str, str] = {}
        #: The assignments between attributes not read: the function does not say what their left side is.
        self.skipped = 0

    @staticmethod
    def binds(tree: ast.Module) -> frozenset[str]:
        """Name what a file binds that is no value.

        Args:
            tree: The file's syntax tree.

        Returns:
            Each name an import anywhere in it binds, and each class, function and constant at its top level.
        """
        found: set[str] = set()
        for node in ast.walk(tree):
            match node:
                case ast.Import(names=aliases) | ast.ImportFrom(names=aliases):
                    found |= {a.asname or a.name.split(".")[0] for a in aliases}
        for node in tree.body:
            match node:
                case ast.ClassDef(name=name) | ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) \
                        | ast.AnnAssign(target=ast.Name(id=name)):
                    found.add(name)
                case ast.Assign(targets=targets):
                    found |= {name for target in targets for name in PythonMapping.names(target)}
        return frozenset(found)

    @staticmethod
    def names(target: ast.expr) -> Iterator[str]:
        """Name what an assignment's target binds.

        Args:
            target: The target as written.

        Returns:
            A name, or each in a tuple or a list, starred or not; none for an attribute or a subscript.
        """
        match target:
            case ast.Name(id=name):
                yield name
            case ast.Tuple(elts=parts) | ast.List(elts=parts):
                for part in parts:
                    yield from PythonMapping.names(part)
            case ast.Starred(value=inner):
                yield from PythonMapping.names(inner)

    def scopes(self) -> Iterator[Scope]:
        """The module, then every function at any depth."""
        yield self.tree
        for node in ast.walk(self.tree):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    yield node

    @staticmethod
    def own(node: ast.AST) -> Iterator[ast.AST]:
        """Walk the nodes below a node that are in its scope.

        Args:
            node: The node walked from.

        Returns:
            Every node below it, none inside a function or a class it holds (a function is a scope of its own, and
            a class's are its methods).
        """
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                    continue
            yield child
            yield from PythonMapping.own(child)

    def sites(self) -> Iterator[Site]:
        """Every mapping site of forms 1 and 2; an assignment not read for its left side is counted (`skipped`)."""
        for scope in self.scopes():
            self.types = self.known(scope)
            for node in self.own(scope):
                match node:
                    case ast.Call(func=func, keywords=keywords):
                        yield from self.keywords(self.declaration(func), keywords)
                    case ast.Assign(targets=targets, value=value):
                        for target in targets:
                            yield from self.assigned(target, value)

    def keywords(self, target: str | None, keywords: Sequence[ast.keyword]) -> Iterator[Site]:
        """Read form 1: the keyword arguments of a construction.

        Args:
            target: The key of the declaration the call constructs, or None where it constructs none.
            keywords: The call's keyword arguments.

        Returns:
            A site for each keyword argument whose value is a plain attribute; none where `target` is None.
        """
        if target is None:
            return
        for keyword in keywords:
            attribute = self.held(keyword.value)
            if keyword.arg is not None and attribute is not None:
                yield self.site(Form.KEYWORD, keyword, keyword.value, (target, keyword.arg, attribute))

    def assigned(self, target: ast.expr, value: ast.expr) -> Iterator[Site]:
        """Read form 2: the attributes one assignment writes.

        Args:
            target: The assignment's target.
            value: The value it assigns.

        Returns:
            A site for each attribute the target writes from a plain attribute, alone or a tuple's by position,
            where the function says what is written to; one the function does not say is counted (`skipped`).
        """
        for left, right in self.pairs(target, value):
            attribute = self.held(right)
            match left:
                case ast.Attribute(value=ast.Name(id=name), attr=field) if attribute is not None and name in self.types:
                    yield self.site(Form.ASSIGNMENT, left, right, (self.types[name], field, attribute))
                case ast.Attribute() if attribute is not None:
                    self.skipped += 1

    @staticmethod
    def pairs(target: ast.expr, value: ast.expr) -> list[tuple[ast.expr, ast.expr]]:
        """Pair up an assignment's target and value.

        Args:
            target: The assignment's target.
            value: The value it assigns.

        Returns:
            A tuple's parts by position, where both are tuples of one length; else the two whole.
        """
        match target, value:
            case ast.Tuple(elts=lefts), ast.Tuple(elts=rights) if len(lefts) == len(rights):
                return list(zip(lefts, rights))
        return [(target, value)]

    def site(self, form: Form, written: ast.expr | ast.keyword, value: ast.expr, names: tuple[str, str, str]) -> Site:
        """Make the site that copies a value into a declaration's field.

        Args:
            form: The mapping code the site is read from.
            written: Where the field is written: the keyword or the attribute.
            value: The value copied.
            names: The declaration's key, the field and the value's last name.

        Returns:
            The site, with the value's declaration where the function says which.
        """
        target, field, attribute = names
        source = None
        match value:
            case ast.Attribute(value=ast.Name(id=name)):
                source = self.types.get(name)
        end = value.end_lineno or value.lineno
        return Site(path=self.path, line=written.lineno, end=end,
                    language=Language.PYTHON, form=form, target=target, field=Spelling.snake(field), source=source,
                    attribute=Spelling.snake(attribute))

    def held(self, value: ast.expr) -> str | None:
        """Read the last name of a plain attribute of a value.

        Args:
            value: The expression read.

        Returns:
            Its last name when it is names joined by dots (`event.updated_at`, `order.source.ext_id`), the first no
            name the file binds; None for anything else.
        """
        match value:
            case ast.Attribute(value=ast.Name(id=first), attr=attr) if first not in self.module:
                return attr
            case ast.Attribute(value=ast.Attribute() as inner, attr=attr) if self.held(inner) is not None:
                return attr
        return None

    def declaration(self, node: ast.expr) -> str | None:
        """Find the declaration an expression names.

        Args:
            node: The expression read: a name or an attribute.

        Returns:
            The key of the declaration it names, through the file's imports and classes; None for anything else.
        """
        key = self.side.base(self.path, node, self.bound, self.top)
        return key if key in self.declared else None

    def known(self, scope: Scope) -> Mapping[str, str]:
        """Say which names a scope binds to one declaration in every binding it makes of them.

        Args:
            scope: The module or the function read.

        Returns:
            Each such name and the declaration's key: a parameter or a local annotated with it, a local assigned
            from its constructor, the variable of a loop over a parameter or a local annotated with a container of
            it. A name bound any other way even once is not known.
        """
        bindings, loops = self.bindings_of(scope)
        for target, iterated in loops:
            self.unpack(bindings, target, self.element(bindings, iterated))
        found: dict[str, str] = {}
        for name, held in bindings.items():
            first = held[0][0]
            others = [key for key, _ in held if key != first]
            if first is not None and not others:
                found[name] = first
        return found

    def bindings_of(self, scope: Scope) -> tuple[dict[str, list[Typed]], list[tuple[ast.expr, ast.expr]]]:
        """Read every binding a scope makes but a loop's, and the loops whose variables it binds.

        Args:
            scope: The module or the function read.

        Returns:
            Each name the scope binds, with every binding it makes of it, in order: a parameter, an annotated local,
            a plain assignment, and each way that says no declaration (`untyped`); and each loop's variable with
            what it loops over, to be read last (`known`).
        """
        bindings: dict[str, list[Typed]] = {}
        loops: list[tuple[ast.expr, ast.expr]] = []
        for name, annotation in self.parameters(scope):
            self.bind(bindings, name, (None if annotation is None else self.type_of(annotation), annotation))
        for node in self.own(scope):
            match node:
                case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation):
                    self.bind(bindings, name, (self.type_of(annotation), annotation))
                case ast.Assign(targets=targets, value=value):
                    for target in targets:
                        self.assign(bindings, target, value)
                case ast.For(target=target, iter=iterated) | ast.AsyncFor(target=target, iter=iterated) \
                        | ast.comprehension(target=target, iter=iterated):
                    loops.append((target, iterated))
            self.unknown(bindings, self.untyped(node))
        return bindings, loops

    @staticmethod
    def untyped(node: ast.AST) -> list[str]:
        """Name what a node binds in a way that says no declaration.

        Args:
            node: The node read.

        Returns:
            The names a walrus, an augmented assignment, a `with`, an `except`, a `match` capture, a `global` or a
            `nonlocal`, an import or a lambda's parameters bind; none for any other node (an annotated local, a
            plain assignment and a loop are `bindings_of`'s).
        """
        match node:
            case ast.NamedExpr(target=target) | ast.AugAssign(target=target) \
                    | ast.withitem(optional_vars=ast.expr() as target):
                return list(PythonMapping.names(target))
            case ast.ExceptHandler(name=str(name)) | ast.MatchAs(name=str(name)) | ast.MatchStar(name=str(name)) \
                    | ast.MatchMapping(rest=str(name)):
                return [name]
            case ast.Global(names=names) | ast.Nonlocal(names=names):
                return list(names)
            case ast.Import(names=aliases) | ast.ImportFrom(names=aliases):
                return [a.asname or a.name.split(".")[0] for a in aliases]
            case ast.Lambda(args=arguments):
                return [a.arg for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)]
        return []

    @staticmethod
    def parameters(scope: Scope) -> Iterator[tuple[str, ast.expr | None]]:
        """Name the parameters of a scope.

        Args:
            scope: The module or the function read.

        Returns:
            Each parameter and its annotation; `*args` and `**kwargs` with none (theirs is an element's); none for
            a module.
        """
        match scope:
            case ast.FunctionDef(args=arguments) | ast.AsyncFunctionDef(args=arguments):
                for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
                    yield argument.arg, argument.annotation
                for packed in (arguments.vararg, arguments.kwarg):
                    yield from [] if packed is None else [(packed.arg, None)]

    @staticmethod
    def bind(bindings: dict[str, list[Typed]], name: str, binding: Typed) -> None:
        """Record one binding of a name.

        Args:
            bindings: Each name a scope binds, with every binding it makes of it, so far; added to.
            name: The name bound.
            binding: The declaration the binding says the name is, and the annotation it was written with.
        """
        bindings.setdefault(name, []).append(binding)

    @staticmethod
    def unknown(bindings: dict[str, list[Typed]], names: Iterator[str] | Sequence[str]) -> None:
        """Record names bound once in a way that says no declaration.

        Args:
            bindings: Each name a scope binds, with every binding it makes of it, so far; added to.
            names: The names bound.
        """
        for name in names:
            PythonMapping.bind(bindings, name, (None, None))

    def assign(self, bindings: dict[str, list[Typed]], target: ast.expr, value: ast.expr) -> None:
        """Record what a plain assignment binds.

        Args:
            bindings: Each name a scope binds, with every binding it makes of it, so far; added to.
            target: The assignment's target.
            value: The value it assigns.
        """
        match target:
            case ast.Name(id=name):
                self.bind(bindings, name, (self.constructed(value), None))
            case ast.Tuple() | ast.List() | ast.Starred():
                self.unknown(bindings, self.names(target))

    def constructed(self, value: ast.expr) -> str | None:
        """Find the declaration whose constructor a value calls.

        Args:
            value: The value read.

        Returns:
            The declaration's key; None for any other value.
        """
        match value:
            case ast.Call(func=func):
                return self.declaration(func)
        return None

    def type_of(self, annotation: ast.expr) -> str | None:
        """Find the declaration an annotation names.

        Args:
            annotation: The annotation as written.

        Returns:
            The declaration's key, where it is named alone, beside `None`, or in `Optional`; None for any other.
        """
        match annotation:
            case ast.BinOp(op=ast.BitOr(), left=inner, right=ast.Constant(value=None)) \
                    | ast.BinOp(op=ast.BitOr(), left=ast.Constant(value=None), right=inner):
                return self.type_of(inner)
            case ast.Subscript(value=container, slice=inner) if self.called(container) == "Optional":
                return self.type_of(inner)
            case ast.Name() | ast.Attribute():
                return self.declaration(annotation)
        return None

    def element(self, bindings: Mapping[str, list[Typed]], iterated: ast.expr) -> ast.expr | None:
        """Find the annotation of what a loop yields.

        Args:
            bindings: Each name the scope binds, with every binding it makes of it.
            iterated: What the loop is over.

        Returns:
            An element of the container a name's one binding is annotated with; None for anything else.
        """
        match iterated:
            case ast.Name(id=name):
                held = bindings.get(name, [])
                if len(held) == 1 and held[0][1] is not None:
                    return self.item(held[0][1])
        return None

    def item(self, annotation: ast.expr | None) -> ast.expr | None:
        """Find the element type of a container annotation.

        Args:
            annotation: The annotation as written, or None.

        Returns:
            The type of an element (`Sequence[X]` and `tuple[X, ...]` give `X`); None for any other.
        """
        match annotation:
            case ast.Subscript(value=container, slice=ast.Tuple(elts=[element, rest])) \
                    if self.called(container) in REPRESENTATIONS.tuples and self.rest(rest):
                return element
            # The Python containers a loop over yields one element type of (`Sequence[X]` yields `X`); a
            # dictionary yields its keys, and is none of them.
            case ast.Subscript(value=container, slice=element) if self.called(container) in {
                    "list", "List", "Sequence", "MutableSequence", "Iterable", "Iterator", "Collection", "set", "Set",
                    "frozenset", "FrozenSet", "AbstractSet", "MutableSet"}:
                return element
        return None

    def unpack(self, bindings: dict[str, list[Typed]], target: ast.expr, element: ast.expr | None) -> None:
        """Record what a loop's variable is bound to.

        Args:
            bindings: Each name the scope binds, with every binding it makes of it, so far; added to.
            target: The loop's variable: a name, or a tuple of them.
            element: The annotation of what the loop yields, or None where it is not known: a name is bound to its
                declaration, a tuple's names by the position of a tuple type's parts.
        """
        match target:
            case ast.Name(id=name):
                self.bind(bindings, name, (None if element is None else self.type_of(element), None))
            case ast.Tuple(elts=parts) | ast.List(elts=parts):
                for part, piece in zip(parts, self.pieces(element, len(parts))):
                    self.unpack(bindings, part, piece)
            case ast.Starred(value=inner):
                self.unpack(bindings, inner, None)

    def pieces(self, element: ast.expr | None, count: int) -> list[ast.expr | None]:
        """Split a tuple type into its parts.

        Args:
            element: The annotation read, or None.
            count: How many parts the loop's variable unpacks into.

        Returns:
            The parts of a tuple type of `count` parts (`tuple[A, B]`), by position; None for each where it is any
            other.
        """
        match element:
            case ast.Subscript(value=container, slice=ast.Tuple(elts=parts)) \
                    if (self.called(container) in REPRESENTATIONS.tuples and len(parts) == count
                        and not any(map(self.rest, parts))):
                return list(parts)
        return [None] * count

    @staticmethod
    def called(node: ast.expr) -> str:
        """Read the last name a type is written with.

        Args:
            node: The type as written.

        Returns:
            Its last name (`Sequence` for `Sequence` and `typing.Sequence`); empty for anything else.
        """
        match node:
            case ast.Name(id=name) | ast.Attribute(attr=name):
                return name
        return ""

    @staticmethod
    def rest(node: ast.expr) -> bool:
        """Say whether a part of a tuple type is its `...`.

        Args:
            node: The part as written.

        Returns:
            Whether it is the `...` of `tuple[X, ...]`.
        """
        match node:
            case ast.Constant(value=value):
                return value is Ellipsis
        return False


class ItemReading(ListingReading, ABC):
    """The items of a Swift or TypeScript bracket that copy a value, `field: a.b`: a Swift initializer's labelled
    arguments and a TypeScript object literal's members are written alike. A class so the two readers share one
    reading; each language says which brackets are read (`SwiftShapes.labelled`, `TypeScriptShapes.literals`)."""

    def copies(self, opening: int) -> Iterator[Copy]:
        """Read the items of a bracket that copy a value.

        Args:
            opening: The index of the bracket's opening token.

        Returns:
            Each item that is a name, a `:` and a plain attribute of a value (`chained`), to the item's end.
        """
        close = self.partner.get(opening)
        if close is None:
            return
        inside = opening + 1
        for start, end in self.items(inside, close, frozenset(",")):
            field = self.word(start) or self.text(start)
            colon, value = start + 1, start + 2
            names = self.chained(value, end)
            if field is not None and self.mark(colon) == ":" and names is not None:
                yield self.lines[start], self.lines[end - 1], field, names

    def chained(self, start: int, end: int) -> tuple[str, ...] | None:
        """Read a value written as names joined by `.` (or `?.`, and a `!` after a name).

        Args:
            start: The index of the value's first token.
            end: The index just past its last.

        Returns:
            The names, where they run from `start` to `end` exactly and are two at least, the first not
            capitalised (a type, as both languages write one); None for anything else.
        """
        names: list[str] = []
        i = start
        while (word := self.word(i)) is not None and i < end:
            names.append(word)
            following = i + 1
            i += 1 + (self.mark(following) == FORCED)
            if i == end:
                return tuple(names) if len(names) > 1 and not names[0][:1].isupper() else None
            i += self.mark(i) == CHAINED
            if self.mark(i) != ".":
                return None
            i += 1
        return None


class TypeScriptShapes(ItemReading, TypeScriptListings):
    """One TypeScript file's tokens, read for its interfaces and its type aliases of object literals."""

    def found(self) -> Iterator[tuple[str, int, tuple[str, ...], tuple[str, ...]]]:
        """Each declaration's name, line, fields and the names of its bases."""
        last = len(self.tokens) - 1
        for at in range(last):
            following = at + 1
            name = self.word(following)
            if self.after_dot(at) or name is None:
                continue
            match self.word(at):
                case Keyword.INTERFACE:
                    yield from self.interface(at, name)
                case Keyword.TYPE:
                    yield from self.alias(at, name)

    def interface(self, at: int, name: str) -> Iterator[tuple[str, int, tuple[str, ...], tuple[str, ...]]]:
        """Read an interface: `interface Name<…> extends A, B<…> { … }`.

        Args:
            at: The index of its `interface`.
            name: Its name.

        Returns:
            Its name, line, fields and the names of its bases; nothing where no body follows.
        """
        past_name = at + 2
        i = self.angled(past_name)
        bases: list[str] = []
        if self.word(i) == Keyword.EXTENDS:
            i += 1
            while i < len(self.tokens) and self.mark(i) != "{":
                following = i + 1
                bases += [word] if (word := self.word(i)) is not None and self.mark(following) != "." else []
                i = self.angled(following) if self.mark(following) == "<" else following
        if self.mark(i) == "{":
            yield name, self.lines[at], self.members(i), tuple(bases)

    def alias(self, at: int, name: str) -> Iterator[tuple[str, int, tuple[str, ...], tuple[str, ...]]]:
        """Read a type alias of object literals: `type Name<…> = A & { … } & B`.

        Args:
            at: The index of its `type`.
            name: Its name.

        Returns:
            Its name, line, fields and the names of its bases, where object literals and names are joined by `&`
            and nothing follows them on the line of the last (a union, an array of one, a conditional type is no
            object type); nothing else.
        """
        past_name = at + 2
        i = self.angled(past_name)
        if self.mark(i) != "=":
            return
        fields: list[str] = []
        bases: list[str] = []
        literal, i, last = False, i + 1, i
        while i < len(self.tokens):
            if self.mark(i) == "{":
                literal, last = True, self.partner.get(i, i)
                fields += self.members(i)
                i = self.past(i)
            elif (word := self.word(i)) is not None:
                bases.append(word)
                following = i + 1
                i = self.angled(following)
                last = i - 1
            else:
                return
            if self.mark(i) != "&":
                break
            i += 1
        ends = i >= len(self.tokens) or self.mark(i) == ";" or self.lines[i] > self.lines[last]
        if literal and ends:
            yield name, self.lines[at], tuple(fields), tuple(bases)

    def angled(self, i: int) -> int:
        """Step past a type's arguments, `<…>`.

        Args:
            i: The index where they may open.

        Returns:
            The index after the `<…>` that opens at `i`; `i` when none does.
        """
        if self.mark(i) != "<":
            return i
        nesting = 0
        while i < len(self.tokens):
            if self.mark(i) == "<":
                nesting += 1
            elif self.mark(i) == ">":
                nesting -= 1
            i = self.past(i)
            if nesting == 0:
                return i
        return i

    def members(self, body: int) -> tuple[str, ...]:
        """Name the fields directly in a pair of braces.

        Args:
            body: The index of the opening brace.

        Returns:
            Each field's name: `name: T`, `name?: T`, `readonly name: T`, each first after the opening brace, a `;`
            or a `,`, or first on its line. A method is no field.
        """
        close = self.partner.get(body, len(self.tokens))
        found: list[str] = []
        i, starts, last_line = body + 1, True, self.lines[body]
        while i < close:
            if starts or self.lines[i] > last_line:
                found += [name] if (name := self.member(i)) is not None else []
            starts = self.mark(i) in (";", ",")
            last_line = self.lines[self.partner[i]] if i in self.partner else self.lines[i]
            i = self.past(i)
        return tuple(found)

    def member(self, i: int) -> str | None:
        """Read the field named at one index.

        Args:
            i: The index read.

        Returns:
            The field named there (past a `readonly`), when a `:` follows it, or a `?` and a `:`; None otherwise.
        """
        for at in (i, i + 1) if self.word(i) == Keyword.READONLY else (i,):
            name = self.word(at) or self.text(at)
            following = at + 1
            colon = following + (self.mark(following) == "?")
            if name is not None and self.mark(colon) == ":":
                return name
        return None

    def literals(self) -> Iterator[tuple[str, Copy]]:
        """Form 4: each copying item (`copies`) of an object literal whose type is written beside it, with the
        type's name."""
        for at in range(len(self.tokens)):
            typed = self.typed(at) if self.mark(at) == "{" and at in self.partner else None
            if typed is not None:
                yield from ((typed, copy) for copy in self.copies(at))

    def typed(self, at: int) -> str | None:
        """Read the type written beside an object literal.

        Args:
            at: The index of the literal's opening brace.

        Returns:
            The type's name: `name: T = {…}` before it, or `{…} satisfies T` after it; None where none is, or where
            it is more than one name (`ns.T`, `T<U>`).
        """
        close = self.partner[at]
        colon, type_before, equals = at - 3, at - 2, at - 1
        keyword, type_after, past_type = close + 1, close + 2, close + 3
        before, after = self.word(type_before), self.word(type_after)
        if before is not None and self.mark(equals) == "=" and self.mark(colon) == ":":
            return before
        if after is not None and self.word(keyword) == Keyword.SATISFIES and self.mark(past_type) not in (".", "<"):
            return after
        return None


class TypeScriptSide(Side):
    """TypeScript: each interface and object type, its bases followed through imports and re-exports."""

    language: ClassVar[Language] = Language.TYPESCRIPT

    def __init__(self, texts: Mapping[Path, str], roots: Sequence[str]) -> None:
        """Hold the TypeScript files, and the reader of their imports.

        Args:
            texts: Each TypeScript file, by its path, with its text.
            roots: The folder `@/` stands for, first; none: `@/` resolves to nothing.
        """
        super().__init__(texts, roots)
        self.reader = TypeScriptReader(texts, next(iter(self.roots), ""))

    def closed_sets(self, found: Mapping[Path, Sequence[Found]]) -> frozenset[tuple[Path, str]]:
        """Name the TypeScript closed sets: each `enum`, and each `type` that is a union of string literals
        (`ModuleSurface.enums`).

        Args:
            found: Each file's declarations; the files are what is read of it.

        Returns:
            Each one's file and name.
        """
        enums = [(path, name) for path in found for name in self.reader.surface(path).enums]
        return frozenset(enums)

    def mapped(self, path: Path, declared: frozenset[str]) -> tuple[tuple[Site, ...], int]:
        """Read the mapping sites of one TypeScript file, form 4.

        Args:
            path: The file read.
            declared: The keys of the declarations a site's target may be.

        Returns:
            Every site whose target is one of `declared` and whose value's first name is none the file imports or
            declares at its top level (a type, a namespace or a constant); and none not read.
        """
        tokens, lines = self.reader.located(path)
        surface = self.reader.surface(path)
        bound = surface.declared | surface.imports.keys() | surface.namespaces.keys()
        sites: list[Site] = []
        for name, copy in TypeScriptShapes(tokens, lines).literals():
            target = self.base(path, name)
            if target in declared and copy[3][0] not in bound:
                sites.append(Site.copied(path, self.language, Form.LITERAL, target, copy))
        return tuple(sites), 0

    def found(self, path: Path) -> list[Found]:
        """Read the interfaces and object types of one TypeScript file.

        Args:
            path: The file read.

        Returns:
            Every declaration of the file, with its fields and its bases followed through imports and re-exports.
        """
        tokens, lines = self.reader.located(path)
        found: list[Found] = []
        for name, line, own, bases in TypeScriptShapes(tokens, lines).found():
            keys = [key for base in bases if (key := self.base(path, base)) is not None]
            found.append(Found(name=name, line=line, own=tuple(map(Spelling.snake, own)), bases=tuple(keys)))
        return found

    def base(self, path: Path, name: str) -> str | None:
        """Find where a type a file names is declared.

        Args:
            path: The file the name is written in.
            name: The type's name.

        Returns:
            The key of the declaration: in this file, or where an import brought it from; None where it is not known.
        """
        surface = self.reader.surface(path)
        if name in surface.declared:
            return f"{path}:{name}"
        if name not in surface.imports:
            return None
        spec, there = surface.imports[name]
        target = self.reader.resolve(path, spec)
        origin = None if target is None else self.reader.origin(target, there)
        return None if origin is None else ":".join(origin)


class SwiftShapes(ItemReading, SwiftListings):
    """One Swift file's tokens, read for its structs and classes and their stored properties."""

    def __init__(self, tokens: Sequence[Token], lines: Sequence[int]) -> None:
        """Hold one Swift file's tokens, and what scope each is in.

        Args:
            tokens: The file's tokens.
            lines: The line each token is on.
        """
        super().__init__(tokens, lines)
        self.scope = ScopeReading(tokens, None)

    def found(self) -> Iterator[tuple[str, int, tuple[str, ...], tuple[str, ...]]]:
        """Each struct's and class's name (under the types it is nested in), line, stored properties and the
        names of its bases."""
        bodies: list[tuple[int, str]] = []
        last = len(self.tokens) - 1
        for at in range(last):
            following, past_name = at + 1, at + 2
            name = self.word(following)
            if self.word(at) not in SWIFT_NESTING or self.after_dot(at) or name is None or name in SWIFT_NOT_A_NAME:
                continue
            body, bases = self.heading(past_name)
            if body is None:
                continue
            while bodies and bodies[-1][0] < at:
                bodies.pop()
            enclosing = [n for _, n in bodies]
            outer = ".".join(enclosing)
            bodies.append((self.partner.get(body, len(self.tokens)), name))
            if self.word(at) in SWIFT_STORING:
                yield (f"{outer}.{name}" if outer else name), self.lines[at], self.stored(body), bases

    def heading(self, i: int) -> tuple[int | None, tuple[str, ...]]:
        """Read a type's heading, from after its name.

        Args:
            i: The index after the type's name.

        Returns:
            The index of the `{` that opens its body (None where none does), and the names its `:` clause lists.
        """
        bases: list[str] = []
        listing = False
        while i < len(self.tokens) and self.mark(i) not in ("{", ";", "}"):
            before, following = i - 1, i + 1
            if self.mark(i) == ":":
                listing = True
            elif self.word(i) == Keyword.WHERE:
                listing = False
            elif listing and (word := self.word(i)) is not None and self.mark(following) != "." \
                    and self.mark(before) in (":", ",", "."):
                bases.append(word)
            i = self.past(i) if self.mark(i) in ("(", "[") else i + 1
        return (i if self.mark(i) == "{" else None), tuple(bases)

    def stored(self, body: int) -> tuple[str, ...]:
        """Name the stored properties directly in a type's body.

        Args:
            body: The index of the body's opening brace.

        Returns:
            Each property that is a `let`, or a `var` with no getter, and is not `static`, spelt as one.
        """
        close, depth = self.partner.get(body, len(self.tokens)), self.at(body)[2] + 1
        found: list[str] = []
        first = body + 1
        for i in range(first, close):
            if self.word(i) not in SWIFT_PROPERTY or self.at(i)[2] != depth or self.scope.inside[i] != "{" \
                    or Keyword.STATIC in self.scope.modifiers(i):
                continue
            following = i + 1
            name = self.word(following) or self.text(following)
            if name is not None and (self.word(i) == SwiftWord.LET or not self.computed(i, depth)):
                found.append(Spelling.snake(name))
        return tuple(found)

    def computed(self, at: int, depth: int) -> bool:
        """Say whether a `var` has a getter.

        Args:
            at: The index of its `var`.
            depth: How deep in brackets the type's body puts it.

        Returns:
            Whether a `{` on its line, before any `=`, opens something other than observers.
        """
        i = at + 2
        while i < len(self.tokens) and self.lines[i] == self.lines[at]:
            if self.at(i)[2] == depth and self.mark(i) == "=":
                return False
            if self.at(i)[2] == depth and self.mark(i) == "{":
                following = i + 1
                return self.word(following) not in SWIFT_OBSERVERS
            i += 1
        return False

    def labelled(self) -> Iterator[tuple[str, Copy]]:
        """Form 3: each copying item (`copies`) of a call with labelled arguments to a name, with the name; a
        member's call (`x.Target(…)`, `Components.Schemas.Target(…)`) is none."""
        last = len(self.tokens) - 1
        for at in range(last):
            name = self.word(at)
            opening = at + 1
            if name is not None and self.mark(opening) == "(" and not self.after_dot(at):
                yield from ((name, copy) for copy in self.copies(opening))


class SwiftSide(Side):
    """Swift: each struct and class, a base found by its name where exactly one declaration has it."""

    language: ClassVar[Language] = Language.SWIFT

    def __init__(self, texts: Mapping[Path, str], roots: Sequence[str]) -> None:
        """Hold the Swift files, and each one's structs and classes once read.

        Args:
            texts: Each Swift file, by its path, with its text.
            roots: None are read: a Swift module names no file.
        """
        super().__init__(texts, roots)
        self.reader = SwiftReader(texts)
        self.shapes: dict[Path, tuple[tuple[str, int, tuple[str, ...], tuple[str, ...]], ...]] = {}

    def read(self, path: Path) -> tuple[tuple[str, int, tuple[str, ...], tuple[str, ...]], ...]:
        """Read one file's structs and classes (`SwiftShapes.found`), once.

        Args:
            path: The file read.

        Returns:
            Each one's name, line, stored properties and the names of its bases.
        """
        if path not in self.shapes:
            tokens, lines = self.reader.located(path)
            self.shapes[path] = tuple(SwiftShapes(tokens, lines).found())
        return self.shapes[path]

    @functools.cached_property
    def named(self) -> Mapping[str, tuple[str, ...]]:
        """Each declaration's own name (the last of its qualified one), and the keys of those that have it."""
        found: dict[str, list[str]] = {}
        for path in sorted(self.texts):
            for name, _, _, _ in self.read(path):
                key = f"{path}:{name}"
                found.setdefault(name.rpartition(".")[2], []).append(key)
        return {name: tuple(keys) for name, keys in found.items()}

    def found(self, path: Path) -> list[Found]:
        """Read the structs and classes of one Swift file.

        Args:
            path: The file read.

        Returns:
            Every declaration of the file, with its stored properties and each base found by its name where exactly
            one declaration has it.
        """
        found: list[Found] = []
        for name, line, own, bases in self.read(path):
            named = [self.named.get(base, ()) for base in bases]
            keys = [held[0] for held in named if len(held) == 1]
            found.append(Found(name=name, line=line, own=own, bases=tuple(keys)))
        return found

    def closed_sets(self, found: Mapping[Path, Sequence[Found]]) -> frozenset[tuple[Path, str]]:
        """Name the Swift enums (`SwiftReader.enums`).

        Args:
            found: Each file's declarations; the files are what is read of it.

        Returns:
            Each one's file and name.
        """
        enums = [(path, each.name) for path in found for each in self.reader.enums(path)]
        return frozenset(enums)

    def mapped(self, path: Path, declared: frozenset[str]) -> tuple[tuple[Site, ...], int]:
        """Read the mapping sites of one Swift file, form 3.

        Args:
            path: The file read.
            declared: The keys of the declarations a site's target may be.

        Returns:
            Every site whose type is the one declaration of its name, as a base is found, and is one of `declared`;
            and none not read.
        """
        tokens, lines = self.reader.located(path)
        sites: list[Site] = []
        for name, copy in SwiftShapes(tokens, lines).labelled():
            keys = self.named.get(name, ())
            if len(keys) == 1 and keys[0] in declared:
                sites.append(Site.copied(path, self.language, Form.LABELLED, keys[0], copy))
        return tuple(sites), 0


#: Each language's reader.
SIDES: Mapping[Language, type[Side]] = {side.language: side for side in (PythonSide, TypeScriptSide, SwiftSide)}


class Table(Frozen):
    """One table: its name, its row class and module, its columns, each other name its columns are known to leave
    as (the aliases), with the columns it carries, and the file a generator writes its model in (None: none)."""
    name: str
    row: str
    module: Path
    columns: frozenset[str]
    carried: Mapping[str, frozenset[str]]
    row_models: Path | None = None

    @property
    def key(self) -> str:
        """Its row class's key."""
        return f"{self.module}:{self.row}"

    @property
    def model(self) -> str | None:
        """The key its generated model has, where a generator writes one; None where none does."""
        return None if self.row_models is None else f"{self.row_models}:{self.row.removesuffix('Row')}"

    def meets(self, fields: frozenset[str]) -> tuple[frozenset[str], frozenset[str]]:
        """Say which columns a declaration's fields share with the table.

        Args:
            fields: The declaration's fields, spelt as one.

        Returns:
            The columns shared, and the fields that meet one. A field that is a column meets that column alone; any
            other meets each column it is another name of (`carried`). A field shares one column: the columns
            shared are the most a one-to-one meeting of fields and columns gives (`matched`).
        """
        if not self.carried:
            shared = fields & self.columns
            return shared, shared
        reach = {field: self.reached(field) for field in fields}
        meeting = [field for field, columns in reach.items() if columns]
        met = frozenset(meeting)
        wide = [columns for columns in reach.values() if len(columns) > 1]
        if not wide:
            return frozenset().union(*reach.values()), met
        return self.matched(met), met

    def reached(self, field: str) -> frozenset[str]:
        """Name the columns one field meets.

        Args:
            field: The field, spelt as one.

        Returns:
            The field itself where it is a column; else each column it is another name of (`carried`).
        """
        if field in self.columns:
            return frozenset({field})
        return self.carried.get(field, frozenset()) & self.columns

    def matched(self, met: frozenset[str]) -> frozenset[str]:
        """Meet fields and columns one to one, as many as can be.

        Args:
            met: The fields that meet a column (`reached`).

        Returns:
            The columns met: each field placed in turn on a column it reaches, moving the fields before it along a
            path to other columns they reach where that frees one (an augmenting path, breadth first).
        """
        holder: dict[str, str] = {}
        placed: dict[str, str] = {}
        for start in sorted(met):
            came: dict[str, str] = {}
            waiting, free = [start], None
            while waiting and free is None:
                field = waiting.pop(0)
                unvisited = self.reached(field) - came.keys()
                for column in sorted(unvisited):
                    came[column] = field
                    if column not in holder:
                        free = column
                        break
                    waiting.append(holder[column])
            while free is not None:
                field = came[free]
                before = placed.get(field)
                holder[free], placed[field] = field, free
                free = before
        return frozenset(holder)

    def carrying(self, aliases: Iterable[Mined]) -> Table:
        """Carry the mined aliases that hold for the table.

        Args:
            aliases: The mined aliases read.

        Returns:
            The table with each alias that is its own, or every table's with its column, carried too.
        """
        carried = {name: set(columns) for name, columns in self.carried.items()}
        for alias in aliases:
            if alias.table in (None, self.name) and alias.column in self.columns:
                carried.setdefault(alias.name, set()).add(alias.column)
        held = {name: frozenset(columns) for name, columns in carried.items()}
        return Table(name=self.name, row=self.row, module=self.module, columns=self.columns, carried=held,
                     row_models=self.row_models)


class Representation(Frozen):
    """A declaration that represents a table: the columns it shares of the table's, and how many of its fields
    meet one."""
    table: str
    declaration: Declaration
    columns: tuple[str, ...]
    of_columns: int
    fields: int
    met: int

    def rank(self) -> tuple[int, float, str]:
        """Which of a declaration's tables it counts for, the least first: the most columns shared, then the
        largest part of the table's, then the table's name."""
        return -len(self.columns), -len(self.columns) / self.of_columns, self.table

    def order(self) -> tuple[Path, int]:
        return self.declaration.path, self.declaration.found.line

    @property
    def entry(self) -> str:
        """How the record names it: its file and its name, never its line, which moves with any edit above it."""
        return self.declaration.key

    def said(self) -> str:
        found = self.declaration.found
        return (f"{self.declaration.path}:{found.line} {found.name}: shares {', '.join(self.columns)} "
                f"({self.met} of its {self.fields} fields, {self.met * 100 // self.fields}%)")


class Census:
    """One tree's tables, its declarations in the three languages, and which represent which table."""

    def __init__(self, checkout: Checkout, surveyed: Surveyed, changes: Changes, duplication: Duplication,
                 declared: type[Declared], mine: bool = True) -> None:
        """Hold what a census of one tree reads.

        Args:
            checkout: The tree read: its files and their texts, at a commit or as they are.
            surveyed: The repository's components (each language's roots) and its unopened files.
            changes: Its roots, its generated files, and where its Python imports are found.
            duplication: The other names its columns travel under, its generated models' file, its tests' helpers.
            declared: Its `Declared`: what the tree declares, its tables and their columns among them.
            mine: Whether the aliases mapping code shows count too (`mined`); the sites and the hops are read either
                way.
        """
        self.checkout, self.surveyed, self.changes, self.duplication = checkout, surveyed, changes, duplication
        self.aliases = duplication.aliases
        self.mine = mine
        self.declared = declared(checkout)
        self.rule = SourceRule(checkout.tree.root)

    @functools.cached_property
    def tables(self) -> Mapping[str, Table]:
        """Every table whose columns are read, by its name."""
        columns = self.declared.columns
        found: dict[str, Table] = {}
        for (module, row), name in sorted(self.declared.tables.items()):
            if (module, row) not in columns:
                continue
            if name in found:
                both = f"{name}: {found[name].module}:{found[name].row} and {module}:{row}"
                raise TwoTablesOneName(both)
            carried: dict[str, set[str]] = {}
            for alias in self.aliases:
                if alias.table == name:
                    carried.setdefault(alias.name, set()).add(alias.column)
            held = {a: frozenset(c) for a, c in carried.items()}
            found[name] = Table(name=name, row=row, module=module, columns=columns[(module, row)], carried=held,
                                row_models=self.duplication.row_models)
        return found

    @functools.cached_property
    def unread(self) -> tuple[str, ...]:
        """The tables whose columns the repository's `Declared` does not read."""
        names = [name for key, name in self.declared.tables.items() if key not in self.declared.columns]
        return tuple(sorted(names))

    @functools.cached_property
    def paths(self) -> Mapping[Language, tuple[Path, ...]]:
        """Each language's files under the repository's roots (`Changes.roots`), but those never opened."""
        found: dict[Language, tuple[Path, ...]] = {}
        for language in Language:
            kept = [p for p in self.checkout.files if p.split("/")[0] in self.changes.roots
                    and p.endswith(language.config.suffixes) and self.surveyed.opened(p)]
            found[language] = tuple(kept)
        return found

    def written(self, path: Path) -> Written:
        """Say who wrote a file.

        Args:
            path: The file's path.

        Returns:
            GENERATED for a file a generator writes (`Changes.generated`), TEST for a test or a test's helper
            (`Duplication.harness`), and HAND for any other.
        """
        generated = (fnmatch.fnmatchcase(path, pattern) for pattern in self.changes.generated)
        if any(generated):
            return Written.GENERATED
        if self.rule.is_test(path) or path.startswith(self.duplication.harness):
            return Written.TEST
        return Written.HAND

    @functools.cached_property
    def roots(self) -> Mapping[Language, tuple[str, ...]]:
        """Where each language's names are resolved: Python's import roots (`Changes.import_roots`, then each Python
        component's), and each other language's components' (`Component.resolving`)."""
        found: dict[Language, list[str]] = {language: [] for language in Language}
        found[Language.PYTHON] += self.changes.import_roots
        for component in self.surveyed.components:
            found[component.language] += component.resolving()
        return {language: tuple(dict.fromkeys(roots)) for language, roots in found.items()}

    @functools.cached_property
    def sides(self) -> Mapping[Language, Side]:
        """Each language's reader, over its files (`paths`)."""
        return {language: SIDES[language](self.checkout.texts(paths), self.roots[language])
                for language, paths in self.paths.items()}

    @functools.cached_property
    def declarations(self) -> Mapping[str, Declaration]:
        """Every declaration of the three languages, by its key (`<path>:<name>`)."""
        found: dict[str, Declaration] = {}
        for language, side in self.sides.items():
            for path in sorted(side.texts):
                for each in side.found(path):
                    declaration = Declaration(path=path, language=language, written=self.written(path), found=each)
                    found.setdefault(declaration.key, declaration)
        return found

    @functools.cached_property
    def rows(self) -> frozenset[str]:
        """The keys of every table's row class and of each class derived from one."""
        keys = [table.key for table in self.tables.values()]
        tables = frozenset(keys)
        derived = [key for key in self.declarations if self.reaches(key, tables, frozenset())]
        return frozenset(derived)

    @functools.cached_property
    def owners(self) -> Mapping[str, str]:
        """The table each row class, class derived from one and generated model is, by its key."""
        found = {table.model: table.name for table in self.tables.values() if table.model in self.declarations}
        for key in self.rows:
            found |= {key: t.name for t in self.tables.values() if self.reaches(key, frozenset({t.key}), frozenset())}
        return found

    @functools.cached_property
    def mapping(self) -> tuple[tuple[Site, ...], int]:
        """Every mapping site of the hand-written files, in its language's forms, and how many assignments between
        attributes were not read for their left side's type not being said (form 2)."""
        sites: list[Site] = []
        skipped = 0
        declared = frozenset(self.declarations)
        for side in self.sides.values():
            hand = [p for p in side.texts if self.written(p) is Written.HAND]
            for path in sorted(hand):
                found, missed = side.mapped(path, declared)
                sites += found
                skipped += missed
        return tuple(sites), skipped

    def read(self, site: Site) -> bool:
        """Say whether a mapping site is read.

        Args:
            site: The site.

        Returns:
            Whether it is read: an assignment (form 2) only into a table's row class or model, any other form always.
        """
        return site.form is not Form.ASSIGNMENT or site.target in self.owners

    @functools.cached_property
    def mined(self) -> tuple[Mined, ...]:
        """The aliases the mapping sites show, by the header's rules, in the order of the sites; none where the
        census does not mine (`mine`)."""
        found = (alias for site in self.mapping[0] if self.mine and self.read(site) for alias in self.shown(site))
        return tuple(found)

    def shown(self, site: Site) -> Iterator[Mined]:
        """Read the alias one mapping site shows, if it shows one.

        Args:
            site: The site.

        Returns:
            Into a row class or model, that table's column under the value's name, where the value's declaration is
            said or everywhere; into any other declaration, its field carrying the column the value names, for the
            value's table where said or for every table with it.
        """
        owner = self.owners.get(site.target)
        if site.attribute == site.field:
            return
        if owner is not None:
            table = self.tables[owner]
            if site.field in table.columns and site.attribute not in table.columns:
                yield Mined(table=owner, column=site.field, name=site.attribute, declaration=site.source, site=site)
            return
        if site.field not in self.fields(site.target):
            return
        source = None if site.source is None else self.owners.get(site.source)
        a_column = (site.attribute in t.columns for t in self.tables.values())
        if source is not None and site.attribute in self.tables[source].columns \
                and site.field not in self.tables[source].columns:
            yield Mined(table=source, column=site.attribute, name=site.field, declaration=site.target, site=site)
        elif source is None and any(a_column):
            yield Mined(table=None, column=site.attribute, name=site.field, declaration=site.target, site=site)

    @functools.cached_property
    def by_scope(self) -> Mapping[str | None, tuple[Mined, ...]]:
        """The mined aliases by where they hold: a declaration's key, or None for every declaration."""
        found: dict[str | None, list[Mined]] = {}
        for alias in self.mined:
            found.setdefault(alias.declaration, []).append(alias)
        return {scope: tuple(aliases) for scope, aliases in found.items()}

    @functools.cached_property
    def counting(self) -> Mapping[str, Table]:
        """Each table as it counts for every declaration: with the mined aliases that hold in every one."""
        every = self.by_scope.get(None, ())
        return {name: table.carrying(every) for name, table in self.tables.items()}

    def table_for(self, key: str, table: Table) -> Table:
        """Make a table as it counts for one declaration.

        Args:
            key: The declaration's key.
            table: The table.

        Returns:
            The table with the mined aliases that hold in every declaration, and those that hold in this one alone.
        """
        own = [alias for alias in self.by_scope.get(key, ()) if alias.table in (None, table.name)]
        counted = self.counting[table.name]
        return counted.carrying(own) if own else counted

    @functools.cached_property
    def hops(self) -> Mapping[str, int]:
        """For each table, the sites read (`read`) that copy one of its columns: into its row class or model, or out
        of a value whose declaration the function says is one."""
        count: Counter[str] = Counter()
        for site in (s for s in self.mapping[0] if self.read(s)):
            ends = ((site.target, site.field), (site.source, site.attribute))
            owners = {owner for key, name in ends if key is not None and (owner := self.owners.get(key)) is not None
                      and name in self.tables[owner].columns}
            count.update(owners)
        return {name: count[name] for name in sorted(self.tables)}

    @functools.cached_property
    def found_alone(self) -> tuple[Alias, ...]:
        """The entries of `aliases` that a mined alias shows too: the same column and name, for its table."""
        found: list[Alias] = []
        for alias in self.aliases:
            same = (mined.column == alias.column and mined.name == alias.name and mined.table in (alias.table, None)
                    for mined in self.mined)
            if any(same):
                found.append(alias)
        return tuple(found)

    def reaches(self, key: str, targets: frozenset[str], seen: frozenset[str]) -> bool:
        """Say whether a declaration is one of some others, or derived from one.

        Args:
            key: The declaration's key.
            targets: The keys of the others.
            seen: The keys already followed on the way here, which are not followed again.

        Returns:
            Whether `key` is one of `targets`, or a base of it is, through declarations of this tree.
        """
        declaration = self.declarations.get(key)
        if key in targets:
            return True
        if declaration is None or key in seen:
            return False
        followed = seen | {key}
        reached = (self.reaches(base, targets, followed) for base in declaration.found.bases)
        return any(reached)

    def fields(self, key: str, seen: frozenset[str] = frozenset()) -> frozenset[str]:
        """Name a declaration's fields.

        Args:
            key: The declaration's key.
            seen: The keys already followed on the way here, which are not followed again.

        Returns:
            Its own fields, and its bases' that are declared here; none for a declaration not of this tree.
        """
        declaration = self.declarations.get(key)
        if declaration is None or key in seen:
            return frozenset()
        followed = seen | {key}
        inherited = (self.fields(base, followed) for base in declaration.found.bases)
        return frozenset(declaration.found.own).union(*inherited)

    def represents(self, declaration: Declaration) -> Representation | None:
        """Find the table a declaration represents, if it represents one.

        Args:
            declaration: The declaration.

        Returns:
            Its representation of the table it shares the most columns with, by `Representation.rank`; None where it
            represents none, has no field of its own, or is a row class.
        """
        if not declaration.found.own or declaration.key in self.rows:
            return None
        fields = self.fields(declaration.key)
        candidates: list[Representation] = []
        for table in self.tables.values():
            columns, met = self.table_for(declaration.key, table).meets(fields)
            if len(columns) >= REPRESENTATIONS.at_least and len(met) >= REPRESENTATIONS.share * len(fields):
                candidates.append(Representation(table=table.name, declaration=declaration,
                                                 columns=tuple(sorted(columns)), of_columns=len(table.columns),
                                                 fields=len(fields), met=len(met)))
        return min(candidates, key=Representation.rank, default=None)

    @functools.cached_property
    def representations(self) -> tuple[Representation, ...]:
        """Every representation, of every kind of file, in the order of its file and line."""
        found = (self.represents(d) for d in self.declarations.values())
        present = (r for r in found if r is not None)
        return tuple(sorted(present, key=Representation.order))

    def of(self, written: Written) -> Mapping[str, tuple[Representation, ...]]:
        """Gather the representations of each table by who wrote their files.

        Args:
            written: Who wrote the files of the representations gathered.

        Returns:
            Each table, and the representations of it whose files `written` wrote.
        """
        found: dict[str, tuple[Representation, ...]] = {}
        for name in self.tables:
            kept = [r for r in self.representations if r.table == name and r.declaration.written is written]
            found[name] = tuple(kept)
        return found

    @functools.cached_property
    def shapes(self) -> tuple[Declaration, ...]:
        """The hand-written declarations that are shapes of their own: each with a field of its own, and no
        table's row class."""
        shapes = [d for d in self.declarations.values()
                  if d.written is Written.HAND and d.found.own and d.key not in self.rows]
        return tuple(shapes)

    @functools.cached_property
    def counted(self) -> Mapping[str, int]:
        """How many shapes (`shapes`) each language has."""
        languages = (declaration.language for declaration in self.shapes)
        count = Counter(languages)
        return {language.value: count[language] for language in Language}

    @functools.cached_property
    def same(self) -> tuple[tuple[str, ...], ...]:
        """Each set of shapes (`shapes`) of one language that declare the same fields, `REPRESENTATIONS.same_at_least`
        or more: their keys, in order."""
        sets: dict[tuple[Language, frozenset[str]], list[str]] = {}
        for declaration in self.shapes:
            fields = self.fields(declaration.key)
            if len(fields) >= REPRESENTATIONS.same_at_least:
                sets.setdefault((declaration.language, fields), []).append(declaration.key)
        shared = [tuple(sorted(keys)) for keys in sets.values() if len(keys) > 1]
        return tuple(sorted(shared))

    def model_of(self, table: str) -> str:
        """Say what to use instead of a representation of a table.

        Args:
            table: The table's name.

        Returns:
            Its generated model, where the tree has one, or else its row class, with the file it is in.
        """
        row = self.tables[table]
        if row.model is not None and row.model in self.declarations:
            return f"`{row.model.rpartition(':')[2]}` in {row.row_models}"
        return f"its row class `{row.row}` in {row.module}"


class TwoTablesOneName(Exception):
    """Two tables of the tree share a name, which the record keys tables by."""


class Record(Kept):
    """What the count's record holds: each table and its hand-written representations, each set of declarations
    with the same fields (`Census.same`), how many declarations each language has (`Census.counted`), and each
    table's hops (`Census.hops`). It is handed back to be written (`Floor.answered`), never dumped."""
    tables: dict[str, tuple[str, ...]]
    same: tuple[tuple[str, ...], ...]
    declarations: dict[str, int]
    hops: dict[str, int]

    #: What each number of the record says of itself (`regression_linter.metrics`).
    metrics: ClassVar[Mapping[str, Metric]] = MappingProxyType({
        "tables": Metric(
            antipattern=Antipattern.DUPLICATION, source=PRAGMATIC_PROGRAMMER, better=Better.LOWER,
            advice="Use the table's generated model, or its row class, where a declaration repeats its columns; a "
                   "shape that needs fewer of them takes the model and reads the fields it needs.",
            not_a_fix="Renaming the copied fields so they no longer meet the columns, which hides the copy and keeps "
                      "the second representation."),
        "same": Metric(
            antipattern=Antipattern.DATA_CLUMPS, source=REFACTORING, better=Better.LOWER,
            advice="Keep one of the declarations that hold the same fields, and have the others use it.",
            not_a_fix="Adding a field to one of them so the sets differ, which keeps both shapes."),
        "declarations": NOT_JUDGED,
        "hops": NOT_JUDGED,
    })

    @classmethod
    def of(cls, census: Census) -> Record:
        """Make the record a tree's census says.

        Args:
            census: The tree's census.

        Returns:
            The record: each table with its hand-written representations by file and name, in order, the sets with
            the same fields, each language's count of declarations, and each table's hops.
        """
        tables: dict[str, tuple[str, ...]] = {}
        for name, found in sorted(census.of(Written.HAND).items()):
            entries = [r.entry for r in found]
            tables[name] = tuple(sorted(entries))
        return cls(tables=tables, same=census.same, declarations=dict(census.counted), hops=dict(census.hops))


class Verdict(Standing):
    """How the tree stands against the record (`floors.Standing`): a table with more representations than its
    record is a rise, and so is a new set with the same fields; a language's count and a table's hops are
    measures."""

    @classmethod
    def of(cls, census: Census, record: Record, keeping: Keeping) -> Verdict:
        """Hold a tree's census against the record.

        Args:
            census: The tree's census.
            record: The record it is held against.
            keeping: How the repository keeps the record: what is said on a fall, and the command that writes it.

        Returns:
            Each thing that does not stand as the record says: the tables (`by_table`), the sets with the same
            fields (`by_fields`), and the measures (`by_measure`), in that order.
        """
        now = Record.of(census)
        fallen = keeping.fallen.format(command=keeping.lock_in)
        found = cls.by_table(census, now, record, keeping)
        found += cls.by_fields(now, record)
        rose = [finding for finding, _ in found if finding is Finding.ROSE]
        if not rose and now.same != record.same:
            found.append((Finding.FELL, f"FELL the same fields: {len(record.same)} sets -> {len(now.same)}. {fallen}"))
        found += cls.by_measure(now, record, keeping)
        return cls(findings=tuple(found))

    @staticmethod
    def by_table(census: Census, now: Record, record: Record, keeping: Keeping) -> list[tuple[Finding, str]]:
        """Hold each table's representations against the record's.

        Args:
            census: The tree's census, which says each representation that arrived.
            now: The record the tree makes.
            record: The record it is held against.
            keeping: How the repository keeps the record: what is said on a fall, and the command that writes it.

        Returns:
            A rise, naming each declaration that arrived; a fall; other declarations named; and a table gone.
        """
        fallen = keeping.fallen.format(command=keeping.lock_in)
        found: list[tuple[Finding, str]] = []
        for table, entries in now.tables.items():
            floor = record.tables.get(table, ())
            arrived = list((Counter(entries) - Counter(floor)).elements())
            if len(entries) > len(floor):
                named = [r.said() for r in census.of(Written.HAND)[table] if r.entry in arrived]
                found.append((Finding.ROSE, "\n    ".join([
                    f"ROSE {table}: {len(entries)} hand-written declarations repeat its columns, the record holds "
                    f"{len(floor)}. Use the table's model instead, {census.model_of(table)}:", *named])))
            elif len(entries) < len(floor):
                found.append((Finding.FELL, f"FELL {table}: {len(floor)} -> {len(entries)}. {fallen}"))
            elif arrived:
                found.append((Finding.MOVED, f"MOVED {table}: the record names other declarations; {keeping.lock_in}"))
        found += [(Finding.GONE, f"GONE {table}: no such table now; {keeping.lock_in}") for table in record.tables
                  if table not in now.tables]
        return found

    @staticmethod
    def by_fields(now: Record, record: Record) -> list[tuple[Finding, str]]:
        """Hold the sets with the same fields against the record's.

        Args:
            now: The record the tree makes.
            record: The record it is held against.

        Returns:
            A rise for each set the record does not hold together; a set the record holds, whole or with members
            since gone, is no rise.
        """
        found: list[tuple[Finding, str]] = []
        held = [frozenset(keys) for keys in record.same]
        for keys in now.same:
            members = frozenset(keys)
            holding = (members <= other for other in held)
            if not any(holding):
                found.append((Finding.ROSE, "\n    ".join([
                    f"ROSE the same fields: {len(keys)} hand-written declarations declare the same fields, and the "
                    "record does not hold them together. Use one:", *keys])))
        return found

    @staticmethod
    def by_measure(now: Record, record: Record, keeping: Keeping) -> list[tuple[Finding, str]]:
        """Hold the measures against the record's: each language's count and each table's hops.

        Args:
            now: The record the tree makes.
            record: The record it is held against.
            keeping: How the repository keeps the record: the command that writes it.

        Returns:
            One finding for each language whose count moved, then one for each table whose hops moved, by name.
        """
        found = [(Finding.COUNTED, f"COUNTED {language}: {record.declarations.get(language, 0)} -> {count} "
                                   f"hand-written declarations; {keeping.lock_in}")
                 for language, count in now.declarations.items() if record.declarations.get(language) != count]
        tables = record.hops.keys() | now.hops.keys()
        found += [(Finding.COUNTED, f"COUNTED hops of {table}: {record.hops.get(table, 0)} -> {now.hops.get(table, 0)} "
                                    f"mapping sites; {keeping.lock_in}")
                  for table in sorted(tables) if record.hops.get(table) != now.hops.get(table)]
        return found


class Report:
    """The census as a person reads it: the tables, the most represented first, and the totals."""

    def __init__(self, census: Census) -> None:
        """Hold the census read out.

        Args:
            census: The tree's census.
        """
        self.census = census

    @staticmethod
    def by_count(item: tuple[str, tuple[Representation, ...]]) -> tuple[int, str]:
        """Order a table by its representations.

        Args:
            item: A table's name and its representations.

        Returns:
            The key that puts the most represented first, then orders by name.
        """
        return -len(item[1]), item[0]

    def lines(self) -> Iterator[str]:
        """The census, line by line: the tables (`tables`), the shapes (`shapes`) and the mapping sites (`mapping`)."""
        yield from self.tables()
        yield from self.shapes()
        yield from self.mapping()

    def tables(self) -> Iterator[str]:
        """The tables: the totals, each table's count by language, the most represented first, and its
        hand-written representations."""
        hand, generated, tests = (self.census.of(w) for w in (Written.HAND, Written.GENERATED, Written.TEST))
        languages = (r.declaration.language for found in hand.values() for r in found)
        by_language = Counter(languages)
        each = (f"{language} {by_language[language]}" for language in Language)
        per_language = ", ".join(each)
        yield (f"{sum(map(len, hand.values()))} hand-written declarations repeat a table's columns over "
               f"{len(self.census.tables)} tables: {per_language}"
               f"; apart, generated {sum(map(len, generated.values()))}, tests {sum(map(len, tests.values()))}")
        yield f"{'table':32} {'count':>5} {'python':>6} {'typescript':>10} {'swift':>5} {'generated':>9} {'tests':>5}"
        ranked = [name for name, _ in sorted(hand.items(), key=Report.by_count)]
        for name in ranked:
            written_in = (r.declaration.language for r in hand[name])
            count = Counter(written_in)
            yield (f"{name:32} {len(hand[name]):>5} {count[Language.PYTHON]:>6} {count[Language.TYPESCRIPT]:>10} "
                   f"{count[Language.SWIFT]:>5} {len(generated[name]):>9} {len(tests[name]):>5}")
        for name in (n for n in ranked if hand[n]):
            yield f"\n{name} ({len(hand[name])})"
            yield from (f"  {r.said()}" for r in hand[name])

    def shapes(self) -> Iterator[str]:
        """The shapes: each language's count, the sets with the same fields, the representations generated files
        hold, and the tables whose columns are not read."""
        counts = (f"{language} {count}" for language, count in self.census.counted.items())
        yield "\nhand-written declarations with a field of their own: " + ", ".join(counts)
        yield (f"\nthe same fields, {REPRESENTATIONS.same_at_least} or more, in one language "
               f"({len(self.census.same)} sets):")
        yield from (f"  {', '.join(keys)}" for keys in self.census.same)
        yield "\ngenerated, not counted:"
        generated = self.census.of(Written.GENERATED)
        yield from (f"  {name}: {r.said()}" for name in sorted(generated) for r in generated[name])
        if self.census.unread:
            yield f"\ntables whose columns are not read (the repository's Declared reads none): {', '.join(self.census.unread)}"

    def mapping(self) -> Iterator[str]:
        """The mapping sites: the aliases they show, by table, each with the file and lines that show it; the
        entries of the aliases they show too; the assignments not read; and the hops, the most first."""
        sites, skipped = self.census.mapping
        mined = self.census.mined
        kinds = ((m.site.language, m.site.form) for m in mined)
        forms = Counter(kinds)
        each = (f"{language} {form} {count}" for (language, form), count in sorted(forms.items()))
        per_form = ", ".join(each)
        yield f"\naliases mined from mapping code: {len(mined)}, from {len(sites)} mapping sites ({per_form})"
        tables = {m.table or "" for m in mined}
        for table in sorted(tables):
            held = [m for m in mined if (m.table or "") == table]
            yield f"  {table or 'every table with the column'} ({len(held)})"
            yield from (f"    {m.said()}" for m in held)
        yield "\nentries of the aliases a mapping site shows too (to take out, or keep):"
        yield from (f"  {a.table}.{a.column} <- {a.name} ({a.shown_in})" for a in self.census.found_alone)
        yield f"\nassignments between attributes not read, their left side's type not said in the function: {skipped}"
        yield "\nhops, the mapping sites that copy a table's column, the most first:"
        yield from (f"  {name:32} {count:>5}" for name, count in sorted(self.census.hops.items(), key=Report.by_hops)
                    if count)

    @staticmethod
    def by_hops(item: tuple[str, int]) -> tuple[int, str]:
        """Order a table by its hops.

        Args:
            item: A table's name and its hops.

        Returns:
            The key that puts the most hops first, then orders by name.
        """
        return -item[1], item[0]


class Cli:
    """`[--write | --init | --report [--at SHA]]`: the count held against its record, answered as text and the
    record to write."""

    @staticmethod
    def main(argv: Sequence[str], repository: Repository, changes: Changes, surveyed: Surveyed,
             duplication: Duplication, declared: type[Declared], keeping: Keeping) -> Answer:
        """Answer the command line.

        Args:
            argv: The command line's arguments, without the program's name.
            repository: The repository whose tree is read and whose record is held.
            changes: Its roots, generated files and Python import roots.
            surveyed: Its components and unopened files.
            duplication: Its aliases, generated models' file and tests' helpers.
            declared: Its `Declared`.
            keeping: How it keeps the record.

        Returns:
            What was said, the exit code (`floors.Floor.answered`), and the record to write where one is.
        """
        ap = Floor.parser((__doc__ or "").splitlines()[0], "print every table and its representations")
        ap.add_argument("--at", metavar="SHA", help="with --report: the tree of a commit, not the working tree")
        args = ap.parse_args(argv)
        checkout = NamedToday(RepoTree(repository.root, repository.renames), args.at)
        census = Census(checkout, surveyed, changes, duplication, declared)
        floor = Floor.kept(repository.root, keeping)
        now = Record.of(census)
        standing = Verdict.of(census, Record.load(floor.path), keeping) if floor.standing() else None
        return floor.answered(report=args.report, init=args.init, write=args.write, lines=Report(census).lines(),
                              now=now, standing=standing)


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
