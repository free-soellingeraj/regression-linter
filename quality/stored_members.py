"""THE STORED MEMBERS: every column that stores a member of a closed set, and every member it has ever
been able to hold, in a record that only grows (`tools/ci/quality/stored_members.json`).

Removing or renaming a member of a closed set that rows may hold is a change to stored data, and
nothing in a diff says so: the rows are in a database no diff shows. A column typed
`Member(<StrEnum>)` (`node.models.Member`) raises when a row whose value is no member is
read. On 2026-11-26 every rate-limited door of the local server answered 500, sign-in and the public
Attestation page among them: the passkey sign-in had left the code on 2026-11-23 (4b915ee31) with two
members of `RatePolicy`, `passkey_options_ip` and `passkey_verify_ip`; their rows stayed in
`matterboard_rate_state`, and the limiter's clean-up read every lapsed row. A comment beside
`RatePolicy.BIO_CONTACT_IP` described the hazard for a rename, and nothing held it. This holds it.

THE POPULATION is derived from the source, read and never imported. Each database (`Database`) names
its models module and the declarative base its tables derive: the supervisory database's
`Supervisory`, and the storage node's `MirrorTable` (an account's file), `DirectoryTable` and
`SpoolTable`. A table is a class that derives the base and names its `__tablename__`; its columns are
each `Mapped[...]` attribute of it and of the classes it derives (its shapes), but a
`relationship(...)`. A column STORES A CLOSED SET when its type is `Member(<set>)`, when its annotation
names a set and it is given no type under a base that hands SQLAlchemy the map of kinds (`KINDS`), or when its
annotation names a `StrEnum` it keeps through an explicit type such as `String` (read back as text, so
nothing raises, and the value is still the set's). A name is followed through the imports of the module
that writes it to the class that declares it (`source_graph.PythonReader.origin`), and a set's members
are read from that class's own body: each assignment of a string literal, or of `auto()` (the name in
lower case, as `StrEnum` makes it).

A SET BUILT AT RUN TIME IS REFUSED, never guessed (`Unread`, and the check is red): `Member(...)` of
anything but a name; a name that is no class (`StrEnum("X", ...)`, a set made by a call); a member
assigned anything but a string literal or `auto()`; a column whose annotation and `Member` name two
sets; and a column the database would keep some other way, SQLAlchemy's `Enum` (which keeps names) or a
`StrEnum` annotation with no type (which SQLAlchemy makes one of).

THE RECORD holds, for each database and each column (`<table>.<column>`), the set (its module and name,
for a reader) and every member the column has ever been able to hold. `--write` adds a column and a
member by itself, and never removes one: a member that left its set stays, and so does a column that
left the models. What the record says of a member or a column that left is written by hand, in the
change that removes it:

  * `rows`, by member: the revision of the column's database's history that deletes or rewrites the
    rows holding that value;
  * `moved_to`, of a column: its new `<table>.<column>`, when the column or its table was renamed and
    the rows went with it. `--write` carries its members there, where they are held as any other;
  * `gone`, of a column: the revision that drops its table or the column, and the rows with it.

THE CHECK (`--check`, the default; `python -m tools.ci.generators.regen --check`; `tools/tests/test_stored_members.py`) is
red when the record is not what `--write` makes of it (a column or a member it lacks, a set renamed);
when a member of the record is no longer in its column's set and names no `rows` revision; when a column
of the record stores no set any more and says neither `moved_to` nor `gone`, and a member of it names no
`rows` revision; and when a claim does not hold.

A CLAIM IS HELD TO THE REVISION'S OWN TEXT. The revision is on the line of the column's database's
history (its folder of Alembic scripts, read by `revision` and `down_revision` from the one no revision
follows), and outside its `downgrade` it holds, for `rows`, a SQL statement written as one string
literal that deletes from the column's table or updates it, whose WHERE names the column and the value
as a SQL string:

    DELETE FROM matterboard_rate_state WHERE policy IN ('passkey_options_ip', 'passkey_verify_ip')
    UPDATE grant_records SET access = 'read' WHERE access = 'peek'

and, for `gone`, `op.drop_table("<table>")`, `op.drop_column("<table>", "<column>")`, a `drop_column`
inside `op.batch_alter_table("<table>")`, or the same as SQL (`DROP TABLE`, `ALTER TABLE ... DROP
COLUMN`). A column is named by its own name or by any the record moved to it. A statement is read by
its tokens (`Sql`), never searched as text: the value in a comment, in the SET clause, or inside a
longer string is not the value. A statement put together at run time (a name from a loop, strings
joined, as mirror 0009 drops its columns) is not read and does not count: write it out.

A RENAMED SET is no change to stored data: a member is its value, and the record's `set` follows the new
name at `--write`. A RENAMED MEMBER keeps its value, or is one member removed and one added. A RENAMED
COLUMN OR TABLE is `moved_to`.

    prototypes/server/.venv/bin/python -m tools.ci.quality.stored_members --check     # the default
    prototypes/server/.venv/bin/python -m tools.ci.quality.stored_members --write     # only grows
    prototypes/server/.venv/bin/python -m tools.ci.quality.stored_members --columns   # the population
"""
from __future__ import annotations

import argparse
import ast
import json
import pathlib
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum
from types import MappingProxyType
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict, Field

from tools.ci.readers.repo_tree import RepoTree
from tools.ci.readers.source_graph import Path, PythonReader
from tools.ci.root import REPO

THIS = "tools/ci/quality/stored_members.py"
RECORD = "tools/ci/quality/stored_members.json"
REWRITE = f"prototypes/server/.venv/bin/python -m tools.ci.quality.stored_members --write"
NODE, SERVER = "prototypes/node", "prototypes/server"
#: The node's models, a module to each database, and the module of what every table shares, which
#: declares `Member`.
NODE_MODELS = f"{NODE}/node/models"
NODE_BASE = f"{NODE_MODELS}/base.py"
#: Where the two components' packages are imported from.
ROOTS = (NODE, SERVER)
#: The packages read: the models, every module they name a set from, and the histories.
PACKAGES = (f"{NODE}/node/", f"{SERVER}/server/")
#: What a column's annotation and its type are written with, and the calls that make neither.
MAPPED, MEMBER, AUTO = "Mapped", "Member", "auto"
#: What a declarative base hands SQLAlchemy so that a column annotated with a closed set, and given no type,
#: is a `Member` of that set (`node.models.base.COLUMN_KINDS`, 2026-11-30: a column states its
#: kind once). A base without it leaves such a column to SQLAlchemy's own Enum, which keeps names.
KINDS_HANDED, KINDS = "type_annotation_map", "COLUMN_KINDS"
#: SQLAlchemy's own `Enum`, which keeps a member's name, not its value.
SQLALCHEMY_ENUM = "sqlalchemy.Enum"
#: Alembic's operations, as a revision names them.
ALEMBIC_OP = "alembic.op"
#: A history's own statements are its `upgrade`'s; what `downgrade` does undoes them.
DOWNGRADE = "downgrade"


class Unread(Exception):
    """A column or a set the source cannot be read as: built at run time, or kept some other way."""


class Database(StrEnum):
    """Each database whose tables may store a closed set: the server's, and the storage node's three."""
    SUPERVISORY = "supervisory"
    MIRROR = "mirror"            # an account's file
    DIRECTORY = "directory"
    SPOOL = "spool"

    @property
    def place(self) -> Place:
        """Where it is declared."""
        return _PLACES[self]


class Place(NamedTuple):
    """Where a database is declared: its models module, the base its tables derive, its history's folder."""
    models: Path
    base: str
    history: Path


_PLACES: Mapping[Database, Place] = MappingProxyType({
    Database.SUPERVISORY: Place(f"{SERVER}/server/models.py", "Supervisory",
                                f"{SERVER}/server/migrations/versions"),
    Database.MIRROR: Place(f"{NODE_MODELS}/mirror.py", "MirrorTable", f"{NODE}/node/migrations/mirror/versions"),
    Database.DIRECTORY: Place(f"{NODE_MODELS}/directory.py", "DirectoryTable",
                              f"{NODE}/node/migrations/directory/versions"),
    Database.SPOOL: Place(f"{NODE_MODELS}/spool.py", "SpoolTable", f"{NODE}/node/migrations/spool/versions")})


class StoredAs(StrEnum):
    """How a column keeps a member."""
    MEMBER = "member"    # `Member(<set>)`: a value that is no member raises when its row is read
    TEXT = "text"        # an explicit text type under a set's annotation: read back as text, never checked


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Defined(NamedTuple):
    """A class, or a name a module binds: the module, from the repository's root, and the name."""
    module: Path
    name: str

    def __str__(self) -> str:
        return f"{self.module}::{self.name}"


class StoredColumn(Frozen):
    """One column that stores a closed set, as the source declares it."""
    database: Database
    model: Defined
    table: str
    column: str
    set: Defined
    members: tuple[str, ...]
    stored_as: StoredAs

    @property
    def key(self) -> str:
        return f"{self.table}.{self.column}"


# ── what a tree's source says ───────────────────────────────────────────────────────────────────
class Source(ABC):
    """The Python files of the two packages, outside their tests, each with its text: a tree's."""

    @abstractmethod
    def texts(self) -> Mapping[Path, str]:
        """Every file, by its path from the repository's root."""

    @staticmethod
    def wanted(path: Path) -> bool:
        p = pathlib.PurePosixPath(path)
        return path.startswith(PACKAGES) and p.suffix == ".py" and "tests" not in p.parts


class OnDisk(Source):
    """A checkout's files as they are on its disk: this one, or a copy a test changes from outside."""

    def __init__(self, root: pathlib.Path = REPO) -> None:
        self.root = root

    def texts(self) -> Mapping[Path, str]:
        found: dict[Path, str] = {}
        for package in PACKAGES:
            for file in sorted((self.root / package).rglob("*.py")):
                path = file.relative_to(self.root).as_posix()
                if Source.wanted(path):
                    found[path] = file.read_text(encoding="utf-8")
        return found


class AtCommit(Source):
    """A commit's files, through git (`repo_tree.RepoTree`)."""

    def __init__(self, sha: str, tree: RepoTree | None = None) -> None:
        self.sha, self.tree = sha, tree if tree is not None else RepoTree(REPO)

    def texts(self) -> Mapping[Path, str]:
        paths = [p for p in self.tree.files(self.sha) if Source.wanted(p)]
        return {p: data.decode("utf-8") for p, data in self.tree.read_all(self.sha, paths).items()}


class Given(Source):
    """Texts handed over whole: a tree a test has changed in memory."""

    def __init__(self, texts: Mapping[Path, str]) -> None:
        self._texts = texts

    def texts(self) -> Mapping[Path, str]:
        return self._texts


class Columns:
    """Every column of one tree that stores a closed set, read from its source."""

    def __init__(self, source: Source) -> None:
        self.texts = source.texts()
        self.python = PythonReader(self.texts, ROOTS)

    def all(self) -> tuple[StoredColumn, ...]:
        return tuple(column for database in Database for column in self.of(database))

    def of(self, database: Database) -> Iterator[StoredColumn]:
        for table, defined in self.tables(database):
            for name, statement in self.attributes(defined):
                column = self.column(database, defined, table, name, statement)
                if column is not None:
                    yield column

    def tables(self, database: Database) -> Iterator[tuple[str, Defined]]:
        """Each table of `database`: its name, and the class that declares it."""
        for node in self.body(database.place.models):
            match node:
                case ast.ClassDef(name=name):
                    defined = Defined(database.place.models, name)
                    if database.place.base in self.ancestry(defined) and (table := self.tablename(node)) is not None:
                        yield table, defined

    def body(self, module: Path) -> list[ast.stmt]:
        tree = self.python.tree(module) if module in self.texts else None
        if tree is None:
            raise Unread(f"{module} is not in this tree, or does not parse")
        return tree.body

    @staticmethod
    def tablename(node: ast.ClassDef) -> str | None:
        """What the class names its table; None for a class that names none (a shape, a base)."""
        for statement in node.body:
            match statement:
                case ast.Assign(targets=[ast.Name(id="__tablename__")], value=ast.Constant(value=str(name))):
                    return name
                case ast.Assign(targets=[ast.Name(id="__tablename__")]):
                    raise Unread(f"{node.name} names its table with something other than a string literal")
        return None

    def classdef(self, defined: Defined) -> ast.ClassDef | None:
        """The class a module declares at its top level under that name; None when it declares none."""
        if defined.module not in self.texts:
            return None
        for node in self.body(defined.module):
            match node:
                case ast.ClassDef(name=name) if name == defined.name:
                    return node
        return None

    def resolve(self, module: Path, node: ast.expr) -> Defined | None:
        """What a name or an attribute written in `module` stands for, followed through imports to the
        module that binds it; None for a name no module of this tree binds (a builtin, a library's)."""
        match node:
            case ast.Name(id=name):
                origin = Defined(*self.python.origin(module, name))
                return origin if origin.module != module or self.binds(module, name) else None
            case ast.Attribute(value=value, attr=attr):
                outer = self.python.module_of(value, self.python.exported(module))
                return None if outer is None else Defined(*self.python.origin(outer, attr))
        return None

    def binds(self, module: Path, name: str) -> bool:
        """Whether `module`'s top level binds `name` itself: a class, a function, an assignment."""
        for node in self.body(module):
            match node:
                case ast.ClassDef(name=bound) | ast.FunctionDef(name=bound) | ast.AnnAssign(target=ast.Name(id=bound)):
                    if bound == name:
                        return True
                case ast.Assign(targets=targets):
                    if name in (Columns.bound_name(t) for t in targets):
                        return True
        return False

    @staticmethod
    def bound_name(target: ast.expr) -> str | None:
        match target:
            case ast.Name(id=name):
                return name
        return None

    def parents(self, defined: Defined) -> Iterator[Defined]:
        """Each class `defined` names as a base that this tree declares, as it resolves: a generic base
        (`Repository[Pin]`) by the class it parametrises."""
        node = self.classdef(defined)
        for base in node.bases if node is not None else []:
            match base:
                case ast.Subscript(value=generic):
                    base = generic
            parent = self.resolve(defined.module, base)
            if parent is not None:
                yield parent

    def ancestry(self, defined: Defined) -> frozenset[str]:
        """The names of every class `defined` derives, through the classes of this tree."""
        found: set[Defined] = set()
        todo = [defined]
        while todo:
            for parent in self.parents(todo.pop()):
                if parent not in found:
                    found.add(parent)
                    todo.append(parent)
        return frozenset(parent.name for parent in found)

    def attributes(self, defined: Defined) -> Iterator[tuple[str, ast.AnnAssign]]:
        """Each annotated attribute of the class and of the classes it derives, the nearest first, once,
        with the module it is written in."""
        seen: set[str] = set()
        todo = [defined]
        while todo:
            at = todo.pop(0)
            node = self.classdef(at)
            for statement in node.body if node is not None else []:
                match statement:
                    case ast.AnnAssign(target=ast.Name(id=name)) if name not in seen:
                        seen.add(name)
                        yield name, statement
            todo += list(self.parents(at))

    # ── one column ──
    def column(self, database: Database, defined: Defined, table: str, name: str,
               statement: ast.AnnAssign) -> StoredColumn | None:
        """The column `name` of `table` when it stores a closed set; None for any other attribute."""
        module = defined.module
        annotated = Columns.mapped(statement.annotation)
        if annotated is None:
            return None                                      # a ClassVar, a plain attribute: no column
        of_annotation = self.set_named(module, annotated)
        call = statement.value
        match self.called(module, call):
            case "relationship":
                return None
            case "mapped_column" | None:
                pass
            case _ if of_annotation is not None:
                raise Unread(f"{table}.{name} is annotated with the closed set {of_annotation.name} and made by "
                             f"{ast.unparse(call) if call is not None else ''}, which this reader cannot see into: "
                             "write it `mapped_column(Member(<set>), ...)`")
            case _:
                return None                                  # a helper's column of a type that is no set
        args, keywords = Columns.arguments(call)
        column = Columns.named(name, args, keywords)
        types = [*(args[1:] if args and Columns.text(args[0]) is not None else args),
                 *(k.value for k in keywords if k.arg == "type_")]
        member = self.member_set(module, types)
        if any(self.is_sqlalchemy_enum(module, t) for t in types):
            raise Unread(f"{table}.{column} is typed by SQLAlchemy's Enum, which keeps a member's name: "
                         "type it `Member(<set>)`")
        if member is not None and of_annotation is not None and member != of_annotation:
            raise Unread(f"{table}.{column} is annotated {of_annotation.name} and typed Member({member.name})")
        if member is None and of_annotation is None:
            return None
        if member is None and not types:
            if not self.maps_kinds(defined):
                raise Unread(f"{table}.{column} is annotated with the closed set {of_annotation.name} and given no "
                             f"type, and no base of {defined.name} hands SQLAlchemy the map of kinds ({KINDS}), so "
                             "SQLAlchemy makes an Enum of it, keeping names: give its declarative base the map")
            member = of_annotation                           # the base's map makes it a `Member` of that set
        kept = member if member is not None else of_annotation
        return StoredColumn(database=database, model=defined, table=table, column=column, set=kept,
                            members=self.members(kept), stored_as=StoredAs.MEMBER if member else StoredAs.TEXT)

    def maps_kinds(self, defined: Defined) -> bool:
        """Whether the class, or a class it derives, hands SQLAlchemy the map of kinds: its body assigns
        `type_annotation_map` something that names `COLUMN_KINDS`."""
        seen: set[Defined] = set()
        todo = [defined]
        while todo:
            at = todo.pop(0)
            if at in seen:
                continue
            seen.add(at)
            node = self.classdef(at)
            for statement in node.body if node is not None else []:
                match statement:
                    case ast.Assign(targets=[ast.Name(id=name)], value=value) if name == KINDS_HANDED:
                        if any(isinstance(n, ast.Name) and n.id == KINDS for n in ast.walk(value)):
                            return True
            todo += list(self.parents(at))
        return False

    @staticmethod
    def mapped(annotation: ast.expr) -> ast.expr | None:
        """The type inside `Mapped[...]`, `None` taken out of a union; None for any other annotation."""
        match annotation:
            case ast.Subscript(value=ast.Name(id=name) | ast.Attribute(attr=name), slice=inner) if name == MAPPED:
                return Columns.unoptional(inner)
            case ast.Constant(value=str(written)):
                return Columns.mapped(ast.parse(written, mode="eval").body)
        return None

    @staticmethod
    def unoptional(node: ast.expr) -> ast.expr:
        match node:
            case ast.BinOp(op=ast.BitOr(), left=left, right=ast.Constant(value=None)):
                return Columns.unoptional(left)
            case ast.BinOp(op=ast.BitOr(), left=ast.Constant(value=None), right=right):
                return Columns.unoptional(right)
            case ast.Subscript(value=ast.Name(id="Optional"), slice=inner):
                return Columns.unoptional(inner)
            case ast.Constant(value=str(written)):
                return Columns.unoptional(ast.parse(written, mode="eval").body)
        return node

    def called(self, module: Path, value: ast.expr | None) -> str | None:
        """What makes the attribute, by the last part of the name the module imports it under
        (`mapped_column`, `relationship`, a helper's); None when nothing is assigned. SQLAlchemy's names."""
        match value:
            case None:
                return None
            case ast.Call(func=func):
                return (self.python.dotted(module, func) or ast.unparse(func)).rpartition(".")[2]
        return ast.unparse(value)

    @staticmethod
    def arguments(call: ast.expr | None) -> tuple[list[ast.expr], list[ast.keyword]]:
        match call:
            case ast.Call(args=args, keywords=keywords):
                return list(args), list(keywords)
        return [], []

    @staticmethod
    def text(node: ast.expr) -> str | None:
        match node:
            case ast.Constant(value=str(written)):
                return written
        return None

    @staticmethod
    def named(attribute: str, args: Sequence[ast.expr], keywords: Sequence[ast.keyword]) -> str:
        """The column's name: `mapped_column`'s first argument or `name=` when it is a string, else the
        attribute's."""
        given = [*(Columns.text(a) for a in args[:1]), *(Columns.text(k.value) for k in keywords if k.arg == "name")]
        return next((g for g in given if g is not None), attribute)

    def member_set(self, module: Path, types: Sequence[ast.expr]) -> Defined | None:
        """The set a `Member(...)` among `types` keeps; None when none of them is one."""
        for node in types:
            match node:
                case ast.Call(func=func, args=args) if self.resolve(module, func) == Defined(NODE_BASE, MEMBER):
                    match args:
                        case [ast.Name() | ast.Attribute() as named]:
                            found = self.set_named(module, named)
                            if found is None:
                                raise Unread(f"Member({ast.unparse(named)}) in {module} keeps no StrEnum this tree "
                                             "declares")
                            return found
                    raise Unread(f"Member(...) in {module} is given {ast.unparse(node)}: a set built at run time")
        return None

    def is_sqlalchemy_enum(self, module: Path, node: ast.expr) -> bool:
        match node:
            case ast.Call(func=func):
                return self.python.dotted(module, func) == SQLALCHEMY_ENUM
            case ast.Name() | ast.Attribute():
                return self.python.dotted(module, node) == SQLALCHEMY_ENUM
        return False

    def set_named(self, module: Path, node: ast.expr) -> Defined | None:
        """The closed set a name written in `module` stands for; None when it is no StrEnum. A name bound
        to a set made by a call (`StrEnum("X", ...)`) is refused."""
        defined = self.resolve(module, node)
        if defined is None:
            return None
        if self.classdef(defined) is None:
            self.refuse_made(defined)
            return None
        return defined if self.is_set(defined) else None

    def refuse_made(self, defined: Defined) -> None:
        """Raise when `defined` is a set made by a call rather than a class."""
        if defined.module not in self.texts:
            return
        for node in self.body(defined.module):
            match node:
                case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=func)) if name == defined.name \
                        and (self.python.dotted(defined.module, func) or "").rpartition(".")[2] == "StrEnum":
                    raise Unread(f"{defined} is a closed set built at run time: declare it as a class")

    def is_set(self, defined: Defined) -> bool:
        """Whether the class derives `StrEnum`, itself or through a class of this tree."""
        node = self.classdef(defined)
        for base in node.bases if node is not None else []:
            match base:
                case ast.Name(id="StrEnum") | ast.Attribute(attr="StrEnum"):
                    return True
            parent = self.resolve(defined.module, base)
            if parent is not None and self.classdef(parent) is not None and self.is_set(parent):
                return True
        return False

    def members(self, defined: Defined) -> tuple[str, ...]:
        """The values of the set's members, read from its own body, sorted. A member assigned anything but
        a string literal or `auto()` is refused."""
        node = self.classdef(defined)
        values: set[str] = set()
        for statement in node.body if node is not None else []:
            match statement:
                case ast.Assign(targets=[ast.Name(id=name)], value=value) \
                        | ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value):
                    if Columns.special(name):
                        continue
                    values.add(Columns.value_of(defined, name, value))
                case ast.Expr() | ast.FunctionDef() | ast.AsyncFunctionDef() | ast.Pass() | ast.AnnAssign():
                    continue
                case _:
                    raise Unread(f"{defined} holds a statement a member cannot be read from: "
                                 f"{ast.unparse(statement).splitlines()[0]}")
        return tuple(sorted(values))

    @staticmethod
    def special(name: str) -> bool:
        """A name an Enum never makes a member of: `_sunder_`, `__dunder__` and private `__name`."""
        return name.startswith("__") or (len(name) > 2 and name.startswith("_") and name.endswith("_"))

    @staticmethod
    def value_of(defined: Defined, name: str, value: ast.expr) -> str:
        match value:
            case ast.Constant(value=str(written)):
                return written
            case ast.Call(func=ast.Name(id=func) | ast.Attribute(attr=func), args=[], keywords=[]) if func == AUTO:
                return name.lower()
        raise Unread(f"{defined}.{name} is assigned {ast.unparse(value)}: a member built at run time")


# ── the record ──────────────────────────────────────────────────────────────────────────────────
class Entry(Frozen):
    """What the record holds of one column."""
    set: str
    members: tuple[str, ...]
    rows: dict[str, str] = Field(default_factory=dict)
    moved_to: str | None = None
    gone: str | None = None

    def shown(self) -> dict[str, object]:
        """The entry as the record's file writes it: what is not said is left out."""
        out: dict[str, object] = {"set": self.set, "members": list(self.members)}
        if self.rows:
            out["rows"] = dict(sorted(self.rows.items()))
        if self.moved_to is not None:
            out["moved_to"] = self.moved_to
        if self.gone is not None:
            out["gone"] = self.gone
        return out


#: The record: for each database, each column's entry by `<table>.<column>`.
Record = Mapping[Database, Mapping[str, Entry]]


class Book:
    """The record's file: read, made from a tree, written."""

    @staticmethod
    def read(path: pathlib.Path = REPO / RECORD) -> Record:
        written = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        return {Database(database): {key: Entry.model_validate(entry) for key, entry in entries.items()}
                for database, entries in written.items()}

    @staticmethod
    def text(record: Record) -> str:
        shown = {str(database): {key: record[database][key].shown() for key in sorted(record[database])}
                 for database in Database if record.get(database)}
        return json.dumps(shown, indent=1) + "\n"

    @staticmethod
    def grown(record: Record, columns: Sequence[StoredColumn]) -> Record:
        """`record` with every column of `columns` and every member it holds now: the set's name as it is
        now, and nothing taken out. A column the record moved (`moved_to`) gives its members to the column
        it moved to, and with them what it says of their rows: a member that left before the move, whose
        rows a revision dealt with under the old name, is dealt with under the new one too."""
        out: dict[Database, dict[str, Entry]] = {database: dict(record.get(database, {})) for database in Database}
        for column in columns:
            held = out[column.database].get(column.key)
            members = tuple(sorted({*column.members, *(held.members if held is not None else ())}))
            out[column.database][column.key] = (Entry(set=str(column.set), members=members) if held is None
                                                else held.model_copy(update={"set": str(column.set),
                                                                             "members": members}))
        for database, entries in out.items():
            for key in sorted(entries):
                target = Book.destination(entries, key)
                if target is not None and target != key:
                    into = entries[target]
                    entries[target] = into.model_copy(update={
                        "members": tuple(sorted({*into.members, *entries[key].members})),
                        "rows": {**entries[key].rows, **into.rows}})
        return {database: entries for database, entries in out.items() if entries}

    @staticmethod
    def destination(entries: Mapping[str, Entry], key: str) -> str | None:
        """Where the rows of `key` are now: the end of its `moved_to`s, held in `entries`; None when it
        moved nowhere, or to a column the record does not hold."""
        seen = [key]
        while (onward := entries[seen[-1]].moved_to) is not None:
            if onward in seen or onward not in entries:
                return None
            seen.append(onward)
        return seen[-1] if len(seen) > 1 else None

    @staticmethod
    def names(entries: Mapping[str, Entry], key: str) -> frozenset[tuple[str, str]]:
        """Every `(table, column)` the rows of `key` have been under: its own, and each the record moved
        to it."""
        found = {key}
        changed = True
        while changed:
            more = {k for k, e in entries.items() if e.moved_to in found} - found
            found |= more
            changed = bool(more)
        return frozenset(Book.split(k) for k in found)

    @staticmethod
    def split(key: str) -> tuple[str, str]:
        table, _, column = key.rpartition(".")
        return table, column


# ── a revision's own text ───────────────────────────────────────────────────────────────────────
class Lexeme(StrEnum):
    """What a token of SQL is."""
    WORD = "word"          # a keyword or a bare name
    QUOTED = "quoted"      # a name in double quotes or backticks
    STRING = "string"      # a string literal, its quotes taken off
    MARK = "mark"          # anything else: a number, a comma, a dot, a semicolon


class SqlToken(NamedTuple):
    kind: Lexeme
    text: str


class Effect(StrEnum):
    """What a statement does to a table's rows."""
    DELETES = "deletes"
    UPDATES = "updates"
    DROPS_TABLE = "drops_table"
    DROPS_COLUMN = "drops_column"


class Statement(Frozen):
    """One statement of a revision: what it does, to which table, and what its WHERE names."""
    effect: Effect
    table: str
    column: str | None = None                  # the column a DROP COLUMN drops
    where_names: frozenset[str] = frozenset()
    where_strings: frozenset[str] = frozenset()

    def deals_with(self, names: frozenset[tuple[str, str]], value: str) -> bool:
        """Whether it deletes or rewrites the rows of one of `names` holding `value`."""
        return (self.effect in (Effect.DELETES, Effect.UPDATES) and value in self.where_strings
                and any(table == self.table and column in self.where_names for table, column in names))

    def drops(self, names: frozenset[tuple[str, str]]) -> bool:
        """Whether it drops the table of one of `names`, or that column."""
        match self.effect:
            case Effect.DROPS_TABLE:
                return any(table == self.table for table, _ in names)
            case Effect.DROPS_COLUMN:
                return (self.table, self.column) in names
        return False


class Sql:
    """SQL read as tokens: enough to say what a statement deletes, updates or drops."""
    QUOTES: Mapping[str, Lexeme] = MappingProxyType({"'": Lexeme.STRING, '"': Lexeme.QUOTED, "`": Lexeme.QUOTED})

    @staticmethod
    def tokens(text: str) -> list[SqlToken] | None:
        """Its tokens, comments left out; None when a quote or a comment is not closed."""
        out: list[SqlToken] = []
        at = 0
        while at < len(text):
            here = text[at]
            if here.isspace():
                at += 1
            elif text.startswith("--", at):
                end = text.find("\n", at)
                at = len(text) if end < 0 else end
            elif text.startswith("/*", at):
                end = text.find("*/", at + 2)
                if end < 0:
                    return None
                at = end + 2
            elif here in Sql.QUOTES:
                closed = Sql.quoted(text, at)
                if closed is None:
                    return None
                body, at = closed
                out.append(SqlToken(Sql.QUOTES[here], body))
            elif here.isalpha() or here == "_":
                end = at
                while end < len(text) and (text[end].isalnum() or text[end] in "_$"):
                    end += 1
                out.append(SqlToken(Lexeme.WORD, text[at:end].lower()))
                at = end
            else:
                out.append(SqlToken(Lexeme.MARK, here))
                at += 1
        return out

    @staticmethod
    def quoted(text: str, at: int) -> tuple[str, int] | None:
        """The body of the quoted run starting at `at`, its doubled quotes made one, and where it ends."""
        quote, body, end = text[at], [], at + 1
        while end < len(text):
            if text[end] == quote and text[end + 1:end + 2] == quote:
                body.append(quote)
                end += 2
            elif text[end] == quote:
                return "".join(body), end + 1
            else:
                body.append(text[end])
                end += 1
        return None

    @staticmethod
    def statements(text: str) -> Iterator[Statement]:
        tokens = Sql.tokens(text)
        current: list[SqlToken] = []
        for token in [*(tokens or []), SqlToken(Lexeme.MARK, ";")]:
            if token == SqlToken(Lexeme.MARK, ";"):
                read = Sql.statement(current)
                if read is not None:
                    yield read
                current = []
            else:
                current.append(token)

    @staticmethod
    def statement(tokens: Sequence[SqlToken]) -> Statement | None:
        words = [t.text if t.kind is Lexeme.WORD else None for t in tokens]
        match words[:2]:
            case ["delete", "from"]:
                return Sql.changing(Effect.DELETES, tokens, 2)
            case ["update", "or"]:
                return Sql.changing(Effect.UPDATES, tokens, 3)
            case ["update", _]:
                return Sql.changing(Effect.UPDATES, tokens, 1)
            case ["drop", "table"]:
                skip = 4 if words[2:4] == ["if", "exists"] else 2
                named = Sql.reference(tokens, skip)
                return None if named is None else Statement(effect=Effect.DROPS_TABLE, table=named[0])
            case ["alter", "table"]:
                named = Sql.reference(tokens, 2)
                if named is None:
                    return None
                table, after = named
                rest = words[after:]
                at = after + (2 if rest[:2] == ["drop", "column"] else 1 if rest[:1] == ["drop"] else 0)
                column = Sql.name(tokens[at]) if after < at < len(tokens) else None
                return None if column is None else Statement(effect=Effect.DROPS_COLUMN, table=table, column=column)
        return None

    @staticmethod
    def changing(effect: Effect, tokens: Sequence[SqlToken], at: int) -> Statement | None:
        """A DELETE or an UPDATE: its table at `at`, and what the WHERE at the top level names."""
        named = Sql.reference(tokens, at)
        if named is None:
            return None
        table, after = named
        depth, where = 0, None
        for place in range(after, len(tokens)):
            token = tokens[place]
            depth += {"(": 1, ")": -1}.get(token.text, 0) if token.kind is Lexeme.MARK else 0
            if depth == 0 and token == SqlToken(Lexeme.WORD, "where"):
                where = place
                break
        clause = tokens[where + 1:] if where is not None else []
        return Statement(effect=effect, table=table,
                         where_names=frozenset(n for t in clause if (n := Sql.name(t)) is not None),
                         where_strings=frozenset(t.text for t in clause if t.kind is Lexeme.STRING))

    @staticmethod
    def reference(tokens: Sequence[SqlToken], at: int) -> tuple[str, int] | None:
        """The table named at `at` (`name` or `schema.name`), and where what follows it starts."""
        first = Sql.name(tokens[at]) if at < len(tokens) else None
        if first is None:
            return None
        if at + 2 < len(tokens) and tokens[at + 1] == SqlToken(Lexeme.MARK, "."):
            second = Sql.name(tokens[at + 2])
            return None if second is None else (second, at + 3)
        return first, at + 1

    @staticmethod
    def name(token: SqlToken) -> str | None:
        match token.kind:
            case Lexeme.WORD | Lexeme.QUOTED:
                return token.text
            case Lexeme.STRING | Lexeme.MARK:
                return None


class Revision:
    """One Alembic script of a history: its id, the one it follows, and what it does, read from its text."""

    def __init__(self, path: Path, python: PythonReader) -> None:
        self.path, self.python = path, python
        tree = python.tree(path)
        if tree is None:
            raise Unread(f"{path} does not parse")
        self.tree = tree
        self.id = self.assigned("revision")
        self.follows = self.assigned("down_revision")

    def assigned(self, name: str) -> str | None:
        for node in self.tree.body:
            match node:
                case ast.Assign(targets=[ast.Name(id=bound)], value=ast.Constant(value=value)) \
                        | ast.AnnAssign(target=ast.Name(id=bound), value=ast.Constant(value=value)) if bound == name:
                    return None if value is None else str(value)
        return None

    def nodes(self) -> Iterator[ast.AST]:
        """Every node of the script but those of its `downgrade`."""
        todo: list[ast.AST] = [self.tree]
        while todo:
            node = todo.pop()
            match node:
                case ast.FunctionDef(name=name) if name == DOWNGRADE:
                    continue
            yield node
            todo += list(ast.iter_child_nodes(node))

    def statements(self) -> Iterator[Statement]:
        """What it does outside its `downgrade`: each SQL string literal, and each table or column an
        Alembic operation drops."""
        for node in self.nodes():
            match node:
                case ast.Constant(value=str(text)):
                    yield from Sql.statements(text)
                case ast.Call(func=ast.Attribute(value=owner, attr=attr), args=args):
                    yield from self.dropped(owner, attr, [Columns.text(a) for a in args])
                case ast.With(items=items, body=body):
                    yield from self.batched(items, body)

    def dropped(self, owner: ast.expr, attr: str, args: Sequence[str | None]) -> Iterator[Statement]:
        if self.python.dotted(self.path, owner) != ALEMBIC_OP:
            return
        match attr, args:
            case "drop_table", [str(table), *_]:
                yield Statement(effect=Effect.DROPS_TABLE, table=table)
            case "drop_column", [str(table), str(column), *_]:
                yield Statement(effect=Effect.DROPS_COLUMN, table=table, column=column)

    def batched(self, items: Sequence[ast.withitem], body: Sequence[ast.stmt]) -> Iterator[Statement]:
        """Each `drop_column` inside `with op.batch_alter_table("<table>") as batch:`."""
        for item in items:
            match item:
                case ast.withitem(context_expr=ast.Call(func=ast.Attribute(value=owner, attr="batch_alter_table"),
                                                        args=[ast.Constant(value=str(table)), *_]),
                                  optional_vars=ast.Name(id=batch)) if self.python.dotted(self.path, owner) == ALEMBIC_OP:
                    for node in (n for statement in body for n in ast.walk(statement)):
                        match node:
                            case ast.Call(func=ast.Attribute(value=ast.Name(id=named), attr="drop_column"),
                                          args=[ast.Constant(value=str(column)), *_]) if named == batch:
                                yield Statement(effect=Effect.DROPS_COLUMN, table=table, column=column)


class History:
    """One database's Alembic scripts, and the line they make from the newest down."""

    def __init__(self, database: Database, python: PythonReader) -> None:
        self.database = database
        folder = database.place.history + "/"
        scripts = [Revision(p, python) for p in sorted(python.texts)
                   if p.startswith(folder) and "/" not in p[len(folder):]]
        self.by_id = {r.id: r for r in scripts if r.id is not None}
        followed = {r.follows for r in scripts}
        heads = [r for r in scripts if r.id not in followed]
        if len(heads) != 1:
            raise Unread(f"the {database} history has {len(heads)} newest revisions, not one")
        line: list[str] = []
        at: str | None = heads[0].id
        while at is not None and at not in line:
            line.append(at)
            at = self.by_id[at].follows if at in self.by_id else None
        self.line = tuple(line)

    def revision(self, revision: str) -> Revision | None:
        """The revision, when it is on the line; None when it is not."""
        return self.by_id[revision] if revision in self.line else None


# ── the check ───────────────────────────────────────────────────────────────────────────────────
class Problem(StrEnum):
    STALE = "STALE"        # the record lacks what --write adds
    REMOVED = "REMOVED"    # a member left its set, and its rows are not dealt with
    LEFT = "LEFT"          # a column stores no set now, and the record does not say where its rows went
    CLAIM = "CLAIM"        # what the record says of a revision does not hold


class Finding(Frozen):
    problem: Problem
    database: Database
    key: str
    said: str

    def __str__(self) -> str:
        return f"{self.problem} {self.database} {self.key}: {self.said}"


class Guard:
    """The record held against a tree."""

    def __init__(self, source: Source, record: Record) -> None:
        self.read = Columns(source)
        self.columns = self.read.all()
        self.record = record
        self.histories = {database: History(database, self.read.python) for database in Database}

    def written(self) -> Record:
        """What `--write` makes the record: grown, never cut."""
        return Book.grown(self.record, self.columns)

    def findings(self) -> list[Finding]:
        now = {(c.database, c.key): c for c in self.columns}
        found = list(self.stale())
        for database, entries in self.record.items():
            for key, entry in sorted(entries.items()):
                found += self.claims(database, key, entry)
                column = now.get((database, key))
                found += self.removed(database, key, entry, column) if column is not None \
                    else self.left(database, key, entry, now)
        return found

    def stale(self) -> Iterator[Finding]:
        grown = self.written()
        for database, entries in grown.items():
            for key, entry in sorted(entries.items()):
                held = self.record.get(database, {}).get(key)
                if held is None:
                    yield Finding(problem=Problem.STALE, database=database, key=key,
                                  said=f"a column of {entry.set} the record does not hold: {REWRITE}")
                elif held != entry:
                    added = sorted(set(entry.members) - set(held.members))
                    yield Finding(problem=Problem.STALE, database=database, key=key, said=(
                        (f"members the record does not hold: {', '.join(added)}" if added
                         else f"its set is {entry.set} now") + f": {REWRITE}"))

    def removed(self, database: Database, key: str, entry: Entry, column: StoredColumn) -> Iterator[Finding]:
        if entry.moved_to is not None or entry.gone is not None:
            yield Finding(problem=Problem.CLAIM, database=database, key=key, said=(
                "the record says its rows moved or went, and the column still stores a set: take the claim out"))
        for value in sorted(set(entry.members) - set(column.members) - set(entry.rows)):
            table, name = Book.split(key)
            yield Finding(problem=Problem.REMOVED, database=database, key=key, said=(
                f"held '{value}', which {column.set.name} no longer has, and its rows are not dealt with. "
                + ("A row holding it raises when it is read (Member). " if column.stored_as is StoredAs.MEMBER
                   else "")
                + f"In the same change, add a revision of the {database} history whose upgrade() deletes or "
                f"rewrites those rows, in a SQL string literal whose WHERE names the column and the value: "
                f"DELETE FROM {table} WHERE {name} = '{value}', or UPDATE {table} SET {name} = '<a member>' "
                f"WHERE {name} = '{value}'; then name it in {RECORD} under \"{database}\" > \"{key}\": "
                f"\"rows\": {{\"{value}\": \"<revision>\"}}"))

    def left(self, database: Database, key: str, entry: Entry,
             now: Mapping[tuple[Database, str], StoredColumn]) -> Iterator[Finding]:
        if entry.moved_to is not None:
            target = Book.destination(self.record[database], key)
            if target is None or (database, target) not in now:
                yield Finding(problem=Problem.CLAIM, database=database, key=key, said=(
                    f"moved_to {entry.moved_to}, which is no column of the {database} database that stores a set"))
            return
        if entry.gone is not None:
            return
        unclaimed = [value for value in entry.members if value not in entry.rows]
        if unclaimed:
            yield Finding(problem=Problem.LEFT, database=database, key=key, said=(
                f"stores {entry.set.rpartition('::')[2]} no more: its table or column was dropped, renamed or "
                f"retyped, and the record does not say where its rows went. In {RECORD}, under \"{database}\" > "
                f"\"{key}\", say \"moved_to\": \"<table>.<column>\" (renamed: its members carry over at --write), "
                f"or \"gone\": \"<revision>\", the revision of the {database} history that drops the table or the "
                f"column"))

    def claims(self, database: Database, key: str, entry: Entry) -> Iterator[Finding]:
        names = Book.names(self.record[database], key)
        said: list[str | None] = [
            self.untrue(database, revision, RowsClaim(names=names, value=value)) if value in entry.members
            else f"names a revision for '{value}', which the record never held"
            for value, revision in sorted(entry.rows.items())]
        if entry.gone is not None:
            said.append(self.untrue(database, entry.gone, GoneClaim(names=names)))
        yield from (Finding(problem=Problem.CLAIM, database=database, key=key, said=s) for s in said if s is not None)

    def untrue(self, database: Database, revision: str, claim: Claim) -> str | None:
        """Why `claim` of `revision` does not hold; None when it does."""
        script = self.histories[database].revision(revision)
        if script is None:
            return f"revision {revision} is not on the line of the {database} history ({database.place.history})"
        if any(claim.holds(statement) for statement in script.statements()):
            return None
        return f"revision {revision} ({script.path}) holds no statement outside downgrade() that {claim.what()}"


class Claim(Frozen, ABC):
    """What the record says a revision does to the rows of a column, known by every name they had."""
    names: frozenset[tuple[str, str]]

    @abstractmethod
    def holds(self, statement: Statement) -> bool:
        """Whether `statement` does it."""

    @abstractmethod
    def what(self) -> str:
        """What it is, said for a claim that does not hold."""


class RowsClaim(Claim):
    """A member's `rows`: the revision deletes or rewrites the rows holding its value."""
    value: str

    def holds(self, statement: Statement) -> bool:
        return statement.deals_with(self.names, self.value)

    def what(self) -> str:
        return (f"deletes from or updates the column's table WHERE the column is '{self.value}', in one SQL "
                "string literal")


class GoneClaim(Claim):
    """A column's `gone`: the revision drops its table or the column."""

    def holds(self, statement: Statement) -> bool:
        return statement.drops(self.names)

    def what(self) -> str:
        return "drops the column's table or the column"


class Cli:
    """`python -m tools.ci.quality.stored_members [--check | --write | --columns]`."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
        mode = ap.add_mutually_exclusive_group()
        mode.add_argument("--check", action="store_true", help="red when the record does not hold (the default)")
        mode.add_argument("--write", action="store_true", help="add every column and member; never remove one")
        mode.add_argument("--columns", action="store_true", help="print every column that stores a closed set")
        args = ap.parse_args(argv)
        try:
            guard = Guard(OnDisk(), Book.read())
        except Unread as refused:
            print(f"UNREAD {refused}")
            return 1
        if args.columns:
            for c in guard.columns:
                print(f"{c.database}\t{c.key}\t{c.set.name}\t{c.stored_as}\t{', '.join(c.members)}")
            return 0
        if args.write:
            (REPO / RECORD).write_text(Book.text(guard.written()), encoding="utf-8")
            guard = Guard(OnDisk(), Book.read())
        findings = guard.findings()
        print(f"{len(guard.columns)} columns store a closed set, in "
              f"{len({c.database for c in guard.columns})} databases")
        for finding in findings:
            print(finding)
        return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
