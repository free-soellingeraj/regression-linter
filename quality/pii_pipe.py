"""THE PIPE CHECK — personal data leaves a process only by a route in the pipe.

Aaron, 2026-11-19: "is all PII traveling through one TLS pipe ... that pipe terminates inside the
secure enclave only. Static analysis should be good." The plan is
`docs/plans/pii-pipe-check.md`; this is its §5.

THE RULE (§4.1). A personal value leaves a process only into the person's encrypted file, over TLS
that ends inside an attested component, as ciphertext only the node or the owner can open, to a
process inside the same attested image, between the owner's own processes before sealing, or onto
the owner's own screen. Any other edge is a named detour with the plan that ends it, or a breach on
`tools/ci/quality/not_yet_piped.json`, a list that only shrinks.

ONE TABLE. Every allowed edge is an `Edge` of its module's row in the CASA egress map
(`tools/casa/egress_sinks.py`, `SINKS`), with its `Route`; there is no second map. A breach lives
only on the shrinking list, with the PR that ends it.

PERSONAL DATA IS A TYPE (§3), derived once, in the node, into
`prototypes/node/vectors/personal-v1.json`. This reads that file and derives nothing
again. The old server, which is not shaped, holds personal data by declaration (R5, `Holders`), and
so do the Python connectors, whose batches are untyped dictionaries.

THE FACT SOURCES (§5.1): one per language, registered in `FACT_SOURCES`, each an implementation of
`FactSource`, whose one `@final` method `facts` the judge calls; a source fills only its holes:
`_files` (its population), `_holders` (which files hold personal data), `_sinks` (the sink calls in
a file, by `Sink`, each with its enclosing function) and `_flows` (which of those a personal value
reaches; None for a source that reads files only, which its `precision` says). A language with no
source yet is in `NOT_YET_SOURCED`, with the PR that writes it; its breaches are declared and
reported "not yet scanned" until then.

LAYER A (§5.2): in every file that holds a personal type, every sink call is an edge, keyed by
(file, enclosing function, sink). Sound at file level and coarse. It is the only layer for a file
that holds personal data by declaration (the old server, the connectors): there are no types to
follow there.

LAYER B (§5.3, `Flow`), on the node's files in the manifest: of layer A's sink calls, only those a
personal value reaches. A parameter declared as a personal model (or a container of one, a base
of one, or no type at all) is personal; so is what a call returns when its callee, read from its
own module, declares a personal model. A personal field of a personal value is personal and a
kept one is not (the field rule); anything built from a personal value is personal, unless a
sanitiser made it (`Flow.SANITIZERS`) or its callee declares a kept type; an instance attribute a
method assigns a personal value is personal class-wide; a foreign exception raised over personal
data is personal, one of the node's own is what its annotations say. What it cannot see, said
plainly and held by fixtures in `tools/ci/tests/test_pii_pipe.py`: a value passed through a
module-level variable, and a callback called later with what it was registered with.

A WRITE THROUGH A SHARED METHOD (`SharedWrites`) is the calling repository's: a method of ours written
over a type variable (a generic base's or mixin's, or a function whose signature names one) writes the
rows of whatever table its caller binds, so its own lines name none. Each call of one in a concrete
repository's own method is a sink call there, as the library's `add` is, and it carries what its
arguments carry or what the shared method writes with each type variable read as the table the caller
binds, read from the class hierarchy. It only adds: every sink call found without it is still found. A
call whose type variables it cannot bind, or a shared method reached in a form it does not read, is
unresolved, and fails the check.

THE JUDGE (`PipeJudge`) holds the table, the list and the facts exact both ways: an edge with no row
or entry is new; a row's edge or a list's entry the scan no longer finds is stale; an edge both
allowed and listed is listed twice; a row whose route does not fit where it is (`RouteRule`) is
wrong; a shared write it cannot bind is unresolved. `--write` drops what the tree has fixed from the
list and REFUSES to add an entry.

    prototypes/server/.venv/bin/python -m tools.ci.quality.pii_pipe --check
    prototypes/server/.venv/bin/python -m tools.ci.quality.pii_pipe --report <path>
    prototypes/server/.venv/bin/python -m tools.ci.quality.pii_pipe --write

Read, never imported (CLAUDE.md): every fact comes from the source by AST. The two seams it reuses
are loaded by path, as the CASA map loads them.
"""
from __future__ import annotations

import argparse
import ast
import functools
import hashlib
import inspect
import json
import pathlib
import subprocess
import sys
import tempfile
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum
from operator import attrgetter
from types import MappingProxyType, ModuleType, SimpleNamespace
from typing import ClassVar, Self, final

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from pydantic import BaseModel, ConfigDict, Field

from tools.ci.quality.annotation_ratchet import ROUTE_VERBS
from tools.casa.egress_sinks import (
    NETWORK_FILES, SINKS, Deployable, Edge, InjectedHttps, InjectedHttpx, NodeLoopback,
    NodeOutsideModel, Population,
    Route, Sink,
    _module_constants, _uses_safe_http, sink_discovery, subprocess_calls, transport_imports,
)
from tools.ci.quality.minimum_set import REPO, Manifest, RepoPath
from tools.ci.quality.minimum_shape import Language
from tools.ci.readers.repo_tree import RepoTree
from tools.ci.quality.structure_ratchet import TS_TOKEN, TsToken

NOT_YET_PIPED = REPO / "tools" / "ci" / "quality" / "not_yet_piped.json"
PERSONAL = REPO / "prototypes" / "node" / "vectors" / "personal-v1.json"
REGENERATE = "prototypes/server/.venv/bin/python -m tools.ci.quality.pii_pipe --write"
#: The site of a sink call outside every function and class.
MODULE = "<module>"
#: No type variable read as a class: how layer B reads a function on its own (`Flow.bound`).
UNBOUND: Mapping[str, str] = MappingProxyType({})


class Precision(StrEnum):
    """What a fact source can tell: which files hold personal data and send (FILE, layer A); which
    sink calls a personal value reaches (FLOW, layer B); or layer A narrowed per function by a
    person who read each one (HAND, where no layer B exists yet)."""
    FILE = "file"
    FLOW = "flow"
    HAND = "hand"


class Found(BaseModel):
    """One sink call in a file that holds personal data: where, into what, and on which line."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    path: RepoPath
    site: str
    sink: Sink
    line: int

    @property
    def key(self) -> EdgeKey:
        return EdgeKey(path=self.path, site=self.site, sink=self.sink)


class EdgeKey(BaseModel):
    """An edge as the table and the list name it: a file, a function, a sink. No line."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    path: RepoPath
    site: str
    sink: Sink

    def described(self) -> str:
        return f"{self.path} {self.site} [{self.sink}]"


class Facts(BaseModel):
    """What one source found: its files, which of them hold personal data, and its edges."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    language: Language
    precision: Precision
    files: tuple[RepoPath, ...]
    holders: tuple[RepoPath, ...]
    narrowed: tuple[RepoPath, ...]       # the holders layer B read: their edges are what flows
    edges: tuple[Found, ...]
    #: Where the source's own declarations and the tree disagree (a type not classed, a network
    #: file not listed, a hand reading gone stale), each a sentence. Empty means they agree.
    problems: tuple[str, ...] = ()
    #: Each write through a shared method the source could not judge (`SharedWrites`): a type variable
    #: no binding was read for, or a shared method reached in a form it does not read. Each a sentence.
    unresolved: tuple[str, ...] = ()


class Breach(BaseModel):
    """An edge outside the pipe with no detour: what leaves, and the PR that ends it."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    path: RepoPath
    site: str
    sink: Sink
    what: str = Field(min_length=1)
    ends: str = Field(min_length=1)

    @property
    def key(self) -> EdgeKey:
        return EdgeKey(path=self.path, site=self.site, sink=self.sink)

    @property
    def language(self) -> Language | None:
        return Language.of(self.path)

    def covers(self, key: EdgeKey) -> bool:
        """Whether this breach names `key`: its function, or the class it is a method of (a class
        covers its methods, as an `Edge`'s site does)."""
        return key.path == self.path and key.sink is self.sink and (
            key.site == self.site or key.site.startswith(self.site + "."))


class NotYetPiped(BaseModel):
    """`tools/ci/quality/not_yet_piped.json`: the breaches, sorted by file, function and sink."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    breaches: tuple[Breach, ...]

    @classmethod
    def load(cls, path: pathlib.Path = NOT_YET_PIPED) -> NotYetPiped:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def render(self) -> str:
        ordered = sorted(self.breaches, key=lambda b: (b.path, b.site, b.sink))
        return json.dumps(NotYetPiped(breaches=tuple(ordered)).model_dump(mode="json"), indent=1) + "\n"


class Personal(BaseModel):
    """The personal set as the node wrote it: each model's module and name."""
    model_config = ConfigDict(frozen=True, extra="ignore")

    class Model(BaseModel):
        model_config = ConfigDict(frozen=True, extra="ignore")
        name: str
        module: str
        personal: tuple[str, ...]
        kept: tuple[str, ...]

    models: tuple[Model, ...]

    @classmethod
    @functools.cache
    def load(cls) -> Personal:
        return cls.model_validate_json(PERSONAL.read_text(encoding="utf-8"))

    @functools.cached_property
    def by_module(self) -> Mapping[str, frozenset[str]]:
        """The personal models' names, by the dotted module that defines them."""
        out: dict[str, set[str]] = {}
        for model in self.models:
            out.setdefault(model.module, set()).add(model.name)
        return {module: frozenset(names) for module, names in out.items()}


class Sites:
    """Where a line of a module is: the innermost function or class around it, dotted
    (`Class.method`, `outer.inner`), or `MODULE`."""

    def __init__(self, tree: ast.Module) -> None:
        self._spans: list[tuple[int, int, str]] = []
        self._walk(tree, "")

    def _walk(self, node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.ClassDef(name=name):
                    dotted = prefix + name
                    self._spans.append((child.lineno, child.end_lineno or child.lineno, dotted))
                    self._walk(child, dotted + ".")
                case _:
                    self._walk(child, prefix)

    def of(self, line: int) -> str:
        inside = [span for span in self._spans if span[0] <= line <= span[1]]
        return max(inside, key=lambda span: span[0])[2] if inside else MODULE


class Seams:
    """The one sink discovery (`tools/casa/sink_discovery.py`), the egress map's too, reused, never
    copied: its `network_calls` and its logger discovery. It was the homeserver's outbound and log
    redaction seam tests until that server was deleted (minimum E26)."""

    @staticmethod
    def outbound() -> SimpleNamespace:
        return sink_discovery()

    @staticmethod
    def redaction() -> SimpleNamespace:
        return sink_discovery()


class LibraryWrites:
    """The writing methods of the library's repository (`SQLAlchemyAsyncRepository`), read from its class: each
    coroutine method of its own whose name holds one of `WORDS`: `add_many`, `upsert`, `delete_where` and the
    rest. The node's owner-only scan derives the same set by the same rule (`tests/owner_only_scan.py`,
    `LIBRARY_WRITES`); the node imports nothing from here, so `tools/ci/tests/test_pii_pipe.py` holds the two
    rules equal."""
    WORDS = frozenset({"add", "update", "upsert", "delete"})

    @classmethod
    def names(cls) -> frozenset[str]:
        return frozenset(name for name, _ in inspect.getmembers(SQLAlchemyAsyncRepository, inspect.iscoroutinefunction)
                         if not name.startswith("_") and set(name.split("_")) & cls.WORDS)


class PythonSinks:
    """Every sink call in one Python module, by `Sink` (plan §4.2, the Python column)."""
    #: A node's typed log line: `<Event>(...).emit(log)`.
    EMIT = "emit"
    PRINTS = frozenset({"print"})
    STREAMS = frozenset({"stdout", "stderr"})
    WRITE = "write"
    #: A Starlette or FastAPI response a function returns.
    RESPONSES = frozenset({"Response", "JSONResponse", "StreamingResponse", "HTMLResponse", "PlainTextResponse",
                           "FileResponse", "RedirectResponse"})
    #: A session write: a row added, merged or deleted, or a statement that inserts, updates or deletes.
    SESSION_WRITES = frozenset({"add", "add_all", "merge", "insert", "update", "delete", "bulk_save_objects"})
    #: The library repository's writing methods, and the words that name one (`LibraryWrites`).
    WRITE_WORDS = LibraryWrites.WORDS
    LIBRARY_WRITES = LibraryWrites.names()
    #: Every write a repository module makes, by the name it is called by: the session's and the library's.
    WRITES = SESSION_WRITES | LIBRARY_WRITES
    #: Where the node's repositories write, by the table base their module imports.
    NODE_REPOSITORIES = "node/repositories/"
    TABLE_SINKS: ClassVar[Mapping[str, Sink]] = {"MirrorTable": Sink.FILE, "DirectoryTable": Sink.POSTGRES,
                                                  "SpoolTable": Sink.DISK}
    #: The node's models: a module to each database, and one of what every table shares.
    NODE_MODELS = REPO / "prototypes" / "node" / "node" / "models"
    #: Where a repository module's session writes go, one sink for each table base (`TABLE_SINKS`).
    TABLE_SINK_SET = frozenset(TABLE_SINKS.values())
    #: A file opened to write, and the calls that write a file or open a database on disk.
    WRITE_MODES = frozenset("wax+")
    DISK_METHODS = frozenset({"write_text", "write_bytes"})
    DISK_MODULES = frozenset({"tempfile"})
    SQLITE = ("sqlite3", "connect")
    #: SQLite's name for a database held in memory, which touches no disk.
    IN_MEMORY = ":memory:"
    OPEN = "open"
    #: The bucket's writes (`objects.ObjectStore`), in a module that names the store.
    BUCKET_STORE = "ObjectStore"
    BUCKET_WRITES = frozenset({"put", "put_if"})

    def __init__(self, deployable: Deployable, path: pathlib.Path) -> None:
        self.deployable, self.path = deployable, path
        self.text = path.read_text(encoding="utf-8")
        self.tree = ast.parse(self.text)
        self.sites = Sites(self.tree)
        self.module = path.relative_to(deployable.root).as_posix() if path.is_relative_to(deployable.root) \
            else path.name

    def found(self) -> list[tuple[Sink, int]]:
        return sorted({*self._network(), *self._subprocess(), *self._log(), *self._response(), *self._tables(),
                       *self._disk(), *self._bucket()})

    def _network(self) -> Iterator[tuple[Sink, int]]:
        for _, line in (*Seams.outbound().network_calls(self.path), *InjectedHttps.calls(self.path),
                        *InjectedHttpx.calls(self.path), *transport_imports(self.path), *_uses_safe_http(self.path)):
            yield Sink.NETWORK, max(line, 1)

    def _subprocess(self) -> Iterator[tuple[Sink, int]]:
        for _, line in subprocess_calls(self.path, _module_constants(self.path)):
            yield Sink.SUBPROCESS, line

    def _log(self) -> Iterator[tuple[Sink, int]]:
        seam = Seams.redaction()
        loggers = seam.logger_names(self.tree)
        # A connector's `emit` is the base's own method (`Connector.emit`), whose `print` is the
        # sink, read where it is, with the line it is handed: a call of it is no sink of its own.
        emits = self.deployable is not Deployable.CONNECTORS
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Attribute(attr=self.EMIT)) if emits:
                    yield Sink.LOG, node.lineno
                case ast.Call(func=ast.Name(id=name)) if name in self.PRINTS:
                    yield Sink.LOG, node.lineno
                case ast.Call(func=ast.Attribute(attr=self.WRITE, value=ast.Attribute(attr=stream))) \
                        if stream in self.STREAMS:
                    yield Sink.LOG, node.lineno
                case ast.Call() if seam.is_log_call(node, loggers):
                    yield Sink.LOG, node.lineno

    def _response(self) -> Iterator[tuple[Sink, int]]:
        for node in ast.walk(self.tree):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef() if self._answers(node):
                    for inner in ast.walk(node):
                        match inner:
                            case ast.Return(value=value) if value is not None:
                                yield Sink.RESPONSE, inner.lineno

    def _answers(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """A route handler (decorated with a route verb), or a function that returns a response."""
        for decorator in function.decorator_list:
            match decorator:
                case ast.Call(func=ast.Attribute(attr=verb)) if verb in ROUTE_VERBS:
                    return True
        named = {n.id for n in ast.walk(function.returns) if isinstance(n, ast.Name)} \
            if function.returns is not None else set()
        return bool(named & self.RESPONSES)

    @functools.cached_property
    def _imported(self) -> frozenset[str]:
        names: set[str] = set()
        for node in ast.walk(self.tree):
            match node:
                case ast.ImportFrom(module=module, names=aliases):
                    names.update(a.name for a in aliases)
                    names.update({module} if module is not None else set())
                case ast.Import(names=aliases):
                    names.update(a.name for a in aliases)
        return frozenset(names)

    @property
    def table_sink(self) -> Sink | None:
        """Where this module's session writes go: the node's repositories by the tables they
        import. None for a module that is not one of them, or imports no table."""
        if not self.module.startswith(self.NODE_REPOSITORIES):
            return None
        bases = NodeTables.bases()
        sinks = {self.TABLE_SINKS[bases[name]] for name in self._imported if name in bases}
        return min(sinks) if sinks else None

    @staticmethod
    def called(call: ast.Call) -> str | None:
        """The name `call` calls by: a method's or a function's (`add` in `self.add(row)` and in
        `add(row)`); None for a call of anything else (a subscript, a call's answer)."""
        match call.func:
            case ast.Attribute(attr=name) | ast.Name(id=name):
                return name
        return None

    @classmethod
    def writes(cls, call: ast.Call) -> bool:
        """Whether `call` is a session write as this check reads one: a call by a name in `WRITES`, on
        anything (`self.add(row)`, `self.session.delete(old)`, `update(table)`)."""
        return cls.called(call) in cls.WRITES

    def _tables(self) -> Iterator[tuple[Sink, int]]:
        sink = self.table_sink
        if sink is None:
            return
        for node in ast.walk(self.tree):
            match node:
                case ast.Call() if self.writes(node):
                    yield sink, node.lineno

    def _disk(self) -> Iterator[tuple[Sink, int]]:
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Name(id=self.OPEN)) if self._writes_file(node):
                    yield Sink.DISK, node.lineno
                case ast.Call(func=ast.Attribute(attr=name)) if name in self.DISK_METHODS:
                    yield Sink.DISK, node.lineno
                case ast.Call(func=ast.Attribute(value=ast.Name(id=owner), attr=name), args=args) \
                        if owner in self.DISK_MODULES or ((owner, name) == self.SQLITE and not self._in_memory(args)):
                    yield Sink.DISK, node.lineno

    def _in_memory(self, args: Sequence[ast.expr]) -> bool:
        return bool(args) and isinstance(args[0], ast.Constant) and args[0].value == self.IN_MEMORY

    def _writes_file(self, call: ast.Call) -> bool:
        modes = [*call.args[1:2], *(k.value for k in call.keywords if k.arg == "mode")]
        return any(isinstance(m, ast.Constant) and isinstance(m.value, str) and set(m.value) & self.WRITE_MODES
                   for m in modes)

    def _bucket(self) -> Iterator[tuple[Sink, int]]:
        if self.BUCKET_STORE not in self._imported and self.BUCKET_STORE not in self.text:
            return
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Attribute(attr=name)) if name in self.BUCKET_WRITES:
                    yield Sink.BUCKET, node.lineno


class NodeTables:
    """Each table of the node's models (`PythonSinks.NODE_MODELS`, every module of it), by the base it is
    declared on, read by AST."""

    @staticmethod
    @functools.cache
    def bases() -> Mapping[str, str]:
        declared = {node.name: [b.id for b in node.bases if isinstance(b, ast.Name)]
                    for module in sorted(PythonSinks.NODE_MODELS.glob("*.py"))
                    for node in ast.parse(module.read_text(encoding="utf-8")).body if isinstance(node, ast.ClassDef)}
        out: dict[str, str] = {}
        for name in declared:
            seen, todo = set(), [name]
            while todo:
                current = todo.pop()
                if current in PythonSinks.TABLE_SINKS and name not in PythonSinks.TABLE_SINKS:
                    out[name] = current
                seen.add(current)
                todo.extend(b for b in declared.get(current, []) if b not in seen)
        return out


class Holders:
    """Which Python files hold personal data, per deployable.

    The node's and the fleet's: a module that defines a personal model, or imports one from the
    module that defines it, or names one through that module (`types.Message`).

    The minimum server's: every module that imports a personal model of the node, or names one.
    (The old server's, by declaration, R5, left with it at minimum E26.)

    The connectors', by declaration: every module of one, but the ones `HOLDS_NOTHING` names.
    A connector's job is reading the owner's data from a provider, and its batches are untyped
    dictionaries until the connectors' shape chapter types them; a module that names none of
    the connectors' personal types (`ConnectorIndex`) and reads only our own source or our own
    declarations holds nothing, and says why there."""

    @classmethod
    def holds(cls, deployable: Deployable, path: pathlib.Path) -> bool:
        if deployable is Deployable.CONNECTORS:
            return RepoPath(path.relative_to(REPO).as_posix()) not in HOLDS_NOTHING
        tree = ast.parse(path.read_text(encoding="utf-8"))
        personal = Personal.load().by_module
        dotted = path.relative_to(deployable.root).with_suffix("").as_posix().replace("/", ".")
        if deployable is Deployable.NODE and dotted in personal:
            return True
        modules: dict[str, str] = {}
        for node in ast.walk(tree):
            match node:
                case ast.ImportFrom(module=module, names=aliases) if module is not None:
                    if any(a.name in personal.get(module, frozenset()) for a in aliases):
                        return True
                    modules.update({a.asname or a.name: module + "." + a.name for a in aliases})
                case ast.Import(names=aliases):
                    modules.update({a.asname or a.name: a.name for a in aliases})
                case ast.Attribute(value=ast.Name(id=owner), attr=name) if name in personal.get(
                        modules.get(owner, ""), frozenset()):
                    return True
        return False


class Kind(StrEnum):
    """What a declared type says about a value (plan §3.3, §5.3)."""
    PERSONAL = "personal"    # a personal model, a container of one, a supertype of one, or no type at all
    KEPT = "kept"            # it cannot carry a person's words: an id or closed member of ours, a bool, an int
    OTHER = "other"          # anything else: personal exactly when what it was made from is


class Value(BaseModel):
    """What the flow knows of one value: whether it is personal, and the class it is, when known."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    personal: bool
    of: str | None = None    # the class's dotted name: `node.models.mirror.MessageRow`

    @classmethod
    def plain(cls, of: str | None = None) -> Value:
        return cls(personal=False, of=of)


class TypeIndex(ABC):
    """One deployable's own classes and functions, read by AST from its modules (never imported):
    what a name resolves to, what a function says it returns, and what a type says (`Kind`). The
    reading is written once, here; an index declares only what differs (plan §17, step 3): its
    modules (`_modules`), its personal models (`_models`), what is kept there besides the closed
    members (`_declared_kept`), and how it reads what an annotation does not say, by the class
    attributes below. `Flow` reads any index the same way."""
    #: A subclass of one of these is a closed member or an id of ours.
    KEPT_BASES: ClassVar[frozenset[str]]
    KEPT_BUILTINS = frozenset({"int", "bool"})
    #: An annotation that says nothing of what it holds: a personal value may be in it.
    UNTYPED: ClassVar[frozenset[str]]
    #: Foreign text, personal as a PARAMETER, where any caller's words may arrive; what a function
    #: returns is what its inputs make it. Empty where the shape rules type every layer.
    FOREIGN_TEXT: ClassVar[frozenset[str]] = frozenset()
    #: Whether a value whose annotation says nothing (none at all, or a container that names no
    #: element type) may hold a personal value.
    UNSAID_IS_PERSONAL: ClassVar[bool] = False
    #: Whether an instance is personal in its methods when its class keeps a personal value in an
    #: attribute, so a method that returns one with no argument is still seen.
    INSTANCE_HOLDS: ClassVar[bool] = False
    #: Whether every exception caught may carry personal data (else only a foreign one caught over
    #: a personal value, plan §3.3).
    CAUGHT_IS_PERSONAL: ClassVar[bool] = False
    #: Whether an import inside a function binds its name for the whole module (an over-reading:
    #: the connectors import their providers' libraries lazily, where they are used).
    LOCAL_IMPORTS: ClassVar[bool] = False
    #: What an annotation is looked through to the type it holds.
    WRAPPERS = frozenset({"tuple", "list", "set", "frozenset", "dict", "type", "typing.Annotated",
                          "typing.ClassVar", "typing.Optional", "collections.abc.Sequence",
                          "collections.abc.Mapping", "collections.abc.Iterator", "collections.abc.Iterable",
                          "collections.abc.Awaitable", "collections.abc.AsyncIterator", "sqlalchemy.orm.Mapped",
                          "node.domains.types.Ordered"})
    #: The first parameter of a method: its instance or its class.
    SELVES = frozenset({"self", "cls"})
    CLASS_VAR = "typing.ClassVar"

    @final
    @classmethod
    @functools.cache
    def get(cls) -> Self:
        """The index, read once per process."""
        return cls()

    def __init__(self) -> None:
        self.trees: dict[str, ast.Module] = {}
        self.classes: dict[str, ast.ClassDef] = {}
        self.functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        for dotted, path in self._modules():
            self.add(dotted, ast.parse(path.read_text(encoding="utf-8")))
        self.models: dict[str, Personal.Model | None] = dict(self._models())

    @abstractmethod
    def _modules(self) -> Iterator[tuple[str, pathlib.Path]]:
        """Each module of the deployable, by the dotted name its imports use, and its file."""

    @abstractmethod
    def _models(self) -> Mapping[str, Personal.Model | None]:
        """The personal models by dotted name, each with its personal and kept fields when they
        are known (None: every field is personal)."""

    @abstractmethod
    def _declared_kept(self, closed: frozenset[str]) -> frozenset[str]:
        """What is kept besides the closed members and ids (`closed`), declared by the index."""

    @final
    def add(self, dotted: str, tree: ast.Module) -> None:
        """One module: its tree, its classes and their methods, and its functions."""
        self.trees[dotted] = tree
        for node in tree.body:
            match node:
                case ast.ClassDef(name=name, body=body):
                    self.classes[dotted + "." + name] = node
                    self.functions.update({dotted + "." + name + "." + f.name: f for f in body
                                           if isinstance(f, ast.FunctionDef | ast.AsyncFunctionDef)})
                case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                    self.functions[dotted + "." + name] = node

    @functools.cache
    def names(self, module: str) -> Mapping[str, str]:
        """What each name a module binds at its top resolves to: its own classes and functions,
        and what it imports, as dotted names (and what its functions import, for an index whose
        modules import lazily, `LOCAL_IMPORTS`)."""
        out: dict[str, str] = {}
        tree = self.trees[module]
        local = [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)] if self.LOCAL_IMPORTS else []
        for node in (*local, *tree.body):
            match node:
                case ast.ImportFrom(module=source, names=aliases) if source is not None:
                    out.update({a.asname or a.name: source + "." + a.name for a in aliases})
                case ast.Import(names=aliases):
                    out.update({a.asname or a.name: a.name for a in aliases})
                case ast.ClassDef(name=name) | ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                    out[name] = module + "." + name
                case ast.Assign(targets=[ast.Name(id=name)]):
                    out[name] = module + "." + name
        return out

    def resolve(self, module: str, expr: ast.expr) -> str | None:
        """The dotted name an expression names in `module`: a name, or a module's attribute."""
        match expr:
            case ast.Name(id=name):
                return self.origin(self.names(module).get(name, name))
            case ast.Attribute(value=value, attr=attr):
                owner = self.resolve(module, value)
                return None if owner is None else owner + "." + attr
        return None

    @final
    def origin(self, dotted: str) -> str:
        """Where a name is defined, through the modules of the index that import it and are
        imported in turn: `connector.IngestEvent`, which `connector` imports from
        `connector_events`, is `connector_events.IngestEvent`."""
        seen: set[str] = set()
        while dotted not in seen:
            seen.add(dotted)
            owner, _, last = dotted.rpartition(".")
            target = self.names(owner).get(last) if owner in self.trees else None
            if target is None or target == dotted:
                break
            dotted = target
        return dotted

    @final
    def subclasses(self, bases: frozenset[str]) -> frozenset[str]:
        """`bases` and every class of the index that descends from one, transitively."""
        found = set(bases)
        changed = True
        while changed:
            changed = False
            for dotted, node in self.classes.items():
                module = dotted.rsplit(".", 1)[0]
                if dotted not in found and any(self.resolve(module, b) in found for b in node.bases):
                    found.add(dotted)
                    changed = True
        return frozenset(found)

    @functools.cached_property
    def kept(self) -> frozenset[str]:
        """Every dotted name whose values are kept: the kept bases' subclasses, transitively, and
        what the index declares kept."""
        closed = self.subclasses(self.KEPT_BASES)
        return frozenset(closed | self._declared_kept(closed) | self.KEPT_BUILTINS)

    @functools.cached_property
    def supertypes(self) -> frozenset[str]:
        """Every base of a personal model, transitively: a value declared as one may be one."""
        out: set[str] = set()
        todo = [m for m in self.models if m in self.classes]
        while todo:
            dotted_class = todo.pop()
            node, module = self.classes[dotted_class], self.module_of(dotted_class)
            for base in node.bases:
                dotted = self.resolve(module, base)
                if dotted is not None and dotted not in out:
                    out.add(dotted)
                    todo.extend([dotted] if dotted in self.classes else [])
        return frozenset(out - self.KEPT_BASES)

    def kind(self, module: str, annotation: ast.expr | None, *, parameter: bool = False,
             bound: Mapping[str, str] = UNBOUND) -> tuple[Kind, str | None]:
        """What an annotation in `module` says, and the one class it names, when it names one. A
        `parameter`'s foreign text is personal (`FOREIGN_TEXT`). A type variable `bound` names is read
        as the class it is bound to (`SharedWrites`); one it does not name is read as before, a name
        that is no model and no class of the index."""
        if annotation is None:
            return (Kind.PERSONAL if self.UNSAID_IS_PERSONAL else Kind.OTHER), None
        every = [bound.get(n, n) for n in self._named(module, annotation)]
        named = [n for n in every if n not in self.WRAPPERS]
        if any(n in self.models for n in named):
            return Kind.PERSONAL, next(n for n in named if n in self.models)
        text = self.FOREIGN_TEXT if parameter else frozenset()
        if any(n in self.supertypes or n in self.UNTYPED or n in text for n in named):
            return Kind.PERSONAL, None
        if self.UNSAID_IS_PERSONAL and every and not named:
            return Kind.PERSONAL, None          # a container that names no element type
        if named and all(n in self.kept for n in named):
            return Kind.KEPT, None
        classes = [n for n in named if n in self.classes]
        return Kind.OTHER, classes[0] if len(classes) == 1 else None

    def _named(self, module: str, expr: ast.expr) -> Iterator[str]:
        """The types an annotation names, looked through containers and unions; an `Annotated`'s
        metadata and a `None` name nothing."""
        match expr:
            case ast.Name() | ast.Attribute():
                dotted = self.resolve(module, expr)
                yield from [] if dotted is None else [dotted]
            case ast.Subscript(value=outer, slice=inner):
                yield from self._named(module, outer)
                parts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
                annotated = self.resolve(module, outer) == "typing.Annotated"
                for part in parts[:1] if annotated else parts:
                    yield from self._named(module, part)
            case ast.BinOp(left=left, right=right):
                yield from self._named(module, left)
                yield from self._named(module, right)
            case ast.Tuple(elts=parts) | ast.List(elts=parts):
                for part in parts:
                    yield from self._named(module, part)
            case ast.Constant(value=str() as written):
                # A forward reference (`conn: "Ms365Connector"`) names what its text names.
                try:
                    yield from self._named(module, ast.parse(written, mode="eval").body)
                except SyntaxError:
                    return

    def module_of(self, dotted: str) -> str:
        """The module that defines a class, a function or a method of the index."""
        return next(m for m in sorted(self.trees, key=len, reverse=True) if dotted.startswith(m + "."))

    @final
    def fields_of(self, of: str) -> Iterator[tuple[str, str, ast.expr]]:
        """Every field class `of` declares, its own first and then its bases', each as (the
        module it is declared in, its name, its annotation)."""
        todo = [of]
        while todo:
            dotted = todo.pop(0)
            node = self.classes.get(dotted)
            if node is None:
                continue
            module = self.module_of(dotted)
            for item in node.body:
                match item:
                    case ast.AnnAssign(target=ast.Name(id=field), annotation=annotation):
                        yield module, field, annotation
            todo.extend(b for b in (self.resolve(module, base) for base in node.bases) if b is not None)

    def declared(self, of: str, name: str) -> str | None:
        """The one class a field of class `of` is declared as, looked up its bases; None when it
        names none, or more than one."""
        return next((self.kind(module, annotation)[1] for module, field, annotation in self.fields_of(of)
                     if field == name), None)

    def field(self, of: str, name: str) -> bool | None:
        """Whether a field of a personal model is personal (True) or kept (False); None when the
        model has no such field (a method or a property), or is no personal model. A model whose
        fields are not known (a provider's class) has every field personal."""
        if of not in self.models:
            return None
        model = self.models[of]
        if model is None:
            return True
        return True if name in model.personal else False if name in model.kept else None


class NodeIndex(TypeIndex):
    """The node's own classes and functions (`Deployable.NODE`). Its personal models are the
    node's, from `personal-v1.json`, with their personal and kept fields; the shape rules type
    every layer, so an annotation that says nothing is read as saying nothing (`Kind.OTHER`)."""
    NODE_TYPES = "node.domains.types"
    KEPT_BASES = frozenset({"enum.StrEnum", "enum.IntEnum", "node.domains.ids.EntityId"})
    #: The node's ids not yet of a kind that it makes at random: its aliases of this constraint.
    RANDOM = "HEX32_CONSTRAINT"
    UNTYPED = frozenset({"typing.Any", "object", "pydantic.JsonValue", NODE_TYPES + ".JsonObject"})

    def _modules(self) -> Iterator[tuple[str, pathlib.Path]]:
        root = Deployable.NODE.root
        for path in Population.sources(Deployable.NODE):
            yield path.relative_to(root).with_suffix("").as_posix().replace("/", "."), path

    def _models(self) -> Mapping[str, Personal.Model | None]:
        # A personal model all of whose fields are kept (`Nothing`, `RequestCounts`) carries nothing a
        # person wrote: the field rule, applied to the whole model.
        return {m.module + "." + m.name: m for m in Personal.load().models if m.personal}

    def _declared_kept(self, closed: frozenset[str]) -> frozenset[str]:
        """The random ids `types.py` declares."""
        out: set[str] = set()
        for node in self.trees[self.NODE_TYPES].body:
            match node:
                case ast.Assign(targets=[ast.Name(id=name)], value=ast.Subscript(slice=ast.Tuple(elts=parts))) \
                        if any(isinstance(p, ast.Name) and p.id == self.RANDOM for p in parts):
                    out.add(self.NODE_TYPES + "." + name)
        return frozenset(out)


class ServerIndex(NodeIndex):
    """The minimum server's classes and functions (`Deployable.SERVER`), beside the node's: the
    server is written over the node's types and imports them, so its index is the node's with its
    own modules added, and it reads them as the node's are read (the shape rules type every layer)."""

    def _modules(self) -> Iterator[tuple[str, pathlib.Path]]:
        yield from super()._modules()
        root = Deployable.SERVER.root
        for path in Population.sources(Deployable.SERVER):
            yield path.relative_to(root).with_suffix("").as_posix().replace("/", "."), path


#: The connector modules layer B reads (plan §17, step 3), each with the PR that put its lines on
#: the event family and its disk writes on the state writer. A connector module not here keeps its
#: layer-A edges, so the list can only shrink. Exact: each is a connector module of the manifest.
TYPED_CONNECTORS: Mapping[RepoPath, str] = {
    RepoPath("prototypes/connectors/_shared/connector.py"): "§17 PR 1",
    RepoPath("prototypes/connectors/_shared/ingest_delivery.py"): "§17 PR 1",
    RepoPath("prototypes/connectors/ms365/ms365_connector.py"): "§17 PR 2",
    RepoPath("prototypes/connectors/telegram/telegram_connector.py"): "§17 PR 3",
    RepoPath("prototypes/connectors/slack/slack_connector.py"): "docs/plans/all-connectors.md, lane S (S1)",
}
#: Connector modules that hold no personal data, each with why: they leave the holders, the way a
#: node module that names no personal type is no holder. Exact: each is a connector module that
#: names none of the connectors' personal types (`ConnectorIndex`).
HOLDS_NOTHING: Mapping[RepoPath, str] = {
    RepoPath("prototypes/connectors/_shared/read_only_guard.py"): (
        "the read-only guard and its source scan: it reads our connectors' source by AST and the "
        "installed library's class, closes a client before any read, and logs counts (`GuardClosed`); "
        "nothing it handles is the owner's"),
    RepoPath("prototypes/connectors/_shared/capabilities.py"): (
        "our capability manifests (`connectors/capabilities/*.json`): what each connector declares it "
        "can do, and the matrix rendered from them; none of it is the owner's"),
}


class ConnectorIndex(TypeIndex):
    """The shipped Python connectors (`Deployable.CONNECTORS`), whose modules import each other by
    bare name (`from connector import Connector`, `_shared` on the path).

    THEIR PERSONAL TYPES (plan §17, step 2), declared, as the node's are in `personal.py`: the
    batch a connector delivers (`connector_events.IngestEvent`, `IngestBatch`), and each provider's
    client as a connector's `ReadOnlyGuard` names it (`client = "telethon.TelegramClient"`), read
    from the source, so what a client answers is the owner's. Their fields are not known, so every
    field is personal.

    WHAT IS KEPT: the closed members (a `StrEnum`); the owner's own sign-in identity
    (`AccountKey`, not personal by the Postgres plan's ruling, §3.5); and every record of the
    line family (`connector_events.Record`) whose fields are all kept — a record with any other
    field is not kept, and is a problem (`problems`), so the family cannot grow a field of text.

    WHAT AN ANNOTATION DOES NOT SAY. The connectors are not yet shaped (`tools/ci/quality/not_yet_shaped.json`),
    so their layers are not typed and nothing an annotation leaves open is assumed clean: a
    parameter of text (`str`, `bytes`), one with no annotation, and a container that names no
    element type are personal; an instance whose class keeps a personal value is personal in its
    methods; and every exception caught may carry a provider's words."""
    EVENTS = "connector_events"
    RECORD = EVENTS + ".Record"
    #: The only text a record may hold, each kept by a ruling: the owner's own sign-in identity
    #: (§3.5), a one-time code the provider issues for the owner to type (a credential of the
    #: owner's own sign-in, as PC1 keeps `Credential` out of the personal set), and the class name
    #: of an exception a tick failed on (`ErrorType`, refused unless an identifier; the message is
    #: never read), so an unclassified failure can be named from the log (2026-11-20).
    #:
    #: `garmin_connector.KeyName`, 2026-11-25, approved by the owner after being told exactly this: the
    #: look ahead's line (`garmin_connector.AnswerKeys`) writes the names of the top-level fields of two
    #: of Garmin's answers (the newest activity, one daily summary), once a start, to the connector's log
    #: on his Mac, which is where it stays; nothing is stored. A name is written only when it is a plain
    #: identifier (ASCII letters, digits, underscore, not starting with a digit, at most 80); a key that
    #: does not fit, an address or a sentence among them, is counted as unlisted and never written. It is
    #: never a value, never a nested value or a nested key, and never a key that is a person's text: only
    #: the top level of two answers whose keys are Garmin's schema is read, and the shape refuses any key
    #: that is not one word of letters, digits and underscores (a single such word is not told apart by
    #: its shape alone, which is why nothing but those two answers is read).
    DECLARED: Mapping[str, str] = {
        EVENTS + ".AccountKey": "the owner's own sign-in identity, not personal by the Postgres plan's ruling",
        EVENTS + ".DeviceCode": "a one-time sign-in code the provider issues for the owner to type",
        EVENTS + ".LoginUrl": "the login token Telegram issues for the owner's phone to scan",
        EVENTS + ".ErrorType": "an exception's class name, an identifier in code, never its message",
        "garmin_connector.KeyName": "the name of a top-level field of a provider's answer, a plain identifier only "
                                    "(approved by the owner, 2026-11-25); never a value, never a nested value, "
                                    "never a key that is not a plain identifier, so never an address or a sentence",
    }
    #: Each provider's payload models, declared personal (plan §17, step 2): what a provider's
    #: library hands a connector of the owner's data. Their fields are not known: all personal.
    PAYLOADS: Mapping[str, str] = {
        "telethon.tl.custom.Message": "a Telegram message, as Telethon reads it",
    }
    GUARD = "ReadOnlyGuard"
    CLIENT = "client"
    KEPT_BASES = frozenset({"enum.StrEnum", "enum.IntEnum"})
    #: A record's field may also hold our clock's time (the plan's "datetime"): a float.
    RECORD_SCALARS = frozenset({"float"})
    UNTYPED = frozenset({"typing.Any", "object"})
    FOREIGN_TEXT = frozenset({"str", "bytes"})
    UNSAID_IS_PERSONAL = True
    INSTANCE_HOLDS = True
    CAUGHT_IS_PERSONAL = True
    LOCAL_IMPORTS = True
    #: The batch, declared personal: what a connector reads from a provider, in the clear.
    BATCH: Mapping[str, str] = {
        EVENTS + ".IngestEvent": "an event of the ingest wire contract as a connector builds it: the owner's "
                                 "messages, contacts and calendar, untyped until minimum E5 types them",
        EVENTS + ".IngestBatch": "one such event or a batch of them, as the delivery posts it",
    }

    def _modules(self) -> Iterator[tuple[str, pathlib.Path]]:
        for path in Population.sources(Deployable.CONNECTORS):
            yield path.stem, path

    def _models(self) -> Mapping[str, Personal.Model | None]:
        return {name: None for name in (*self.BATCH, *self.PAYLOADS, *self.clients())}

    def clients(self) -> frozenset[str]:
        """Each provider's client a connector's read-only guard names, read from the source."""
        out: set[str] = set()
        for node in self.classes.values():
            if any(isinstance(b, ast.Name) and b.id == self.GUARD for b in node.bases):
                for item in node.body:
                    match item:
                        case ast.Assign(targets=[ast.Name(id=self.CLIENT)], value=ast.Constant(value=str() as client)):
                            out.add(client)
        return frozenset(out)

    def _declared_kept(self, closed: frozenset[str]) -> frozenset[str]:
        """The declared text (`DECLARED`), and every record whose fields are all kept."""
        allowed = closed | self.KEPT_BUILTINS | self.RECORD_SCALARS | set(self.DECLARED)
        return frozenset(set(self.DECLARED) | {r for r in self.records() if not self.unkept_fields(r, allowed)})

    def records(self) -> frozenset[str]:
        """Every record of the line family: the subclasses of `Record`."""
        return self.subclasses(frozenset({self.RECORD})) - {self.RECORD}

    def unkept_fields(self, record: str, allowed: frozenset[str]) -> list[str]:
        """The fields of a record (its own and its bases') whose annotation is not kept; a
        class-level constant (`ClassVar`) is no field."""
        out: list[str] = []
        for module, name, annotation in self.fields_of(record):
            outer = annotation.value if isinstance(annotation, ast.Subscript) else annotation
            if self.resolve(module, outer) == self.CLASS_VAR:
                continue
            named = [n for n in self._named(module, annotation) if n not in self.WRAPPERS]
            if not named or any(n not in allowed for n in named):
                out.append(f"{record}.{name}: {ast.unparse(annotation)}")
        return out

    def problems(self) -> Iterator[str]:
        """Where the connectors' declarations and the tree disagree: a record with a field that is
        not kept; a typed or a holding-nothing module that is not a connector module of the
        manifest, or one that names a personal type."""
        allowed = self.kept | self.RECORD_SCALARS
        for record in sorted(self.records()):
            yield from (f"{field}: a record of the line family has a field that is not kept"
                        for field in self.unkept_fields(record, allowed))
        manifest = Manifest.load().paths
        population = {RepoPath(p.relative_to(REPO).as_posix()) for p in Population.sources(Deployable.CONNECTORS)}
        for path in sorted(TYPED_CONNECTORS):
            if path not in population or path not in manifest:
                yield f"{path}: in TYPED_CONNECTORS and not a connector module of the manifest"
        for path in sorted(HOLDS_NOTHING):
            if path not in population:
                yield f"{path}: in HOLDS_NOTHING and not a connector module"
            elif self.names_personal(path):
                yield f"{path}: in HOLDS_NOTHING and names a personal type, so it holds one"
            elif path in TYPED_CONNECTORS:
                yield f"{path}: in HOLDS_NOTHING and TYPED_CONNECTORS"

    def names_personal(self, path: RepoPath) -> bool:
        """Whether a connector module names one of the connectors' personal types."""
        module = (REPO / path).stem
        return any(self.resolve(module, n) in self.models for n in ast.walk(self.trees[module])
                   if isinstance(n, ast.Name | ast.Attribute))


class Flow:
    """Layer B for one module (plan §5.3): which of its sink calls a personal value reaches, by
    declared types, one function at a time. Personal at the start: a parameter of a personal type,
    and what a call returns when its callee says so. Personal by derivation: a personal field of a
    personal value, an element of a personal container, anything built from a personal value, a
    name assigned one, and an instance attribute any method assigns one. Not personal: a kept
    field, a sanitiser's output (`SANITIZERS`), and what a callee declares kept."""
    #: Functions whose output says nothing of their input's words: lengths and truth values, a
    #: type, the node's keyed hash, its redactor of a validation error, and its seal functions.
    SANITIZERS = frozenset({"len", "bool", "type", "isinstance", "issubclass", "hasattr", "id", "keyed_hash",
                            "what_did_not_fit"})
    SELF = "self"

    def __init__(self, index: TypeIndex, module: str, bound: Mapping[str, str] = UNBOUND) -> None:
        """`module` is a dotted module of the index: `node.store`, `connector`. `bound` reads
        each type variable it names as the class a repository binds it to (`SharedWrites.carries`):
        a declared type that names one is read as that class."""
        self.index, self.module, self.bound = index, module, bound
        self.tree = index.trees[module]
        self.sanitizers = self.SANITIZERS | RouteRule._seal_names()
        self.attributes: dict[str, set[str]] = {}
        # Twice: on the second pass, a method read before the one that assigns a personal value to an
        # attribute sees that attribute as personal.
        for _ in range(2):
            self._attributes(self.tree, None, {})

    # ── the values ────────────────────────────────────────────────────────────────────────────
    def value(self, expr: ast.expr | None, env: Mapping[str, Value], owner: str | None) -> Value:
        if expr is None:
            return Value.plain()
        match expr:
            case ast.Constant():
                return Value.plain()
            case ast.Compare():
                # A comparison is a truth value, as `bool` is: it says nothing of its operands' words.
                return Value.plain()
            case ast.Name(id=name):
                return env.get(name, Value.plain(self.index.resolve(self.module, expr)))
            case ast.Attribute(value=ast.Name(id=self.SELF), attr=attr) if owner is not None:
                return Value(personal=attr in self.attributes.get(owner, set()))
            case ast.Attribute(value=inner, attr=attr):
                return self._field(self.value(inner, env, owner), attr)
            case ast.Subscript(value=inner):
                return Value(personal=self.value(inner, env, owner).personal)
            case ast.Call():
                return self._call(expr, env, owner)
            case ast.Await(value=inner) | ast.Starred(value=inner) | ast.NamedExpr(value=inner):
                return self.value(inner, env, owner)
            case ast.ListComp() | ast.SetComp() | ast.GeneratorExp() | ast.DictComp():
                return Value(personal=self._comprehension(expr, env, owner))
            case ast.Lambda():
                return Value.plain()
        return Value(personal=any(self.value(part, env, owner).personal for part in ast.iter_child_nodes(expr)
                                  if isinstance(part, ast.expr)))

    def _field(self, of: Value, attr: str) -> Value:
        """A field of a value: personal when the value is and the field rule does not keep it, and
        of the class its annotation names, so the field rule applies again one level down."""
        if not of.personal:
            return Value.plain()
        if of.of is None:
            return Value(personal=True)
        rule = self.index.field(of.of, attr)
        if rule is None and any(field == attr and self.index.kind(module, annotation)[0] is Kind.KEPT
                                for module, field, annotation in self.index.fields_of(of.of)):
            # No personal model's field, and the class declares it a closed member or an id of ours
            # (a door's `Refused.refusal`): the field rule, read from the class's own annotation.
            return Value.plain()
        return Value(personal=rule is not False, of=self.index.declared(of.of, attr))

    def _call(self, call: ast.Call, env: Mapping[str, Value], owner: str | None) -> Value:
        inputs = [*call.args, *(k.value for k in call.keywords)]
        receiver = call.func.value if isinstance(call.func, ast.Attribute) else call.func
        # What is called counts as what it is called with: a method of a personal value, or a
        # callable made from one (`getattr(node, name)(req)`).
        fed = any(self.value(a, env, owner).personal for a in inputs) or self.value(receiver, env, owner).personal
        name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", None)
        if name in self.sanitizers:
            return Value.plain()
        kind, of = self._returns(call, env, owner)
        match kind:
            case Kind.PERSONAL:
                return Value(personal=True, of=of)
            case Kind.KEPT:
                return Value.plain()
        return Value(personal=fed, of=of)

    def _returns(self, call: ast.Call, env: Mapping[str, Value], owner: str | None) -> tuple[Kind, str | None]:
        """What the callee declares it returns: a class's constructor its class; a function or a
        method of ours its annotation, read from its own module; anything else nothing."""
        callee = self._callee(call.func, env, owner)
        if callee is None:
            return Kind.OTHER, None
        if callee in self.index.models:
            return Kind.PERSONAL, callee
        if callee in self.index.classes:
            return (Kind.KEPT, None) if callee in self.index.kept else (Kind.OTHER, callee)
        function = self.index.functions.get(callee)
        if function is None:
            return Kind.OTHER, None
        return self.index.kind(self.index.module_of(callee), function.returns, bound=self.bound)

    def _callee(self, func: ast.expr, env: Mapping[str, Value], owner: str | None) -> str | None:
        match func:
            case ast.Attribute(value=ast.Name(id=self.SELF), attr=attr) if owner is not None:
                return self.module + "." + owner + "." + attr
            case ast.Attribute(value=inner, attr=attr):
                of = self.value(inner, env, owner).of
                if of is not None and of + "." + attr in self.index.functions:
                    return of + "." + attr
                return self.index.resolve(self.module, func)
            case ast.Name():
                return self.index.resolve(self.module, func)
        return None

    def _comprehension(self, expr: ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp,
                       env: Mapping[str, Value], owner: str | None) -> bool:
        inner = dict(env)
        for generator in expr.generators:
            fed = self.value(generator.iter, inner, owner).personal
            inner.update({n.id: Value(personal=fed) for n in ast.walk(generator.target) if isinstance(n, ast.Name)})
        parts = (expr.key, expr.value) if isinstance(expr, ast.DictComp) else (expr.elt,)
        return any(self.value(part, inner, owner).personal for part in parts)

    # ── the statements ────────────────────────────────────────────────────────────────────────
    def env(self, function: ast.FunctionDef | ast.AsyncFunctionDef, outer: Mapping[str, Value],
            owner: str | None) -> dict[str, Value]:
        """What each name in `function` holds: its parameters by their annotations, then what its
        statements assign, twice over so a loop's second pass sees its first."""
        env = dict(outer)
        arguments = function.args
        for arg in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg):
            if arg is not None and arg.arg in self.index.SELVES and owner is not None:
                # The instance: personal where the index says an instance holds what its class keeps.
                env[arg.arg] = Value(personal=self._holds(owner))
            elif arg is not None:
                kind, of = self.index.kind(self.module, arg.annotation, parameter=True, bound=self.bound)
                held = of is not None and of.startswith(self.module + ".") and self._holds(of.removeprefix(self.module + "."))
                env[arg.arg] = Value(personal=kind is Kind.PERSONAL or held, of=of)
        for _ in range(2):
            self._statements(function.body, env, owner)
        return env

    def _statements(self, body: Sequence[ast.stmt], env: dict[str, Value], owner: str | None) -> None:
        for statement in body:
            match statement:
                case ast.Assign(targets=targets, value=value):
                    self._bind(targets, self.value(value, env, owner), env)
                case ast.AnnAssign(target=target, value=value) if value is not None:
                    self._bind([target], self.value(value, env, owner), env)
                case ast.AugAssign(target=target, value=value):
                    self._bind([target], Value(personal=self.value(value, env, owner).personal
                                               or self.value(target, env, owner).personal), env)
                case ast.For(target=target, iter=source) | ast.AsyncFor(target=target, iter=source):
                    self._bind([target], Value(personal=self.value(source, env, owner).personal), env)
                case ast.With(items=items) | ast.AsyncWith(items=items):
                    for item in items:
                        if item.optional_vars is not None:
                            self._bind([item.optional_vars], self.value(item.context_expr, env, owner), env)
                case ast.Try(body=tried, handlers=handlers) | ast.TryStar(body=tried, handlers=handlers):
                    fed = any(self.value(n, env, owner).personal for s in tried for n in ast.walk(s)
                              if isinstance(n, ast.Name))
                    env.update({h.name: Value(personal=self.index.CAUGHT_IS_PERSONAL or (fed and self._renders(h.type)))
                                for h in handlers if h.name is not None})
            for block in (getattr(statement, "body", None), getattr(statement, "orelse", None),
                          getattr(statement, "finalbody", None)):
                if isinstance(block, list) and block and isinstance(block[0], ast.stmt) \
                        and not isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                    self._statements(block, env, owner)
            for handler in getattr(statement, "handlers", []):
                self._statements(handler.body, env, owner)

    def _holds(self, owner: str) -> bool:
        """Whether an instance of `owner`, a class of this module, holds a personal value: where
        the index says an instance holds what its class keeps (`INSTANCE_HOLDS`), and a method of
        the class assigns one to an attribute. Its methods' answers are then the owner's too."""
        return self.index.INSTANCE_HOLDS and bool(self.attributes.get(owner))

    def _renders(self, caught: ast.expr | None) -> bool:
        """Whether an exception caught here may carry the input it was raised over (plan §3.3): a
        foreign one may (a validation error renders what it refused); one of the node's own
        carries only what the node put in it, which its annotations say."""
        named = [] if caught is None else [self.index.resolve(self.module, n) for n in
                                            (caught.elts if isinstance(caught, ast.Tuple) else [caught])]
        return not named or any(n not in self.index.classes for n in named)

    def _bind(self, targets: Sequence[ast.expr], value: Value, env: dict[str, Value]) -> None:
        for target in targets:
            match target:
                case ast.Name(id=name):
                    env[name] = value
                case ast.Tuple(elts=parts) | ast.List(elts=parts):
                    self._bind(parts, Value(personal=value.personal), env)
                case ast.Starred(value=inner):
                    self._bind([inner], Value(personal=value.personal), env)

    def _attributes(self, node: ast.AST, owner: str | None, outer: Mapping[str, Value]) -> None:
        """Every instance attribute a method of a class assigns a personal value, class-wide."""
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.ClassDef(name=name):
                    self._attributes(child, name if owner is None else owner + "." + name, {})
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    env = self.env(child, outer, owner)
                    for n in ast.walk(child):
                        match n:
                            case ast.Assign(targets=targets, value=value) | ast.AnnAssign(target=targets, value=value) \
                                    if owner is not None and value is not None:
                                fed = self.value(value, env, owner).personal
                                for target in targets if isinstance(targets, list) else [targets]:
                                    # `self.a, self.b = a, b`: each attribute unpacked from a
                                    # personal value is personal, as `_bind` reads a local.
                                    for part in ast.walk(target):
                                        match part:
                                            case ast.Attribute(value=ast.Name(id=self.SELF), attr=attr) if fed:
                                                self.attributes.setdefault(owner, set()).add(attr)

    # ── the edges ─────────────────────────────────────────────────────────────────────────────
    def carries(self, found: Found) -> bool:
        """Whether a personal value reaches the sink call `found` names (`reaches`)."""
        return self.reaches(found.site, found.line)

    def reaches(self, site: str, line: int) -> bool:
        """Whether a personal value reaches the sink call on `line` of the function `site` names: the
        outermost call on its line (a call inside it, `len(message.text)` in a log line, is what the
        sink is given, not the sink), or the value a return on its line answers with."""
        scope, env, owner = self._scope(site)
        on_line = [n for n in self._own(scope) if getattr(n, "lineno", None) == line]
        if any(isinstance(n, ast.Import | ast.ImportFrom) for n in on_line):
            # A transport taken up where it is imported (`transport_imports`: a provider's own
            # protocol, a session's client): what it sends is not followed from the import, so the
            # edge stays, as layer A found it.
            return True
        inner = {id(sub) for n in on_line if isinstance(n, ast.Call) for sub in ast.walk(n)
                 if sub is not n and isinstance(sub, ast.Call)}
        for node in on_line:
            if id(node) in inner:
                continue
            match node:
                case ast.Return(value=value) if self.value(value, env, owner).personal:
                    return True
                case ast.Call(func=func, args=args, keywords=keywords):
                    receiver = func.value if isinstance(func, ast.Attribute) else func
                    if any(self.value(e, env, owner).personal for e in (*args, *(k.value for k in keywords))) \
                            or self.value(receiver, env, owner).personal:
                        return True
                    if self._returns(node, env, owner)[0] is Kind.PERSONAL:
                        # The sink builds a personal value: a provider's client a connector reads
                        # through (`requests.Session()`), whose every answer is the owner's.
                        return True
        return False

    def _scope(self, site: str) -> tuple[ast.AST, dict[str, Value], str | None]:
        """The function or module a site names, with what its names hold, and its class."""
        node: ast.AST = self.tree
        env: dict[str, Value] = {}
        self._statements(self.tree.body, env, None)
        owner: str | None = None
        if site == MODULE:
            return node, env, owner
        for part in site.split("."):
            node = next(c for c in ast.iter_child_nodes(node) if isinstance(c, ast.ClassDef | ast.FunctionDef
                                                                            | ast.AsyncFunctionDef) and c.name == part)
            if isinstance(node, ast.ClassDef):
                owner = part if owner is None else owner + "." + part
            else:
                env = self.env(node, env, owner)
        return node, env, owner

    @staticmethod
    def _own(scope: ast.AST) -> Iterator[ast.AST]:
        """Every node of `scope` outside the functions and classes nested in it."""
        todo = list(ast.iter_child_nodes(scope))
        while todo:
            node = todo.pop()
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
                continue
            yield node
            todo.extend(ast.iter_child_nodes(node))


class NoMethodOrder(Exception):
    """A class whose bases of ours have no order Python could look a method up in (C3): such a tree does
    not import, and the shared reading will not guess one."""


class Callee(BaseModel):
    """What a call's function, or a name, in a repository module reaches: a function of ours, dotted (None
    for anything else), and the class whose hierarchy binds the type variables of the class it is a method
    of: the instance's, for a method reached through one (`self`, `super()`, a constructed repository);
    None for a function named directly."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    function: str | None
    binder: str | None


class SharedCall(BaseModel):
    """A call, in a concrete repository's own method, of a method it shares with other repositories
    (`SharedWrites`): its line, the shared method, and the class the call binds each type variable the
    shared method is written over to. A variable no binding was read for is `unbound`: such a call is
    reported (`SharedWrites.unresolved`), and never judged."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    line: int
    shared: str                               # `node.repositories.base.ExternalRepository.find_or_create`
    bound: tuple[tuple[str, str], ...]        # (type variable, the class bound to it), both dotted
    unbound: tuple[str, ...]


class SharedWrites:
    """THE WRITES A REPOSITORY MAKES THROUGH A METHOD IT SHARES, read from the source of an index's modules,
    never imported.

    A SHARED WRITING METHOD is a function of a repository module of the node's
    (`PythonSinks.NODE_REPOSITORIES`) that is written over a type variable (a method of a generic class,
    `Repository[M]` or `Keyed(Generic[KR])`; or a function whose own signature names one, as a helper
    declared `(repository: Repository[T], ...)` would) and that writes: a session write in its body
    (`PythonSinks.writes`), or a call by the name of another shared writing method, to a fixed point. Its
    own lines name no table, and layer B reads their rows as the type variable, which is no personal type.

    ITS WRITE IS ITS CALLER'S, as the library's `add` is the repository's that calls it. Each call of one
    in the own methods of a concrete repository (a class of a repository module that declares its
    `model_type`): `self.shared(...)`, `super().shared(...)`, `self._kept.shared(...)` (a repository the
    instance keeps, built by its constructor and assigned nothing else), `SomeRepository(...).shared(...)`,
    or `shared(self, ...)` by its name, is a sink call on its own line, sited in that method, into the
    module's table sink (`found`). It carries what its arguments carry, read there as any call is (layer
    B); or what the shared method writes with each type variable read as the class the call binds it to
    (`carries`). The binding is read from the class hierarchy: `CalendarAttendeeRepository(Repository[
    CalendarAttendee])` binds `Repository`'s `M`, for a method reached through an instance; and a
    parameter declared over a generic class of ours that is handed `self` (`repository: Repository[WR]`)
    binds its variables as the caller binds that class.

    IT ONLY ADDS. Every sink call found without it is still found, the shared method's own lines among
    them. A shared method no concrete repository calls is no write by anyone.

    UNRESOLVED, never guessed (`unresolved`): a call whose type variables the calling repository does not
    bind to one class of ours (an unsubscripted generic base, a binding that is not a name, two bindings
    that disagree); and a shared writing method named in a form this does not read: a bound method kept or
    passed, a call outside a concrete repository's own methods, or a call by a shared writing method's
    name on a receiver whose class it cannot read (`rows.shared(...)`, `self.held().shared(...)`), even
    where that receiver's method of the name is another: it fails loudly rather than miss a write.

    WHAT IT DOES NOT READ, as the check does not read the library's own methods there either: a shared
    method called on a repository from outside the repository modules. Like layer A, it reads the
    holders."""
    GENERIC = "typing.Generic"
    TYPE_VARIABLE = "typing.TypeVar"
    MODEL_TYPE = "model_type"
    SUPER = "super"
    STATIC = "staticmethod"
    CLASS = "classmethod"
    #: The repository modules, dotted: what `str.startswith` takes, one prefix for each folder of them.
    REPOSITORIES = (PythonSinks.NODE_REPOSITORIES.replace("/", "."),)

    def __init__(self, index: TypeIndex) -> None:
        """Over `index`'s modules as they are when it is first asked: add a module before asking."""
        self.index = index
        self._flows: dict[tuple[str, tuple[tuple[str, str], ...]], Flow] = {}

    @final
    @classmethod
    @functools.cache
    def get(cls) -> Self:
        """The reading of the node's index (`NodeIndex`), made once per process."""
        return cls(NodeIndex.get())

    # ── the type variables and what binds them ────────────────────────────────────────────────
    @functools.cached_property
    def type_variables(self) -> frozenset[str]:
        """Every type variable the index's modules declare at their top (`X = TypeVar(...)`), dotted."""
        out: set[str] = set()
        for module, tree in self.index.trees.items():
            for node in tree.body:
                match node:
                    case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=func)) \
                            if self.index.resolve(module, func) == self.TYPE_VARIABLE:
                        out.add(module + "." + name)
        return frozenset(out)

    def _variables(self, module: str, written: Sequence[ast.expr]) -> tuple[str, ...]:
        """The type variables `written` names in `module`, in the order they are written, each once."""
        named = sorted((n for expr in written for n in ast.walk(expr) if isinstance(n, ast.Name | ast.Attribute)),
                       key=attrgetter("lineno", "col_offset"))
        out: list[str] = []
        for node in named:
            dotted = self.index.resolve(module, node)
            if dotted is not None and dotted in self.type_variables and dotted not in out:
                out.append(dotted)
        return tuple(out)

    def _base(self, module: str, base: ast.expr) -> tuple[str | None, list[ast.expr] | None]:
        """A base or an annotation as written in `module`: the class it names, dotted, and its subscript's
        arguments (None for no subscript)."""
        match base:
            case ast.Subscript(value=named, slice=ast.Tuple(elts=arguments)):
                return self.index.resolve(module, named), list(arguments)
            case ast.Subscript(value=named, slice=argument):
                return self.index.resolve(module, named), [argument]
        return self.index.resolve(module, base), None

    def _argument(self, module: str, argument: ast.expr) -> str | None:
        """What a subscript's argument names, dotted: a class or a type variable; None for anything that is
        not a name (a string, a subscript), which the reading will not guess at."""
        match argument:
            case ast.Name() | ast.Attribute():
                return self.index.resolve(module, argument)
        return None

    @functools.cache
    def parameters(self, cls: str) -> tuple[str, ...]:
        """The type variables class `cls` is written over, in order (PEP 484): its `Generic[...]`'s, else
        the ones its bases' subscripts name. Empty: it is not generic."""
        node, module = self.index.classes[cls], self.index.module_of(cls)
        written = [base for base in node.bases if isinstance(base, ast.Subscript)]
        generic = [base for base in written if self.index.resolve(module, base.value) == self.GENERIC]
        return self._variables(module, [base.slice for base in generic or written])

    @staticmethod
    def _bind(out: dict[tuple[str, str], str | None], key: tuple[str, str], value: str | None) -> None:
        """`value` for `key`, or None where `out` holds another for it already."""
        out[key] = value if out.get(key, value) == value else None

    @functools.cache
    def bindings(self, cls: str) -> Mapping[tuple[str, str], str | None]:
        """What class `cls` binds each type variable of each generic class of ours it descends from to,
        read from its bases' subscripts and theirs: by (that class, its type variable), a class or a type
        variable of `cls`'s own, dotted; None where `cls` names that class with no subscript, or with one
        that is not a name, or two of its bases bind it apart."""
        node, module = self.index.classes[cls], self.index.module_of(cls)
        out: dict[tuple[str, str], str | None] = {}
        for base in node.bases:
            ancestor, arguments = self._base(module, base)
            if ancestor is None or ancestor not in self.index.classes:
                continue                      # the library's, `Generic`, `ABC`: no type variable of ours
            parameters = self.parameters(ancestor)
            here: dict[str, str | None] = dict.fromkeys(parameters)
            if arguments is not None and len(arguments) == len(parameters):
                here = {p: self._argument(module, a) for p, a in zip(parameters, arguments, strict=True)}
            for parameter in parameters:
                self._bind(out, (ancestor, parameter), here[parameter])
            for key, value in self.bindings(ancestor).items():
                self._bind(out, key, here[value] if value is not None and value in here else value)
        return MappingProxyType(out)

    @functools.cache
    def linear(self, cls: str) -> tuple[str, ...]:
        """`cls` and the classes of ours it descends from, in the order Python looks a method up in (C3);
        the library's classes are left out, their methods being the library's, which the check reads by
        name (`PythonSinks.WRITES`)."""
        module = self.index.module_of(cls)
        bases = [b for b in (self._base(module, base)[0] for base in self.index.classes[cls].bases)
                 if b is not None and b in self.index.classes]
        sequences = [list(self.linear(base)) for base in bases] + [bases]
        out = [cls]
        while any(sequences):
            heads = [s[0] for s in sequences if s and not any(s[0] in t[1:] for t in sequences)]
            if not heads:
                raise NoMethodOrder(cls)
            out.append(heads[0])
            sequences = [s[1:] if s and s[0] == heads[0] else s for s in sequences]
        return tuple(out)

    def lookup(self, cls: str, name: str, *, after: bool = False) -> str | None:
        """The method `name` an instance of `cls` calls, dotted: the first class of ours in its order
        (after `cls` itself, for `super()`) that defines one; None for one only the library defines."""
        order = self.linear(cls)[1:] if after else self.linear(cls)
        return next((c + "." + name for c in order if c + "." + name in self.index.functions), None)

    # ── the shared writing methods ────────────────────────────────────────────────────────────
    @functools.cache
    def written_over(self, function: str) -> tuple[str, ...]:
        """The type variables a function of ours is written over: its class's, for a method of a generic
        class, then those its own signature names besides. Empty: it is not generic."""
        node, module = self.index.functions[function], self.index.module_of(function)
        owner = function.rpartition(".")[0]
        own = self.parameters(owner) if owner in self.index.classes else ()
        arguments = node.args
        declared = [a.annotation for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs,
                                           arguments.vararg, arguments.kwarg) if a is not None and a.annotation is not None]
        returns = [] if node.returns is None else [node.returns]
        return own + tuple(v for v in self._variables(module, [*declared, *returns]) if v not in own)

    def _calls(self, function: str) -> list[ast.Call]:
        """Every call in a function of ours, the functions nested in it included."""
        return [n for n in ast.walk(self.index.functions[function]) if isinstance(n, ast.Call)]

    @functools.cached_property
    def writing(self) -> frozenset[str]:
        """Every shared writing method of the index (the class's header), to a fixed point."""
        generic = {f for f in self.index.functions if f.startswith(self.REPOSITORIES) and self.written_over(f)}
        writing = {f for f in generic if any(PythonSinks.writes(call) for call in self._calls(f))}
        grown = True
        while grown:
            names = {f.rpartition(".")[2] for f in writing}
            more = {f for f in generic - writing if any(PythonSinks.called(call) in names for call in self._calls(f))}
            writing |= more
            grown = bool(more)
        return frozenset(writing)

    @functools.cached_property
    def names(self) -> frozenset[str]:
        """The names the shared writing methods are called by."""
        return frozenset(f.rpartition(".")[2] for f in self.writing)

    # ── where they are called, and what the call binds ────────────────────────────────────────
    def _concrete(self, cls: str) -> bool:
        """Whether `cls` is a concrete repository: it declares the `model_type` whose table it owns."""
        for item in self.index.classes[cls].body:
            match item:
                case ast.Assign(targets=[ast.Name(id=self.MODEL_TYPE)]) \
                        | ast.AnnAssign(target=ast.Name(id=self.MODEL_TYPE), value=ast.expr()):
                    return True
        return False

    def _made(self, module: str, value: ast.expr) -> str | None:
        """The class of ours `value` constructs (`Repository(session=...)`), dotted; None for anything else."""
        match value:
            case ast.Call(func=made):
                built = self.index.resolve(module, made)
                return built if built is not None and built in self.index.classes else None
        return None

    @functools.cache
    def _kept(self, cls: str) -> Mapping[str, str]:
        """The repositories an instance of `cls` keeps (`self._attachments`), by name: each assigned in the
        body of `cls` or of its classes of ours by a constructor of one class of ours, and assigned nothing
        else anywhere there."""
        made: dict[str, list[str | None]] = {}
        stored: dict[str, int] = {}
        for owner in self.linear(cls):
            module = self.index.module_of(owner)
            for node in ast.walk(self.index.classes[owner]):
                match node:
                    case ast.Assign(targets=[ast.Attribute(value=ast.Name(id=Flow.SELF), attr=name)], value=value) \
                            | ast.AnnAssign(target=ast.Attribute(value=ast.Name(id=Flow.SELF), attr=name),
                                            value=ast.expr() as value):
                        made.setdefault(name, []).append(self._made(module, value))
                    case ast.Attribute(value=ast.Name(id=Flow.SELF), attr=name, ctx=ast.Store()):
                        stored[name] = stored.get(name, 0) + 1
        return MappingProxyType({name: classes[0] for name, classes in made.items()
                                 if classes[0] is not None and set(classes) == {classes[0]}
                                 and len(classes) == stored.get(name, 0)})

    def _callee(self, module: str, cls: str | None, named: ast.expr) -> Callee:
        """What `named`, a call's function or a name in `module` (in a method of class `cls`, or outside
        every class), reaches: a method through the instance (`self`, `super()`, a repository it keeps,
        a repository constructed there), or a function of ours by its name."""
        match named:
            case ast.Attribute(value=ast.Name(id=Flow.SELF), attr=name) if cls is not None:
                return Callee(function=self.lookup(cls, name), binder=cls)
            case ast.Attribute(value=ast.Call(func=ast.Name(id=self.SUPER)), attr=name) if cls is not None:
                return Callee(function=self.lookup(cls, name, after=True), binder=cls)
            case ast.Attribute(value=ast.Attribute(value=ast.Name(id=Flow.SELF), attr=held), attr=name) \
                    if cls is not None and held in self._kept(cls):
                kept = self._kept(cls)[held]
                return Callee(function=self.lookup(kept, name), binder=kept)
            case ast.Attribute(value=ast.Call() as receiver, attr=name):
                built = self._made(module, receiver)
                return Callee(function=None if built is None else self.lookup(built, name), binder=built)
            case ast.Name() | ast.Attribute():
                return Callee(function=self.index.resolve(module, named), binder=None)
        return Callee(function=None, binder=None)

    def _passed(self, function: str, call: ast.Call, *, implicit: bool) -> Iterator[tuple[ast.arg, ast.expr]]:
        """Each argument `call` hands `function`, with its parameter: by position up to the first one
        unpacked, and by keyword. The instance a method is called on is `implicit`, as a class method's
        class is."""
        node = self.index.functions[function]
        module = self.index.module_of(function)
        decorators = {self.index.resolve(module, d) for d in node.decorator_list}
        positional = [*node.args.posonlyargs, *node.args.args]
        if self.STATIC not in decorators and (implicit or self.CLASS in decorators):
            positional = positional[1:]
        for parameter, argument in zip(positional, call.args, strict=False):
            if isinstance(argument, ast.Starred):
                break
            yield parameter, argument
        by_name = {p.arg: p for p in (*positional, *node.args.kwonlyargs)}
        for keyword in call.keywords:
            if keyword.arg is not None and keyword.arg in by_name:
                yield by_name[keyword.arg], keyword.value

    def _through(self, module: str, annotation: ast.expr, cls: str) -> Iterator[tuple[str, str | None]]:
        """What handing `self`, an instance of `cls`, to a parameter declared as `annotation` (in `module`)
        binds: for a generic class of ours written with type variables (`Repository[WR]`), each variable to
        what `cls` binds that class's own variable to (None where `cls` does not descend from it)."""
        declared, arguments = self._base(module, annotation)
        if declared is None or declared not in self.index.classes or arguments is None:
            return
        parameters = self.parameters(declared)
        for parameter, argument in zip(parameters, arguments, strict=False):
            variable = self._argument(module, argument)
            if variable is not None and variable in self.type_variables:
                yield variable, self.bindings(cls).get((declared, parameter))

    def _bound(self, cls: str, call: ast.Call, callee: Callee, function: str) -> SharedCall:
        """The call of the shared writing method `function` on `call`'s line, in a method of the concrete
        repository `cls`, with the class that binds each type variable it is written over: the instance's
        hierarchy (`callee.binder`) for the variables of the class it is a method of and of that class's
        own classes of ours, and `cls`'s for a parameter declared over a generic class that is handed
        `self`. A variable bound to two classes, or to anything that is not a class of ours, is unbound."""
        owner = function.rpartition(".")[0]
        offered: list[tuple[str, str | None]] = []
        if callee.binder is not None and owner in self.index.classes:
            held = self.bindings(callee.binder)
            offered += [(v, held.get((owner, v))) for v in self.parameters(owner)]
            offered += [(v, value) for (ancestor, v), value in held.items() if ancestor in self.linear(owner)[1:]]
        module = self.index.module_of(function)
        for parameter, argument in self._passed(function, call, implicit=callee.binder is not None):
            match argument:
                case ast.Name(id=Flow.SELF) if parameter.annotation is not None:
                    offered += list(self._through(module, parameter.annotation, cls))
        bound: dict[str, str] = {}
        clashed: set[str] = set()
        for variable, value in offered:
            if value is None or value not in self.index.classes or bound.get(variable, value) != value:
                clashed.add(variable)
            else:
                bound[variable] = value
        unbound = tuple(v for v in self.written_over(function) if v not in bound or v in clashed)
        return SharedCall(line=call.lineno, shared=function, bound=tuple(sorted(bound.items())), unbound=unbound)

    def _each(self, module: str, cls: str | None, node: ast.AST, calls: list[SharedCall], unread: list[str]) -> None:
        """Every call and every name of a shared writing method in `node`, a statement of `module` (of class
        `cls`'s body, or outside every class): each call in a concrete repository's own method into
        `calls`, and every other into `unread`."""
        read: set[int] = set()
        for call in [n for n in ast.walk(node) if isinstance(n, ast.Call)]:
            callee = self._callee(module, cls, call.func)
            if callee.function is None or callee.function not in self.writing:
                continue
            read.add(id(call.func))
            if cls is not None and self._concrete(cls):
                calls.append(self._bound(cls, call, callee, callee.function))
            else:
                unread.append(f"{module}:{call.lineno}: {callee.function} is called outside a concrete "
                              f"repository's own method")
        for named in [n for n in ast.walk(node) if isinstance(n, ast.Name | ast.Attribute) and id(n) not in read]:
            callee = self._callee(module, cls, named)
            if callee.function is not None and callee.function in self.writing:
                unread.append(f"{module}:{named.lineno}: {callee.function} is named and not called (a bound "
                              f"method kept or passed)")
            elif isinstance(named, ast.Attribute) and named.attr in self.names \
                    and (callee.function is None or callee.function not in self.index.functions):
                unread.append(f"{module}:{named.lineno}: `{named.attr}`, a shared writing method's name, is "
                              f"called on a receiver whose class this cannot read")

    @functools.cache
    def _read(self, module: str) -> tuple[tuple[SharedCall, ...], tuple[str, ...]]:
        """`module`'s calls of shared writing methods in its concrete repositories' own methods, in line
        order, and each place it names one in a form this does not read. A shared writing method's own
        body is the method's, read through each call of it."""
        calls: list[SharedCall] = []
        unread: list[str] = []
        if not module.startswith(self.REPOSITORIES):
            return (), ()
        for statement in self.index.trees[module].body:
            match statement:
                case ast.ClassDef(name=name, body=body):
                    for item in body:
                        match item:
                            case ast.FunctionDef(name=method) | ast.AsyncFunctionDef(name=method) \
                                    if f"{module}.{name}.{method}" in self.writing:
                                pass          # a shared writing method's own body: read through each call of it
                            case _:
                                self._each(module, f"{module}.{name}", item, calls, unread)
                case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) if f"{module}.{name}" in self.writing:
                    pass                      # a shared writing function's own body: read through each call of it
                case _:
                    self._each(module, None, statement, calls, unread)
        return tuple(sorted(calls, key=attrgetter("line"))), tuple(unread)

    def calls(self, module: str) -> tuple[SharedCall, ...]:
        """Each call of a shared writing method in the own methods of `module`'s concrete repositories."""
        return self._read(module)[0]

    def unresolved(self, module: str) -> tuple[str, ...]:
        """Each write through a shared method in `module` this cannot judge: a call with a type variable it
        could not bind, and each naming of a shared writing method in a form it does not read."""
        calls, unread = self._read(module)
        return (*(f"{module}:{call.line}: {call.shared} is written over {', '.join(call.unbound)}, which the "
                  f"calling repository does not bind to one class of ours" for call in calls if call.unbound),
                *unread)

    # ── the sink calls they are, and what they carry ──────────────────────────────────────────
    def found(self, module: str, path: RepoPath, sinks: PythonSinks) -> tuple[Found, ...]:
        """The sink call each of `module`'s shared writes is (`calls`): on its call's line, sited in the
        calling method, into the module's table sink. Empty for a module that writes no table."""
        sink = sinks.table_sink
        if sink is None:
            return ()
        return tuple(Found(path=path, site=sinks.sites.of(call.line), sink=sink, line=call.line)
                     for call in self.calls(module))

    def _flow(self, module: str, bound: tuple[tuple[str, str], ...]) -> Flow:
        """Layer B over `module` with each type variable read as the class `bound` binds it to."""
        key = (module, bound)
        if key not in self._flows:
            self._flows[key] = Flow(self.index, module, MappingProxyType(dict(bound)))
        return self._flows[key]

    def _writes_personal(self, function: str, bound: tuple[tuple[str, str], ...], seen: frozenset[str]) -> bool:
        """Whether the shared writing method `function` writes a personal value with its type variables
        read as `bound` says: a write of its own, or a call of another shared writing method, that layer B
        finds a personal value reaching, or another it calls on its instance that does (not one in
        `seen`, which is being read)."""
        module = self.index.module_of(function)
        owner = function.rpartition(".")[0]
        flow, site = self._flow(module, bound), function.removeprefix(module + ".")
        for call in self._calls(function):
            nested = self._callee(module, owner if owner in self.index.classes else None, call.func).function
            shared = nested is not None and nested in self.writing
            if (PythonSinks.writes(call) or shared) and flow.reaches(site, call.lineno):
                return True
            if shared and nested is not None and nested not in seen \
                    and self._writes_personal(nested, bound, seen | {function}):
                return True
        return False

    def carries(self, call: SharedCall) -> bool:
        """Whether the shared method `call` calls writes a personal value with each type variable read as
        the class `call` binds it to. False for a call with a variable unbound, which is reported, never
        judged (`unresolved`)."""
        return not call.unbound and self._writes_personal(call.shared, call.bound, frozenset())

    def carried(self, module: str, found: Found) -> bool:
        """Whether `found`, a sink call of `module`, is a write through a shared method that writes its
        bound table's personal rows (`carries`). False for any other sink call, which layer B reads as it
        always has."""
        return found.sink in PythonSinks.TABLE_SINK_SET and any(
            self.carries(call) for call in self.calls(module) if call.line == found.line)


class FactSource(ABC):
    """One language's facts (plan §5.1). The shared step is `facts`; a source fills its holes."""
    language: ClassVar[Language]
    precision: ClassVar[Precision]

    @final
    def facts(self) -> Facts:
        """Layer A's edges for every holder, narrowed by layer B where this source can follow types:
        a narrowed file's edges are only the sink calls a personal value reaches."""
        files = self._files()
        holders = self._holders(files)
        layer_a = {path: self._sinks(path) for path in holders}
        narrowed = self._flows(layer_a)
        edges = [found for path in holders for found in narrowed.get(path, layer_a[path])]
        return Facts(language=self.language, precision=self.precision, files=tuple(sorted(files)),
                     holders=tuple(sorted(holders)), narrowed=tuple(sorted(narrowed)),
                     edges=tuple(sorted(edges, key=attrgetter("path", "line", "sink"))),
                     problems=self._problems(files, holders, layer_a), unresolved=self._unresolved(holders))

    def _problems(self, files: Sequence[RepoPath], holders: Sequence[RepoPath],
                  layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> tuple[str, ...]:
        """Where this source's own declarations disagree with the tree. A source that derives
        everything it knows declares nothing, and has none."""
        return ()

    def _unresolved(self, holders: Sequence[RepoPath]) -> tuple[str, ...]:
        """Each write through a shared method among `holders` this source cannot judge (`SharedWrites`).
        A source that reads no shared method has none."""
        return ()

    @abstractmethod
    def _files(self) -> tuple[RepoPath, ...]:
        """Every file of this language that ships."""

    @abstractmethod
    def _holders(self, files: Sequence[RepoPath]) -> tuple[RepoPath, ...]:
        """The files that hold a personal type."""

    @abstractmethod
    def _sinks(self, path: RepoPath) -> tuple[Found, ...]:
        """Every sink call in one file, with its enclosing function."""

    @abstractmethod
    def _flows(self, layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> Mapping[RepoPath, tuple[Found, ...]]:
        """For each file this source can follow types in, the sink calls of its layer-A edges that a
        personal value reaches. A file not in the answer keeps its layer-A edges."""


class PythonFacts(FactSource):
    """Python: the node, its fleet and the reference device; the minimum server; the shipped
    connectors; the old server's shipped sources (the CASA map's populations,
    `egress_sinks.Population`)."""
    language = Language.PYTHON
    precision = Precision.FLOW
    #: The minimum server's AI door (docs/plans/minimum-e2e.md §3.9): the AI's question,
    #: the person's words and the node's answer are in the clear there BY DESIGN (detour D2), and
    #: the answer reaches the AI inside the door's own JSON-RPC models, which hold it as text, so
    #: layer B cannot follow it. Its holders keep layer A: every sink call is an edge, each declared
    #: AI_AT_SERVER (`RouteRule.fits`), until the AI-door plan's A2 makes the route ATTESTED_TLS.
    AI_DOOR = RepoPath("prototypes/server/server/ai/")

    @staticmethod
    def deployable_of(path: RepoPath) -> Deployable:
        absolute = REPO / path
        return next(d for d in Deployable if absolute.is_relative_to(d.root))

    def _files(self) -> tuple[RepoPath, ...]:
        return tuple(RepoPath(p.relative_to(REPO).as_posix()) for d in Deployable for p in Population.sources(d))

    def _holders(self, files: Sequence[RepoPath]) -> tuple[RepoPath, ...]:
        return tuple(p for p in files if Holders.holds(self.deployable_of(p), REPO / p))

    def _shared(self) -> SharedWrites:
        """The node's repositories' writes through a shared method (`SharedWrites`)."""
        return SharedWrites.get()

    def _sinks(self, path: RepoPath) -> tuple[Found, ...]:
        """Every sink call of the file, and, in a repository module that writes a table, each call of a
        shared writing method there, as the write it makes (`SharedWrites.found`)."""
        deployable = self.deployable_of(path)
        sinks = PythonSinks(deployable, REPO / path)
        own = [Found(path=path, site=sinks.sites.of(line), sink=sink, line=line) for sink, line in sinks.found()]
        if sinks.table_sink is None:
            return tuple(own)
        shared = self._shared().found(deployable.module(REPO / path), path, sinks)
        return (*own, *(found for found in shared if found not in own))

    def _carried_shared(self, path: RepoPath, found: Found) -> bool:
        """Whether `found` is a write through a shared method of the node's repositories that writes its
        bound table's personal rows (`SharedWrites.carried`). False for any other deployable's: none of
        them has a repository module."""
        deployable = self.deployable_of(path)
        return deployable is Deployable.NODE and self._shared().carried(deployable.module(REPO / path), found)

    def _flows(self, layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> Mapping[RepoPath, tuple[Found, ...]]:
        """Layer B on the node's files in the manifest, the ones that hold personal data by type,
        by `NodeIndex`; on the minimum server's, by `ServerIndex`, except its AI door (`AI_DOOR`),
        which carries the node's answers in the clear and keeps its layer-A edges; and on the
        connector modules whose lines are on the event family (`TYPED_CONNECTORS`), by
        `ConnectorIndex`. The old server holds personal data by declaration, with no types to
        follow, and keeps its layer-A edges, as a connector module not yet typed does."""
        manifest = Manifest.load().paths
        out: dict[RepoPath, tuple[Found, ...]] = {}
        for path, found in layer_a.items():
            flow: Flow | None = None
            if self.deployable_of(path) is Deployable.NODE and path in manifest:
                flow = Flow(NodeIndex.get(), Deployable.NODE.module(REPO / path))
            elif self.deployable_of(path) is Deployable.SERVER and path in manifest \
                    and not path.startswith(self.AI_DOOR):
                flow = Flow(ServerIndex.get(), Deployable.SERVER.module(REPO / path))
            elif path in TYPED_CONNECTORS:
                flow = Flow(ConnectorIndex.get(), (REPO / path).stem)
            if flow is not None:
                out[path] = tuple(f for f in found if flow.carries(f) or self._carried_shared(path, f))
        return out

    def _problems(self, files: Sequence[RepoPath], holders: Sequence[RepoPath],
                  layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> tuple[str, ...]:
        """The connectors' declarations (`ConnectorIndex.problems`): the node's set is derived, and
        the old server's holders are found, so neither declares anything that can go stale."""
        return tuple(ConnectorIndex.get().problems())

    def _unresolved(self, holders: Sequence[RepoPath]) -> tuple[str, ...]:
        """The node's repositories' writes through a shared method that `SharedWrites` cannot judge, in
        the holders layer A reads."""
        shared = self._shared()
        return tuple(line for path in holders if self.deployable_of(path) is Deployable.NODE
                     for line in shared.unresolved(Deployable.NODE.module(REPO / path)))


class TsSink(BaseModel):
    """One sink call the TypeScript facts script found: where, into what, and whether a personal
    value reaches it (its layer B)."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    path: str
    site: str
    sink: Sink
    line: int
    flows: bool


class TsFacts(BaseModel):
    """What `prototypes/matter-web/scripts/pii-pipe-facts.mjs` prints: paths are the web app's."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    files: tuple[str, ...]
    holders: tuple[str, ...]
    sinks: tuple[TsSink, ...]


class TypeScriptFacts(FactSource):
    """The web app's files in the manifest, read by its pinned TypeScript compiler: a script on the
    compiler's API (`scripts/pii-pipe-facts.mjs`) builds one program over them and prints its
    facts, layer A and layer B together, which this judges. Run with `node`; the web app's
    dependencies must be installed (`npm ci`), as its own tests need them."""
    language = Language.TYPESCRIPT
    precision = Precision.FLOW
    NODE = "node"
    SCRIPT = "scripts/pii-pipe-facts.mjs"
    WEB = "prototypes/matter-web/"

    @classmethod
    @functools.cache
    def _read(cls) -> TsFacts:
        files = [f.path.removeprefix(cls.WEB) for f in Manifest.load().files
                 if f.path.startswith(cls.WEB) and Language.of(f.path) is Language.TYPESCRIPT
                 and f.kind.shown]
        done = subprocess.run([cls.NODE, cls.SCRIPT, str(PERSONAL), *files], cwd=Deployable.WEB.root,
                              capture_output=True, text=True, check=True)
        return TsFacts.model_validate_json(done.stdout)

    def _files(self) -> tuple[RepoPath, ...]:
        return tuple(RepoPath(self.WEB + f) for f in self._read().files)

    def _holders(self, files: Sequence[RepoPath]) -> tuple[RepoPath, ...]:
        return tuple(RepoPath(self.WEB + f) for f in self._read().holders)

    def _sinks(self, path: RepoPath) -> tuple[Found, ...]:
        return tuple(Found(path=path, site=s.site, sink=s.sink, line=s.line) for s in self._read().sinks
                     if self.WEB + s.path == path)

    def _flows(self, layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> Mapping[RepoPath, tuple[Found, ...]]:
        flowing = {(self.WEB + s.path, s.line, s.sink) for s in self._read().sinks if s.flows}
        return {path: tuple(f for f in found if (f.path, f.line, f.sink) in flowing) for path, found in layer_a.items()}


class ContentSecurityPolicy:
    """The web app's rendered policy (plan §5.4, the limit of D4): `connect-src` lets a page's
    code reach its own origin and the sign-in origin, and nothing else. Rendered from
    `proxy.ts::contentSecurityPolicy(nonce, false)` by the web app's own TypeScript loader, never
    read as text: the artifact, not the source that produces it."""
    CONNECT_SRC = ("'self'", "https://accounts.google.com")
    DIRECTIVE = "connect-src"
    PROGRAM = ("const m = await import('./proxy.ts'); "
               "process.stdout.write(m.contentSecurityPolicy('nonce', false))")

    @classmethod
    def rendered(cls) -> str:
        done = subprocess.run([TypeScriptFacts.NODE, "--import", "./scripts/register-ts.mjs", "--input-type=module",
                               "-e", cls.PROGRAM], cwd=Deployable.WEB.root, capture_output=True, text=True, check=True)
        return done.stdout

    @classmethod
    def connect_src(cls, policy: str) -> tuple[str, ...]:
        """The sources `connect-src` names in a rendered policy; empty when it names none."""
        for directive in policy.split(";"):
            words = directive.split()
            if words and words[0] == cls.DIRECTIVE:
                return tuple(words[1:])
        return ()


# ── the Vault (PC5): Swift, at file level, by the structure ratchet's tokens ─────────────────
class SwiftUnreadable(Exception):
    """A Swift file the reader cannot follow: its braces or its multi-line strings do not pair up.
    Loud, because a file whose sites the reader misplaces is a file whose edges it would misname."""


class Opener(StrEnum):
    """What a pending declaration opens when its brace comes."""
    TYPE = "type"            # a struct, enum, class or actor: a declared type
    SCOPE = "scope"          # an extension or a protocol: a named scope, not a type of its own
    FUNCTION = "function"    # a function, an initializer or a subscript
    PROPERTY = "property"    # a computed property's body


class SwiftSource:
    """One Swift file, read by the structure ratchet's tokenizer (`TS_TOKEN`, the reader
    `minimum_shape.TokenShape` uses for Swift), so comments and strings are never read as code.
    Swift's multi-line strings (three quotes), which that tokenizer does not know, are blanked
    first, keeping their lines. Every token is placed in its site: the innermost type, extension,
    function, initializer or computed property around it, dotted (`MailWriter.Plan`,
    `AppModel.start`), or `MODULE`; a function's signature is its own. The types the file declares
    are read the same way, dotted by nesting."""
    TRIPLE = '"""'
    TYPES = frozenset({"struct", "enum", "class", "actor"})
    SCOPES = frozenset({"extension", "protocol"})
    FUNCTION = "func"
    INITIALIZERS = frozenset({"init", "deinit", "subscript"})
    #: What follows an initializer's keyword where it is declared, not called.
    INITIALIZER_NEXT = frozenset({"(", "?", "!", "{", "<"})
    PROPERTY = "var"
    OPEN, CLOSE, DOT, COLON, ASSIGN = "{", "}", ".", ":", "="
    LAYOUT = frozenset({TsToken.COMMENT, TsToken.SPACE})

    def __init__(self, path: RepoPath, text: str) -> None:
        self.path = path
        self.tokens: list[tuple[int, TsToken, str]] = []
        row = 1
        for m in TS_TOKEN.finditer(self._blanked(text)):
            kind = TsToken(m.lastgroup)
            if kind not in self.LAYOUT:
                self.tokens.append((row, kind, m.group()))
            row += m.group().count("\n")
        self.sites: list[str] = []
        self.declared: list[str] = []
        self._place()

    @classmethod
    def read(cls, path: RepoPath) -> SwiftSource:
        return cls(path, (REPO / path).read_text(encoding="utf-8"))

    def _blanked(self, text: str) -> str:
        """The text with every multi-line string's body blanked to its newlines."""
        parts = text.split(self.TRIPLE)
        if len(parts) % 2 == 0:
            raise SwiftUnreadable(f"{self.path}: its multi-line strings do not pair up")
        out = [parts[0]]
        for body, after in zip(parts[1::2], parts[2::2], strict=True):
            out.append('""' + "\n" * body.count("\n") + after)
        return "".join(out)

    def text(self, at: int) -> str:
        return self.tokens[at][2] if 0 <= at < len(self.tokens) else ""

    def kind(self, at: int) -> TsToken | None:
        return self.tokens[at][1] if 0 <= at < len(self.tokens) else None

    def _name_at(self, at: int) -> str | None:
        """A name, dotted if it is written dotted (`MailWriter.Plan`), starting at token `at`."""
        if self.kind(at) is not TsToken.NAME:
            return None
        parts = [self.text(at)]
        while self.text(at + 1) == self.DOT and self.kind(at + 2) is TsToken.NAME:
            parts.append(self.text(at + 2))
            at += 2
        return ".".join(parts)

    def _place(self) -> None:
        stack: list[tuple[str | None, Opener | None]] = []
        pending: tuple[str, Opener] | None = None
        for at, (row, kind, text) in enumerate(self.tokens):
            before, after = self.text(at - 1), self.text(at + 1)
            match kind, text:
                case TsToken.NEWLINE, _:
                    pending = None if pending is not None and pending[1] is Opener.PROPERTY else pending
                case TsToken.NAME, _ if before == self.DOT:
                    pass
                case TsToken.NAME, _ if text in self.TYPES or text in self.SCOPES:
                    name = self._name_at(at + 1)
                    opener = Opener.TYPE if text in self.TYPES else Opener.SCOPE
                    pending = (name, opener) if name is not None else pending
                case TsToken.NAME, self.FUNCTION:
                    pending = (after, Opener.FUNCTION)
                case TsToken.NAME, _ if text in self.INITIALIZERS and after in self.INITIALIZER_NEXT:
                    pending = (text, Opener.FUNCTION)
                case TsToken.NAME, self.PROPERTY if self.kind(at + 1) is TsToken.NAME \
                        and self.text(at + 2) == self.COLON:
                    pending = (after, Opener.PROPERTY)
                case TsToken.OP, self.ASSIGN if pending is not None and pending[1] is Opener.PROPERTY:
                    pending = None
                case TsToken.OP, self.OPEN:
                    stack.append(pending if pending is not None else (None, None))
                    if pending is not None and pending[1] is Opener.TYPE:
                        self.declared.append(self._dotted(stack))
                    pending = None
                case TsToken.OP, self.CLOSE:
                    if not stack:
                        raise SwiftUnreadable(f"{self.path}:{row}: a brace closes that never opened")
                    stack.pop()
            signature = [pending] if pending is not None and pending[1] is Opener.FUNCTION else []
            self.sites.append(self._dotted([*stack, *signature]))
        if stack:
            raise SwiftUnreadable(f"{self.path}: {len(stack)} braces never close")

    @staticmethod
    def _dotted(stack: Sequence[tuple[str | None, Opener | None]]) -> str:
        names = [name for name, _ in stack if name is not None]
        return ".".join(names) if names else MODULE


class SwiftSinks:
    """Every sink call in one Swift file, by `Sink` (plan §4.2, the Swift column), each with the
    site it is in."""
    #: Naming one of these builds or holds a network request or connection.
    NETWORK_TYPES = frozenset({"URLSession", "URLRequest", "NWConnection", "URLSessionWebSocketTask"})
    #: A session's task, started on any session a function was handed.
    NETWORK_TASKS = frozenset({"dataTask", "downloadTask", "uploadTask", "webSocketTask", "streamTask"})
    #: A session's async send, by its first argument's label: `data(for:)`, `bytes(from:)`.
    NETWORK_SENDS = frozenset({"data", "bytes", "upload", "download"})
    NETWORK_LABELS = frozenset({"for", "from"})
    PROCESS = "Process"
    #: A line written to a log: the console, the unified log, or the Vault's status file; and any
    #: call on a `Logger` the file binds (`let log = Logger(...)`).
    LOG_CALLS = frozenset({"print", "debugPrint", "NSLog", "os_log", "dbgLog"})
    LOGGER = "Logger"
    #: A file written: `write(to:)`, a handle opened to write, a file created, a database opened
    #: for writing (one opened read-only touches nothing).
    WRITE, WRITE_LABELS = "write", frozenset({"to", "toFile"})
    FILE_HANDLE = "FileHandle"
    HANDLE_WRITES = ("forWriting", "forUpdating")
    CREATE_FILE = "createFile"
    SQLITE_OPENS = frozenset({"sqlite3_open", "sqlite3_open_v2"})
    SQLITE_READ_ONLY = "SQLITE_OPEN_READONLY"
    #: The owner's device's own stores: a defaults write (`set(_:forKey:)`), the keychain's writes,
    #: the pasteboard, a notification's content.
    DEFAULTS_WRITE, DEFAULTS_LABEL = "set", "forKey"
    DEVICE_STORES = frozenset({"SecItemAdd", "SecItemUpdate", "NSPasteboard", "UNMutableNotificationContent"})
    CALL, END = "(", ")"

    def __init__(self, source: SwiftSource) -> None:
        self.source = source
        self.loggers = frozenset(source.text(at + 1) for at in range(len(source.tokens))
                                 if source.text(at) == "let" and source.text(at + 2) == SwiftSource.ASSIGN
                                 and source.text(at + 3) == self.LOGGER)

    def found(self) -> list[tuple[Sink, int, str]]:
        """(sink, line, site) for every line with a sink call, sorted."""
        return sorted(set(self.calls()))

    def calls(self) -> list[tuple[Sink, int, str]]:
        """(sink, line, site) for every sink call, one per call: two on one line are two."""
        out: list[tuple[Sink, int, str]] = []
        s = self.source
        for at, (row, kind, text) in enumerate(s.tokens):
            if kind is not TsToken.NAME:
                continue
            sink = self._sink(at, text, s.text(at - 1) == SwiftSource.DOT, s.text(at + 1) == self.CALL)
            if sink is not None:
                out.append((sink, row, s.sites[at]))
        return out

    def _sink(self, at: int, text: str, method: bool, called: bool) -> Sink | None:
        s = self.source
        label = s.text(at + 2) if called and s.text(at + 3) == SwiftSource.COLON else None
        if text in self.NETWORK_TYPES and not method:
            return Sink.NETWORK
        if method and called and (text in self.NETWORK_TASKS
                                  or (text in self.NETWORK_SENDS and label in self.NETWORK_LABELS)):
            return Sink.NETWORK
        if text == self.PROCESS and not method:
            return Sink.SUBPROCESS
        if called and not method and text in self.LOG_CALLS and s.text(at - 1) != SwiftSource.FUNCTION:
            return Sink.LOG
        if method and called and s.text(at - 2) in self.loggers:
            return Sink.LOG
        if method and called and ((text == self.WRITE and label in self.WRITE_LABELS) or text == self.CREATE_FILE):
            return Sink.DISK
        if text == self.FILE_HANDLE and called and s.text(at + 2).startswith(self.HANDLE_WRITES):
            return Sink.DISK
        if text in self.SQLITE_OPENS and called and self.SQLITE_READ_ONLY not in self._arguments(at + 1):
            return Sink.DISK
        if method and called and text == self.DEFAULTS_WRITE and self.DEFAULTS_LABEL in self._arguments(at + 1):
            return Sink.DEVICE_STORE
        if text in self.DEVICE_STORES and not method:
            return Sink.DEVICE_STORE
        return None

    def _arguments(self, opened: int) -> frozenset[str]:
        """The names inside the parentheses that open at token `opened`."""
        depth, names, at = 0, set(), opened
        while at < len(self.source.tokens):
            text = self.source.text(at)
            depth += (text == self.CALL) - (text == self.END)
            names.add(text)
            if depth == 0:
                break
            at += 1
        return frozenset(names)


#: The Vault's own personal types (plan §3.5): declared, not derived, because Swift's own types cannot
#: be read from the node. Each file named here has every struct, enum, class and actor it declares
#: classed, here or in `NOT_PERSONAL_SWIFT`, so a new payload type is red until it is classed; a
#: nested type is dotted (`MailWriter.Plan`). A type that holds a personal type is personal (the
#: closure runs both ways, as PC1 ruled). Paths are under the Vault's root, `prototypes/app/`.
#: The node's models generated into the Vault are not here: they are the node's, and personal where
#: `personal-v1.json` says (`GENERATED_SWIFT`).
PERSONAL_SWIFT: Mapping[str, frozenset[str]] = {
    "Sources/MatterBoardSealed/EnvelopeBuilder.swift": frozenset({"MirrorMessage", "Payload", "PlainObject", "Built",
                                                                  "CardEvent"}),
    "Sources/MatterBoardSealed/IngestEvents.swift": frozenset({
        "IngestValue", "LaxFields", "IngestAccount", "IngestMessageEvent", "IngestPerson",
        "IngestCalendarEvent", "IngestAttachmentEvent", "IngestFilePerson", "IngestFileEvent", "IngestEvent"}),
    "Sources/MatterBoard/IngestProtocol.swift": frozenset({
        "CalendarPerson", "CalendarEventPayload", "CalendarEventEnvelope",
        "MessageChat", "MessageFrom", "MessageAttachmentStub", "MessagePayload", "MessageCreatedEvent",
        "MessageDeletionPayload", "MessageDeletedEvent", "IMessageChat",
        "IMessageFrom", "IMessagePayload", "IMessageEvent", "WhatsAppMsgChat", "WhatsAppMsgFrom",
        "WhatsAppMsgAttachment", "WhatsAppMsgPayload", "WhatsAppMessageEvent"}),
}
#: Where Apple's generator writes the node's models into the Vault (tools/ci/generators/definitions.py): each struct
#: it declares there for a model `personal-v1.json` names is a personal type, by the node's own
#: derivation, and is named in the Vault by its generated path (`Components.Schemas.InboxContact`).
GENERATED_SWIFT = "Sources/MatterBoardSealed/Definitions/Types+Components+Schemas.swift"
#: The namespace each of the generated models sits in, as `SwiftSource.declared` dots it.
GENERATED_NAMESPACE = "Components.Schemas"
#: A closed vocabulary of ours (an enum of fixed members): never a person's words.
CLOSED = "a closed vocabulary of ours: its members are fixed in the source, never a person's words"
#: A namespace: an enum with no cases, holding functions only.
NAMESPACE = "a namespace of functions: it holds no value"
#: The types the declaring files declare that carry nothing a person wrote, each with why.
NOT_PERSONAL_SWIFT: Mapping[str, Mapping[str, str]] = {
    "Sources/MatterBoardSealed/EnvelopeBuilder.swift": {
        "Unfit": CLOSED, "EnvelopeBuilder": NAMESPACE,
        "SealedObject": "an object's sealing key and its ciphertext's size: a secret, not a person's words",
        "RowError": "a refused row's index, why, and its `FieldError`, which never holds the value",
        "CarriedRow": "a carried row's source value and the id its connector gave it: identifiers, never the "
                      "row's content (what the Vault's receipt ledger keeps)",
        "Connection": "an event about the connection (the source's identity and expectation): the owner's own "
                      "sign-in identity and counts, not personal by the Postgres plan's ruling (plan §3.5)",
        "EnvelopeBuilder.NotInForm": "an error with no fields",
        "EnvelopeBuilder.NotTheseObjects": "an error with no fields",
    },
    "Sources/MatterBoardSealed/IngestEvents.swift": {
        "FieldStep": "a step of a field's path: a field's name or an index, never its value",
        "FieldError": "why a row does not parse: an error kind, the field's path and a sentence, never the value",
        "Lax": NAMESPACE, "Python": NAMESPACE, "ISOTime": NAMESPACE,
        "ISOTime.Ymd": "a parsed date's year, month and day, as integers (the field rule keeps an int)",
        "ISOTime.Clock": "a parsed time's hours, minutes and seconds, as integers",
        "IngestSources": CLOSED, "IngestVocabulary": CLOSED,
    },
    "Sources/MatterBoard/IngestProtocol.swift": {
        "IngestSchema": CLOSED, "SourceKind": CLOSED, "EventType": CLOSED,
        "SourceIdentityPayload": "the owner's own sign-in identity on a source, not personal by the Postgres "
                                 "plan's ruling (plan §3.5)",
        "SourceIdentityEvent": "carries `SourceIdentityPayload` only",
        "SourceExpectationPayload": "how many rows a source expects to deliver: counts",
        "SourceExpectationEvent": "carries `SourceExpectationPayload` only",
    },
}
#: A Codable's field names, which the compiler synthesises against: a closed vocabulary of ours.
CODING_KEYS = "CodingKeys"
#: Vault files that hold personal data with no personal type to show it (an untyped dictionary, a
#: bare string): holders by declaration, as the connectors are. Each says what it holds.
HOLDS_UNTYPED: Mapping[str, str] = {
    "Sources/MatterBoard/Connector.swift": "a reader's batch on its way to the upload address, as dictionaries of "
                                          "the source's values: a message's words, its people, its chat",
    "Sources/MatterBoard/LocalDBSource.swift": "the rows a local database gives (Messages, WhatsApp), as "
                                              "dictionaries of their values: a message's words, its people",
    "Sources/MatterBoard/StatusLog.swift": "the status log's lines, as each caller wrote them: what a holder's "
                                          "edge to the log carries (a deferred message's Gmail id, Google's "
                                          "reasons for a refusal)",
}


class Cleared(BaseModel):
    """The sink calls of one kind in one function of a Vault holder, read by a person and found to
    carry nothing personal. Swift has no layer B yet (plan §5.4, §10), so this is its layer B, by
    hand, function by function. `calls` is how many lines of that kind the function had when it was
    read: one more is a call nobody read, and is red until it is."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    site: str
    sink: Sink
    calls: int = Field(ge=1)
    why: str = Field(min_length=1)

    @staticmethod
    def each(sink: Sink, why: str, *read: tuple[str, int]) -> tuple[Cleared, ...]:
        return tuple(Cleared(site=site, sink=sink, calls=calls, why=why) for site, calls in read)


#: What the Vault's status lines say when they say nothing a person wrote.
STATUS = "the Vault's own status: a source's name, counts, states, our ids, an error's kind or text"
SETTING = "a setting of the Vault's own: a mode, a flag, a time, an address or an id of ours"
OWNER = "the owner's own sign-in identity (their address, name and picture), not personal by the Postgres " \
        "plan's ruling (plan §3.5), or the server's address"
LOCAL_TOOL = "a macOS tool run on the owner's Mac with fixed arguments: `open`, `xattr`, a session switch"
CANARY_ONLY = ("canary data only, no customer content: the Vault release check's made-up account on the local "
               "system (prototypes/local/canary.py)")
#: Every Vault holder's sink calls that carry nothing personal, by file (paths under the Vault's
#: root). Exact both ways: an entry the scan no longer finds, or whose count of calls has moved, is
#: red.
CLEARED: Mapping[str, tuple[Cleared, ...]] = {
    "Sources/MatterBoard/Connector.swift": (
        *Cleared.each(Sink.LOG, STATUS, ("Connector.defaultTelemetry", 1), ("Connector.syncNudge", 1)),
        *Cleared.each(Sink.NETWORK, "a probe of the server's `/api/me` with the device's token",
                      ("IngestDeliverer.probe", 3)),
        *Cleared.each(Sink.DEVICE_STORE, "a connector lane's cursor: a provider's page or history token",
                      ("SettingsCursorStore.save", 1))),
    "Sources/MatterBoard/GoogleCalendarReader.swift": Cleared.each(
        Sink.LOG, STATUS, ("GoogleCalendarReader.readBackfill", 1), ("GoogleCalendarReader.readLive", 1)),
    "Sources/MatterBoard/GoogleContactsReader.swift": Cleared.each(
        Sink.LOG, STATUS, ("GoogleContactsReader.readBackfill", 1)),
    "Sources/MatterBoard/LocalDBSource.swift": (
        *Cleared.each(Sink.LOG, STATUS, ("LocalDBCore.didDeliver", 1), ("LocalDBCore.laneDidEnd", 1),
                      ("LocalDBCore.openDB", 2)),
        *Cleared.each(Sink.DEVICE_STORE, "a lane's expected-delivery fingerprint: counts and our ids",
                      ("LocalDBCore.didDeliver", 1))),
    "Sources/MatterBoard/LocalSources.swift": Cleared.each(
        Sink.DEVICE_STORE, SETTING, ("applyWhatsAppRewalkOnce", 1)),
    "Sources/MatterBoard/OwnerKey.swift": (
        *Cleared.each(Sink.LOG, STATUS, ("OwnerKey.create", 1), ("OwnerKey.acceptTrustChange", 1),
                      ("OwnerKey.takeRotatedKey", 1), ("OwnerKey.upkeep", 2)),
        *Cleared.each(Sink.LOG, "a rotation of this Mac's key left unfinished, and its finish step by step: what found it "
                      "(a member of `FinishTrigger`), the verdict (`RotationFinish.Verdict`), the fingerprint of the key "
                      "offered or taken (a hash of a key of ours, the one the window shows), counts of the grants made "
                      "again and of the devices handed the key, and a failure by its kind and a member of a closed set "
                      "of ours (`OwnerKey.logged`), or a browser's approval that failed, by the same: never a key, a "
                      "token, a person's id or anything the database holds",
                      ("OwnerKey.runFinish", 10), ("OwnerKey.stopped", 1), ("OwnerKey.approveBrowser", 1)),
        *Cleared.each(Sink.LOG, "an owner's device that this Mac gave the key to or removed, by the first characters of "
                      "its id (an id of ours), or that a recovery code was made: never the code, a key or a label",
                      ("OwnerKey.approveDevice", 1), ("OwnerKey.makeRecovery", 1), ("OwnerKey.removeDevice", 1)),
        *Cleared.each(Sink.LOG, "a share this Mac made or closed, by the first characters of its id (an id of ours) "
                      "and how many Matters it holds, or that the key was rotated and how many devices it did "
                      "not reach, or that the rotation did not finish, by the failure's kind (`OwnerKey.logged`): "
                      "never an address, a Matter's title, a key or a link",
                      ("OwnerKey.share", 1), ("OwnerKey.closeShare", 1), ("OwnerKey.rotate", 2)),
        *Cleared.each(Sink.LOG, "that this Mac made an AI's own grant, with its access (a member of `Access`, a closed "
                      "vocabulary of ours) and how many accounts it names, or disconnected one: never the AI's "
                      "name or client id, an account's id or name, a token or what it read",
                      ("OwnerKey.grantAi", 1), ("OwnerKey.revokeAi", 1)),
        *Cleared.each(Sink.LOG, "a route of ours and why its answer did not parse: a field's path and a reason, "
                      "never its value (`WireError`)", ("OwnerKey.cannotRead", 1)),
        *Cleared.each(Sink.LOG, "how the offered storage server anchors changed: a member of `AnchorChange`, a closed "
                      "vocabulary of ours", ("OwnerKey.hold", 1)),
        *Cleared.each(Sink.LOG, "the MatterBoard Vault release a server's 426 names: a version of ours",
                      ("OwnerKey.updateRequired", 1)),
        *Cleared.each(Sink.LOG, "that this Mac's reader was let in, or which refusal of the node's (`Refusal`, a closed "
                      "vocabulary of ours) ended its reading: never its keys, its package or what it read",
                      ("OwnerKey.letReaderIn", 1), ("OwnerKey.readTheFile", 1)),
        *Cleared.each(Sink.LOG, "that this Mac joined the account, by the key page or a recovery code, and how many lost "
                      "devices it removed: a count, never a code, a key, a label or an id",
                      ("OwnerKey.addThisMac", 1), ("OwnerKey.join", 1), ("OwnerKey.useRecoveryCode", 1)),
        *Cleared.each(Sink.NETWORK, "the owner key's signed statements and keys, and calls relayed sealed: what "
                      "the directory holds, and ciphertext", ("SignedInServer.send", 3))),
    "Sources/MatterBoard/SealedIngest.swift": (
        *Cleared.each(Sink.LOG, STATUS, ("Sealer.upload", 4)),
        *Cleared.each(Sink.LOG, "the receipt ledger's status: a closed kind, how many rows, and a failure's type, "
                      "never an id, a source or a path", ("Sealer.sealAndAppend", 1), ("ReceiptLedger.record", 1),
                      ("ReceiptLedger.held", 1))),
    "Sources/MatterBoardVaultCheck/main.swift": (
        *Cleared.each(Sink.NETWORK, CANARY_ONLY + ": the check's calls to the deployed local server, signed in as the "
                      "canary: signed statements, and one made-up message sealed to the canary's inbox key",
                      ("CanaryTransport", 1), ("CanaryTransport.send", 2)),
        *Cleared.each(Sink.NETWORK, CANARY_ONLY + ": the TLS challenge, answered on this Mac against its local "
                      "authority; it sends nothing", ("CanaryTransport.urlSession", 2)),
        *Cleared.each(Sink.SUBPROCESS, CANARY_ONLY + ": mb, run on this Mac as the canary's own device, to approve "
                      "the check's device and remove it", ("CanaryDevice.run", 1)),
        *Cleared.each(Sink.LOG, CANARY_ONLY + ": the check's lines on this Mac's terminal, what passed and the "
                      "canary's ids and fingerprints", ("Checks.check", 1), ("main", 3))),
}


class SwiftFacts(FactSource):
    """The Vault: every Swift file its targets compile (`Package.swift`), read at file level by the
    structure ratchet's tokens (`SwiftSource`), with its sinks by `SwiftSinks`. A holder names a
    personal type (`PERSONAL_SWIFT`) or is declared (`HOLDS_UNTYPED`). Swift has no layer B yet, so
    each holder's sink calls are narrowed by hand (`CLEARED`). The source also holds its own
    declarations exact: every type a declaring file declares is classed; every file with a network
    sink is a `NETWORK_FILES` entry (the closed list of files allowed to reach the network); every
    hand reading is still true of the tree."""
    language = Language.SWIFT
    precision = Precision.HAND
    VAULT = Deployable.VAULT
    PACKAGE = "Package.swift"
    TARGETS = frozenset({"target", "executableTarget"})
    EXECUTABLE = "executableTarget"
    NAME, PATH, DEPENDENCIES = "name", "path", "dependencies"
    LIST, LIST_END, SEPARATOR = "[", "]", ","
    PRODUCT = "product"
    SUFFIX = ".swift"

    @staticmethod
    def vault_path(path: RepoPath) -> str:
        """`Sources/MatterBoard/Auth.swift` for its repository path."""
        return (REPO / path).relative_to(Deployable.VAULT.root).as_posix()

    @staticmethod
    def repo_path(vault: str) -> RepoPath:
        return RepoPath((Deployable.VAULT.root / vault).relative_to(REPO).as_posix())

    @staticmethod
    @functools.cache
    def source(path: RepoPath) -> SwiftSource:
        return SwiftSource.read(path)

    @classmethod
    def targets(cls) -> tuple[str, ...]:
        """The source directories of the targets that ship, read from the package's own manifest,
        in its order: each executable target and every target it depends on. A test target ships
        nothing, and neither does a library only test targets depend on (the test guard,
        `tests/MatterBoardTestGuard`)."""
        package = RepoPath((cls.VAULT.root / cls.PACKAGE).relative_to(REPO).as_posix())
        s = SwiftSource.read(package)
        declared: list[tuple[str, str, tuple[str, ...]]] = []   # (name, path, dependencies)
        executables: list[str] = []
        for at in range(len(s.tokens)):
            if s.text(at) in cls.TARGETS and s.text(at - 1) == SwiftSource.DOT and s.text(at + 1) == SwiftSinks.CALL:
                name, path, dependencies = cls._target(s, at + 1)
                declared.append((name, path, dependencies))
                if s.text(at) == cls.EXECUTABLE:
                    executables.append(name)
        depends = {name: dependencies for name, _, dependencies in declared}
        shipped: set[str] = set()
        reach = list(executables)
        while reach:
            name = reach.pop()
            if name not in shipped:
                shipped.add(name)
                reach.extend(depends[name])
        return tuple(path for name, path, _ in declared if name in shipped)

    @classmethod
    def _target(cls, s: SwiftSource, call: int) -> tuple[str, str, tuple[str, ...]]:
        """One target's name, path and the names it depends on, from the call that opens at `call`.
        A product of another package (`.product(name:package:)`: the device library's OpenAPI runtime,
        pinned in Package.resolved) is not followed: its sources are not this repository's, and none of
        ours is in it. A dependency written as anything else but a target's name in quotes is refused:
        this reader would not know what it ships."""
        name = path = ""
        dependencies: list[str] = []
        depth, end = 0, call
        while end < len(s.tokens):
            depth += (s.text(end) == SwiftSinks.CALL) - (s.text(end) == SwiftSinks.END)
            if depth == 0:
                break
            if depth == 1 and s.text(end + 1) == SwiftSource.COLON:
                if s.text(end) == cls.NAME:
                    name = s.text(end + 2).strip('"')
                elif s.text(end) == cls.PATH:
                    path = s.text(end + 2).strip('"')
                elif s.text(end) == cls.DEPENDENCIES and s.text(end + 2) == cls.LIST:
                    item = end + 3
                    while s.text(item) != cls.LIST_END:
                        if s.text(item) == SwiftSource.DOT and s.text(item + 1) == cls.PRODUCT \
                                and s.text(item + 2) == SwiftSinks.CALL:
                            item = cls._closing(s, item + 2)
                        elif s.text(item) != cls.SEPARATOR:
                            if not s.text(item).startswith('"'):
                                raise ValueError(f"{cls.PACKAGE}: {name or 'a target'} depends on "
                                                 f"{s.text(item)!r}, which is not a target's name")
                            dependencies.append(s.text(item).strip('"'))
                        item += 1
            end += 1
        if not name or not path:
            raise ValueError(f"{cls.PACKAGE}: a target with no name or no path ({name!r}, {path!r})")
        return name, path, tuple(dependencies)

    @staticmethod
    def _closing(s: SwiftSource, call: int) -> int:
        """The token that closes the call opening at `call`."""
        depth, at = 0, call
        while True:
            depth += (s.text(at) == SwiftSinks.CALL) - (s.text(at) == SwiftSinks.END)
            if depth == 0:
                return at
            at += 1

    def _files(self) -> tuple[RepoPath, ...]:
        return tuple(sorted(RepoPath(p.relative_to(REPO).as_posix()) for target in self.targets()
                            for p in (self.VAULT.root / target).rglob("*" + self.SUFFIX)))

    @classmethod
    @functools.cache
    def personal(cls) -> tuple[tuple[str, str], ...]:
        """Every personal Swift type, dotted, with the file that declares it: the Vault's own
        (`PERSONAL_SWIFT`), then each generated model the node says is personal (`GENERATED_SWIFT`)."""
        own = tuple((name, file) for file, names in PERSONAL_SWIFT.items() for name in sorted(names))
        personal = {model.name for model in Personal.load().models}
        declared = cls.source(cls.repo_path(GENERATED_SWIFT)).declared
        generated = tuple((name, GENERATED_SWIFT) for name in sorted(declared)
                          if name.rpartition(".")[0] == GENERATED_NAMESPACE and name.rpartition(".")[2] in personal)
        return own + generated

    def names_personal(self, path: RepoPath) -> bool:
        """Whether a file names a personal type: a top-level one by its name, a nested one dotted
        (`MailWriter.Plan`), or by its own name in the file that declares it."""
        s, here = self.source(path), self.vault_path(path)
        names = [text for _, kind, text in s.tokens if kind is TsToken.NAME]
        dotted = {f"{s.text(at)}.{s.text(at + 2)}" for at in range(len(s.tokens))
                  if s.text(at + 1) == SwiftSource.DOT}
        for name, declared_in in self.personal():
            parts = name.split(".")
            if (len(parts) == 1 and name in names) or ".".join(parts[-2:]) in dotted \
                    or (declared_in == here and parts[-1] in names):
                return True
        return False

    def _holders(self, files: Sequence[RepoPath]) -> tuple[RepoPath, ...]:
        return tuple(p for p in files if self.names_personal(p) or self.vault_path(p) in HOLDS_UNTYPED)

    def _sinks(self, path: RepoPath) -> tuple[Found, ...]:
        return tuple(Found(path=path, site=site, sink=sink, line=line)
                     for sink, line, site in SwiftSinks(self.source(path)).found())

    def _flows(self, layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> Mapping[RepoPath, tuple[Found, ...]]:
        """Each holder's edges less the ones a person read as carrying nothing (`CLEARED`)."""
        out: dict[RepoPath, tuple[Found, ...]] = {}
        for path, found in layer_a.items():
            cleared = {(c.site, c.sink) for c in CLEARED.get(self.vault_path(path), ())}
            if cleared:
                out[path] = tuple(f for f in found if (f.site, f.sink) not in cleared)
        return out

    def _problems(self, files: Sequence[RepoPath], holders: Sequence[RepoPath],
                  layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> tuple[str, ...]:
        return (*self._unclassed(), *self._network(files), *self._untyped(files),
                *self._stale_readings(holders, layer_a))

    def _unclassed(self) -> Iterator[str]:
        """Every type a declaring file declares is classed, and every class names a declared type."""
        for file in sorted(PERSONAL_SWIFT.keys() | NOT_PERSONAL_SWIFT.keys()):
            declared = {d for d in self.source(self.repo_path(file)).declared if d.rsplit(".", 1)[-1] != CODING_KEYS}
            classed = set(PERSONAL_SWIFT.get(file, ())) | set(NOT_PERSONAL_SWIFT.get(file, {}))
            yield from (f"{file}: `{t}` is declared and not classed personal or not" for t in sorted(declared - classed))
            yield from (f"{file}: `{t}` is classed and no longer declared" for t in sorted(classed - declared))
            yield from (f"{file}: `{t}` is classed both ways" for t in sorted(
                set(PERSONAL_SWIFT.get(file, ())) & set(NOT_PERSONAL_SWIFT.get(file, {}))))

    def _network(self, files: Sequence[RepoPath]) -> Iterator[str]:
        """The files that reach the network are exactly `NETWORK_FILES`."""
        reaching = {self.vault_path(p) for p in files
                    if any(sink is Sink.NETWORK for sink, _, _ in SwiftSinks(self.source(p)).found())}
        yield from (f"{f}: reaches the network and is not in NETWORK_FILES" for f in sorted(reaching - NETWORK_FILES.keys()))
        yield from (f"{f}: in NETWORK_FILES and reaches no network" for f in sorted(NETWORK_FILES.keys() - reaching))

    def _untyped(self, files: Sequence[RepoPath]) -> Iterator[str]:
        """A declared holder ships, and names no personal type (else the declaration says nothing)."""
        shipped = {self.vault_path(p): p for p in files}
        for file in sorted(HOLDS_UNTYPED):
            if file not in shipped:
                yield f"{file}: in HOLDS_UNTYPED and not a file the Vault compiles"
            elif self.names_personal(shipped[file]):
                yield f"{file}: in HOLDS_UNTYPED and names a personal type, so it is a holder by its type"

    def _stale_readings(self, holders: Sequence[RepoPath],
                        layer_a: Mapping[RepoPath, tuple[Found, ...]]) -> Iterator[str]:
        """Every hand reading names a holder's function with as many calls of its kind as were read."""
        held = {self.vault_path(p): p for p in holders}
        for file, readings in sorted(CLEARED.items()):
            if file not in held:
                yield f"{file}: read by hand (CLEARED) and not a holder"
                continue
            every = SwiftSinks(self.source(held[file])).calls()
            for c in readings:
                calls = sum(1 for sink, _, site in every if site == c.site and sink is c.sink)
                if calls != c.calls:
                    yield (f"{file} {c.site} [{c.sink}]: {calls} call(s) now, {c.calls} read; read the function "
                           f"again and say what the new ones carry")


#: One fact source per language that has one (plan §5.1).
FACT_SOURCES: Mapping[Language, type[FactSource]] = {Language.PYTHON: PythonFacts,
                                                     Language.TYPESCRIPT: TypeScriptFacts,
                                                     Language.SWIFT: SwiftFacts}
#: The languages with no fact source yet, each with the PR that writes it. Exact both ways with
#: `FACT_SOURCES`; a breach of one of these is declared and reported "not yet scanned". Every
#: language the scan reads has a source since PC5.
NOT_YET_SOURCED: Mapping[Language, str] = {}


class RouteRule:
    """Where each route may be used: the structural check behind it (plan §4.3, §4.4). A row's
    edge whose route does not fit its file and sink is wrong, whatever its sentence says."""
    NODE_REPOSITORIES = "prototypes/node/" + PythonSinks.NODE_REPOSITORIES
    #: The modules that hold a Python end of the pipe (plan §4.6): `TlsServer` and
    #: `AttestedTransport` in `http.py`, `ClientContexts` in `client/channel.py`, and the inference
    #: cell's doors, served by `TlsServer` under the key its evidence names (attested inference §8).
    TLS_ENDS = frozenset({RepoPath("prototypes/node/node/http.py"),
                          RepoPath("prototypes/node/node/client/channel.py"),
                          RepoPath("prototypes/node/inference/http.py")})
    #: Where a sealing call is made or carried: a module that names the node's seal functions.
    SEALS = REPO / "prototypes" / "node" / "node" / "crypto.py"
    SEAL_WORD = "seal"
    #: What a relay carries unopened: the node's sealed wire models (`types.py`).
    SEALED_CARRIERS = frozenset({"SealedEnvelope", "SealedCall", "SealedOutcome"})
    SEALED_SINKS = frozenset({Sink.NETWORK, Sink.BUCKET})
    LOOPBACK = "http://" + NodeLoopback.LOOPBACK + ":"
    #: An outside model is asked only for a file whose owner's device chose it: the node's own work
    #: reads that choice (`ChooseJudge`, kept by this repository) in every turn, and checks the judge
    #: a work named against it before anything is asked (`work.Work.turn`, `Work._judge`).
    CONSENT_READER = REPO / "prototypes" / "node" / "node" / "work.py"
    CONSENT = "JudgeChoiceRepository"
    #: The connectors' delivery reads its address from the connector base, where the default is.
    CONNECTOR_BASE = Deployable.CONNECTORS.root / "_shared" / "connector.py"
    #: The one writer of a connector's own state on the owner's Mac (plan §17, step 4): a
    #: connector's DISK edge is ON_DEVICE only inside it, in the base.
    STATE_WRITER = "StateFile"
    #: The browser's ends of the pipe (plan §4.6): the page's door, which hands its Worker the
    #: question to seal, and the Worker, which seals it and posts its page the answer it opened.
    WEB_DOOR = RepoPath("prototypes/matter-web/lib/node/door.ts")
    WEB_WORKER = RepoPath("prototypes/matter-web/lib/node/worker.ts")
    WEB_SEALS = frozenset({Sink.POST_MESSAGE, Sink.NETWORK})
    #: The owner's Mac is the owner's device, the machine that holds the owner key and seals: what
    #: the Vault keeps on its own disk, in its status log, its settings or keychain, or hands to
    #: another of the owner's processes there, stays on it.
    VAULT_LOCAL = frozenset({Sink.DISK, Sink.LOG, Sink.DEVICE_STORE, Sink.SUBPROCESS})
    #: The Vault's network on the owner's Mac only: a listener bound to the loopback interface.
    VAULT_LOOPBACK = ".ipv4(.loopback)"

    @classmethod
    def _on_device(cls, key: EdgeKey, deployable: Deployable) -> bool:
        said = (REPO / key.path).read_text(encoding="utf-8")
        if deployable is Deployable.WEB:
            # The browser's own console, on the owner's machine, at the browser's ends of the pipe only: nothing
            # uploads it (the post-recovery report of 2026-11-23, W2: the door's line when its Worker broke).
            return key.sink is Sink.LOG and key.path in (cls.WEB_DOOR, cls.WEB_WORKER)
        if deployable is Deployable.VAULT:
            return key.sink in cls.VAULT_LOCAL or (key.sink is Sink.NETWORK and cls.VAULT_LOOPBACK in said)
        if deployable is Deployable.CONNECTORS:
            if key.sink is Sink.DISK:
                return REPO / key.path == cls.CONNECTOR_BASE and key.site.split(".")[0] == cls.STATE_WRITER
            said += cls.CONNECTOR_BASE.read_text(encoding="utf-8")
        return key.sink is Sink.NETWORK and cls.LOOPBACK in said

    @classmethod
    def fits(cls, key: EdgeKey, route: Route) -> bool:
        deployable = PythonFacts.deployable_of(key.path)
        match route:
            case Route.FILE:
                return key.sink is Sink.FILE and key.path.startswith(cls.NODE_REPOSITORIES)
            case Route.ATTESTED_TLS:
                return key.path in cls.TLS_ENDS and key.sink in (Sink.NETWORK, Sink.RESPONSE)
            case Route.SEALED if deployable is Deployable.WEB:
                return key.sink in cls.WEB_SEALS and key.path in (cls.WEB_DOOR, cls.WEB_WORKER)
            case Route.SEALED:
                return key.sink in cls.SEALED_SINKS and bool(cls._seal_names() & cls._names(REPO / key.path))
            case Route.OWNER_SCREEN:
                return key.sink is Sink.POST_MESSAGE and key.path == cls.WEB_WORKER
            case Route.IN_IMAGE:
                NodeLoopback.address()
                return key.sink is Sink.NETWORK and any(key.path.endswith(rel) for rel, _, _ in NodeLoopback.READ)
            case Route.CONSENTED_MODEL:
                NodeOutsideModel.addresses()
                return (deployable is Deployable.NODE and key.sink is Sink.NETWORK
                        and any(key.path.endswith(rel) for rel, _, _ in NodeOutsideModel.READ)
                        and cls.CONSENT in cls._names(cls.CONSENT_READER))
            case Route.ON_DEVICE:
                return cls._on_device(key, deployable)
            case Route.PROVIDER_READ:
                return deployable in (Deployable.CONNECTORS, Deployable.VAULT) and key.sink is Sink.NETWORK
            case Route.AI_AT_SERVER:
                # The minimum server's AI door, which is its own package.
                return key.path.startswith(PythonFacts.AI_DOOR)
            case Route.SERVER_GRANTS:
                return deployable is Deployable.SERVER
            case Route.PAGE_CODE:
                return False

    @classmethod
    @functools.cache
    def _seal_names(cls) -> frozenset[str]:
        """The node's sealing functions and methods, read from `crypto.py`, and its sealed wire
        models: a module that names one makes ciphertext or carries it unopened."""
        tree = ast.parse(cls.SEALS.read_text(encoding="utf-8"))
        return cls.SEALED_CARRIERS | frozenset(
            n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
            and n.name.startswith(cls.SEAL_WORD))

    @staticmethod
    def _names(path: pathlib.Path) -> frozenset[str]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        return frozenset({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
                         | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
                         | {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names})


class Table:
    """The pipe's half of the CASA map: every row's edges, by the file they are in."""

    @staticmethod
    def edges() -> tuple[tuple[RepoPath, Edge], ...]:
        out: list[tuple[RepoPath, Edge]] = []
        for (deployable, module), verdict in SINKS.items():
            path = RepoPath((Deployable(deployable).root / module).relative_to(REPO).as_posix())
            out.extend((path, edge) for edge in verdict.edges)
        return tuple(out)


class Judgement(BaseModel):
    """The judge's findings, each a sentence. Empty lists mean green."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    new: tuple[str, ...] = ()
    stale_rows: tuple[str, ...] = ()
    stale_breaches: tuple[str, ...] = ()
    twice: tuple[str, ...] = ()
    misrouted: tuple[str, ...] = ()
    unsourced: tuple[str, ...] = ()
    undeclared: tuple[str, ...] = ()
    unresolved: tuple[str, ...] = ()
    not_yet_scanned: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not (self.new or self.stale_rows or self.stale_breaches or self.twice or self.misrouted
                    or self.unsourced or self.undeclared or self.unresolved)

    def problems(self) -> Iterator[str]:
        for heading, lines in (("NEW (an edge with no row and no entry)", self.new),
                               ("STALE ROW (a row's edge the scan no longer finds)", self.stale_rows),
                               ("STALE BREACH (fixed: run " + REGENERATE + ")", self.stale_breaches),
                               ("TWICE (allowed and listed)", self.twice),
                               ("MISROUTED (the route does not fit the file and sink)", self.misrouted),
                               ("UNSOURCED (a breach of a language with a source that is not judged, or of "
                                "no language, or of a file that is gone)", self.unsourced),
                               ("UNDECLARED (a source's own declarations and the tree disagree)",
                                self.undeclared),
                               ("UNRESOLVED (a write through a shared method the check cannot judge; it "
                                "never guesses)", self.unresolved)):
            for line in lines:
                yield f"{heading}: {line}"


class PipeJudge:
    """The table, the list and the facts, joined (plan §5.1)."""

    def __init__(self, facts: Sequence[Facts], table: Sequence[tuple[RepoPath, Edge]],
                 listed: NotYetPiped) -> None:
        self.facts, self.table, self.listed = facts, table, listed

    @functools.cached_property
    def found(self) -> frozenset[EdgeKey]:
        return frozenset(f.key for facts in self.facts for f in facts.edges)

    @functools.cached_property
    def scanned(self) -> frozenset[Language]:
        return frozenset(f.language for f in self.facts)

    def _allowed(self, key: EdgeKey) -> list[Edge]:
        return [edge for path, edge in self.table if path == key.path and edge.sink is key.sink and edge.covers(key.site)]

    def _listed(self, key: EdgeKey) -> bool:
        return any(b.covers(key) for b in self.listed.breaches if b.language in self.scanned)

    def judge(self) -> Judgement:
        listed = {b.key: b for b in self.listed.breaches if b.language in self.scanned}
        new, twice = [], []
        for key in sorted(self.found, key=attrgetter("path", "site", "sink")):
            allowed, covered = self._allowed(key), self._listed(key)
            if allowed and covered:
                twice.append(key.described())
            elif not allowed and not covered:
                new.append(key.described())
        stale_rows = [f"{path} {edge.site} [{edge.sink}] ({edge.route})" for path, edge in self.table
                      if not any(k.path == path and k.sink is edge.sink and edge.covers(k.site) for k in self.found)]
        misrouted = [f"{path} {edge.site} [{edge.sink}]: {edge.route} does not fit" for path, edge in self.table
                     if not RouteRule.fits(EdgeKey(path=path, site=edge.site, sink=edge.sink), edge.route)]
        stale_breaches = [k.described() for k in sorted(listed, key=attrgetter("path", "site", "sink"))
                          if not any(listed[k].covers(found) for found in self.found)]
        unsourced, not_yet = [], []
        for breach in self.listed.breaches:
            language = breach.language
            if language in self.scanned:
                continue
            if language is None or language in FACT_SOURCES or language not in NOT_YET_SOURCED \
                    or not (REPO / breach.path).is_file():
                unsourced.append(breach.key.described())
            else:
                not_yet.append(breach.key.described())
        return Judgement(new=tuple(new), stale_rows=tuple(stale_rows), stale_breaches=tuple(stale_breaches),
                         twice=tuple(twice), misrouted=tuple(misrouted), unsourced=tuple(unsourced),
                         undeclared=tuple(p for facts in self.facts for p in facts.problems),
                         unresolved=tuple(u for facts in self.facts for u in facts.unresolved),
                         not_yet_scanned=tuple(not_yet))


class PipeReport(BaseModel):
    """The deterministic summary (plan §6.3): edges by route, every detour edge with its plan,
    every breach with its PR, the personal set's hash. The same bytes for the same tree."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    personal_sha256: str
    files: Mapping[Language, int]
    holders: Mapping[Language, int]
    edges_by_route: Mapping[Route, int]
    detours: tuple[str, ...]
    breaches: tuple[str, ...]
    not_yet_scanned: tuple[str, ...]

    @classmethod
    def of(cls, judge: PipeJudge) -> PipeReport:
        by_route: dict[Route, int] = {route: 0 for route in Route}
        detours: list[str] = []
        for key in sorted(judge.found, key=lambda k: (k.path, k.site, k.sink)):
            for edge in judge._allowed(key)[:1]:
                by_route[edge.route] += 1
                if not edge.route.in_pipe:
                    detours.append(f"{edge.route.detour} {key.described()}: ends with {edge.route.plan}")
        verdict = judge.judge()
        return cls(personal_sha256=hashlib.sha256(PERSONAL.read_bytes()).hexdigest(),
                   files={f.language: len(f.files) for f in judge.facts},
                   holders={f.language: len(f.holders) for f in judge.facts},
                   edges_by_route=by_route, detours=tuple(detours),
                   breaches=tuple(f"{b.key.described()}: {b.what} (ends: {b.ends})"
                                  for b in judge.listed.breaches if b.language in judge.scanned),
                   not_yet_scanned=verdict.not_yet_scanned)

    def render(self) -> str:
        return json.dumps(self.model_dump(mode="json"), indent=1) + "\n"


class Floor:
    """Writing the list: drop what the tree has fixed, and refuse to add or change an entry."""

    @staticmethod
    def write(judge: PipeJudge, path: pathlib.Path = NOT_YET_PIPED) -> tuple[bool, str]:
        verdict = judge.judge()
        if verdict.new:
            return False, "REFUSED: the list only shrinks; these edges are new:\n  " + "\n  ".join(verdict.new)
        stale = set(verdict.stale_breaches)
        kept = tuple(b for b in judge.listed.breaches if b.key.described() not in stale)
        path.write_text(NotYetPiped(breaches=kept).render(), encoding="utf-8")
        return True, f"dropped {len(judge.listed.breaches) - len(kept)}; {len(kept)} remain"


class AtCommit:
    """The report a commit's own check writes over that commit's own tree (plan §6.3): the tree read
    from git (`RepoTree.archive`, each gitlink's tree at its pin; nothing from the working tree),
    checked by the `tools/ci/quality/pii_pipe.py` it holds, run with this interpreter and the web app's
    installed dependencies (the compiler the TypeScript facts run on). The same commit gives the
    same bytes; anyone with the source can regenerate the report an image log entry's
    `source_sha` names, and compare its hash."""
    WEB_MODULES = pathlib.Path("prototypes") / "matter-web" / "node_modules"
    REPORT = "pipe-report.json"

    @classmethod
    def report(cls, sha: str) -> bytes:
        with tempfile.TemporaryDirectory(prefix="pii-pipe-at-") as folder:
            tree = pathlib.Path(folder)
            RepoTree(REPO).archive(sha, tree)
            (tree / cls.WEB_MODULES).symlink_to(REPO / cls.WEB_MODULES, target_is_directory=True)
            out = tree / cls.REPORT
            subprocess.run([sys.executable, *cls.program(tree), "--report", str(out)], cwd=tree,
                           capture_output=True, check=True)
            return out.read_bytes()

    @staticmethod
    def program(tree: pathlib.Path) -> tuple[str, ...]:
        """How a commit's own pipe check is run in the tree archived from it.

        Args:
            tree: the commit's tree, archived into a folder; the check runs with it as the working folder.

        Returns:
            `-m` and the module this file is, when the tree holds it here; at a commit from before the CI tools
            moved into `tools/ci/` (2026-12-02), the path of the script of this name it held in `tools/`.
        """
        here = pathlib.Path(__file__).resolve().relative_to(REPO)
        there = tree / here
        if there.is_file():
            dotted = ".".join(here.with_suffix("").parts)
            return ("-m", dotted)
        before = tree / "tools" / here.name
        return (str(before),)


class Check:
    """The command line."""

    @staticmethod
    def judge() -> PipeJudge:
        facts = [FACT_SOURCES[language]().facts() for language in FACT_SOURCES]
        return PipeJudge(facts, Table.edges(), NotYetPiped.load())

    @classmethod
    def main(cls, argv: Sequence[str] | None = None) -> int:
        ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
        what = ap.add_mutually_exclusive_group(required=True)
        what.add_argument("--check", action="store_true", help="judge the tree; non-zero when it is not green")
        what.add_argument("--report", type=pathlib.Path, help="write the report here")
        what.add_argument("--write", action="store_true", help="drop fixed breaches; refuses to add one")
        ap.add_argument("--at", metavar="SHA", help="with --report: the report that commit's own check writes over "
                                                    "its own tree, read from git")
        args = ap.parse_args(argv)
        if args.at is not None:
            if args.report is None:
                ap.error("--at goes with --report")
            args.report.write_bytes(AtCommit.report(args.at))
            print(f"wrote {args.report} for {args.at}")
            return 0
        judge = cls.judge()
        if args.write:
            ok, said = Floor.write(judge)
            print(said)
            return 0 if ok else 1
        if args.report is not None:
            args.report.write_text(PipeReport.of(judge).render(), encoding="utf-8")
            print(f"wrote {args.report}")
            return 0
        verdict = judge.judge()
        for line in verdict.problems():
            print(line)
        for line in verdict.not_yet_scanned:
            print(f"declared, not yet scanned: {line}")
        print(f"{sum(len(f.edges) for f in judge.facts)} sink calls in {sum(len(f.holders) for f in judge.facts)} "
              f"holders; {len(judge.found)} edges; {len(judge.listed.breaches)} breaches listed")
        return 0 if verdict.ok else 1


if __name__ == "__main__":
    sys.exit(Check.main())
