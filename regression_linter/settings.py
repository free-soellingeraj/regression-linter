"""THE SETTINGS: the thresholds and choices of the code this distribution ships, and the values more than one place
reads, grouped by what reads them. A value one place reads is written in that place.

Each group is a frozen model with a default for each field, and one instance of it, read by name
(`from regression_linter.settings import STRUCTURE`, then `STRUCTURE.window`). What a repository may change is
what is left out (`[tool.regression-linter]` `exclude` and `extend-exclude`, over the default list); the rest are
the tool's own.

A LANGUAGE HAS ONE GROUP: `PYTHON`, `TYPESCRIPT`, `SWIFT`, each a `LanguageSettings`. What is one language's is in
its group and nowhere else: the suffixes of its files, what its tests are called, what of it is left out, and the
words its readers look for. `regression_linter.readers.languages` pairs each `Language` with its group, and the
code that is no one language's (the tree's reader, the default exclusion, what a source file is) reads every
group through that pairing. Another language is another group there.
"""
from __future__ import annotations

from quality.floor_record import Closed


class SettingsGroup(Closed):
    """One group of settings: frozen, and refusing a field it does not declare."""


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
    #: How many tables and how many closed sets `--sites` names, the most sites first.
    shown_sites: int = 10


class DictionariesSettings(SettingsGroup):
    """The dictionary-argument measure."""
    #: The names a dictionary type is written under.
    dictionaries: frozenset[str] = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "OrderedDict", "defaultdict",
        "MappingProxyType"})


class ProfileSettings(SettingsGroup):
    """The profile of one change."""
    #: The description's section: its heading, and the start of its last line (`END`), by which a section written by
    #: any version is found.
    heading: str = "## Profile"
    end_mark: str = "<!-- the profile ends here"
    unnamed: str = "no model named"


class ReadingSettings(SettingsGroup):
    """How a tree is read, and what every area leaves out."""
    #: What the numbers leave out by default that is no one language's, as ruff's `exclude` is: folders of tests, and
    #: migrations. Each language adds its own (`LanguageSettings.excluded`), and the files `.gitattributes` marks
    #: generated are left out too. A repository's `exclude` replaces all of it; its `extend-exclude` adds to it. What
    #: git ignores is never read: the tree is the files git tracks.
    exclude_default: tuple[str, ...] = ("tests/", "test/", "testing/", "migrations/")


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
    """What a source file is, besides the code and the tests of each language (`LanguageSettings`)."""
    #: Code by suffix, in no language the linter reads. Prose (`.md`, `.txt`) and configuration (`.json`, `.toml`,
    #: `.yaml`, `.hcl`, `.conf`) are not source.
    source_rule_suffixes: frozenset[str] = frozenset({".cjs", ".mts", ".sh", ".tf", ".tftpl", ".sql", ".css", ".html",
        ".mako"})
    #: A test in any language, as patterns (`quality.table.Exclusion`): a file in a folder of tests, or named so.
    source_rule_tests: tuple[str, ...] = ("tests/", "test_*", "*_test.sh", "*.test.mjs")


class SourceGraphSettings(SettingsGroup):
    """The readers of source files."""
    quotes: str = "\"'`"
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
    #: The words that leave a Swift or TypeScript arm other than by raising: one anywhere in an arm makes
    #: it silent, even inside a closure or a loop of its own.
    escaping: frozenset[str] = frozenset({"return", "break", "continue", "fallthrough"})


class SpreadSettings(SettingsGroup):
    """The scorecard of one change."""
    #: How many recent merges the yardstick reads, and how many processes read them.
    history: int = 200
    workers: int = 4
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
    #: The most lines a function's body runs to before it is long.
    long_functions_most: int = 25
    #: The histogram's bins, each by the most lines it holds; a last bin holds every longer function.
    long_functions_bins: tuple[int, ...] = (5, 10, 15, 25, 50, 100)
    #: The smallest number, and the fewest characters of text, that do not repeat by coincidence.
    repeated_constants_large: int = 10_000
    repeated_constants_long: int = 6
    #: In Swift and TypeScript, the operators that take something on their other side: one that ends a line, or
    #: begins the next, carries the statement over the line break.
    carries_on: frozenset[str] = frozenset({"=", ",", ".", "?.", "+", "-", "*", "/", "|", "&", "||", "&&", "??", ":",
        "=>", "?"})


class LanguageSettings(SettingsGroup):
    """One language the linter reads: what every language says of itself, and all that the code which is no one
    language's reads of it. A language's own group adds the words and choices only its own readers read."""
    #: The files measured as the language, by suffix.
    suffixes: tuple[str, ...]
    #: The other suffixes its code is written under: read as the language where a change is read, never measured.
    also_code: tuple[str, ...] = ()
    #: What its test runner calls a test, as patterns of the file's name. None, and every file of the language under
    #: a folder a repository names as its tests is one.
    tests: tuple[str, ...] = ()
    #: Its other tests, their helpers and their folders, as patterns.
    also_tests: tuple[str, ...] = ()
    #: Its other files left out by default.
    left_out: tuple[str, ...] = ()

    @property
    def code(self) -> tuple[str, ...]:
        """Every suffix its code is written under."""
        return (*self.suffixes, *self.also_code)

    @property
    def every_test(self) -> tuple[str, ...]:
        """Every pattern a test of it, or a test's helper, is named by."""
        return (*self.tests, *self.also_tests)

    @property
    def excluded(self) -> tuple[str, ...]:
        """What of it the numbers leave out by default: its tests and their helpers, and `left_out`."""
        return (*self.every_test, *self.left_out)


class PythonSettings(LanguageSettings):
    """Python: read through its syntax tree (`ast`)."""
    #: The suffix of a module's file.
    module: str = ".py"
    suffixes: tuple[str, ...] = (module,)
    tests: tuple[str, ...] = ("test_*.py",)
    also_tests: tuple[str, ...] = ("*_test.py", "conftest.py")
    #: The file that makes a folder a package.
    package: str = "__init__.py"
    #: What a component of it leaves out, as patterns of the whole path: its tests and their helpers, and its
    #: migrations.
    component_left_out: tuple[str, ...] = ("*/tests/*", "*/test_*.py", "*/conftest.py", "*/migrations/*")
    #: The functions a catch-all raises through by name (`CatchAll.LOUD`): `typing.assert_never`. A `raise` statement
    #: is read from the syntax tree; any other function that raises is not known.
    raising: frozenset[str] = frozenset({"assert_never"})


class SwiftSettings(LanguageSettings):
    """Swift: read through its tokens."""
    suffixes: tuple[str, ...] = (".swift",)
    also_tests: tuple[str, ...] = ("Tests/", "*Tests.swift")
    #: Its words for a function (only `func` is followed by a name) and for a type.
    functions: frozenset[str] = frozenset({"func", "init", "deinit", "subscript"})
    types: frozenset[str] = frozenset({"class", "struct", "enum", "actor", "extension", "protocol"})
    #: The words that may stand before a declaration's keyword, besides its attributes.
    modifiers: frozenset[str] = frozenset({"public", "package", "internal", "open", "private", "fileprivate", "final",
        "nonisolated", "static", "lazy", "dynamic", "override", "mutating", "nonmutating", "indirect", "convenience",
        "required", "weak", "unowned", "optional"})
    #: What opens and closes a string of several lines.
    block_string: str = '"""'
    #: How many tokens a `for` loop's pattern, or a closure's signature before its `in`, is read over.
    signature_reach: int = 64
    #: The keyword a closed set is declared again with (`enum Label: String { … }`).
    set_keyword: str = "enum"
    #: The words a stored property is declared with, and those that make a member its type's own, not each value's.
    storing: frozenset[str] = frozenset({"let", "var"})
    own: frozenset[str] = frozenset({"static", "class"})
    #: What a default is written as when it says that nothing is given, besides empty text.
    nothing: frozenset[str] = frozenset({"nil", "[]", "[:]"})
    #: The words after which a value is no longer the literal alone (`"post" as NSString`), and the builtins that
    #: make a collection of the one display they are handed.
    value_ends: frozenset[str] = frozenset({"as"})
    collection_makers: frozenset[str] = frozenset({"Set", "Array"})
    #: In a type's heading, the token after which it lists what it descends from, and the word that ends the list.
    bases_after: str = ":"
    bases_until: str = "where"
    #: What makes a type a data model: the protocols it is coded from and to outside data by, and SwiftData's macro.
    model_roots: frozenset[str] = frozenset({"Codable", "Decodable", "Encodable"})
    model_marks: frozenset[str] = frozenset({"Model"})
    #: The members of a data model that are run for it: by a coder (`encode(to:)`), and by Swift's own protocols
    #: for hashing and printing (`hash(into:)`, `description`).
    model_runs: frozenset[str] = frozenset({"encode", "hash", "description", "debugDescription"})
    #: The words that begin a stored property's observers: a `var` whose braces hold one is not computed.
    observers: frozenset[str] = frozenset({"didSet", "willSet"})
    #: Where Apple's Swift OpenAPI generator puts each closed set: the OpenAPI document's `components.schemas`, as
    #: `Components.Schemas.<Set>`.
    generated_sets: tuple[str, ...] = ("Components", "Schemas")


class TypeScriptSettings(LanguageSettings):
    """TypeScript: read through its tokens."""
    suffixes: tuple[str, ...] = (".ts", ".tsx")
    also_code: tuple[str, ...] = (".js", ".mjs")
    tests: tuple[str, ...] = ("*.test.ts", "*.test.tsx")
    also_tests: tuple[str, ...] = ("__tests__/", "*.spec.ts", "*.spec.tsx")
    #: Its type declaration files.
    left_out: tuple[str, ...] = ("*.d.ts",)
    #: The other suffixes an import's specifier may leave off: tried after `suffixes` and before `also_code`,
    #: TypeScript's own order.
    also_resolved: tuple[str, ...] = (".d.ts", ".mts")
    #: The web's one path alias (`tsconfig.json` `paths`), and what it stands for.
    alias: str = "@/"
    #: Its words for a type.
    types: frozenset[str] = frozenset({"class", "interface", "enum"})
    #: The keywords that open a top-level statement: where one declaration's text ends at the latest, when it has no
    #: semicolon.
    statements: frozenset[str] = frozenset({"export", "import", "type", "const", "let", "var", "function", "interface",
        "class", "enum", "declare", "async"})
    statement_end: str = ";"
    #: The declarations whose text can hold a closed set's members.
    holding: frozenset[str] = frozenset({"type", "const", "let", "var", "enum"})
    #: Its reserved and contextual keywords. One is a name where it is a member's: after an access, or before a
    #: key's colon.
    keywords: frozenset[str] = frozenset({
        "abstract", "as", "async", "await", "break", "case", "catch", "class", "const", "continue", "debugger",
        "declare", "default", "delete", "do", "else", "enum", "export", "extends", "false", "finally", "for", "from",
        "function", "if", "implements", "import", "in", "infer", "instanceof", "interface", "is", "keyof", "let",
        "namespace", "new", "null", "of", "private", "protected", "public", "readonly", "return", "satisfies", "static",
        "super", "switch", "this", "throw", "true", "try", "type", "typeof", "undefined", "unique", "var", "void",
        "while", "with", "yield"})
    #: The words after which a `(` opens a condition, not a declaration's parameters.
    conditions: frozenset[str] = frozenset({"if", "for", "while", "switch", "catch", "with"})
    #: The words that declare a variable: a bracket after one takes a value apart.
    declaring: frozenset[str] = frozenset({"const", "let", "var"})
    #: The words whose `{` holds a shape or a list of names, where nothing is given a default.
    shapes: frozenset[str] = frozenset({"interface", "type", "enum", "namespace", "declare"})
    #: What a default is written as when it says that nothing is given, besides empty text.
    nothing: frozenset[str] = frozenset({"null", "undefined", "[]", "{}", "new Map()", "new Set()", "new Array()"})
    #: The words after which a value is no longer the literal alone (`[".ts"] as const`), and the builtins that make
    #: a collection of the one display they are handed (`new Set([".ts"])`).
    value_ends: frozenset[str] = frozenset({"as", "satisfies"})
    collection_makers: frozenset[str] = frozenset({"Set"})
    #: The words a type that holds a method's body is declared with; in its heading, the word after which it lists
    #: what it descends from, and the word that ends the list.
    holding_methods: frozenset[str] = frozenset({"class"})
    bases_after: str = "extends"
    bases_until: str = "implements"
    #: The words that may stand before `class`, and before a class's member.
    class_words: frozenset[str] = frozenset({"export", "default", "abstract", "declare"})
    member_words: frozenset[str] = frozenset({"public", "private", "protected", "static", "readonly", "async",
        "override", "abstract", "declare", "accessor", "get", "set"})
    #: The libraries whose decorators make a class a data model: it is validated, transformed or stored by them.
    model_modules: frozenset[str] = frozenset({"class-validator", "class-transformer", "typeorm"})
    #: The members of a data model that are run for it: its constructor, and what JavaScript itself calls.
    model_runs: frozenset[str] = frozenset({"constructor", "toJSON", "toString", "valueOf"})
    #: Where openapi-typescript puts each closed set: the OpenAPI document's `components.schemas`, so the set's own
    #: type is `components['schemas']['<Set>']`.
    generated_sets: str = "schemas"


ANNOTATIONS = AnnotationsSettings()
CHANGE_FILES = ChangeFilesSettings()
COUPLING = CouplingSettings()
DICTIONARIES = DictionariesSettings()
PROFILE = ProfileSettings()
PYTHON = PythonSettings()
READING = ReadingSettings()
REGEXES = RegexesSettings()
REPRESENTATIONS = RepresentationsSettings()
SOURCES = SourcesSettings()
SOURCE_GRAPH = SourceGraphSettings()
SPREAD = SpreadSettings()
STRUCTURE = StructureSettings()
SWIFT = SwiftSettings()
TYPESCRIPT = TypeScriptSettings()
