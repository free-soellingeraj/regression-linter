"""THE REGRESSION DATA OF A TREE, and its text.

Two functions, kept apart:

  * `build(path)` reads a repository's tracked source once and returns every metric the package can compute on it,
    as one value (`RegressionData`). It writes nothing.
  * `write(data, path)` writes that value as one JSON text (`text`) to exactly the path its caller gives: keys
    sorted, one value to a line, no time, no absolute path, no commit. What the file is called and where it is kept
    are the caller's to say; two such files, of two trees, are compared with `diff`.

WHAT IS READ. The files git tracks under `path` (the whole repository when `path` is its root), that are Python,
TypeScript or Swift: one `git ls-files`, then each file read once and each Python file parsed once, every metric
reading the same text and the same syntax tree. Left out: tests, by the usual names and folders (`Tests`);
generated files, as `.gitattributes` marks them `linguist-generated`; and whatever the repository's settings
exclude. A Python file that does not parse is named in `unparsed` and read by no metric.

SETTINGS. None are needed. A repository may say more in its `pyproject.toml`, under `[tool.regression-linter]`
(`Settings`): files to exclude; its applications, so the structure measures know each one's errors, domains and
settings file; and its components, which add the coupling numbers. A metric that needs a setting the repository did
not give is absent from the data, never an error.
"""
from __future__ import annotations

import ast
import fnmatch
import json
import pathlib
import subprocess
import tomllib
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import assert_never

from pydantic import Field

from quality import annotation_ratchet, dictionary_arguments, regex_ratchet, stdlib_logger_ratchet
from quality.structure_ratchet import SCANS, Application, Population, Source, Structure, findings
from quality.type_variables import Source as TypedSource
from quality.type_variables import TypeVariables
from regression_linter.coupling.metrics import (PYTHON_LEFT_OUT, Component, Numbers, PythonComponent, Survey,
                                                Surveyed, SwiftComponent, TypeScriptComponent)
from regression_linter.floors import Frozen
from regression_linter.metrics import NO_SOURCE, NOT_JUDGED, Better, Metric
from regression_linter.readers.languages import Language
from regression_linter.readers.source_graph import Checkout

#: The files read, by suffix.
SUFFIXES: Mapping[str, Language] = {".py": Language.PYTHON, ".ts": Language.TYPESCRIPT,
                                    ".tsx": Language.TYPESCRIPT, ".swift": Language.SWIFT}
#: The table of `pyproject.toml` a repository's settings are in.
TABLE = "regression-linter"
PYPROJECT = "pyproject.toml"
#: The attribute `.gitattributes` marks a generated file with.
GENERATED = "linguist-generated"


class Tests:
    """Whether a file is a test, by the usual names and folders of the three languages."""
    FOLDERS = frozenset({"tests", "test", "__tests__", "Tests", "testing"})
    NAMES = ("test_*.py", "*_test.py", "conftest.py", "*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx",
             "*Tests.swift")

    @classmethod
    def holds(cls, path: str) -> bool:
        """Say whether a file is a test.

        Args:
            path: The file, from the repository's root.

        Returns:
            True when a folder it is in is a test folder, or its name is a test's.
        """
        parts = pathlib.PurePosixPath(path).parts
        named = [fnmatch.fnmatchcase(parts[-1], pattern) for pattern in cls.NAMES]
        return bool(cls.FOLDERS & set(parts[:-1])) or any(named)


class ComponentSetting(Frozen):
    """One component the coupling numbers are read for: its name, its language, the folders that hold it, and for
    Python the folders its imports are found under, for TypeScript the folder `@/` stands for."""
    name: str
    language: Language
    folders: tuple[str, ...]
    import_roots: tuple[str, ...] = ()
    app: str = ""


class Settings(Frozen):
    """What a repository may say of itself, in its `pyproject.toml` under `[tool.regression-linter]`. Every field
    may be left out."""
    #: Files left out of every metric: patterns of paths from the repository's root, or folders.
    exclude: tuple[str, ...] = ()
    #: What the structure measures are told: applications and allowances (`Structure`).
    structure: Structure | None = None
    #: The components the coupling numbers are read for; none, and there are no coupling numbers.
    components: tuple[ComponentSetting, ...] = ()

    @classmethod
    def of(cls, root: pathlib.Path) -> Settings:
        """Read a repository's settings.

        Args:
            root: The repository's folder.

        Returns:
            Its settings; the defaults when its `pyproject.toml` has no such table, or there is no such file.
        """
        file = root / PYPROJECT
        held = tomllib.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        return cls.model_validate(held.get("tool", {}).get(TABLE, {}))

    def excludes(self, path: str) -> bool:
        """Say whether the settings leave a file out.

        Args:
            path: The file, from the repository's root.

        Returns:
            True when a pattern matches it or a folder holds it.
        """
        return any(fnmatch.fnmatchcase(path, pattern) or path.startswith(pattern.rstrip("/") + "/")
                   for pattern in self.exclude)


class Measured(Frozen):
    """One metric of a tree: its name, its value, its share in each file that holds any, and what it says of
    itself where it says it."""
    name: str
    total: int | float
    files: dict[str, int | float] = Field(default_factory=dict)
    metric: Metric | None = None


class Part(StrEnum):
    """A part of the data: each family of metrics, named by the first word of its metrics' names, or all of them."""
    ALL = "all"
    STRUCTURE = "structure"
    ANNOTATIONS = "annotations"
    DICTIONARIES = "dictionaries"
    LOGGERS = "loggers"
    REGEXES = "regexes"
    TYPE_VARIABLES = "type_variables"
    COUPLING = "coupling"


class RegressionData(Frozen):
    """The metrics of one tree: the folder read (from the repository's root), the part computed, how many files
    were read, the Python files that did not parse, and the metrics, by name."""
    scope: str
    part: Part
    files: int
    unparsed: tuple[str, ...]
    metrics: tuple[Measured, ...]


class Read(Checkout):
    """The files the walk read, handed to the coupling numbers as their checkout: they read no file again."""

    def __init__(self, texts: Mapping[str, str]) -> None:
        """Hold what was read.

        Args:
            texts: Each file's text, by its path from the repository's root.
        """
        self.read = texts
        self.files = tuple(sorted(texts))

    def texts(self, paths: Sequence[str]) -> dict[str, str]:
        return {path: self.read[path] for path in paths if path in self.read}


class Walk:
    """One walk of a repository's tracked source under a folder: each file read once, each Python file parsed
    once."""

    def __init__(self, path: pathlib.Path, settings: Settings | None) -> None:
        """Read the tree.

        Args:
            path: The folder measured: a repository's root, or a folder in it.
            settings: What the repository says of itself; None reads its `pyproject.toml`.
        """
        self.root = Walk.toplevel(path)
        self.settings = Settings.of(self.root) if settings is None else settings
        scope = path.resolve().relative_to(self.root).as_posix()
        self.scope = "." if scope == "." else scope
        listed = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z"], capture_output=True, text=True,
                                check=True)
        tracked = [p for p in listed.stdout.split("\0") if p]
        inside = [p for p in tracked if self.scope == "." or p.startswith(self.scope + "/")]
        under = [p for p in inside if pathlib.PurePosixPath(p).suffix in SUFFIXES]
        kept = [p for p in under if not Tests.holds(p) and not self.settings.excludes(p) and (self.root / p).is_file()]
        generated = Walk.generated(self.root, kept)
        self.paths = tuple(sorted(p for p in kept if p not in generated))
        self.texts = {p: (self.root / p).read_text(encoding="utf-8", errors="replace") for p in self.paths}
        self.trees: dict[str, ast.Module] = {}
        unparsed: list[str] = []
        for p in self.paths:
            if SUFFIXES[pathlib.PurePosixPath(p).suffix] is not Language.PYTHON:
                continue
            try:
                self.trees[p] = ast.parse(self.texts[p], filename=p)
            except (SyntaxError, ValueError):
                unparsed.append(p)
        self.unparsed = tuple(unparsed)

    @staticmethod
    def toplevel(path: pathlib.Path) -> pathlib.Path:
        """Find the repository a folder is in.

        Args:
            path: The folder.

        Returns:
            The repository's root.
        """
        done = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True,
                              text=True, check=True)
        return pathlib.Path(done.stdout.strip()).resolve()

    @staticmethod
    def generated(root: pathlib.Path, paths: Sequence[str]) -> frozenset[str]:
        """Find the files `.gitattributes` marks as generated, in one call of git.

        Args:
            root: The repository's root.
            paths: The files asked about.

        Returns:
            Those marked `linguist-generated` (set, or `true`).
        """
        if not paths:
            return frozenset()
        done = subprocess.run(["git", "-C", str(root), "check-attr", "-z", "--stdin", GENERATED],
                              input="\0".join(paths), capture_output=True, text=True, check=True)
        fields = done.stdout.split("\0")
        marked = [fields[at] for at in range(0, len(fields) - 2, 3) if fields[at + 2] in ("set", "true")]
        return frozenset(marked)

    def import_roots(self) -> tuple[str, ...]:
        """The folders Python imports this tree's packages from: the folder above each top-most package (a folder
        holding `__init__.py`), deepest first.

        Returns:
            Each, as a path from the repository's root.
        """
        packages = {str(pathlib.PurePosixPath(p).parent) for p in self.trees if p.endswith("/__init__.py")}
        roots = set()
        for package in packages:
            top = pathlib.PurePosixPath(package)
            while str(top.parent) in packages:
                top = top.parent
            roots.add(str(top.parent))
        return tuple(sorted(roots - {"."}, key=lambda root: (-len(pathlib.PurePosixPath(root).parts), root)))

    def structure(self) -> Structure:
        """What the structure measures are told: the repository's settings, or one application for each folder
        its packages import from, and one at the root for every other file.

        Returns:
            The structure.
        """
        if self.settings.structure is not None:
            given = self.settings.structure
            whole = any(app.root in (".", "") for app in given.applications)
            last = () if whole else (Application(name=".", root="."),)
            return given.model_copy(update={"applications": (*given.applications, *last)})
        found = [Application(name=root, root=root) for root in self.import_roots()]
        return Structure(applications=(*found, Application(name=".", root=".")))


class Metrics:
    """Each part's metrics of one walk: every part reads the same walk, and computes only its own."""

    @staticmethod
    def measured(name: str, shares: Mapping[str, int | float], metric: Metric | None) -> Measured:
        """One metric, from its share in each file.

        Args:
            name: Its name.
            shares: Its value in each file; a file with none may be left out.
            metric: What it says of itself.

        Returns:
            The metric, its total the sum of the shares, the files with none left out.
        """
        files = {path: share for path, share in sorted(shares.items()) if share}
        return Measured(name=name, total=sum(files.values()), files=files, metric=metric)

    @staticmethod
    def structure(walk: Walk) -> list[Measured]:
        """The structure measures: one metric for each `Measure`.

        Args:
            walk: The tree read.

        Returns:
            The metrics.
        """
        told = walk.structure()
        sources = []
        for path in walk.paths:
            if path in walk.unparsed:
                continue
            source = Source(path=path, text=walk.texts[path], application=told.application(path))
            if path in walk.trees:
                source.__dict__["tree"] = walk.trees[path]
            sources.append(source)
        population = Population(sources=tuple(sources), structure=told, root=walk.root)
        found = findings(population)
        out = []
        for measure, scan in SCANS.items():
            shares: Counter[str] = Counter()
            for finding in found[measure]:
                shares[finding.path] += finding.weight
            metric = Metric(antipattern=None, source=scan.source, better=Better.LOWER, advice=scan.advice,
                            not_a_fix=scan.not_a_fix)
            out.append(Metrics.measured(f"{Part.STRUCTURE}.{measure}", shares, metric))
        return out

    @staticmethod
    def annotations(walk: Walk) -> list[Measured]:
        """Each Python module's functions, and those not fully annotated.

        Args:
            walk: The tree read.

        Returns:
            The metrics.
        """
        functions: dict[str, int] = {}
        unannotated: dict[str, int] = {}
        for path, tree in walk.trees.items():
            signatures = annotation_ratchet.scan_tree(tree, path)
            functions[path] = len(signatures)
            unannotated[path] = sum(not signature.full for signature in signatures)
        return [Metrics.measured(f"{Part.ANNOTATIONS}.functions", functions, NOT_JUDGED),
                Metrics.measured(f"{Part.ANNOTATIONS}.unannotated", unannotated, FACTS["annotations.unannotated"])]

    @staticmethod
    def loggers(walk: Walk) -> list[Measured]:
        """The Python modules that call the standard library's `logging.getLogger`.

        Args:
            walk: The tree read.

        Returns:
            The metric.
        """
        calling = {path: int(stdlib_logger_ratchet.calls_get_logger(tree)) for path, tree in walk.trees.items()}
        return [Metrics.measured(f"{Part.LOGGERS}.stdlib_getlogger", calling, FACTS["loggers.stdlib_getlogger"])]

    @staticmethod
    def regexes(walk: Walk) -> list[Measured]:
        """The calls of each Python module that hand a pattern to a regex engine.

        Args:
            walk: The tree read.

        Returns:
            The metric.
        """
        sites = {path: len(regex_ratchet.scan_tree(tree, path)) for path, tree in walk.trees.items()}
        return [Metrics.measured(f"{Part.REGEXES}.sites", sites, FACTS["regexes.sites"])]

    @staticmethod
    def dictionaries(walk: Walk) -> list[Measured]:
        """The parameters of each Python module typed as a dictionary, by kind.

        Args:
            walk: The tree read.

        Returns:
            The metrics: no shape (judged), keyed by text and keyed by an id (context).
        """
        taken: dict[dictionary_arguments.Kind, Counter[str]] = defaultdict(Counter)
        for path, tree in walk.trees.items():
            for each in dictionary_arguments.read(tree, path):
                taken[each.kind][each.path] += 1
        return [Metrics.measured(f"{Part.DICTIONARIES}.no_shape", taken[dictionary_arguments.Kind.NO_SHAPE],
                                 FACTS["dictionaries.no_shape"]),
                Metrics.measured(f"{Part.DICTIONARIES}.by_text", taken[dictionary_arguments.Kind.BY_TEXT], NOT_JUDGED),
                Metrics.measured(f"{Part.DICTIONARIES}.by_key", taken[dictionary_arguments.Kind.BY_KEY], NOT_JUDGED)]

    @staticmethod
    def type_variables(walk: Walk) -> list[Measured]:
        """The type variables that tie nothing together, read from every Python module at once.

        Args:
            walk: The tree read.

        Returns:
            The metric.
        """
        typed = TypeVariables([TypedSource(path=path, text=walk.texts[path], tree=tree)
                               for path, tree in walk.trees.items()])
        faults = Counter(fault.path for fault in typed.faults())
        return [Metrics.measured(f"{Part.TYPE_VARIABLES}.tie_nothing", faults, FACTS["type_variables.tie_nothing"])]

    @staticmethod
    def coupling(walk: Walk) -> list[Measured]:
        """The coupling numbers of each component the repository names; none when it names none.

        Args:
            walk: The tree read.

        Returns:
            The metrics: each number of each component whose folders hold a file read.
        """
        given = walk.settings.components
        if not given:
            return []
        names = StrEnum("Components", [(each.name, each.name) for each in given])
        components = [Metrics.component(each, names(each.name)) for each in given]
        survey = Survey(Read(walk.texts), Surveyed(components=tuple(components)))
        survey.parsed.update(walk.trees)
        out = []
        for name, numbers in survey.numbers.items():
            held = numbers.model_dump(exclude={"language"}, exclude_none=True)
            out += [Measured(name=f"{Part.COUPLING}.{name}.{field}", total=value, metric=Numbers.metrics.get(field))
                    for field, value in held.items() if isinstance(value, (int, float))]
        return out

    @staticmethod
    def component(given: ComponentSetting, name: StrEnum) -> Component:
        """Make a component of the coupling numbers from the repository's setting.

        Args:
            given: The setting.
            name: Its name, as a member of the repository's set of components.

        Returns:
            The component.
        """
        match given.language:
            case Language.PYTHON:
                return PythonComponent(name=name, folders=given.folders, import_roots=given.import_roots,
                                       left_out=PYTHON_LEFT_OUT)
            case Language.TYPESCRIPT:
                return TypeScriptComponent(name=name, folders=given.folders, app=given.app)
            case Language.SWIFT:
                return SwiftComponent(name=name, folders=given.folders)

    @staticmethod
    def of(part: Part, walk: Walk) -> list[Measured]:
        """Compute one part's metrics, or every part's for `ALL`, and nothing else.

        Args:
            part: The part.
            walk: The tree read.

        Returns:
            Its metrics.
        """
        match part:
            case Part.ALL:
                return [each for one in Part if one is not Part.ALL for each in Metrics.of(one, walk)]
            case Part.STRUCTURE:
                return Metrics.structure(walk)
            case Part.ANNOTATIONS:
                return Metrics.annotations(walk)
            case Part.DICTIONARIES:
                return Metrics.dictionaries(walk)
            case Part.LOGGERS:
                return Metrics.loggers(walk)
            case Part.REGEXES:
                return Metrics.regexes(walk)
            case Part.TYPE_VARIABLES:
                return Metrics.type_variables(walk)
            case Part.COUPLING:
                return Metrics.coupling(walk)
            case _:
                assert_never(part)


#: What the measures read from one Python module say of themselves, as their tools in `quality/` say it.
FACTS: Mapping[str, Metric] = {
    "annotations.unannotated": Metric(
        antipattern=None, source=NO_SOURCE, better=Better.LOWER,
        advice="annotate every parameter and the return, `-> None` included; a route handler's return is exempt",
        not_a_fix="an annotation of `Any` or `object` where the type is known"),
    "loggers.stdlib_getlogger": Metric(
        antipattern=None, source=NO_SOURCE, better=Better.LOWER,
        advice="log through the repository's one structured logger: an event name and keyword fields",
        not_a_fix="reaching the standard library's logger under another name"),
    "regexes.sites": Metric(
        antipattern=None, source=NO_SOURCE, better=Better.LOWER,
        advice="parse a defined format with its parser, and judge what a person meant with something that reads "
               "meaning; keep a pattern only where the format is the pattern",
        not_a_fix="building the pattern at run time, or matching by hand with string methods"),
    "dictionaries.no_shape": Metric(
        antipattern=None, source=NO_SOURCE, better=Better.LOWER,
        advice="say the shape: a model with named, typed fields in place of the dictionary",
        not_a_fix="a type alias for the same dictionary, or `Mapping[str, Any]` in place of `dict`"),
    "type_variables.tie_nothing": Metric(
        antipattern=None, source=NO_SOURCE, better=Better.LOWER,
        advice="write the type it stands for (its bound, or `object`) where it is used, and delete it",
        not_a_fix="a second use of the variable in a signature that ties nothing it did not already"),
}


def build(root: pathlib.Path, part: Part = Part.ALL, settings: Settings | None = None) -> RegressionData:
    """Build the regression data of a repository's tree, or of a folder in it. Nothing is written.

    Args:
        root: A repository's root, or a folder in one: only the files under it are measured.
        part: The part of the data to compute; `ALL` computes every part, any other computes only its own.
        settings: What the repository says of itself; None reads `[tool.regression-linter]` of its
            `pyproject.toml`, and a repository with none gets the defaults.

    Returns:
        The part's metrics, by name.
    """
    walk = Walk(root, settings)
    found = Metrics.of(part, walk)
    ordered = tuple(sorted(found, key=lambda each: each.name))
    return RegressionData(scope=walk.scope, part=part, files=len(walk.paths), unparsed=walk.unparsed,
                          metrics=ordered)


def text(data: RegressionData) -> str:
    """Write the whole of the data as JSON: keys sorted, one value to a line, a newline at the end.

    Args:
        data: The data.

    Returns:
        The text: the same for the same metrics, in whatever order they and their files were found.
    """
    held = data.model_dump(mode="json")
    held["metrics"] = sorted(held["metrics"], key=lambda each: each["name"])
    held["unparsed"] = sorted(held["unparsed"])
    return json.dumps(held, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def write(data: RegressionData, path: pathlib.Path) -> None:
    """Write the data's text (`text`) to exactly the file its caller names, and nothing else.

    Args:
        data: The data.
        path: The file; its name and its folder are the caller's choice.
    """
    path.write_text(text(data), encoding="utf-8")
