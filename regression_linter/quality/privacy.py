"""PRIVACY: where a person's data can leave a process, and which of those places a personal value reaches.

    python -m regression_linter.quality.privacy [ROOT]

A repository names its personal data (`[tool.regression-linter.privacy]`, `PrivacySettings`): the file of its
personal models, and its groups of files, each read on its own, by language. The part reads each group's files, and
prints, as data, every place a value can leave a process (a sink call, `Sink`), the files that hold a personal type,
and, where the group's types can be followed, which sink calls a personal value reaches. It judges nothing: which
edges a repository allows, which it lists as breaches, and which files it reads by hand are its own, held against
this data in its own record.

WHAT IS PRINTED (`Fact`), each keyed with no line, so that a key holds while the lines above it move:

  * `privacy.files`, each file read, and `privacy.holders`, each that holds a personal type;
  * `privacy.sink_calls`: every sink call in every file read, holder or not, keyed `path::site::sink`, the site being
    the function or type around it (`Class.method`, or `<module>`), and a second call of one key `#2`;
  * `privacy.carried`: those a personal value reaches, in each group whose types are followed (Python, by their
    annotations; TypeScript, by the compiler's types). Swift's types are not followed: its sink calls are all it has;
  * `privacy.personal_types`, the personal types each file declares, and `privacy.declared_types`, every type
    declared in a file that declares one;
  * `privacy.unkept_fields`: each field of a record that must hold nothing personal (`RecordFamily`) that is not kept;
  * `privacy.unresolved`: each write through a method a repository shares, which this cannot bind (`SharedWrites`);
  * `privacy.unreadable`: each Swift file, or Swift package manifest, this cannot read.

PYTHON (`PythonReading`). By the syntax tree, never importing. A sink call (`PythonSinks`): a call into a network
library through any spelling of its import, a client handed in (`InjectedClient`, httpx's), a library that opens its
own connection when imported (`transports`); a program started; a log line (a logger's level method, `print`, a write
on standard output or error, a typed line's method, `logs`); a response a route or a function that returns one hands
back; a file opened to write, a path written, a temporary file, a database file opened; an object written to a store
(`Bucket`); and, in a repository module (`Tables.repositories`), a session write, a statement that inserts or updates
(`insert(Row)`, `update(Row)`), or a call of the repository library's writing methods, each a write to the sink of the
tables the module imports. A file HOLDS personal data when it defines a personal type, imports one from the module
that defines it, or names one through that module.

Which sink calls a personal value reaches (`Flow`), by declared types, one function at a time: a parameter declared
as a personal type (a container of one, a base of one) is personal, and so is what a call returns when its callee,
read from its own module, declares one, or when it is a statement writing a personal table, as that table's class
would; a personal field of a personal value is personal and a kept one is not; anything built from a personal value
is personal, unless a sanitiser made it or its callee declares a kept type; an instance attribute a method assigns a
personal value is personal class-wide. What it cannot see: a value passed through a module-level variable, and a
callback called later with what it was registered with. A WRITE THROUGH A SHARED METHOD (`SharedWrites`), a
repository's method written over a type variable, is the calling repository's: each call of one in a concrete
repository's own method is a write on its own line, carried when what the shared method writes, with each type
variable read as the class the caller binds, is personal; one it cannot bind is printed as unresolved, never guessed.

TYPESCRIPT (`TypeScriptReading`). By the project's own TypeScript compiler, run with `node` in the group's folder
(`privacy_facts.mjs`, shipped beside this module): one program over the group's files, and its checker's types. A
file the repository leaves out is never opened, even where another imports it. A sink call: `fetch`, a socket, a
request, a beacon; `console`; the browser's storage and an IndexedDB store's writes; `postMessage`. A type is personal
when the generated file names it for a personal model, or holds one.

SWIFT (`SwiftReading`). By tokens: each call placed in the innermost type, extension, function or computed property
around it. A sink call: a network type named or a session's task or send started; `Process`; a log call or a call on a
`Logger` the file binds; a file written, a handle opened to write, a database opened for writing; a defaults write and
the device's stores. A file holds personal data when it names a personal type: one the settings declare, or one
Apple's OpenAPI generator declares for a personal model (`SWIFT.generated_sets`). A package's files are its shipped
targets': each executable target, and every target it depends on.
"""
from __future__ import annotations

import ast
import collections
import functools
import json
import pathlib
import subprocess
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum
from operator import attrgetter
from types import MappingProxyType
from typing import ClassVar, Generic, TypeVar, final

from pydantic import ConfigDict, ValidationError

from regression_linter.metrics import NOT_JUDGED, TAINTED_OBJECT_PROPAGATION, Antipattern, Better, Metric
from regression_linter.quality.area import Area, Instance, Measured, Tree, Unreadable
from regression_linter.quality.floor_record import Frozen
from regression_linter.quality.structure_ratchet import TS_TOKEN, TsToken
from regression_linter.quality.table import (Annotations, BadSettings, PrivacySettings, PythonGroup, Sink,
                                              SwiftGroup, TypeScriptGroup)
from regression_linter.readers.languages import Language
from regression_linter.settings import ANNOTATIONS, PYTHON, REGEXES, SWIFT

#: What a site outside every function and type is named.
MODULE = REGEXES.module_scope
#: What a key's parts are joined with, as the regex sites' are.
JOINED = "::"
#: What tells a second instance of one key from the first: `key#2`.
SECOND = "#"
#: A function of Python's syntax.
Function = ast.FunctionDef | ast.AsyncFunctionDef
#: A comprehension of Python's syntax.
Comprehension = ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp
#: The settings' group of one language, which its reading lists and reads.
G = TypeVar("G", PythonGroup, TypeScriptGroup, SwiftGroup)


# ── the closed sets: every word the scan decides by, each another library's or language's where it says so ──────────
class Dot(StrEnum):
    """What a dotted name's parts are joined with, in every language read (`pkg.mod.Class`, `Outer.Inner`), and what
    ends a record field's name where its annotation is written after it (`Record.field: str`)."""
    DOT = "."
    COLON = ":"


class NetworkModule(StrEnum):
    """The libraries a call into which opens a connection, through any spelling of their import: requests's, httpx's,
    the standard library's `urllib.request` and `http.client`, and aiohttp's."""
    REQUESTS = "requests"
    HTTPX = "httpx"
    URLLIB_REQUEST = "urllib.request"
    HTTP_CLIENT = "http.client"
    AIOHTTP = "aiohttp"


class HttpxClient(StrEnum):
    """httpx's clients: a module that takes one as a parameter sends through it."""
    CLIENT = "Client"
    ASYNC_CLIENT = "AsyncClient"


class HttpxVerb(StrEnum):
    """httpx's client methods that send a request."""
    GET = "get"
    POST = "post"
    PUT = "put"
    PATCH = "patch"
    DELETE = "delete"
    HEAD = "head"
    OPTIONS = "options"
    REQUEST = "request"
    SEND = "send"
    STREAM = "stream"


class StandardModule(StrEnum):
    """The standard library's modules whose calls the scan reads by the module's name: `subprocess` starts a program,
    any call of `tempfile` makes a file on disk, and `sqlite3` opens a database."""
    SUBPROCESS = "subprocess"
    TEMPFILE = "tempfile"
    SQLITE3 = "sqlite3"


class SubprocessCall(StrEnum):
    """The standard library's `subprocess` functions that start a program."""
    RUN = "run"
    POPEN = "Popen"
    CALL = "call"
    CHECK_OUTPUT = "check_output"
    CHECK_CALL = "check_call"


class Sqlite(StrEnum):
    """The standard library's `sqlite3`: the call that opens a database, and its name for one held in memory, which
    touches no disk."""
    CONNECT = "connect"
    IN_MEMORY = ":memory:"


class LoggerName(StrEnum):
    """The names a module's logger has with no binding of its own: the standard library's module, and the two names
    a logger is most often bound to."""
    LOG = "log"
    LOGGER = "logger"
    LOGGING = "logging"


class LoggerMaker(StrEnum):
    """The calls that make a logger: the standard library's `logging.getLogger`, and structlog's `get_logger`. A
    name assigned one is a logger."""
    GET_LOGGER = "getLogger"
    STRUCTLOG = "get_logger"


class LogLevel(StrEnum):
    """The level methods a logger writes a line by, the standard library's and structlog's."""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    EXCEPTION = "exception"
    CRITICAL = "critical"
    WARN = "warn"
    LOG = "log"


class Console(StrEnum):
    """Python's console: the builtin `print`, and the method that writes on a stream."""
    PRINT = "print"
    WRITE = "write"


class Stream(StrEnum):
    """The standard library's streams to the console (`sys.stdout`, `sys.stderr`)."""
    STDOUT = "stdout"
    STDERR = "stderr"


class PathWrite(StrEnum):
    """The standard library's `pathlib` methods that write a file."""
    WRITE_TEXT = "write_text"
    WRITE_BYTES = "write_bytes"


class Opening(StrEnum):
    """The builtin `open`, and its keyword for the mode."""
    OPEN = "open"
    MODE = "mode"


class OpenMode(StrEnum):
    """The letters of a mode that open a file to write it (the builtin `open`'s)."""
    WRITE = "w"
    APPEND = "a"
    CREATE = "x"
    UPDATE = "+"


class Reflection(StrEnum):
    """The builtin that reaches an attribute by a name computed at run time: `getattr(requests, verb)`."""
    GETATTR = "getattr"


class Response(StrEnum):
    """Starlette's responses (FastAPI's too): a function that returns one is answering a request."""
    RESPONSE = "Response"
    JSON = "JSONResponse"
    STREAMING = "StreamingResponse"
    HTML = "HTMLResponse"
    PLAIN_TEXT = "PlainTextResponse"
    FILE = "FileResponse"
    REDIRECT = "RedirectResponse"


class SessionWrite(StrEnum):
    """SQLAlchemy's session methods that write a row: one added, merged or deleted."""
    ADD = "add"
    ADD_ALL = "add_all"
    MERGE = "merge"
    DELETE = "delete"
    BULK_SAVE = "bulk_save_objects"


class Statement(StrEnum):
    """SQLAlchemy's statements that write rows of the table they name, handed no row object: `insert(Row)` or
    `insert(Row.__table__)` (a dialect's too, whose `on_conflict_do_update` makes it an upsert) and `update(Row)`. A
    delete statement writes no row."""
    INSERT = "insert"
    UPDATE = "update"


class Mapped(StrEnum):
    """SQLAlchemy's name for a mapped class's table (`Row.__table__`)."""
    TABLE = "__table__"


class RepositoryWord(StrEnum):
    """advanced_alchemy's attribute a concrete repository declares the table it owns with."""
    MODEL_TYPE = "model_type"


class Sanitizer(StrEnum):
    """Python's builtins whose result says nothing of what they are handed: a length, a truth value, a type, an
    identity."""
    LEN = "len"
    BOOL = "bool"
    TYPE = "type"
    ISINSTANCE = "isinstance"
    ISSUBCLASS = "issubclass"
    HASATTR = "hasattr"
    ID = "id"


class Wrapper(StrEnum):
    """What an annotation is looked through to the type it holds: Python's containers, `typing`'s and
    `collections.abc`'s, and SQLAlchemy's `Mapped`."""
    TUPLE = "tuple"
    LIST = "list"
    SET = "set"
    FROZENSET = "frozenset"
    DICT = "dict"
    TYPE = "type"
    ANNOTATED = "typing.Annotated"
    CLASS_VAR = "typing.ClassVar"
    OPTIONAL = "typing.Optional"
    SEQUENCE = "collections.abc.Sequence"
    MAPPING = "collections.abc.Mapping"
    ITERATOR = "collections.abc.Iterator"
    ITERABLE = "collections.abc.Iterable"
    AWAITABLE = "collections.abc.Awaitable"
    ASYNC_ITERATOR = "collections.abc.AsyncIterator"
    MAPPED = "sqlalchemy.orm.Mapped"


class KeptBuiltin(StrEnum):
    """Python's builtins whose values cannot carry a person's words: a number, a truth value."""
    INT = "int"
    BOOL = "bool"


class KeptBase(StrEnum):
    """The standard library's closed sets: a member of one is never a person's words."""
    STR_ENUM = "enum.StrEnum"
    INT_ENUM = "enum.IntEnum"


class Untyped(StrEnum):
    """What says nothing of what it holds: `typing.Any`, and the builtin `object`."""
    ANY = "typing.Any"
    OBJECT = "object"


class ForeignText(StrEnum):
    """Python's text: where a group's annotations are not trusted, a parameter of it may be anyone's words."""
    STR = "str"
    BYTES = "bytes"


class Own(StrEnum):
    """What a method's first parameter is called: its instance, or its class."""
    SELF = "self"
    CLS = "cls"


class Receiver(StrEnum):
    """What a method of the same instance is called through: the instance, or `super()`."""
    SELF = "self"
    SUPER = "super"


class TypeVariable(StrEnum):
    """`typing`'s names for a generic class's parameters and for a type variable."""
    GENERIC = "typing.Generic"
    TYPE_VAR = "typing.TypeVar"


class MethodDecorator(StrEnum):
    """The builtins that make a method take no instance (`staticmethod`) or its class (`classmethod`)."""
    STATIC = "staticmethod"
    CLASS = "classmethod"


class Kind(StrEnum):
    """What a declared type says of a value: personal (a personal type, a container of one, a supertype of one, or
    one that says nothing where nothing is trusted); kept (it cannot carry a person's words: a closed member, an id, a
    number, a truth value); or derived (a type that settles neither, so the value is personal exactly when what it
    was made from is)."""
    PERSONAL = "personal"
    KEPT = "kept"
    DERIVED = "derived"


class Form(StrEnum):
    """How a write through a shared method was found that this cannot judge: a call whose type variables the caller
    does not bind to one class; a shared method named and not called (a bound method kept or passed); a call by a
    shared method's name on a receiver whose class cannot be read; a call made where no concrete repository declares
    the table it owns (`model_type`): in a function, or in a class that declares none, so no table binds it."""
    UNBOUND = "unbound"
    NAMED = "named"
    RECEIVER = "receiver"
    NO_TABLE = "no_table"


class Unread(StrEnum):
    """Why a Swift file is not read: its braces do not pair, its multi-line strings do not pair, or (a package's
    manifest) a target depends on something that is not a target's name, so what ships is not known."""
    BRACES = "braces"
    STRINGS = "strings"
    MANIFEST = "manifest"


class Opener(StrEnum):
    """What a pending Swift declaration opens when its brace comes."""
    TYPE = "type"            # a struct, enum, class or actor: a declared type
    SCOPE = "scope"          # an extension or a protocol: a named scope, not a type of its own
    FUNCTION = "function"    # a function, an initializer or a subscript
    PROPERTY = "property"    # a computed property's body


class SwiftType(StrEnum):
    """Swift's words that declare a type."""
    STRUCT = "struct"
    ENUM = "enum"
    CLASS = "class"
    ACTOR = "actor"


class SwiftScope(StrEnum):
    """Swift's words that open a named scope that is not a type of its own."""
    EXTENSION = "extension"
    PROTOCOL = "protocol"


class SwiftInitializer(StrEnum):
    """Swift's words that declare a function with no name of its own."""
    INIT = "init"
    DEINIT = "deinit"
    SUBSCRIPT = "subscript"


class SwiftKeyword(StrEnum):
    """Swift's words for a function, a variable and a constant."""
    FUNC = "func"
    VAR = "var"
    LET = "let"


class SwiftMark(StrEnum):
    """Swift's punctuation the reader places tokens by."""
    OPEN = "{"
    CLOSE = "}"
    DOT = "."
    COLON = ":"
    ASSIGN = "="
    CALL = "("
    END = ")"
    LIST = "["
    LIST_END = "]"
    SEPARATOR = ","


class SwiftDeclared(StrEnum):
    """What follows an initializer's keyword where it is declared, not called."""
    CALL = "("
    OPTIONAL = "?"
    FORCED = "!"
    BODY = "{"
    GENERIC = "<"


class SwiftNetworkType(StrEnum):
    """Apple's types a value of which builds or holds a network request or connection (Foundation's, Network's)."""
    SESSION = "URLSession"
    REQUEST = "URLRequest"
    CONNECTION = "NWConnection"
    WEB_SOCKET = "URLSessionWebSocketTask"


class SwiftNetworkTask(StrEnum):
    """Foundation's `URLSession` methods that start a task, on any session a function was handed."""
    DATA = "dataTask"
    DOWNLOAD = "downloadTask"
    UPLOAD = "uploadTask"
    WEB_SOCKET = "webSocketTask"
    STREAM = "streamTask"


class SwiftNetworkSend(StrEnum):
    """Foundation's `URLSession` async sends, named by their first argument's label (`SwiftSendLabel`)."""
    DATA = "data"
    BYTES = "bytes"
    UPLOAD = "upload"
    DOWNLOAD = "download"


class SwiftSendLabel(StrEnum):
    """The labels an async send's first argument has: `data(for:)`, `bytes(from:)`."""
    FOR = "for"
    FROM = "from"


class SwiftLogCall(StrEnum):
    """Swift's and Apple's functions that write a line to a log: the console, Foundation's `NSLog`, the unified
    log's `os_log`."""
    PRINT = "print"
    DEBUG_PRINT = "debugPrint"
    NS_LOG = "NSLog"
    OS_LOG = "os_log"


class SwiftApi(StrEnum):
    """Apple's names the Swift sinks read: a program started (Foundation's `Process`), the unified log's `Logger` (a
    call on a name bound to one writes a line), a file written (`write(to:)`, `createFile`), a file handle and the
    starts of its writing initialisers, and a defaults write (`set(_:forKey:)`)."""
    PROCESS = "Process"
    LOGGER = "Logger"
    WRITE = "write"
    CREATE_FILE = "createFile"
    FILE_HANDLE = "FileHandle"
    FOR_WRITING = "forWriting"
    FOR_UPDATING = "forUpdating"
    SET = "set"
    FOR_KEY = "forKey"


class SwiftWriteLabel(StrEnum):
    """The labels of a `write` that writes a file: `write(to:)`, `write(toFile:)`."""
    TO = "to"
    TO_FILE = "toFile"


class SwiftSqlite(StrEnum):
    """SQLite's C calls that open a database, and its flag that opens one to read only, which writes nothing."""
    OPEN = "sqlite3_open"
    OPEN_V2 = "sqlite3_open_v2"
    READ_ONLY = "SQLITE_OPEN_READONLY"


class SwiftDeviceStore(StrEnum):
    """Apple's stores on the device itself: the keychain's writes, the pasteboard, a notification's content."""
    KEYCHAIN_ADD = "SecItemAdd"
    KEYCHAIN_UPDATE = "SecItemUpdate"
    PASTEBOARD = "NSPasteboard"
    NOTIFICATION = "UNMutableNotificationContent"


class SwiftManifest(StrEnum):
    """Swift Package Manager's manifest and its words: a target, an executable target, a target's name, path and
    dependencies, and a product of another package."""
    FILE = "Package.swift"
    TARGET = "target"
    EXECUTABLE = "executableTarget"
    NAME = "name"
    PATH = "path"
    DEPENDENCIES = "dependencies"
    PRODUCT = "product"


class BrowserWord(StrEnum):
    """The browser's names the TypeScript sinks read: the console, `navigator.sendBeacon`, `document.cookie`,
    IndexedDB's object store, `postMessage`, and `Boolean` (a truth value, which carries nothing)."""
    CONSOLE = "console"
    NAVIGATOR = "navigator"
    SEND_BEACON = "sendBeacon"
    COOKIE = "document.cookie"
    OBJECT_STORE = "IDBObjectStore"
    POST_MESSAGE = "postMessage"
    BOOLEAN = "Boolean"


class BrowserNetworkCall(StrEnum):
    """The browser's functions that send a request."""
    FETCH = "fetch"


class BrowserNetworkNew(StrEnum):
    """The browser's classes a new one of which opens a connection."""
    WEB_SOCKET = "WebSocket"
    XML_HTTP_REQUEST = "XMLHttpRequest"
    EVENT_SOURCE = "EventSource"


class BrowserStorage(StrEnum):
    """The browser's stores a call on which keeps what it is handed."""
    LOCAL = "localStorage"
    SESSION = "sessionStorage"
    CACHES = "caches"


class IndexedDbWrite(StrEnum):
    """IndexedDB's object store methods that write a record."""
    PUT = "put"
    ADD = "add"


class Opaque(StrEnum):
    """The properties that say how many, never what: a length, a size."""
    LENGTH = "length"
    SIZE = "size"


class TypeScriptWord(StrEnum):
    """TypeScript's name for a class's constructor, which a site inside one is placed in."""
    CONSTRUCTOR = "constructor"


class Node(StrEnum):
    """The program that runs the TypeScript compiler, and the compiler's package."""
    NODE = "node"
    TYPESCRIPT = "typescript"


class Fact(StrEnum):
    """What the part prints, each as a metric `privacy.<fact>`."""
    FILES = "files"
    HOLDERS = "holders"
    SINK_CALLS = "sink_calls"
    CARRIED = "carried"
    PERSONAL_TYPES = "personal_types"
    DECLARED_TYPES = "declared_types"
    UNKEPT_FIELDS = "unkept_fields"
    UNRESOLVED = "unresolved"
    UNREADABLE = "unreadable"

    @property
    def metric(self) -> Metric:
        """What the number says of itself: the places a personal value reaches, a record that can carry one, a write
        that cannot be followed and a file that cannot be read are judged; the rest give them a scale."""
        match self:
            case Fact.CARRIED:
                return CARRIED
            case Fact.UNKEPT_FIELDS:
                return UNKEPT
            case Fact.UNRESOLVED | Fact.UNREADABLE:
                return UNFOLLOWED
            case Fact.FILES | Fact.HOLDERS | Fact.SINK_CALLS | Fact.PERSONAL_TYPES | Fact.DECLARED_TYPES:
                return NOT_JUDGED


#: A personal value reaching a place it leaves the process.
CARRIED = Metric(
    antipattern=Antipattern.PRIVACY_VIOLATION, source=TAINTED_OBJECT_PROPAGATION, better=Better.LOWER,
    advice="hand the place what it needs that is not the person's: an id, a count, a closed member, ciphertext made "
           "by a sanitiser the settings name; or move the call to the one place the repository allows personal data "
           "to leave by, and keep its record of that place",
    not_a_fix="passing the value through a module-level variable, a callback, or an untyped container the flow does "
              "not follow; declaring its type kept, or adding a sanitiser that keeps its words")
#: A record of a family that must carry nothing personal, with a field that can.
UNKEPT = Metric(
    antipattern=Antipattern.PRIVACY_VIOLATION, source=TAINTED_OBJECT_PROPAGATION, better=Better.LOWER,
    advice="type the field as what it holds that is not a person's words: a closed member, an id, a number",
    not_a_fix="declaring the field's type kept in the settings while it still holds text")
#: A write the scan cannot follow, or a file it cannot read: what it says there it cannot see.
UNFOLLOWED = Metric(
    antipattern=None, source=TAINTED_OBJECT_PROPAGATION, better=Better.LOWER,
    advice="write the shared method's caller so that it binds each type variable to one class of its own, and call "
           "the method through the instance; pair a Swift file's braces and multi-line strings; name each target a "
           "package's target depends on",
    not_a_fix="moving the write outside the repository modules, where it is not read, or leaving a file out of the "
              "group")


# ── the data: what one file gives ───────────────────────────────────────────────────────────────────────────────────
class Found(Frozen):
    """One sink call: its file, the function or type it is in, where it goes, and its line (which no key holds)."""
    path: str
    site: str
    sink: Sink
    line: int

    @property
    def key(self) -> str:
        """Its key: `path::site::sink`."""
        return JOINED.join((self.path, self.site, self.sink))


class Unresolved(Frozen):
    """A write through a shared method this cannot judge: where it is, the shared method, and how it was found."""
    path: str
    site: str
    shared: str
    form: Form
    line: int

    @property
    def key(self) -> str:
        """Its key: `path::site::shared::form`."""
        return JOINED.join((self.path, self.site, self.shared, self.form))


class FileFacts(Frozen):
    """What one file gives: whether it holds a personal type, its sink calls, those a personal value reaches (None
    where its group's types are not followed), the personal types it declares and every type declared beside one,
    each record field it holds that is not kept, each shared write it cannot judge, and why it is unreadable."""
    path: str
    holds: bool
    calls: tuple[Found, ...]
    carried: tuple[Found, ...] | None
    personal: tuple[str, ...] = ()
    declared: tuple[str, ...] = ()
    unkept: tuple[str, ...] = ()
    unresolved: tuple[Unresolved, ...] = ()
    unreadable: tuple[Unread, ...] = ()


class PersonalModel(Frozen):
    """One personal model, as the repository's file of them says it: its name, its module (dotted), and its
    personal and its kept fields. What else the file says of it is not read."""
    model_config = ConfigDict(frozen=True, extra="ignore")
    name: str
    module: str
    personal: tuple[str, ...]
    kept: tuple[str, ...]


class PersonalSet(Frozen):
    """The repository's file of its personal models (`PrivacySettings.personal`). What else it holds is not read."""
    model_config = ConfigDict(frozen=True, extra="ignore")
    models: tuple[PersonalModel, ...]

    @staticmethod
    def read(root: pathlib.Path, path: str) -> PersonalSet:
        """Read the file the settings name.

        Args:
            root: The repository's root.
            path: The file, from the root.

        Returns:
            Its models.

        Raises:
            BadSettings: When there is no such file, or it does not hold models in this shape.
        """
        file = root / path
        if not file.is_file():
            raise BadSettings(f"privacy.personal: no file {path}")
        try:
            return PersonalSet.model_validate_json(file.read_text(encoding="utf-8"))
        except ValidationError as refused:
            raise BadSettings(f"privacy.personal: {path}: {refused}") from refused

    @functools.cached_property
    def by_module(self) -> Mapping[str, frozenset[str]]:
        """Every model's name, by the dotted module that defines it."""
        out: dict[str, set[str]] = collections.defaultdict(set)
        for model in self.models:
            out[model.module].add(model.name)
        return MappingProxyType({module: frozenset(names) for module, names in out.items()})

    @functools.cached_property
    def names(self) -> frozenset[str]:
        """Every model's name."""
        return frozenset(model.name for model in self.models)


class Member:
    """Whether a text is a member's of a closed set: Python 3.11 refuses `text in Closed` for a text that is no
    member, so a closed set is asked by its values."""

    @staticmethod
    @functools.cache
    def values(closed: type[StrEnum]) -> frozenset[str]:
        """The values of a closed set's members.

        Args:
            closed: The set.

        Returns:
            Its members' values.
        """
        return frozenset(member.value for member in closed)

    @staticmethod
    def of(closed: type[StrEnum], text: str | None) -> bool:
        """Whether a text is the value of one of a closed set's members.

        Args:
            closed: The set.
            text: The text; None for none, which is no member.

        Returns:
            Whether it is.
        """
        return text is not None and text in Member.values(closed)


class Keys:
    """A file's instances, each by its key, a second of one key told apart by `#2`, a third by `#3`."""

    @staticmethod
    def numbered(path: str, keys: Sequence[str]) -> list[Instance]:
        """Number the repeated keys of one file.

        Args:
            path: The file.
            keys: Its keys, in the file's order.

        Returns:
            One instance for each.
        """
        seen: collections.Counter[str] = collections.Counter()
        out: list[Instance] = []
        for key in keys:
            seen[key] += 1
            count = seen[key]
            shown = key if count == 1 else f"{key}{SECOND}{count}"
            out.append(Instance(path=path, key=shown))
        return out


# ── Python: where a line is ─────────────────────────────────────────────────────────────────────────────────────────
class Sites:
    """Where a line of a Python module is: the innermost function or class around it, dotted (`Class.method`,
    `outer.inner`), or `MODULE`."""

    def __init__(self, tree: ast.Module) -> None:
        """Read the module's functions and classes.

        Args:
            tree: The module.
        """
        self._spans: list[tuple[int, int, str]] = []
        self._walk(tree, "")

    def _walk(self, node: ast.AST, prefix: str) -> None:
        """Note every function and class under `node`, dotted after `prefix`.

        Args:
            node: Where to start.
            prefix: The dotted name of what holds it, with its dot.
        """
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.ClassDef(name=name):
                    dotted = prefix + name
                    self._spans.append((child.lineno, child.end_lineno or child.lineno, dotted))
                    self._walk(child, dotted + Dot.DOT)
                case _:
                    self._walk(child, prefix)

    def of(self, line: int) -> str:
        """Name the site of a line.

        Args:
            line: The line.

        Returns:
            The innermost function or class whose lines hold it, or `MODULE`.
        """
        inside = [span for span in self._spans if span[0] <= line <= span[1]]
        if not inside:
            return MODULE
        return max(inside, key=Sites.start)[2]

    @staticmethod
    def start(span: tuple[int, int, str]) -> int:
        """A span's first line, by which the innermost is the one that starts last."""
        return span[0]


# ── Python: the sink calls of one module ────────────────────────────────────────────────────────────────────────────
class PythonContext(Frozen):
    """What a Python module's sinks are read with: the settings, the group's typed log methods, the table bases by
    each table's name, and whether the module is a repository module."""
    privacy: PrivacySettings
    logs: frozenset[str]
    tables: Mapping[str, str]
    repository: bool


class PythonSinks:
    """Every sink call in one Python module, by `Sink`, each on its line."""

    def __init__(self, path: str, tree: ast.Module, text: str, context: PythonContext) -> None:
        """Read one module.

        Args:
            path: Its file, from the repository's root.
            tree: Its syntax tree.
            text: Its text.
            context: What its sinks are read with.
        """
        self.path, self.tree, self.text, self.context = path, tree, text, context
        self.sites = Sites(tree)

    def found(self) -> list[tuple[Sink, int]]:
        """Each sink and line with a sink call, sorted, a line once for each sink."""
        return sorted({*self._network(), *self._subprocess(), *self._log(), *self._response(), *self._tables(),
                       *self._disk(), *self._bucket()})

    # ── the network ──
    @functools.cached_property
    def _bindings(self) -> Mapping[str, str]:
        """Local name to dotted module path, for every absolute import: `import urllib.request as _rq` binds `_rq`
        to `urllib.request`; `from urllib.request import urlopen` binds `urlopen` to `urllib.request.urlopen`; a plain
        `import requests` binds `requests`."""
        out: dict[str, str] = {}
        for node in ast.walk(self.tree):
            match node:
                case ast.Import(names=aliases):
                    for alias in aliases:
                        head = alias.name.split(Dot.DOT)[0]
                        out[alias.asname or head] = alias.name if alias.asname else head
                case ast.ImportFrom(module=str() as module, names=aliases, level=0):
                    for alias in aliases:
                        out[alias.asname or alias.name] = f"{module}{Dot.DOT}{alias.name}"
        return MappingProxyType(out)

    @staticmethod
    def dotted(node: ast.AST) -> list[str] | None:
        """`a.b.c` as `["a", "b", "c"]`; None for anything that is not a name and its attributes."""
        parts: list[str] = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            return None
        parts.append(node.id)
        return list(reversed(parts))

    def _resolved(self, node: ast.AST) -> str | None:
        """A dotted name with its head replaced by what the module bound it to; None for no name."""
        parts = PythonSinks.dotted(node)
        if not parts:
            return None
        head = self._bindings.get(parts[0], parts[0])
        return Dot.DOT.join([head, *parts[1:]])

    @staticmethod
    def networked(name: str | None) -> bool:
        """Whether a resolved dotted name is in a network library."""
        return name is not None and any(name == root or name.startswith(root + Dot.DOT) for root in NetworkModule)

    def _network(self) -> Iterator[tuple[Sink, int]]:
        lines = [*self._network_calls(), *self._injected(), *self._handed_httpx(), *self._transports()]
        for line in lines:
            yield Sink.NETWORK, max(line, 1)

    def _network_calls(self) -> Iterator[int]:
        """Every call into a network library, and every `getattr` on one (a name computed at run time)."""
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=func, args=args):
                    if PythonSinks.networked(self._resolved(func)):
                        yield node.lineno
                    if isinstance(func, ast.Name) and func.id == Reflection.GETATTR and args \
                            and PythonSinks.networked(self._resolved(args[0])):
                        yield node.lineno

    def _injected(self) -> Iterator[int]:
        """Every naming of an injected client's method, in a module that defines or imports the client."""
        for client in self.context.privacy.injected:
            holds = any((isinstance(n, ast.ImportFrom) and n.module == client.module
                         and any(a.name in client.clients for a in n.names))
                        or (isinstance(n, ast.ClassDef) and n.name in client.clients) for n in ast.walk(self.tree))
            if holds:
                yield from (n.lineno for n in ast.walk(self.tree)
                            if isinstance(n, ast.Attribute) and n.attr == client.method)

    def _handed_httpx(self) -> Iterator[int]:
        """A request verb called on an attribute of the instance, in a module that takes an httpx client as a
        parameter."""
        handed = any(isinstance(n, ast.arg) and isinstance(n.annotation, ast.Attribute)
                     and isinstance(n.annotation.value, ast.Name) and n.annotation.value.id == NetworkModule.HTTPX
                     and Member.of(HttpxClient, n.annotation.attr) for n in ast.walk(self.tree))
        if not handed:
            return
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Attribute(value=ast.Attribute(value=ast.Name(id=Receiver.SELF)), attr=verb)) \
                        if Member.of(HttpxVerb, verb):
                    yield node.lineno

    def _transports(self) -> Iterator[int]:
        """Every import of a library that opens its own connection, or of anything under it."""
        for node in ast.walk(self.tree):
            match node:
                case ast.Import(names=aliases):
                    names = [a.name for a in aliases]
                case ast.ImportFrom(module=str() as module, names=aliases):
                    names = [module, *(f"{module}{Dot.DOT}{a.name}" for a in aliases)]
                case _:
                    continue
            for name in names:
                if any(name == library or name.startswith(library + Dot.DOT)
                       for library in self.context.privacy.transports):
                    yield node.lineno

    # ── a program started ──
    def _subprocess(self) -> Iterator[tuple[Sink, int]]:
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Attribute(value=ast.Name(id=StandardModule.SUBPROCESS), attr=spawner)) \
                        if Member.of(SubprocessCall, spawner):
                    yield Sink.SUBPROCESS, node.lineno

    # ── a log line ──
    @functools.cached_property
    def loggers(self) -> frozenset[str]:
        """Every name in the module bound to a logger: the defaults, and each name assigned a logger made here."""
        names = set(LoggerName)
        for node in ast.walk(self.tree):
            match node:
                case ast.Assign(targets=targets, value=ast.Call(func=ast.Attribute(attr=maker) | ast.Name(id=maker))) \
                        if Member.of(LoggerMaker, maker):
                    names.update(t.id for t in targets if isinstance(t, ast.Name))
        return frozenset(names)

    def logged(self, call: ast.Call) -> bool:
        """Whether a call is a level method on one of the module's loggers."""
        match call.func:
            case ast.Attribute(attr=level) if Member.of(LogLevel, level):
                parts = PythonSinks.dotted(call.func) or []
                return bool(parts) and parts[0] in self.loggers
        return False

    def _log(self) -> Iterator[tuple[Sink, int]]:
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Attribute(attr=method)) if method in self.context.logs:
                    yield Sink.LOG, node.lineno
                case ast.Call(func=ast.Name(id=Console.PRINT)):
                    yield Sink.LOG, node.lineno
                case ast.Call(func=ast.Attribute(attr=Console.WRITE, value=ast.Attribute(attr=stream))) \
                        if Member.of(Stream, stream):
                    yield Sink.LOG, node.lineno
                case ast.Call() if self.logged(node):
                    yield Sink.LOG, node.lineno

    # ── a response ──
    def _response(self) -> Iterator[tuple[Sink, int]]:
        for node in ast.walk(self.tree):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef() if PythonSinks.answers(node):
                    for inner in ast.walk(node):
                        match inner:
                            case ast.Return(value=ast.expr()):
                                yield Sink.RESPONSE, inner.lineno

    @staticmethod
    def answers(function: Function) -> bool:
        """Whether a function answers a request: a route handler (decorated with a route verb), or a function whose
        return annotation names a response."""
        for decorator in function.decorator_list:
            match decorator:
                case ast.Call(func=ast.Attribute(attr=verb)) if verb in ANNOTATIONS.route_verbs:
                    return True
        if function.returns is None:
            return False
        named = {n.id for n in ast.walk(function.returns) if isinstance(n, ast.Name)}
        return any(Member.of(Response, name) for name in named)

    # ── a table's rows ──
    @functools.cached_property
    def imported(self) -> frozenset[str]:
        """Every name the module imports, and every module it imports from."""
        names: set[str] = set()
        for node in ast.walk(self.tree):
            match node:
                case ast.ImportFrom(module=module, names=aliases):
                    names.update(a.name for a in aliases)
                    names.update({module} if module is not None else set())
                case ast.Import(names=aliases):
                    names.update(a.name for a in aliases)
        return frozenset(names)

    @functools.cached_property
    def table_sink(self) -> Sink | None:
        """Where this module's session writes go: in a repository module, the sink of the first table base, in the
        settings' order, of the tables it imports. None for any other module, or one that imports no table."""
        if not self.context.repository:
            return None
        bases = {self.context.tables[name] for name in self.imported if name in self.context.tables}
        return next((each.sink for each in self.context.privacy.tables.bases if each.base in bases), None)

    @staticmethod
    def called(call: ast.Call) -> str | None:
        """The name `call` calls by: a method's or a function's (`add` in `self.add(row)` and in `add(row)`); None for
        a call of anything else (a subscript, a call's answer)."""
        match call.func:
            case ast.Attribute(attr=name) | ast.Name(id=name):
                return name
        return None

    @functools.cached_property
    def writing(self) -> frozenset[str]:
        """Every name a repository module writes a row by: the session's, the statements', and the library's."""
        return frozenset({*SessionWrite, *Statement, *self.context.privacy.tables.library_writes})

    def writes(self, call: ast.Call) -> bool:
        """Whether `call` is a write as this reads one: a call by a writing name, on anything (`self.add(row)`,
        `self.session.delete(old)`, `update(table)`)."""
        return PythonSinks.called(call) in self.writing

    def _tables(self) -> Iterator[tuple[Sink, int]]:
        sink = self.table_sink
        if sink is None:
            return
        for node in ast.walk(self.tree):
            match node:
                case ast.Call() if self.writes(node):
                    yield sink, node.lineno

    # ── a file ──
    def _disk(self) -> Iterator[tuple[Sink, int]]:
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Name(id=Opening.OPEN)) if PythonSinks.writes_file(node):
                    yield Sink.DISK, node.lineno
                case ast.Call(func=ast.Attribute(attr=name)) if Member.of(PathWrite, name):
                    yield Sink.DISK, node.lineno
                case ast.Call(func=ast.Attribute(value=ast.Name(id=StandardModule.TEMPFILE))):
                    yield Sink.DISK, node.lineno
                case ast.Call(func=ast.Attribute(value=ast.Name(id=StandardModule.SQLITE3), attr=Sqlite.CONNECT),
                              args=args) if not PythonSinks.in_memory(args):
                    yield Sink.DISK, node.lineno

    @staticmethod
    def in_memory(args: Sequence[ast.expr]) -> bool:
        """Whether a database is opened in memory: its first argument is SQLite's name for one."""
        return bool(args) and isinstance(args[0], ast.Constant) and args[0].value == Sqlite.IN_MEMORY

    @staticmethod
    def writes_file(call: ast.Call) -> bool:
        """Whether a call of `open` opens its file to write: its mode, by position or keyword, holds a writing
        letter."""
        modes = [*call.args[1:2], *(k.value for k in call.keywords if k.arg == Opening.MODE)]
        letters = {letter.value for letter in OpenMode}
        return any(isinstance(m, ast.Constant) and isinstance(m.value, str) and bool(set(m.value) & letters)
                   for m in modes)

    # ── an object store ──
    def _bucket(self) -> Iterator[tuple[Sink, int]]:
        for bucket in self.context.privacy.buckets:
            if bucket.store not in self.imported and bucket.store not in self.text:
                continue
            for node in ast.walk(self.tree):
                match node:
                    case ast.Call(func=ast.Attribute(attr=name)) if name in bucket.writes:
                        yield Sink.BUCKET, node.lineno


# ── Python: the types of one group ──────────────────────────────────────────────────────────────────────────────────
class Value(Frozen):
    """What the flow knows of one value: whether it is personal, and the class it is, when known."""
    personal: bool
    of: str | None = None


#: A value that is not personal and of no class known.
PLAIN = Value(personal=False)
#: No type variable read as a class: how layer B reads a function on its own.
UNBOUND: Mapping[str, str] = MappingProxyType({})


class PythonIndex:
    """One group's classes and functions, and those of the groups it reads, read from their syntax trees: what a
    name resolves to, what a function says it returns, and what a type says (`Kind`). How an annotation that says
    nothing is read is the group's (`Annotations`)."""

    def __init__(self, modules: Mapping[str, ast.Module], models: Mapping[str, PersonalModel | None],
                 group: PythonGroup, wrappers: frozenset[str]) -> None:
        """Index the modules.

        Args:
            modules: Each module's syntax tree, by its dotted name.
            models: The personal types by dotted name, each with its personal and kept fields where they are known
                (None: every field is personal).
            group: The group read.
            wrappers: What an annotation is looked through, besides `Wrapper`.
        """
        self.group = group
        self.untrusted = group.annotations is Annotations.UNTRUSTED
        self.wrappers = frozenset({*Wrapper, *wrappers})
        self.untyped = frozenset({*Untyped, *group.untyped})
        self.trees: dict[str, ast.Module] = {}
        self.classes: dict[str, ast.ClassDef] = {}
        self.functions: dict[str, Function] = {}
        for dotted, tree in modules.items():
            self.add(dotted, tree)
        self.models: dict[str, PersonalModel | None] = dict(models)

    def add(self, dotted: str, tree: ast.Module) -> None:
        """Index one module: its tree, its classes and their methods, and its functions.

        Args:
            dotted: Its dotted name.
            tree: Its syntax tree.
        """
        self.trees[dotted] = tree
        self.names.cache_clear()
        for node in tree.body:
            match node:
                case ast.ClassDef(name=name, body=body):
                    self.classes[f"{dotted}.{name}"] = node
                    self.functions.update({f"{dotted}.{name}.{f.name}": f for f in body
                                           if isinstance(f, Function)})
                case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                    self.functions[f"{dotted}.{name}"] = node

    @functools.lru_cache(maxsize=None)
    def names(self, module: str) -> Mapping[str, str]:
        """What each name a module binds at its top resolves to: its own classes, functions and assignments, and
        what it imports, as dotted names (and what its functions import, where nothing is trusted, as a group that
        imports where it uses does).

        Args:
            module: The module, dotted.

        Returns:
            Each name's dotted target.
        """
        out: dict[str, str] = {}
        tree = self.trees[module]
        local = [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)] if self.untrusted else []
        for node in (*local, *tree.body):
            match node:
                case ast.ImportFrom(module=str() as source, names=aliases):
                    out.update({a.asname or a.name: f"{source}.{a.name}" for a in aliases})
                case ast.Import(names=aliases):
                    out.update({a.asname or a.name: a.name for a in aliases})
                case ast.ClassDef(name=name) | ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                    out[name] = f"{module}.{name}"
                case ast.Assign(targets=[ast.Name(id=name)]):
                    out[name] = f"{module}.{name}"
        return MappingProxyType(out)

    def resolve(self, module: str, expr: ast.expr) -> str | None:
        """The dotted name an expression names in `module`: a name, or a module's attribute; None for anything else.

        Args:
            module: The module, dotted.
            expr: The expression.

        Returns:
            Where it is defined, dotted.
        """
        match expr:
            case ast.Name(id=name):
                return self.origin(self.names(module).get(name, name))
            case ast.Attribute(value=value, attr=attr):
                owner = self.resolve(module, value)
                return None if owner is None else f"{owner}.{attr}"
        return None

    def origin(self, dotted: str) -> str:
        """Where a name is defined, through the modules of the index that import it and are imported in turn.

        Args:
            dotted: A dotted name.

        Returns:
            The dotted name of its definition.
        """
        seen: set[str] = set()
        while dotted not in seen:
            seen.add(dotted)
            owner, _, last = dotted.rpartition(Dot.DOT)
            target = self.names(owner).get(last) if owner in self.trees else None
            if target is None or target == dotted:
                break
            dotted = target
        return dotted

    def subclasses(self, bases: frozenset[str]) -> frozenset[str]:
        """`bases`, and every class of the index that descends from one, transitively.

        Args:
            bases: Dotted names.

        Returns:
            Those and their descendants.
        """
        found = set(bases)
        changed = True
        while changed:
            changed = False
            for dotted, node in self.classes.items():
                module = dotted.rsplit(Dot.DOT, 1)[0]
                if dotted not in found and any(self.resolve(module, b) in found for b in node.bases):
                    found.add(dotted)
                    changed = True
        return frozenset(found)

    @functools.cached_property
    def closed(self) -> frozenset[str]:
        """The standard library's closed sets, the names the group keeps, and every class descending from one."""
        return self.subclasses(frozenset({*KeptBase, *self.group.kept}))

    @functools.cached_property
    def kept(self) -> frozenset[str]:
        """Every dotted name whose values are kept: the closed ones (`closed`), each alias of a type that names one,
        every record of a family whose fields are all kept, and the kept builtins."""
        aliases = set(self.aliases(self.closed))
        allowed = frozenset({*self.closed, *aliases, *KeptBuiltin})
        records = {r for family in self.group.records for r in self.records(family.base)
                   if not self.unkept_fields(r, allowed | frozenset(family.scalars))}
        return frozenset({*allowed, *records})

    def aliases(self, closed: frozenset[str]) -> Iterator[str]:
        """Each module-level alias of a type whose subscript names a closed name (`Id = Annotated[str, CONSTRAINT]`).

        Args:
            closed: The closed names.

        Returns:
            Each alias, dotted.
        """
        for module, tree in self.trees.items():
            for node in tree.body:
                match node:
                    case ast.Assign(targets=[ast.Name(id=name)], value=ast.Subscript(slice=ast.Tuple(elts=parts))) \
                            if any(self.resolve(module, part) in closed for part in parts):
                        yield f"{module}.{name}"

    def records(self, base: str) -> frozenset[str]:
        """Every record of a family: the subclasses of its base.

        Args:
            base: The family's base, dotted.

        Returns:
            Its records, the base left out.
        """
        return self.subclasses(frozenset({base})) - {base}

    def unkept_fields(self, record: str, allowed: frozenset[str]) -> list[str]:
        """The fields of a record (its own and its bases') whose annotation is not kept; a class-level constant
        (`ClassVar`) is no field.

        Args:
            record: The record, dotted.
            allowed: What a field may be.

        Returns:
            Each, as `Record.field: annotation`.
        """
        out: list[str] = []
        for module, name, annotation in self.fields_of(record):
            outer = annotation.value if isinstance(annotation, ast.Subscript) else annotation
            if self.resolve(module, outer) == Wrapper.CLASS_VAR:
                continue
            named = [n for n in self._named(module, annotation) if n not in self.wrappers]
            if not named or any(n not in allowed for n in named):
                out.append(f"{record}.{name}: {ast.unparse(annotation)}")
        return out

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
        return frozenset(out - set(KeptBase) - set(self.group.kept))

    def kind(self, module: str, annotation: ast.expr | None, *, parameter: bool = False,
             bound: Mapping[str, str] = UNBOUND) -> tuple[Kind, str | None]:
        """What an annotation in `module` says, and the one class it names, when it names one.

        Args:
            module: The module, dotted.
            annotation: The annotation; None for none.
            parameter: Whether it declares a parameter, where foreign text is personal if nothing is trusted.
            bound: The class each type variable is read as (`SharedWrites`).

        Returns:
            Its kind, and the class it names (None for none, or more than one).
        """
        if annotation is None:
            return (Kind.PERSONAL if self.untrusted else Kind.DERIVED), None
        every = [bound.get(n, n) for n in self._named(module, annotation)]
        named = [n for n in every if n not in self.wrappers]
        if any(n in self.models for n in named):
            return Kind.PERSONAL, next(n for n in named if n in self.models)
        text = frozenset(ForeignText) if parameter and self.untrusted else frozenset()
        if any(n in self.supertypes or n in self.untyped or n in text for n in named):
            return Kind.PERSONAL, None
        if self.untrusted and every and not named:
            return Kind.PERSONAL, None          # a container that names no element type
        if named and all(n in self.kept for n in named):
            return Kind.KEPT, None
        classes = [n for n in named if n in self.classes]
        return Kind.DERIVED, classes[0] if len(classes) == 1 else None

    def _named(self, module: str, expr: ast.expr) -> Iterator[str]:
        """The types an annotation names, looked through containers and unions; an `Annotated`'s metadata and a
        `None` name nothing."""
        match expr:
            case ast.Name() | ast.Attribute():
                dotted = self.resolve(module, expr)
                yield from [] if dotted is None else [dotted]
            case ast.Subscript(value=outer, slice=inner):
                yield from self._named(module, outer)
                parts = inner.elts if isinstance(inner, ast.Tuple) else [inner]
                annotated = self.resolve(module, outer) == Wrapper.ANNOTATED
                for part in parts[:1] if annotated else parts:
                    yield from self._named(module, part)
            case ast.BinOp(left=left, right=right):
                yield from self._named(module, left)
                yield from self._named(module, right)
            case ast.Tuple(elts=parts) | ast.List(elts=parts):
                for part in parts:
                    yield from self._named(module, part)
            case ast.Constant(value=str() as written):
                # A forward reference (`conn: "Reader"`) names what its text names.
                try:
                    yield from self._named(module, ast.parse(written, mode="eval").body)
                except SyntaxError:
                    return

    def module_of(self, dotted: str) -> str:
        """The module that defines a class, a function or a method of the index.

        Args:
            dotted: Its dotted name.

        Returns:
            The longest module of the index its name starts with.
        """
        return next(m for m in sorted(self.trees, key=len, reverse=True) if dotted.startswith(m + Dot.DOT))

    def fields_of(self, of: str) -> Iterator[tuple[str, str, ast.expr]]:
        """Every field class `of` declares, its own first and then its bases', each as (the module it is declared
        in, its name, its annotation).

        Args:
            of: The class, dotted.

        Returns:
            Each field.
        """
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
        """The one class a field of class `of` is declared as, looked up its bases.

        Args:
            of: The class, dotted.
            name: The field.

        Returns:
            That class; None when it names none, or more than one.
        """
        return next((self.kind(module, annotation)[1] for module, field, annotation in self.fields_of(of)
                     if field == name), None)

    def field(self, of: str, name: str) -> bool | None:
        """Whether a field of a personal model is personal (True) or kept (False).

        Args:
            of: The model, dotted.
            name: The field.

        Returns:
            None when the model has no such field (a method, a property), or is no personal model. A model whose
            fields are not known has every field personal.
        """
        if of not in self.models:
            return None
        model = self.models[of]
        if model is None:
            return True
        if name in model.personal:
            return True
        return False if name in model.kept else None


# ── Python: what flows ──────────────────────────────────────────────────────────────────────────────────────────────
class Flow:
    """Which of one module's sink calls a personal value reaches, by declared types, one function at a time."""

    def __init__(self, index: PythonIndex, module: str, sanitizers: frozenset[str],
                 bound: Mapping[str, str] = UNBOUND) -> None:
        """Read one module's instance attributes.

        Args:
            index: The group's index.
            module: The module, dotted.
            sanitizers: The functions whose result says nothing of what they are handed.
            bound: The class each type variable is read as (`SharedWrites.carries`).
        """
        self.index, self.module, self.sanitizers, self.bound = index, module, sanitizers, bound
        self.tree = index.trees[module]
        self.attributes: dict[str, set[str]] = {}
        # Twice: on the second pass, a method read before the one that assigns a personal value to an attribute
        # sees that attribute as personal.
        for _ in range(2):
            self._attributes(self.tree, None, {})

    # ── the values ──
    def value(self, expr: ast.expr | None, env: Mapping[str, Value], owner: str | None) -> Value:
        """What an expression's value is.

        Args:
            expr: The expression; None for none.
            env: What each name holds.
            owner: The class the code is a method of, dotted from the module; None outside one.

        Returns:
            Whether it is personal, and its class where known.
        """
        if expr is None:
            return PLAIN
        match expr:
            case ast.Constant():
                return PLAIN
            case ast.Compare():
                # A comparison is a truth value, as `bool` is: it says nothing of its operands' words.
                return PLAIN
            case ast.Name(id=name):
                return env.get(name, Value(personal=False, of=self.index.resolve(self.module, expr)))
            case ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=attr) if owner is not None:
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
                return PLAIN
        parts = [part for part in ast.iter_child_nodes(expr) if isinstance(part, ast.expr)]
        return Value(personal=any(self.value(part, env, owner).personal for part in parts))

    def _field(self, of: Value, attr: str) -> Value:
        """A field of a value: personal when the value is and the field rule does not keep it, and of the class its
        annotation names, so the field rule applies again one level down."""
        if not of.personal:
            return PLAIN
        if of.of is None:
            return Value(personal=True)
        rule = self.index.field(of.of, attr)
        if rule is None and any(field == attr and self.index.kind(module, annotation)[0] is Kind.KEPT
                                for module, field, annotation in self.index.fields_of(of.of)):
            # No personal model's field, and the class declares it a closed member or an id of ours: the field
            # rule, read from the class's own annotation.
            return PLAIN
        return Value(personal=rule is not False, of=self.index.declared(of.of, attr))

    def _call(self, call: ast.Call, env: Mapping[str, Value], owner: str | None) -> Value:
        inputs = [*call.args, *(k.value for k in call.keywords)]
        receiver = call.func.value if isinstance(call.func, ast.Attribute) else call.func
        # What is called counts as what it is called with: a method of a personal value, or a callable made from
        # one (`getattr(node, name)(req)`).
        fed = any(self.value(a, env, owner).personal for a in inputs) or self.value(receiver, env, owner).personal
        if PythonSinks.called(call) in self.sanitizers:
            return PLAIN
        kind, of = self._returns(call, env, owner)
        match kind:
            case Kind.PERSONAL:
                return Value(personal=True, of=of)
            case Kind.KEPT:
                return PLAIN
            case Kind.DERIVED:
                return Value(personal=fed, of=of)

    def _returns(self, call: ast.Call, env: Mapping[str, Value], owner: str | None) -> tuple[Kind, str | None]:
        """What the callee declares it returns: a class's constructor its class; a function or a method of the index
        its annotation, read from its own module; a statement that writes a table what that table's class would
        make (`_statement`); anything else nothing."""
        callee = self._callee(call.func, env, owner)
        if callee is None:
            return Kind.DERIVED, None
        if callee in self.index.models:
            return Kind.PERSONAL, callee
        if callee in self.index.classes:
            return (Kind.KEPT, None) if callee in self.index.kept else (Kind.DERIVED, callee)
        function = self.index.functions.get(callee)
        if function is None:
            return self._statement(call)
        return self.index.kind(self.index.module_of(callee), function.returns, bound=self.bound)

    def _statement(self, call: ast.Call) -> tuple[Kind, str | None]:
        """Read a call of nothing the index holds as a statement (`Statement`) writing rows of the table its first
        argument names, the class or its `__table__`, resolved by the module's imports: personal where that class is
        a personal model, as its constructor is.

        Args:
            call: A call whose callee the index does not hold: SQLAlchemy's `insert`, a library's method.

        Returns:
            `Kind.PERSONAL` for a statement that writes a personal table, else `Kind.DERIVED`; and no class, as a
            statement is no row of one.
        """
        if not Member.of(Statement, PythonSinks.called(call)) or not call.args:
            return Kind.DERIVED, None
        named = call.args[0]
        match named:
            case ast.Attribute(value=mapped, attr=Mapped.TABLE):
                named = mapped
        table = self.index.resolve(self.module, named)
        return (Kind.PERSONAL, None) if table in self.index.models else (Kind.DERIVED, None)

    def _callee(self, func: ast.expr, env: Mapping[str, Value], owner: str | None) -> str | None:
        match func:
            case ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=attr) if owner is not None:
                return f"{self.module}.{owner}.{attr}"
            case ast.Attribute(value=inner, attr=attr):
                of = self.value(inner, env, owner).of
                if of is not None and f"{of}.{attr}" in self.index.functions:
                    return f"{of}.{attr}"
                return self.index.resolve(self.module, func)
            case ast.Name():
                return self.index.resolve(self.module, func)
        return None

    def _comprehension(self, expr: Comprehension,
                       env: Mapping[str, Value], owner: str | None) -> bool:
        inner = dict(env)
        for generator in expr.generators:
            fed = self.value(generator.iter, inner, owner).personal
            inner.update({n.id: Value(personal=fed) for n in ast.walk(generator.target) if isinstance(n, ast.Name)})
        parts = (expr.key, expr.value) if isinstance(expr, ast.DictComp) else (expr.elt,)
        return any(self.value(part, inner, owner).personal for part in parts)

    # ── the statements ──
    def env(self, function: Function, outer: Mapping[str, Value],
            owner: str | None) -> dict[str, Value]:
        """What each name in `function` holds: its parameters by their annotations, then what its statements assign,
        twice over so a loop's second pass sees its first.

        Args:
            function: The function.
            outer: What the names around it hold.
            owner: The class it is a method of, dotted from the module; None outside one.

        Returns:
            Each name's value.
        """
        env = dict(outer)
        arguments = function.args
        for arg in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg):
            if arg is not None and Member.of(Own, arg.arg) and owner is not None:
                # The instance: personal where nothing is trusted and its class keeps a personal value.
                env[arg.arg] = Value(personal=self._holds(owner))
            elif arg is not None:
                kind, of = self.index.kind(self.module, arg.annotation, parameter=True, bound=self.bound)
                prefix = f"{self.module}."
                held = of is not None and of.startswith(prefix) and self._holds(of.removeprefix(prefix))
                env[arg.arg] = Value(personal=kind is Kind.PERSONAL or held, of=of)
        for _ in range(2):
            self._statements(function.body, env, owner)
        return env

    def _statements(self, body: Sequence[ast.stmt], env: dict[str, Value], owner: str | None) -> None:
        for statement in body:
            match statement:
                case ast.Assign(targets=targets, value=value):
                    self._bind(targets, self.value(value, env, owner), env)
                case ast.AnnAssign(target=target, value=ast.expr() as value):
                    self._bind([target], self.value(value, env, owner), env)
                case ast.AugAssign(target=target, value=value):
                    personal = self.value(value, env, owner).personal or self.value(target, env, owner).personal
                    self._bind([target], Value(personal=personal), env)
                case ast.For(target=target, iter=source) | ast.AsyncFor(target=target, iter=source):
                    self._bind([target], Value(personal=self.value(source, env, owner).personal), env)
                case ast.With(items=items) | ast.AsyncWith(items=items):
                    for item in items:
                        if item.optional_vars is not None:
                            self._bind([item.optional_vars], self.value(item.context_expr, env, owner), env)
                case ast.Try(body=tried, handlers=handlers) | ast.TryStar(body=tried, handlers=handlers):
                    fed = any(self.value(n, env, owner).personal for s in tried for n in ast.walk(s)
                              if isinstance(n, ast.Name))
                    env.update({h.name: Value(personal=self.index.untrusted or (fed and self._renders(h.type)))
                                for h in handlers if h.name is not None})
            nested = isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            for block in (getattr(statement, "body", None), getattr(statement, "orelse", None),
                          getattr(statement, "finalbody", None)):
                if isinstance(block, list) and block and isinstance(block[0], ast.stmt) and not nested:
                    self._statements(block, env, owner)
            for handler in getattr(statement, "handlers", []):
                self._statements(handler.body, env, owner)

    def _holds(self, owner: str) -> bool:
        """Whether an instance of `owner`, a class of this module, holds a personal value: where nothing is trusted,
        and a method of the class assigns one to an attribute."""
        return self.index.untrusted and bool(self.attributes.get(owner))

    def _renders(self, caught: ast.expr | None) -> bool:
        """Whether an exception caught here may carry the input it was raised over: a foreign one may (a validation
        error renders what it refused); one of the index's own carries only what its annotations say."""
        if caught is None:
            return True
        written = caught.elts if isinstance(caught, ast.Tuple) else [caught]
        named = [self.index.resolve(self.module, n) for n in written]
        return any(n not in self.index.classes for n in named)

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
                    self._attributes(child, name if owner is None else f"{owner}.{name}", {})
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    env = self.env(child, outer, owner)
                    for n in ast.walk(child):
                        match n:
                            case ast.Assign(targets=targets, value=value) | ast.AnnAssign(target=targets, value=value) \
                                    if owner is not None and value is not None:
                                assigned = targets if isinstance(targets, list) else [targets]
                                self._assigned(assigned, self.value(value, env, owner).personal, owner)

    def _assigned(self, targets: Sequence[ast.expr], fed: bool, owner: str) -> None:
        """Note each instance attribute a personal value is assigned to (`self.a, self.b = a, b` unpacks one).

        Args:
            targets: What is assigned.
            fed: Whether the value is personal.
            owner: The class, dotted from the module.
        """
        if not fed:
            return
        for target in targets:
            for part in ast.walk(target):
                match part:
                    case ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=attr):
                        self.attributes.setdefault(owner, set()).add(attr)

    # ── the edges ──
    def carries(self, found: Found) -> bool:
        """Whether a personal value reaches the sink call `found` names (`reaches`)."""
        return self.reaches(found.site, found.line)

    def reaches(self, site: str, line: int) -> bool:
        """Whether a personal value reaches the sink call on `line` of the function `site` names: the outermost call
        on its line (a call inside it, `len(message.text)` in a log line, is what the sink is given, not the sink),
        or the value a return on its line answers with.

        Args:
            site: The function, dotted, or `MODULE`.
            line: The line.

        Returns:
            Whether one does.
        """
        scope, env, owner = self._scope(site)
        on_line = [n for n in Flow.own(scope) if getattr(n, "lineno", None) == line]
        if any(isinstance(n, ast.Import | ast.ImportFrom) for n in on_line):
            # A transport taken up where it is imported: what it sends is not followed from the import, so the edge
            # stays.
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
                        # The sink builds a personal value: a provider's client read through, whose every answer is
                        # the person's.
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
        for part in site.split(Dot.DOT):
            node = Flow.named(node, part)
            if isinstance(node, ast.ClassDef):
                owner = part if owner is None else f"{owner}.{part}"
            elif isinstance(node, Function):
                env = self.env(node, env, owner)
        return node, env, owner

    @staticmethod
    def named(scope: ast.AST, name: str) -> ast.AST:
        """The function or class named `name` defined in `scope`: one of its own statements, or one inside a block
        of them (an `if`, a `try`), never inside another function or class.

        Args:
            scope: The module, class or function.
            name: The name.

        Returns:
            Its definition; `scope` itself when there is none, so the site is read as its holder.
        """
        todo = list(ast.iter_child_nodes(scope))
        while todo:
            node = todo.pop(0)
            match node:
                case ast.ClassDef(name=found) | ast.FunctionDef(name=found) | ast.AsyncFunctionDef(name=found):
                    if found == name:
                        return node
                case ast.stmt():
                    todo.extend(ast.iter_child_nodes(node))
        return scope

    @staticmethod
    def own(scope: ast.AST) -> Iterator[ast.AST]:
        """Every node of `scope` outside the functions and classes nested in it."""
        todo = list(ast.iter_child_nodes(scope))
        while todo:
            node = todo.pop()
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
                continue
            yield node
            todo.extend(ast.iter_child_nodes(node))


# ── Python: a write through a method repositories share ─────────────────────────────────────────────────────────────
class NoMethodOrder(Exception):
    """A class whose bases have no order Python could look a method up in (C3): such a tree does not import, and the
    reading will not guess one."""


class Callee(Frozen):
    """What a call's function, or a name, in a repository module reaches: a function of the index, dotted (None for
    anything else), and the class whose hierarchy binds the type variables of the class it is a method of (None for a
    function named directly)."""
    function: str | None
    binder: str | None


class SharedCall(Frozen):
    """A call, in a concrete repository's own method, of a method it shares with other repositories: its line, the
    shared method, the class the call binds each type variable to, and each it does not bind."""
    line: int
    shared: str
    bound: tuple[tuple[str, str], ...]
    unbound: tuple[str, ...]


class SharedWrites:
    """THE WRITES A REPOSITORY MAKES THROUGH A METHOD IT SHARES, read from the source of an index's modules.

    A SHARED WRITING METHOD is a function of a repository module that is written over a type variable (a method of a
    generic class, or a function whose own signature names one) and that writes: a write in its body
    (`PythonSinks.writes`), or a call by the name of another shared writing method, to a fixed point. Its own lines
    name no table.

    ITS WRITE IS ITS CALLER'S. Each call of one in the own methods of a concrete repository (a class of a repository
    module that declares its `model_type`): `self.shared(...)`, `super().shared(...)`, `self._kept.shared(...)` (a
    repository the instance keeps, built by its constructor and assigned nothing else),
    `SomeRepository(...).shared(...)`, or `shared(self, ...)` by its name, is a sink call on its own line, into the module's table sink. It carries what
    its arguments carry, or what the shared method writes with each type variable read as the class the call binds it
    to, read from the class hierarchy; and a parameter declared over a generic class that is handed `self` binds its
    variables as the caller binds that class. It only adds: every sink call found without it is still found.

    UNRESOLVED, never guessed: a call whose type variables the calling repository does not bind to one class of the
    index; a shared writing method kept or passed, called outside a concrete repository's own methods, or called by
    its name on a receiver whose class cannot be read."""

    def __init__(self, index: PythonIndex, repositories: frozenset[str], context: PythonContext) -> None:
        """Read the index as it is when first asked.

        Args:
            index: The group's index.
            repositories: The repository modules, dotted.
            context: What a write is read with.
        """
        self.index, self.repositories, self.context = index, repositories, context
        self.writing_names = frozenset({*SessionWrite, *Statement, *context.privacy.tables.library_writes})
        self._flows: dict[tuple[str, tuple[tuple[str, str], ...]], Flow] = {}

    def writes(self, call: ast.Call) -> bool:
        """Whether a call writes a row, by the name it is called by."""
        return PythonSinks.called(call) in self.writing_names

    # ── the type variables and what binds them ──
    @functools.cached_property
    def type_variables(self) -> frozenset[str]:
        """Every type variable the index's modules declare at their top (`X = TypeVar(...)`), dotted."""
        out: set[str] = set()
        for module, tree in self.index.trees.items():
            for node in tree.body:
                match node:
                    case ast.Assign(targets=[ast.Name(id=name)], value=ast.Call(func=func)) \
                            if self.index.resolve(module, func) == TypeVariable.TYPE_VAR:
                        out.add(f"{module}.{name}")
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
        """A base or an annotation as written in `module`: the class it names, dotted, and its subscript's arguments
        (None for no subscript)."""
        match base:
            case ast.Subscript(value=named, slice=ast.Tuple(elts=arguments)):
                return self.index.resolve(module, named), list(arguments)
            case ast.Subscript(value=named, slice=argument):
                return self.index.resolve(module, named), [argument]
        return self.index.resolve(module, base), None

    def _argument(self, module: str, argument: ast.expr) -> str | None:
        """What a subscript's argument names, dotted: a class or a type variable; None for anything that is not a
        name."""
        match argument:
            case ast.Name() | ast.Attribute():
                return self.index.resolve(module, argument)
        return None

    @functools.cache
    def parameters(self, cls: str) -> tuple[str, ...]:
        """The type variables class `cls` is written over, in order (PEP 484): its `Generic[...]`'s, else the ones its
        bases' subscripts name. Empty: it is not generic.

        Args:
            cls: The class, dotted.

        Returns:
            Its type variables, dotted.
        """
        node, module = self.index.classes[cls], self.index.module_of(cls)
        written = [base for base in node.bases if isinstance(base, ast.Subscript)]
        generic = [base for base in written if self.index.resolve(module, base.value) == TypeVariable.GENERIC]
        return self._variables(module, [base.slice for base in generic or written])

    @staticmethod
    def _bind(out: dict[tuple[str, str], str | None], key: tuple[str, str], value: str | None) -> None:
        """`value` for `key`, or None where `out` holds another for it already."""
        out[key] = value if out.get(key, value) == value else None

    @functools.cache
    def bindings(self, cls: str) -> Mapping[tuple[str, str], str | None]:
        """What class `cls` binds each type variable of each generic class of the index it descends from to, by (that
        class, its type variable): a class or a type variable of `cls`'s own, dotted; None where `cls` names that class
        with no subscript, or with one that is not a name, or two of its bases bind it apart.

        Args:
            cls: The class, dotted.

        Returns:
            Each binding.
        """
        node, module = self.index.classes[cls], self.index.module_of(cls)
        out: dict[tuple[str, str], str | None] = {}
        for base in node.bases:
            ancestor, arguments = self._base(module, base)
            if ancestor is None or ancestor not in self.index.classes:
                continue                      # a library's class, `Generic`, `ABC`: no type variable of the index
            parameters = self.parameters(ancestor)
            here: dict[str, str | None] = dict.fromkeys(parameters)
            if arguments is not None and len(arguments) == len(parameters):
                here = {p: self._argument(module, a) for p, a in zip(parameters, arguments, strict=True)}
            for parameter in parameters:
                SharedWrites._bind(out, (ancestor, parameter), here[parameter])
            for key, value in self.bindings(ancestor).items():
                SharedWrites._bind(out, key, here[value] if value is not None and value in here else value)
        return MappingProxyType(out)

    @functools.cache
    def linear(self, cls: str) -> tuple[str, ...]:
        """`cls` and the classes of the index it descends from, in the order Python looks a method up in (C3); a
        library's classes are left out, their methods being the library's, which are read by name.

        Args:
            cls: The class, dotted.

        Returns:
            The order.

        Raises:
            NoMethodOrder: When there is none.
        """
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
        """The method `name` an instance of `cls` calls, dotted: the first class of the index in its order (after
        `cls` itself, for `super()`) that defines one; None for one only a library defines.

        Args:
            cls: The class, dotted.
            name: The method.
            after: Whether it is looked up from `super()`.

        Returns:
            The method, dotted.
        """
        order = self.linear(cls)[1:] if after else self.linear(cls)
        return next((f"{c}.{name}" for c in order if f"{c}.{name}" in self.index.functions), None)

    # ── the shared writing methods ──
    @functools.cache
    def written_over(self, function: str) -> tuple[str, ...]:
        """The type variables a function of the index is written over: its class's, for a method of a generic class,
        then those its own signature names besides. Empty: it is not generic.

        Args:
            function: The function, dotted.

        Returns:
            Its type variables, dotted.
        """
        node, module = self.index.functions[function], self.index.module_of(function)
        owner = function.rpartition(Dot.DOT)[0]
        own = self.parameters(owner) if owner in self.index.classes else ()
        arguments = node.args
        every = (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg)
        declared = [a.annotation for a in every if a is not None and a.annotation is not None]
        returns = [] if node.returns is None else [node.returns]
        return own + tuple(v for v in self._variables(module, [*declared, *returns]) if v not in own)

    def _calls(self, function: str) -> list[ast.Call]:
        """Every call in a function of the index, the functions nested in it included."""
        return [n for n in ast.walk(self.index.functions[function]) if isinstance(n, ast.Call)]

    def repository(self, dotted: str) -> bool:
        """Whether a module, or a function or class of one, is a repository module's."""
        return any(dotted == module or dotted.startswith(module + Dot.DOT) for module in self.repositories)

    @functools.cached_property
    def writing(self) -> frozenset[str]:
        """Every shared writing method of the index, to a fixed point."""
        generic = {f for f in self.index.functions if self.repository(f) and self.written_over(f)}
        writing = {f for f in generic if any(self.writes(call) for call in self._calls(f))}
        grown = True
        while grown:
            names = {f.rpartition(Dot.DOT)[2] for f in writing}
            more = {f for f in generic - writing if any(PythonSinks.called(call) in names for call in self._calls(f))}
            writing |= more
            grown = bool(more)
        return frozenset(writing)

    @functools.cached_property
    def names(self) -> frozenset[str]:
        """The names the shared writing methods are called by."""
        return frozenset(f.rpartition(Dot.DOT)[2] for f in self.writing)

    # ── where they are called, and what the call binds ──
    def _concrete(self, cls: str) -> bool:
        """Whether `cls` is a concrete repository: it declares the `model_type` whose table it owns."""
        for item in self.index.classes[cls].body:
            match item:
                case ast.Assign(targets=[ast.Name(id=RepositoryWord.MODEL_TYPE)]) \
                        | ast.AnnAssign(target=ast.Name(id=RepositoryWord.MODEL_TYPE), value=ast.expr()):
                    return True
        return False

    def _made(self, module: str, value: ast.expr) -> str | None:
        """The class of the index `value` constructs, dotted; None for anything else."""
        match value:
            case ast.Call(func=made):
                built = self.index.resolve(module, made)
                return built if built is not None and built in self.index.classes else None
        return None

    @functools.cache
    def _kept(self, cls: str) -> Mapping[str, str]:
        """The repositories an instance of `cls` keeps, by name: each assigned in the body of `cls` or of its classes
        by a constructor of one class of the index, and assigned nothing else anywhere there."""
        made: dict[str, list[str | None]] = {}
        stored: dict[str, int] = {}
        for owner in self.linear(cls):
            module = self.index.module_of(owner)
            for node in ast.walk(self.index.classes[owner]):
                match node:
                    case ast.Assign(targets=[ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=name)], value=value) \
                            | ast.AnnAssign(target=ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=name),
                                            value=ast.expr() as value):
                        made.setdefault(name, []).append(self._made(module, value))
                    case ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=name, ctx=ast.Store()):
                        stored[name] = stored.get(name, 0) + 1
        return MappingProxyType({name: classes[0] for name, classes in made.items()
                                 if classes[0] is not None and set(classes) == {classes[0]}
                                 and len(classes) == stored.get(name, 0)})

    def _callee(self, module: str, cls: str | None, named: ast.expr) -> Callee:
        """What `named`, a call's function or a name in `module` (in a method of class `cls`, or outside every class),
        reaches."""
        match named:
            case ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=name) if cls is not None:
                return Callee(function=self.lookup(cls, name), binder=cls)
            case ast.Attribute(value=ast.Call(func=ast.Name(id=Receiver.SUPER)), attr=name) if cls is not None:
                return Callee(function=self.lookup(cls, name, after=True), binder=cls)
            case ast.Attribute(value=ast.Attribute(value=ast.Name(id=Receiver.SELF), attr=held), attr=name) \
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
        """Each argument `call` hands `function`, with its parameter: by position up to the first one unpacked, and by
        keyword. The instance a method is called on is `implicit`, as a class method's class is."""
        node = self.index.functions[function]
        module = self.index.module_of(function)
        decorators = {self.index.resolve(module, d) for d in node.decorator_list}
        positional = [*node.args.posonlyargs, *node.args.args]
        if MethodDecorator.STATIC not in decorators and (implicit or MethodDecorator.CLASS in decorators):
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
        """What handing `self`, an instance of `cls`, to a parameter declared as `annotation` binds: for a generic
        class of the index written with type variables, each variable to what `cls` binds that class's own."""
        declared, arguments = self._base(module, annotation)
        if declared is None or declared not in self.index.classes or arguments is None:
            return
        parameters = self.parameters(declared)
        for parameter, argument in zip(parameters, arguments, strict=False):
            variable = self._argument(module, argument)
            if variable is not None and variable in self.type_variables:
                yield variable, self.bindings(cls).get((declared, parameter))

    def _bound(self, cls: str, call: ast.Call, callee: Callee, function: str) -> SharedCall:
        """The call of the shared writing method `function` on `call`'s line, in a method of the concrete repository
        `cls`, with the class that binds each type variable it is written over. A variable bound to two classes, or
        to anything that is not a class of the index, is unbound."""
        owner = function.rpartition(Dot.DOT)[0]
        offered: list[tuple[str, str | None]] = []
        if callee.binder is not None and owner in self.index.classes:
            held = self.bindings(callee.binder)
            offered += [(v, held.get((owner, v))) for v in self.parameters(owner)]
            offered += [(v, value) for (ancestor, v), value in held.items() if ancestor in self.linear(owner)[1:]]
        module = self.index.module_of(function)
        for parameter, argument in self._passed(function, call, implicit=callee.binder is not None):
            match argument:
                case ast.Name(id=Receiver.SELF) if parameter.annotation is not None:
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

    def _each(self, module: str, cls: str | None, node: ast.AST, calls: list[SharedCall],
              unread: list[tuple[int, str, Form]]) -> None:
        """Every call and every name of a shared writing method in `node`, a statement of `module` (of class `cls`'s
        body, or outside every class): each call in a concrete repository's own method into `calls`, and every other
        into `unread`."""
        read: set[int] = set()
        for call in [n for n in ast.walk(node) if isinstance(n, ast.Call)]:
            callee = self._callee(module, cls, call.func)
            if callee.function is None or callee.function not in self.writing:
                continue
            read.add(id(call.func))
            if cls is not None and self._concrete(cls):
                calls.append(self._bound(cls, call, callee, callee.function))
            else:
                unread.append((call.lineno, callee.function, Form.NO_TABLE))
        for named in [n for n in ast.walk(node) if isinstance(n, ast.Name | ast.Attribute) and id(n) not in read]:
            callee = self._callee(module, cls, named)
            if callee.function is not None and callee.function in self.writing:
                unread.append((named.lineno, callee.function, Form.NAMED))
            elif isinstance(named, ast.Attribute) and named.attr in self.names \
                    and (callee.function is None or callee.function not in self.index.functions):
                unread.append((named.lineno, named.attr, Form.RECEIVER))

    @functools.cache
    def _read(self, module: str) -> tuple[tuple[SharedCall, ...], tuple[tuple[int, str, Form], ...]]:
        """`module`'s calls of shared writing methods in its concrete repositories' own methods, in line order, and
        each place it names one in a form this does not read. A shared writing method's own body is the method's,
        read through each call of it."""
        calls: list[SharedCall] = []
        unread: list[tuple[int, str, Form]] = []
        if module not in self.repositories:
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
        """Each call of a shared writing method in the own methods of `module`'s concrete repositories.

        Args:
            module: The module, dotted.

        Returns:
            Each call, in line order.
        """
        return self._read(module)[0]

    def unresolved(self, module: str, path: str, sites: Sites) -> tuple[Unresolved, ...]:
        """Each write through a shared method in `module` this cannot judge: a call with a type variable it could
        not bind, and each naming of a shared writing method in a form it does not read.

        Args:
            module: The module, dotted.
            path: Its file.
            sites: Where its lines are.

        Returns:
            Each, in line order.
        """
        calls, unread = self._read(module)
        found = [(call.line, call.shared, Form.UNBOUND) for call in calls if call.unbound]
        return tuple(Unresolved(path=path, site=sites.of(line), shared=shared, form=form, line=line)
                     for line, shared, form in sorted([*found, *unread]))

    # ── the sink calls they are, and what they carry ──
    def found(self, module: str, path: str, sinks: PythonSinks) -> tuple[Found, ...]:
        """The sink call each of `module`'s shared writes is: on its call's line, sited in the calling method, into the
        module's table sink. Empty for a module that writes no table.

        Args:
            module: The module, dotted.
            path: Its file.
            sinks: Its sinks.

        Returns:
            Each.
        """
        sink = sinks.table_sink
        if sink is None:
            return ()
        return tuple(Found(path=path, site=sinks.sites.of(call.line), sink=sink, line=call.line)
                     for call in self.calls(module))

    def _flow(self, module: str, bound: tuple[tuple[str, str], ...], sanitizers: frozenset[str]) -> Flow:
        """The flow over `module` with each type variable read as the class `bound` binds it to."""
        key = (module, bound)
        if key not in self._flows:
            self._flows[key] = Flow(self.index, module, sanitizers, MappingProxyType(dict(bound)))
        return self._flows[key]

    def _writes_personal(self, function: str, bound: tuple[tuple[str, str], ...], seen: frozenset[str],
                         sanitizers: frozenset[str]) -> bool:
        """Whether the shared writing method `function` writes a personal value with its type variables read as
        `bound` says: a write of its own, or a call of another shared writing method, that a personal value reaches,
        or another it calls on its instance that does (not one in `seen`, which is being read)."""
        module = self.index.module_of(function)
        owner = function.rpartition(Dot.DOT)[0]
        flow, site = self._flow(module, bound, sanitizers), function.removeprefix(module + Dot.DOT)
        for call in self._calls(function):
            holder = owner if owner in self.index.classes else None
            nested = self._callee(module, holder, call.func).function
            shared = nested is not None and nested in self.writing
            if (self.writes(call) or shared) and flow.reaches(site, call.lineno):
                return True
            if shared and nested is not None and nested not in seen \
                    and self._writes_personal(nested, bound, seen | {function}, sanitizers):
                return True
        return False

    def carries(self, call: SharedCall, sanitizers: frozenset[str]) -> bool:
        """Whether the shared method `call` calls writes a personal value with each type variable read as the class
        `call` binds it to. False for a call with a variable unbound, which is printed, never judged.

        Args:
            call: The call.
            sanitizers: The functions whose result says nothing of what they are handed.

        Returns:
            Whether it does.
        """
        return not call.unbound and self._writes_personal(call.shared, call.bound, frozenset(), sanitizers)

    def carried(self, module: str, found: Found, sanitizers: frozenset[str]) -> bool:
        """Whether `found`, a sink call of `module`, is a write through a shared method that writes its bound table's
        personal rows.

        Args:
            module: The module, dotted.
            found: The sink call.
            sanitizers: The functions whose result says nothing of what they are handed.

        Returns:
            Whether it is. False for any other sink call.
        """
        sinks = {each.sink for each in self.context.privacy.tables.bases}
        return found.sink in sinks and any(self.carries(call, sanitizers) for call in self.calls(module)
                                           if call.line == found.line)


# ── the readers, one for each language ──────────────────────────────────────────────────────────────────────────────
class LanguageReading(ABC, Generic[G]):
    """One language's reading of the part's files: every group of it the settings name, each file of a group read
    into its facts. The shared step (`read`) is written once; a language says which groups are its own and how one
    is read."""
    language: ClassVar[Language]

    @final
    def read(self, tree: Tree, privacy: PrivacySettings) -> Iterator[FileFacts]:
        """Read every group of the language, the repository's personal models read once for them.

        Args:
            tree: The part's tree.
            privacy: The settings.

        Returns:
            Each file's facts, group by group; none where the settings name no group of the language.
        """
        groups = self.groups(privacy)
        if not groups:
            return
        personal = PersonalSet.read(tree.root, privacy.personal)
        for group in groups:
            yield from self.group(tree, privacy, group, personal)

    @abstractmethod
    def groups(self, privacy: PrivacySettings) -> Sequence[G]:
        """The settings' groups of the language.

        Args:
            privacy: The settings.

        Returns:
            Each, in the settings' order.
        """

    @abstractmethod
    def group(self, tree: Tree, privacy: PrivacySettings, group: G, personal: PersonalSet) -> Iterator[FileFacts]:
        """Read one group.

        Args:
            tree: The part's tree.
            privacy: The settings.
            group: The group.
            personal: The repository's personal models.

        Returns:
            Each file's facts.
        """

    @staticmethod
    def under(path: str, folders: Sequence[str]) -> bool:
        """Whether a file is under one of some folders.

        Args:
            path: The file, from the repository's root.
            folders: The folders, from the root, with or without a closing `/`.

        Returns:
            Whether it is.
        """
        return any(path.startswith(folder.rstrip("/") + "/") for folder in folders)


class PythonReading(LanguageReading[PythonGroup]):
    """Python: each group's modules, by their syntax trees."""
    language = Language.PYTHON

    def groups(self, privacy: PrivacySettings) -> Sequence[PythonGroup]:
        """The Python groups."""
        return privacy.python

    def group(self, tree: Tree, privacy: PrivacySettings, group: PythonGroup,
              personal: PersonalSet) -> Iterator[FileFacts]:
        """Read one group's modules, with the group's index (`PythonGroupReading`)."""
        return PythonGroupReading(tree, privacy, group, personal).read()

    @staticmethod
    def members(tree: Tree, group: PythonGroup) -> dict[str, str]:
        """A group's modules: each Python file of the tree under its folders, by its dotted name.

        Args:
            tree: The part's tree.
            group: The group.

        Returns:
            Each file, by the dotted name its imports use.
        """
        files = sorted(p for p in tree.trees if LanguageReading.under(p, group.folders))
        named = collections.Counter(PythonReading.dotted(tree, group.root, p) for p in files)
        out: dict[str, str] = {}
        for path in files:
            dotted = PythonReading.dotted(tree, group.root, path)
            # Two scripts of one name, each on the path from its own folder, are told apart by their paths.
            if named[dotted] > 1:
                relative = pathlib.PurePosixPath(path).relative_to(group.root).with_suffix("")
                dotted = Dot.DOT.join(relative.parts)
            out[dotted] = path
        return out

    @staticmethod
    def dotted(tree: Tree, root: str, path: str) -> str:
        """The dotted name a module is imported by from its group's root: through its package where its top folder
        under the root is one (`pkg/__init__.py` is `pkg`), else by its own name, as a script's folder is on the path.

        Args:
            tree: The tree, which says which folders are packages.
            root: The group's root.
            path: The module's file.

        Returns:
            Its dotted name.
        """
        relative = pathlib.PurePosixPath(path).relative_to(root)
        package = pathlib.PurePosixPath(root, relative.parts[0], PYTHON.package).as_posix()
        if len(relative.parts) == 1 or package not in tree.languages:
            return relative.stem
        named = relative.parent if relative.name == PYTHON.package else relative.with_suffix("")
        return Dot.DOT.join(named.parts)


class PythonGroupReading:
    """One Python group's modules, read with the group's index."""

    def __init__(self, tree: Tree, privacy: PrivacySettings, group: PythonGroup, personal: PersonalSet) -> None:
        """Index the group and the groups it reads.

        Args:
            tree: The part's tree.
            privacy: The settings.
            group: The group.
            personal: The repository's personal models.
        """
        self.tree, self.privacy, self.group, self.personal = tree, privacy, group, personal
        self.own = PythonReading.members(tree, group)
        read = {dotted: path for other in privacy.python if other.name in group.reads
                for dotted, path in PythonReading.members(tree, other).items()}
        modules = {dotted: tree.trees[path] for dotted, path in {**read, **self.own}.items()}
        models: dict[str, PersonalModel | None] = {f"{m.module}.{m.name}": m for m in personal.models if m.personal}
        declared = {name: None for name in (*group.personal_types, *self.named_by(modules))}
        self.index = PythonIndex(modules, {**models, **declared}, group, frozenset(privacy.wrappers))
        self.sanitizers = frozenset({*Sanitizer, *privacy.sanitizers})
        self.tables = PythonGroupReading.table_bases(tree, privacy)
        repositories = frozenset(dotted for dotted, path in self.own.items()
                                 if LanguageReading.under(path, privacy.tables.repositories))
        self.repositories = repositories
        context = self.context(repository=False)
        self.shared = SharedWrites(self.index, repositories, context)
        #: Every personal type by its module, for the holders: the repository's every model, and the group's own.
        held: dict[str, set[str]] = {module: set(names) for module, names in personal.by_module.items()}
        for name in declared:
            module, _, last = name.rpartition(Dot.DOT)
            held.setdefault(module, set()).add(last)
        self.held = MappingProxyType({module: frozenset(names) for module, names in held.items()})

    def named_by(self, modules: Mapping[str, ast.Module]) -> Iterator[str]:
        """Each type the group's classes name in an attribute (`NamedBy`): a provider's client.

        Args:
            modules: The modules of the index.

        Returns:
            Each, as written.
        """
        for named in self.group.named_by:
            for tree in modules.values():
                for node in tree.body:
                    match node:
                        case ast.ClassDef(bases=bases, body=body) \
                                if any(isinstance(b, ast.Name) and b.id == named.base for b in bases):
                            for item in body:
                                match item:
                                    case ast.Assign(targets=[ast.Name(id=attribute)],
                                                    value=ast.Constant(value=str() as client)) \
                                            if attribute == named.attribute:
                                        yield client

    @staticmethod
    def table_bases(tree: Tree, privacy: PrivacySettings) -> Mapping[str, str]:
        """Each table of the repository's models, by the table base it is declared on, read from the syntax trees of
        the modules the settings name and of the modules directly in the folders they name.

        Args:
            tree: The part's tree.
            privacy: The settings.

        Returns:
            Each table's base, by the table's name.
        """
        bases = {each.base for each in privacy.tables.bases}
        named = {entry.rstrip("/") for entry in privacy.tables.models}
        modules = sorted(p for p in tree.trees if p in named or str(pathlib.PurePosixPath(p).parent) in named)
        declared = {node.name: [b.id for b in node.bases if isinstance(b, ast.Name)]
                    for path in modules for node in tree.trees[path].body if isinstance(node, ast.ClassDef)}
        out: dict[str, str] = {}
        for name in declared:
            seen, todo = set(), [name]
            while todo:
                current = todo.pop()
                if current in bases and name not in bases:
                    out[name] = current
                seen.add(current)
                todo.extend(b for b in declared.get(current, []) if b not in seen)
        return MappingProxyType(out)

    def context(self, *, repository: bool) -> PythonContext:
        """What a module's sinks are read with.

        Args:
            repository: Whether the module is a repository module.

        Returns:
            The context.
        """
        return PythonContext(privacy=self.privacy, logs=frozenset(self.group.logs), tables=self.tables,
                             repository=repository)

    def holds(self, module: str, tree: ast.Module) -> bool:
        """Whether a module holds a personal type: it defines one, imports one from the module that defines it, or
        names one through that module.

        Args:
            module: The module, dotted.
            tree: Its syntax tree.

        Returns:
            Whether it does.
        """
        if module in self.held:
            return True
        modules: dict[str, str] = {}
        for node in ast.walk(tree):
            match node:
                case ast.ImportFrom(module=str() as source, names=aliases):
                    if any(a.name in self.held.get(source, frozenset()) for a in aliases):
                        return True
                    modules.update({a.asname or a.name: f"{source}.{a.name}" for a in aliases})
                case ast.Import(names=aliases):
                    modules.update({a.asname or a.name: a.name for a in aliases})
                case ast.Attribute(value=ast.Name(id=owner), attr=name) \
                        if name in self.held.get(modules.get(owner, ""), frozenset()):
                    return True
        return False

    def read(self) -> Iterator[FileFacts]:
        """Read each of the group's own modules.

        Returns:
            Each one's facts.
        """
        for module, path in self.own.items():
            yield self.module(module, path)

    def module(self, module: str, path: str) -> FileFacts:
        """Read one module.

        Args:
            module: Its dotted name.
            path: Its file.

        Returns:
            Its facts.
        """
        tree = self.tree.trees[path]
        repository = module in self.repositories
        sinks = PythonSinks(path, tree, self.tree.texts[path], self.context(repository=repository))
        own = [Found(path=path, site=sinks.sites.of(line), sink=sink, line=line) for sink, line in sinks.found()]
        shared = self.shared.found(module, path, sinks)
        calls = [*own, *(found for found in shared if found not in own)]
        carried: list[Found] = []
        if calls:
            flow = Flow(self.index, module, self.sanitizers)
            carried = [f for f in calls
                       if flow.carries(f) or (repository and self.shared.carried(module, f, self.sanitizers))]
        personal = sorted(name.rpartition(Dot.DOT)[2] for name in self.index.models
                          if name.rpartition(Dot.DOT)[0] == module)
        declared = sorted(node.name for node in tree.body if isinstance(node, ast.ClassDef)) if personal else []
        unkept = [field for family in self.group.records for record in sorted(self.index.records(family.base))
                  if self.index.module_of(record) == module
                  for field in self.index.unkept_fields(record, self.index.kept | frozenset(family.scalars))]
        ordered = attrgetter("line", "sink", "site")
        return FileFacts(path=path, holds=self.holds(module, tree), calls=tuple(sorted(calls, key=ordered)),
                         carried=tuple(sorted(carried, key=ordered)), personal=tuple(personal),
                         declared=tuple(declared), unkept=tuple(PythonGroupReading.unqualified(module, unkept)),
                         unresolved=self.shared.unresolved(module, path, sinks.sites))

    @staticmethod
    def unqualified(module: str, fields: Sequence[str]) -> list[str]:
        """Name each field of a record by its class within the module, not the module (`Record.field`).

        Args:
            module: The module, dotted.
            fields: Each field, as `module.Record.field: annotation`.

        Returns:
            Each, as `Record.field`.
        """
        return [field.removeprefix(module + Dot.DOT).partition(Dot.COLON)[0] for field in fields]


# ── Swift ───────────────────────────────────────────────────────────────────────────────────────────────────────────
class SwiftUnreadable(Exception):
    """A Swift file the reader cannot follow: its braces or its multi-line strings do not pair up. Loud, because a
    file whose sites the reader misplaces is a file whose edges it would misname."""

    def __init__(self, why: Unread) -> None:
        """Say why.

        Args:
            why: The reason.
        """
        super().__init__(why)
        self.why = why


class SwiftSource:
    """One Swift file, read by the one tokenizer TypeScript and Swift are read by (`TS_TOKEN`), so comments and
    strings are never read as code. Swift's multi-line strings, which that tokenizer reads only where they pair, are
    blanked first, keeping their lines. Every token is placed in its site: the innermost type, extension, function,
    initializer or computed property around it, dotted (`Writer.Plan`, `Model.start`), or `MODULE`; a function's
    signature is its own. The types the file declares are read the same way, dotted by nesting."""

    def __init__(self, text: str) -> None:
        """Read one file.

        Args:
            text: Its text.

        Raises:
            SwiftUnreadable: When its braces or its multi-line strings do not pair up.
        """
        self.tokens: list[tuple[int, TsToken, str]] = []
        row = 1
        for m in TS_TOKEN.finditer(SwiftSource.blanked(text)):
            kind = TsToken(m.lastgroup)
            if kind not in (TsToken.COMMENT, TsToken.SPACE):
                self.tokens.append((row, kind, m.group()))
            row += m.group().count("\n")
        self.sites: list[str] = []
        self.declared: list[str] = []
        self._place()

    @staticmethod
    def blanked(text: str) -> str:
        """The text with every multi-line string's body blanked to its newlines.

        Args:
            text: The file's text.

        Returns:
            The text, its lines where they were.

        Raises:
            SwiftUnreadable: When its multi-line strings do not pair up.
        """
        parts = text.split(SWIFT.block_string)
        if len(parts) % 2 == 0:
            raise SwiftUnreadable(Unread.STRINGS)
        out = [parts[0]]
        for body, after in zip(parts[1::2], parts[2::2], strict=True):
            out.append('""' + "\n" * body.count("\n") + after)
        return "".join(out)

    def text(self, at: int) -> str:
        """The text of token `at`; empty past either end."""
        return self.tokens[at][2] if 0 <= at < len(self.tokens) else ""

    def kind(self, at: int) -> TsToken | None:
        """The kind of token `at`; None past either end."""
        return self.tokens[at][1] if 0 <= at < len(self.tokens) else None

    def _name_at(self, at: int) -> str | None:
        """A name, dotted if it is written dotted (`Writer.Plan`), starting at token `at`."""
        if self.kind(at) is not TsToken.NAME:
            return None
        parts = [self.text(at)]
        while self.text(at + 1) == SwiftMark.DOT and self.kind(at + 2) is TsToken.NAME:
            parts.append(self.text(at + 2))
            at += 2
        return Dot.DOT.join(parts)

    def _place(self) -> None:
        stack: list[tuple[str | None, Opener | None]] = []
        pending: tuple[str, Opener] | None = None
        for at, (_, kind, text) in enumerate(self.tokens):
            before, after = self.text(at - 1), self.text(at + 1)
            match kind, text:
                case TsToken.NEWLINE, _:
                    pending = None if pending is not None and pending[1] is Opener.PROPERTY else pending
                case TsToken.NAME, _ if before == SwiftMark.DOT:
                    pass
                case TsToken.NAME, _ if Member.of(SwiftType, text) or Member.of(SwiftScope, text):
                    name = self._name_at(at + 1)
                    opener = Opener.TYPE if Member.of(SwiftType, text) else Opener.SCOPE
                    pending = (name, opener) if name is not None else pending
                case TsToken.NAME, SwiftKeyword.FUNC:
                    pending = (after, Opener.FUNCTION)
                case TsToken.NAME, _ if Member.of(SwiftInitializer, text) and Member.of(SwiftDeclared, after):
                    pending = (text, Opener.FUNCTION)
                case TsToken.NAME, SwiftKeyword.VAR if self.kind(at + 1) is TsToken.NAME \
                        and self.text(at + 2) == SwiftMark.COLON:
                    pending = (after, Opener.PROPERTY)
                case TsToken.OP, SwiftMark.ASSIGN if pending is not None and pending[1] is Opener.PROPERTY:
                    pending = None
                case TsToken.OP, SwiftMark.OPEN:
                    stack.append(pending if pending is not None else (None, None))
                    if pending is not None and pending[1] is Opener.TYPE:
                        self.declared.append(SwiftSource.dotted(stack))
                    pending = None
                case TsToken.OP, SwiftMark.CLOSE:
                    if not stack:
                        raise SwiftUnreadable(Unread.BRACES)
                    stack.pop()
            signature = [pending] if pending is not None and pending[1] is Opener.FUNCTION else []
            self.sites.append(SwiftSource.dotted([*stack, *signature]))
        if stack:
            raise SwiftUnreadable(Unread.BRACES)

    @staticmethod
    def dotted(stack: Sequence[tuple[str | None, Opener | None]]) -> str:
        """The site a stack of openers names: their names, dotted, or `MODULE`."""
        names = [name for name, _ in stack if name is not None]
        return Dot.DOT.join(names) if names else MODULE


class SwiftSinks:
    """Every sink call in one Swift file, by `Sink`, each with the site it is in."""

    def __init__(self, source: SwiftSource, logs: frozenset[str]) -> None:
        """Read one file's sinks.

        Args:
            source: The file.
            logs: The functions whose call writes a log line, besides the language's own.
        """
        self.source = source
        self.log_calls = frozenset({*SwiftLogCall, *logs})
        self.loggers = frozenset(source.text(at + 1) for at in range(len(source.tokens))
                                 if source.text(at) == SwiftKeyword.LET and source.text(at + 2) == SwiftMark.ASSIGN
                                 and source.text(at + 3) == SwiftApi.LOGGER)

    def calls(self) -> list[tuple[Sink, int, str]]:
        """(sink, line, site) for every sink call, one per call: two on one line are two."""
        out: list[tuple[Sink, int, str]] = []
        s = self.source
        for at, (row, kind, text) in enumerate(s.tokens):
            if kind is not TsToken.NAME:
                continue
            sink = self._sink(at, text, s.text(at - 1) == SwiftMark.DOT, s.text(at + 1) == SwiftMark.CALL)
            if sink is not None:
                out.append((sink, row, s.sites[at]))
        return out

    def _sink(self, at: int, text: str, method: bool, called: bool) -> Sink | None:
        s = self.source
        label = s.text(at + 2) if called and s.text(at + 3) == SwiftMark.COLON else None
        if Member.of(SwiftNetworkType, text) and not method:
            return Sink.NETWORK
        sends = Member.of(SwiftNetworkSend, text) and Member.of(SwiftSendLabel, label)
        if method and called and (Member.of(SwiftNetworkTask, text) or sends):
            return Sink.NETWORK
        if text == SwiftApi.PROCESS and not method:
            return Sink.SUBPROCESS
        if called and not method and text in self.log_calls and s.text(at - 1) != SwiftKeyword.FUNC:
            return Sink.LOG
        if method and called and s.text(at - 2) in self.loggers:
            return Sink.LOG
        writes = (text == SwiftApi.WRITE and Member.of(SwiftWriteLabel, label)) or text == SwiftApi.CREATE_FILE
        if method and called and writes:
            return Sink.DISK
        if text == SwiftApi.FILE_HANDLE and called \
                and s.text(at + 2).startswith((SwiftApi.FOR_WRITING, SwiftApi.FOR_UPDATING)):
            return Sink.DISK
        if text in (SwiftSqlite.OPEN, SwiftSqlite.OPEN_V2) and called \
                and SwiftSqlite.READ_ONLY not in self._arguments(at + 1):
            return Sink.DISK
        if method and called and text == SwiftApi.SET and SwiftApi.FOR_KEY in self._arguments(at + 1):
            return Sink.DEVICE_STORE
        if Member.of(SwiftDeviceStore, text) and not method:
            return Sink.DEVICE_STORE
        return None

    def _arguments(self, opened: int) -> frozenset[str]:
        """The names inside the parentheses that open at token `opened`."""
        depth, names, at = 0, set(), opened
        while at < len(self.source.tokens):
            text = self.source.text(at)
            depth += (text == SwiftMark.CALL) - (text == SwiftMark.END)
            names.add(text)
            if depth == 0:
                break
            at += 1
        return frozenset(names)


class SwiftPackage:
    """What a Swift package ships, read from its manifest (`Package.swift`): the source folders of each executable
    target and of every target it depends on, in the manifest's order. A test target ships nothing, and neither does
    a library only test targets depend on. A product of another package is not followed: its sources are not the
    repository's."""

    @staticmethod
    def targets(source: SwiftSource) -> tuple[str, ...]:
        """The shipped targets' folders, from the manifest's root.

        Args:
            source: The manifest.

        Returns:
            Each folder.

        Raises:
            SwiftUnreadable: When a target depends on anything written otherwise than a target's name in quotes, or
                has no name or no path: what it ships would not be known.
        """
        declared: list[tuple[str, str, tuple[str, ...]]] = []
        executables: list[str] = []
        for at in range(len(source.tokens)):
            word = source.text(at)
            if word in (SwiftManifest.TARGET, SwiftManifest.EXECUTABLE) and source.text(at - 1) == SwiftMark.DOT \
                    and source.text(at + 1) == SwiftMark.CALL:
                name, path, dependencies = SwiftPackage.target(source, at + 1)
                declared.append((name, path, dependencies))
                if word == SwiftManifest.EXECUTABLE:
                    executables.append(name)
        depends = {name: dependencies for name, _, dependencies in declared}
        shipped: set[str] = set()
        reach = list(executables)
        while reach:
            name = reach.pop()
            if name not in shipped:
                shipped.add(name)
                reach.extend(depends.get(name, ()))
        return tuple(path for name, path, _ in declared if name in shipped)

    @staticmethod
    def target(s: SwiftSource, call: int) -> tuple[str, str, tuple[str, ...]]:
        """One target's name, path and the names it depends on, from the call that opens at `call`.

        Args:
            s: The manifest.
            call: The token that opens the target's call.

        Returns:
            Its name, its path and its dependencies.

        Raises:
            SwiftUnreadable: When it cannot be read.
        """
        name = path = ""
        dependencies: list[str] = []
        depth, end = 0, call
        while end < len(s.tokens):
            depth += (s.text(end) == SwiftMark.CALL) - (s.text(end) == SwiftMark.END)
            if depth == 0:
                break
            if depth == 1 and s.text(end + 1) == SwiftMark.COLON:
                word, value = s.text(end), s.text(end + 2).strip('"')
                if word == SwiftManifest.NAME:
                    name = value
                elif word == SwiftManifest.PATH:
                    path = value
                elif word == SwiftManifest.DEPENDENCIES and s.text(end + 2) == SwiftMark.LIST:
                    dependencies += SwiftPackage.dependencies(s, end + 3)
            end += 1
        if not name or not path:
            raise SwiftUnreadable(Unread.MANIFEST)
        return name, path, tuple(dependencies)

    @staticmethod
    def dependencies(s: SwiftSource, item: int) -> list[str]:
        """The target names a list of dependencies holds, from its first item to its closing bracket.

        Args:
            s: The manifest.
            item: The list's first token.

        Returns:
            Each target's name.

        Raises:
            SwiftUnreadable: When an item is neither a target's name in quotes nor a product of another package.
        """
        out: list[str] = []
        while item < len(s.tokens) and s.text(item) != SwiftMark.LIST_END:
            if s.text(item) == SwiftMark.DOT and s.text(item + 1) == SwiftManifest.PRODUCT \
                    and s.text(item + 2) == SwiftMark.CALL:
                item = SwiftPackage.closing(s, item + 2)
            elif s.text(item) != SwiftMark.SEPARATOR:
                if not s.text(item).startswith('"'):
                    raise SwiftUnreadable(Unread.MANIFEST)
                out.append(s.text(item).strip('"'))
            item += 1
        return out

    @staticmethod
    def closing(s: SwiftSource, call: int) -> int:
        """The token that closes the call opening at `call`."""
        depth, at = 0, call
        while at < len(s.tokens):
            depth += (s.text(at) == SwiftMark.CALL) - (s.text(at) == SwiftMark.END)
            if depth == 0:
                return at
            at += 1
        return at


class SwiftReading(LanguageReading[SwiftGroup]):
    """Swift: each package's shipped files, by tokens."""
    language = Language.SWIFT

    def groups(self, privacy: PrivacySettings) -> Sequence[SwiftGroup]:
        """The Swift packages."""
        return privacy.swift

    def group(self, tree: Tree, privacy: PrivacySettings, group: SwiftGroup,
              personal: PersonalSet) -> Iterator[FileFacts]:
        """Read one package.

        Args:
            tree: The part's tree.
            privacy: The settings, of which a package reads its own group alone.
            group: The package.
            personal: The repository's personal models.

        Returns:
            Each shipped file's facts; the manifest's alone, when it cannot be read.
        """
        manifest = pathlib.PurePosixPath(group.root, SwiftManifest.FILE).as_posix()
        folders: tuple[str, ...] = (group.root,)
        if manifest in tree.texts:
            try:
                targets = SwiftPackage.targets(SwiftSource(tree.texts[manifest]))
            except SwiftUnreadable as unread:
                yield FileFacts(path=manifest, holds=False, calls=(), carried=None, unreadable=(unread.why,))
                return
            folders = tuple(pathlib.PurePosixPath(group.root, target).as_posix() for target in targets)
        files = sorted(p for p in tree.texts if tree.language(p) is Language.SWIFT and p != manifest
                       and LanguageReading.under(p, folders))
        sources: dict[str, SwiftSource] = {}
        unreadable: list[FileFacts] = []
        for path in files:
            try:
                sources[path] = SwiftSource(tree.texts[path])
            except SwiftUnreadable as unread:
                unreadable.append(FileFacts(path=path, holds=False, calls=(), carried=None, unreadable=(unread.why,)))
        types = SwiftTypes.of(group, sources, personal)
        for path, source in sources.items():
            calls = [Found(path=path, site=site, sink=sink, line=line)
                     for sink, line, site in SwiftSinks(source, frozenset(group.logs)).calls()]
            mine = sorted(name for name, declared_in in types if declared_in == path)
            yield FileFacts(path=path, holds=SwiftTypes.names(path, source, types), calls=tuple(calls), carried=None,
                            personal=tuple(mine), declared=tuple(source.declared) if mine else ())
        yield from unreadable


class SwiftTypes:
    """The personal Swift types of one package: those the settings declare, by their files, and each that Apple's
    OpenAPI generator declares for a personal model (`Components.Schemas.<Model>`)."""

    @staticmethod
    def of(group: SwiftGroup, sources: Mapping[str, SwiftSource], personal: PersonalSet) -> tuple[tuple[str, str], ...]:
        """Every personal type, dotted, with the file that declares it.

        Args:
            group: The package.
            sources: Its files, read.
            personal: The repository's personal models.

        Returns:
            Each, in order: the settings', then the generated ones.
        """
        own = [(name, each.file) for each in group.personal for name in sorted(each.types)]
        namespace = Dot.DOT.join(SWIFT.generated_sets)
        generated = [(name, path) for path, source in sources.items() for name in sorted(source.declared)
                     if name.rpartition(Dot.DOT)[0] == namespace
                     and name.rpartition(Dot.DOT)[2] in personal.names]
        return (*own, *generated)

    @staticmethod
    def names(path: str, source: SwiftSource, types: Sequence[tuple[str, str]]) -> bool:
        """Whether a file names a personal type: a top-level one by its name, a nested one dotted, or by its own name
        in the file that declares it.

        Args:
            path: The file.
            source: The file, read.
            types: Every personal type, with the file that declares it.

        Returns:
            Whether it does.
        """
        names = {text for _, kind, text in source.tokens if kind is TsToken.NAME}
        dotted = {f"{source.text(at)}.{source.text(at + 2)}" for at in range(len(source.tokens))
                  if source.text(at + 1) == SwiftMark.DOT}
        for name, declared_in in types:
            parts = name.split(Dot.DOT)
            if (len(parts) == 1 and name in names) or Dot.DOT.join(parts[-2:]) in dotted \
                    or (declared_in == path and parts[-1] in names):
                return True
        return False


# ── TypeScript ──────────────────────────────────────────────────────────────────────────────────────────────────────
class CompilerMissing(Unreadable):
    """A TypeScript group is named, and `node` or the project's own `typescript` is not there to read it with."""


class TsSink(Frozen):
    """One sink call the TypeScript facts found: where, into what, and whether a personal value reaches it."""
    path: str
    site: str
    sink: Sink
    line: int
    flows: bool


class TsType(Frozen):
    """One type a TypeScript file declares."""
    path: str
    name: str


class TsFacts(Frozen):
    """What the TypeScript facts print, paths absolute: the files read, those that hold a personal type, every sink
    call, the personal types, and every type declared in a file that declares one."""
    files: tuple[str, ...]
    holders: tuple[str, ...]
    sinks: tuple[TsSink, ...]
    personal: tuple[TsType, ...]
    declared: tuple[TsType, ...]


class TsWords(Frozen):
    """The words the TypeScript facts decide by, handed to them from the closed sets here."""
    network_calls: tuple[str, ...]
    network_new: tuple[str, ...]
    storage: tuple[str, ...]
    store_writes: tuple[str, ...]
    opaque: tuple[str, ...]
    browser: dict[str, str]
    sinks: dict[str, str]
    module: str
    constructor: str
    compiler: str


class TsAsked(Frozen):
    """What the TypeScript facts are handed, on their standard input: the personal models' file, the file whose
    aliases carry their names, the names that say nothing, the files to read, the files never to open, and the
    words."""
    personal: str
    generated: str
    untyped: tuple[str, ...]
    files: tuple[str, ...]
    refused: tuple[str, ...]
    words: TsWords


class TypeScriptReading(LanguageReading[TypeScriptGroup]):
    """TypeScript: each project's files, by its own compiler (`privacy_facts.mjs`)."""
    language = Language.TYPESCRIPT
    #: The facts' script, shipped beside this module.
    SCRIPT = pathlib.Path(__file__).with_name("privacy_facts.mjs")

    def groups(self, privacy: PrivacySettings) -> Sequence[TypeScriptGroup]:
        """The TypeScript projects."""
        return privacy.typescript

    @staticmethod
    def words() -> TsWords:
        """The words, from the closed sets."""
        return TsWords(network_calls=tuple(BrowserNetworkCall), network_new=tuple(BrowserNetworkNew),
                       storage=tuple(BrowserStorage), store_writes=tuple(IndexedDbWrite), opaque=tuple(Opaque),
                       browser={word.name: word.value for word in BrowserWord},
                       sinks={sink.name: sink.value for sink in Sink}, module=MODULE,
                       constructor=TypeScriptWord.CONSTRUCTOR, compiler=Node.TYPESCRIPT)

    def group(self, tree: Tree, privacy: PrivacySettings, group: TypeScriptGroup,
              personal: PersonalSet) -> Iterator[FileFacts]:
        """Read one project.

        Args:
            tree: The part's tree.
            privacy: The settings.
            group: The project.
            personal: The repository's personal models, which the compiler's facts read from their file.

        Returns:
            Each file's facts.

        Raises:
            CompilerMissing: When `node`, or the project's `typescript`, is not there.
            BadSettings: When the personal models' file or the generated file is not there.
        """
        files = sorted(p for p in tree.texts if tree.language(p) is Language.TYPESCRIPT
                       and LanguageReading.under(p, (group.root,)))
        if not files:
            return
        root = tree.root
        if not (root / group.generated).is_file():
            raise BadSettings(f"privacy.typescript.{group.name}.generated: no file {group.generated}")
        own = tree.reading.own
        refused = sorted(str(root / p) for p in tree.languages
                         if LanguageReading.under(p, (group.root,)) and own.leaves_out(p))
        asked = TsAsked(personal=str(root / privacy.personal), generated=str(root / group.generated),
                        untyped=group.untyped, files=tuple(str(root / p) for p in files), refused=tuple(refused),
                        words=TypeScriptReading.words())
        facts = TypeScriptReading.run(root / group.root, asked)
        yield from TypeScriptReading.facts(root, facts)

    @staticmethod
    def run(folder: pathlib.Path, asked: TsAsked) -> TsFacts:
        """Run the facts' script with `node` in the project's folder.

        Args:
            folder: The project's folder.
            asked: What it is handed.

        Returns:
            What it printed.

        Raises:
            CompilerMissing: When `node` is not found, or the script cannot load the project's `typescript`.
        """
        try:
            done = subprocess.run([Node.NODE, str(TypeScriptReading.SCRIPT)], input=asked.model_dump_json(),
                                  cwd=folder, capture_output=True, text=True, check=False)
        except FileNotFoundError as missing:
            said = f"privacy: `{Node.NODE}` was not found: a TypeScript group is read by its own compiler, run by it"
            raise CompilerMissing(said) from missing
        if done.returncode != 0:
            said = f"privacy: the TypeScript facts of {folder} could not be read: {done.stderr.strip()}"
            raise CompilerMissing(said)
        return TsFacts.model_validate_json(done.stdout)

    @staticmethod
    def facts(root: pathlib.Path, facts: TsFacts) -> Iterator[FileFacts]:
        """Each file's facts, its paths from the repository's root.

        Args:
            root: The repository's root.
            facts: What the script printed.

        Returns:
            Each file's facts.
        """
        def relative(path: str) -> str:
            return pathlib.Path(path).relative_to(root).as_posix()

        by_file: dict[str, list[TsSink]] = collections.defaultdict(list)
        for sink in facts.sinks:
            by_file[sink.path].append(sink)
        personal: dict[str, list[str]] = collections.defaultdict(list)
        for each in facts.personal:
            personal[each.path].append(each.name)
        declared: dict[str, list[str]] = collections.defaultdict(list)
        for each in facts.declared:
            declared[each.path].append(each.name)
        holders = set(facts.holders)
        for path in facts.files:
            here = relative(path)
            found = [(Found(path=here, site=s.site, sink=s.sink, line=s.line), s.flows) for s in by_file[path]]
            ordered = attrgetter("line", "sink", "site")
            calls = sorted((f for f, _ in found), key=ordered)
            carried = sorted((f for f, flows in found if flows), key=ordered)
            yield FileFacts(path=here, holds=path in holders, calls=tuple(calls), carried=tuple(carried),
                            personal=tuple(sorted(personal[path])), declared=tuple(sorted(declared[path])))


#: Each language's reading.
READINGS: Mapping[Language, LanguageReading] = MappingProxyType({
    Language.PYTHON: PythonReading(), Language.TYPESCRIPT: TypeScriptReading(), Language.SWIFT: SwiftReading()})


# ── the part ────────────────────────────────────────────────────────────────────────────────────────────────────────
class PrivacyArea(Area):
    """Where a person's data can leave each file read, and which of those places a personal value reaches."""
    name: ClassVar[str] = "privacy"

    def measure(self, tree: Tree) -> list[Measured]:
        """Read every group the settings name, and count each fact.

        Args:
            tree: The part's tree.

        Returns:
            `privacy.<fact>` for each fact, by file, with each instance's key where the fact names its instances.

        Raises:
            BadSettings: When a file the settings name is not there.
            CompilerMissing: When a TypeScript group cannot be read.
        """
        privacy = tree.settings.privacy
        read: list[FileFacts] = []
        if privacy is not None:
            for language in Language:
                read += READINGS[language].read(tree, privacy)
        return [self.counted(fact, read) for fact in Fact]

    @final
    def counted(self, fact: Fact, read: Sequence[FileFacts]) -> Measured:
        """One fact, by file.

        Args:
            fact: The fact.
            read: Every file's facts.

        Returns:
            Its metric.
        """
        shares: dict[str, int] = {}
        instances: list[Instance] = []
        for each in sorted(read, key=attrgetter("path")):
            keys = PrivacyArea.keys(fact, each)
            if keys is None:
                counted = not each.unreadable if fact is Fact.FILES else each.holds
                shares[each.path] = 1 if counted else 0
                continue
            shares[each.path] = len(keys)
            instances += Keys.numbered(each.path, keys)
        return self.measured(f"{self.name}.{fact}", shares, fact.metric, instances)

    @staticmethod
    def keys(fact: Fact, each: FileFacts) -> list[str] | None:
        """The keys of one file's instances of a fact.

        Args:
            fact: The fact.
            each: The file's facts.

        Returns:
            Each key, in the file's order; None for a fact counted by file alone (the files read, the holders).
        """
        match fact:
            case Fact.FILES | Fact.HOLDERS:
                return None
            case Fact.SINK_CALLS:
                return [found.key for found in each.calls]
            case Fact.CARRIED:
                return [found.key for found in each.carried or ()]
            case Fact.PERSONAL_TYPES:
                return [JOINED.join((each.path, name)) for name in each.personal]
            case Fact.DECLARED_TYPES:
                return [JOINED.join((each.path, name)) for name in each.declared]
            case Fact.UNKEPT_FIELDS:
                return [JOINED.join((each.path, field)) for field in each.unkept]
            case Fact.UNRESOLVED:
                return [unresolved.key for unresolved in each.unresolved]
            case Fact.UNREADABLE:
                return [JOINED.join((each.path, why)) for why in each.unreadable]


if __name__ == "__main__":
    sys.exit(PrivacyArea().main(sys.argv[1:]))
