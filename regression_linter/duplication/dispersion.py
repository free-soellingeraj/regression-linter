"""THE DISPERSION OF DECLARATIONS: how many files and folders a repository's enums and data models are spread over.

Concept duplication starts where the declarations of one kind have no home: each closed set and each data model
written in the file that first needed it, so that the next one is written beside the next caller, and a reader
cannot find the one there is. This counts, for one tree, each kind's declarations and the files and folders that
hold them. The judged numbers are the files (lower is better): the dispersion. With a home named for a kind, the
declarations outside it are judged too.

WHAT IS COUNTED, read by the readers the representation count already has (`representations.PythonSide`,
`TypeScriptSide`, `SwiftSide`, and through them `source_graph`):
  * an ENUM: Python, a class deriving from `Enum`, `StrEnum`, `IntEnum`, `Flag` or `IntFlag`, directly or through a
    base declared in the repository; TypeScript, an `enum`, and a `type` that is a union of two or more string
    literals; Swift, an `enum`;
  * a DATA MODEL: the representation count's declaration with fields of its own. Python, a class whose body
    annotates a field (a pydantic model, a dataclass, a TypedDict, a NamedTuple), but an enum; TypeScript, an
    `interface` or a `type` of an object literal; Swift, a `struct` or `class` with stored properties.
A class with fields and behaviour is counted as the reader counts it: nothing here judges what a class is for.
Which files are read (hand-written, tests and generated files left out) is the caller's walk.
"""
from __future__ import annotations

import ast
import fnmatch
import pathlib
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar, assert_never

from quality.area import Area, Measured, Tree
from regression_linter.duplication.representations import PythonSide, SwiftSide, TypeScriptSide
from regression_linter.floors import Frozen
from regression_linter.metrics import NOT_JUDGED, REFACTORING_TO_PATTERNS, Antipattern, Better, Metric
from regression_linter.readers.languages import Language
from regression_linter.settings import AREAS, DISPERSION

#: The files each language's reader reads, by suffix.
SUFFIXES: Mapping[Language, tuple[str, ...]] = MappingProxyType({
    Language.PYTHON: (".py",), Language.TYPESCRIPT: (".ts", ".tsx"), Language.SWIFT: (".swift",)})


class Kind(StrEnum):
    """What a declaration is."""
    ENUM = "enum"
    MODEL = "model"


class Number(StrEnum):
    """What is counted, for each language and in all."""
    ENUMS = "enums"
    MODELS = "models"
    ENUM_FILES = "enum_files"
    MODEL_FILES = "model_files"
    ENUM_FOLDERS = "enum_folders"
    MODEL_FOLDERS = "model_folders"
    ENUMS_OUTSIDE_HOME = "enums_outside_home"
    MODELS_OUTSIDE_HOME = "models_outside_home"


#: The judged numbers' facts: the scattering of one kind of declaration over many places.
SPRAWL = Metric(
    antipattern=Antipattern.SOLUTION_SPRAWL, source=REFACTORING_TO_PATTERNS, better=Better.LOWER,
    advice="declare each kind in one home per application, one file for the closed sets and one for the data "
           "models, and import from there",
    not_a_fix="moving a declaration into a function body or building it at run time so the reader no longer sees "
              "it; splitting one home into many small files")
#: What each number says of itself.
NUMBER_METRICS: Mapping[Number, Metric] = MappingProxyType({
    Number.ENUMS: NOT_JUDGED, Number.MODELS: NOT_JUDGED,
    Number.ENUM_FILES: SPRAWL, Number.MODEL_FILES: SPRAWL,
    Number.ENUM_FOLDERS: NOT_JUDGED, Number.MODEL_FOLDERS: NOT_JUDGED,
    Number.ENUMS_OUTSIDE_HOME: SPRAWL, Number.MODELS_OUTSIDE_HOME: SPRAWL,
})


class Placed(Frozen):
    """One declaration: its file, language, kind and name."""
    path: str
    language: Language
    kind: Kind
    name: str


class Homes(Frozen):
    """Where a repository says each kind belongs: paths from its root, as globs or folders. A kind with none has no
    number outside its home."""
    enums: tuple[str, ...] = ()
    models: tuple[str, ...] = ()

    def of(self, kind: Kind) -> tuple[str, ...]:
        """Name a kind's homes.

        Args:
            kind: The kind.

        Returns:
            Its homes; none when the repository names none.
        """
        match kind:
            case Kind.ENUM:
                return self.enums
            case Kind.MODEL:
                return self.models
            case _:
                assert_never(kind)

    def holds(self, kind: Kind, path: str) -> bool:
        """Say whether a file is a home of a kind.

        Args:
            kind: The kind.
            path: The file, from the repository's root.

        Returns:
            True when a home's pattern matches it or a home folder holds it.
        """
        return any(fnmatch.fnmatchcase(path, home) or path.startswith(home.rstrip("/") + "/")
                   for home in self.of(kind))


class Counted(Frozen):
    """One group's numbers (a language's, or all of them): each number's total, and the files that make up the
    totals that have files."""
    totals: dict[Number, int]
    files: dict[Number, dict[str, int]]


class Dispersion:
    """One tree's enums and data models, read by the representation count's readers."""

    def __init__(self, texts: Mapping[str, str], trees: Mapping[str, ast.Module], roots: Sequence[str]) -> None:
        """Hold the files read.

        Args:
            texts: Each file's text, by its path from the repository's root: every language's.
            trees: Each Python file's syntax tree, already parsed; a file that does not parse is not here.
            roots: Where a Python import is looked for.
        """
        by_language = {language: {path: text for path, text in texts.items() if path.endswith(suffixes)}
                       for language, suffixes in SUFFIXES.items()}
        python = {path: text for path, text in by_language[Language.PYTHON].items() if path in trees}
        self.python = PythonSide(python, roots)
        self.python.reader.parsed.update(trees)
        self.typescript = TypeScriptSide(by_language[Language.TYPESCRIPT], ())
        self.swift = SwiftSide(by_language[Language.SWIFT], ())

    def placed(self) -> tuple[Placed, ...]:
        """Find every enum and data model of the three languages.

        Returns:
            Each declaration, by file and name.
        """
        return (*self.python_placed(), *self.typescript_placed(), *self.swift_placed())

    def python_placed(self) -> Iterator[Placed]:
        """Find the Python enums and data models: an enum's base is followed through the classes the repository
        declares, as the reader resolves them.

        Returns:
            Each declaration.
        """
        classes: dict[str, tuple[str, str, bool, tuple[str, ...], bool]] = {}
        for path in sorted(self.python.texts):
            tree = self.python.reader.tree(path)
            nodes = [] if tree is None else [node for _, node in self.python.classes(tree.body, "")]
            for found, node in zip(self.python.found(path), nodes):
                direct = any(Dispersion.base_name(base) in DISPERSION.enum_bases for base in node.bases)
                classes[f"{path}:{found.name}"] = (path, found.name, direct, found.bases, bool(found.own))
        enums = {key for key, (_, _, direct, _, _) in classes.items() if direct}
        grown = True
        while grown:
            more = {key for key, (_, _, _, bases, _) in classes.items() if key not in enums and enums & set(bases)}
            enums |= more
            grown = bool(more)
        for key, (path, name, _, _, fields) in classes.items():
            if key in enums:
                yield Placed(path=path, language=Language.PYTHON, kind=Kind.ENUM, name=name)
            elif fields:
                yield Placed(path=path, language=Language.PYTHON, kind=Kind.MODEL, name=name)

    @staticmethod
    def base_name(base: ast.expr) -> str | None:
        """Read the name a base is written under.

        Args:
            base: A class's base, as written.

        Returns:
            `StrEnum` for `StrEnum` and `enum.StrEnum`; None for what is no name.
        """
        match base:
            case ast.Name(id=name) | ast.Attribute(attr=name):
                return name
            case _:
                return None

    def typescript_placed(self) -> Iterator[Placed]:
        """Find the TypeScript enums (`enum`s and unions of string literals) and data models (interfaces and object
        types).

        Returns:
            Each declaration.
        """
        for path in sorted(self.typescript.texts):
            for name in sorted(self.typescript.reader.surface(path).enums):
                yield Placed(path=path, language=Language.TYPESCRIPT, kind=Kind.ENUM, name=name)
            for found in self.typescript.found(path):
                if found.own:
                    yield Placed(path=path, language=Language.TYPESCRIPT, kind=Kind.MODEL, name=found.name)

    def swift_placed(self) -> Iterator[Placed]:
        """Find the Swift enums and data models (structs and classes with stored properties).

        Returns:
            Each declaration.
        """
        for path in sorted(self.swift.texts):
            for each in self.swift.reader.enums(path):
                yield Placed(path=path, language=Language.SWIFT, kind=Kind.ENUM, name=each.name)
            for found in self.swift.found(path):
                if found.own:
                    yield Placed(path=path, language=Language.SWIFT, kind=Kind.MODEL, name=found.name)

    @staticmethod
    def counted(placed: Sequence[Placed], homes: Homes | None) -> Counted:
        """Count one group of declarations.

        Args:
            placed: The declarations.
            homes: Where the repository says each kind belongs; None when it says nothing.

        Returns:
            Each number, and for the counts and the declarations outside a home, each file's share. A number
            outside a home is there only for a kind the repository names a home for.
        """
        totals: dict[Number, int] = {}
        files: dict[Number, dict[str, int]] = {}
        for kind, count, spread, folders, outside in (
                (Kind.ENUM, Number.ENUMS, Number.ENUM_FILES, Number.ENUM_FOLDERS, Number.ENUMS_OUTSIDE_HOME),
                (Kind.MODEL, Number.MODELS, Number.MODEL_FILES, Number.MODEL_FOLDERS, Number.MODELS_OUTSIDE_HOME)):
            per_file = Counter(each.path for each in placed if each.kind is kind)
            totals[count], files[count] = sum(per_file.values()), dict(sorted(per_file.items()))
            totals[spread] = len(per_file)
            totals[folders] = len({str(pathlib.PurePosixPath(path).parent) for path in per_file})
            if homes is not None and homes.of(kind):
                away = {path: n for path, n in sorted(per_file.items()) if not homes.holds(kind, path)}
                totals[outside], files[outside] = sum(away.values()), away
        return Counted(totals=totals, files=files)

    def groups(self, homes: Homes | None) -> dict[str, Counted]:
        """Count every group: each language, and all of them.

        Args:
            homes: Where the repository says each kind belongs; None when it says nothing.

        Returns:
            Each group's numbers, by its name: `all`, then each language.
        """
        placed = self.placed()
        found = {DISPERSION.all_languages: Dispersion.counted(placed, homes)}
        for language in SUFFIXES:
            mine = [each for each in placed if each.language is language]
            found[language.value] = Dispersion.counted(mine, homes)
        return found


class DuplicationArea(Area):
    """How far the enums and the data models are spread, for each language and in all; and with homes named under
    `[tool.regression-linter.homes]`, how many of each kind are outside them."""
    name: ClassVar[str] = AREAS.duplication

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each kind's declarations, files and folders.

        Args:
            tree: The tree read.

        Returns:
            The metrics, named `duplication.<number>` in all and `duplication.<language>.<number>` for each language.
        """
        held = tree.settings.table.get(DISPERSION.homes)
        homes = None if held is None else Homes.model_validate(held)
        roots = (*tree.import_roots(), ".")
        groups = Dispersion(tree.texts, tree.trees, roots).groups(homes)
        out = []
        for group, counted in groups.items():
            prefix = f"{self.name}." if group == DISPERSION.all_languages else f"{self.name}.{group}."
            out += [Measured(name=prefix + number, total=total, files=counted.files.get(number, {}),
                             metric=NUMBER_METRICS[number]) for number, total in counted.totals.items()]
        return out


if __name__ == "__main__":
    sys.exit(DuplicationArea().main(sys.argv[1:]))
