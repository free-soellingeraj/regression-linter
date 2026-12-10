"""THE DISPERSION OF DECLARATIONS: how many files and folders a repository's enums and data models are spread over.

Concept duplication starts where the declarations of one kind have no home: each closed set and each data model
written in the file that first needed it, so that the next one is written beside the next caller, and a reader
cannot find the one there is. This counts, for one tree, each kind's declarations and the files and folders that
hold them, for each language and in all. The judged numbers are the files (lower is better): the dispersion. With a
home named for a kind (`[tool.regression-linter.homes]`), the declarations outside it are counted and judged too.

WHAT IS COUNTED, read by the readers the representation count already has, one for each language (`SIDES`):
  * an ENUM (`Side.closed_sets`): Python, a class deriving from `Enum`, `StrEnum`, `IntEnum`, `Flag` or `IntFlag`,
    directly or through a base declared in the repository; TypeScript, an `enum`, and a `type` that is a union of
    two or more string literals; Swift, an `enum`;
  * a DATA MODEL (`Side.found`): a declaration with fields of its own, but an enum. Python, a class whose body
    annotates a field (a pydantic model, a dataclass, a TypedDict, a NamedTuple); TypeScript, an `interface` or a
    `type` of an object literal; Swift, a `struct` or `class` with stored properties.
A class with fields and behaviour is counted as the reader counts it: nothing here judges what a class is for.
The files read are the tree's: tests and generated files are left out there.

The reasoning, the published count this is (Concern Diffusion over Components, with the concern fixed), the work
that argues the other way and what could not be found are `research/duplication.md`.
"""
from __future__ import annotations

import pathlib
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from enum import StrEnum
from typing import ClassVar

from regression_linter.metrics import CONCERN_DIFFUSION, NOT_JUDGED, Antipattern, Better, Metric
from regression_linter.quality.area import Area, Measured, Tree
from regression_linter.quality.floor_record import Frozen
from regression_linter.quality.representation_count import SIDES, PythonSide
from regression_linter.quality.table import Exclusion, Homes
from regression_linter.readers.languages import Language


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

    @property
    def metric(self) -> Metric:
        """What the number says of itself: the files, and the declarations outside a home, are the dispersion;
        the counts and the folders give them a scale."""
        judged = self in (Number.ENUM_FILES, Number.MODEL_FILES, Number.ENUMS_OUTSIDE_HOME,
                          Number.MODELS_OUTSIDE_HOME)
        return SPRAWL if judged else NOT_JUDGED


#: The judged numbers' facts: one kind of declaration scattered over many places.
SPRAWL = Metric(
    antipattern=Antipattern.SOLUTION_SPRAWL, source=CONCERN_DIFFUSION, better=Better.LOWER,
    advice="declare each kind in one home per application, one file for the closed sets and one for the data "
           "models, and import from there",
    not_a_fix="writing a closed set as bare text or a model as a dictionary or a tuple, or building either at run "
              "time, so that the reader no longer sees a declaration")


class Placed(Frozen):
    """One declaration: its file, language, kind and name."""
    path: str
    language: Language
    kind: Kind
    name: str


class Counted(Frozen):
    """One group's numbers (a language's, or all of them): each number's total, and the files that make up the
    totals that have files."""
    totals: dict[Number, int]
    files: dict[Number, dict[str, int]]


class Dispersion:
    """One tree's enums and data models, and their numbers."""

    @staticmethod
    def roots(tree: Tree, language: Language) -> tuple[str, ...]:
        """Say where a language's names are resolved.

        Args:
            tree: The tree read.
            language: The language.

        Returns:
            For Python, the folders its packages import from, then the root; for any other language, the folder
            each of its components says its imports stand for (TypeScript's `@/`).
        """
        if language is Language.PYTHON:
            return (*tree.import_roots(), ".")
        named = [component.app for component in tree.settings.components if component.language is language]
        return tuple(filter(None, named))

    @staticmethod
    def placed(tree: Tree) -> Iterator[Placed]:
        """Find every enum and data model of a tree, in each language that has a reader of declarations.

        Args:
            tree: The tree read.

        Returns:
            Each declaration, by file and name: a language's enums, then its models.
        """
        for language, reader in SIDES.items():
            texts = {path: text for path, text in tree.texts.items()
                     if Language.measured(path) is language and path not in tree.unparsed}
            side = reader(texts, Dispersion.roots(tree, language))
            if isinstance(side, PythonSide):
                side.reader.parsed.update(tree.trees)
            found = {path: side.found(path) for path in sorted(texts)}
            sets = side.closed_sets(found)
            for path, name in sorted(sets):
                yield Placed(path=path, language=language, kind=Kind.ENUM, name=name)
            for path, declared in found.items():
                models = [each.name for each in declared if each.own and (path, each.name) not in sets]
                for name in models:
                    yield Placed(path=path, language=language, kind=Kind.MODEL, name=name)

    @staticmethod
    def counted(placed: Sequence[Placed], homes: Homes) -> Counted:
        """Count one group of declarations.

        Args:
            placed: The declarations.
            homes: Where the repository says each kind belongs.

        Returns:
            Each number, and for the counts and the declarations outside a home, each file's share. A number
            outside a home is there only for a kind the repository names a home for.
        """
        totals: dict[Number, int] = {}
        files: dict[Number, dict[str, int]] = {}
        for kind, home, count, spread, folders, outside in (
                (Kind.ENUM, homes.enums, Number.ENUMS, Number.ENUM_FILES, Number.ENUM_FOLDERS,
                 Number.ENUMS_OUTSIDE_HOME),
                (Kind.MODEL, homes.models, Number.MODELS, Number.MODEL_FILES, Number.MODEL_FOLDERS,
                 Number.MODELS_OUTSIDE_HOME)):
            paths = [each.path for each in placed if each.kind is kind]
            per_file = Counter(paths)
            held_in = {pathlib.PurePosixPath(path).parent for path in per_file}
            totals[count], files[count] = len(paths), dict(sorted(per_file.items()))
            totals[spread], totals[folders] = len(per_file), len(held_in)
            if home:
                at_home = Exclusion(patterns=home, generated=False)
                away = {path: held for path, held in sorted(per_file.items()) if not at_home.leaves_out(path)}
                totals[outside], files[outside] = sum(away.values()), away
        return Counted(totals=totals, files=files)


class DuplicationArea(Area):
    """How far the enums and the data models are spread, for each language and in all; and with homes named under
    `[tool.regression-linter.homes]`, how many of each kind are outside them."""
    name: ClassVar[str] = "duplication"

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each kind's declarations, files and folders.

        Args:
            tree: The tree read.

        Returns:
            The metrics, named `duplication.<number>` in all and `duplication.<language>.<number>` for each
            language that has a reader of declarations.
        """
        placed = tuple(Dispersion.placed(tree))
        out = []
        for language in (None, *SIDES):
            mine = [each for each in placed if language is None or each.language is language]
            group = self.name if language is None else f"{self.name}.{language}"
            counted = Dispersion.counted(mine, tree.settings.homes)
            for number, total in counted.totals.items():
                name = f"{group}.{number}"
                out.append(Measured(name=name, total=total, files=counted.files.get(number, {}),
                                    metric=number.metric))
        return out


if __name__ == "__main__":
    sys.exit(DuplicationArea().main(sys.argv[1:]))
