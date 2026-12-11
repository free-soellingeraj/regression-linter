"""THE TABLE A REPOSITORY WRITES: `[tool.regression-linter]` in its `pyproject.toml`, read once into typed models.

None of it is needed. `Settings` is the whole table, its fields its keys: `exclude`, which replaces the default list
of what every area leaves out (`Exclusion.default`); `extend-exclude`, which adds to it; `components`, the coupling
numbers' components; `structure`, what the structure measures are told of the repository's applications; and
`homes`, where its enums and data models belong. A key the table does not declare is refused, by a message naming
the ones it does.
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


class Exclusion(Frozen):
    """What every area leaves out: paths that match a pattern, and, where `generated` holds, the files
    `.gitattributes` marks `linguist-generated`. A pattern ending in `/` is a folder: one of that name at any depth,
    or the path from the root it spells when it holds a `/` of its own. Any other pattern is a glob of the file's
    name, or of its whole path when it holds a `/`."""

    patterns: tuple[str, ...]
    generated: bool

    @staticmethod
    def default() -> Exclusion:
        """What the numbers leave out by default.

        Returns:
            The patterns that are no one language's, then each language's own (`LanguageSettings.excluded`), and
            the generated files' rule.
        """
        own = [pattern for language in Language for pattern in language.config.excluded]
        return Exclusion(patterns=(*READING.exclude_default, *own), generated=True)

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
    constant it holds is outside one."""
    name: str
    root: str
    errors: str | None = None
    domains: str | None = None
    #: The folder its modules import from, when it is not `root`: an application that is one package
    #: inside another's folder imports from that folder.
    imports: str | None = None
    settings: str | None = None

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


class Settings(Closed):
    """`[tool.regression-linter]`, its fields its keys. Every one may be left out."""
    model_config = ConfigDict(populate_by_name=True)

    #: The patterns that replace the default ones (`Exclusion.default`), and with them the generated files' rule;
    #: None keeps the defaults.
    exclude: tuple[str, ...] | None = None
    #: The patterns added to the default ones, or to `exclude`.
    extend_exclude: tuple[str, ...] = Field(default=(), alias="extend-exclude")
    #: The components the coupling numbers are read for; none, and there are no coupling numbers.
    components: tuple[ComponentSetting, ...] = ()
    #: What the coupling numbers read besides the components; None, and they read the components alone.
    coupling: CouplingSettings | None = None
    #: What the structure measures are told; None, and the tree's own packages say it.
    structure: Structure | None = None
    #: Where the enums and the data models belong; without it no declaration is outside a home.
    homes: Homes = Homes()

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

    @property
    def exclusion(self) -> Exclusion:
        """What every area leaves out: the defaults, or `exclude` in their place, with `extend-exclude` added."""
        if self.exclude is None:
            default = Exclusion.default()
            return default.model_copy(update={"patterns": (*default.patterns, *self.extend_exclude)})
        return Exclusion(patterns=(*self.exclude, *self.extend_exclude), generated=False)


class Tools(Frozen):
    """`[tool]` of a `pyproject.toml`: the package's own table, every other tool's left as it is."""
    regression_linter: Settings = Field(default_factory=Settings, alias="regression-linter")


class PyProject(Frozen):
    """A `pyproject.toml`, as far as the package reads it."""
    tool: Tools = Field(default_factory=Tools)
