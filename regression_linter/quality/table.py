"""THE TABLE A REPOSITORY WRITES: `[tool.regression-linter]` in its `pyproject.toml`, read once into typed models.

None of it is needed. `Settings` is the whole table, its fields its keys. Which files are read: `exclude`, which
replaces the default list of what every area leaves out (`Exclusion.default`); `extend-exclude`, which adds to it;
`read`, the kinds of that list (`LeftOut`) every part reads all the same; `scripts`, the files with no suffix read as
a language; and `parts`, what one part reads besides. Then `components`, the coupling numbers' components;
`structure`, what the structure measures are told of the repository's applications; and `homes`, where its enums
and data models belong. A key the table does not declare is refused, by a message naming the ones it does.
"""
from __future__ import annotations

import fnmatch
import functools
import pathlib
import tomllib
from collections.abc import Mapping
from enum import StrEnum

from pydantic import ConfigDict, Field, ValidationError, model_validator

from regression_linter.config import Allowance, TestFolders
from regression_linter.quality.floor_record import Closed, Frozen
from regression_linter.readers.languages import Language
from regression_linter.settings import READING


class BadSettings(ValueError):
    """The table says something the package does not read: a key it does not declare, or a value of another type; or
    the file it is in is not TOML."""


class LeftOut(StrEnum):
    """A kind of file the default list leaves out, which a repository may read all the same (`Settings.read`): a
    test, or a test's helper, in any language, or any file in a folder of tests; a file in a folder of migrations; a
    file that only declares what other code holds (TypeScript's `*.d.ts`); a file `.gitattributes` marks
    `linguist-generated`."""
    TESTS = "tests"
    MIGRATIONS = "migrations"
    DECLARATIONS = "declarations"
    GENERATED = "generated"

    @property
    def patterns(self) -> tuple[str, ...]:
        """The patterns that leave the kind out (`Exclusion.matches`); a generated file is found by its attribute,
        never by a pattern."""
        match self:
            case LeftOut.TESTS:
                own = [pattern for language in Language for pattern in language.config.every_test]
                return (*READING.tests_default, *own)
            case LeftOut.MIGRATIONS:
                return READING.migrations_default
            case LeftOut.DECLARATIONS:
                declared = [pattern for language in Language for pattern in language.config.declarations]
                return tuple(declared)
            case LeftOut.GENERATED:
                return ()


class Exclusion(Frozen):
    """What every area leaves out: paths that match a pattern, and, where `generated` holds, the files
    `.gitattributes` marks `linguist-generated`. A pattern ending in `/` is a folder: one of that name at any depth,
    or the path from the root it spells when it holds a `/` of its own. Any other pattern is a glob of the file's
    name, or of its whole path when it holds a `/`."""

    patterns: tuple[str, ...]
    generated: bool

    @staticmethod
    def default(read: frozenset[LeftOut] = frozenset()) -> Exclusion:
        """What the numbers leave out by default, less the kinds read.

        Args:
            read: The kinds read all the same.

        Returns:
            The patterns of each kind not read, in the order of `LeftOut`, and the generated files' rule unless
            generated files are read.
        """
        kept = [kind for kind in LeftOut if kind not in read]
        patterns = [pattern for kind in kept for pattern in kind.patterns]
        generated = LeftOut.GENERATED in kept
        return Exclusion(patterns=tuple(patterns), generated=generated)

    def leaves_out(self, path: str) -> bool:
        """Say whether a file is left out by a pattern.

        Args:
            path: The file, from the repository's root.

        Returns:
            True when a pattern matches it.
        """
        return any(Exclusion.matches(pattern, path) for pattern in self.patterns)

    @staticmethod
    def matches(pattern: str, path: str) -> bool:
        """Say whether one pattern matches a file.

        Args:
            pattern: The pattern.
            path: The file, from the repository's root.

        Returns:
            Whether it matches, by the class's rule.
        """
        parts = pathlib.PurePosixPath(path).parts
        folder = pattern.removesuffix("/")
        if pattern.endswith("/"):
            return path.startswith(pattern) if "/" in folder else folder in parts[:-1]
        return fnmatch.fnmatchcase(path if "/" in pattern else parts[-1], pattern)


class Application(Closed):
    """Where an application lives, by paths from the repository's root. `errors` and `domains` are None when it has
    no such file, so FOREIGN_RAISES or LOOSE_MODELS does not apply; `settings` None while it has none, so every
    constant it holds is outside one; `other_settings` its other settings files (the settings of the services
    outside it, for one), each a settings file as `settings` is."""
    name: str
    root: str
    errors: str | None = None
    domains: str | None = None
    #: The folder its modules import from, when it is not `root`: an application that is one package
    #: inside another's folder imports from that folder.
    imports: str | None = None
    settings: str | None = None
    other_settings: tuple[str, ...] = ()

    @property
    def root_parts(self) -> tuple[str, ...]:
        return pathlib.PurePosixPath(self.root).parts

    @property
    def import_root(self) -> str:
        return self.root if self.imports is None else self.imports


class ModuleKind(StrEnum):
    """Why a module may hold free functions (`Structure.free_functions`)."""
    SCRIPT = "script"      # an entry point or a script: it is run, not built on
    HELPERS = "helpers"    # pure functions of values; the module is their namespace


class Allowed(Closed):
    """One module a rule allows, and why."""
    path: str
    reason: str


class FreeFunctions(Allowed):
    """One module that may hold free functions: its kind, and why."""
    kind: ModuleKind


class Structure(Closed):
    """What the structure measures are told of a repository: its applications, a path being the first one's whose root
    holds it (so a root inside another's comes before it); the modules that may hold free functions; the modules that
    cannot use pydantic; the modules whose public models stay beside what declares them. With none of it, the whole tree
    is one application. What is left out is the reader's to say (`regression_linter.quality.area`), never this."""
    applications: tuple[Application, ...] = (Application(name=".", root="."),)
    free_functions: tuple[FreeFunctions, ...] = ()
    stdlib_only: tuple[Allowed, ...] = ()
    model_homes: tuple[Allowed, ...] = ()

    def application(self, path: str) -> Application:
        """The application a file is in: the first whose root holds it.

        Args:
            path: The file, from the repository's root.

        Returns:
            Its application.

        Raises:
            ValueError: When no application's root holds it.
        """
        parts = pathlib.PurePosixPath(path).parts
        for app in self.applications:
            root = tuple(part for part in app.root_parts if part != ".")
            if parts[:len(root)] == root:
                return app
        said = f"{path} is under no application root"
        raise ValueError(said)

    @functools.cached_property
    def kinds(self) -> Mapping[str, ModuleKind]:
        return {allowed.path: allowed.kind for allowed in self.free_functions}

    @functools.cached_property
    def stdlib_only_paths(self) -> frozenset[str]:
        return frozenset(allowed.path for allowed in self.stdlib_only)

    @functools.cached_property
    def model_home_paths(self) -> frozenset[str]:
        return frozenset(allowed.path for allowed in self.model_homes)




class Homes(Closed):
    """Where a repository says its enums and its data models belong, as patterns (`Exclusion.matches`): a file, a
    glob, or a folder ending in `/`. A kind with none has no number outside its home."""
    enums: tuple[str, ...] = ()
    models: tuple[str, ...] = ()


class ComponentSetting(Closed):
    """One component the coupling numbers are read for: its name, its language, the folders that hold it, and for
    Python the folders its imports are found under, for TypeScript the folder `@/` stands for."""
    name: str
    language: Language
    folders: tuple[str, ...]
    import_roots: tuple[str, ...] = ()
    app: str = ""
    #: The files of its folders it leaves out, as glob patterns of the whole path (`*/tests/*`): read from git's
    #: list, a component takes every file of its folders but these.
    left_out: tuple[str, ...] = ()
    #: Its declaration files, as patterns (`Exclusion`'s): the files that only declare what others use. In the
    #: reach among the files on both sides of a change, an import of one that only declares is no path.
    declarations: tuple[str, ...] = ()


class BoundarySetting(Closed):
    """The imports from one Python component into another, counted: its name, and the two components by name."""
    name: str
    importer: str
    imported: str


class TablesSetting(Closed):
    """Where an application declares its tables (a module, or a package of them, without `.py`) and the
    repositories every reader is meant to go through."""
    name: str
    models: str
    repositories: str


class CoupledApplication(Closed):
    """An application whose tables and closed sets are counted: its folder, its import root, the module that
    declares its closed sets, and its tables, if it has any."""
    folder: str
    import_root: str
    sets: str
    tables: TablesSetting | None = None


class CouplingSettings(Closed):
    """What the coupling numbers read besides the components: the boundaries between them, the applications whose
    tables and closed sets are counted, the files a generator writes (patterns), the files whose bodies are not read
    for enumeration sites, each with why, and where each language's tests are."""
    boundaries: tuple[BoundarySetting, ...] = ()
    applications: tuple[CoupledApplication, ...] = ()
    generated: tuple[str, ...] = ()
    unopened: tuple[Allowance, ...] = ()
    tests: tuple[TestFolders, ...] = ()


class Annotations(StrEnum):
    """What the privacy part reads an annotation as, in one group of Python modules. TRUSTED: every layer of the group
    is typed, so an annotation that says nothing (none at all, `list` with no element) says nothing. UNTRUSTED: the
    group is not typed yet, so nothing an annotation leaves open is taken as clean: a parameter of text (`str`,
    `bytes`), one with no annotation and a container that names no element type may hold a personal value; an
    instance whose class keeps a personal value in an attribute holds one in its methods; every exception caught may
    carry one; and an import inside a function binds its name for the whole module, as a group that imports its
    libraries where it uses them needs."""
    TRUSTED = "trusted"
    UNTRUSTED = "untrusted"


class NamedBy(Closed):
    """Classes that name a personal type in a class attribute: each class that derives `base` (by the name it is
    written with) and binds `attribute` to a text, the dotted name of a class whose every value is personal (a
    provider's client, whose every answer is the person's)."""
    base: str
    attribute: str


class RecordFamily(Closed):
    """A family of records that must hold no personal value: every subclass of `base` (dotted) whose every field is
    kept (a closed member, an id, a number, a truth value, or one of `scalars`) is kept, and each field of one that is
    not is named in the data."""
    base: str
    scalars: tuple[str, ...]


class PythonGroup(Closed):
    """One group of Python modules the privacy part reads, which is shipped and read on its own: its name; the folder
    its modules are imported from (`root`: `pkg/mod.py` under it is `pkg.mod` where `pkg` is a package, else `mod`, as
    a script's folder is on the path); the folders that hold it, under that root; the other groups whose modules its
    types are read through; what its annotations are read as; and what it says of its own types. Every key is
    written, an empty list where there is none."""
    name: str
    root: str
    folders: tuple[str, ...]
    reads: tuple[str, ...]
    annotations: Annotations
    #: Dotted names whose values are kept, never personal: a class and its subclasses, or a name an alias of a
    #: type names (`Id = Annotated[str, CONSTRAINT]`).
    kept: tuple[str, ...]
    #: Dotted names of types that say nothing of what they hold, besides `typing.Any` and `object`.
    untyped: tuple[str, ...]
    #: The methods whose call writes a typed log line (`line.say(log)`), by name.
    logs: tuple[str, ...]
    #: Dotted names of types whose every field is personal: what the group reads of a person in the clear.
    personal_types: tuple[str, ...]
    named_by: tuple[NamedBy, ...]
    records: tuple[RecordFamily, ...]


class SwiftTypes(Closed):
    """The personal types one Swift file declares, by the names `privacy` dots them with (`Outer.Inner`)."""
    file: str
    types: tuple[str, ...]


class SwiftGroup(Closed):
    """One Swift package the privacy part reads: its folder (where `Package.swift` is, when it has one, whose shipped
    targets are read: each executable target and every target it depends on), the functions whose call writes a log
    line besides the language's own, and its personal types."""
    name: str
    root: str
    logs: tuple[str, ...]
    personal: tuple[SwiftTypes, ...]


class TypeScriptGroup(Closed):
    """One TypeScript project the privacy part reads with the project's own TypeScript compiler, run by `node` in
    its folder (`root`, where its `node_modules` holds `typescript`): the file whose type aliases carry the personal
    models' names, and the type names that say nothing of what they hold (an `any` or `unknown` too)."""
    name: str
    root: str
    generated: str
    untyped: tuple[str, ...]


class Sink(StrEnum):
    """Where a value can leave a process, as the privacy part names it: a request or a connection; a program
    started; a web response a function returns; a log line (the console, a logger, a typed line); a file written; a
    row of a table kept in a database file of its own; a row of a table kept in a database server; an object written
    to an object store; the browser's storage; the device's own stores (its settings, keychain, pasteboard, a
    notification); a message posted to another context of the same page (a Worker, a window). A table's sink is the
    repository's to say, for each table base (`TableBase`)."""
    NETWORK = "network"
    SUBPROCESS = "subprocess"
    RESPONSE = "response"
    LOG = "log"
    DISK = "disk"
    FILE = "file"
    DATABASE = "database"
    BUCKET = "bucket"
    BROWSER_STORAGE = "browser_storage"
    DEVICE_STORE = "device_store"
    POST_MESSAGE = "post_message"


class TableBase(Closed):
    """A base the tables of a repository are declared on, and where a row written to one of its tables goes."""
    base: str
    sink: Sink


class Tables(Closed):
    """Where a repository's tables are declared (these modules, and each module directly in these folders, by AST),
    where the repositories that write them are (the modules under these folders: a session write in one is a write to
    the tables it imports), each table base and its sink, and the writing methods of the library a repository derives
    (named here because the package is installed apart from that library, and cannot import it)."""
    models: tuple[str, ...]
    repositories: tuple[str, ...]
    bases: tuple[TableBase, ...]
    library_writes: tuple[str, ...]


class InjectedClient(Closed):
    """A network client a module is handed: a module that defines or imports one of `clients` from `module` and
    names its `method` sends through it."""
    module: str
    clients: tuple[str, ...]
    method: str


class Bucket(Closed):
    """An object store: in a module that names `store`, a call of one of `writes` writes an object."""
    store: str
    writes: tuple[str, ...]


class PrivacySettings(Closed):
    """What the privacy part is told of a repository: the file of its personal models (`models`, each with `name`,
    `module`, and its `personal` and `kept` fields); the functions whose result says nothing of what they are handed,
    besides the builtins; the types an annotation is looked through, besides the builtins' and `typing`'s; its
    tables; the clients it is handed; its object stores; the libraries that open their own connection when imported;
    and its groups, by language. Every key is written, an empty list where there is none."""
    personal: str
    sanitizers: tuple[str, ...]
    wrappers: tuple[str, ...]
    tables: Tables
    injected: tuple[InjectedClient, ...]
    buckets: tuple[Bucket, ...]
    transports: tuple[str, ...]
    python: tuple[PythonGroup, ...]
    typescript: tuple[TypeScriptGroup, ...]
    swift: tuple[SwiftGroup, ...]

    @model_validator(mode="after")
    def joined(self) -> PrivacySettings:
        """Refuse a group named twice, or a group that reads one no group is.

        Returns:
            The settings, unchanged.

        Raises:
            ValueError: Naming the group.
        """
        names = [group.name for group in (*self.python, *self.typescript, *self.swift)]
        twice = sorted({name for name in names if names.count(name) > 1})
        if twice:
            raise ValueError(f"privacy: a group is named twice: {', '.join(twice)}")
        python = {group.name for group in self.python}
        unknown = sorted({read for group in self.python for read in group.reads} - python)
        if unknown:
            raise ValueError(f"privacy: a group reads no Python group: {', '.join(unknown)}")
        return self


class Script(Closed):
    """A file with no suffix that the numbers read as a language: a script whose language its name does not say."""
    path: str
    language: Language

    @model_validator(mode="after")
    def unsuffixed(self) -> Script:
        """Refuse a file a language already measures by its suffix.

        Returns:
            The script, unchanged.

        Raises:
            ValueError: When a language's suffixes name the file.
        """
        measured = Language.measured(self.path)
        if measured is not None:
            said = f"script {self.path} is measured as {measured} by its suffix; a script has none"
            raise ValueError(said)
        return self


class Keyed(Closed):
    """A table of the settings whose keys are written as TOML writes them (`extend-exclude`), or by the field's own
    name."""
    model_config = ConfigDict(populate_by_name=True)


class Part(Keyed):
    """What one part of the data reads otherwise than every part: the kinds of the default list it reads all the same
    (`LeftOut`), and the files it leaves out besides those every part leaves out."""

    read: tuple[LeftOut, ...] = ()
    extend_exclude: tuple[str, ...] = Field(default=(), alias="extend-exclude")


class Settings(Keyed):
    """`[tool.regression-linter]`, its fields its keys. Every one may be left out."""

    #: The patterns that replace the default ones (`Exclusion.default`), and with them the generated files' rule;
    #: None keeps the defaults.
    exclude: tuple[str, ...] | None = None
    #: The patterns added to the default ones, or to `exclude`.
    extend_exclude: tuple[str, ...] = Field(default=(), alias="extend-exclude")
    #: The kinds of the default list every part reads all the same.
    read: tuple[LeftOut, ...] = ()
    #: The files with no suffix read as a language.
    scripts: tuple[Script, ...] = ()
    #: What each part named reads besides, by the part's name.
    parts: dict[str, Part] = Field(default_factory=dict)
    #: The components the coupling numbers are read for; none, and there are no coupling numbers.
    components: tuple[ComponentSetting, ...] = ()
    #: What the coupling numbers read besides the components; None, and they read the components alone.
    coupling: CouplingSettings | None = None
    #: What the structure measures are told; None, and the tree's own packages say it.
    structure: Structure | None = None
    #: Where the enums and the data models belong; without it no declaration is outside a home.
    homes: Homes = Homes()
    #: What the privacy part reads of the repository's personal data; None, and it reads no file.
    privacy: PrivacySettings | None = None

    @model_validator(mode="before")
    @classmethod
    def known(cls, written: object) -> object:
        """Refuse a key the table does not declare, naming the ones it does.

        Args:
            written: The table as TOML gave it: TOML's values, foreign until they are validated here.

        Returns:
            The table, unchanged.

        Raises:
            ValueError: When it holds a key no field is named by.
        """
        keys = {field.alias or name for name, field in cls.model_fields.items()}
        unknown = sorted(set(written) - keys - set(cls.model_fields)) if isinstance(written, dict) else []
        if unknown:
            raise ValueError(f"no setting {', '.join(unknown)}; the settings are {', '.join(sorted(keys))}")
        return written

    @model_validator(mode="after")
    def readable(self) -> Settings:
        """Refuse a kind to read where `exclude` has replaced the default list, which then holds no kind to read.

        Returns:
            The settings, unchanged.

        Raises:
            ValueError: When `exclude` is given with `read`, for every part or for one.
        """
        reading = [kind for part in self.parts.values() for kind in part.read]
        if self.exclude is not None and (self.read or reading):
            raise ValueError("read takes a kind back from the default list, and exclude replaces that list: "
                             "say what is left out in exclude alone")
        return self

    @classmethod
    def of(cls, root: pathlib.Path) -> Settings:
        """Read a repository's settings.

        Args:
            root: The repository's folder.

        Returns:
            Its settings; the defaults when its `pyproject.toml` has no such table, or there is no such file.

        Raises:
            BadSettings: When the file is not TOML, or the table holds a key it does not declare or a value of
                another type.
        """
        file = root / "pyproject.toml"
        if not file.is_file():
            return cls()
        try:
            return PyProject.model_validate(tomllib.loads(file.read_text(encoding="utf-8"))).tool.regression_linter
        except (tomllib.TOMLDecodeError, ValidationError) as refused:
            raise BadSettings(f"{file}: {refused}") from refused



class Tools(Frozen):
    """`[tool]` of a `pyproject.toml`: the package's own table, every other tool's left as it is."""
    regression_linter: Settings = Field(default_factory=Settings, alias="regression-linter")


class PyProject(Frozen):
    """A `pyproject.toml`, as far as the package reads it."""
    tool: Tools = Field(default_factory=Tools)
