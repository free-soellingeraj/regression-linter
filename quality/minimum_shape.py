"""THE MINIMUM'S SHAPE — the code rules of the minimum, held over every CODE file of the manifest.

Aaron, 2026-11-19: "In general most should be in classes - files filled with private functions,
string references on dicts or just referring to anything by strings is a smell." The rules are
`docs/plans/minimum-e2e.md` §7.1, one `Rule` each; §7.3 specifies this scan. The
population is the manifest's CODE files (`tools/ci/quality/minimum_set.py`): Python by AST, TypeScript and
Swift by the structure ratchet's tokenizer. Nothing here imports the code it reads.

THE RULES, and what the scan finds for each (a finding is a `Breach`):

  1 CLASSES          a function outside every class (the structure ratchet's free functions);
  2 FAMILIES         a concrete public method of an ABC that is not `@final`: the family's
                     shared method is final and a variant fills only the holes;
  3 CLOSED_VOCABULARY  `dict[str, …]` or `Mapping[str, …]` in an annotation; `.get("…")`,
                     `.pop("…")`, `x["…"]`, `getattr(x, "…")`; a comparison against a string
                     literal (`==`, `in ("…", …)`, `case "…"`); TypeScript's `Record<string, …>`;
                     Swift's `== "…"` and `case "…"`;
  4 TYPED_LAYERS     `Any`, `JsonValue`, `Json` or `object` in an annotation; TypeScript's `any`
                     and its `as` casts (`as const` aside);
  5 NO_TYPE_TESTS    `isinstance`, `issubclass`, `hasattr`, `type(x) is …`;
  6 TYPED_IDS        a parameter or field named `id` or `…_id` typed `str`, `int`, `bytes` or
                     `UUID`; splitting a string on `":"`;
  7 LAYOUT           the structure ratchet's DATACLASSES, LOOSE_MODELS, FOREIGN_RAISES,
                     LATE_IMPORTS and IMPORT_FORM, the annotation ratchet's unannotated
                     functions, the logger ratchet's `logging.getLogger`, and a pydantic model
                     straight off `BaseModel` that is not frozen: all at zero over the manifest.
                     LOOSE_MODELS leaves out the settings file, which holds its groups of settings;
  8 ONE_WAY          the structure ratchet's DUPLICATED_LINES over the manifest alone, and a
                     closed set (an Enum's values) declared in two files;
  9 SQL_IN_REPOSITORIES  SQL text, or SQLAlchemy's `text(…)`, outside a `repositories/` folder;
 10 LOUD_EXCEPTIONS  a bare `except:`, `except Exception` or `except BaseException`.

WHERE A RULE DOES NOT APPLY is written down, each entry with its reason and held exact (an entry
that allows nothing is red): `BOUNDARIES`, where foreign data is parsed once into ours and only
there indexed (rules 3 to 5), each naming whose data; and `EXEMPTIONS`, where a framework or a
work loop requires the shape. `if __name__ == "__main__"` is never on trial.

NOT_YET_SHAPED (`tools/ci/quality/not_yet_shaped.json`) names, per file, the rules it still breaks, exact
both ways: a file that now keeps a rule must leave the list, and a file that breaks a rule not
listed is red. It was generated once from the manifest (`--init`) and may only shrink:

    prototypes/server/.venv/bin/python -m tools.ci.quality.minimum_shape --write

drops what the tree has shaped and REFUSES to add a pair. A file new to the manifest is shaped
before it joins, or joins with its rules by a hand edit the reviewer reads (plan §11). The list
ends empty.
"""
from __future__ import annotations

import argparse
import ast
import functools
import json
import pathlib
import sys
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, RootModel

from tools.ci.quality.annotation_ratchet import scan_source
from tools.ci.quality.minimum_set import REPO, FileKind, FloorAction, Manifest, RepoPath, Stage
from tools.ci.quality.stdlib_logger_ratchet import calls_get_logger
from tools.ci.quality.structure_ratchet import (
    DUPLICATES, TS_TOKEN, Dataclasses, ForeignRaises, ImportForm, LateImports, LooseModels,
    ModuleScan, Population, Source, TsToken,
)

NOT_YET_SHAPED = REPO / "tools" / "ci" / "quality" / "not_yet_shaped.json"
REGENERATE = "prototypes/server/.venv/bin/python -m tools.ci.quality.minimum_shape --write"


class Rule(StrEnum):
    """The rules of plan §7.1, in its order."""
    CLASSES = "classes"
    FAMILIES = "families"
    CLOSED_VOCABULARY = "closed_vocabulary"
    TYPED_LAYERS = "typed_layers"
    NO_TYPE_TESTS = "no_type_tests"
    TYPED_IDS = "typed_ids"
    LAYOUT = "layout"
    ONE_WAY = "one_way"
    SQL_IN_REPOSITORIES = "sql_in_repositories"
    LOUD_EXCEPTIONS = "loud_exceptions"

    @property
    def statement(self) -> str:
        """The rule, as plan §7.1 states it."""
        match self:
            case Rule.CLASSES:
                return "behaviour is in classes"
            case Rule.FAMILIES:
                return "an ABC where a family exists, its shared method @final"
            case Rule.CLOSED_VOCABULARY:
                return "our vocabulary is closed: no string keys, string lookups or string compares"
            case Rule.TYPED_LAYERS:
                return "no untyped data between our own layers"
            case Rule.NO_TYPE_TESTS:
                return "no type tests as control flow on our own data"
            case Rule.TYPED_IDS:
                return "ids are typed"
            case Rule.LAYOUT:
                return "frozen models in domains.py, errors in errors.py, imports at the top, annotated"
            case Rule.ONE_WAY:
                return "one way to do each thing"
            case Rule.SQL_IN_REPOSITORIES:
                return "SQL lives in repositories"
            case Rule.LOUD_EXCEPTIONS:
                return "exceptions are named and loud"


class Language(StrEnum):
    """The languages the scan reads."""
    PYTHON = "python"
    TYPESCRIPT = "typescript"
    SWIFT = "swift"

    @classmethod
    def of(cls, path: RepoPath) -> Language | None:
        """The scan's language for a path, or None when the scan does not read it."""
        suffix = pathlib.PurePosixPath(path).suffix
        return next((lang for lang, suffixes in SCANNED_SUFFIXES.items() if suffix in suffixes),
                    None)


SCANNED_SUFFIXES: Mapping[Language, frozenset[str]] = {
    Language.PYTHON: frozenset({".py"}),
    Language.TYPESCRIPT: frozenset({".ts", ".tsx"}),
    Language.SWIFT: frozenset({".swift"}),
}

#: The dotted name a breach outside every class and function carries.
MODULE = "<module>"


class Breach(BaseModel):
    """One place a file breaks a rule."""
    model_config = ConfigDict(frozen=True)

    path: RepoPath
    line: int
    rule: Rule
    site: str = MODULE
    detail: str

    def describe(self) -> str:
        return f"{self.path}:{self.line} [{self.rule}] {self.site}: {self.detail}"


class Allowance(BaseModel):
    """Where rules do not apply, and why: a path (a glob, matched part by part) and, when it is
    one function, its dotted name."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    rules: frozenset[Rule]
    path: str
    site: str | None = None
    reason: str = Field(min_length=1)

    def covers(self, breach: Breach) -> bool:
        return (breach.rule in self.rules
                and pathlib.PurePosixPath(breach.path).match(self.path)
                and (self.site is None or breach.site == self.site
                     or breach.site.startswith(self.site + ".")))


_MIGRATIONS = "prototypes/node/node/migrations/"

#: Where foreign data is parsed once into ours, and only there indexed or classified (rules 3
#: to 5), each naming whose data it is. A file that indexes foreign data anywhere else is in
#: NOT_YET_SHAPED until it is shaped, and its parse site joins here then, with its reason.
BOUNDARIES: tuple[Allowance, ...] = (
    Allowance(rules=frozenset({Rule.TYPED_LAYERS}),
              path="prototypes/connectors/_shared/read_only_guard.py", site="ReadOnlyGuard.guard",
              reason="the library's own client, an instance of whatever class the connector names: the guard "
                     "replaces its doors and reads nothing it holds, so `object` is what it takes. A type "
                     "variable said the same by a detour this rule could not see (2026-12-01)"),
    Allowance(rules=frozenset({Rule.TYPED_LAYERS}),
              path="prototypes/connectors/_shared/read_only_guard.py", site="Disarmed",
              reason="the stand-in for a method of the library's that is closed: it is called with whatever "
                     "that method took, reads none of it, and raises"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY, Rule.TYPED_LAYERS, Rule.NO_TYPE_TESTS}),
              path="prototypes/node/node/personal.py", site="TypeObjects",
              reason="the interpreter's own type objects: what a field's annotation is, read by typing, "
                     "pydantic and SQLAlchemy, is classified here once into the personal set "
                     "(docs/plans/pii-pipe-check.md §3), and asking what a type is is "
                     "the whole of that job"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY, Rule.TYPED_LAYERS}),
              path="prototypes/node/node/repositories/filters.py", site="Filters",
              reason="the interpreter's own type objects and SQLAlchemy's mapper: a table's columns, each by "
                     "the name the mapper gives it and with whatever its annotation is, are turned here once "
                     "into the table's filters, whose entries are named as the columns are "
                     "(docs/plans/paged-lists.md §4)"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY}),
              path="prototypes/node/node/people.py", site="PersonKeys",
              reason="an address as its source or an address book wrote it (a number, an email, an account): "
                     "read here once into a `PersonKey`, and whether it holds an `@` is how the earlier "
                     "product's rules tell an email from a number in a handle no label names"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY, Rule.TYPED_LAYERS, Rule.NO_TYPE_TESTS}),
              path="prototypes/server/server/stripe_gateway.py", site="Read",
              reason="Stripe's objects as its SDK hands them (`stripe.StripeObject`, keyed by Stripe's own field "
                     "names, an expandable field an id or the object): read here once into the domain's billing "
                     "models, and nowhere else (the old server's `matterboard_stripe` translators, ported)"),
    Allowance(rules=frozenset({Rule.TYPED_LAYERS}),
              path="prototypes/node/node/models/base.py", site="EveryTable.upserted",
              reason="SQLAlchemy's mapped columns, each of its own type, as an upsert's key and the columns it "
                     "writes: the one place either package writes `on_conflict_do_update` "
                     "(docs/plans/every-table-base.md §3.1)"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY, Rule.TYPED_LAYERS}),
              path="prototypes/node/node/models/base.py", site="EveryTable._has_its_id",
              reason="SQLAlchemy's own `init` event: it hands a listener the row being built and what its "
                     "constructor was given, by position and by column name, of any type. Its signature is the "
                     "library's; the one thing read or written there is the row's id"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY, Rule.TYPED_LAYERS}),
              path="prototypes/node/node/models/base.py", site="EveryTable.to_dict",
              reason="Advanced Alchemy's own protocol (`model_to_dict` calls a model's `to_dict(exclude)` and "
                     "takes a row's columns by name, of any type, for its `upsert`): its signature is the "
                     "library's, kept so the library never copies a row's id or times onto another"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY, Rule.TYPED_LAYERS}),
              path="prototypes/server/server/migrations/__init__.py", site="History.stored_as",
              reason="Alembic's render hook: `kind` is Alembic's vocabulary and `item` any schema object it "
                     "renders; the one place a revision's column types are written as stored"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY}),
              path="prototypes/node/node/domains/vendors/jev.py",
              reason="Jev's wire (TypeSafe's System One), a file of that company's shapes and nothing else: a "
                     "request's questions and an answer's answers are JSON objects keyed by the name the asker "
                     "gave each question, and a question's criteria by each option's key. The objects are Jev's "
                     "protocol; the names in them are made by `domains.Pick`, which holds each answer to them"),
    Allowance(rules=frozenset({Rule.CLOSED_VOCABULARY, Rule.TYPED_IDS}),
              path="prototypes/connectors/_shared/card_rows.py",
              reason="a card's rows as the JSON a connector posts to the Vault's listener: each key is a column of "
                     "the storage server's table, and `ext_id` is the address book's own text. A connector holds no "
                     "copy of the tables' models (they are generated for Swift and TypeScript, not for the "
                     "connectors' bare Python), so the rows are written as JSON objects and held to those models by "
                     "`_shared/test_card_rows.py`"),
    Allowance(rules=frozenset({Rule.TYPED_IDS}),
              path="prototypes/node/node/enums.py", site="LLMModel.parts",
              reason="Pydantic AI names a model by its `provider:identifier` text, which is what `LLMModel`'s "
                     "members are: read here once into the provider, an `LLMProvider`, and the identifier "
                     "(asked 2026-12-03)"),
)

#: Where a framework or a work loop requires a shape the rules otherwise forbid.
EXEMPTIONS: tuple[Allowance, ...] = (
    Allowance(rules=frozenset({Rule.CLASSES, Rule.SQL_IN_REPOSITORIES}),
              path=_MIGRATIONS + "*/versions/*.py",
              reason="Alembic runs a revision's module-level upgrade() and downgrade(), and a "
                     "revision's job is the schema's DDL"),
    Allowance(rules=frozenset({Rule.CLASSES}),
              path="prototypes/node/fleet/__main__.py", site="main",
              reason="the node's composition root (plan §7.1, rule 1)"),
    Allowance(rules=frozenset({Rule.CLASSES}),
              path="prototypes/server/server/app.py", site="create_app",
              reason="the server's composition root (plan §7.1, rule 1): it builds every client once and "
                     "hands each in"),
    Allowance(rules=frozenset({Rule.CLASSES}), path=_MIGRATIONS + "__main__.py", site="main",
              reason="the entry point that writes a database's next revision"),
    Allowance(rules=frozenset({Rule.CLASSES, Rule.SQL_IN_REPOSITORIES}),
              path="prototypes/server/server/migrations/versions/*.py",
              reason="Alembic runs a revision's module-level upgrade() and downgrade(), and a "
                     "revision's job is the schema's DDL (the server's supervisory history)"),
    Allowance(rules=frozenset({Rule.LOUD_EXCEPTIONS}),
              path="prototypes/node/node/work.py", site="Work.turn",
              reason="the top of the node's work loop (plan §7.1, rule 10): a turn that raises is "
                     "reported (`WorkFailed`, and the failure in the node's health) and every other "
                     "mirror's turn goes on"),
    Allowance(rules=frozenset({Rule.LOUD_EXCEPTIONS}),
              path="prototypes/node/node/node.py", site="Node._drain_alone",
              reason="the top of the node's real-time drain, per mirror (finding of 2026-11-23: one "
                     "mirror's error ended the drain for every mirror on the node): a mirror whose drain "
                     "raises is reported (`DrainFailed`, and the failure in the node's health), the next "
                     "pass tries it again, and every other mirror's drain goes on"),
    Allowance(rules=frozenset({Rule.LOUD_EXCEPTIONS}),
              path="prototypes/node/node/node.py", site="Node.keep_draining",
              reason="the top of the node's real-time drain loop (found 2026-11-25: an error outside every "
                     "mirror's part of a pass ended the loop with no line while the node served on): its end "
                     "is reported once (`DrainEnded`, and `drain_stopped` in the node's health), and "
                     "cancelling the loop, a BaseException, passes through"),
)

# --- what the Python scan looks for ---------------------------------------------------------------
STR_KEYED = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "defaultdict", "OrderedDict"})
STR = "str"
UNTYPED = frozenset({"Any", "JsonValue", "Json", "object"})
LOOKUPS = frozenset({"get", "pop", "setdefault"})
ATTRIBUTE_BY_NAME = frozenset({"getattr", "setattr", "delattr"})
TYPE_TESTS = frozenset({"isinstance", "issubclass", "hasattr"})
TYPE_CALL = "type"
LITERAL_TYPE = "Literal"
ID_NAME, ID_SUFFIX = "id", "_id"
ID_WRAPPERS = frozenset({"Optional", "Mapped", "Annotated"})
UNTYPED_IDS = frozenset({"str", "int", "bytes", "UUID"})
SPLITS = frozenset({"partition", "rpartition", "split"})
ID_SEPARATOR = ":"
MAIN_GUARD = ("__name__", "__main__")
BROAD = frozenset({"Exception", "BaseException"})
ABC_NAMES = frozenset({"ABC", "ABCMeta"})
ABSTRACT, FINAL = "abstractmethod", "final"
BASE_MODEL, MODEL_CONFIG, FROZEN = "BaseModel", "model_config", "frozen"
ENUM_BASES = frozenset({"Enum", "StrEnum", "IntEnum"})
SQLALCHEMY, SQL_TEXT = "sqlalchemy", "text"
REPOSITORIES = "repositories"
#: SQL text: a string that opens with one of these words, in capitals, and holds a second.
SQL_OPENERS = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP",
                         "PRAGMA", "WITH", "REPLACE"})
SQL_SECOND = frozenset({"FROM", "INTO", "SET", "TABLE", "INDEX", "VIEW", "WHERE", "VALUES",
                        "TRIGGER", "AS", "JOIN"})
# --- TypeScript and Swift ---------------------------------------------------------------------------
TS_ANY, TS_AS, TS_CONST = "any", "as", "const"
TS_RECORD, TS_STRING = "Record", "string"
TS_EXPORT = "export"
TS_MODULE_CLAUSE = frozenset({"import", TS_EXPORT})
TS_GENERIC = "<"
TS_CLAUSE_OPENERS = frozenset({"{", "*"})
TS_CLAUSE_END = frozenset({";", "}"})
TS_ACCESS = frozenset({".", "?."})
TS_KEY = frozenset({":", "?"})
SWIFT_COMPARE = frozenset({"==", "!="})
SWIFT_CASE = "case"
LAYOUT_TOKENS = frozenset({TsToken.COMMENT, TsToken.SPACE, TsToken.NEWLINE})


class Names:
    """Reading names off AST nodes that are foreign: Python's own syntax."""

    @staticmethod
    def last(node: ast.expr) -> str | None:
        """`Mapping` for `Mapping` and for `collections.abc.Mapping`; None for anything else."""
        match node:
            case ast.Name(id=name):
                return name
            case ast.Attribute(attr=name):
                return name
        return None

    @staticmethod
    def is_str(node: ast.expr) -> bool:
        match node:
            case ast.Constant(value=str()):
                return True
        return False

    @staticmethod
    def decorated(node: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> bool:
        return any(Names.last(d.func if Names.called(d) else d) == name
                   for d in node.decorator_list)

    @staticmethod
    def called(node: ast.expr) -> bool:
        match node:
            case ast.Call():
                return True
        return False


class Sites:
    """Which class or function each line of a module is in, innermost first."""

    def __init__(self, tree: ast.Module) -> None:
        self.spans: list[tuple[int, int, str]] = []
        self._walk(tree, [])

    def _walk(self, node: ast.AST, prefix: list[str]) -> None:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.ClassDef(name=name) | ast.FunctionDef(name=name) \
                        | ast.AsyncFunctionDef(name=name):
                    dotted = [*prefix, name]
                    self.spans.append((child.lineno, child.end_lineno or child.lineno,
                                       ".".join(dotted)))
                    self._walk(child, dotted)
                case _:
                    self._walk(child, prefix)

    def at(self, line: int) -> str:
        inside = [(end - start, name) for start, end, name in self.spans if start <= line <= end]
        return min(inside)[1] if inside else MODULE


class PythonShape(ast.NodeVisitor):
    """Rules 2 to 7, 9 and 10 over one Python module, by AST. Annotations are read for what
    they type, never as data access."""

    def __init__(self, path: RepoPath, tree: ast.Module) -> None:
        self.path = path
        self.sites = Sites(tree)
        self.found: list[Breach] = []
        self.in_repositories = REPOSITORIES in pathlib.PurePosixPath(path).parts
        self.sql_text = self._sql_text_names(tree)

    def add(self, node: ast.stmt | ast.expr | ast.excepthandler | ast.pattern, rule: Rule,
            detail: str) -> None:
        self.found.append(Breach(path=self.path, line=node.lineno, rule=rule,
                                 site=self.sites.at(node.lineno), detail=detail))

    @staticmethod
    def _sql_text_names(tree: ast.Module) -> frozenset[str]:
        """The local names of SQLAlchemy's `text`, and of the `sqlalchemy` module itself."""
        names: set[str] = set()
        for node in ast.walk(tree):
            match node:
                case ast.ImportFrom(module=str() as module, names=aliases) \
                        if module.split(".")[0] == SQLALCHEMY:
                    names.update(a.asname or a.name for a in aliases if a.name == SQL_TEXT)
                case ast.Import(names=aliases):
                    names.update(a.asname or a.name for a in aliases if a.name == SQLALCHEMY)
        return frozenset(names)

    # --- annotations ---------------------------------------------------------------------------

    def annotation(self, ann: ast.expr | None, name: str | None) -> None:
        if ann is None:
            return
        for node in ast.walk(ann):
            match node:
                case ast.Subscript(value=value, slice=ast.Tuple(elts=[ast.Name(id=key), *_])) \
                        if Names.last(value) in STR_KEYED and key == STR:
                    self.add(node, Rule.CLOSED_VOCABULARY,
                             f"`{ast.unparse(node)}`: a string-keyed mapping")
                case ast.Name(id=word) | ast.Attribute(attr=word) if word in UNTYPED:
                    self.add(node, Rule.TYPED_LAYERS, f"`{word}` in `{ast.unparse(ann)}`")
        if name is not None and (name == ID_NAME or name.endswith(ID_SUFFIX)):
            core = self._core(ann)
            if core is not None and Names.last(core) in UNTYPED_IDS:
                self.add(ann, Rule.TYPED_IDS, f"`{name}: {ast.unparse(ann)}` is not an id kind")

    def _core(self, ann: ast.expr) -> ast.expr | None:
        """The type under `X | None`, `Optional[X]`, `Mapped[X]` and `Annotated[X, …]`."""
        match ann:
            case ast.BinOp(left=left, right=ast.Constant(value=None)):
                return self._core(left)
            case ast.BinOp(left=ast.Constant(value=None), right=right):
                return self._core(right)
            case ast.Subscript(value=value, slice=ast.Tuple(elts=[first, *_])) \
                    if Names.last(value) in ID_WRAPPERS:
                return self._core(first)
            case ast.Subscript(value=value, slice=inner) if Names.last(value) in ID_WRAPPERS:
                return self._core(inner)
            case ast.Name() | ast.Attribute():
                return ann
        return None

    # --- definitions ---------------------------------------------------------------------------

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = {Names.last(b) for b in node.bases}
        bases |= {Names.last(k.value) for k in node.keywords}
        if bases & ABC_NAMES:
            for item in node.body:
                match item:
                    case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) \
                            if not name.startswith("_") and not Names.decorated(item, ABSTRACT) \
                            and not Names.decorated(item, FINAL):
                        self.add(item, Rule.FAMILIES,
                                 f"{node.name}.{name}: a concrete method of an ABC that is not @final")
        if BASE_MODEL in bases and not self._frozen(node):
            self.add(node, Rule.LAYOUT, f"model {node.name} is not frozen")
        for item in node.body:
            self.visit(item)
        for item in (*node.bases, *node.keywords, *node.decorator_list):
            self.visit(item)

    @staticmethod
    def _frozen(node: ast.ClassDef) -> bool:
        for item in node.body:
            match item:
                case ast.Assign(targets=[ast.Name(id=target)], value=ast.Call(keywords=kws)) \
                        if target == MODEL_CONFIG:
                    return any(PythonShape._true(k) for k in kws)
        return False

    @staticmethod
    def _true(kw: ast.keyword) -> bool:
        match kw:
            case ast.keyword(arg=arg, value=ast.Constant(value=True)) if arg == FROZEN:
                return True
        return False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        a = node.args
        for arg in (*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg):
            if arg is not None:
                self.annotation(arg.annotation, arg.arg)
        self.annotation(node.returns, None)
        for item in (*node.decorator_list, *a.defaults, *(d for d in a.kw_defaults if d),
                     *node.body):
            self.visit(item)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        match node.target:
            case ast.Name(id=target):
                self.annotation(node.annotation, target)
            case _:
                self.annotation(node.annotation, None)
        if node.value is not None:
            self.visit(node.value)

    def visit_Assign(self, node: ast.Assign) -> None:
        """A type alias (`Json = dict[str, JsonValue]`) is read as the annotation it names."""
        match node.value:
            case ast.Subscript() | ast.BinOp(op=ast.BitOr()):
                self.annotation(node.value, None)
        self.generic_visit(node)

    def visit_Expr(self, node: ast.Expr) -> None:
        """A bare string statement is a docstring, not SQL and not a lookup."""
        if not Names.is_str(node.value):
            self.visit(node.value)

    # --- expressions ---------------------------------------------------------------------------

    def visit_Call(self, node: ast.Call) -> None:
        name = Names.last(node.func)
        first = node.args[0] if node.args else None
        second = node.args[1] if len(node.args) > 1 else None
        match node.func:
            case ast.Attribute() if name in LOOKUPS and first is not None and Names.is_str(first):
                self.add(node, Rule.CLOSED_VOCABULARY, f"`{ast.unparse(node)}`: a lookup by string")
            case ast.Attribute() if name in SPLITS and first is not None \
                    and Names.is_str(first) and ast.literal_eval(first) == ID_SEPARATOR:
                self.add(node, Rule.TYPED_IDS, f"`{ast.unparse(node)}`: an id split from a string")
            case ast.Name() if name in ATTRIBUTE_BY_NAME and second is not None \
                    and Names.is_str(second):
                self.add(node, Rule.CLOSED_VOCABULARY, f"`{ast.unparse(node)}`: an attribute by string")
            case ast.Name() if name in TYPE_TESTS:
                self.add(node, Rule.NO_TYPE_TESTS, f"`{name}(…)`")
        if not self.in_repositories and self._is_sql_text(node.func):
            self.add(node, Rule.SQL_IN_REPOSITORIES, "SQLAlchemy text() outside a repository")
        self.generic_visit(node)

    def _is_sql_text(self, func: ast.expr) -> bool:
        match func:
            case ast.Name(id=name):
                return name in self.sql_text
            case ast.Attribute(value=ast.Name(id=module), attr=attr):
                return module in self.sql_text and attr == SQL_TEXT
        return False

    def visit_Compare(self, node: ast.Compare) -> None:
        operands = [node.left, *node.comparators]
        if any(Names.called(o) and Names.last(o.func) == TYPE_CALL for o in operands):
            self.add(node, Rule.NO_TYPE_TESTS, f"`{ast.unparse(node)}`")
        literal = [o for o in operands if Names.is_str(o)]
        literal += [e for o in operands for e in self._literal_set(o)]
        guard = (Names.last(node.left), *(ast.literal_eval(o) for o in literal))
        if literal and guard != MAIN_GUARD:
            self.add(node, Rule.CLOSED_VOCABULARY, f"`{ast.unparse(node)}`: a string compare")
        self.generic_visit(node)

    @staticmethod
    def _literal_set(node: ast.expr) -> list[ast.expr]:
        match node:
            case ast.Tuple(elts=elts) | ast.List(elts=elts) | ast.Set(elts=elts) \
                    if elts and all(Names.is_str(e) for e in elts):
                return list(elts)
        return []

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if Names.is_str(node.slice) and Names.last(node.value) != LITERAL_TYPE:
            self.add(node, Rule.CLOSED_VOCABULARY, f"`{ast.unparse(node)}`: a lookup by string")
        self.generic_visit(node)

    def visit_MatchValue(self, node: ast.MatchValue) -> None:
        if Names.is_str(node.value):
            self.add(node, Rule.CLOSED_VOCABULARY, f"`case {ast.unparse(node.value)}`: a string compare")

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        caught = [] if node.type is None else [node.type]
        match node.type:
            case ast.Tuple(elts=elts):
                caught = list(elts)
        if node.type is None or any(Names.last(c) in BROAD for c in caught):
            shown = "except:" if node.type is None else f"except {ast.unparse(node.type)}"
            self.add(node, Rule.LOUD_EXCEPTIONS, f"`{shown}`")
        for item in node.body:
            self.visit(item)

    def visit_Constant(self, node: ast.Constant) -> None:
        match node.value:
            case str() as text if not self.in_repositories and self._is_sql(text):
                self.add(node, Rule.SQL_IN_REPOSITORIES,
                         f"SQL text outside a repository: {text.split()[0]} …")

    @staticmethod
    def _is_sql(text: str) -> bool:
        words = text.split()
        return bool(words) and words[0] in SQL_OPENERS and bool(SQL_SECOND & set(words[1:]))


class TokenShape:
    """Rules 3 and 4 over TypeScript, and rule 3 over Swift, by the structure ratchet's
    tokenizer (comments and string contents are never read as code)."""

    def __init__(self, path: RepoPath, text: str) -> None:
        self.path = path
        self.tokens: list[tuple[int, TsToken, str]] = []
        row = 1
        for m in TS_TOKEN.finditer(text):
            kind = TsToken(m.lastgroup)
            if kind not in LAYOUT_TOKENS:
                self.tokens.append((row, kind, m.group()))
            row += m.group().count("\n")

    def breach(self, row: int, rule: Rule, detail: str) -> Breach:
        return Breach(path=self.path, line=row, rule=rule, detail=detail)

    def text_at(self, at: int) -> str:
        return self.tokens[at][2] if 0 <= at < len(self.tokens) else ""

    def typescript(self) -> Iterator[Breach]:
        clause = False
        for at, (row, kind, text) in enumerate(self.tokens):
            before, after = self.text_at(at - 1), self.text_at(at + 1)
            if kind is TsToken.STRING or text in TS_CLAUSE_END:
                clause = False
            if kind is not TsToken.NAME or before in TS_ACCESS or after in TS_KEY:
                continue
            if text in TS_MODULE_CLAUSE and (text != TS_EXPORT or after in TS_CLAUSE_OPENERS):
                clause = True
            elif text == TS_ANY:
                yield self.breach(row, Rule.TYPED_LAYERS, "`any`")
            elif text == TS_AS and not clause and after != TS_CONST:
                yield self.breach(row, Rule.TYPED_LAYERS, f"`as {after}`: a cast")
            elif text == TS_RECORD and after == TS_GENERIC and self.text_at(at + 2) == TS_STRING:
                yield self.breach(row, Rule.CLOSED_VOCABULARY, "`Record<string, …>`")

    def swift(self) -> Iterator[Breach]:
        for at, (row, kind, text) in enumerate(self.tokens):
            if kind is not TsToken.STRING:
                continue
            before, after = self.text_at(at - 1), self.text_at(at + 1)
            if before in SWIFT_COMPARE or after in SWIFT_COMPARE or before == SWIFT_CASE:
                yield self.breach(row, Rule.CLOSED_VOCABULARY, f"`{text}` compared as a string")


class Shape:
    """Every rule over a set of files read from `root`: the manifest's CODE files, or a
    fixture's."""
    #: The structure ratchet's scans that are rule 7. A file under none of its applications
    #: fails loudly in them: a new root (the new server) is a new application there first.
    LAYOUT_SCANS: tuple[ModuleScan, ...] = (Dataclasses(), LooseModels(), ForeignRaises(),
                                            LateImports(), ImportForm())

    def __init__(self, paths: Sequence[RepoPath], root: pathlib.Path = REPO) -> None:
        self.root = root
        self.texts = {p: (root / p).read_text(encoding="utf-8") for p in paths}
        self.sources = {p: Source(path=p, text=t) for p, t in sorted(self.texts.items())
                        if Language.of(p) in (Language.PYTHON, Language.TYPESCRIPT)}

    @classmethod
    def of_manifest(cls, manifest: Manifest, root: pathlib.Path = REPO) -> Shape:
        return cls([f.path for f in manifest.of_kind(FileKind.CODE)
                    if Language.of(f.path) is not None], root)

    @functools.cached_property
    def population(self) -> Population:
        return Population(sources=tuple(self.sources.values()))

    @functools.cached_property
    def resolving(self) -> Population:
        """The scanned files, and, to resolve what they raise and what models they build, each of
        their applications' `errors.py` and domains file, read but never scanned: an application
        whose files join the manifest one at a time (the old server's) keeps those two outside it
        until they are shaped, and a raise of a class defined there is the application's own. Only
        the layout scans read it; the duplicate and closed-set checks stay over the manifest."""
        layouts = {source.application.layout for source in self.sources.values()
                   if Language.of(source.path) is Language.PYTHON}
        homes = {path for layout in layouts for path in (layout.errors, layout.domains)
                 if path is not None and path not in self.sources and (self.root / path).exists()}
        read = tuple(Source(path=path, text=(self.root / path).read_text(encoding="utf-8")) for path in sorted(homes))
        return Population(sources=tuple(self.sources.values()) + read)

    @functools.cached_property
    def raw(self) -> tuple[Breach, ...]:
        """Every breach, before boundaries and exemptions."""
        out: list[Breach] = []
        for path, text in sorted(self.texts.items()):
            match Language.of(path):
                case Language.PYTHON:
                    out += self._python(path, text)
                case Language.TYPESCRIPT:
                    out += TokenShape(path, text).typescript()
                case Language.SWIFT:
                    out += TokenShape(path, text).swift()
        out += self._duplicates()
        out += self._closed_set_copies()
        return tuple(out)

    @functools.cached_property
    def breaches(self) -> tuple[Breach, ...]:
        allowed = (*BOUNDARIES, *EXEMPTIONS)
        return tuple(b for b in self.raw if not any(a.covers(b) for a in allowed))

    def _python(self, path: RepoPath, text: str) -> list[Breach]:
        source = self.sources[path]
        shape = PythonShape(path, source.tree)
        shape.visit(source.tree)
        out = shape.found
        for fn in source.free_functions:
            out.append(Breach(path=path, line=fn.lineno, rule=Rule.CLASSES, site=fn.name,
                              detail=f"def {fn.name} outside a class"))
        for scan in self.LAYOUT_SCANS:
            out += [self._layout(shape, f.line, f"[{f.measure}] {f.detail}")
                    for f in scan.findings(source, self.resolving)]
        out += [self._layout(shape, s.line, f"unannotated: {s.describe()}")
                for s in scan_source(text, path) if not s.full]
        if calls_get_logger(text):
            out.append(self._layout(shape, 1, "calls logging.getLogger; log through structlog"))
        return out

    @staticmethod
    def _layout(shape: PythonShape, line: int, detail: str) -> Breach:
        return Breach(path=shape.path, line=line, rule=Rule.LAYOUT, site=shape.sites.at(line),
                      detail=detail)

    def _duplicates(self) -> list[Breach]:
        out: list[Breach] = []
        for f in DUPLICATES.run(self.population):
            sites = Sites(ast.parse(self.texts[RepoPath(f.path)])) \
                if Language.of(RepoPath(f.path)) is Language.PYTHON else None
            out.append(Breach(path=RepoPath(f.path), line=f.line, rule=Rule.ONE_WAY,
                              site=sites.at(f.line) if sites else MODULE,
                              detail=f"duplicated: {f.detail}"))
        return out

    def _closed_set_copies(self) -> list[Breach]:
        """An Enum whose values another file's Enum also declares."""
        declared: list[tuple[frozenset[str], RepoPath, ast.ClassDef]] = []
        for source in self.population.python:
            for _, node in source.module_classes:
                if not {Names.last(b) for b in node.bases} & ENUM_BASES:
                    continue
                values = frozenset(str(v) for v in map(self._member, node.body) if v is not None)
                if len(values) > 1:
                    declared.append((values, RepoPath(source.path), node))
        out: list[Breach] = []
        for values, path, node in declared:
            twins = [f"{p}::{n.name}" for v, p, n in declared if v == values and p != path]
            if twins:
                out.append(Breach(path=path, line=node.lineno, rule=Rule.ONE_WAY, site=node.name,
                                  detail=f"closed set {node.name} is also declared at {twins[0]}"))
        return out

    @staticmethod
    def _member(item: ast.stmt) -> str | int | None:
        """An Enum member's value; None for anything else in the class body."""
        match item:
            case ast.Assign(targets=[ast.Name()], value=ast.Constant(value=str() | int() as value)):
                return value
        return None

    def rules(self) -> Mapping[RepoPath, frozenset[Rule]]:
        """The rules each file breaks; every scanned file appears, a shaped one with none."""
        out: dict[RepoPath, set[Rule]] = {p: set() for p in self.texts}
        for b in self.breaches:
            out[b.path].add(b.rule)
        return {p: frozenset(r) for p, r in sorted(out.items())}

    def idle_allowances(self) -> list[str]:
        """Every boundary or exemption that allows nothing in the scanned files."""
        return [f"IDLE allowance {a.path} {a.site or ''} {sorted(a.rules)}: it allows nothing; "
                "delete it" for a in (*BOUNDARIES, *EXEMPTIONS)
                if not any(a.covers(b) for b in self.raw)]


class NotYetShaped(RootModel[dict[RepoPath, list[Rule]]]):
    """`tools/ci/quality/not_yet_shaped.json`: per file, the rules it still breaks; only files that break
    one, sorted."""

    @classmethod
    def of(cls, rules: Mapping[RepoPath, frozenset[Rule]]) -> NotYetShaped:
        return cls({p: sorted(r) for p, r in sorted(rules.items()) if r})

    @classmethod
    def load(cls, path: pathlib.Path = NOT_YET_SHAPED) -> NotYetShaped:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def dump(self, path: pathlib.Path = NOT_YET_SHAPED) -> None:
        data = {p: [r.value for r in rules] for p, rules in sorted(self.root.items())}
        path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")

    def pairs(self) -> frozenset[tuple[RepoPath, Rule]]:
        return frozenset((p, r) for p, rules in self.root.items() for r in rules)


class Judgement(BaseModel):
    """The scan against NOT_YET_SHAPED, exact both ways. Empty lists mean green."""
    model_config = ConfigDict(frozen=True)

    breaks: tuple[str, ...] = ()
    shaped: tuple[str, ...] = ()
    stale: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not (self.breaks or self.shaped or self.stale)

    @classmethod
    def of(cls, shape: Shape, listed: NotYetShaped) -> Judgement:
        now = NotYetShaped.of(shape.rules()).pairs()
        had = listed.pairs()
        by_file: dict[RepoPath, list[Breach]] = {}
        for b in shape.breaches:
            by_file.setdefault(b.path, []).append(b)
        breaks = [f"BREAKS {p} {r} ({r.statement}): shape it, as plan §7.1 says\n" + "\n".join(
                  f"    {b.describe()}" for b in by_file[p] if b.rule is r)
                  for p, r in sorted(now - had)]
        shaped = [f"SHAPED {p} {r}: good; lock it in: {REGENERATE}"
                  for p, r in sorted(had - now) if p in shape.texts]
        stale = [f"STALE {p}: not a scanned CODE file of the manifest; lock it in: {REGENERATE}"
                 for p in sorted(listed.root) if p not in shape.texts]
        return cls(breaks=tuple(breaks), shaped=tuple(shaped), stale=tuple(stale))


class Floor:
    """Writing NOT_YET_SHAPED: shrink only, or create when absent."""

    @staticmethod
    def write(shape: Shape, path: pathlib.Path = NOT_YET_SHAPED) -> tuple[bool, str]:
        if not path.exists():
            return False, f"{path} is absent; --write only shrinks an existing list (see --init)"
        judgement = Judgement.of(shape, NotYetShaped.load(path))
        if judgement.breaks:
            return False, "REFUSED: writing would add to the list.\n" + "\n".join(judgement.breaks)
        NotYetShaped.of(shape.rules()).dump(path)
        return True, "\n".join((*judgement.shaped, *judgement.stale)) or "the list matches the tree"

    @staticmethod
    def init(shape: Shape, path: pathlib.Path = NOT_YET_SHAPED) -> tuple[bool, str]:
        if path.exists():
            return False, f"{path} exists; use --write, which can only shrink it"
        NotYetShaped.of(shape.rules()).dump(path)
        return True, f"wrote {path}"


class Summary:
    """NOT_YET_SHAPED's size per stage: files and (file, rule) pairs."""

    @staticmethod
    def per_stage(manifest: Manifest, listed: NotYetShaped) -> Iterator[str]:
        for stage in Stage:
            files = [f.path for f in manifest.files_of(stage) if f.path in listed.root]
            if files:
                pairs = sum(len(listed.root[p]) for p in files)
                yield f"{stage}: {len(files)} files, {pairs} rule pairs"


class Cli:
    """`python -m tools.ci.quality.minimum_shape [--write | --init | --show PATH]`."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
        FloorAction.flags(ap).add_argument("--show", metavar="PATH",
                                           help="every breach in one file")
        args = ap.parse_args(argv)
        manifest = Manifest.load()
        shape = Shape.of_manifest(manifest)
        match args.floor:
            case FloorAction.WRITE:
                return FloorAction.said(*Floor.write(shape))
            case FloorAction.INIT:
                return FloorAction.said(*Floor.init(shape))
        if args.show:
            for b in shape.breaches:
                if b.path == args.show:
                    print(b.describe())
            return 0
        listed = NotYetShaped.load()
        print(f"scanned {len(shape.texts)} CODE files of the manifest; "
              f"{len(listed.root)} not yet shaped")
        for line in Summary.per_stage(manifest, listed):
            print("  " + line)
        judgement = Judgement.of(shape, listed)
        for line in (*judgement.breaks, *judgement.shaped, *judgement.stale,
                     *shape.idle_allowances()):
            print(line)
        return 0 if judgement.ok and not shape.idle_allowances() else 1


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
