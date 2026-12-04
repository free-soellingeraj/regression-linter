"""THE STRUCTURE RATCHET — the code shapes Aaron's PR 11 review rules out may only become rarer.

Each `Measure` is counted by one `Scan` (`SCANS`): lines in functions outside a class, duplicated lines (a window of
`WINDOW` significant lines found again, its names renamed: `Lexer`), dataclasses, public models outside the
application's domains file, raises of a class not in its `errors.py`, imports below the top block or of another
form, calculations written inside a call (`Calculation`), functions over `LongFunctions.MOST` lines, functions
whose docstring leaves an argument out, text filled with a value (`Filling`), constants outside the application's
settings file, and dictionaries keyed by text. Where each applies, and what it exempts, is beside its scan.

The population is `annotation_ratchet.population()`, the node's packages, the Python of `prototypes/local`, the web
app's TypeScript (duplicates only) and the manifest's CODE Python files. Its floor,
`tools/ci/quality/structure_baseline.json`, may only fall, and `tools/ci/tests/test_structure_ratchet.py` holds the
tree to it:

    prototypes/server/.venv/bin/python -m tools.ci.quality.structure_ratchet [--write | --init | --show PATH]

AST and tokens only: nothing here imports the code it measures.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import builtins
import functools
import itertools
import hashlib
import io
import json
import keyword
import operator
import pathlib
import re
import sys
import tokenize
from abc import ABC, abstractmethod
from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping, Sequence
from enum import StrEnum
from typing import ClassVar, NamedTuple, TypeAlias, assert_never

from pydantic import BaseModel, ConfigDict, Field, RootModel

from tools.ci.quality.annotation_ratchet import ROUTE_VERBS, population
from tools.ci.quality.minimum_set import FileKind, Manifest
from tools.ci.root import ON_A_FALL, REPO

BASELINE = REPO / "tools" / "ci" / "quality" / "structure_baseline.json"
REGENERATE = "prototypes/server/.venv/bin/python -m tools.ci.quality.structure_ratchet --write"
FALLEN = ON_A_FALL.format(command=REGENERATE)

#: A duplicated block is at least this many significant lines (plan §6.3, step 5) ...
WINDOW = 6
#: ... and at least this many tokens, so a run of one-word lines is not a copy.
MIN_TOKENS = 30
#: A report lists at most this many findings for one module and measure; `--show` lists all.
SHOWN = 40
#: How much of an expression a finding quotes.
QUOTED = 60
#: A duplicated block, or a repeated constant, names at most this many of the other places it occurs.
PARTNERS = 3
#: What a literal, or arithmetic of literals, works out to (`RepeatedConstants`), and the arithmetic, by Python's own
#: syntax for it.
Worked: TypeAlias = int | float | complex | str | bytes
UNARY: Mapping[type[ast.unaryop], Callable[[Worked], Worked]] = {
    ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Invert: operator.invert, ast.Not: operator.not_}
BINARY: Mapping[type[ast.operator], Callable[[Worked, Worked], Worked]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow, ast.LShift: operator.lshift,
    ast.RShift: operator.rshift, ast.BitOr: operator.or_, ast.BitAnd: operator.and_, ast.BitXor: operator.xor}


class Measure(StrEnum):
    """What the ratchet counts, per module. Each member has exactly one `Scan` in `SCANS`."""
    FREE_FUNCTION_LINES = "free_function_lines"
    DUPLICATED_LINES = "duplicated_lines"
    DATACLASSES = "dataclasses"
    LOOSE_MODELS = "loose_models"
    FOREIGN_RAISES = "foreign_raises"
    LATE_IMPORTS = "late_imports"
    IMPORT_FORM = "import_form"
    CALCULATIONS_IN_CALLS = "calculations_in_calls"
    LONG_FUNCTIONS = "long_functions"
    UNDOCUMENTED_ARGUMENTS = "undocumented_arguments"
    STRING_FORMATS = "string_formats"
    CONSTANTS_OUTSIDE_SETTINGS = "constants_outside_settings"
    TEXT_KEYED_DICTIONARIES = "text_keyed_dictionaries"
    REPEATED_CONSTANTS = "repeated_constants"
    TEXT_KEY_READS = "text_key_reads"


class Application(StrEnum):
    """An application of the repo: its own root, and its own `errors.py` and domains file. A path
    is the first member's whose root holds it, so a root inside another's comes before it."""
    KEYS = "keys"
    NODE = "node"
    SERVER = "server"
    LOCAL = "local"
    TOOLS = "tools"
    WEB = "web"
    CONNECTORS = "connectors"
    VAULT = "vault"

    @property
    def layout(self) -> Layout:
        return LAYOUTS[self]


class Layout(BaseModel):
    """Where an application lives. `errors` and `domains` are repo-relative; None means the plan
    gives the application no such file, so FOREIGN_RAISES or LOOSE_MODELS does not apply."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    root: str
    errors: str | None = None
    domains: str | None = None
    #: The folder its modules import from, when it is not `root`: an application that is one package
    #: inside another's folder imports from that folder (`keys.errors`, not `errors`).
    imports: str | None = None
    #: Its settings file; None while it has none, so every constant it holds is outside one.
    settings: str | None = None

    @property
    def root_parts(self) -> tuple[str, ...]:
        return pathlib.PurePosixPath(self.root).parts

    @property
    def import_root(self) -> str:
        return self.root if self.imports is None else self.imports


#: Plan §6.1's table. The node's domains file is `types.py` until N6 renames it.
LAYOUTS: Mapping[Application, Layout] = {
    # The key service (docs/plans/key-service.md §4.2): its own package in the node's folder,
    # with its own domains and errors from its first commit.
    Application.KEYS: Layout(root="prototypes/node/keys",
                             errors="prototypes/node/keys/errors.py",
                             domains="prototypes/node/keys/domains.py",
                             imports="prototypes/node"),
    Application.NODE: Layout(root="prototypes/node",
                             errors="prototypes/node/node/errors.py",
                             domains="prototypes/node/node/domains/domains.py",
                             settings="prototypes/node/node/settings.py"),
    # The minimum's new server (docs/plans/minimum-e2e.md §5.2, Q1): in the population
    # through the manifest, with its own domains and errors from its first commit.
    Application.SERVER: Layout(root="prototypes/server",
                               errors="prototypes/server/server/errors.py",
                               domains="prototypes/server/server/domains.py"),
    Application.LOCAL: Layout(root="prototypes/local"),
    Application.TOOLS: Layout(root="tools", imports="."),
    Application.WEB: Layout(root="prototypes/matter-web"),
    # The Python connectors the Vault bundles: in the population through the manifest. The plan
    # gives them no domains or errors file, so LOOSE_MODELS and FOREIGN_RAISES are zero there.
    Application.CONNECTORS: Layout(root="prototypes/connectors", settings="prototypes/connectors/_shared/settings.py"),
    # The Vault's Swift: in the population for the text-key reads only.
    Application.VAULT: Layout(root="prototypes/app"),
}


class Language(StrEnum):
    PYTHON = "python"
    TYPESCRIPT = "typescript"
    SWIFT = "swift"


#: A file's language by its suffix; anything else in the population is Python (`mb`, `load`).
SUFFIX_LANGUAGE: Mapping[str, Language] = {".ts": Language.TYPESCRIPT, ".tsx": Language.TYPESCRIPT,
                                           ".swift": Language.SWIFT}


class ModuleKind(StrEnum):
    """Why a module may hold free functions (`FUNCTION_MODULES`)."""
    SCRIPT = "script"      # an entry point or a script: it is run, not built on
    HELPERS = "helpers"    # pure functions of values; the module is their namespace


_NODE = "prototypes/node/"
_ENTRY_POINT = "an entry point (plan §4)"

#: The modules exempt from FREE_FUNCTION_LINES, each with its kind and its reason: plan §4's rows.
#: Held exact: an entry for a module that is gone, or that has no free function to exempt, is
#: red. Adding a module here is a reviewed act; the reason is what the reviewer reads.
FUNCTION_MODULES: dict[str, tuple[ModuleKind, str]] = {
    _NODE + "node/vectors.py": (
        ModuleKind.SCRIPT,
        "the vector generator: each case builds its vectors from fixed inputs, and its HPKE is "
        "a deliberate second implementation, an oracle for crypto.py and the Swift port"),
    _NODE + "node/grant_vectors.py": (
        ModuleKind.SCRIPT,
        "the grant records' vector generator (protocol revision 15), vectors.py's companion file: each "
        "case builds its vectors from fixed inputs, with vectors.py's own helpers"),
    _NODE + "node/org_vectors.py": (
        ModuleKind.SCRIPT,
        "a company member's file's vector generator (protocol revision 16), grant_vectors.py's companion "
        "file: each case builds its vectors from fixed inputs, with the two files' own helpers"),
    _NODE + "node/envelope_vectors.py": (
        ModuleKind.SCRIPT,
        "the envelope-key vector generator (protocol revision 17), vectors.py's companion file: its cases "
        "build their vectors from vectors.py's fixed inputs and helpers"),
    _NODE + "keys/vectors.py": (
        ModuleKind.SCRIPT,
        "the key service's vector generator (protocol §13), vectors.py's companion file: its cases build "
        "their vectors from vectors.py's fixed inputs and helpers"),
    _NODE + "node/protocol.py": (
        ModuleKind.HELPERS, "the protocol's labels and contexts, as pure byte builders"),
    _NODE + "node/crypto.py": (
        ModuleKind.HELPERS, "stateless primitives over keys that are already classes"),
    _NODE + "node/search.py": (ModuleKind.HELPERS, "a pure regex planner"),
    _NODE + "fleet/__main__.py": (ModuleKind.SCRIPT, _ENTRY_POINT),
    _NODE + "node/migrations/__main__.py": (ModuleKind.SCRIPT, _ENTRY_POINT),
    "prototypes/server/server/app.py": (
        ModuleKind.SCRIPT, "the server's composition root, `create_app` (docs/plans/minimum-e2e.md "
                           "§7.1, rule 1)"),
}

#: Modules exempt from DATACLASSES and LOOSE_MODELS: they cannot use pydantic.
STDLIB_ONLY: dict[str, str] = {
    "prototypes/local/mb": (
        "runs on the Mac's own Python 3.9 with the standard library only, and is published byte "
        "for byte (plan F6); its records are plain classes or NamedTuples"),
    "prototypes/connectors/_shared/connector_events.py": (
        "every connector imports it at module top, and each connector's `--selftest` (the CASA "
        "read-only proof `verify-readonly.sh` greps) runs on a bare interpreter with no pydantic "
        "(`ci-local.sh` passes `CONNECTOR_PYTHON=python3.11`), as the Vault bundles each connector's "
        "own lock and nothing else; its records are frozen dataclasses that coerce every field to "
        "its kept type when made (pii plan §17)"),
}

#: Modules whose public models stay beside what declares them (D3), exempt from LOOSE_MODELS.
#: Held exact: an entry for a module that is gone, or that exempts no model, is red.
MODEL_HOMES: dict[str, str] = {
    _NODE + "node/domains/bases.py": (
        "the two bases every model derives, in a file below the tables' models so that the domains file can be "
        "built on those (ruled 2026-12-01); it declares no model of its own"),
    _NODE + "node/domains/vendors/cargo.py": (
        "another company's shapes, a file to each company and nothing else in it (ruled 2026-12-01): what is read "
        "derives `bases.Foreign`, and `tests/test_foreign_shapes.py` holds that none is declared in the domains file"),
    _NODE + "node/domains/vendors/cyclonedx.py": (
        "another company's shapes, a file to each company and nothing else in it (ruled 2026-12-01): what is read "
        "derives `bases.Foreign`, and `tests/test_foreign_shapes.py` holds that none is declared in the domains file"),
    _NODE + "node/domains/vendors/jev.py": (
        "another company's shapes, a file to each company and nothing else in it (ruled 2026-12-01): what is read "
        "derives `bases.Foreign`, and `tests/test_foreign_shapes.py` holds that none is declared in the domains file"),
    _NODE + "node/domains/vendors/openai_chat.py": (
        "another company's shapes, a file to each company and nothing else in it (ruled 2026-12-01): what is read "
        "derives `bases.Foreign`, and `tests/test_foreign_shapes.py` holds that none is declared in the domains file"),
    _NODE + "node/domains/vendors/pypi.py": (
        "another company's shapes, a file to each company and nothing else in it (ruled 2026-12-01): what is read "
        "derives `bases.Foreign`, and `tests/test_foreign_shapes.py` holds that none is declared in the domains file"),
    _NODE + "node/domains/tables.py": (
        "each table as the app holds a row of it, written whole by `tools/ci/generators/table_objects.py` from the tables' own "
        "classes and never by hand (ruled 2026-12-01): a file a tool writes is its own, beside the domains file"),
    _NODE + "fleet/console.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "inference/cell.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/asking_ours.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/client/proxy.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/client/vault.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/filing/question.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/filing/record.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/filing/rules.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/obligations.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/people.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/personal.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/store.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "node/trust.py": (
        "a model only this file uses is declared in it, not in the domains file (ruled 2026-12-01: the domains "
        "file is for what several files share)"),
    _NODE + "release/domains.py": (
        "the release tool's own shapes (the reproducible build, the image's third-party notices): only that "
        "package uses them, so they are declared with it and not in the storage server's domains file (2026-12-01)"),
    _NODE + "node/tools/base.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/calendar.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/contacts.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/grants.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/matters.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/obligations.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/owner.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/reads.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/tools/threads.py": (
        "a node tool's argument and answer models are declared with the tool, as a request body "
        "is with its route (D3)"),
    _NODE + "node/log.py": "log events are their own family, with a typed registry (D3)",
    _NODE + "node/models/base.py": (
        "the forms a table states of itself (`Reach` and its three) are declared with the base that requires "
        "them, and hold the tables' own classes and columns: the data layer, the one place beside the "
        "repositories that may name SQLAlchemy (tests/test_repositories.py), so not the domains file "
        "(docs/plans/one-place-per-table.md §3.1, §5)"),
    _NODE + "node/web_owner.py": (
        "the web-owner file's grant-table row is a shape of the file `python -m node.web_owner` "
        "writes, declared with its generator, and public because personal.py's NOT_PERSONAL names it"),
}

#: What a migration directory is called; a module under its `versions/` is a SCRIPT by path.
MIGRATION_DIRS = frozenset({"migrations", "alembic"})
MIGRATION_VERSIONS = "versions"

#: The qualified names a model descends from. A first-party subclass of a model is a model.
MODEL_ROOTS = frozenset({
    "pydantic.BaseModel", "pydantic.main.BaseModel", "pydantic.RootModel",
    "pydantic.root_model.RootModel", "typing.TypedDict", "typing_extensions.TypedDict",
    "typing.NamedTuple", "typing_extensions.NamedTuple"})
#: The decorators that make a dataclass.
DATACLASS_DECORATORS = frozenset({"dataclasses.dataclass", "pydantic.dataclasses.dataclass"})
#: The qualified names an enum descends from.
ENUM_ROOTS = frozenset({"enum.Enum", "enum.StrEnum", "enum.IntEnum", "enum.Flag", "enum.IntFlag"})
#: What marks a class body's annotated name as the class's own, not a model's field; and a type alias.
CLASS_VARS = frozenset({"typing.ClassVar", "typing_extensions.ClassVar"})
TYPE_ALIASES = frozenset({"typing.TypeAlias", "typing_extensions.TypeAlias"})
#: The calls that make a type, by name: what they bind is a type, not a value.
TYPE_MAKERS = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple", "NewType"})
#: The classes written in lower case that a fixed value is built with; any other class is in CapWords (PEP 8).
LOWER_CASE_TYPES = frozenset({
    "builtins.frozenset", "builtins.set", "builtins.tuple", "builtins.list", "builtins.dict", "builtins.bytes",
    "builtins.int", "builtins.float", "builtins.complex", "builtins.str", "builtins.bool", "builtins.range",
    "datetime.timedelta", "datetime.date", "datetime.datetime", "datetime.time", "datetime.timezone"})
#: The method a text template is filled with (`str.format`), and the built-in `dict`.
FORMAT = "format"
BUILTIN_DICT = "builtins.dict"
#: What a TypeScript template literal opens with, and what fills a value into one.
TEMPLATE_QUOTE = "`"
TEMPLATE_FILL = "${"
#: The one web file the template count leaves out by name, as every new walk of the tree was told to (2026-12-03).
UNREAD = "prototypes/matter-web/lib/mirror/copy.ts"
#: The method a dictionary is read with by key (`TextKeyReads`), and what marks its text as a request's path or address.
GET = "get"
PATH_MARK = "/"
URL_MARK = "://"
#: What a type subscripted by a string is (`Literal["a"]`, `list["Row"]`): not a dictionary read.
TYPE_MODULES = frozenset({"typing", "typing_extensions"})
BUILTIN_TYPES = frozenset({"builtins.list", "builtins.dict", "builtins.tuple", "builtins.set", "builtins.frozenset",
                           "builtins.type"})
#: In Swift and TypeScript, what a subscript's `[` follows: the end of an expression. A word after which `[` opens a
#: list instead is no end of one.
ENDS_AN_EXPRESSION = frozenset({")", "]", "?", "!"})
OPENS_A_LIST_AFTER = frozenset({"return", "in", "of", "case", "yield", "await", "throw", "else", "typeof", "void",
                                "new", "try", "as", "is", "extends", "keyof", "satisfies"})
OPEN = "["
CLOSE = "]"

#: D5: built-in exceptions a library's protocol requires, and where.
VALIDATOR_ERRORS = frozenset({"builtins.ValueError", "builtins.AssertionError"})
#: D5: pydantic's own refusal AT A FIELD, raised from a validator. A `ValueError` from a model
#: validator is reported at the model as a whole with a "Value error," prefix; this is how a
#: validator names the argument it is about instead (`domains.ToolInput.needs_met`). Exempt only
#: inside a pydantic validator, like the built-ins above.
VALIDATOR_REFUSAL = "pydantic.ValidationError.from_exception_data"
CLASS_HOOK_ERROR = "builtins.TypeError"
ABSTRACT_ERROR = "builtins.NotImplementedError"
#: Pydantic's validator decorators, and the wrappers a validator function is passed to.
VALIDATOR_DECORATORS = frozenset({"field_validator", "model_validator"})
VALIDATOR_WRAPPERS = frozenset({"AfterValidator", "BeforeValidator", "PlainValidator"})
PYDANTIC = "pydantic"
CLASS_HOOKS = frozenset({"__init_subclass__", "__class_getitem__"})
METACLASS_BASES = frozenset({"builtins.type", "abc.ABCMeta", "enum.EnumMeta", "enum.EnumType"})
ABSTRACT_DECORATOR = "abc.abstractmethod"
BUILTIN_PREFIX = "builtins."
BUILTIN_NAMES = frozenset(dir(builtins))

#: Plan §6.3, step 5: a window with none of these is data, not code. `=` counts only as an
#: assignment (outside any bracket), so a table of calls with keyword arguments stays data.
LOGIC_WORDS = frozenset({"if", "for", "while", "return", "await", "raise", "try", "with", "yield",
                         "match", "case", "else", "elif", "except", "catch"})
LOGIC_OPERATORS = frozenset({"+=", "=>"})
ASSIGNMENT = "="
#: Python's soft keywords that are statements only where the AST says so.
SOFT_KEYWORDS = frozenset({"match", "case"})
PY_OPENERS = frozenset({"(", "[", "{"})
PY_CLOSERS = frozenset({")", "]", "}"})
#: TypeScript's braces open blocks as well as objects, so only these count as brackets for `=`.
TS_OPENERS = frozenset({"(", "["})
TS_CLOSERS = frozenset({")", "]"})
STRING_TOKEN = "S"
NUMBER_TOKEN = "N"
#: Python tokens that carry no code: layout, comments, encoding.
PY_SKIPPED = frozenset({tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                        tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER})
TS_KEYWORDS = frozenset({
    "abstract", "as", "async", "await", "break", "case", "catch", "class", "const", "continue",
    "debugger", "declare", "default", "delete", "do", "else", "enum", "export", "extends",
    "false", "finally", "for", "from", "function", "if", "implements", "import", "in", "infer",
    "instanceof", "interface", "is", "keyof", "let", "namespace", "new", "null", "of",
    "private", "protected", "public", "readonly", "return", "satisfies", "static", "super",
    "switch", "this", "throw", "true", "try", "type", "typeof", "undefined", "unique", "var",
    "void", "while", "with", "yield"})
#: The tokens around a member's name: after an access, before a key's colon (or `?:`).
TS_MEMBER_ACCESS = frozenset({".", "?."})
TS_MEMBER_KEY = frozenset({":", "?"})
TS_IMPORT = "import"
TS_DYNAMIC_IMPORT_FOLLOWERS = frozenset({"(", "."})
TS_STATEMENT_END = ";"
TS_DATA_LINE = ("export", "const")


class TsToken(StrEnum):
    """The groups of `TS_TOKEN`, in its order."""
    COMMENT = "comment"
    STRING = "string"
    NUMBER = "number"
    NAME = "name"
    NEWLINE = "newline"
    SPACE = "space"
    OP = "op"


#: How the TypeScript tokenizer's pattern is read: laid out over lines, and a dot matching a newline.
TS_FLAGS = re.VERBOSE | re.DOTALL
#: The one TypeScript tokenizer (classified TOOLING in `tools/ci/quality/regex_baseline.json`): comments,
#: string and template literals (a template is one literal), numbers, names, operators.
TS_TOKEN = re.compile(r"""
    (?P<comment> //[^\n]* | /\*.*?\*/ )
  | (?P<string> "(?:\\.|[^"\\\n])*" | '(?:\\.|[^'\\\n])*' | `(?:\\.|[^`\\])*` )
  | (?P<number> 0[xXoObB][0-9a-fA-F_]+n? | \d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?n? | \.\d[\d_]* )
  | (?P<name> [A-Za-z_$][\w$]* )
  | (?P<newline> \n )
  | (?P<space> [ \t\r\f\v]+ )
  | (?P<op> ===|!==|\*\*=|\?\?=|\.\.\.|=>|==|!=|<=|>=|\+=|-=|\*=|/=|%=|&&|\|\||\?\?|\?\.|\+\+|--|\S )
""", TS_FLAGS)
TS_LAYOUT = frozenset({TsToken.COMMENT, TsToken.NEWLINE, TsToken.SPACE})


class Finding(BaseModel):
    """One counted shape: where it is, which measure, and how much it weighs (lines for the two
    line measures, 1 for the rest)."""
    model_config = ConfigDict(frozen=True)

    path: str
    line: int
    measure: Measure
    weight: int = 1
    detail: str

    def describe(self) -> str:
        return f"{self.path}:{self.line} {self.detail}"

    def position(self) -> tuple[str, int]:
        return self.path, self.line


class Bindings(BaseModel):
    """What each name of one module refers to, as a qualified name (`pydantic.BaseModel`,
    `node.domains.types.MatterboardModel`): its imports, anywhere in the module, and its own
    module-level classes and functions."""
    model_config = ConfigDict(frozen=True)

    names: dict[str, str]

    def qualify(self, expr: ast.expr) -> str | None:
        """The qualified name `expr` refers to, or None when it is not a name we can follow."""
        match expr:
            case ast.Name(id=name):
                if name in self.names:
                    return self.names[name]
                return BUILTIN_PREFIX + name if name in BUILTIN_NAMES else None
            case ast.Attribute(value=value, attr=attr):
                base = self.qualify(value)
                return None if base is None else base + "." + attr
            case ast.Subscript(value=value):
                return self.qualify(value)
        return None


class Source(BaseModel):
    """One module of the population, by its repo-relative path."""
    model_config = ConfigDict(frozen=True)

    path: str
    text: str

    @functools.cached_property
    def application(self) -> Application:
        parts = pathlib.PurePosixPath(self.path).parts
        for app in Application:
            root = app.layout.root_parts
            if parts[:len(root)] == root:
                return app
        said = f"{self.path} is under no application root"
        raise ValueError(said)

    @functools.cached_property
    def language(self) -> Language:
        return SUFFIX_LANGUAGE.get(pathlib.PurePosixPath(self.path).suffix, Language.PYTHON)

    @functools.cached_property
    def tree(self) -> ast.Module:
        """The module's AST. A file that does not parse fails the scan, loudly."""
        return ast.parse(self.text, filename=self.path)

    @functools.cached_property
    def is_package(self) -> bool:
        return pathlib.PurePosixPath(self.path).name == "__init__.py"

    @functools.cached_property
    def dotted(self) -> str:
        """The name the module imports as from its application's root (`store.mirror`,
        `node.domains.types`); a script without `.py` is its file name (`mb`)."""
        rel = pathlib.PurePosixPath(self.path).relative_to(self.application.layout.import_root)
        parts = rel.with_suffix("").parts if rel.suffix == ".py" else rel.parts
        named = parts[:-1] if self.is_package else parts
        return ".".join(named)

    @functools.cached_property
    def is_revision(self) -> bool:
        """Whether the module is a migration revision: in a `versions/` directory anywhere below a
        `migrations/` or `alembic/` one."""
        parts = pathlib.PurePosixPath(self.path).parent.parts
        below = [part == MIGRATION_VERSIONS and MIGRATION_DIRS & set(parts[:at]) for at, part in enumerate(parts)]
        return any(below)

    @functools.cached_property
    def kind(self) -> ModuleKind | None:
        """SCRIPT or HELPERS when the module may hold free functions, else None. A migration
        revision (`is_revision`) is a SCRIPT."""
        if self.path in FUNCTION_MODULES:
            return FUNCTION_MODULES[self.path][0]
        return ModuleKind.SCRIPT if self.is_revision else None

    def absolute(self, module: str | None, level: int) -> str:
        """The absolute module a `from <module> import` names, `level` dots up from here."""
        if not level:
            return module or ""
        package = self.dotted.split(".") if self.is_package else self.dotted.split(".")[:-1]
        base = package[:len(package) - (level - 1)] if level > 1 else package
        return ".".join([*base, *([module] if module else [])])

    @functools.cached_property
    def bindings(self) -> Bindings:
        names: dict[str, str] = {}
        for node in ast.walk(self.tree):
            match node:
                case ast.Import(names=aliases):
                    for a in aliases:
                        names[a.asname or a.name.split(".")[0]] = a.name if a.asname \
                            else a.name.split(".")[0]
                case ast.ImportFrom(module=module, names=aliases, level=level):
                    base = self.absolute(module, level)
                    for a in aliases:
                        names[a.asname or a.name] = f"{base}.{a.name}" if base else a.name
        for qualified, node in self.module_classes:
            names[node.name] = qualified
        for fn in self.free_functions:
            names[fn.name] = self.dotted + "." + fn.name
        return Bindings(names=names)

    @functools.cached_property
    def free_functions(self) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]:
        """Every `def` not inside a class body or another `def`, in source order: module level,
        including inside a module-level `if`, `try` or `with`. A nested `def`'s lines are its
        outer one's."""
        return tuple(self._free_functions(self.tree))

    def _free_functions(self, node: ast.AST) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    yield child
                case ast.ClassDef() | ast.Lambda():
                    pass
                case _:
                    yield from self._free_functions(child)

    @functools.cached_property
    def module_classes(self) -> tuple[tuple[str, ast.ClassDef], ...]:
        """`(qualified name, class)` for every class outside any function, in source order:
        module level, inside module-level blocks, and nested in another such class
        (`Outer.Inner`)."""
        return tuple(self._module_classes(self.tree, self.dotted))

    def _module_classes(self, node: ast.AST, prefix: str) -> Iterator[tuple[str, ast.ClassDef]]:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.ClassDef(name=name):
                    qualified = prefix + "." + name
                    yield qualified, child
                    yield from self._module_classes(child, qualified)
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.Lambda():
                    pass
                case _:
                    yield from self._module_classes(child, prefix)

    @functools.cached_property
    def route_handlers(self) -> frozenset[int]:
        """The `id`s of the FastAPI route handlers in this module: a `def` decorated
        `<anything>.<verb>(…)` with the verb in the annotation ratchet's `ROUTE_VERBS`."""
        handlers = [id(fn) for fn in ast.walk(self.tree)
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and Source.routed(fn)]
        return frozenset(handlers)

    @staticmethod
    def routed(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """Say whether a function is a route handler.

        Args:
            fn: The function.

        Returns:
            Whether a decorator of it is `<anything>.<verb>(…)`, the verb one of `ROUTE_VERBS`.
        """
        verbs = [isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in ROUTE_VERBS
                 for d in fn.decorator_list]
        return any(verbs)


class SignificantLine(NamedTuple):
    """One source line that survives plan §6.3's drops, its literals already `S` and `N`."""
    number: int
    tokens: tuple[str, ...]
    names: tuple[bool, ...]      # which tokens are identifiers, renamed per window
    logic: bool                  # whether the line carries a logic token


class Token(NamedTuple):
    """One kept token, before it is grouped into its line."""
    row: int
    text: str
    name: bool
    logic: bool


class Lexer(ABC):
    """Turns a module into its significant lines (plan §6.3). Both languages:

    1. drop comments, blank lines and imports; in Python also docstrings and every bare constant
       expression (`pass`, `...`, a lone string), class-body field declarations (an `Assign` or
       `AnnAssign` directly in a class body) and module-level assignments; in TypeScript also
       `export const NAME = "…"` data lines;
    2. tokenize: Python with `tokenize` (3.11 reads an f-string as one token), TypeScript with
       `TS_TOKEN`;
    3. every string, f-string or template literal becomes `S`, every number `N`;
    4. identifiers are marked, so `DuplicatedLines` renames them by first occurrence in each
       window; keywords and operators are kept.
    """
    language: ClassVar[Language]

    @abstractmethod
    def lines(self, source: Source) -> list[SignificantLine]:
        """The module's significant lines, in order."""

    @staticmethod
    def grouped(tokens: Iterable[Token]) -> list[SignificantLine]:
        """The kept tokens, gathered into one `SignificantLine` per source row."""
        out: list[SignificantLine] = []
        row: list[Token] = []
        for tok in tokens:
            if row and tok.row != row[0].row:
                out.append(Lexer._line(row))
                row = []
            row.append(tok)
        if row:
            out.append(Lexer._line(row))
        return out

    @staticmethod
    def _line(row: Sequence[Token]) -> SignificantLine:
        texts = [t.text for t in row]
        names = [t.name for t in row]
        logic = [t.logic for t in row]
        return SignificantLine(number=row[0].row, tokens=tuple(texts), names=tuple(names), logic=any(logic))

    @staticmethod
    def word(row: int, text: str, is_keyword: bool) -> Token:
        """Keep a name: an identifier, or a keyword, which is logic when it is one of `LOGIC_WORDS`.

        Args:
            row: Its line.
            text: The name.
            is_keyword: Whether the language reads it as a keyword there.

        Returns:
            The kept token.
        """
        name, logic = not is_keyword, is_keyword and text in LOGIC_WORDS
        return Token(row, text, name, logic)

    @staticmethod
    def operator(row: int, text: str, depth: int,
                 brackets: tuple[frozenset[str], frozenset[str]]) -> tuple[Token, int]:
        """Keep an operator: logic when it is one of `LOGIC_OPERATORS`, or `=` outside every bracket.

        Args:
            row: Its line.
            text: The operator.
            depth: How deep in brackets it stands, before it.
            brackets: The language's opening brackets, and its closing ones.

        Returns:
            The kept token, and the depth after it.
        """
        openers, closers = brackets
        if text in openers:
            depth += 1
        elif text in closers:
            depth = max(depth, 1) - 1
        logic = text in LOGIC_OPERATORS or (text == ASSIGNMENT and depth == 0)
        return Token(row, text, False, logic), depth


class PythonLexer(Lexer):
    language = Language.PYTHON

    def lines(self, source: Source) -> list[SignificantLine]:
        soft_rows = self._soft_keyword_rows(source.tree)
        kept: list[Token] = []
        depth = 0
        for tok in self._code(source):
            row = tok.start[0]
            soft = (not kept or kept[-1].row != row) and row in soft_rows
            token, depth = self._token(tok, row, soft, depth)
            kept.append(token)
        return self.grouped(kept)

    def _code(self, source: Source) -> Iterator[tokenize.TokenInfo]:
        """Read the module's tokens that carry code, outside every statement step 1 drops.

        Args:
            source: The module.

        Returns:
            Those tokens, in order.
        """
        spans = self._dropped(source)
        at = 0
        for tok in tokenize.generate_tokens(io.StringIO(source.text).readline):
            if tok.type in PY_SKIPPED:
                continue
            while at < len(spans) and spans[at][1] <= tok.start:
                at += 1
            if at < len(spans) and spans[at][0] <= tok.start:
                continue
            yield tok

    @staticmethod
    def _token(tok: tokenize.TokenInfo, row: int, soft: bool, depth: int) -> tuple[Token, int]:
        """Keep one token: a string as `S`, a number as `N`, a name or an operator as it is.

        Args:
            tok: The token.
            row: Its line.
            soft: Whether it begins its line on a row where `match` or `case` begins a statement.
            depth: How deep in brackets it stands, before it.

        Returns:
            The kept token, and the depth after it.
        """
        match tok.type:
            case tokenize.STRING:
                return Token(row, STRING_TOKEN, False, False), depth
            case tokenize.NUMBER:
                return Token(row, NUMBER_TOKEN, False, False), depth
            case tokenize.NAME:
                is_keyword = keyword.iskeyword(tok.string) or (tok.string in SOFT_KEYWORDS and soft)
                return Lexer.word(row, tok.string, is_keyword), depth
            case _:
                return Lexer.operator(row, tok.string, depth, (PY_OPENERS, PY_CLOSERS))

    @staticmethod
    def _soft_keyword_rows(tree: ast.Module) -> frozenset[int]:
        """The rows where `match` or `case` begins a statement, not a name."""
        rows: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Match):
                cases = [c.pattern.lineno for c in node.cases]
                rows.add(node.lineno)
                rows.update(cases)
        return frozenset(rows)

    @staticmethod
    def _dropped(source: Source) -> list[tuple[tuple[int, int], tuple[int, int]]]:
        """The `(start, end)` positions (row, character) of every statement step 1 drops, sorted.
        AST columns are UTF-8 bytes and token columns characters; a line with non-ASCII text is
        converted so the two agree."""
        text_lines = source.text.splitlines(keepends=True)

        def position(row: int, byte_col: int) -> tuple[int, int]:
            line = text_lines[row - 1] if row - 1 < len(text_lines) else ""
            if line.isascii():
                return row, byte_col
            return row, len(line.encode("utf-8")[:byte_col].decode("utf-8", errors="ignore"))

        statements: list[ast.stmt] = []
        headers: list[tuple[tuple[int, int], tuple[int, int]]] = []
        for node in ast.walk(source.tree):
            match node:
                case ast.Import() | ast.ImportFrom() | ast.Pass() | ast.Expr(value=ast.Constant()):
                    statements.append(node)
                case ast.Module(body=body) | ast.ClassDef(body=body):
                    fields = [st for st in body if isinstance(st, (ast.Assign, ast.AnnAssign))]
                    statements.extend(fields)
                    if isinstance(node, ast.ClassDef) and PythonLexer._only_declares(node):
                        headers.append((position(node.lineno, node.col_offset),
                                        position(node.body[0].lineno, node.body[0].col_offset)))
        ends = [(st.end_lineno or st.lineno, st.end_col_offset or 0) for st in statements]
        spans = [(position(st.lineno, st.col_offset), position(*end)) for st, end in zip(statements, ends)]
        return sorted([*spans, *headers])

    @staticmethod
    def _only_declares(node: ast.ClassDef) -> bool:
        """Whether a class is nothing but what step 1 drops: a docstring, fields, members, constants. A closed
        set of literals, a model of fields, a bodiless exception. Its header is dropped with its body: left
        alone it was the class's one significant line, so six such classes in a row read as a copy of any
        other six, whatever they declared (found 2026-12-01, when a file's enums were put together: the
        owner's order of a file). What two such classes declare is compared where it can be: a closed set
        declared twice by `minimum_shape`'s ONE_WAY, which reads the members."""
        declared = [isinstance(st, (ast.Assign, ast.AnnAssign, ast.Pass))
                    or (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant)) for st in node.body]
        return not node.decorator_list and all(declared)


class TypeScriptLexer(Lexer):
    language = Language.TYPESCRIPT

    def lines(self, source: Source) -> list[SignificantLine]:
        statements = list(self._statements(self._raw(source)))
        kept: list[Token] = []
        depth = 0
        for at in range(len(statements)):
            token, depth = self._token(statements, at, depth)
            kept.append(token)
        return self.grouped(kept)

    @staticmethod
    def _raw(source: Source) -> list[tuple[int, TsToken, str]]:
        """Read a module's tokens, its layout (comments, line breaks and spaces) left out.

        Args:
            source: The module.

        Returns:
            Each token's line, kind and text, in order.
        """
        raw: list[tuple[int, TsToken, str]] = []
        row = 1
        for m in TS_TOKEN.finditer(source.text):
            kind = TsToken(m.lastgroup)
            if kind not in TS_LAYOUT:
                raw.append((row, kind, m.group()))
            row += m.group().count("\n")
        return raw

    @staticmethod
    def _token(statements: Sequence[tuple[int, TsToken, str]], at: int, depth: int) -> tuple[Token, int]:
        """Keep one token: a string as `S`, a number as `N`, a name or an operator as it is. A member's name is
        an identifier even when it is spelled like a keyword: `p.from`, `{ from: 1 }`, `type?: string`.

        Args:
            statements: The module's tokens, imports and data lines gone.
            at: The token's place among them.
            depth: How deep in brackets it stands, before it.

        Returns:
            The kept token, and the depth after it.
        """
        row, kind, text = statements[at]
        match kind:
            case TsToken.STRING:
                return Token(row, STRING_TOKEN, False, False), depth
            case TsToken.NUMBER:
                return Token(row, NUMBER_TOKEN, False, False), depth
            case TsToken.NAME:
                before = statements[at - 1][2] if at else ""
                after = statements[at + 1][2] if at + 1 < len(statements) else ""
                is_keyword = text in TS_KEYWORDS and before not in TS_MEMBER_ACCESS and after not in TS_MEMBER_KEY
                return Lexer.word(row, text, is_keyword), depth
            case _:
                return Lexer.operator(row, text, depth, (TS_OPENERS, TS_CLOSERS))

    @staticmethod
    def _statements(raw: list[tuple[int, TsToken, str]]) -> Iterator[tuple[int, TsToken, str]]:
        """The tokens, without import declarations (`import` first on its line, through its
        module specifier and `;`) and without `export const NAME = "…"` data lines."""
        rows: dict[int, list[tuple[TsToken, str]]] = {}
        for row, kind, text in raw:
            rows.setdefault(row, []).append((kind, text))
        data_rows = {row for row, toks in rows.items()
                     if len(toks) in (5, 6) and (toks[0][1], toks[1][1]) == TS_DATA_LINE
                     and toks[2][0] is TsToken.NAME and toks[3][1] == ASSIGNMENT
                     and toks[4][0] is TsToken.STRING
                     and (len(toks) == 5 or toks[5][1] == TS_STATEMENT_END)}
        at = 0
        while at < len(raw):
            row, kind, text = raw[at]
            starts_line = at == 0 or raw[at - 1][0] != row
            follower = raw[at + 1][2] if at + 1 < len(raw) else ""
            if (kind is TsToken.NAME and text == TS_IMPORT and starts_line
                    and follower not in TS_DYNAMIC_IMPORT_FOLLOWERS):
                while at < len(raw) and raw[at][1] is not TsToken.STRING \
                        and raw[at][2] != TS_STATEMENT_END:
                    at += 1
                at += 1
                if at < len(raw) and raw[at][2] == TS_STATEMENT_END:
                    at += 1
                continue
            if row not in data_rows:
                yield row, kind, text
            at += 1


LEXERS: Mapping[Language, Lexer] = {lexer.language: lexer
                                     for lexer in (PythonLexer(), TypeScriptLexer())}


class Population(BaseModel):
    """The modules the ratchet holds, and what is derived from all of them at once: the
    first-party names, the module index, and which classes are models."""
    model_config = ConfigDict(frozen=True)

    sources: tuple[Source, ...]
    #: The paths a generator writes, as the minimum's manifest names them (kind `generated`):
    #: left out of the duplicate count, which measures written code.
    generated: frozenset[str] = frozenset()

    @classmethod
    def of_tree(cls) -> Population:
        """The real tree's population (module docstring, THE POPULATION)."""
        paths: set[pathlib.Path] = {p.resolve() for p in population()}
        paths |= cls._node_sources() | cls._local_sources() | cls._web_sources() | cls._vault_sources()
        manifest = Manifest.load()
        paths |= {p.resolve() for p in manifest.absolute(".py")}
        sources = [Source(path=p.relative_to(REPO).as_posix(), text=p.read_text(encoding="utf-8"))
                   for p in sorted(paths)]
        generated = [f.path for f in manifest.of_kind(FileKind.GENERATED)]
        return cls(sources=tuple(sources), generated=frozenset(generated))

    @staticmethod
    def _node_sources() -> set[pathlib.Path]:
        root = REPO / Application.NODE.layout.root
        packages = [d for d in root.iterdir() if (d / "__init__.py").is_file() and d.name != "tests"]
        return {p.resolve() for d in packages for p in d.rglob("*.py")
                if not {"tests", "__pycache__"} & set(p.relative_to(root).parts)}

    @staticmethod
    def _local_sources() -> set[pathlib.Path]:
        root = REPO / Application.LOCAL.layout.root
        out: set[pathlib.Path] = set()
        for p in root.rglob("*"):
            if not p.is_file() or {"__pycache__", ".venv", "tests"} & set(p.relative_to(root).parts):
                continue
            with p.open("rb") as f:
                first = f.readline()
            if p.suffix == ".py" or (first.startswith(b"#!") and b"python" in first):
                out.add(p.resolve())
        return out

    @staticmethod
    def _web_sources() -> set[pathlib.Path]:
        root = REPO / Application.WEB.layout.root
        return {p.resolve() for top in ("app", "components", "lib")
                for suffix in ("*.ts", "*.tsx") for p in (root / top).rglob(suffix)
                if not p.name.endswith(".test.ts") and "node_modules" not in p.parts}

    @staticmethod
    def _vault_sources() -> set[pathlib.Path]:
        """The Vault's Swift sources, its tests (a folder of their own) left out.

        Returns:
            Their resolved paths.
        """
        root = REPO / Application.VAULT.layout.root / "Sources"
        return {p.resolve() for p in root.rglob("*.swift")}

    @functools.cached_property
    def paths(self) -> frozenset[str]:
        paths = [s.path for s in self.sources]
        return frozenset(paths)

    @functools.cached_property
    def lexed(self) -> Mapping[Language, Mapping[str, list[SignificantLine]]]:
        """Every module's significant lines, by language and path: lexed once, read by both
        duplicate counts. Swift has no lexer here, so its duplicates are not counted."""
        out: dict[Language, dict[str, list[SignificantLine]]] = {lang: {} for lang in Language}
        lexed = [s for s in self.sources if s.language in LEXERS]
        for s in lexed:
            out[s.language][s.path] = LEXERS[s.language].lines(s)
        return out

    @functools.cached_property
    def python(self) -> tuple[Source, ...]:
        python = [s for s in self.sources if s.language is Language.PYTHON]
        return tuple(python)

    @functools.cached_property
    def by_path(self) -> Mapping[str, Source]:
        return {s.path: s for s in self.sources}

    @functools.cached_property
    def modules(self) -> Mapping[str, Source]:
        """Every Python module by the name it imports as. Where two applications define the same
        name, the first in path order is kept; `module` prefers the asking application's."""
        out: dict[str, Source] = {}
        for s in self.python:
            out.setdefault(s.dotted, s)
        return out

    @functools.cached_property
    def first_party(self) -> frozenset[str]:
        """The top-level names the applications' roots define on disk: each root's `*.py` files
        and its packages (a directory holding `__init__.py`), shipped or not. Never a
        standard-library name."""
        names: set[str] = set()
        for app in Application:
            root = REPO / app.layout.import_root
            names |= {p.stem for p in root.glob("*.py")} | {p.parent.name for p in root.glob("*/__init__.py")}
        ours = names - sys.stdlib_module_names
        return frozenset(ours)

    def is_first_party(self, module: str) -> bool:
        return module.split(".")[0] in self.first_party

    def is_module(self, dotted: str) -> bool:
        """Whether `dotted` names a module or package: one in the population, or a file at
        `<root>/pkg/name.py` or `<root>/pkg/name/__init__.py` under any application root."""
        if dotted in self.modules:
            return True
        rel = pathlib.Path(*dotted.split("."))
        found = [(REPO / app.layout.import_root / rel).with_suffix(".py").is_file()
                 or (REPO / app.layout.import_root / rel / "__init__.py").is_file() for app in Application]
        return any(found)

    @functools.cached_property
    def classes(self) -> Mapping[str, tuple[Source, ast.ClassDef]]:
        return {q: (s, node) for s in self.python for q, node in s.module_classes}

    def resolve(self, qualified: str) -> str:
        """`qualified` followed through re-exports (`from .types import MatterboardModel` in a package's
        `__init__.py`) to the class's own module, at most a few hops."""
        for _ in range(5):
            if qualified in self.classes:
                return qualified
            module, _, attr = qualified.rpartition(".")
            source = self.modules.get(module)
            target = source.bindings.names.get(attr) if source is not None else None
            if target is None or target == qualified:
                return qualified
            qualified = target
        return qualified

    def is_dataclass(self, source: Source, node: ast.ClassDef) -> bool:
        decorators = [d.func if isinstance(d, ast.Call) else d for d in node.decorator_list]
        dataclass = [source.bindings.qualify(d) in DATACLASS_DECORATORS for d in decorators]
        return any(dataclass)

    @functools.cached_property
    def models(self) -> frozenset[str]:
        """The qualified names of every model class: a dataclass, or a class descending from
        `MODEL_ROOTS` through any number of first-party classes."""
        dataclasses = [q for q, (source, node) in self.classes.items() if self.is_dataclass(source, node)]
        return self.descendants(MODEL_ROOTS, frozenset(dataclasses))

    @functools.cached_property
    def enums(self) -> frozenset[str]:
        """The qualified names of every enum: a class descending from `ENUM_ROOTS`."""
        return self.descendants(ENUM_ROOTS, frozenset())

    def descendants(self, roots: frozenset[str], seeds: frozenset[str]) -> frozenset[str]:
        """Find every class that descends from some roots through any number of first-party classes.

        Args:
            roots: The qualified names descended from.
            seeds: Classes that are found whatever they descend from.

        Returns:
            The seeds and every class descending from a root or a seed.
        """
        found = set(seeds)
        known = roots | seeds
        changed = True
        while changed:
            changed = False
            for qualified, (source, node) in self.classes.items():
                bases = (source.bindings.qualify(b) for b in node.bases)
                if qualified not in found and self.derives(bases, known):
                    found.add(qualified)
                    known = known | {qualified}
                    changed = True
        return frozenset(found)

    def derives(self, bases: Iterable[str | None], known: frozenset[str]) -> bool:
        """Say whether a class derives one of the known models.

        Args:
            bases: Its bases' qualified names, None for one that is no name we can follow.
            known: The models found so far, and the roots they descend from.

        Returns:
            Whether a base, followed through re-exports, is one of them.
        """
        models = [b is not None and self.resolve(b) in known for b in bases]
        return any(models)

    def errors_classes(self, app: Application) -> frozenset[str] | None:
        """The qualified names of the classes in `app`'s `errors.py`; empty while the file does
        not exist yet; None when the application has none (FOREIGN_RAISES does not apply)."""
        if app.layout.errors is None:
            return None
        source = self.by_path.get(app.layout.errors)
        classes = [] if source is None else [q for q, _ in source.module_classes]
        return frozenset(classes)


class Scan(ABC):
    """One measure. `run` returns every finding of its measure over the population."""
    measure: ClassVar[Measure]
    advice: ClassVar[str]
    #: Where its rule comes from: the owner's ruling, and the published work whose named idea it is, if any.
    source: ClassVar[str]
    #: How the number falls without the code getting better: printed beside the fix.
    not_a_fix: ClassVar[str]

    @abstractmethod
    def run(self, population: Population) -> list[Finding]: ...

    def quoted(self, source: Source, picked: Callable[[ast.AST, Bindings], bool], said: str) -> Iterator[Finding]:
        """Find each node of a Python module that a test picks out, and quote it.

        Args:
            source: The module read.
            picked: The test, given a node and what the module's names refer to.
            said: What a finding says after the quote.

        Returns:
            One finding for each node picked.
        """
        for node in ast.walk(source.tree):
            if picked(node, source.bindings):
                written = ast.unparse(node)[:QUOTED]
                detail = f"`{written}`{said}"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def registry(*scans: Scan) -> Mapping[Measure, Scan]:
        """`SCANS`: refuses a measure with two scans or with none."""
        out: dict[Measure, Scan] = {}
        for scan in scans:
            if scan.measure in out:
                twice = f"two scans for {scan.measure}"
                raise ValueError(twice)
            out[scan.measure] = scan
        missing = set(Measure) - set(out)
        if missing:
            none = f"no scan for {sorted(missing)}"
            raise ValueError(none)
        return out


class ModuleScan(Scan):
    """A measure decided one Python module at a time."""

    def run(self, population: Population) -> list[Finding]:
        return [f for s in population.python for f in self.findings(s, population)]

    @abstractmethod
    def findings(self, source: Source, population: Population) -> Iterator[Finding]: ...


class FreeFunctionLines(ModuleScan):
    measure = Measure.FREE_FUNCTION_LINES
    advice = ("a function whose first parameter is one of our objects is that class's method "
              "(plan §3); a module of pure helpers or a script is listed in FUNCTION_MODULES "
              "with its reason")
    source = ('the owner, 2026-11-18: "we have a scary amount of code living outside of a class" '
              '(docs/plans/code-structure.md, "What Aaron asked for" and §2.1)')
    not_a_fix = ("wrapping the loose functions in a class of static methods that holds no state, or listing the "
                 "module in FUNCTION_MODULES")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        if source.kind is not None:
            return
        yield from self.all_findings(source)

    def all_findings(self, source: Source) -> Iterator[Finding]:
        """The findings with no module exemption: what a FUNCTION_MODULES entry exempts."""
        for fn in source.free_functions:
            if id(fn) not in source.route_handlers:
                lines = (fn.end_lineno or fn.lineno) - fn.lineno + 1
                detail = f"def {fn.name}: {lines} lines outside a class"
                yield Finding(path=source.path, line=fn.lineno, measure=self.measure, weight=lines, detail=detail)


class Dataclasses(ModuleScan):
    measure = Measure.DATACLASSES
    advice = "a frozen pydantic model, in the application's domains file (CLAUDE.md, Code layout)"
    source = ('the owner\'s PR 11 review, 2026-11-18: "we should be using pydantic everywhere dataclass is used" '
              '(CLAUDE.md, "Code layout", rule 1; plan R1)')
    not_a_fix = ("turning it into a plain class, a NamedTuple or a dict instead of a frozen pydantic model in the "
                 "domains file")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        if source.path in STDLIB_ONLY:
            return
        for node in ast.walk(source.tree):
            if isinstance(node, ast.ClassDef) and population.is_dataclass(source, node):
                detail = f"@dataclass class {node.name}"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)


class LooseModels(ModuleScan):
    measure = Measure.LOOSE_MODELS
    advice = ("a public model lives in the application's domains file (D3); a group of settings, in its settings "
              "file, which holds its groups")
    source = ('the owner\'s PR 11 review, 2026-11-18: "All of these should be defined and moved to a centralized file '
              'called domains.py" (CLAUDE.md, "Code layout", rule 2; plan R2); and 2026-12-03, of the settings: "we '
              'need to have pydantic objects to sub-namespace the settings"')
    not_a_fix = ("renaming the model private (`_Name`), listing its module in MODEL_HOMES, or moving a model that is "
                 "not a group of settings into the settings file")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        layout = source.application.layout
        if layout.domains is None or source.path in (layout.domains, layout.settings) \
                or source.path in STDLIB_ONLY or source.path in MODEL_HOMES:
            return
        yield from self.all_findings(source, population)

    def all_findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Public models outside any function, except request bodies of this module's routes."""
        bodies = self._route_bodies(source)
        module = source.dotted + "."
        for qualified, node in source.module_classes:
            hidden = [part.startswith("_") for part in qualified.removeprefix(module).split(".")]
            if qualified in population.models and not any(hidden) and node.name not in bodies:
                detail = f"model {node.name} outside the domains file"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def _route_bodies(source: Source) -> frozenset[str]:
        """The names in the parameter annotations of this module's route handlers."""
        names: set[str] = set()
        for fn in ast.walk(source.tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and id(fn) in source.route_handlers:
                for arg in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs):
                    if arg.annotation is not None:
                        names |= {n.id for n in ast.walk(arg.annotation) if isinstance(n, ast.Name)}
        return frozenset(names)


class RaiseKind(StrEnum):
    """What a counted raise raises, for the report."""
    BUILT_IN = "built-in"
    OURS = "ours, outside errors.py"
    THIRD_PARTY = "third-party"
    UNRESOLVED = "not a class name"


class ForeignRaises(ModuleScan):
    measure = Measure.FOREIGN_RAISES
    advice = "raise a class from the application's errors.py (R3); D5 lists the exemptions"
    source = ('the owner\'s PR 11 review, 2026-11-18: "I want all these error messages centralized in errors.py" '
              '(CLAUDE.md, "Code layout", rule 3; plan R3)')
    not_a_fix = ("an errors.py class that only renames the built-in error it replaces, or raising it again from an "
                 "`except … as` name")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        errors = population.errors_classes(source.application)
        if errors is None:
            return
        validators = self._validator_functions(source)
        yield from self._walk(source, population, errors, validators, source.tree, None, None,
                              frozenset())

    def _walk(self, source: Source, population: Population, errors: frozenset[str],
              validators: frozenset[str], node: ast.AST,
              fn: ast.FunctionDef | ast.AsyncFunctionDef | None, owner: ast.ClassDef | None,
              handlers: frozenset[str]) -> Iterator[Finding]:
        """Every counted raise under `node`. `fn` is the innermost function, `owner` the class
        whose body defines it, `handlers` the names enclosing `except … as` clauses bound."""
        for child in ast.iter_child_nodes(node):
            inner_fn, inner_owner, inner_handlers = fn, owner, handlers
            match child:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    inner_fn = child
                    inner_owner = node if isinstance(node, ast.ClassDef) else None
                    inner_handlers = frozenset()
                case ast.ExceptHandler(name=str() as name):
                    inner_handlers = handlers | {name}
                case ast.Raise(exc=ast.expr() as exc):
                    finding = self._judge(source, population, errors, validators, child, exc,
                                          fn, owner, handlers)
                    if finding is not None:
                        yield finding
            yield from self._walk(source, population, errors, validators, child, inner_fn,
                                  inner_owner, inner_handlers)

    def _judge(self, source: Source, population: Population, errors: frozenset[str],
               validators: frozenset[str], node: ast.Raise, exc: ast.expr,
               fn: ast.FunctionDef | ast.AsyncFunctionDef | None, owner: ast.ClassDef | None,
               handlers: frozenset[str]) -> Finding | None:
        target = exc.func if isinstance(exc, ast.Call) else exc
        if isinstance(target, ast.Name) and target.id in handlers:
            return None
        qualified = source.bindings.qualify(target)
        if qualified is not None and population.resolve(qualified) in errors:
            return None
        if fn is not None and self._exempt(source, qualified, fn, owner, validators):
            return None
        if qualified is None:
            kind = RaiseKind.UNRESOLVED
        elif qualified.startswith(BUILTIN_PREFIX):
            kind = RaiseKind.BUILT_IN
        elif population.is_first_party(qualified):
            kind = RaiseKind.OURS
        else:
            kind = RaiseKind.THIRD_PARTY
        detail = f"raise {ast.unparse(target)} ({kind})"
        return Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def _exempt(source: Source, qualified: str | None,
                fn: ast.FunctionDef | ast.AsyncFunctionDef, owner: ast.ClassDef | None,
                validators: frozenset[str]) -> bool:
        """D5: the built-ins a library's protocol requires."""
        called = [d.func if isinstance(d, ast.Call) else d for d in fn.decorator_list]
        decorators = {source.bindings.qualify(d) for d in called}
        if qualified in VALIDATOR_ERRORS or qualified == VALIDATOR_REFUSAL:
            validating = [d is not None and d.split(".")[0] == PYDANTIC and d.rpartition(".")[2] in VALIDATOR_DECORATORS
                          for d in decorators]
            return fn.name in validators or any(validating)
        if qualified == CLASS_HOOK_ERROR:
            metaclass = [] if owner is None else [source.bindings.qualify(b) in METACLASS_BASES for b in owner.bases]
            return fn.name in CLASS_HOOKS or any(metaclass)
        if qualified == ABSTRACT_ERROR:
            return ABSTRACT_DECORATOR in decorators
        return False

    @staticmethod
    def _validator_functions(source: Source) -> frozenset[str]:
        """The functions this module passes to pydantic's `AfterValidator`, `BeforeValidator` or
        `PlainValidator`."""
        names: set[str] = set()
        for call in ast.walk(source.tree):
            if not isinstance(call, ast.Call):
                continue
            wrapper = source.bindings.qualify(call.func)
            if wrapper is not None and wrapper.split(".")[0] == PYDANTIC \
                    and wrapper.rpartition(".")[2] in VALIDATOR_WRAPPERS:
                names |= {a.id for a in call.args if isinstance(a, ast.Name)}
        return frozenset(names)


class LateImports(ModuleScan):
    measure = Measure.LATE_IMPORTS
    advice = ("every import in the module's top block (R4); a late import that keeps a box "
              "bootable is replaced by an injected factory")
    source = ('the owner\'s PR 11 review, 2026-11-18: "I want all imports at the top" (plan '
              'docs/plans/code-structure.md, R4; CLAUDE.md, "Code layout", rule 4)')
    not_a_fix = "loading the module inside the function with `importlib.import_module` instead of an import statement"

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        body = source.tree.body
        start = 1 if body and isinstance(body[0], ast.Expr) \
            and isinstance(body[0].value, ast.Constant) else 0
        top: set[int] = set()
        for st in body[start:]:
            if not isinstance(st, (ast.Import, ast.ImportFrom)):
                break
            top.add(id(st))
        yield from self._walk(source, source.tree, None, top)

    def _walk(self, source: Source, node: ast.AST, fn: str | None,
              top: set[int]) -> Iterator[Finding]:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.Import() | ast.ImportFrom() if id(child) not in top:
                    where = f"inside def {fn}" if fn else "after the module's top block"
                    detail = f"`{ast.unparse(child)}` {where}"
                    yield Finding(path=source.path, line=child.lineno, measure=self.measure, detail=detail)
                case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                    yield from self._walk(source, child, name, top)
                case _:
                    yield from self._walk(source, child, fn, top)


class ImportForm(ModuleScan):
    measure = Measure.IMPORT_FORM
    advice = "import our own names as `from <module> import <function or class>`, unaliased (R4)"
    source = ('the owner\'s PR 11 review, 2026-11-18: "I want them in the format `from <approot module path> import '
              '<function or class>`" (plan docs/plans/code-structure.md, R4; CLAUDE.md, "Code layout", rule 4)')
    not_a_fix = ("reaching the module through `importlib` or `sys.modules`, or renaming the name where it is "
                 "defined only so the import needs no `as`")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        for node in ast.walk(source.tree):
            match node:
                case ast.Import(names=aliases):
                    for a in aliases:
                        if population.is_first_party(a.name):
                            yield self._finding(source, node, a, "imports a module")
                case ast.ImportFrom(level=level, names=aliases) if level:
                    for a in aliases:
                        yield self._finding(source, node, a, "is relative")
                case ast.ImportFrom(module=str() as module, names=aliases) \
                        if population.is_first_party(module):
                    for a in aliases:
                        dotted = module + "." + a.name
                        if a.asname:
                            yield self._finding(source, node, a, "renames a first-party name")
                        elif a.name != "*" and population.is_module(dotted):
                            yield self._finding(source, node, a, "imports a module")

    def _finding(self, source: Source, node: ast.Import | ast.ImportFrom, alias: ast.alias,
                 why: str) -> Finding:
        named = alias.name + (f" as {alias.asname}" if alias.asname else "")
        detail = f"`{named}` {why}"
        return Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)


class DuplicatedLines(Scan):
    measure = Measure.DUPLICATED_LINES
    advice = ("the block is written once and called; a family behind one interface (CLAUDE.md, "
              "'When N things do one job'). The finding names where the other copy is")
    source = ('Fowler, "Refactoring: Improving the Design of Existing Code" (1999), the smell "Duplicated Code"; the '
              'owner, 2026-11-18: "I am concerned about code duplication" (plan, "What Aaron asked for" and §2.2)')
    not_a_fix = ("reordering, reflowing or splitting a copy into pieces under six lines so its lines stop matching "
                 "while both copies stay")

    def run(self, population: Population) -> list[Finding]:
        return self.duplicates(population, renamed=True)

    def duplicates(self, population: Population, *, renamed: bool) -> list[Finding]:
        """One finding per run of duplicated significant lines, weighing its length. `renamed`
        is the gated count; without it, names are kept (the exact count, D9)."""
        out: list[Finding] = []
        for lexed in population.lexed.values():
            written = {path: lines for path, lines in lexed.items()
                       if not (population.by_path[path].is_revision or path in population.generated)}
            out += self._findings(written, renamed)
        return out

    def _findings(self, lexed: Mapping[str, list[SignificantLine]],
                  renamed: bool) -> list[Finding]:
        places = self._places(lexed, renamed)
        partners = self._partners(places)
        return [found for path, marked in sorted(partners.items()) for found in self._blocks(path, lexed, marked)]

    def _places(self, lexed: Mapping[str, list[SignificantLine]],
                renamed: bool) -> dict[bytes, list[tuple[str, int]]]:
        """Find where each window of significant lines begins.

        Args:
            lexed: Each module's significant lines.
            renamed: Whether a window's names are renamed by first occurrence before it is compared.

        Returns:
            Each window's digest, and the module and the line each copy of it begins at; a window that is data has
            none.
        """
        places: dict[bytes, list[tuple[str, int]]] = {}
        for path, lines in lexed.items():
            starts = len(lines) - WINDOW + 1
            for start in range(starts):
                key = self._key(lines[start:start + WINDOW], renamed)
                if key is not None:
                    places.setdefault(key, []).append((path, start))
        return places

    @staticmethod
    def _partners(places: Mapping[bytes, list[tuple[str, int]]]
                  ) -> dict[str, dict[int, set[tuple[str, int]]]]:
        """Mark every line of every window found more than once with where its other copies begin.

        Args:
            places: Each window's digest, and where each copy of it begins.

        Returns:
            Each module, each of its marked lines, and the copies elsewhere that line is part of.
        """
        partners: dict[str, dict[int, set[tuple[str, int]]]] = {}
        for found in places.values():
            if len(found) < 2:
                continue
            for path, start in found:
                # Enough other places to name in a report; a window seen hundreds of times
                # needs no more than that.
                others = {(p, s) for p, s in found[:2 * PARTNERS + 1] if (p, s) != (path, start)}
                marked = partners.setdefault(path, {})
                end = start + WINDOW
                for at in range(start, end):
                    marked.setdefault(at, set()).update(others)
        return partners

    def _blocks(self, path: str, lexed: Mapping[str, list[SignificantLine]],
                marked: Mapping[int, set[tuple[str, int]]]) -> Iterator[Finding]:
        """Gather a module's marked lines into runs, each one finding.

        Args:
            path: The module.
            lexed: Each module's significant lines.
            marked: The module's marked lines, and where their other copies begin.

        Returns:
            One finding for each run of consecutive marked lines, in order.
        """
        run: list[int] = []
        for at in sorted(marked):
            if run and at != run[-1] + 1:
                yield self._block(path, lexed, run, marked)
                run = []
            run.append(at)
        yield self._block(path, lexed, run, marked)

    def _block(self, path: str, lexed: Mapping[str, list[SignificantLine]], run: list[int],
               marked: Mapping[int, set[tuple[str, int]]]) -> Finding:
        """One run of duplicated lines, naming where the other copies begin: overlapping
        windows of one copy are one place."""
        places: list[tuple[str, int]] = []
        previous: tuple[str, int] | None = None
        copies = [marked[at] for at in run]
        for p, s in sorted(set().union(*copies)):
            if previous is None or previous[0] != p or s - previous[1] >= WINDOW:
                places.append((p, s))
            previous = p, s
        named = [f"{p}:{lexed[p][s].number}" for p, s in places[:PARTNERS]]
        shown = ", ".join(named)
        more = " and elsewhere" if len(places) > PARTNERS else ""
        lines = lexed[path]
        detail = f"{len(run)} significant lines through line {lines[run[-1]].number}, also at {shown}{more}"
        return Finding(path=path, line=lines[run[0]].number, measure=self.measure, weight=len(run), detail=detail)

    @staticmethod
    def _key(window: Sequence[SignificantLine], renamed: bool) -> bytes | None:
        """The window's digest, or None when it is data (too few tokens, or no logic token)."""
        sizes = [len(line.tokens) for line in window]
        logic = [line.logic for line in window]
        if sum(sizes) < MIN_TOKENS or not any(logic):
            return None
        names: dict[str, str] = {}
        parts: list[str] = []
        for line in window:
            for tok, is_name in zip(line.tokens, line.names):
                part = names.setdefault(tok, str(len(names))) if renamed and is_name else tok
                parts.append(part)
            parts.append("\n")
        return hashlib.blake2b("\x1f".join(parts).encode("utf-8"), digest_size=16).digest()


DUPLICATES = DuplicatedLines()
FREE_FUNCTIONS = FreeFunctionLines()
LOOSE = LooseModels()
class Calculation(StrEnum):
    """What kind of calculation a call's argument is, as a finding says it (`CalculationsInCalls`)."""
    OPERATION = "an operation"                 # a + b, a - b, root / name, a | b, -a
    CONDITION = "a condition"                  # a == b, a in b, a and b, a or b, not a
    CHOICE = "a choice"                        # x if c else y
    COMPREHENSION = "a comprehension"          # [f(y) for y in ys], and a generator
    LAMBDA = "a lambda"
    FORMATTED = "a formatted string"           # f"{a} of {b}"
    ASSIGNMENT = "an assignment"               # (x := f())


class CalculationsInCalls(ModuleScan):
    measure = Measure.CALCULATIONS_IN_CALLS
    advice = "work it out on the line before the call, under a name, and pass the name"
    source = ('the owner, 2026-12-02: "Basically any kind of inline calculations, we don\'t want to be doing those '
              'inside method calls"; the fix is the refactoring "Introduce Explaining Variable" (Fowler, 1999)')
    not_a_fix = ("moving the calculation into a one-use helper, a lambda, or a variable whose name says nothing "
                 "(`tmp`, `value`)")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each calculation written as a call's argument in a module.

        Args:
            source: The module read.
            population: Every module; not read by this measure.

        Returns:
            One finding for each such argument, quoting it and naming its kind.
        """
        calls = (node for node in ast.walk(source.tree) if type(node) is ast.Call)
        for call in calls:
            for argument in (*call.args, *(keyword.value for keyword in call.keywords)):
                kind = self.kind(argument)
                if kind is not None:
                    written = ast.unparse(argument)[:QUOTED]
                    detail = f"`{written}`: {kind.value} written inside a call"
                    yield Finding(path=source.path, line=argument.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def kind(argument: ast.expr) -> Calculation | None:
        """Say which calculation an argument is.

        Args:
            argument: One argument of a call, as written.

        Returns:
            Its kind, or None for what is none: Python's own syntax, so every other kind of expression is the last
            case (a name, a constant, a call, an index, a literal).
        """
        match argument:
            case ast.UnaryOp(op=ast.Not()) | ast.BoolOp() | ast.Compare():
                return Calculation.CONDITION
            case ast.UnaryOp(operand=ast.Constant()):
                return None                                   # a negative number is a constant
            case ast.BinOp() | ast.UnaryOp():
                return Calculation.OPERATION
            case ast.IfExp():
                return Calculation.CHOICE
            case ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
                return Calculation.COMPREHENSION
            case ast.Lambda():
                return Calculation.LAMBDA
            case ast.JoinedStr():
                return Calculation.FORMATTED if StringFormats.filled(argument) else None
            case ast.NamedExpr():
                return Calculation.ASSIGNMENT
            case _:
                return None


class LongFunctions(ModuleScan):
    measure = Measure.LONG_FUNCTIONS
    advice = ("break it into the steps it does, each a method with a name and its own words, and leave "
              "the list of them")
    source = ('Fowler, "Refactoring" (1999), the smell "Long Method"; the owner, 2026-12-02: "the number of functions '
              'we have that are longer than 25 lines"')
    not_a_fix = ("cutting it into pieces named for their order (`_first_half`, `_step2`) rather than for what each "
                 "does, or packing statements onto fewer, longer lines")
    #: The most lines a function's body runs to before it is long.
    MOST: ClassVar[int] = 25
    #: The histogram's bins, each by the most lines it holds; a last bin holds every longer function.
    BINS: ClassVar[tuple[int, ...]] = (5, 10, 15, 25, 50, 100)

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each function of a module whose body is long.

        Args:
            source: The module read.
            population: Every module, which says which are generated.

        Returns:
            One finding for each function over `MOST` lines, saying how many.
        """
        for function, lines in self.lengths(source, population):
            if lines > self.MOST:
                detail = f"def {function.name}: {lines} lines"
                yield Finding(path=source.path, line=function.lineno, measure=self.measure, detail=detail)

    @classmethod
    def lengths(cls, source: Source, population: Population
                ) -> Iterator[tuple[ast.FunctionDef | ast.AsyncFunctionDef, int]]:
        """Measure every function and method of a module, at any depth.

        Args:
            source: The module read.
            population: Every module, which says which are generated.

        Returns:
            Each function with how many lines its body runs to; none for a migration revision or a generated file.
        """
        if source.is_revision or source.path in population.generated:
            return
        for node in ast.walk(source.tree):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    yield node, cls.lines(node)
                case _:
                    pass

    @staticmethod
    def lines(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
        """Count the lines a function's body runs to.

        Args:
            function: The function measured.

        Returns:
            The lines from the body's first statement to its last, the docstring left out.
        """
        documented = ast.get_docstring(function, clean=False) is not None
        body = function.body[1:] if documented else function.body
        if not body:
            return 0
        last = body[-1].end_lineno or body[-1].lineno
        first = body[0].lineno
        return last - first + 1

    @classmethod
    def histogram(cls, population: Population) -> Mapping[str, int]:
        """Count the functions of the tree by how long they are.

        Args:
            population: Every module read.

        Returns:
            Each bin, by its words and in order, with how many functions fall in it.
        """
        edges = (0, *cls.BINS)
        longest = f"over {cls.BINS[-1]}"
        names = [*(f"{low + 1}-{high}" for low, high in zip(edges, cls.BINS)), longest]
        counted = dict.fromkeys(names, 0)
        for source in population.python:
            for _function, lines in cls.lengths(source, population):
                at_least_one = max(lines, 1)
                counted[names[bisect.bisect_left(cls.BINS, at_least_one)]] += 1
        return counted


class UndocumentedArguments(ModuleScan):
    measure = Measure.UNDOCUMENTED_ARGUMENTS
    advice = ("say what each argument is in the docstring: one sentence, a blank line, then `Args:` with an "
              "entry for every parameter but `self` and `cls`")
    source = ('the owner, 2026-12-02: "can we start having docstrings with the arguments and definitions for each '
              'one"')
    not_a_fix = "an `Args:` entry that only repeats the parameter's name (`row: The row.`)"
    #: The line a docstring's list of arguments begins with.
    HEADING: ClassVar[str] = "Args:"
    #: What a method's first parameter is named: the class says what it is, so no entry is asked for it.
    OWN: ClassVar[frozenset[str]] = frozenset({"self", "cls"})

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each function of a module whose docstring leaves an argument out.

        Args:
            source: The module read.
            population: Every module, which says which are generated.

        Returns:
            One finding for each such function, naming the arguments with no entry.
        """
        if source.is_revision or source.path in population.generated:
            return
        methods = self.methods(source.tree)
        for node in ast.walk(source.tree):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    described = self.described(node)
                    is_method = node in methods
                    missing = [name for name in self.taken(node, is_method) if name not in described]
                    if missing:
                        detail = f"def {node.name}: no entry under `Args:` for {', '.join(missing)}"
                        yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)
                case _:
                    pass

    @staticmethod
    def methods(tree: ast.Module) -> frozenset[ast.FunctionDef | ast.AsyncFunctionDef]:
        """Find the functions written directly in a class's body.

        Args:
            tree: The module's syntax tree.

        Returns:
            Those functions: the ones whose first parameter may be `self` or `cls`.
        """
        classes = [node for node in ast.walk(tree) if type(node) is ast.ClassDef]
        members = {member for found in classes for member in found.body
                   if type(member) in (ast.FunctionDef, ast.AsyncFunctionDef)}
        return frozenset(members)

    @classmethod
    def taken(cls, function: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> tuple[str, ...]:
        """Name what a function takes, in the order it takes it.

        Args:
            function: The function read.
            is_method: Whether it is written directly in a class's body.

        Returns:
            Every parameter's name, `*rows` and `**options` by their bare names, without a method's `self` or `cls`.
        """
        takes = function.args
        named = [each.arg for each in (*takes.posonlyargs, *takes.args, *takes.kwonlyargs)]
        if is_method and named and named[0] in cls.OWN:
            named = named[1:]
        gathered = [each.arg for each in (takes.vararg, takes.kwarg) if each is not None]
        return (*named, *gathered)

    @classmethod
    def described(cls, function: ast.FunctionDef | ast.AsyncFunctionDef) -> frozenset[str]:
        """Read the names a docstring's `Args:` section enters.

        Args:
            function: The function whose docstring is read.

        Returns:
            Each name entered: a line at the section's own indent that begins `name:` or `name (type):`. None
            where there is no docstring or no such section.
        """
        lines = (ast.get_docstring(function) or "").splitlines()
        headings = [at for at, line in enumerate(lines) if line.strip() == cls.HEADING]
        if not headings:
            return frozenset()
        section = list(itertools.takewhile(str.strip, lines[headings[0] + 1:]))
        indents = [len(line) - len(line.lstrip()) for line in section]
        entries = [line.strip() for line, indent in zip(section, indents) if indent == indents[0]]
        names = {entry.partition(":")[0].partition("(")[0].strip().lstrip("*") for entry in entries}
        return frozenset(names)


class Filling(StrEnum):
    """How text is filled with a value, as a finding says it (`StringFormats`)."""
    FORMATTED = "an f-string"                  # f"{a} of {b}"
    FORMAT_METHOD = "a .format call"           # template.format(name=name)
    PERCENT = "a % on text"                    # "%s of %s" % (a, b)
    JOINED = "a + on text"                     # "Dear " + name, and text += "."
    TEMPLATE = "a template literal"            # TypeScript: `${a} of ${b}`


class StringFormats(ModuleScan):
    """One finding per place text is filled with a value (`Filling`). A `.format(…)` call counts whatever it is
    called on: the syntax cannot tell a template held by a name from another `format`. A `+` chain counts once.
    Not counted:
      text with nothing filled in, a docstring, an annotation: nothing is filled;
      `"".join(…)` and logging's own `%s` arguments: no format of the syntax;
      a `%` with a name on its left: the syntax cannot tell it from a remainder;
      a migration revision and a generated file: their generator's output."""
    measure = Measure.STRING_FORMATS
    advice = ('a log line\'s values are keyword fields on the logger (CLAUDE.md, "How to log"); an error\'s words '
              'live in its exception class in errors.py (CLAUDE.md, "Code layout", rule 3)')
    source = ('the owner, 2026-12-03: "we should count the number of formats (f-strings and other bullshit '
              'filling)"')
    not_a_fix = ('swapping one way of filling for another: a + for an f-string, "".join, or str() then '
                 'concatenation')

    def run(self, population: Population) -> list[Finding]:
        """Find every place text is filled: Python by its syntax, the web app's TypeScript by its tokens.

        Args:
            population: Every module read.

        Returns:
            The findings, Python's first.
        """
        written = [s for s in population.sources if s.language is Language.TYPESCRIPT
                   and s.path != UNREAD and s.path not in population.generated]
        templates = [f for s in written for f in self.templates(s)]
        return [*super().run(population), *templates]

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each place a Python module fills text with a value.

        Args:
            source: The module read.
            population: Every module, which says which are generated.

        Returns:
            One finding for each, quoting it and naming how it fills.
        """
        if source.is_revision or source.path in population.generated:
            return
        nodes = list(ast.walk(source.tree))
        inner = self.inner(nodes)
        for node in nodes:
            filling = None if id(node) in inner else self.filling(node)
            if filling is not None:
                written = ast.unparse(node)[:QUOTED]
                detail = f"`{written}`: {filling.value}"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    def templates(self, source: Source) -> Iterator[Finding]:
        """Find each template literal of a TypeScript module that fills a value.

        Args:
            source: The module read.

        Returns:
            One finding for each, quoting it.
        """
        for row, kind, text in TypeScriptLexer._raw(source):
            if kind is TsToken.STRING and text.startswith(TEMPLATE_QUOTE) and TEMPLATE_FILL in text:
                written = text[:QUOTED]
                detail = f"{written}: {Filling.TEMPLATE.value}"
                yield Finding(path=source.path, line=row, measure=self.measure, detail=detail)

    @classmethod
    def filling(cls, node: ast.AST) -> Filling | None:
        """Say how a piece of syntax fills text, if it does.

        Args:
            node: Any node of a module, but a format spec or a link below the top of a `+` chain (`inner`).

        Returns:
            How it fills; None for what fills nothing: Python's own syntax, so every other node is the last case.
        """
        match node:
            case ast.JoinedStr() if cls.filled(node):
                return Filling.FORMATTED
            case ast.Call(func=ast.Attribute(attr=method)) if method == FORMAT:
                return Filling.FORMAT_METHOD
            case ast.BinOp(op=ast.Mod(), left=ast.Constant(value=str())):
                return Filling.PERCENT
            case ast.BinOp(op=ast.Add()) if cls.joins(cls.links(node)):
                return Filling.JOINED
            case ast.AugAssign(op=ast.Add(), value=value) if cls.texts(cls.links(value)):
                return Filling.JOINED
            case _:
                return None

    @staticmethod
    def filled(node: ast.JoinedStr) -> bool:
        """Say whether an f-string holds a value.

        Args:
            node: The f-string.

        Returns:
            Whether any part of it is a value filled in.
        """
        values = [part for part in node.values if type(part) is ast.FormattedValue]
        return bool(values)

    @staticmethod
    def text(node: ast.expr) -> bool:
        """Say whether an expression is text written out.

        Args:
            node: The expression.

        Returns:
            Whether it is a string or an f-string.
        """
        return type(node) is ast.JoinedStr or (type(node) is ast.Constant and type(node.value) is str)

    @classmethod
    def texts(cls, links: Sequence[ast.expr]) -> bool:
        """Say whether any link of a `+` chain is text written out.

        Args:
            links: The chain's links.

        Returns:
            Whether one is.
        """
        written = [cls.text(link) for link in links]
        return any(written)

    @classmethod
    def joins(cls, links: Sequence[ast.expr]) -> bool:
        """Say whether a `+` chain joins text written out to something that is not.

        Args:
            links: The chain's links.

        Returns:
            Whether some link is text written out and some is not.
        """
        written = [cls.text(link) for link in links]
        return any(written) and not all(written)

    @classmethod
    def links(cls, node: ast.expr) -> list[ast.expr]:
        """Read the links of a `+` chain, in order.

        Args:
            node: The chain's top, or any expression (a chain of one link).

        Returns:
            Each operand that is not itself a `+`.
        """
        match node:
            case ast.BinOp(op=ast.Add(), left=left, right=right):
                return [*cls.links(left), *cls.links(right)]
            case _:
                return [node]

    @classmethod
    def inner(cls, nodes: Iterable[ast.AST]) -> frozenset[int]:
        """Find the nodes counted as part of another: a format spec, and a `+` below the top of its chain.

        Args:
            nodes: Every node of a module.

        Returns:
            Their ids.
        """
        found: set[int] = set()
        for node in nodes:
            match node:
                case ast.FormattedValue(format_spec=ast.JoinedStr() as spec):
                    found.add(id(spec))
                case ast.BinOp(op=ast.Add(), left=left, right=right):
                    found |= cls.chained(left, right)
                case ast.AugAssign(op=ast.Add(), value=value):
                    found |= cls.chained(value)
                case _:
                    pass
        return frozenset(found)

    @staticmethod
    def chained(*sides: ast.expr) -> set[int]:
        """Find which sides of a `+` are themselves a `+`.

        Args:
            sides: The sides.

        Returns:
            Their ids.
        """
        added = {id(side) for side in sides if type(side) is ast.BinOp and type(side.op) is ast.Add}
        return added


class ConstantsOutsideSettings(ModuleScan):
    """One finding per name bound to a fixed value (`fixed`) at module level or directly in a class body, in a file
    that is not its application's settings file. Not counted:
      the settings file, a migration revision and a generated file: their generator's output;
      an enum's members: every name its body binds is one;
      a model's field default: a name annotated, not ClassVar, in a pydantic model, a dataclass or a NamedTuple;
      a dunder name, `__all__` among them: Python's own;
      a type alias (`TypeAlias`), and what TypeVar, ParamSpec, TypeVarTuple or NewType makes: a type;
      a name bound to another name, an enum member, or anything holding one: not a fixed value;
      a test: outside the population, as for every measure here."""
    measure = Measure.CONSTANTS_OUTSIDE_SETTINGS
    advice = "name it in the application's settings file and import it"
    source = ('the owner, 2026-12-03: "the number of constants in files not centralized in settings, even if '
              'they\'re declared within the namespace of a class"; and 2026-12-02, of the connectors\' fixed values: '
              '"these should be in the centralized settings.py file" (prototypes/connectors/_shared/settings.py)')
    not_a_fix = ('moving the value onto a class, an instance attribute or a function default, or into a second '
                 '"constants" module that is not the settings file')
    #: What a finding names as where a name at module level is bound; in a class, it names the class.
    MODULE: ClassVar[str] = "the module"

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each name a module binds to a fixed value.

        Args:
            source: The module read.
            population: Every module, which says which are generated, which classes are models and which enums.

        Returns:
            One finding for each, quoting it and saying where it is bound.
        """
        own = source.path == source.application.layout.settings
        if own or source.is_revision or source.path in population.generated:
            return
        for owner, name, value, line in self.bound(source, population):
            if self.fixed(value, source.bindings):
                written = ast.unparse(value)[:QUOTED]
                where = self.MODULE if owner is None else owner
                detail = f"`{name} = {written}` in {where}"
                yield Finding(path=source.path, line=line, measure=self.measure, detail=detail)

    def bound(self, source: Source, population: Population) -> Iterator[tuple[str | None, str, ast.expr, int]]:
        """Read every name a module binds at module level or directly in a class body that is not an enum.

        Args:
            source: The module read.
            population: Every module, which says which classes are models and which enums.

        Returns:
            Each binding's class (None at module level, else its name inside the module), name, value and line.
        """
        for statement in self.statements(source.tree):
            yield from self.named(None, statement, source.bindings, False)
        module = source.dotted + "."
        for qualified, node in source.module_classes:
            if qualified not in population.enums:
                owner = qualified.removeprefix(module)
                is_model = qualified in population.models
                for statement in self.statements(node):
                    yield from self.named(owner, statement, source.bindings, is_model)

    @classmethod
    def statements(cls, node: ast.AST) -> Iterator[ast.Assign | ast.AnnAssign]:
        """Find the assignments of one scope, inside its `if`, `try`, `with` and loops but not its functions or classes.

        Args:
            node: The module or the class.

        Returns:
            Each assignment, in order.
        """
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.Assign() | ast.AnnAssign():
                    yield child
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                    pass
                case ast.stmt() | ast.excepthandler() | ast.match_case():
                    yield from cls.statements(child)
                case _:
                    pass

    @classmethod
    def named(cls, owner: str | None, statement: ast.Assign | ast.AnnAssign, bindings: Bindings,
              is_model: bool) -> Iterator[tuple[str | None, str, ast.expr, int]]:
        """Read the names one assignment binds, but those the class docstring leaves out.

        Args:
            owner: The class it is in, None at module level.
            statement: The assignment.
            bindings: What the module's names refer to.
            is_model: Whether the class is a model, whose annotated names are its fields.

        Returns:
            Each name kept, as `bound` says it.
        """
        match statement:
            case ast.Assign(targets=targets, value=value):
                names = [target.id for target in targets if type(target) is ast.Name]
            case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation, value=ast.expr() as value):
                marked = bindings.qualify(annotation)
                field = is_model and marked not in CLASS_VARS
                names = [] if field or marked in TYPE_ALIASES else [name]
            case _:
                return
        made = cls.called(value.func) if type(value) is ast.Call else None
        if made in TYPE_MAKERS:
            return
        for name in names:
            if not (name.startswith("__") and name.endswith("__")):
                yield owner, name, value, statement.lineno

    @classmethod
    def fixed(cls, value: ast.expr, bindings: Bindings) -> bool:
        """Say whether a value is fixed: written out from literals alone.

        Args:
            value: What a name is bound to.
            bindings: What the module's names refer to.

        Returns:
            Whether it is text, bytes, a number or a truth value; arithmetic of those; a tuple, list, set or
            dictionary of them, not empty; or a class built from them alone (`timedelta(minutes=1)`). None and
            `...` are placeholders. Python's own syntax, so every other expression is the last case.
        """
        match value:
            case ast.Constant(value=held):
                return held is not None and held is not Ellipsis
            case ast.JoinedStr():
                return not StringFormats.filled(value)
            case ast.UnaryOp(operand=operand):
                return cls.fixed(operand, bindings)
            case ast.BinOp(left=left, right=right):
                return cls.fixed(left, bindings) and cls.fixed(right, bindings)
            case ast.Tuple(elts=items) | ast.List(elts=items) | ast.Set(elts=items):
                return cls.all_fixed(items, bindings)
            case ast.Dict(keys=keys, values=items) if None not in keys:
                return cls.all_fixed([*keys, *items], bindings)
            case ast.Call(func=func, args=items, keywords=keywords) if cls.constructs(func, bindings):
                given = [keyword.value for keyword in keywords]
                return cls.all_fixed([*items, *given], bindings)
            case _:
                return False

    @classmethod
    def all_fixed(cls, items: Sequence[ast.expr | None], bindings: Bindings) -> bool:
        """Say whether a display's or a call's items are all fixed, and there is one at least.

        Args:
            items: The items.
            bindings: What the module's names refer to.

        Returns:
            Whether there are some and each is fixed.
        """
        each = [item is not None and cls.fixed(item, bindings) for item in items]
        return bool(each) and all(each)

    @classmethod
    def constructs(cls, func: ast.expr, bindings: Bindings) -> bool:
        """Say whether a call builds an object of a class, by how the callee is named.

        Args:
            func: What is called.
            bindings: What the module's names refer to.

        Returns:
            Whether it is a class in CapWords (PEP 8) or one of `LOWER_CASE_TYPES`.
        """
        called = cls.called(func) or ""
        return bindings.qualify(func) in LOWER_CASE_TYPES or called[:1].isupper()

    @staticmethod
    def called(func: ast.expr) -> str | None:
        """Read the last name of what is called.

        Args:
            func: What is called.

        Returns:
            `Path` for `Path` and `pathlib.Path`; None for what is no name.
        """
        match func:
            case ast.Name(id=name) | ast.Attribute(attr=name):
                return name
            case _:
                return None


class TextKeyedDictionaries(ModuleScan):
    """One finding per dictionary made with a key of text: a display (`{…}`) with a key written as text, and a
    `dict(…)` call given keyword arguments, the same thing spelled differently. A dictionary inside another is its
    own. Not counted:
      a dictionary whose keys are all enum members, ids or other names: an enum-keyed registry is allowed (CLAUDE.md,
      "Clean as you go", rule 3);
      an empty `{}`, a set and a comprehension: no key written as text;
      a text key read or stored by subscript (`row["id"]`) or written in an annotation: no dictionary is made;
      a migration revision and a generated file: their generator's output."""
    measure = Measure.TEXT_KEYED_DICTIONARIES
    advice = ("a frozen pydantic model in the application's domains.py, or the typed keyword arguments the callee "
              "takes")
    source = ('the owner, 2026-12-03: "also anytime a dictionary is created with a string key e.g. `named = '
              '{"account": account} if account else {}`"; CLAUDE.md, "Clean as you go", rule 3: "Typed objects, not '
              'dictionaries. … No `dict[str, Any]`, no `**{...}` kwargs, no inline `extra={...}` log dicts"')
    not_a_fix = "`dict(account=account)`, filling an empty `{}` key by key, or lifting the key's text into a constant"

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each dictionary a module makes with a key of text.

        Args:
            source: The module read.
            population: Every module, which says which are generated.

        Returns:
            One finding for each, quoting it.
        """
        if source.is_revision or source.path in population.generated:
            return
        yield from self.quoted(source, self.keyed_by_text, ": a dictionary keyed by text")

    @staticmethod
    def keyed_by_text(node: ast.AST, bindings: Bindings) -> bool:
        """Say whether a piece of syntax makes a dictionary with a key of text.

        Args:
            node: Any node of a module.
            bindings: What the module's names refer to.

        Returns:
            Whether it is a display with a key written as text, or `dict` called with keyword arguments: Python's
            own syntax, so every other node is the last case.
        """
        match node:
            case ast.Dict(keys=keys):
                texts = [key is not None and StringFormats.text(key) for key in keys]
                return any(texts)
            case ast.Call(func=func, keywords=keywords) if bindings.qualify(func) == BUILTIN_DICT:
                named = [keyword.arg is not None for keyword in keywords]
                return any(named)
            case _:
                return False


CONSTANTS = ConstantsOutsideSettings()


class RepeatedConstants(Scan):
    """One finding per declaration of a fixed value that another declaration also holds, in its file or another, a
    settings file among them: the declarations `ConstantsOutsideSettings` reads. A literal, or arithmetic of literals,
    is compared by what it works out to (`20 * 1024 * 1024` is `20971520`); any other value by its syntax as written,
    so a class built from literals by its call, a collection by its contents in their order. Not counted:
      a value holding no number of `LARGE` or more and no text of `LONG` characters or more: it repeats by coincidence;
      a migration revision and a generated file: their generator's output; Swift and TypeScript: not read here."""
    measure = Measure.REPEATED_CONSTANTS
    advice = ("declare it once, in the application's settings file, and import it; a value more than one application "
              "needs is written from one definition, never typed again")
    source = ('the owner, 2026-12-03: "can we add a ci test for the number of times a constant is declared in the '
              'codebase?", after "shouldn\'t each default be set in one place?"')
    not_a_fix = ("spelling the same value differently so it no longer compares equal (`20 * 1024 * 1024` as "
                 "`20971520`, a string split in two), or deriving it by arithmetic from an unrelated constant")
    #: The smallest number, and the fewest characters of text, that do not repeat by coincidence.
    LARGE: ClassVar[int] = 10_000
    LONG: ClassVar[int] = 6

    def run(self, population: Population) -> list[Finding]:
        """Find each declaration whose value another declaration also holds.

        Args:
            population: Every module read.

        Returns:
            One finding for each declaration of a value declared more than once.
        """
        held: dict[Hashable, list[tuple[str, int, str]]] = {}
        for source in population.python:
            for compared, place in self.declared(source, population):
                held.setdefault(compared, []).append(place)
        repeated = [places for places in held.values() if len(places) > 1]
        return [self.finding(place, places) for places in repeated for place in places]

    def declared(self, source: Source, population: Population) -> Iterator[tuple[Hashable, tuple[str, int, str]]]:
        """Read a module's declarations of a fixed value that does not repeat by coincidence.

        Args:
            source: The module read.
            population: Every module, which says which are generated, which classes are models and which enums.

        Returns:
            Each one's value as compared, and its place: path, line and how it is written.
        """
        if source.is_revision or source.path in population.generated:
            return
        for _owner, name, value, line in CONSTANTS.bound(source, population):
            if CONSTANTS.fixed(value, source.bindings) and self.telling(value):
                written = ast.unparse(value)[:QUOTED]
                yield self.compared(value), (source.path, line, f"`{name} = {written}`")

    def finding(self, place: tuple[str, int, str], places: Sequence[tuple[str, int, str]]) -> Finding:
        """Make the finding of one declaration of a value declared more than once.

        Args:
            place: The declaration: path, line and how it is written.
            places: Every declaration of its value, it among them.

        Returns:
            The finding, naming at most `PARTNERS` of the others.
        """
        path, line, written = place
        others = [f"{at}:{row}" for at, row, _ in places if (at, row) != (path, line)]
        shown = ", ".join(others[:PARTNERS])
        detail = f"{written}: also declared at {shown}"
        return Finding(path=path, line=line, measure=self.measure, detail=detail)

    @classmethod
    def compared(cls, value: ast.expr) -> Hashable:
        """Say what a fixed value is compared as.

        Args:
            value: The value as written.

        Returns:
            What it works out to, when it is a literal or arithmetic of literals; else its syntax as written.
        """
        worked = cls.worked_out(value)
        return ast.dump(value) if worked is None else worked

    @classmethod
    def worked_out(cls, value: ast.expr) -> Worked | None:
        """Work out a literal or arithmetic of literals.

        Args:
            value: The value as written.

        Returns:
            What it is worth; None for anything else: Python's own syntax, so every other expression is the last case.
        """
        match value:
            case ast.Constant(value=str() | bytes() | int() | float() | complex() as held):
                return held
            case ast.UnaryOp(op=op, operand=operand):
                held = cls.worked_out(operand)
                return None if held is None else UNARY[type(op)](held)
            case ast.BinOp(left=left, op=op, right=right):
                first, second = cls.worked_out(left), cls.worked_out(right)
                return None if first is None or second is None else BINARY[type(op)](first, second)
            case _:
                return None

    @classmethod
    def telling(cls, value: ast.expr) -> bool:
        """Say whether a fixed value is one that does not repeat by coincidence.

        Args:
            value: The value as written.

        Returns:
            Whether it, worked out, or else a literal written in it, is too large or too long (`tells`).
        """
        worked = cls.worked_out(value)
        literals = [node.value for node in ast.walk(value) if type(node) is ast.Constant]
        held = literals if worked is None else [worked]
        told = [cls.tells(each) for each in held]
        return any(told)

    @classmethod
    def tells(cls, held: Worked) -> bool:
        """Say whether one value is too large or too long to repeat by coincidence.

        Args:
            held: The value.

        Returns:
            Whether it is text of `LONG` characters or more, or a number, not True or False, of `LARGE` or more.
        """
        match held:
            case str() | bytes():
                return len(held) >= cls.LONG
            case bool():
                return False
            case int() | float() | complex():
                return abs(held) >= cls.LARGE
            case _:
                assert_never(held)


class TextKeyReads(Scan):
    """One finding per value read out of a dictionary by a text key written in the code: in Python a subscript by a
    string (`raw["id"]`) and `.get("id")` or `.get("id", default)`; in Swift and TypeScript, read by the tokenizer
    (`TS_TOKEN`), a string between `[` and `]` right after the end of an expression (`ENDS_AN_EXPRESSION`, or a word
    not in `OPENS_A_LIST_AFTER`). Not counted: a subscript by a name, a number or an enum member; a key stored
    (`raw["id"] = x`) or deleted; a migration revision and a generated file; the one file left out by name (`UNREAD`)."""
    measure = Measure.TEXT_KEY_READS
    advice = ("read another company's data once into that company's class (a pydantic model in vendors/<company>.py "
              "or the client's file; a Decodable struct in Swift; a parsed type in TypeScript) and use it by "
              "attribute after that")
    source = ('the owner, 2026-12-03, on pull request 82, of `let msgID = raw["id"] as? String ?? ""`: "raw["id"] '
              'this is a codesmell we should be counting in ci quality"')
    not_a_fix = "a helper function that takes the key, getattr, a key built from parts, or a constant holding its text"

    def run(self, population: Population) -> list[Finding]:
        """Find every value read by a text key: Python by its syntax, Swift and TypeScript by their tokens.

        Args:
            population: Every module read.

        Returns:
            The findings, Python's first.
        """
        read = [s for s in population.sources if s.path not in population.generated and s.path != UNREAD]
        python = [s for s in read if s.language is Language.PYTHON and not s.is_revision]
        quoted = [f for s in python for f in self.quoted(s, self.reads_by_text, "")]
        tokens = [f for s in read if s.language is not Language.PYTHON for f in self.tokens(s)]
        return [*quoted, *tokens]

    @staticmethod
    def reads_by_text(node: ast.AST, bindings: Bindings) -> bool:
        """Say whether a piece of Python reads a value by a text key.

        Args:
            node: Any node of a module.
            bindings: What the module's names refer to.

        Returns:
            Whether it is a subscript by a string of anything but a type (`Literal["a"]`, `list["Row"]`), or `.get` by
            a string that is no path or address (`http.get("/me")` is a request): Python's own syntax, so every other
            node is the last case.
        """
        match node:
            case ast.Subscript(value=value, slice=ast.Constant(value=str()), ctx=ast.Load()):
                typed = bindings.qualify(value) or ""
                return typed.partition(".")[0] not in TYPE_MODULES and typed not in BUILTIN_TYPES
            case ast.Call(func=ast.Attribute(attr=method), args=[ast.Constant(value=str() as key), *_]):
                return method == GET and not key.startswith(PATH_MARK) and URL_MARK not in key
            case _:
                return False

    def tokens(self, source: Source) -> Iterator[Finding]:
        """Find each value a Swift or TypeScript module reads by a text key.

        Args:
            source: The module read.

        Returns:
            One finding for each, quoting it.
        """
        raw = TypeScriptLexer._raw(source)
        after = [text for _, _, text in raw[4:]] + [""]
        for (_, kind, before), (row, _, opened), (_, key_kind, key), (_, _, closed), then in zip(
                raw, raw[1:], raw[2:], raw[3:], after):
            subscript = opened == OPEN and closed == CLOSE and key_kind is TsToken.STRING and TEMPLATE_FILL not in key
            if subscript and then != ASSIGNMENT and self.ends_a_value(kind, before):
                detail = f"`{before}[{key}]`"
                yield Finding(path=source.path, line=row, measure=self.measure, detail=detail)

    @staticmethod
    def ends_a_value(kind: TsToken, text: str) -> bool:
        """Say whether a Swift or TypeScript token ends an expression that holds a value, so a `[` after it subscripts.

        Args:
            kind: The token's kind.
            text: The token.

        Returns:
            Whether it is `)`, `]`, `?` or `!`, or a name that is no word opening a list and no type: a type is in
            CapWords (`Row["id"]` is a type's field, in TypeScript).
        """
        named = kind is TsToken.NAME and text not in OPENS_A_LIST_AFTER and not text[:1].isupper()
        return named or text in ENDS_AN_EXPRESSION


SCANS: Mapping[Measure, Scan] = Scan.registry(
    FREE_FUNCTIONS, DUPLICATES, Dataclasses(), LOOSE, ForeignRaises(), LateImports(),
    ImportForm(), CalculationsInCalls(), LongFunctions(), UndocumentedArguments(), StringFormats(),
    CONSTANTS, TextKeyedDictionaries(), RepeatedConstants(), TextKeyReads())


class Floor(RootModel[dict[str, dict[Measure, int]]]):
    """The baseline: `{path: {measure: count}}`, only modules and measures above zero, sorted.
    An unknown measure in the file fails here, at the boundary."""

    @classmethod
    def load(cls, path: pathlib.Path = BASELINE) -> Floor:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def dump(self, path: pathlib.Path = BASELINE) -> None:
        data = {p: {m.value: n for m, n in sorted(c.items())}
                for p, c in sorted(self.root.items())}
        text = json.dumps(data, indent=1) + "\n"
        path.write_text(text, encoding="utf-8")


class Verdict(BaseModel):
    """A scan judged against the floor. Empty lists everywhere means green."""
    model_config = ConfigDict(frozen=True)

    rose: list[str] = Field(default_factory=list)          # "path measure"
    fell: list[str] = Field(default_factory=list)          # "path measure"
    stale: list[str] = Field(default_factory=list)         # floor entries for gone modules
    exemptions: list[str] = Field(default_factory=list)    # exemption entries out of step

    @property
    def raises(self) -> bool:
        return bool(self.rose)

    @property
    def ok(self) -> bool:
        return not (self.rose or self.fell or self.stale or self.exemptions)


class Ratchet(BaseModel):
    """The scans over one population, and their judgement against a floor."""
    model_config = ConfigDict(frozen=True)

    population: Population

    @classmethod
    def of_tree(cls) -> Ratchet:
        return cls(population=Population.of_tree())

    @functools.cached_property
    def findings(self) -> Mapping[Measure, tuple[Finding, ...]]:
        return {m: tuple(scan.run(self.population)) for m, scan in SCANS.items()}

    @functools.cached_property
    def counts(self) -> Floor:
        """The tree's numbers, in the floor's shape."""
        out: dict[str, dict[Measure, int]] = {}
        for measure, found in self.findings.items():
            for f in found:
                per = out.setdefault(f.path, {})
                per[measure] = per.get(measure, 0) + f.weight
        ordered = {p: dict(sorted(c.items())) for p, c in sorted(out.items())}
        return Floor(ordered)

    def exemption_problems(self) -> list[str]:
        """Every exemption entry out of step with the tree: its module gone, or nothing to exempt."""
        problems: list[str] = []
        listed = [*((p, "FUNCTION_MODULES") for p in FUNCTION_MODULES),
                  *((p, "STDLIB_ONLY") for p in STDLIB_ONLY),
                  *((p, "MODEL_HOMES") for p in MODEL_HOMES)]
        problems += [f"STALE exemption: {table} names {path}, which is not in the population; delete the entry"
                     for path, table in listed if path not in self.population.paths]
        for path in FUNCTION_MODULES:
            source = self.population.by_path.get(path)
            if source is not None and not any(FREE_FUNCTIONS.all_findings(source)):
                idle = f"IDLE exemption: FUNCTION_MODULES names {path}, which has no free function; delete the entry"
                problems.append(idle)
        for path in MODEL_HOMES:
            source = self.population.by_path.get(path)
            if source is not None and not any(LOOSE.all_findings(source, self.population)):
                idle = f"IDLE exemption: MODEL_HOMES names {path}, which has no public model; delete the entry"
                problems.append(idle)
        return problems

    def compare(self, floor: Floor) -> tuple[Verdict, str]:
        """Judge the tree against `floor`. Returns the verdict and a report naming every offender
        and what to do about it."""
        named = set(self.counts.root) | set(floor.root)
        rose: list[str] = []
        fell: list[str] = []
        stale: list[str] = []
        lines: list[str] = []
        for path in sorted(named):
            if path not in self.population.paths:
                gone = f"STALE floor entry {path}: the module is no longer in the population; regenerate: {REGENERATE}"
                stale.append(path)
                lines.append(gone)
                continue
            for measure in Measure:
                lines += self._judged(path, measure, floor, rose, fell)
        exemptions = self.exemption_problems()
        lines += exemptions
        verdict = Verdict(rose=rose, fell=fell, stale=stale, exemptions=exemptions)
        return verdict, "\n".join(lines)

    def _judged(self, path: str, measure: Measure, floor: Floor, rose: list[str], fell: list[str]) -> list[str]:
        """Judge one measure of one module against its floor.

        Args:
            path: The module.
            measure: The measure.
            floor: The floor.
            rose: The rises found so far, added to when this one rose.
            fell: The falls found so far, added to when this one fell.

        Returns:
            What the report says of it: a rise, with the findings in the module; a fall; nothing when it held.
        """
        n = self.counts.root.get(path, {}).get(measure, 0)
        had = floor.root.get(path, {}).get(measure, 0)
        label = f"{path} {measure}"
        if n > had:
            rose.append(label)
            unnamed = " (a module the floor does not name starts at zero)" if path not in floor.root else ""
            scan = SCANS[measure]
            return [f"ROSE {label}: {n}, floor {had}{unnamed}. The fix: {scan.advice}. Not a fix: {scan.not_a_fix}.",
                    *self._shown(path, measure)]
        if n < had:
            fell.append(label)
            return [f"FELL {label}: {had} -> {n}. {FALLEN}"]
        return []

    def _shown(self, path: str, measure: Measure) -> list[str]:
        mine = [f for f in self.findings[measure] if f.path == path]
        found = sorted(mine, key=Finding.position)
        out = [f"    {f.describe()}" for f in found[:SHOWN]]
        if len(found) > SHOWN:
            more = len(found) - SHOWN
            rest = f"    … and {more} more: python -m tools.ci.quality.structure_ratchet --show {path}"
            out.append(rest)
        return out

    def write(self, path: pathlib.Path = BASELINE) -> tuple[bool, str]:
        """Lower the floor to the tree. Refuses, writing nothing, if any number would go up."""
        if not path.exists():
            return False, f"{path} is absent; --write only lowers an existing floor (see --init)"
        verdict, report = self.compare(Floor.load(path))
        if verdict.raises:
            return False, ("REFUSED: regenerating would raise the floor. Fix the code instead.\n"
                           + report)
        self.counts.dump(path)
        return True, report or "the floor already matches the tree"

    def init(self, path: pathlib.Path = BASELINE) -> tuple[bool, str]:
        """Create the floor from the tree, only when there is none."""
        if path.exists():
            return False, f"{path} exists; use --write, which can only lower it"
        self.counts.dump(path)
        return True, f"wrote {path}"

    def summary(self) -> Iterator[str]:
        per_app: dict[Application, int] = {}
        for s in self.population.sources:
            per_app[s.application] = per_app.get(s.application, 0) + 1
        modules = [f"{a}={n}" for a, n in sorted(per_app.items())]
        weights = {m: [f.weight for f in found] for m, found in self.findings.items()}
        measures = [f"{m}={sum(found)}" for m, found in weights.items()]
        exact = [f.weight for f in DUPLICATES.duplicates(self.population, renamed=False)]
        lengths = [f"{name}={count}" for name, count in LongFunctions.histogram(self.population).items()]
        yield "modules " + " ".join(modules)
        yield " ".join(measures)
        yield f"duplicated_lines exact (names kept, not gated)={sum(exact)}"
        yield "function lengths (lines of body, docstring left out) " + " ".join(lengths)

    def show(self, path: str) -> Iterator[str]:
        for measure, found in self.findings.items():
            mine = [f for f in found if f.path == path]
            for f in sorted(mine, key=Finding.position):
                yield f"[{measure}] {f.describe()}"


class Cli:
    """`python -m tools.ci.quality.structure_ratchet [--write | --init | --show PATH]`."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
        g = ap.add_mutually_exclusive_group()
        g.add_argument("--write", action="store_true",
                       help="lower the floor to the tree; refuses any raise")
        g.add_argument("--init", action="store_true", help="create the floor when it is absent")
        g.add_argument("--show", metavar="PATH", help="every finding in one module")
        args = ap.parse_args(argv)
        ratchet = Ratchet.of_tree()
        if args.write or args.init:
            ok, message = ratchet.write() if args.write else ratchet.init()
            print(message)
            return 0 if ok else 1
        if args.show:
            print(*ratchet.show(args.show), sep="\n")
            return 0
        print(*ratchet.summary(), sep="\n")
        if not BASELINE.exists():
            absent = f"no floor at {BASELINE}; create it with --init"
            print(absent)
            return 1
        verdict, report = ratchet.compare(Floor.load())
        if report:
            print(report)
        return 0 if verdict.ok else 1


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
