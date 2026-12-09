"""THE COLUMN AUDIT — every column of the node's mirror file and of the server's supervisory
database has a writer and a reader, found in the source, or a written reason it has none.

Aaron, 2026-11-20: "if there are opportunities to clean up the db, we should take them. every
column needs to earn its weight." The findings and the drops are `docs/plans/column-
audit.md`; `tools/ci/tests/test_column_audit.py` is the gate, one test per database.

THE POPULATION is derived, never listed. Each `Database` names its models file and the class every
table of it inherits (`MirrorTable`, `Supervisory`); the columns are every `Mapped[...]` attribute
of those classes and of the shapes they inherit (`models.Ours`, `FromSource`, ...), less the
`relationship(...)`s, and less `EVERY_TABLE`: the columns the base every table takes declares
(`models.EveryTable`: `id`, `created_on`, `updated_on`), read from the base as the shapes' are. The
code that may read or write them is every `.py` file of the component's packages outside `tests/`,
`migrations/` and the models file itself (`Database.product`).

EVERY_TABLE IS KEPT BY RULING, NOT BY A READER. Aaron, 2026-11-24: "we need to have a base class that
gives every table id created_on updated_on" (docs/plans/every-table-base.md §8.1). Every
table has them, whoever reads them; this outranks the rule below for these three columns alone (`id`
was already on no trial, as a primary key).

A WRITE is: a keyword of the model's constructor (`Contact(given=...)`), or of a constructor a family
calls through a hole its members fill with the model (`self.table(...)` in a base whose subclasses each
set `table = Contact`: `store.AccountRowsStep.fresh`); an assignment to a row's attribute (`row.given = ...`, `row.calls += n`); a keyword or a dict key of `.values(...)` on
`insert(M)` or `update(M)`, or of `on_conflict_do_update(set_=...)`. A column the database fills
itself — an integer primary key — is written by it. A default is not a writer: a column only ever
holding its default is a constant, and a constant does not earn a column.

A READ is: the column named on its class in any expression that is not a write
(`Message.sent_at.desc()`, `func.max(Message.received_at)`, `owner = DeviceToken.user_id`); a
load of a row's attribute (`row.given`); a wire model filled from a row by
`Out.model_validate(row, from_attributes=True)` (each of its fields that is a column); a
relationship that is read (the columns it joins on: its class's column that refers to the table it
reads, and that table's `id`); and the key columns
`ExternalRepository.of` matches a re-arriving row on (each unique key of a table holding
`ext_id`, for a table whose repository is one). A primary key is the row's identity and is read
by every `find`; it is not on trial.

WHAT A ROW IS, at a load or a store, is decided by a small flow-insensitive typer over the
annotations the code already carries (CLAUDE.md, "annotate the signature"): a parameter's
annotation, a constructor, a function's or method's return annotation (a repository's own
methods, and the library's `find`/`get_many`/`add`/... which return its `model_type`), an
attribute's annotation on its class or what its constructor set it to from what it was handed
(`self.file = file`, `self.contacts = store.repository(ContactRepository)`), a `for`
target, a comprehension, `await`, a subscript and the containers `list`/`sorted`/`next`/... looked
through. Containers collapse: `list[Contact]` and
`Contact` are both "a Contact". A load whose object the typer cannot place credits nothing, so
the audit errs toward "no reader", never toward a silent pass, and a column wrongly reported is a
drop the full suite then refuses.

SQL SENT TO THE FILE FROM OUTSIDE THE NODE reads columns too (`OutsideSql`): the old server's
reads of the file (`run_sql` through its node reader). The old mb's and the load runner's left with
them at the cut-over (minimum E22); the minimum's mb sends the file no SQL. Every string
literal that is a SELECT, in the sources of the homeserver (but its Postgres revisions), the minimum
server, mb, the CLI and the web, is prepared against the file's tables (built from the models, as
the audit reads them) in an in-memory SQLite, and each column SQLite says it reads is a read. A
literal that does not prepare is some other database's, or prose. In a module that sends SQL to the
file (`SENDS_SQL`, held exact: a module whose SQL prepares against the file's tables is listed), one
that names a column the file does not have is a breach: it is what a drop that missed an outside
reader looks like (mirror 0009 and `DOCUMENTS_SQL`'s `attachments.size`, 2026-11-21).

WHAT IS NOT A READER: a test (reported apart, as "read only by a test"); a migration; the models
file; and the two generic surfaces that touch every column without consuming any —
`run_sql` (the AI's SQL, kept for the old server until it retires: minimum E4) and the personal
set (`personal.py`, which classifies fields). Neither names a column, so neither appears here.

THE EXEMPTIONS (`EXEMPTIONS`) name a column that has no reader or no writer and say why it stays,
held exact both ways: a column missing one without an entry is red, and an entry whose column now
has what it lacked, or is gone, is red. "Kept for a reader not yet written" is not a reason (Aaron:
earn its weight); a legal or audit retention requirement is.

AST only. Nothing here imports the code it reads.
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import re
import sqlite3
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from tools.ci.root import REPO

#: A class, by its module and name: `node.models.mirror:Contact`.
ClassKey = str
#: What a name may hold: every class it may be an instance of, or be.
TypeSet = frozenset[ClassKey]
NOTHING: TypeSet = frozenset()


class Shape(BaseModel):
    """A tuple's positions, under `depth` containers: `list[tuple[Ask, AiConnection, AiSession]]`
    is depth 1 with three positions. What lets `for ask, ai, session in kept` give each name its
    own class, where a collapsed set would give each all three."""
    model_config = ConfigDict(frozen=True)
    depth: int
    positions: tuple[TypeSet, ...]

    def inner(self) -> Shape | None:
        """An element's shape: one container less, or None when this is the tuple itself."""
        return Shape(depth=self.depth - 1, positions=self.positions) if self.depth > 0 else None

    def outer(self) -> Shape:
        return Shape(depth=self.depth + 1, positions=self.positions)


class Use(StrEnum):
    """What a site does with a column."""
    READ = "read"
    WRITE = "write"


class Database(StrEnum):
    """The databases audited: the mirror file, the node's directory (from the grant plan's G6, which
    took its one table the audit could not read, `grants`), and the server's supervisory database."""
    MIRROR = "mirror"
    DIRECTORY = "directory"
    SUPERVISORY = "supervisory"

    @property
    def base(self) -> str:
        """The class every table of the database inherits."""
        return _BASE[self]


_COMPONENT: Mapping[Database, str] = MappingProxyType({
    Database.MIRROR: "node", Database.DIRECTORY: "node", Database.SUPERVISORY: "server"})
_MODELS: Mapping[Database, str] = MappingProxyType({
    Database.MIRROR: "node/models/mirror.py", Database.DIRECTORY: "node/models/directory.py",
    Database.SUPERVISORY: "server/models.py"})
_BASE: Mapping[Database, str] = MappingProxyType({
    Database.MIRROR: "MirrorTable", Database.DIRECTORY: "DirectoryTable", Database.SUPERVISORY: "Supervisory"})
#: The base every table takes (docs/plans/every-table-base.md), in the node's models: the
#: columns it declares are `EVERY_TABLE`, read from it as the shapes' are, kept by ruling (the
#: module's docstring) and left out of the population (`Column.by_ruling`).
EVERY_TABLE_BASE = "EveryTable"


class Tree:
    """A checkout the audit reads: this one, or a copy a test changes from the outside."""

    def __init__(self, root: pathlib.Path = REPO) -> None:
        self.root = root

    def component(self, database: Database) -> pathlib.Path:
        return self.root / "prototypes" / _COMPONENT[database]

    def models(self, database: Database) -> pathlib.Path:
        return self.component(database) / _MODELS[database]

    @property
    def node(self) -> pathlib.Path:
        return self.component(Database.MIRROR)

    @property
    def node_base(self) -> pathlib.Path:
        """The node's repository bases, which the supervisory repositories inherit too: their
        generic methods are what the typer resolves `find`, `get_many`, ... against."""
        return self.node / "node" / "repositories" / "base.py"

    @property
    def every_table(self) -> pathlib.Path:
        """The node's file of what every table shares: `EveryTable`, the shapes, and the node's three
        declarative bases. The node's models are a module to each database beside it."""
        return self.node / "node" / "models" / "base.py"

    def rel(self, path: pathlib.Path) -> str:
        return path.relative_to(self.root).as_posix()


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Site(Frozen):
    """Where a column is used: a file, from the repo root, and a line. A write of a literal (`None`,
    `0`, an enum member) says which, so a column only ever written one constant is found."""
    path: str
    line: int
    constant: str | None = None

    def __str__(self) -> str:
        return self.path.rsplit("/", 1)[-1] + ":" + str(self.line)

    def order(self) -> tuple[str, int, str]:
        return self.path, self.line, self.constant or ""

    @staticmethod
    def shown(sites: Sequence[Site], keyed: bool) -> str:
        """At most four sites, and how many more."""
        text = ", ".join(str(s) for s in sites[:4]) + (" +" + str(len(sites) - 4) if len(sites) > 4 else "")
        return text or ("(key)" if keyed else "—")

    @staticmethod
    def literal(value: ast.expr | None) -> str | None:
        """The text of a value that is a constant: a literal, or a member of a closed set
        (`SessionLink.NOT_LINKED`). None for anything computed."""
        match value:
            case ast.Constant():
                return ast.unparse(value)
            case ast.Attribute(value=ast.Name(), attr=attr) if attr.isupper():
                return ast.unparse(value)
            case _:
                return None


class Column(Frozen):
    """One column: its table's class and table name, its attribute, and its place in the key, and
    whether it is one of the base's (`EVERY_TABLE`: kept by ruling, so on no trial)."""
    model: str
    table: str
    name: str
    primary_key: bool
    database_fills: bool        # an integer primary key alone: the database numbers it
    by_ruling: bool = False     # one of `EveryTable`'s three, which every table has whoever reads it

    @property
    def label(self) -> str:
        return self.table + "." + self.name


class Exemption(Frozen):
    """A column that lacks a reader or a writer (`lacks`, exactly), and why. Keyed `table.column`,
    or `table.*` for a table that leaves whole, which covers every column of it that lacks one."""
    lacks: frozenset[Use]
    reason: str

    #: The key of an entry that covers a whole table.
    WHOLE: ClassVar[str] = ".*"

    def label_whole(self, label: str, entries: Mapping[str, Exemption]) -> bool:
        """Whether `label` is covered by its table's whole-table entry rather than its own."""
        return label not in entries


_READ, _WRITE, _BOTH = frozenset({Use.READ}), frozenset({Use.WRITE}), frozenset({Use.READ, Use.WRITE})
#: Drive files are parked by Aaron's ruling (docs/plans/cloud-drive-listing.md).
_PARKED = "parked: by ruling 2026-11-21, until the drive-listing plan is unparked"
#: Attachments stay (Aaron, 2026-11-21): what an attachment row keeps is the least that is still an
#: attachment, each column a fact found nowhere else (the column audit §4.6).
_ATTACHMENT = "ruling: attachments stay (Aaron, 2026-11-21), and this is the least that keeps one: "
#: The reason a consent's provenance stays: consent must be demonstrable (GDPR Art. 7(1)).
_CONSENT = ("legal: the owner's consent to a model reading their messages must be demonstrable "
            "(GDPR Art. 7(1)): which of their devices signed it, and when")
#: Why a pass of the node's own work has columns only its revision writes.
_BEGUN = ("written: by the revision that begins the pass (mirror 0025 writes which pass, and the newest message "
          "the file held, `until`), which this audit does not read; the node reads both each turn "
          "(`FileUpkeepRepository.running`, `Threader.heal`), moves `through` on and ends the pass, and never "
          "begins one: what arrives after the revision needs none")

#: KEPT without a reader or a writer, each with why it stays. Exact both ways (the module's
#: docstring). Keyed by database, then `table.column`.
EXEMPTIONS: Mapping[Database, Mapping[str, Exemption]] = MappingProxyType({
    Database.MIRROR: MappingProxyType({
        "access_log.request_id": Exemption(lacks=_READ, reason=(
            "audit: the request's id ties the owner's log entry to the node's and the server's log lines for the "
            "same request (`log.working_on` binds it), which is how a use is traced across the three")),
        "ai_consents.by_device": Exemption(lacks=_READ, reason=_CONSENT),
        "ai_consents.at": Exemption(lacks=_READ, reason=_CONSENT),
        "judge_choices.by_device": Exemption(lacks=_READ, reason=_CONSENT),
        "judge_choices.disclosure": Exemption(lacks=_READ, reason=(
            "legal: the words the owner accepted before their messages go to a judge outside this machine: "
            "what their consent was to (GDPR Art. 7(1))")),
        "messages.judged": Exemption(lacks=_READ, reason=(
            "read: by `models.UNJUDGED`, the WHERE of the partial index `messages_unjudged` and of every read of "
            "triage's backlog (`MessageRepository.unjudged`, `unjudged_after`, `backlog`), spelled by the bare "
            "name so Turso uses the index (docs/plans/db-design-review.md §11); the models file is "
            "outside this audit's readers")),
        # message_id, name, mime and object are read by the old server's documents read
        # (`OutsideSql`) and by `message_read`; the key its bytes open with by `attachment_read` (W10).
        "file_upkeep.upkeep": Exemption(lacks=_WRITE, reason=_BEGUN),
        "file_upkeep.until": Exemption(lacks=_WRITE, reason=_BEGUN),
        "files.*": Exemption(lacks=_READ, reason=_PARKED),
        "file_parents.*": Exemption(lacks=_READ, reason=_PARKED),
        "pins.disclosure": Exemption(lacks=_READ, reason=(
            "legal: the words an org-user was shown, and accepted, when their account joined a company that then "
            "owns their file (`OrgDisclosure`, plan §8.4): what their agreement was to (GDPR Art. 7(1))")),
        "share_rules.by_device": Exemption(lacks=_READ, reason=(
            "audit: which org-admin's company device set the company's rule for whom its people share with; the "
            "audit trail is always on (ruling of 2026-11-22, plan §8.8), shown by the company tab in C3")),
        "share_rules.at": Exemption(lacks=_READ, reason=(
            "audit: when the company's rule was set, with `by_device` (ruling of 2026-11-22, plan §8.8)")),
    }),
    Database.DIRECTORY: MappingProxyType({}),
    # `users.terms_version` and `terms_accepted_at` left this list when `GET /api/terms/state` (E22's
    # srv-gaps) began to read them.
    Database.SUPERVISORY: MappingProxyType({}),
})

#: LEAVING: what the audit found lacking and the plan drops, each naming the change that drops it
#: (or, marked ASK, the ruling it waits for). Held exact both ways like `EXEMPTIONS`: an entry
#: whose column is gone, or now has what it lacked, is red, so each drop takes its entries out.
#: Empty from mirror 0009 (docs/plans/column-audit.md §4) and supervisory 0005 (§5); the older
#: grant shape's columns the grant plan's G6 left unwritten went with its mirror 0017 and directory 0007,
#: and so did `messages.instrument` and `dataset`, whose one reader was a scope by either (ruled 2026-11-23).
LEAVING: Mapping[Database, Mapping[str, Exemption]] = MappingProxyType({
    Database.MIRROR: MappingProxyType({
        "matter_threads.decided_by": Exemption(lacks=_READ, reason=(
            "ASK: who attached a thread to a Matter, written by `matter_thread_attach` (always the person); its one "
            "reader was a merge's copy of it into the row it wrote for the thread folded into, and since every-table "
            "M3 a merge moves the row instead (`MatterThreadRepository.follow`). Read by a tool to come, or dropped "
            "in a mirror migration: the coordinator's to rule")),
    }),
    Database.DIRECTORY: MappingProxyType({}),
    Database.SUPERVISORY: MappingProxyType({}),
})


# ── reading a module ─────────────────────────────────────────────────────────────────────────
class Module:
    """One source file: its tree, its dotted name, and what each imported or defined name is."""

    def __init__(self, tree: Tree, path: pathlib.Path, root: pathlib.Path) -> None:
        self.path = path
        self.rel = tree.rel(path)
        self.name = ".".join(path.relative_to(root).with_suffix("").parts).removesuffix(".__init__")
        self.tree = ast.parse(path.read_text(encoding="utf-8"))
        self.names: dict[str, ClassKey] = {}
        self.aliases: dict[str, ast.expr] = {}
        self.typevars: set[str] = set()
        for stmt in self.tree.body:
            self._note(stmt)

    def _note(self, stmt: ast.stmt) -> None:
        match stmt:
            case ast.ImportFrom(module=str(source), level=0):
                for alias in stmt.names:
                    self.names[alias.asname or alias.name] = source + ":" + alias.name
            case ast.ClassDef(name=name) | ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                self.names[name] = self.name + ":" + name
            case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=ast.Name(id="TypeVar"))):
                self.typevars.add(name)
            case ast.Assign(targets=[ast.Name(id=name)], value=value) | ast.AnnAssign(
                    target=ast.Name(id=name), value=ast.expr() as value):
                self.aliases[name] = value
            case _:
                pass


class ClassAttribute:
    """One attribute of a class, by what the class's source says of it; a part the source does not say is None."""

    def __init__(self) -> None:
        #: Its annotation: `x: T` on the class body, or `self.x: T = ...` in the constructor; for
        #: `self.x = Cls(...)`, what is called.
        self.annotation: ast.expr | None = None
        #: What the class body sets it to: `table = Contact`.
        self.value: ast.expr | None = None
        #: What the constructor sets it to from what it was handed (`self.file = file`), typed by `Index.handed`.
        self.handed: ast.expr | None = None

    def annotate(self, annotation: ast.expr) -> None:
        """Take what the constructor says it is, unless the source said so earlier: the first stands.

        Args:
            annotation: The annotation, or what is called to make it.
        """
        if self.annotation is None:
            self.annotation = annotation

    def hand(self, given: ast.expr) -> None:
        """Take what the constructor sets it to, unless it set it earlier: the first stands.

        Args:
            given: What the constructor assigns.
        """
        if self.handed is None:
            self.handed = given


class ClassInfo:
    """One class of the population: its bases, its methods, what its source says of each attribute it names
    (`attributes`), and through those the table a repository owns (`model_type`)."""

    def __init__(self, module: Module, node: ast.ClassDef) -> None:
        self.module = module
        self.node = node
        self.key: ClassKey = module.name + ":" + node.name
        self.bases = [base for base in node.bases]
        #: Each attribute the class's source names, by that name.
        self.attributes: dict[str, ClassAttribute] = {}
        self.constructor: ast.FunctionDef | ast.AsyncFunctionDef | None = None
        self.methods: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        for stmt in node.body:
            match stmt:
                case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation):
                    attribute = self.named(name)
                    attribute.annotation = annotation
                    if stmt.value is not None:
                        attribute.value = stmt.value
                case ast.Assign(targets=[ast.Name(id=name)], value=value):
                    self.named(name).value = value
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    self.methods[stmt.name] = stmt
                    if stmt.name == "__init__":
                        self._instance_fields(stmt)
                case _:
                    pass

    def named(self, name: str) -> ClassAttribute:
        """The attribute `name`, begun with nothing said at its first mention.

        Args:
            name: The attribute's name.

        Returns:
            Its attribute, to add what the source says.
        """
        if name not in self.attributes:
            self.attributes[name] = ClassAttribute()
        return self.attributes[name]

    def said(self, name: str) -> ClassAttribute:
        """What the source says of the attribute `name`.

        Args:
            name: The attribute's name.

        Returns:
            Its attribute; one with nothing said for a name the class does not mention.
        """
        return self.attributes.get(name) or ClassAttribute()

    def _instance_fields(self, init: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Note what the constructor sets on `self`: `self.x: T = ...` and `self.x = Cls(...)` are fields, and every
        value it sets an attribute to otherwise, one by one for `self.a, self.b = a, b`, is handed (`handed`).

        Args:
            init: The class's constructor.
        """
        self.constructor = init
        for stmt in ast.walk(init):
            match stmt:
                case ast.AnnAssign(target=ast.Attribute(value=ast.Name(id="self"), attr=attr), annotation=annotation):
                    self.named(attr).annotate(annotation)
                case ast.Assign(targets=[ast.Attribute(value=ast.Name(id="self"), attr=attr)],
                                value=ast.Call(func=ast.Name()) as made):
                    self.named(attr).annotate(made.func)
                case ast.Assign(targets=[target], value=value):
                    self._handed(target, value)
                case _:
                    pass

    def _handed(self, target: ast.expr, value: ast.expr) -> None:
        """Note each attribute of `self` that `target` sets from `value`; a call's callee stays its field, as before.

        Args:
            target: What the constructor assigns to.
            value: What it assigns.
        """
        for held, given in Finder.assigned(target, value):
            match held, given:
                case ast.Attribute(value=ast.Name(id="self"), attr=attr), ast.Call() as made:
                    attribute = self.named(attr)
                    attribute.annotate(made.func)
                    attribute.hand(given)
                case ast.Attribute(value=ast.Name(id="self"), attr=attr), _:
                    self.named(attr).hand(given)
                case _:
                    pass


class Index:
    """Every module and class of a population, and how a name in a module resolves."""

    #: The library's repository methods that answer the table's own rows (Advanced Alchemy's
    #: `SQLAlchemyAsyncRepository`, foreign code the typer cannot read).
    LIBRARY_ROWS: ClassVar[frozenset[str]] = frozenset({
        "get", "get_one", "get_one_or_none", "get_many", "list", "add", "add_many", "upsert", "update",
        "delete", "delete_where", "list_and_count", "get_or_upsert", "find"})
    #: Calls that hand back what they were given, or an element of it.
    PASS_THROUGH: ClassVar[frozenset[str]] = frozenset({
        "list", "tuple", "set", "frozenset", "sorted", "reversed", "iter", "next", "max", "min", "enumerate",
        "zip", "filter", "dict", "all", "one", "one_or_none", "first", "scalar", "scalar_one", "scalar_one_or_none",
        "scalars", "unique", "items", "values", "keys", "get", "pop", "setdefault", "copy", "fromkeys"})

    def __init__(self, modules: Sequence[Module]) -> None:
        self.modules = {module.name: module for module in modules}
        self.classes: dict[ClassKey, ClassInfo] = {}
        self.functions: dict[ClassKey, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        for module in modules:
            for stmt in module.tree.body:
                match stmt:
                    case ast.ClassDef():
                        info = ClassInfo(module, stmt)
                        self.classes[info.key] = info
                    case ast.FunctionDef() | ast.AsyncFunctionDef():
                        self.functions[module.name + ":" + stmt.name] = stmt
                    case _:
                        pass
        #: The classes that set a value on their body, by the name they set it under (`set_below`).
        self.setting: dict[str, list[ClassInfo]] = {}
        for info in self.classes.values():
            for name, attribute in info.attributes.items():
                if attribute.value is not None:
                    self.setting.setdefault(name, []).append(info)
        #: Each class's constructor scope, filled once (`handed`); None while it is being filled.
        self.constructors: dict[ClassKey, Scope | None] = {}

    def handed(self, info: ClassInfo, attr: str) -> TypeSet:
        """What `info`'s constructor sets `attr` to from what it was handed, typed in the constructor's own scope.

        Args:
            info: The class.
            attr: The attribute.

        Returns:
            The classes the value may be; none for an attribute the constructor sets no such value, and none while
            the constructor's scope is being filled (a constructor reading an attribute it sets).
        """
        constructor, given = info.constructor, info.said(attr).handed
        if given is None or constructor is None:
            return NOTHING
        if info.key not in self.constructors:
            self.constructors[info.key] = None
            self.constructors[info.key] = Function(self, info.module, info, constructor, None).scope
        scope = self.constructors[info.key]
        return NOTHING if scope is None else scope.of(given)

    def set_below(self, owners: TypeSet, attr: str) -> TypeSet:
        """What each class of `owners`, and each class deriving one of them, sets on its body under
        `attr`: the values a family's hole holds, as its members fill it (`table = Contact`), which a
        method of the family's base reads through `self`."""
        found: set[ClassKey] = set()
        for info in self.setting.get(attr, []):
            if any(base.key in owners for base in self.mro(info.key)):
                found |= Scope(self, info.module, info).of(info.said(attr).value)
        return frozenset(found)

    def resolve(self, module: Module, name: str) -> ClassKey | None:
        """What `name` names in `module`, followed through a re-export, or None."""
        key = module.names.get(name)
        for _ in range(4):
            if key is None or key in self.classes or key in self.functions:
                return key
            source, _, short = key.partition(":")
            held = self.modules.get(source)
            if held is None:
                return key
            key = held.names.get(short)
        return key

    def mro(self, key: ClassKey) -> Iterator[ClassInfo]:
        """The class and every base the index holds, nearest first."""
        seen: set[ClassKey] = set()
        waiting = [key]
        while waiting:
            current = waiting.pop(0)
            info = self.classes.get(current)
            if info is None or current in seen:
                continue
            seen.add(current)
            yield info
            for base in info.bases:
                target = base.value if isinstance(base, ast.Subscript) else base
                if isinstance(target, ast.Name):
                    resolved = self.resolve(info.module, target.id)
                    if resolved is not None:
                        waiting.append(resolved)

    def annotation(self, module: Module, annotation: ast.expr | None, depth: int = 0) -> TypeSet:
        """Every class of the index an annotation names, looked through containers, unions and
        aliases to any depth."""
        if annotation is None or depth > 6:
            return NOTHING
        found: set[ClassKey] = set()
        for node in ast.walk(annotation):
            match node:
                case ast.Constant(value=str(text)):
                    try:
                        found |= self.annotation(module, ast.parse(text, mode="eval").body, depth + 1)
                    except SyntaxError:
                        pass
                case ast.Name(id=name):
                    key = self.resolve(module, name)
                    if key in self.classes:
                        found.add(key)
                    elif name in module.aliases and name not in module.typevars:
                        found |= self.annotation(module, module.aliases[name], depth + 1)
                case _:
                    pass
        return frozenset(found)

    #: Annotations that hold their first argument's values, and those that hold their last.
    HOLDS_FIRST: ClassVar[frozenset[str]] = frozenset({
        "list", "List", "Sequence", "Iterable", "Iterator", "AsyncIterator", "set", "frozenset", "Set", "FrozenSet",
        "Collection", "Awaitable", "Coroutine"})
    HOLDS_LAST: ClassVar[frozenset[str]] = frozenset({"dict", "Dict", "Mapping", "MappingProxyType"})

    def shape(self, module: Module, annotation: ast.expr | None, depth: int = 0) -> Shape | None:
        """The tuple an annotation holds, by position, under its containers; None for no tuple."""
        if annotation is None or depth > 6:
            return None
        match annotation:
            case ast.Constant(value=str(text)):
                try:
                    return self.shape(module, ast.parse(text, mode="eval").body, depth + 1)
                except SyntaxError:
                    return None
            case ast.Name(id=name) if name in module.aliases and self.resolve(module, name) not in self.classes:
                return self.shape(module, module.aliases[name], depth + 1)
            case ast.BinOp(op=ast.BitOr(), left=left, right=right):
                found = [s for s in (self.shape(module, left, depth + 1), self.shape(module, right, depth + 1)) if s]
                return found[0] if len(found) == 1 else None
            case ast.Subscript(value=ast.Name(id=base) | ast.Attribute(attr=base), slice=held):
                args = list(held.elts) if isinstance(held, ast.Tuple) else [held]
                if base in ("tuple", "Tuple"):
                    if any(isinstance(a, ast.Constant) and a.value is Ellipsis for a in args):
                        element = self.shape(module, args[0], depth + 1)
                        return element.outer() if element else None
                    return Shape(depth=0, positions=tuple(self.annotation(module, a) for a in args))
                if base in self.HOLDS_FIRST or base in self.HOLDS_LAST:
                    element = self.shape(module, args[0] if base in self.HOLDS_FIRST else args[-1], depth + 1)
                    return element.outer() if element else None
                return None
            case _:
                return None

    def model_type(self, key: ClassKey) -> TypeSet:
        """The table a repository owns, through its bases."""
        for info in self.mro(key):
            owned = info.said("model_type").value
            if owned is not None:
                return self.annotation(info.module, owned)
        return NOTHING

    def returns_typevar(self, module: Module, function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """Whether a function answers a type variable (`-> M | None`): what it was given, or its
        repository's table."""
        return function.returns is not None and any(
            isinstance(n, ast.Name) and n.id in module.typevars for n in ast.walk(function.returns))


# ── typing an expression ─────────────────────────────────────────────────────────────────────
class Scope:
    """What each local name of one function (or a module's top level) may hold."""

    def __init__(self, index: Index, module: Module, owner: ClassInfo | None, outer: Scope | None = None) -> None:
        self.index, self.module, self.owner = index, module, owner
        self.names: dict[str, TypeSet] = dict(outer.names) if outer is not None else {}
        self.shapes: dict[str, Shape] = dict(outer.shapes) if outer is not None else {}

    def bind(self, name: str, types: TypeSet) -> bool:
        before = self.names.get(name, NOTHING)
        after = before | types
        self.names[name] = after
        return after != before

    def of(self, expr: ast.expr | None) -> TypeSet:
        """What `expr` may evaluate to."""
        index, module = self.index, self.module
        match expr:
            case None:
                return NOTHING
            case ast.Name(id=name):
                if name in self.names:
                    return self.names[name]
                key = index.resolve(module, name)
                if key in index.classes:
                    return frozenset({key})
                if name in module.aliases:
                    return index.annotation(module, module.aliases[name]) | self._value_of(module.aliases[name])
                return NOTHING
            case ast.Attribute(value=value, attr=attr):
                return self.member(self.of(value), attr)
            case ast.Call():
                return self.call(expr)
            case ast.Subscript(value=value, slice=position):
                shape = self.shape(value)
                at = self._position(position)
                if shape is not None and shape.depth == 0 and at is not None \
                        and -len(shape.positions) <= at < len(shape.positions):
                    return shape.positions[at]
                return self.of(value)
            case ast.Await(value=value) | ast.Starred(value=value) | ast.NamedExpr(value=value):
                return self.of(value)
            case ast.IfExp(body=body, orelse=orelse):
                return self.of(body) | self.of(orelse)
            case ast.BoolOp(values=values) | ast.List(elts=values) | ast.Tuple(elts=values) | ast.Set(elts=values):
                return frozenset().union(*(self.of(v) for v in values))
            case ast.Dict(values=values):
                return frozenset().union(*(self.of(v) for v in values if v is not None))
            case ast.ListComp(elt=elt, generators=generators) | ast.SetComp(elt=elt, generators=generators) | \
                    ast.GeneratorExp(elt=elt, generators=generators):
                return self.within(generators).of(elt)
            case ast.DictComp(value=elt, generators=generators):
                return self.within(generators).of(elt)
            case _:
                return NOTHING

    @staticmethod
    def _position(index: ast.expr) -> int | None:
        match index:
            case ast.Constant(value=int(at)):
                return at
            case ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=int(at))):
                return -at
            case _:
                return None

    #: Calls that hand back their first argument's tuples, container and all.
    KEEPS_SHAPE: ClassVar[frozenset[str]] = frozenset({"list", "tuple", "sorted", "reversed"})

    def shape(self, expr: ast.expr | None) -> Shape | None:
        """The tuple `expr` holds by position, under its containers, when an annotation says."""
        index, module = self.index, self.module
        match expr:
            case ast.Name(id=name):
                return self.shapes.get(name)
            case ast.Await(value=value):
                return self.shape(value)
            case ast.Subscript(value=value, slice=position):
                shape = self.shape(value)
                if shape is None:
                    return None
                return shape if isinstance(position, ast.Slice) else shape.inner()
            case ast.Attribute(value=value, attr=attr):
                for key in self.of(value):
                    for info in index.mro(key):
                        annotation = info.said(attr).annotation
                        if annotation is not None:
                            return index.shape(info.module, annotation)
                return None
            case ast.Call(func=ast.Name(id=name), args=args):
                key = index.resolve(module, name)
                if key in index.functions:
                    return index.shape(index.modules[key.partition(":")[0]], index.functions[key].returns)
                return self.shape(args[0]) if name in self.KEEPS_SHAPE and args else None
            case ast.Call(func=ast.Attribute(value=value, attr=attr)):
                for key in self.of(value):
                    for info in index.mro(key):
                        if attr in info.methods:
                            return index.shape(info.module, info.methods[attr].returns)
                return None
            case _:
                return None

    def _value_of(self, value: ast.expr) -> TypeSet:
        """A module-level value: what its expression holds, when it is a class or a call."""
        return self.of(value) if isinstance(value, (ast.Call, ast.Name, ast.Dict, ast.Tuple, ast.List)) else NOTHING

    def within(self, generators: Sequence[ast.comprehension]) -> Scope:
        inner = Scope(self.index, self.module, self.owner, self)
        for generator in generators:
            inner.bind_iterated(generator.target, generator.iter)
        return inner

    def bind_iterated(self, target: ast.expr, it: ast.expr) -> bool:
        """`for target in it`: each element of `it`, by position when it is a tuple."""
        shape = self.shape(it)
        return self.bind_target(target, self.of(it), None if shape is None else shape.inner())

    def member(self, types: TypeSet, attr: str) -> TypeSet:
        """What `x.attr` holds for an `x` of `types`: a field's annotation, what the constructor set it to from what
        it was handed, a value set on the class body, or a relationship's target.

        Args:
            types: What `x` may be.
            attr: The attribute read.

        Returns:
            The classes `x.attr` may be.
        """
        found: set[ClassKey] = set()
        for key in types:
            for info in self.index.mro(key):
                said = info.said(attr)
                if said.annotation is not None or said.handed is not None:
                    found |= self.index.annotation(info.module, said.annotation) | self.index.handed(info, attr)
                    break
                if said.value is not None:
                    found |= Scope(self.index, info.module, info).of(said.value)
                    break
        return frozenset(found)

    def call(self, call: ast.Call) -> TypeSet:
        index = self.index
        args = frozenset().union(*(self.of(arg) for arg in call.args)) if call.args else NOTHING
        match call.func:
            case ast.Name(id=name):
                key = index.resolve(self.module, name)
                if key in index.classes:
                    return frozenset({key})
                if key in index.functions:
                    function = index.functions[key]
                    holder = index.modules[key.partition(":")[0]]
                    return args if index.returns_typevar(holder, function) else index.annotation(holder, function.returns)
                return args if name in Index.PASS_THROUGH else NOTHING
            case ast.Attribute(value=value, attr=attr):
                owners = self.of(value)
                if attr in ("model_validate", "model_construct"):
                    return owners
                found: set[ClassKey] = set()
                for key in owners:
                    found |= self._method(key, attr, args)
                if not found and attr in Index.PASS_THROUGH:
                    return owners | args
                return frozenset(found)
            case _:
                return NOTHING

    def _method(self, key: ClassKey, attr: str, args: TypeSet) -> TypeSet:
        """What calling `attr` on an instance of `key` answers."""
        index = self.index
        for info in index.mro(key):
            if attr in info.methods:
                method = info.methods[attr]
                if index.returns_typevar(info.module, method):
                    owned = index.model_type(key)
                    return owned if owned else args
                return index.annotation(info.module, method.returns)
        if attr in Index.LIBRARY_ROWS:
            return index.model_type(key)
        return NOTHING

    def bind_target(self, target: ast.expr, types: TypeSet, shape: Shape | None = None) -> bool:
        match target:
            case ast.Name(id=name):
                if shape is not None:
                    self.shapes[name] = shape
                return self.bind(name, types)
            case ast.Tuple(elts=elts) | ast.List(elts=elts):
                changed = False
                positional = shape is not None and shape.depth == 0 and len(shape.positions) == len(elts)
                for at, elt in enumerate(elts):
                    held = shape.positions[at] if positional and shape is not None else types
                    changed = self.bind_target(elt, held) or changed
                return changed
            case ast.Starred(value=value):
                return self.bind_target(value, types)
            case _:
                return False


class Function:
    """One function's scope, filled to a fixed point from its parameters and its statements."""

    def __init__(self, index: Index, module: Module, owner: ClassInfo | None,
                 node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.Module | ast.ClassDef,
                 outer: Scope | None) -> None:
        self.scope = Scope(index, module, owner, outer)
        self.node = node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            arguments = node.args
            every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
            for position, arg in enumerate(every):
                if position == 0 and owner is not None and arg.annotation is None and arg.arg in ("self", "cls"):
                    self.scope.bind(arg.arg, frozenset({owner.key}))
                else:
                    self.scope.bind_target(ast.Name(id=arg.arg), index.annotation(module, arg.annotation),
                                           index.shape(module, arg.annotation))
        for _ in range(4):
            if not self._pass():
                break

    def body(self) -> Iterator[ast.AST]:
        """Every node of this function, not of a function or class inside it."""
        waiting: list[ast.AST] = list(ast.iter_child_nodes(self.node))
        while waiting:
            node = waiting.pop()
            yield node
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                waiting.extend(ast.iter_child_nodes(node))

    def _pass(self) -> bool:
        scope, changed = self.scope, False
        for node in self.body():
            match node:
                case ast.Assign(targets=targets, value=value):
                    types, shape = scope.of(value), scope.shape(value)
                    for target in targets:
                        changed = scope.bind_target(target, types, shape) or changed
                case ast.AnnAssign(target=target, annotation=annotation, value=value):
                    changed = scope.bind_target(target, scope.index.annotation(scope.module, annotation)
                                                | scope.of(value), scope.index.shape(scope.module, annotation)) or changed
                case ast.For(target=target, iter=it) | ast.AsyncFor(target=target, iter=it) | \
                        ast.comprehension(target=target, iter=it):
                    # a comprehension's names join the function's: flow-insensitive, as every bind is
                    changed = scope.bind_iterated(target, it) or changed
                case ast.withitem(context_expr=context, optional_vars=ast.expr() as target):
                    changed = scope.bind_target(target, scope.of(context)) or changed
                case ast.NamedExpr(target=target, value=value):
                    changed = scope.bind_target(target, scope.of(value)) or changed
                case _:
                    pass
        return changed


# ── finding the sites ────────────────────────────────────────────────────────────────────────
class JoinUnknown(Exception):
    """A relationship of a table's class whose join cannot be read from the models file: the class it reads is
    not one table's, or its own class has no one column that refers to that table and it names none
    (`foreign_keys=[column]`). The audit cannot say which column the relationship reads, so it says so."""

    def __init__(self, model: str, relationship: str) -> None:
        super().__init__(f"{model}.{relationship}: the audit cannot read which column this relationship joins on")
        self.model, self.relationship = model, relationship


class Tables:
    """The database's tables and columns, read from its models file: from the disk (`of`), or from the
    text of the models files at any commit (`of_text`, which `tools/ci/quality/change_spread.py` reads both sides
    of a change with)."""

    def __init__(self, database: Database, models: ast.Module, every_table: Sequence[ast.ClassDef], rel: str,
                 module: str) -> None:
        """`models`: the database's models file, parsed; `every_table`: the base every table takes and the
        classes the node's models derive from it (`_every_table`); `rel` and `module`: the file's path from
        the checkout's root and its dotted name."""
        self.database = database
        self.rel, self.module = rel, module
        classes = {node.name: node for node in models.body if isinstance(node, ast.ClassDef)}
        for borrowed in every_table:
            classes.setdefault(borrowed.name, borrowed)
        self.columns: dict[str, dict[str, Column]] = {}
        self.joins: dict[str, dict[str, tuple[tuple[str, str], ...]]] = {}
        self.unique_with_ext_id: dict[str, frozenset[str]] = {}
        self.lines: dict[tuple[str, str], int] = {}
        #: A column's `default=`, when it is a constant: a row made without the column is written it.
        self.defaults: dict[tuple[str, str], Site] = {}
        for name, node in classes.items():
            if not self._is_table(node, classes):
                continue
            table = self._tablename(node)
            columns: dict[str, Column] = {}
            joins: dict[str, tuple[tuple[str, str], ...]] = {}
            #: The table each of the class's columns refers to, and its relationships as written: a
            #: relationship's join is read once every column of the class's line is known.
            refers: dict[str, str] = {}
            related: dict[str, ast.AnnAssign] = {}
            #: Names a class nearer the table holds as no column (`models.SearchIndex`'s `id: ClassVar[None]`):
            #: the class nearest a table wins, as Python reads an attribute, so a column a farther one declares
            #: under the name is not the table's.
            hidden: set[str] = set()
            for holder in self._line(node, classes):
                for stmt in holder.body:
                    if not (isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)):
                        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                                isinstance(d, ast.Name) and d.id == "declared_attr" for d in stmt.decorator_list) \
                                and stmt.name not in hidden:
                            if stmt.name not in columns and self._refers(stmt) is not None:
                                refers[stmt.name] = str(self._refers(stmt))
                            self._declared(name, table, stmt, columns, by_ruling=holder.name == EVERY_TABLE_BASE)
                        continue
                    attr = stmt.target.id
                    if attr in columns or attr in related or attr in hidden:
                        continue
                    if not ast.unparse(stmt.annotation).startswith("Mapped["):
                        hidden.add(attr)
                        continue
                    if isinstance(stmt.value, ast.Call) and isinstance(stmt.value.func, ast.Name) \
                            and stmt.value.func.id == "relationship":
                        related[attr] = stmt
                        continue
                    if self._refers(stmt) is not None:
                        refers[attr] = str(self._refers(stmt))
                    key = self._keyword(stmt.value, "primary_key")
                    columns[attr] = Column(model=name, table=table, name=attr, primary_key=key,
                                           database_fills=False)
                    self.lines[(name, attr)] = stmt.lineno
                    default = self._default(stmt.value)
                    if default is not None:
                        self.defaults[(name, attr)] = Site(path=self.rel, line=stmt.lineno, constant=default)
            keys = [c for c in columns.values() if c.primary_key]
            if len(keys) == 1 and self._is_int(node, classes, keys[0].name):
                columns[keys[0].name] = keys[0].model_copy(update={"database_fills": True})
            for attr, written in related.items():
                joins[attr] = self._join(name, written, refers, classes)
            self.columns[name] = columns
            self.joins[name] = joins
            self.unique_with_ext_id[name] = self._uniques(node, classes, columns)

    @classmethod
    def of(cls, database: Database, checkout: Tree) -> Tables:
        """The database's tables in `checkout`, its models files read from the disk."""
        return cls.of_text(database, checkout.models(database).read_text(encoding="utf-8"),
                           checkout.every_table.read_text(encoding="utf-8"), checkout)

    @classmethod
    def of_text(cls, database: Database, models: str, node_models: str, checkout: Tree) -> Tables:
        """The same from the text of the database's models file and of the node's file of what every
        table shares (`Tree.every_table`), at any commit: `checkout` says only where each file is."""
        path = checkout.models(database)
        return cls(database, ast.parse(models), cls._every_table(ast.parse(node_models)), checkout.rel(path),
                   ".".join(path.relative_to(checkout.component(database)).with_suffix("").parts))

    @staticmethod
    def _every_table(declared: ast.Module) -> list[ast.ClassDef]:
        """Every class of the node's file of what every table shares (`declared`, `Tree.every_table`): the
        base every table takes, the shapes (`FromSource`, `Named`, `ProtocolKeyed`, ...), `SearchIndex`, and
        the node's declarative bases. A table's columns are read down its line through them, and a models
        file declares none of them itself (each of the node's three, and the server's, whose own
        declarative base, `Supervisory`, reaches the base through them)."""
        return [node for node in declared.body if isinstance(node, ast.ClassDef)]

    def _is_table(self, node: ast.ClassDef, classes: Mapping[str, ast.ClassDef]) -> bool:
        """A class with a `__tablename__` whose line reaches the database's base."""
        if not any(isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__"
                                                     for t in s.targets) for s in node.body):
            return False
        return any(holder.name == self.database.base or any(
            isinstance(b, ast.Name) and b.id == self.database.base for b in holder.bases)
            for holder in self._line(node, classes))

    @staticmethod
    def _line(node: ast.ClassDef, classes: Mapping[str, ast.ClassDef]) -> Iterator[ast.ClassDef]:
        """The class and every base the models file defines, nearest first."""
        waiting, seen = [node], set()
        while waiting:
            current = waiting.pop(0)
            if current.name in seen:
                continue
            seen.add(current.name)
            yield current
            waiting.extend(classes[b.id] for b in current.bases if isinstance(b, ast.Name) and b.id in classes)

    @staticmethod
    def _tablename(node: ast.ClassDef) -> str:
        for stmt in node.body:
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Constant) and any(
                    isinstance(t, ast.Name) and t.id == "__tablename__" for t in stmt.targets):
                return str(stmt.value.value)
        raise LookupError(node.name + " has no __tablename__")

    def _declared(self, model: str, table: str, function: ast.FunctionDef | ast.AsyncFunctionDef,
                  columns: dict[str, Column], *, by_ruling: bool) -> None:
        """A column a shape or the base declares with `declared_attr` (`models.EveryTable`'s three, which
        are `by_ruling`)."""
        made = [n for n in ast.walk(function) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id == "mapped_column"]
        if made and function.name not in columns:
            columns[function.name] = Column(model=model, table=table, name=function.name,
                                            primary_key=self._keyword(made[0], "primary_key"), database_fills=False,
                                            by_ruling=by_ruling)
            self.lines[(model, function.name)] = function.lineno

    @staticmethod
    def _default(value: ast.expr | None) -> str | None:
        """The constant a `mapped_column(default=...)` gives a row made without the column."""
        if isinstance(value, ast.Call):
            for keyword in value.keywords:
                if keyword.arg == "default":
                    return Site.literal(keyword.value)
        return None

    @staticmethod
    def _keyword(value: ast.expr | None, word: str) -> bool:
        return isinstance(value, ast.Call) and any(
            k.arg == word and isinstance(k.value, ast.Constant) and k.value.value is True for k in value.keywords)

    def _is_int(self, node: ast.ClassDef, classes: Mapping[str, ast.ClassDef], attr: str) -> bool:
        for holder in self._line(node, classes):
            for stmt in holder.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id == attr:
                    return ast.unparse(stmt.annotation) == "Mapped[int]"
        return False

    @staticmethod
    def _refers(declared: ast.stmt) -> str | None:
        """The table a column refers to, read from its declaration (`mapped_column(Base.refers_to("handles.id"))`,
        or the same in a `declared_attr`); None for a column that refers to none."""
        for call in ast.walk(declared):
            if not isinstance(call, ast.Call) or not call.args:
                continue
            named = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", None)
            to = call.args[0]
            if named in ("refers_to", "ForeignKey") and isinstance(to, ast.Constant) and isinstance(to.value, str):
                return to.value.partition(".")[0]
        return None

    def _join(self, model: str, written: ast.AnnAssign, refers: Mapping[str, str],
              classes: Mapping[str, ast.ClassDef]) -> tuple[tuple[str, str], ...]:
        """The `Model.column` pairs a relationship joins on. A relationship names no column in a string
        (`tools/ci/tests/test_models_ordered.py`): its join is its class's own foreign key to the table of the
        class it reads, so that column, and that class's `id`. Where the class has two such columns the
        relationship says which (`foreign_keys=[column]`). Raises `JoinUnknown` when neither says."""
        if not isinstance(written.value, ast.Call) or not isinstance(written.target, ast.Name):
            raise JoinUnknown(model, ast.unparse(written.target))
        # A models file as it was at a commit before 2026-11-30 (`of_text`, which `tools/ci/quality/change_spread.py` reads
        # both sides of a past change with) wrote the join as text, and its columns named no table.
        for keyword in written.value.keywords:
            if keyword.arg == "primaryjoin" and isinstance(keyword.value, ast.Constant):
                tree = ast.parse(str(keyword.value.value), mode="eval")
                return tuple((n.value.id, n.attr) for n in ast.walk(tree)
                             if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name))
        read = [node.id for node in ast.walk(written.annotation) if isinstance(node, ast.Name) and node.id in classes
                and any(isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__"
                                                          for t in s.targets) for s in classes[node.id].body)]
        said = [node.id for keyword in written.value.keywords if keyword.arg == "foreign_keys"
                for node in ast.walk(keyword.value) if isinstance(node, ast.Name)]
        if len(read) != 1:
            raise JoinUnknown(model, written.target.id)
        own = said or [column for column, table in refers.items() if table == self._tablename(classes[read[0]])]
        if len(own) != 1:
            raise JoinUnknown(model, written.target.id)
        return ((model, own[0]), (read[0], "id"))

    def _uniques(self, node: ast.ClassDef, classes: Mapping[str, ast.ClassDef],
                 columns: Mapping[str, Column]) -> frozenset[str]:
        """Every column of a unique key that holds `ext_id`: what `ExternalRepository` matches on."""
        found: set[str] = set()
        for holder in self._line(node, classes):
            for stmt in holder.body:
                if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__table_args__"
                                                        for t in stmt.targets):
                    for call in ast.walk(stmt.value):
                        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                            continue
                        unique = call.func.id == "UniqueConstraint" or (
                            call.func.id == "Index" and any(k.arg == "unique" for k in call.keywords))
                        names = [a.value for a in call.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                        if call.func.id == "Index":
                            names = names[1:]
                        if unique and "ext_id" in names:
                            found |= set(names)
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id == "ext_id" \
                        and self._keyword(stmt.value, "unique"):
                    found.add("ext_id")
        return frozenset(found & set(columns))

    def by_key(self, key: ClassKey) -> str | None:
        """The model a class key names, when it is one of this database's tables."""
        module, _, name = key.partition(":")
        return name if module == self.module and name in self.columns else None


class Finder:
    """Every read and write of a column in a population of modules."""

    def __init__(self, tables: Tables, index: Index, modules: Sequence[Module]) -> None:
        self.tables, self.index = tables, index
        self.sites: dict[tuple[str, str], dict[Use, set[Site]]] = {
            (model, column): {Use.READ: set(), Use.WRITE: set()}
            for model, columns in tables.columns.items() for column in columns}
        for module in modules:
            self._module(module)

    def _note(self, types: TypeSet, attr: str, use: Use, module: Module, line: int,
              value: ast.expr | None = None) -> None:
        """`attr` of a row of any of `types` is used; a write says what it wrote when it is a
        constant (`value`)."""
        for key in types:
            model = self.tables.by_key(key)
            if model is None:
                continue
            if attr in self.tables.columns[model]:
                constant = Site.literal(value) if use is Use.WRITE else None
                self.sites[(model, attr)][use].add(Site(path=module.rel, line=line, constant=constant))
            elif attr in self.tables.joins[model] and use is Use.READ:
                for other, column in self.tables.joins[model][attr]:
                    if (other, column) in self.sites:
                        self.sites[(other, column)][Use.READ].add(Site(path=module.rel, line=line))

    def _module(self, module: Module) -> None:
        top = Function(self.index, module, None, module.tree, None)
        self._walk(module, top, None)

    def _walk(self, module: Module, function: Function, owner: ClassInfo | None) -> None:
        self._sites(module, function)
        for node in function.body():
            match node:
                case ast.ClassDef():
                    info = self.index.classes.get(module.name + ":" + node.name) if owner is None else None
                    self._walk(module, Function(self.index, module, info, node, function.scope), info)
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    self._walk(module, Function(self.index, module, owner, node, function.scope), owner)
                case ast.Lambda():
                    self._walk(module, Function(self.index, module, owner, node, self._lambda(function, node)), owner)
                case _:
                    pass

    def _lambda(self, function: Function, node: ast.Lambda) -> Scope:
        """A lambda passed to a call is given what the call's other arguments hold
        (`sorted(rows, key=lambda r: r.at)`)."""
        scope = Scope(self.index, function.scope.module, function.scope.owner, function.scope)
        for call in function.body():
            if isinstance(call, ast.Call) and (node in call.args or any(k.value is node for k in call.keywords)):
                held = frozenset().union(*(scope.of(a) for a in call.args if a is not node))
                for arg in node.args.args:
                    scope.bind(arg.arg, held)
        return scope

    def _sites(self, module: Module, function: Function) -> None:
        scope = function.scope
        skipped: set[int] = set()          # named as written, or read only to be written back
        assigned: dict[int, ast.expr] = {}
        for node in function.body():
            match node:
                case ast.Call():
                    skipped |= self._call(module, scope, node)
                case ast.Assign(targets=targets, value=value):
                    for target in targets:
                        for held, given in self.assigned(target, value):
                            assigned[id(held)] = given
                            skipped |= self._self_reads(scope, held, given)
                case ast.AugAssign(target=ast.Attribute() as held, value=value):
                    # `row.calls += n` reads the column only to write it back: an accumulator
                    # nobody reads is unread
                    skipped |= self._self_reads(scope, held, value)
                case _:
                    pass
        for node in function.body():
            if isinstance(node, ast.Attribute) and id(node) not in skipped:
                use = Use.WRITE if isinstance(node.ctx, (ast.Store, ast.Del)) else Use.READ
                self._note(scope.of(node.value), node.attr, use, module, node.lineno, assigned.get(id(node)))

    def _self_reads(self, scope: Scope, target: ast.Attribute, value: ast.expr) -> set[int]:
        """The loads in `value` of the very column `target` writes (`row.repo = ask.repo or
        row.repo`, `row.calls = row.calls + n`): a column read only to be written back has no
        reader."""
        tables = {self.tables.by_key(key) for key in scope.of(target.value)} - {None}
        return {id(node) for node in ast.walk(value) if isinstance(node, ast.Attribute) and node.attr == target.attr
                and tables & {self.tables.by_key(key) for key in scope.of(node.value)}}

    @staticmethod
    def assigned(target: ast.expr, value: ast.expr) -> list[tuple[ast.Attribute, ast.expr]]:
        """What each attribute target of an assignment is given, position by position for `a.x, a.y = 1, 2`.

        Args:
            target: What the assignment assigns to.
            value: What it assigns.

        Returns:
            Each attribute target with its value; none for a target given a computed tuple, which is given nothing
            known.
        """
        if isinstance(target, ast.Attribute):
            return [(target, value)]
        if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) and len(target.elts) == len(value.elts):
            found: list[tuple[ast.Attribute, ast.expr]] = []
            for each, given in zip(target.elts, value.elts):
                found.extend(Finder.assigned(each, given))
            return found
        return []

    def _call(self, module: Module, scope: Scope, call: ast.Call) -> set[int]:
        """The writes a call makes, and the `Model.column` nodes it names as written (so they are
        not counted as reads)."""
        written: set[int] = set()
        match call.func:
            case ast.Name():
                made = scope.of(call.func)
            case ast.Attribute(value=ast.Name(id="self") as owner, attr=attr):
                made = self.index.set_below(scope.of(owner), attr)     # a family's hole, filled with a model
            case _:
                made = NOTHING
        for key in made:
            for keyword in call.keywords:
                if keyword.arg is not None:
                    self._note(frozenset({key}), keyword.arg, Use.WRITE, module, call.lineno, keyword.value)
        if isinstance(call.func, ast.Attribute):
            attr = call.func.attr
            if attr in ("values", "on_conflict_do_update"):
                target = self._statement_model(scope, call.func.value)
                for keyword in call.keywords:
                    if keyword.arg is not None and keyword.arg != "set_":
                        self._note(target, keyword.arg, Use.WRITE, module, call.lineno, keyword.value)
                dicts = [a for a in call.args if isinstance(a, ast.Dict)]
                dicts += [k.value for k in call.keywords if k.arg == "set_" and isinstance(k.value, ast.Dict)]
                for held in dicts:
                    for key_node, value in zip(held.keys, held.values):
                        if isinstance(key_node, ast.Attribute):
                            self._note(scope.of(key_node.value), key_node.attr, Use.WRITE, module, call.lineno, value)
                            written.add(id(key_node))
            if attr == "model_validate" and any(k.arg == "from_attributes" for k in call.keywords) and call.args:
                wire = scope.of(call.func.value)
                rows = scope.of(call.args[0])
                for key in wire:
                    for info in self.index.mro(key):
                        for field, said in info.attributes.items():
                            if said.annotation is not None:
                                self._note(rows, field, Use.READ, module, call.lineno)
        return written

    def _statement_model(self, scope: Scope, expr: ast.expr) -> TypeSet:
        """The table of `insert(M)`/`update(M)` at the root of a statement's call chain."""
        while isinstance(expr, (ast.Call, ast.Attribute)):
            if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id in ("insert", "update") \
                    and expr.args:
                return scope.of(expr.args[0])
            expr = expr.func if isinstance(expr, ast.Call) else expr.value
        return NOTHING

    def external_keys(self) -> None:
        """`ExternalRepository.of` reads the key columns of its table, and `find_or_create` writes
        a new row's `id` and a known row's `name` (`repositories/base.py`)."""
        for info in self.index.classes.values():
            if info.key.endswith(":ExternalRepository"):
                continue
            if not any(base.key.endswith(":ExternalRepository") for base in self.index.mro(info.key)):
                continue
            for key in self.index.model_type(info.key):
                model = self.tables.by_key(key)
                if model is None:
                    continue
                site = Site(path=info.module.rel, line=info.node.lineno)
                for column in self.tables.unique_with_ext_id[model]:
                    self.sites[(model, column)][Use.READ].add(site)
                for column in ("id", "name"):
                    if (model, column) in self.sites:
                        self.sites[(model, column)][Use.WRITE].add(site)


# ── the audit ────────────────────────────────────────────────────────────────────────────────
class SqlRead(Frozen):
    """One SELECT literal outside the node, and what preparing it against the file's tables said:
    the columns it reads, or SQLite's refusal (a name, never a value)."""
    path: str
    line: int
    reads: tuple[tuple[str, str], ...]
    refused: str | None


class OutsideSql:
    """The SQL literals of the components that may send SQL to a mirror's file, each prepared against
    the file's tables (`Tables`, AST-read: no model is imported). See the module's docstring."""
    #: Where the literals are looked for, from the repo root: (folder, the suffixes read there; ""
    #: is a script with no suffix, read when it starts with `#!`).
    ROOTS: ClassVar[tuple[tuple[str, tuple[str, ...]], ...]] = (
        ("prototypes/server/server", (".py",)),
        ("prototypes/local", (".py", "")), ("prototypes/matterboard-cli", (".py",)),
        ("prototypes/matter-web/lib", (".ts", ".tsx")), ("prototypes/matter-web/components", (".ts", ".tsx")),
        ("prototypes/matter-web/app", (".ts", ".tsx")))
    #: Folders never read: tests, installed packages, and Postgres revisions.
    SKIPPED: ClassVar[frozenset[str]] = frozenset({"tests", ".venv", "node_modules", "__pycache__", "alembic",
                                                     "load-results", ".next"})
    _STATEMENT: ClassVar[re.Pattern[str]] = re.compile(r"\s*(select|with)\b", re.IGNORECASE)
    _FIELD: ClassVar[re.Pattern[str]] = re.compile(r"\{[A-Za-z_][A-Za-z_0-9]*\}")      # a `.format` field
    _QUOTED: ClassVar[re.Pattern[str]] = re.compile(r"([\"'`])((?:\\.|(?!\1).)*)\1", re.DOTALL)
    _NO_COLUMN: ClassVar[str] = "no such column"

    def __init__(self, tables: Tables, checkout: Tree) -> None:
        self.checkout = checkout
        self._db = sqlite3.connect(":memory:")
        for columns in tables.columns.values():
            table = next(iter(columns.values())).table
            self._db.execute('CREATE TABLE "' + table + '" (' + ", ".join('"' + c + '"' for c in columns) + ")")
        self._db.create_function("regexp", 2, self._never_run)
        self._read: list[tuple[str, str]] = []
        self._db.set_authorizer(self._authorize)
        self.statements = tuple(self._prepared(path, line, text) for path, line, text in self._literals())

    @staticmethod
    def _never_run(_pattern: str, _value: str) -> bool:
        """`REGEXP`, which must exist for a statement using it to prepare; nothing is run."""
        return False

    def _authorize(self, action: int, table: str | None, column: str | None, _db: str | None,
                   _via: str | None) -> int:
        if action == sqlite3.SQLITE_READ and table is not None and column:
            self._read.append((table, column))
        return sqlite3.SQLITE_OK

    def _prepared(self, path: pathlib.Path, line: int, text: str) -> SqlRead:
        self._read = []
        refused: str | None = None
        try:
            self._db.execute(self._FIELD.sub("", text))
        except sqlite3.ProgrammingError:
            pass                                    # prepared; only its parameters are unbound
        except sqlite3.Error as error:
            refused = str(error).split("\n", 1)[0]
        return SqlRead(path=self.checkout.rel(path), line=line, refused=refused,
                       reads=() if refused is not None else tuple(sorted(set(self._read))))

    def _files(self) -> Iterator[pathlib.Path]:
        for folder, suffixes in self.ROOTS:
            root = self.checkout.root / folder
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*")):
                parts = path.relative_to(root).parts
                if path.is_file() and path.suffix in suffixes and not self.SKIPPED & set(parts) \
                        and not path.name.endswith((".test.ts", ".generated.ts")) \
                        and (path.suffix or path.read_bytes()[:2] == b"#!"):
                    yield path

    def _literals(self) -> Iterator[tuple[pathlib.Path, int, str]]:
        """Every string literal that begins as a SELECT: Python's from the AST (adjacent literals
        are one), TypeScript's quoted strings by pattern."""
        for path in self._files():
            text = path.read_text(errors="replace")
            if path.suffix in (".ts", ".tsx"):
                found = [(text.count("\n", 0, m.start()) + 1, m.group(2)) for m in self._QUOTED.finditer(text)]
            else:
                try:
                    tree = ast.parse(text)
                except SyntaxError:
                    continue
                found = [(node.lineno, node.value) for node in ast.walk(tree)
                         if isinstance(node, ast.Constant) and isinstance(node.value, str)]
            yield from ((path, line, literal) for line, literal in found if self._STATEMENT.match(literal))

    def reads(self) -> dict[tuple[str, str], list[Site]]:
        """Each (table, column) a prepared literal reads, with where."""
        out: dict[tuple[str, str], list[Site]] = {}
        for statement in self.statements:
            for read in statement.reads:
                out.setdefault(read, []).append(Site(path=statement.path, line=statement.line))
        return out

    def breaches(self) -> list[Breach]:
        """A module that sends SQL to the file and names a column it does not have; a module whose
        SQL reads the file's tables that `SENDS_SQL` does not list; an entry no SQL backs."""
        found: list[Breach] = []
        reading = {s.path for s in self.statements if s.refused is None}      # it prepared on the file's tables
        for statement in self.statements:
            if statement.path in SENDS_SQL and statement.refused is not None \
                    and statement.refused.startswith(self._NO_COLUMN):
                found.append(Breach(label=statement.path + ":" + str(statement.line),
                                    says="sends the file SQL it would refuse: " + statement.refused))
        for path in sorted(reading - set(SENDS_SQL)):
            found.append(Breach(label=path, says="holds SQL that reads the file's tables and is not in SENDS_SQL"))
        for path in sorted(set(SENDS_SQL) - reading):
            if (self.checkout.root / path).exists():
                found.append(Breach(label=path, says="is in SENDS_SQL and no SQL of it reads the file: take it out"))
        return found


#: The modules outside the node that send SQL to a mirror's file, each with how. Exact both ways
#: (`OutsideSql.breaches`); one absent from a checkout (a test's copy) is not looked for.
SENDS_SQL: Mapping[str, str] = MappingProxyType({
    # The old server's tool reads (`matterboard_mirror_read.py`) and a family's file side
    # (`matterboard_account_file.py`) were the two; they left with its code (minimum E26). A module that
    # starts sending SQL to the file is red until it is named here.
})


class Verdict(Frozen):
    """One column's finding: who writes it, who reads it, and who reads it only in a test."""
    column: Column
    writers: tuple[Site, ...]
    readers: tuple[Site, ...]
    test_readers: tuple[Site, ...]

    @property
    def constant(self) -> str | None:
        """The one literal every writer writes, when they all write the same one: the column is a
        constant, which earns no column."""
        written = {site.constant for site in self.writers}
        return next(iter(written)) if len(written) == 1 and None not in written else None

    @property
    def lacks(self) -> tuple[Use, ...]:
        """What the column has none of, its key and a database-filled number aside. A column only
        ever written one constant has no writer."""
        lacking = []
        if (not self.writers or self.constant is not None) and not self.column.database_fills:
            lacking.append(Use.WRITE)
        if not self.readers and not self.column.primary_key:
            lacking.append(Use.READ)
        return tuple(lacking)


class Breach(Frozen):
    """What the gate reds: a column missing a reader or a writer with no exemption, or an
    exemption that no longer exempts anything."""
    label: str
    says: str


class Audit:
    """One database's audit: every column, its sites, and what breaches the rule."""

    def __init__(self, database: Database, checkout: Tree | None = None) -> None:
        self.database = database
        self.checkout = checkout or Tree()
        self.tables = Tables.of(database, self.checkout)
        product = self.product_files()
        tests = self.test_files()
        root = self.checkout.component(database)
        extra = [Module(self.checkout, self.checkout.node_base, self.checkout.node)] \
            if database is Database.SUPERVISORY else []
        # what a name of a table resolves to; never a site
        extra.append(Module(self.checkout, self.checkout.models(database), root))
        if database is not Database.SUPERVISORY:      # the node's bases and shapes stand beside its models
            extra.append(Module(self.checkout, self.checkout.every_table, root))
        self.modules = [Module(self.checkout, path, root) for path in product]
        self.test_modules = [Module(self.checkout, path, root) for path in tests]
        index = Index([*self.modules, *extra])
        self.finder = Finder(self.tables, index, self.modules)
        self.finder.external_keys()
        test_index = Index([*self.modules, *extra, *self.test_modules])
        self.tests = Finder(self.tables, test_index, self.test_modules)
        self.outside = OutsideSql(self.tables, self.checkout) if database is Database.MIRROR else None
        self._outside_reads = {} if self.outside is None else self.outside.reads()
        # `EVERY_TABLE` is kept by ruling, whoever reads it: never on trial (the module's docstring).
        self.verdicts = tuple(self._verdict(model, column) for model, columns in self.tables.columns.items()
                              for column in columns.values() if not column.by_ruling)

    def product_files(self) -> list[pathlib.Path]:
        """Every `.py` of the component's packages outside tests and migrations, but the models."""
        return [path for path in self._python() if not self._is_test(path)
                and "migrations" not in self._parts(path) and path != self.checkout.models(self.database)
                and path.parent != self.checkout.every_table.parent]

    def test_files(self) -> list[pathlib.Path]:
        return [path for path in self._python() if self._is_test(path)]

    def _python(self) -> list[pathlib.Path]:
        root = self.checkout.component(self.database)
        return sorted(path for path in root.rglob("*.py")
                      if ".venv" not in self._parts(path) and "__pycache__" not in self._parts(path))

    def _parts(self, path: pathlib.Path) -> tuple[str, ...]:
        """A path's folders inside the component, so where the checkout sits never decides."""
        return path.relative_to(self.checkout.component(self.database)).parts

    def _is_test(self, path: pathlib.Path) -> bool:
        return "tests" in self._parts(path)

    def _verdict(self, model: str, column: Column) -> Verdict:
        sites = self.finder.sites[(model, column.name)]
        written = set(sites[Use.WRITE])
        if written and (model, column.name) in self.tables.defaults:
            written.add(self.tables.defaults[(model, column.name)])     # a row made without it holds this
        outside = self._outside_reads.get((column.table, column.name), [])
        return Verdict(column=column, writers=tuple(sorted(written, key=Site.order)),
                       readers=tuple(sorted({*sites[Use.READ], *outside}, key=Site.order)),
                       test_readers=tuple(sorted(self.tests.sites[(model, column.name)][Use.READ], key=Site.order)))

    def breaches(self, exemptions: Mapping[str, Exemption] | None = None) -> list[Breach]:
        """Every column that lacks a reader or a writer with no entry saying exactly that, and
        every entry that covers nothing. `exemptions` stands in for this database's
        `EXEMPTIONS` and `LEAVING` together."""
        entries = dict(exemptions) if exemptions is not None else {
            **EXEMPTIONS[self.database], **LEAVING[self.database]}
        found: list[Breach] = []
        lacking = {v.column.label: frozenset(v.lacks) for v in self.verdicts if v.lacks}
        tables = {v.column.table for v in self.verdicts}
        for label, lacks in lacking.items():
            entry = entries.get(label) or entries.get(label.split(".", 1)[0] + Exemption.WHOLE)
            if entry is None:
                found.append(Breach(label=label, says="has no " + " and no ".join(
                    "reader" if use is Use.READ else "writer" for use in sorted(lacks)) + ", and no entry"))
            elif not entry.label_whole(label, entries) and entry.lacks != lacks:
                found.append(Breach(label=label, says="lacks " + ", ".join(sorted(lacks))
                                    + " but its entry says " + ", ".join(sorted(entry.lacks))))
        for label in entries:
            table, _, column = label.partition(".")
            if column == "*":
                if table not in tables:
                    found.append(Breach(label=label, says="names no table of the " + self.database + " database"))
                elif not any(each.startswith(table + ".") for each in lacking):
                    found.append(Breach(label=label, says="covers a table none of whose columns lacks anything"))
            elif label not in lacking:
                found.append(Breach(label=label, says="has an entry but lacks nothing, or is no column: take it out"))
        return found + ([] if self.outside is None else self.outside.breaches())

    def verdict_of(self, verdict: Verdict) -> str:
        """What the plan does with a column: its entry's word, or that it earns its place."""
        if not verdict.lacks:
            return "keep"
        label = verdict.column.label
        kept, leaving = EXEMPTIONS[self.database], LEAVING[self.database]
        whole = label.split(".", 1)[0] + Exemption.WHOLE
        exempt = kept.get(label) or kept.get(whole)
        if exempt is not None:
            return "keep: " + exempt.reason.split(":", 1)[0]
        entry = leaving.get(label) or leaving.get(whole)
        if entry is None:
            return "BREACH"
        return entry.reason.split(":", 1)[0] if entry.reason.startswith(("drop", "ASK")) else "leaves (E5b)"

    def table(self) -> str:
        """The findings as a Markdown table: what `docs/plans/column-audit.md` holds."""
        lines = ["| column | writers | readers | test readers | lacks | verdict |", "|---|---|---|---|---|---|"]
        for verdict in self.verdicts:
            written = Site.shown(verdict.writers, verdict.column.database_fills)
            if verdict.constant is not None:
                written = "only `" + verdict.constant + "`: " + written
            lines.append("| `" + verdict.column.label + "` | " + written + " | "
                         + Site.shown(verdict.readers, verdict.column.primary_key) + " | "
                         + Site.shown(verdict.test_readers, False) + " | "
                         + (", ".join(verdict.lacks) or "—") + " | " + self.verdict_of(verdict) + " |")
        return "\n".join(lines) + "\n"


class Cli:
    """`python -m tools.ci.quality.column_audit [mirror|supervisory]`: print the findings table and the
    breaches."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
        parser.add_argument("database", choices=[d.value for d in Database], nargs="?")
        parsed = parser.parse_args(argv)
        chosen: Iterable[Database] = [Database(parsed.database)] if parsed.database else list(Database)
        failed = False
        for database in chosen:
            audit = Audit(database)
            print("## " + database + "\n")
            print(audit.table())
            for breach in audit.breaches():
                failed = True
                print("BREACH " + breach.label + " " + breach.says)
        return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
