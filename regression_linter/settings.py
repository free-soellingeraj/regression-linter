"""THE SETTINGS: every fixed value of the code this distribution ships, in one place, grouped by what reads it.

Each group is a frozen model with a default for each field, and one instance of it, read by name
(`from regression_linter.settings import STRUCTURE`, then `STRUCTURE.window`). What a repository may change is
what is left out (`[tool.regression-linter]` `exclude` and `extend-exclude`, over `READING.exclude_default`); the rest are
the tool's own facts.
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


class AreaNames(SettingsGroup):
    """Each quality area's name: the part it is on the command line, and the first word of its metrics."""
    annotations: str = "annotations"
    dictionaries: str = "dictionaries"
    regexes: str = "regexes"
    loggers: str = "loggers"
    structure: str = "structure"
    type_variables: str = "type_variables"
    coupling: str = "coupling"
    duplication: str = "duplication"


class ChangeBaseSettings(SettingsGroup):
    """Where a change starts."""
    #: What separates a remote's name from its branch's in `<remote>/<branch>`.
    remote_separator: str = "/"


class ChangeFilesSettings(SettingsGroup):
    """How a change's files are classed."""
    #: The area of a file directly in the repository's root.
    root_area: str = "(root)"
    #: A change over this many files is left out of the yardstick, as too wide to say anything of one change.
    widest: int = 200


class CountsSettings(SettingsGroup):
    """The counts a profile reads."""
    #: Whether a branch carries what the count reads.
    count_carried_by_a_branch: bool = True
    #: The checkout's folder in its scratch folder.
    checked_out: str = "tree"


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
    #: The keyword a Swift hand copy of a closed set is declared with (`enum Label: String { … }`).
    swift_enum: frozenset[str] = frozenset({"enum"})
    python_component_suffixes: tuple[str, ...] = (".py",)
    type_script_component_suffixes: tuple[str, ...] = (".ts", ".tsx")
    swift_component_suffixes: tuple[str, ...] = (".swift",)


class DataSettings(SettingsGroup):
    """The data's dispatch."""
    #: The part that is every area.
    all: str = "all"
    #: The key of `[tool.regression-linter]` that names the coupling components.
    components: str = "components"


class DispersionSettings(SettingsGroup):
    """How far the enums and the data models are spread."""
    #: The standard library's enum classes, by the name a base is written under.
    enum_bases: frozenset[str] = frozenset({"Enum", "StrEnum", "IntEnum", "Flag", "IntFlag"})
    #: The name of the group of every language's numbers.
    all_languages: str = "all"
    #: The key of `[tool.regression-linter]` that names each kind's homes.
    homes: str = "homes"


class DictionariesSettings(SettingsGroup):
    """The dictionary-argument measure."""
    #: The names a dictionary type is written under.
    dictionaries: frozenset[str] = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "OrderedDict", "defaultdict",
        "MappingProxyType"})
    #: The type a text key is written as.
    text: str = "str"


class MadeOfSettings(SettingsGroup):
    """What a change is made of."""
    import_word: str = "import"
    #: Swift's words for a function (only `func` is followed by a name) and a type; after `class`, the words that make it
    #: a modifier.
    swift_functions: frozenset[str] = frozenset({"func", "init", "deinit", "subscript"})
    swift_named: str = "func"
    swift_types: frozenset[str] = frozenset({"class", "struct", "enum", "actor", "extension", "protocol"})
    swift_not_a_type: frozenset[str] = frozenset({"var", "let", "static", "final", "override"})
    #: TypeScript's words for a type; before a parameter list, the words that make it no function's; the words that bind
    #: a name; and the words no function's head holds.
    ts_types: frozenset[str] = frozenset({"class", "interface", "enum"})
    ts_control: frozenset[str] = frozenset({"if", "for", "while", "switch", "catch", "with", "function", "return"})
    ts_binding: frozenset[str] = frozenset({"const", "let", "var"})
    ts_statements: frozenset[str] = frozenset({"return", "case", "default", "else", "do", "try", "finally", "await", "yield", "new",
        "throw", "export", "import", "const", "let", "var", "type", "interface", "class"})
    dot: str = "."
    #: difflib's steps that remove lines, and that add them.
    removing: frozenset[str] = frozenset({"replace", "delete"})
    adding: frozenset[str] = frozenset({"replace", "insert"})


class PinSettings(SettingsGroup):
    """The engine pin."""
    #: What a requirements file's comment starts with.
    comment: str = "#"
    #: The file pip writes beside a distribution it installed, saying where from (PEP 610).
    direct_url: str = "direct_url.json"


class ProfileSettings(SettingsGroup):
    """The profile of one change."""
    #: The description's section: its heading, and the start of its last line (`END`), by which a section written by
    #: any version is found.
    heading: str = "## Profile"
    end_mark: str = "<!-- the profile ends here"
    writes: str = "write the section into every open pull request into the base branch"
    #: The trailer a commit names its model in, what a commit without one is counted as, and a change with no commit.
    trailer: str = "Co-Authored-By"
    unnamed: str = "no model named"
    no_commit: str = "no commit yet"
    #: What the change column says of a number only the head's tools name: it was never counted, so it has no before.
    new: str = "new in this change"
    markdown_made_of: tuple[str, ...] = ("What it is made of", "Files", "Lines added", "Lines removed", "Functions", "Classes")
    markdown_counts: tuple[str, ...] = ("Count", "Before", "After", "Change", "In the files it touches")


class ReadingSettings(SettingsGroup):
    """How a tree is read, and what every area leaves out."""
    #: The table of `pyproject.toml` a repository's settings are in.
    table: str = "regression-linter"
    pyproject: str = "pyproject.toml"
    #: The keys of that table that say what is left out, as ruff names them.
    exclude: str = "exclude"
    extend_exclude: str = "extend-exclude"
    #: The attribute `.gitattributes` marks a generated file with.
    generated: str = "linguist-generated"
    #: The name every area's class extends, as the registry reads it in a file's syntax.
    base: str = "Area"
    #: The package beside `quality/` whose files the registry also reads for areas.
    package: str = "regression_linter"
    #: What the numbers leave out by default, as ruff's `exclude` is: tests and their helpers, migrations, type
    #: declaration files; and, where `exclude_generated` holds, the files `.gitattributes` marks generated. A
    #: repository's `exclude` replaces both; its `extend-exclude` adds to them. What git ignores is never read: the tree
    #: is the files git tracks.
    exclude_default: tuple[str, ...] = ("tests/", "test/", "__tests__/", "Tests/", "testing/", "test_*.py", "*_test.py", "conftest.py",
        "*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx", "*Tests.swift", "migrations/", "*.d.ts")
    exclude_generated: bool = True


class RegexesSettings(SettingsGroup):
    """The regex-site measure."""
    #: The `re`/`regex` functions that take a pattern. `escape` authors nothing; `purge` takes none.
    re_funcs: frozenset[str] = frozenset(
        {"compile", "search", "match", "fullmatch", "findall", "finditer", "sub", "subn", "split"})
    #: The modules whose functions above are regex engines.
    re_modules: frozenset[str] = frozenset({"re", "regex"})
    #: SQLAlchemy `.op(...)` operators that hand their right-hand side to Postgres as a POSIX regex.
    db_regex_ops: frozenset[str] = frozenset({"~", "~*", "!~", "!~*"})
    #: SQLAlchemy column methods whose first argument is a regex.
    db_regex_methods: frozenset[str] = frozenset({"regexp_match", "regexp_replace"})
    #: A pattern longer than this is cut in the key and suffixed with a digest of the whole.
    key_pattern_chars: int = 60


class RepoTreeSettings(SettingsGroup):
    """The reader of a repository's history."""
    #: `git grep`'s options that leave no path at the start of an output line.
    repo_tree_grep_no_path: frozenset[str] = frozenset({"-h", "--no-filename"})
    #: Ends git's options; in `grep`, what follows the last one is pathspecs.
    repo_tree_end_of_options: str = "--"
    #: The mode git gives a gitlink in the index: git's protocol, not ours.
    repo_tree_gitlink_mode: str = "160000"


class RepresentationsSettings(SettingsGroup):
    """The representation count."""
    #: A declaration represents a table when it shares at least this many of its columns...
    at_least: int = 3
    #: ...and the fields that meet one are at least this part of its own.
    share: float = 0.6
    #: Declarations of one language have the same fields when they declare the same set of this many or more: two
    #: fields are too often a common pair (`name` and `version`) to say two types are one.
    same_at_least: int = 3
    #: The Python containers a loop over yields one element type of (`Sequence[X]` yields `X`); a dictionary yields
    #: its keys, and is none of them.
    elements: frozenset[str] = frozenset({"list", "List", "Sequence", "MutableSequence", "Iterable", "Iterator", "Collection", "set",
        "Set", "frozenset", "FrozenSet", "AbstractSet", "MutableSet"})
    #: The names a Python tuple type is written under: `tuple[X, ...]` yields `X`, and `tuple[A, B]` is unpacked by
    #: position.
    tuples: frozenset[str] = frozenset({"tuple", "Tuple"})
    #: The name `typing` writes an optional type under: `Optional[X]` is `X | None`.
    optional: str = "Optional"


class SourcesSettings(SettingsGroup):
    """What a source file is."""
    #: Code by suffix. Prose (`.md`, `.txt`) and configuration (`.json`, `.toml`, `.yaml`,
    #: `.hcl`, `.conf`) are not source.
    source_rule_suffixes: frozenset[str] = frozenset({".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".mts", ".swift", ".sh",
        ".tf", ".tftpl", ".sql", ".css", ".html", ".mako"})
    #: A Dockerfile, by its name or as `<name>.Dockerfile`.
    source_rule_dockerfile: str = "Dockerfile"
    #: A file in a directory of one of these names is a test.
    source_rule_test_dirs: frozenset[str] = frozenset({"tests", "Tests", "__tests__"})
    #: A file whose name starts or ends so is a test.
    source_rule_test_prefixes: tuple[str, ...] = ("test_",)
    source_rule_test_endings: tuple[str, ...] = ("_test.py", "_test.sh", ".test.ts", ".test.tsx", ".test.mjs", ".spec.ts",
        "Tests.swift")
    source_rule_test_names: frozenset[str] = frozenset({"conftest.py"})
    source_rule_shebang: bytes = b"#!"


class SourceGraphSettings(SettingsGroup):
    """The readers of source files."""
    #: The suffixes a TypeScript specifier may leave off, in TypeScript's order, then an index file.
    ts_suffixes: tuple[str, ...] = (".ts", ".tsx", ".d.ts", ".mts", ".js", ".mjs")
    ts_index: tuple[str, ...] = ("/index.ts", "/index.tsx")
    #: The web's one path alias (`tsconfig.json` `paths`), and what it stands for.
    ts_alias: str = "@/"
    ts_keywords: tuple[str, ...] = ("from", "import", "require")
    quotes: str = "\"'`"
    swift_block_string: str = '"""'
    #: The keywords that open a Swift type declaration, followed by its name.
    swift_declaring: frozenset[str] = frozenset({"class", "struct", "enum", "protocol", "actor", "typealias"})
    #: The words that may stand before a Swift declaration's keyword, besides its attributes.
    swift_modifiers: frozenset[str] = frozenset({"public", "package", "internal", "open", "private", "fileprivate", "final",
        "nonisolated", "static", "lazy", "dynamic", "override", "mutating", "nonmutating",
        "indirect", "convenience", "required", "weak", "unowned", "optional"})
    #: The modifiers that keep a declaration at file scope to its own file.
    swift_file_private: frozenset[str] = frozenset({"private", "fileprivate"})
    #: The marks a Swift closure's parameter follows: its opening, a comma, a capture list.
    swift_list_starts: frozenset[str] = frozenset({"(", ",", "{", "]"})
    #: How many tokens a `for` loop's pattern, or a closure's signature before its `in`, is read over.
    swift_signature_reach: int = 64
    #: The keywords that open a TypeScript top-level statement: where one declaration's text ends at the
    #: latest, when it has no semicolon.
    ts_statements: frozenset[str] = frozenset({"export", "import", "type", "const", "let", "var", "function", "interface",
        "class", "enum", "declare", "async"})
    #: The TypeScript declarations whose text can hold a closed set's members.
    ts_holding: frozenset[str] = frozenset({"type", "const", "let", "var", "enum"})
    #: How many texts `Comments.strip_c` keeps its answer for: every TypeScript and Swift file of two
    #: trees (a change's base and its head), each read with its strings and without.
    stripped_kept: int = 2048
    #: The words after which a `[` opens a literal: after any other word it subscripts what the word names.
    literal_after: frozenset[str] = frozenset({"return", "in", "of", "case", "await", "yield", "throw", "try", "else", "where", "is"})
    #: The marks after which a `[` subscripts or types what stands before it (`x[0]`, `f()[0]`, `x?[0]`).
    subscript_after: frozenset[str] = frozenset({")", "]", "?", "!", "."})
    #: The words that make a Swift `case` a pattern in a condition, not a switch's label (`if case .a = x`).
    swift_conditions: frozenset[str] = frozenset({"if", "guard", "while", "for"})
    #: The marks a subject of a comparison is written with, between its words (`self.kind`, `a?.b`).
    subject_marks: frozenset[str] = frozenset({".", "?", "!"})
    #: The marks that may stand before `==` without making it another operator (`!=`, `<=`, `>=`, `===`).
    not_equality: frozenset[str] = frozenset({"=", "!", "<", ">"})
    #: The functions a Python catch-all raises through by name (`CatchAll.LOUD`): `typing.assert_never`. A
    #: `raise` statement is read from the syntax tree; any other function that raises is not known.
    python_raising: frozenset[str] = frozenset({"assert_never"})
    #: The words a Swift catch-all raises with (`CatchAll.LOUD`): `throw`, and the two traps a release build
    #: keeps. `assertionFailure` is none: a release build drops it and falls through.
    swift_raising: frozenset[str] = frozenset({"throw", "fatalError", "preconditionFailure"})
    #: The word a TypeScript catch-all raises with (`CatchAll.LOUD`); a `never` check that does not throw is
    #: no raise, and a call to a function that throws is not read into.
    ts_raising: frozenset[str] = frozenset({"throw"})
    #: The words that leave a Swift or TypeScript arm other than by raising: one anywhere in an arm makes
    #: it silent, even inside a closure or a loop of its own.
    escaping: frozenset[str] = frozenset({"return", "break", "continue", "fallthrough"})
    swift_listings_member_test: str = "contains"
    type_script_listings_member_test: str = "includes"


class SpreadSettings(SettingsGroup):
    """The scorecard of one change."""
    #: What makes a data file one whose registrations are read.
    json_suffix: str = ".json"
    #: How many recent merges the yardstick reads, and how many processes read them.
    history: int = 200
    workers: int = 4
    #: The Swift keyword a set is declared again with, and the marks that join the words of a value (`read_write`).
    swift_enum: str = "enum"
    word_joins: tuple[str, ...] = ("-", ".")
    #: How long a Swift or TypeScript place's line may be, shown as its name.
    shown_line: int = 72
    #: Where a field of a definitions document is declared, as the scorecard names it.
    definitions: str = "the definitions document"
    type_script_reading_shown: str = "type"


class StructureSettings(SettingsGroup):
    """The structure measures' thresholds and the names they read."""
    #: A duplicated block is at least this many significant lines (plan §6.3, step 5) ...
    window: int = 6
    #: ... and at least this many tokens, so a run of one-word lines is not a copy.
    min_tokens: int = 30
    #: A report lists at most this many findings for one module and measure; `--show` lists all.
    shown: int = 40
    #: How much of an expression a finding quotes.
    quoted: int = 60
    #: A duplicated block, or a repeated constant, names at most this many of the other places it occurs.
    partners: int = 3
    #: The qualified names a model descends from. A first-party subclass of a model is a model.
    model_roots: frozenset[str] = frozenset({
        "pydantic.BaseModel", "pydantic.main.BaseModel", "pydantic.RootModel",
        "pydantic.root_model.RootModel", "typing.TypedDict", "typing_extensions.TypedDict",
        "typing.NamedTuple", "typing_extensions.NamedTuple"})
    #: The decorators that make a dataclass.
    dataclass_decorators: frozenset[str] = frozenset({"dataclasses.dataclass", "pydantic.dataclasses.dataclass"})
    #: The qualified names an enum descends from.
    enum_roots: frozenset[str] = frozenset({"enum.Enum", "enum.StrEnum", "enum.IntEnum", "enum.Flag", "enum.IntFlag"})
    #: What marks a class body's annotated name as the class's own, not a model's field; and a type alias.
    class_vars: frozenset[str] = frozenset({"typing.ClassVar", "typing_extensions.ClassVar"})
    type_aliases: frozenset[str] = frozenset({"typing.TypeAlias", "typing_extensions.TypeAlias"})
    #: The calls that make a type, by name: what they bind is a type, not a value.
    type_makers: frozenset[str] = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple", "NewType"})
    #: The classes written in lower case that a fixed value is built with; any other class is in CapWords (PEP 8).
    lower_case_types: frozenset[str] = frozenset({
        "builtins.frozenset", "builtins.set", "builtins.tuple", "builtins.list", "builtins.dict", "builtins.bytes",
        "builtins.int", "builtins.float", "builtins.complex", "builtins.str", "builtins.bool", "builtins.range",
        "datetime.timedelta", "datetime.date", "datetime.datetime", "datetime.time", "datetime.timezone"})
    #: The method a text template is filled with (`str.format`), and the built-in `dict`.
    format: str = "format"
    builtin_dict: str = "builtins.dict"
    #: What a TypeScript template literal opens with, and what fills a value into one.
    template_quote: str = "`"
    template_fill: str = "${"
    #: The method a dictionary is read with by key (`TextKeyReads`), and what marks its text as a request's path or address.
    get: str = "get"
    path_mark: str = "/"
    url_mark: str = "://"
    #: What a type subscripted by a string is (`Literal["a"]`, `list["Row"]`): not a dictionary read.
    type_modules: frozenset[str] = frozenset({"typing", "typing_extensions"})
    builtin_types: frozenset[str] = frozenset({"builtins.list", "builtins.dict", "builtins.tuple", "builtins.set", "builtins.frozenset",
        "builtins.type"})
    #: In Swift and TypeScript, what a subscript's `[` follows: the end of an expression. A word after which `[` opens a
    #: list instead is no end of one.
    ends_an_expression: frozenset[str] = frozenset({")", "]", "?", "!"})
    opens_a_list_after: frozenset[str] = frozenset({"return", "in", "of", "case", "yield", "await", "throw", "else", "typeof", "void",
        "new", "try", "as", "is", "extends", "keyof", "satisfies"})
    open: str = "["
    close: str = "]"
    #: D5: built-in exceptions a library's protocol requires, and where.
    validator_errors: frozenset[str] = frozenset({"builtins.ValueError", "builtins.AssertionError"})
    #: D5: pydantic's own refusal AT A FIELD, raised from a validator. A `ValueError` from a model
    #: validator is reported at the model as a whole with a "Value error," prefix; this is how a
    #: validator names the argument it is about instead (`domains.ToolInput.needs_met`). Exempt only
    #: inside a pydantic validator, like the built-ins above.
    validator_refusal: str = "pydantic.ValidationError.from_exception_data"
    class_hook_error: str = "builtins.TypeError"
    abstract_error: str = "builtins.NotImplementedError"
    #: Pydantic's validator decorators, and the wrappers a validator function is passed to.
    validator_decorators: frozenset[str] = frozenset({"field_validator", "model_validator"})
    validator_wrappers: frozenset[str] = frozenset({"AfterValidator", "BeforeValidator", "PlainValidator"})
    pydantic: str = "pydantic"
    class_hooks: frozenset[str] = frozenset({"__init_subclass__", "__class_getitem__"})
    metaclass_bases: frozenset[str] = frozenset({"builtins.type", "abc.ABCMeta", "enum.EnumMeta", "enum.EnumType"})
    abstract_decorator: str = "abc.abstractmethod"
    builtin_prefix: str = "builtins."
    #: Plan §6.3, step 5: a window with none of these is data, not code. `=` counts only as an
    #: assignment (outside any bracket), so a table of calls with keyword arguments stays data.
    logic_words: frozenset[str] = frozenset({"if", "for", "while", "return", "await", "raise", "try", "with", "yield",
        "match", "case", "else", "elif", "except", "catch"})
    logic_operators: frozenset[str] = frozenset({"+=", "=>"})
    assignment: str = "="
    #: Python's soft keywords that are statements only where the AST says so.
    soft_keywords: frozenset[str] = frozenset({"match", "case"})
    py_openers: frozenset[str] = frozenset({"(", "[", "{"})
    py_closers: frozenset[str] = frozenset({")", "]", "}"})
    #: TypeScript's braces open blocks as well as objects, so only these count as brackets for `=`.
    ts_openers: frozenset[str] = frozenset({"(", "["})
    ts_closers: frozenset[str] = frozenset({")", "]"})
    string_token: str = "S"
    number_token: str = "N"
    ts_keywords: frozenset[str] = frozenset({
        "abstract", "as", "async", "await", "break", "case", "catch", "class", "const", "continue",
        "debugger", "declare", "default", "delete", "do", "else", "enum", "export", "extends",
        "false", "finally", "for", "from", "function", "if", "implements", "import", "in", "infer",
        "instanceof", "interface", "is", "keyof", "let", "namespace", "new", "null", "of",
        "private", "protected", "public", "readonly", "return", "satisfies", "static", "super",
        "switch", "this", "throw", "true", "try", "type", "typeof", "undefined", "unique", "var",
        "void", "while", "with", "yield"})
    #: The tokens around a member's name: after an access, before a key's colon (or `?:`).
    ts_member_access: frozenset[str] = frozenset({".", "?."})
    ts_member_key: frozenset[str] = frozenset({":", "?"})
    ts_import: str = "import"
    ts_dynamic_import_followers: frozenset[str] = frozenset({"(", "."})
    ts_statement_end: str = ";"
    ts_data_line: tuple[str, ...] = ("export", "const")
    #: The most lines a function's body runs to before it is long.
    long_functions_most: int = 25
    #: The histogram's bins, each by the most lines it holds; a last bin holds every longer function.
    long_functions_bins: tuple[int, ...] = (5, 10, 15, 25, 50, 100)
    #: The line a docstring's list of arguments begins with.
    undocumented_arguments_heading: str = "Args:"
    #: What a method's first parameter is named: the class says what it is, so no entry is asked for it.
    undocumented_arguments_own: frozenset[str] = frozenset({"self", "cls"})
    #: What a finding names as where a name at module level is bound; in a class, it names the class.
    constants_outside_settings_module: str = "the module"
    #: The smallest number, and the fewest characters of text, that do not repeat by coincidence.
    repeated_constants_large: int = 10_000
    repeated_constants_long: int = 6


class TypeVariablesSettings(SettingsGroup):
    """The type-variable measure."""
    #: What declares one.
    type_variables_makers: frozenset[str] = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple"})


ANNOTATIONS = AnnotationsSettings()
AREAS = AreaNames()
CHANGE_BASE = ChangeBaseSettings()
CHANGE_FILES = ChangeFilesSettings()
COUNTS = CountsSettings()
COUPLING = CouplingSettings()
DATA = DataSettings()
DICTIONARIES = DictionariesSettings()
DISPERSION = DispersionSettings()
MADE_OF = MadeOfSettings()
PIN = PinSettings()
PROFILE = ProfileSettings()
READING = ReadingSettings()
REGEXES = RegexesSettings()
REPO_TREE = RepoTreeSettings()
REPRESENTATIONS = RepresentationsSettings()
SOURCES = SourcesSettings()
SOURCE_GRAPH = SourceGraphSettings()
SPREAD = SpreadSettings()
STRUCTURE = StructureSettings()
TYPE_VARIABLES = TypeVariablesSettings()
