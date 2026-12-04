"""THE SETTINGS: the thresholds and choices of the code this distribution ships, and the values more than one place
reads, grouped by what reads them. A value one place reads is written in that place.

Each group is a frozen model with a default for each field, and one instance of it, read by name
(`from regression_linter.settings import STRUCTURE`, then `STRUCTURE.window`). What a repository may change is
what is left out (`[tool.regression-linter]` `exclude` and `extend-exclude`, over `READING.exclude_default`); the
rest are the tool's own.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class SettingsGroup(BaseModel):
    """One group of settings: frozen, and refusing a field it does not declare."""
    model_config = ConfigDict(frozen=True, extra="forbid")


class AnnotationsSettings(SettingsGroup):
    """The annotation measure."""
    #: Decorator attributes that make a function a FastAPI HTTP route, whose return annotation
    #: FastAPI reads as the response model. Websocket routes are deliberately absent.
    route_verbs: frozenset[str] = frozenset(
        {"get", "post", "put", "patch", "delete", "head", "options", "trace", "api_route"})


class ChangeFilesSettings(SettingsGroup):
    """How a change's files are classed."""
    #: A change over this many files is left out of the yardstick, as too wide to say anything of one change.
    widest: int = 200


class CouplingSettings(SettingsGroup):
    """The coupling gate."""
    #: How many of a cause's dependencies or files are named before the rest are counted.
    named: int = 12
    #: What a Python component leaves out: its tests and their helpers, and its migrations.
    python_left_out: tuple[str, ...] = ("*/tests/*", "*/test_*.py", "*/conftest.py", "*/migrations/*")
    #: Where Apple's Swift OpenAPI generator puts each closed set: the OpenAPI document's
    #: `components.schemas`, as `Components.Schemas.<Set>`.
    swift_sets: tuple[str, ...] = ("Components", "Schemas")
    #: Where openapi-typescript puts each closed set: the same document's `components.schemas`, so the
    #: set's own type is `components['schemas']['<Set>']`.
    typescript_sets: str = "schemas"
    #: How many tables and how many closed sets `--sites` names, the most sites first.
    shown_sites: int = 10


class DictionariesSettings(SettingsGroup):
    """The dictionary-argument measure."""
    #: The names a dictionary type is written under.
    dictionaries: frozenset[str] = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "OrderedDict", "defaultdict",
        "MappingProxyType"})


class MadeOfSettings(SettingsGroup):
    """What a change is made of."""
    #: Swift's words for a function (only `func` is followed by a name) and a type; after `class`, the words that make
    #: it a modifier.
    swift_functions: frozenset[str] = frozenset({"func", "init", "deinit", "subscript"})
    swift_types: frozenset[str] = frozenset({"class", "struct", "enum", "actor", "extension", "protocol"})
    #: TypeScript's words for a type; before a parameter list, the words that make it no function's; the words that bind
    #: a name; and the words no function's head holds.
    ts_types: frozenset[str] = frozenset({"class", "interface", "enum"})


class ProfileSettings(SettingsGroup):
    """The profile of one change."""
    #: The description's section: its heading, and the start of its last line (`END`), by which a section written by
    #: any version is found.
    heading: str = "## Profile"
    end_mark: str = "<!-- the profile ends here"
    unnamed: str = "no model named"


class ReadingSettings(SettingsGroup):
    """How a tree is read, and what every area leaves out."""
    #: What the numbers leave out by default, as ruff's `exclude` is: tests and their helpers, migrations, type
    #: declaration files; and, where `exclude_generated` holds, the files `.gitattributes` marks generated. A
    #: repository's `exclude` replaces both; its `extend-exclude` adds to them. What git ignores is never read: the tree
    #: is the files git tracks.
    exclude_default: tuple[str, ...] = ("tests/", "test/", "__tests__/", "Tests/", "testing/", "test_*.py", "*_test.py",
        "conftest.py", "*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx", "*Tests.swift", "migrations/", "*.d.ts")


class RegexesSettings(SettingsGroup):
    """The regex-site measure."""
    #: The `re`/`regex` functions that take a pattern. `escape` authors nothing; `purge` takes none.
    re_funcs: frozenset[str] = frozenset(
        {"compile", "search", "match", "fullmatch", "findall", "finditer", "sub", "subn", "split"})
    #: The modules whose functions above are regex engines.
    re_modules: frozenset[str] = frozenset({"re", "regex"})
    #: A pattern longer than this is cut in the key and suffixed with a digest of the whole.
    key_pattern_chars: int = 60


class RepresentationsSettings(SettingsGroup):
    """The representation count."""
    #: A declaration represents a table when it shares at least this many of its columns...
    at_least: int = 3
    #: ...and the fields that meet one are at least this part of its own.
    share: float = 0.6
    #: Declarations of one language have the same fields when they declare the same set of this many or more: two
    #: fields are too often a common pair (`name` and `version`) to say two types are one.
    same_at_least: int = 3
    #: The names a Python tuple type is written under: `tuple[X, ...]` yields `X`, and `tuple[A, B]` is unpacked by
    #: position.
    tuples: frozenset[str] = frozenset({"tuple", "Tuple"})


class SourcesSettings(SettingsGroup):
    """What a source file is."""
    #: Code by suffix. Prose (`.md`, `.txt`) and configuration (`.json`, `.toml`, `.yaml`,
    #: `.hcl`, `.conf`) are not source.
    source_rule_suffixes: frozenset[str] = frozenset({".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".mts", ".swift",
        ".sh", ".tf", ".tftpl", ".sql", ".css", ".html", ".mako"})
    #: A file in a directory of one of these names is a test.
    source_rule_test_dirs: frozenset[str] = frozenset({"tests", "Tests", "__tests__"})
    #: A file whose name starts or ends so is a test.
    source_rule_test_prefixes: tuple[str, ...] = ("test_",)
    source_rule_test_endings: tuple[str, ...] = ("_test.py", "_test.sh", ".test.ts", ".test.tsx", ".test.mjs",
        ".spec.ts", "Tests.swift")
    source_rule_test_names: frozenset[str] = frozenset({"conftest.py"})


class SourceGraphSettings(SettingsGroup):
    """The readers of source files."""
    #: The web's one path alias (`tsconfig.json` `paths`), and what it stands for.
    ts_alias: str = "@/"
    quotes: str = "\"'`"
    swift_block_string: str = '"""'
    #: The words that may stand before a Swift declaration's keyword, besides its attributes.
    swift_modifiers: frozenset[str] = frozenset({"public", "package", "internal", "open", "private", "fileprivate",
        "final", "nonisolated", "static", "lazy", "dynamic", "override", "mutating", "nonmutating", "indirect",
        "convenience", "required", "weak", "unowned", "optional"})
    #: How many tokens a `for` loop's pattern, or a closure's signature before its `in`, is read over.
    swift_signature_reach: int = 64
    #: The keywords that open a TypeScript top-level statement: where one declaration's text ends at the
    #: latest, when it has no semicolon.
    ts_statements: frozenset[str] = frozenset({"export", "import", "type", "const", "let", "var", "function",
        "interface", "class", "enum", "declare", "async"})
    #: The TypeScript declarations whose text can hold a closed set's members.
    ts_holding: frozenset[str] = frozenset({"type", "const", "let", "var", "enum"})
    #: How many texts `Comments.strip_c` keeps its answer for: every TypeScript and Swift file of two
    #: trees (a change's base and its head), each read with its strings and without.
    stripped_kept: int = 2048
    #: The words after which a `[` opens a literal: after any other word it subscripts what the word names.
    literal_after: frozenset[str] = frozenset({"return", "in", "of", "case", "await", "yield", "throw", "try", "else",
        "where", "is"})
    #: The marks after which a `[` subscripts or types what stands before it (`x[0]`, `f()[0]`, `x?[0]`).
    subscript_after: frozenset[str] = frozenset({")", "]", "?", "!", "."})
    #: The marks a subject of a comparison is written with, between its words (`self.kind`, `a?.b`).
    subject_marks: frozenset[str] = frozenset({".", "?", "!"})
    #: The functions a Python catch-all raises through by name (`CatchAll.LOUD`): `typing.assert_never`. A
    #: `raise` statement is read from the syntax tree; any other function that raises is not known.
    python_raising: frozenset[str] = frozenset({"assert_never"})
    #: The words that leave a Swift or TypeScript arm other than by raising: one anywhere in an arm makes
    #: it silent, even inside a closure or a loop of its own.
    escaping: frozenset[str] = frozenset({"return", "break", "continue", "fallthrough"})


class SpreadSettings(SettingsGroup):
    """The scorecard of one change."""
    #: How many recent merges the yardstick reads, and how many processes read them.
    history: int = 200
    workers: int = 4
    #: The Swift keyword a set is declared again with.
    swift_enum: str = "enum"
    #: How long a Swift or TypeScript place's line may be, shown as its name.
    shown_line: int = 72


class StructureSettings(SettingsGroup):
    """The structure measures' thresholds and the names they read."""
    #: A duplicated block is at least this many significant lines (plan §6.3, step 5) ...
    window: int = 6
    #: ... and at least this many tokens, so a run of one-word lines is not a copy.
    min_tokens: int = 30
    #: How much of an expression a finding quotes.
    quoted: int = 60
    #: A duplicated block, or a repeated constant, names at most this many of the other places it occurs.
    partners: int = 3
    #: The qualified names a model descends from. A first-party subclass of a model is a model.
    model_roots: frozenset[str] = frozenset({
        "pydantic.BaseModel", "pydantic.main.BaseModel", "pydantic.RootModel",
        "pydantic.root_model.RootModel", "typing.TypedDict", "typing_extensions.TypedDict",
        "typing.NamedTuple", "typing_extensions.NamedTuple"})
    #: The qualified names an enum descends from.
    enum_roots: frozenset[str] = frozenset({"enum.Enum", "enum.StrEnum", "enum.IntEnum", "enum.Flag", "enum.IntFlag"})
    #: The classes written in lower case that a fixed value is built with; any other class is in CapWords (PEP 8).
    lower_case_types: frozenset[str] = frozenset({
        "builtins.frozenset", "builtins.set", "builtins.tuple", "builtins.list", "builtins.dict", "builtins.bytes",
        "builtins.int", "builtins.float", "builtins.complex", "builtins.str", "builtins.bool", "builtins.range",
        "datetime.timedelta", "datetime.date", "datetime.datetime", "datetime.time", "datetime.timezone"})
    template_fill: str = "${"
    #: In Swift and TypeScript, what a subscript's `[` follows: the end of an expression. A word after which `[` opens a
    #: list instead is no end of one.
    ends_an_expression: frozenset[str] = frozenset({")", "]", "?", "!"})
    opens_a_list_after: frozenset[str] = frozenset({"return", "in", "of", "case", "yield", "await", "throw", "else",
        "typeof", "void", "new", "try", "as", "is", "extends", "keyof", "satisfies"})
    builtin_prefix: str = "builtins."
    #: Plan §6.3, step 5: a window with none of these is data, not code. `=` counts only as an
    #: assignment (outside any bracket), so a table of calls with keyword arguments stays data.
    logic_words: frozenset[str] = frozenset({"if", "for", "while", "return", "await", "raise", "try", "with", "yield",
        "match", "case", "else", "elif", "except", "catch"})
    logic_operators: frozenset[str] = frozenset({"+=", "=>"})
    assignment: str = "="
    string_token: str = "S"
    number_token: str = "N"
    ts_statement_end: str = ";"
    #: The most lines a function's body runs to before it is long.
    long_functions_most: int = 25
    #: The histogram's bins, each by the most lines it holds; a last bin holds every longer function.
    long_functions_bins: tuple[int, ...] = (5, 10, 15, 25, 50, 100)
    #: The smallest number, and the fewest characters of text, that do not repeat by coincidence.
    repeated_constants_large: int = 10_000
    repeated_constants_long: int = 6


ANNOTATIONS = AnnotationsSettings()
CHANGE_FILES = ChangeFilesSettings()
COUPLING = CouplingSettings()
DICTIONARIES = DictionariesSettings()
MADE_OF = MadeOfSettings()
PROFILE = ProfileSettings()
READING = ReadingSettings()
REGEXES = RegexesSettings()
REPRESENTATIONS = RepresentationsSettings()
SOURCES = SourcesSettings()
SOURCE_GRAPH = SourceGraphSettings()
SPREAD = SpreadSettings()
STRUCTURE = StructureSettings()
